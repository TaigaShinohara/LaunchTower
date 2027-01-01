import Foundation
import SwiftUI

/// Macの画面・ブラウザ・端末を、どのアプリの作業が使っているか（配信エンジンの `claim list`）。
struct ClaimList: Decodable, Equatable, Sendable {
    struct Entry: Decodable, Equatable, Identifiable, Sendable {
        let id: String
        let name: String
        let version: String
        let build: String
        let by: String
        let purpose: String
        let state: String
        let writes: Bool
        let titles: [String]

        var heading: String {
            let what = titles.joined(separator: "と")
            switch state {
            case "held": return "AIが\(what)を使用中"
            case "silent": return "\(what)を使っていたAIの応答なし"
            default: return "\(what)の順番待ち"
            }
        }

        var target: String { "\(name) \(version)（ビルド \(build)）・\(by)" }
    }

    let paused: Bool
    let entries: [Entry]

    static let empty = ClaimList(paused: false, entries: [])

    private struct Answer: Decodable { let claim: ClaimList? }

    static func decode(_ data: Data) -> ClaimList? { (try? JSONDecoder().decode(Answer.self, from: data))?.claim }

    /// 記録の置き場所。`delivery/claims.py` の `home` と同じ規則。
    static func file(environment: [String: String] = ProcessInfo.processInfo.environment) -> URL {
        let folder = ["LAUNCHTOWER_CLAIMS_DIR", "STOREGATE_CLAIMS_DIR"].compactMap { environment[$0] }
            .first { !$0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }.map { URL(fileURLWithPath: $0) }
            ?? FileManager.default.homeDirectoryForCurrentUser
                .appendingPathComponent("Library/Application Support/LaunchTower Claims")
        return folder.appendingPathComponent("claims.json")
    }
}

/// 予約の記録を見張る。だれも予約していなければ、配信エンジンは呼ばない。
@MainActor
final class ClaimBoard: ObservableObject {
    @Published private(set) var list = ClaimList.empty
    @Published private(set) var problem: String?
    private var workspace = ""
    private var seen: Date?

    var paused: Bool { list.paused }

    func watch(_ workspace: String) async {
        self.workspace = workspace
        while !Task.isCancelled {
            let file = ClaimList.file()
            let changed = await Task.detached {
                (try? FileManager.default.attributesOfItem(atPath: file.path))?[.modificationDate] as? Date
            }.value
            // 応答なしになったことは、記録が変わらなくても分かるように、予約がある間は読み続ける。
            if changed != seen || !list.entries.isEmpty {
                seen = changed
                await run(["claim", "list"])
            }
            try? await Task.sleep(for: .seconds(5))
        }
    }

    func setPaused(_ on: Bool) { Task { await run(["claim", on ? "pause" : "unpause"]) } }

    private func run(_ arguments: [String]) async {
        let script = Bundle.main.resourceURL?
            .appendingPathComponent("LaunchTowerTools/delivery/launchtower.py").path ?? ""
        let folder = workspace
        let data = await Task.detached {
            try? LaunchTowerBridge.shared.call(script: script, workspace: folder, arguments: arguments)
        }.value
        if let fresh = data.flatMap(ClaimList.decode) {
            if fresh != list { list = fresh }
            problem = nil
        } else {
            problem = arguments == ["claim", "list"] ? "画面とブラウザの予約を読めません。"
                : "AIの画面操作を切り替えられませんでした。もう一度試してください。"
        }
    }
}

/// 一覧の列の下に出す。だれも使っていなければ、何も出さない。
struct ClaimStrip: View {
    @ObservedObject var board: ClaimBoard

    var body: some View {
        if board.paused || board.problem != nil || !board.list.entries.isEmpty {
            VStack(alignment: .leading, spacing: 8) {
                if board.paused {
                    Label("AIの画面操作を止めています", systemImage: "pause.circle")
                        .font(.callout.weight(.medium))
                }
                ForEach(board.list.entries.prefix(3)) { entry in
                    VStack(alignment: .leading, spacing: 2) {
                        Label(entry.heading, systemImage: entry.state == "held" ? "cursorarrow.motionlines"
                              : entry.state == "silent" ? "exclamationmark.triangle" : "hourglass")
                            .font(.callout.weight(.medium))
                        Text(entry.target).font(.caption).foregroundStyle(Color.subtle)
                        if entry.state == "silent", entry.writes {
                            Text("ストアへの保存の途中だった可能性があります。次の作業は、状態を確かめるまで始まりません。")
                                .font(.caption).foregroundStyle(Color.subtle)
                        }
                    }
                    .help(entry.purpose)
                    .accessibilityElement(children: .combine)
                }
                if board.list.entries.count > 3 {
                    Text("ほか\(board.list.entries.count - 3)件").font(.caption).foregroundStyle(Color.subtle)
                }
                if let problem = board.problem { Text(problem).font(.caption).foregroundStyle(Color.danger) }
                if board.problem == nil {
                    Button(board.paused ? "再開できるようにする" : "今は使わせない") { board.setPaused(!board.paused) }
                        .buttonStyle(.link)
                        .help("予約してから操作するAIにだけ効きます。")
                }
            }
            .fixedSize(horizontal: false, vertical: true)
            .frame(maxWidth: .infinity, alignment: .leading)
            .launchTowerCheckID("claim-strip")
        }
    }
}
