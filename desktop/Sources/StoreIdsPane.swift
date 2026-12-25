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

    let app: String
    let platforms: [String: Platform]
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
            Text("ストア側のIDを登録").font(.title2.bold()).accessibilityAddTraits(.isHeader)
            Text("ストアでアプリを作成した後に分かるIDだけを入力します。鍵・パスワード・認証用ファイルの中身は入力しません。保存したIDは、この画面では変えられません。保存の前に、ストアの画面と見比べてください。")
                .font(.callout).foregroundStyle(Color.subtle)
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    if let report {
                        ForEach(report.platforms.keys.sorted(), id: \.self) { platform in
                            if let value = report.platforms[platform] { section(platform, value) }
                        }
                    } else if busy {
                        ProgressView().controlSize(.small).accessibilityLabel("読み込み中")
                    }
                }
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
                Button("閉じる", role: .cancel) { if given().isEmpty { dismiss() } else { discard = true } }
                    .keyboardShortcut(.cancelAction).disabled(busy)
                Button("保存") { save() }
                    .buttonStyle(.borderedProminent).tint(.launchTowerFill)
                    .disabled(busy || given().isEmpty)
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
                Text("保存済みのIDに誤りを見つけたときは、設定ファイルを直し、アプリ一覧の「その他」→「アプリの設定ファイルを読み込む…」で読み込みます。IDを変えると、ストアの画面と比べた記録は取り直しになります。")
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

    private func binding(_ platform: String, _ key: String) -> Binding<String> {
        Binding(get: { answers[platform]?[key] ?? "" },
                set: { answers[platform, default: [:]][key] = $0 })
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
