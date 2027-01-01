import AppKit
import SwiftUI

struct StoreIdsReport: Decodable, Sendable {
    struct Field: Decodable, Identifiable, Sendable {
        var id: String { key }
        let key: String
        let title: String
        let place: String

        enum CodingKeys: String, CodingKey {
            case key, title
            case place = "where"
        }
    }

    struct Platform: Decodable, Sendable {
        let configured: [String]
        let missing: [Field]

        enum CodingKeys: String, CodingKey {
            case missing
            case configured = "set"
        }
    }

    /// APIキーを勧める案内。文は配信エンジンが持つ。Apple向けの配信先があるときだけ届く。
    struct KeyGuide: Decodable, Sendable {
        struct Page: Decodable, Sendable {
            let title: String
            let url: URL
        }

        let ready: Bool
        let summary: String
        let optional: String
        let steps: [String]
        let safety: [String]
        let folder: String
        let links: [Page]
    }

    let app: String
    let platforms: [String: Platform]
    let apple_key: KeyGuide?
    let releases_updated: [String]?
    let next: String?
}

struct StoreIdsResponse: Decodable, Sendable {
    let store_ids: StoreIdsReport?
    let error: String?
}

/// Fills in the store IDs that only exist after the person has created the app in the store. Only IDs are accepted:
/// keys, passwords and credential files are never entered here, and an ID that is already set cannot be changed.
@MainActor
struct StoreIdsPane: View {
    let workspace: URL
    let app: String
    let finished: () -> Void
    @State private var report: StoreIdsReport?
    @State private var answers: [String: [String: String]] = [:]
    @State private var busy = false
    @State private var error: String?
    @State private var saved = false
    @State private var discard = false
    @Environment(\.dismiss) private var dismiss

    private static let titles = ["ios": "iOS／iPadOS", "macos": "macOS", "android": "Android"]

    /// 保存済みの項目を、キー名ではなく欄の名前で出す（エンジンが不足分に付ける題名と同じ言葉）。知らないキーはそのまま出す。
    private static func fieldTitle(_ key: String, platform: String) -> String {
        if key == "provider" { return platform == "android" ? "Play Consoleのアカウント名の識別子" : "配信プロバイダ名" }
        return ["store_id": "アプリのApple ID", "team_id": "配布チームID", "issuer_id": "APIキーのIssuer ID",
                "transporter_key_id": "APIキーのキーID", "play_console_developer_id": "Play Consoleの開発者ID",
                "play_console_app_id": "Play ConsoleのアプリID", "signer_sha256": "アップロード証明書のSHA-256",
                "bundletool": "bundletool の JAR の場所", "auth_env": "認証情報を渡す環境変数の名前"][key] ?? key
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("ストア側のIDを登録 · \(app)").font(.title2.bold()).accessibilityAddTraits(.isHeader)
            Text("ストアでアプリを作成した後に分かるIDだけを入力します。鍵・パスワード・認証用ファイルの中身は入力しません。保存したIDは、この画面では変えられません。保存の前に、ストアの画面と見比べてください。")
                .font(.callout).foregroundStyle(Color.subtle)
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    if let report {
                        if let guide = report.apple_key { keyGuide(guide) }
                        ForEach(report.platforms.keys.sorted(), id: \.self) { platform in
                            if let value = report.platforms[platform] { section(platform, value) }
                        }
                    }
                }
                .disabled(busy)
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(12)
            }
            if saved { Text("保存しました。残りは、アプリの画面の「始める前の確認…」で確認できます。").font(.callout) }
            if let error { Text(error).foregroundStyle(Color.danger).accessibilityLabel(error) }
            if DeveloperToolsInstallButton.applies(to: error) { DeveloperToolsInstallButton() }
            HStack {
                if busy { ProgressView().controlSize(.small).accessibilityLabel("処理中") }
                if !given().isEmpty { Text("編集中・未保存").font(.caption) }
                Spacer()
                FittingRow {
                    Button("閉じる", role: .cancel) { if given().isEmpty { dismiss() } else { discard = true } }
                        .keyboardShortcut(.cancelAction).disabled(busy)
                    Button("保存") { save() }
                        .buttonStyle(.borderedProminent).tint(.launchTowerFill)
                        .disabled(busy || given().isEmpty)
                }
            }
        }
        .padding(22)
        .frame(width: 660, height: 540)
        .interactiveDismissDisabled(busy || !given().isEmpty)
        .tracksUnsavedInput(!given().isEmpty)
        .confirmationDialog("保存していない入力を破棄しますか？", isPresented: $discard) {
            Button("破棄して閉じる", role: .destructive) { dismiss() }
            Button("入力に戻る", role: .cancel) {}
        }
        .task { run([]) }
    }

    private func section(_ platform: String, _ value: StoreIdsReport.Platform) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(Self.titles[platform] ?? platform).font(.headline)
            if !value.configured.isEmpty {
                Text("保存済み　\(value.configured.map { Self.fieldTitle($0, platform: platform) }.joined(separator: "、"))")
                    .font(.callout).foregroundStyle(Color.subtle)
                Text("保存済みのIDに誤りを見つけたときは、設定ファイルを直し、アプリ一覧の「その他」→「くわしい人向け」→「アプリの設定ファイル（JSON）を読み込む…」で読み込みます。IDを変えると、ストアの画面と比べた記録は取り直しになります。")
                    .font(.caption).foregroundStyle(Color.subtle)
            }
            if value.missing.isEmpty {
                Text("このストアで不足しているIDはありません。").font(.callout)
            }
            ForEach(value.missing) { field in
                VStack(alignment: .leading, spacing: 4) {
                    Text(field.title)
                    // 欄の名前は上に出している。内部のキー名を薄い文字で出さない。
                    TextField(field.title, text: binding(platform, field.key))
                        .labelsHidden().textFieldStyle(.roundedBorder).autocorrectionDisabled()
                        .accessibilityLabel(field.title)
                    Text(field.place).font(.caption).foregroundStyle(Color.subtle)
                }
            }
        }
    }

    /// 勧める理由と、なくても進められることだけを先に出す。手順と保管のしかたは開いたときに出す。
    private func keyGuide(_ guide: StoreIdsReport.KeyGuide) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("App Store ConnectのAPIキー").font(.headline)
            if guide.ready {
                Text("キーが見つかりました。使えるかは「始める前の確認…」でストアに接続して確かめます。").font(.callout)
            } else {
                Text(guide.summary).font(.callout)
                Text(guide.optional).font(.callout).foregroundStyle(Color.subtle)
                DisclosureGroup("用意のしかた") {
                    VStack(alignment: .leading, spacing: 6) {
                        ForEach(Array(guide.steps.enumerated()), id: \.offset) { index, step in
                            Text("\(index + 1). \(step)").textSelection(.enabled)
                        }
                        HStack {
                            Button("鍵の置き場所を開く") { openKeyFolder(guide.folder) }
                            ForEach(guide.links, id: \.url) { page in
                                if page.url.scheme == "https" { Link(page.title, destination: page.url) }
                            }
                        }
                    }
                    .font(.callout)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.top, 6)
                }
                .launchTowerCheckID("apple-key-steps")
            }
            DisclosureGroup("保管と無効化") {
                VStack(alignment: .leading, spacing: 6) {
                    ForEach(guide.safety, id: \.self) { Text($0).textSelection(.enabled) }
                }
                .font(.callout)
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.top, 6)
            }
        }
    }

    /// 置き場所は隠しフォルダなので、Finderで開けるようにする。新しく作るときは、このMacの本人だけが読める権限にする。
    private func openKeyFolder(_ path: String) {
        let folder = URL(fileURLWithPath: (path as NSString).expandingTildeInPath, isDirectory: true)
        do {
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true,
                                                    attributes: [.posixPermissions: 0o700])
        } catch {
            self.error = "鍵の置き場所を開けませんでした。\(path) を確かめてください。"
            return
        }
        if !NSWorkspace.shared.open(folder) { error = "鍵の置き場所を開けませんでした。\(path) を確かめてください。" }
    }

    private func binding(_ platform: String, _ key: String) -> Binding<String> {
        Binding(get: { answers[platform]?[key] ?? "" },
                set: { answers[platform, default: [:]][key] = $0; saved = false })
    }

    private func given() -> [String: [String: String]] {
        var result: [String: [String: String]] = [:]
        for (platform, values) in answers {
            let filled = values.filter { !$0.value.trimmingCharacters(in: .whitespaces).isEmpty }
            if !filled.isEmpty { result[platform] = filled }
        }
        return result
    }

    private func save() {
        guard let data = try? JSONEncoder().encode(given()) else { return }
        run(["--values-json", String(decoding: data, as: UTF8.self)])
    }

    private func run(_ arguments: [String]) {
        guard !busy else { return }
        busy = true
        error = nil
        saved = false
        let script = Bundle.main.resourceURL?
            .appendingPathComponent("LaunchTowerTools/delivery/launchtower.py").path ?? ""
        let folder = workspace.path
        let app = app
        Task {
            defer { busy = false }
            let command = ["store-ids", app] + arguments
            let data: Data
            do {
                data = try await Task.detached { try Self.call(script, folder, command) }.value
            } catch {
                self.error = LaunchTowerBridge.launchFailureMessage
                return
            }
            do {
                let decoded = try JSONDecoder().decode(StoreIdsResponse.self, from: data)
                if let message = decoded.error {
                    error = message
                    return
                }
                guard let value = decoded.store_ids else {
                    error = "IDの登録状況を読み込めませんでした。"
                    return
                }
                report = value
                if !arguments.isEmpty {
                    answers = [:]
                    saved = true
                    finished()
                }
            } catch {
                self.error = LaunchTowerBridge.unknownOutcomeMessage(.unreadable, arguments: command)
            }
        }
    }

    private nonisolated static func call(_ script: String, _ folder: String, _ arguments: [String]) throws -> Data {
        try LaunchTowerBridge.shared.call(script: script, workspace: folder, arguments: arguments)
    }
}
