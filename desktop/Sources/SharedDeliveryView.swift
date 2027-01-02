import CryptoKit
import UserNotifications
import AppKit
import SwiftUI
import UniformTypeIdentifiers

private struct SharedImage: Decodable, Identifiable, Sendable {
    var id: String { "\(locale)/\(slot)/\(order)" }
    let path: String
    let slot: String
    let locale: String
    let order: Int
}

private func proofLabel(_ actor: String?, _ date: String?, _ evidence: String?) -> String {
    let who = ["person": "本人", "ai": "AI", "automatic": "自動点検"][actor ?? ""] ?? "記録者不明"
    return [who, date, evidence].compactMap { $0 }.joined(separator: " · ")
}

private struct UpdateObservation: Decodable, Identifiable, Sendable {
    let id, title, how, state, note, who: String
    let checked_by, checked_at, evidence, source: String?
    let pages: [String]?
}

private struct UpdateObservationForm: View {
    let row: UpdateObservation
    let busy: Bool
    let save: ([String]) -> Void
    @State private var result = ""
    @State private var note = ""
    @State private var reference = ""
    @State private var urls = ""
    @State private var points = Set<String>()
    private var listing: Bool { row.id == "store.listing_text" && result == "ok" }
    private var pages: Bool { row.id == "store.public_pages" }
    private var arguments: [String] {
        var args = listing ? ["--values-json=\(note)"] :
            ["--outcome", result, "--note=\(note)", "--checked-by", "person", "--evidence=\(reference)"]
        for (i, url) in urls.split(whereSeparator: \.isWhitespace).enumerated() {
            args += [i == 0 ? "--source" : "--page", String(url)]
        }
        if pages { args += points.sorted().flatMap { ["--point", $0] } }
        return args
    }

    var body: some View {
        let state = ["ok": "確認済み", "not_applicable": "対象外", "waiting_person": "本人待ち",
                     "needs_change": "要対応", "stale": "再確認"][row.state] ?? "未確認"
        DisclosureGroup(row.title + " · " + state) {
            VStack(alignment: .leading) {
                Text(row.how).textSelection(.enabled)
                if !row.note.isEmpty || row.checked_by != nil {
                    Text(proofLabel(row.checked_by, row.checked_at, row.evidence))
                    Text(([row.note] + (row.pages ?? [row.source ?? ""])).joined(separator: "\n")).textSelection(.enabled)
                }
                Picker("本人の確認結果", selection: $result) {
                    Text("結果を選択").tag("")
                    Text("確認済み").tag("ok")
                    Text("要対応").tag("needs_change")
                    Text("対象外").tag("not_applicable")
                    Text("本人待ち").tag("waiting_person")
                }
                if row.who == "browser" {
                    TextField(pages ? "全言語の公開URLを1行ずつ入力" : "対象アプリの管理画面URL", text: $urls, axis: .vertical)
                }
                if pages && result == "ok" {
                    ForEach(["date", "communication", "contact", "privacy"], id: \.self) { key in
                        Toggle(["date": "日付", "communication": "通信の説明", "contact": "問い合わせ先",
                                "privacy": "個人情報の有無"][key] ?? key, isOn: Binding(
                            get: { points.contains(key) },
                            set: { if $0 { points.insert(key) } else { points.remove(key) } }))
                    }
                }
                if !listing { TextField("照合した資料・画面・操作の名前", text: $reference) }
                TextField(listing ? "画面から読んだ掲載文（言語ごとのJSON）" : "照合した内容と結果（連絡先や秘密情報は書かない）",
                          text: $note, axis: .vertical)
                Button(listing ? "原稿と照合する" : "本人の記録として保存") { save(arguments) }
                    .disabled(busy || result.isEmpty || note.isEmpty || (!listing && reference.isEmpty) ||
                              (pages && result == "ok" && points.count != 4))
            }.font(.callout)
        }
    }
}

private struct SharedCheck: Decodable, Identifiable, Sendable {
    var id: String { name }
    let name: String
    let state: String
    let message: String
    let storefronts: [SharedStorefront]?
    let findingCounts: SharedFindingCounts?
    let category: String?
    let findings: [SharedSourceFinding]?
    let audit_complete: Bool?
    let checked_by: String?
    let evidence: String?
    let checked_at: String?
    let records: [UpdateObservation]?
    /// 記録の後にLaunch Towerの確認ルールが変わったこと。記録は有効なままで、見直しをすすめるだけ。
    let rulesUpdated: RulesUpdate?
    /// 提出した時に確認済みで、そのあと手元の内容だけが変わった点検。審査を通った同じ成果物の公開は止めない。
    let submittedAt: String?

    struct RulesUpdate: Decodable, Sendable {
        let message: String
    }

    enum CodingKeys: String, CodingKey {
        case name, state, message, storefronts, category, findings, audit_complete, checked_by, evidence, checked_at, records
        case findingCounts = "finding_counts"
        case rulesUpdated = "rules_updated"
        case submittedAt = "submitted_at"
    }

    var symbol: String {
        switch submittedAt == nil ? state : "pass" {
        case "acknowledged": "exclamationmark.circle"
        case "pass": "checkmark.circle"
        case "blocked": "exclamationmark.triangle"
        case "not_checked": "questionmark.circle"
        case "stale": "arrow.trianglehead.clockwise"
        default: "circle"
        }
    }

    /// 記号に添える状態の言葉。確認済みか要対応かを記号だけで分けない。知らない状態には何も添えない。
    var stateLabel: String {
        if submittedAt != nil { return "提出時に確認済み" }
        return ["acknowledged": "未対応（承知のうえ）", "pass": "確認済み", "blocked": "要対応", "pending": "未確認", "stale": "再確認が必要",
         "not_checked": "点検未完了", "waiting": "反映待ち", "no_local_copy": "控えなし"][state] ?? ""
    }
}

private struct SharedSourceFinding: Decodable, Sendable {
    let id: String?
    let title: String?
    let severity: String
    let finding_key: String?
    let review_stale: Bool?
    let owner_notice: String?
    let resolution: Decision?
    let confirmed_issue: Decision?
    let accepted_risk: Decision?
    let risk_confirmation: String?

    struct Decision: Decodable, Sendable {
        let note: String?
        let evidence: String?
        let packaged_manifest: String?
        let checked_by: String?
        let checked_at: String?
    }
}

private struct StoreCondition: Decodable, Identifiable, Sendable {
    var id: String { key }
    let key: String
    let title: String
    let value: Value?
    let source: URL?
    let observed_at: String?
    let unavailable_since: String?
    let fields: [String: Entry]?

    struct Entry: Decodable, Sendable {
        let value: Value
        let source: URL
        let observed_at: String
        let unavailable_since: String?
    }

    struct Value: Decodable, Sendable {
        let text: String

        init(from decoder: Decoder) throws {
            let data = try decoder.singleValueContainer()
            if let count = try? data.decode(Int.self) { text = String(count) }
            else if let regions = try? data.decode([String].self) { text = regions.isEmpty ? "設定なし" : regions.joined(separator: "、") }
            else {
                let code = try data.decode(String.self)
                text = ["ready": "利用可", "active": "有効", "unknown": "未取得", "sign_in": "サインインが必要",
                        "restricted": "利用制限あり", "identity": "本人確認が必要", "action_required": "対応が必要",
                        "granted": "付与済み", "not_required": "申請不要を確認済み", "application_available": "申請可・未付与", "closed_test_required": "クローズドテストが必要",
                        "pending": "未完了", "draft": "下書き", "complete": "完了", "not_applicable": "該当なし"][code] ?? code
            }
        }
    }
}

private struct SharedFindingCounts: Decodable, Sendable {
    let unresolved: [String: Int]
    let resolved: Int

    var summary: String {
        let critical = unresolved["critical", default: 0]
        let high = unresolved["high", default: 0]
        let medium = unresolved["medium", default: 0]
        return "未対応の指摘 重大 \(critical)件・高 \(high)件・中 \(medium)件"
    }
}

private struct SharedStorefront: Decodable, Identifiable, Sendable {
    var id: String { region }
    let region: String
    let version: String?
    let url: URL?
    let matches: Bool
}

private struct SharedOperation: Decodable, Identifiable, Sendable {
    var id: String { "\(action)/\(time)" }
    let action: String
    let state: String
    let time: String
    let remoteState: String?

    var title: String { DeliveryCommandText.operationTitle(action) }

    var status: String { remoteState ?? DeliveryCommandText.operationStatus(state) }
}

private struct ReviewNote: Decodable, Sendable {
    let guideline: String?
    let note: String?
    let assignee: String?
}

private struct PublicationPlan: Decodable, Sendable {
    struct Country: Decodable, Sendable {
        let state: String
        let observed_at: String?
        var label: String {
            ["confirmed": "確認済み", "waiting": "反映待ち", "excluded": "対象外", "unavailable": "確認不能"][state] ?? "未確認"
        }
    }
    let regions: [String]
    let countries: [String: Country]
    let worldwide: Bool
    let issue: String?
}

private struct FocusChoiceKey: EnvironmentKey { static let defaultValue: String? = nil }
extension EnvironmentValues {
    var focusChoice: String? {
        get { self[FocusChoiceKey.self] }
        set { self[FocusChoiceKey.self] = newValue }
    }
}
private struct Arrival: Decodable, Sendable {
    let date: String
    let regions: [String]
    let page: String?
}

private struct AppleDelivery: Decodable, Sendable {
    let summary, next, hold, preferred: String
    let steps: [String]
    let active: Bool
    let automatic: Bool?
    let artifact: String?
    let scopes: [String: String]?
}

private struct AppleReadbackForm: View {
    let release: SharedRelease
    let plan: AppleDelivery
    let busy: Bool
    let openRequest: Int
    let open: () -> Void
    let perform: ([String]) -> Void
    @State private var expanded = false
    @State private var withdrawing = false
    @AccessibilityFocusState private var focused: Bool
    @State private var url = ""
    @State private var version = ""
    @State private var build = ""
    @State private var regions = ""
    @State private var available = ""
    @State private var submitted = ""
    @State private var confirmed = false

    private var reading: String? {
        ["upload": "処理が完了したビルド", "draft": "保存後の下書き", "build_selection": "選択したビルド",
         "submission": "提出後の審査状態"][plan.next]
    }

    private var source: String { url.trimmingCharacters(in: .whitespacesAndNewlines) }
    private var validSource: Bool {
        source.range(of: #"^https://appstoreconnect\.apple\.com/apps/[0-9]+(?:/[A-Za-z0-9_./-]*)?$"#, options: .regularExpression) != nil
            && !source.split(separator: "/").contains { $0 == "." || $0 == ".." }
    }
    private var ready: Bool {
        validSource && version == release.version && build == release.build && (plan.next != "submission" || !submitted.isEmpty)
    }

    private func codes(_ value: String) -> [String] {
        value.uppercased().split { $0.isWhitespace || ",、，".contains($0) }.map(String.init)
    }

    private var regionForm: some View {
        DisclosureGroup("管理画面で読んだ地域を記録") {
            TextField("選択中の国・地域コード（例 JP US）", text: $regions, axis: .vertical)
            TextField("全世界を予定する場合、選択できる全地域コード", text: $available, axis: .vertical)
            Button("読み取った地域を保存して照合") {
                var values = ["regions": codes(regions)]
                if !available.isEmpty { values["available_regions"] = codes(available) }
                if let data = try? JSONEncoder().encode(values) {
                    perform(["record-store-conditions", release.id, "--source", source,
                             "--values-json", String(decoding: data, as: UTF8.self)])
                }
            }.disabled(busy || !validSource || codes(regions).isEmpty)
        }
    }

    var body: some View {
        DisclosureGroup("TransporterとApp Store Connectの画面で進める", isExpanded: $expanded) {
            VStack(alignment: .leading, spacing: 8) {
                Text(plan.summary).bold().textSelection(.enabled).accessibilityFocused($focused)
                if let console = release.console { Link("App Store Connectを開く", destination: console) }
                if let path = plan.artifact { Text(path).textSelection(.enabled) }
                ForEach(Array(plan.steps.enumerated()), id: \.offset) { index, step in
                    Text("\(index + 1). \(step)").textSelection(.enabled)
                }
                Button("入力内容と提出前の確認票を開く…", action: open).disabled(busy)
                if let message = release.region_comparison {
                    Text(message.message + " " + message.france).textSelection(.enabled)
                }
                if !plan.hold.isEmpty { Text(plan.hold).foregroundStyle(Color.warning) }
                if plan.next != "received" {
                    TitledField(title: "対象アプリの管理画面URL（クエリと認証情報を除く）") {
                        TextField("管理画面URL", text: $url).autocorrectionDisabled()
                    }
                    if !source.isEmpty && !validSource {
                        Text("App Store Connectで対象のアプリを開き、/apps/ とApple IDを含むURLを入力してください。")
                            .foregroundStyle(Color.warning)
                    }
                    regionForm
                }
                if let reading, plan.hold.isEmpty {
                    Text(reading).bold()
                    HStack(alignment: .top) {
                        TitledField(title: "画面のバージョン") { TextField("画面のバージョン", text: $version) }
                        TitledField(title: "画面のビルド") { TextField("画面のビルド", text: $build) }
                    }
                    if (!version.isEmpty && version != release.version) || (!build.isEmpty && build != release.build) {
                        Text("対象のバージョンかビルドと一致しません。管理画面で選択中のアプリを確かめてください。")
                            .foregroundStyle(Color.warning)
                    }
                    if plan.next == "submission" {
                        Picker("画面の状態", selection: $submitted) {
                            Text("選択してください").tag("")
                            Text("審査待ち").tag("waiting_for_review")
                            Text("審査中").tag("in_review")
                        }
                    }
                    Toggle("画面を開き直して上記の項目を照合しました", isOn: $confirmed)
                        .disabled(busy || !ready)
                    Button("読み戻した事実だけを保存") {
                        confirmed = false
                        perform(["record-store-state", release.id, plan.next, "--source", source, "--version", version,
                                 "--build", build, "--value", plan.next == "submission" ? submitted : "complete",
                                 "--checked-by", "person"])
                    }.disabled(busy || !confirmed || !ready)
                }
                if plan.next == "submission" {
                    Button("画面提出の承認を取り消す…") { withdrawing = true }
                        .disabled(busy)
                        .alert("未提出を確認して、承認を取り消しますか？", isPresented: $withdrawing) {
                            Button("未提出を確認したので取り消す", role: .destructive) {
                                perform(["apple-screen", release.id, "--withdraw"])
                            }.disabled(busy)
                            Button("やめる", role: .cancel) {}
                        } message: {
                            Text("\(plan.summary)\nこのMacの承認だけを取り消します。提出済みの操作は取り消せません。")
                        }
                }
            }.font(.callout)
        }
        .task(id: openRequest) {
            guard openRequest > 0 else { return }
            expanded = true
            await Task.yield()
            if !Task.isCancelled { focused = true }
        }
        .onChange(of: [url, version, build, submitted, regions, available, plan.summary, plan.hold,
                       plan.artifact ?? "", release.region_comparison?.message ?? "",
                       release.region_comparison?.france ?? ""]) { _, _ in confirmed = false }
        .onChange(of: plan.scopes) { _, _ in confirmed = false }
    }
}

/// Play Consoleの設定自体は変えない。実際に見た値と対象アプリのURLだけをこの版に記録する。
private struct ManagedPublishingForm: View {
    let release: SharedRelease
    let busy: Bool
    let save: ([String], @escaping (String?) -> Void) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var value = ""
    @State private var source = ""
    @State private var error: String?
    private var dirty: Bool { !value.isEmpty || !source.isEmpty }
    private var url: String { source.trimmingCharacters(in: .whitespacesAndNewlines) }
    private var validSource: Bool {
        // 対象アプリと登録したIDの一致は、保存時に配信エンジンが再照合する。
        return url.range(of: ConsoleRegionsInput.source, options: .regularExpression) != nil
            && !url.split(separator: "/").contains { $0 == "." || $0 == ".." }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("「公開の管理」を記録").font(.title2.bold()).accessibilityAddTraits(.isHeader)
            Text("\(release.app)　\(release.platformTitle)　\(release.version)（ビルド \(release.build)）")
            Text("Play Console の「公開の概要」で実際に見た値を選んでください。記録は24時間有効です。ストアの設定変更や審査への提出は行いません。")
            if let console = release.console { Link("Play Consoleを開く", destination: console) }
            Picker("公開の管理", selection: $value) {
                Text("結果を選ぶ").tag("")
                Text("オン").tag("on")
                Text("オフ").tag("off")
            }
            if value == "off" {
                Text("オフのまま提出すると審査後に自動公開されることがあります。").foregroundStyle(Color.warning)
            }
            TitledField(title: "対象アプリの管理画面URL（クエリと認証情報を除く）") {
                TextField("管理画面URL", text: $source).autocorrectionDisabled()
            }
            if !url.isEmpty && !validSource {
                Text("Play Consoleで対象のアプリを開き、/app/ とアプリIDを含む管理画面URLを入力してください。")
                    .foregroundStyle(Color.warning)
            }
            if let error { Text(error).foregroundStyle(Color.danger).textSelection(.enabled) }
            HStack {
                if busy { ProgressView().controlSize(.small).accessibilityLabel("記録中") }
                Spacer()
                CancelEditingButton(dirty: dirty) { dismiss() }
                Button("見た結果を記録") {
                    error = nil
                    save(["record-store-state", release.id, "managed_publishing", "--value", value, "--source", url]) { problem in
                        if let problem { error = problem } else { dismiss() }
                    }
                }
                .buttonStyle(.borderedProminent).tint(.launchTowerFill)
                .disabled(value.isEmpty || !validSource)
                .launchTowerCheckID("managed-publishing-save")
            }
        }
        .padding(22).frame(width: 500)
        .disabled(busy)
        .interactiveDismissDisabled(busy || dirty)
        .tracksUnsavedInput(dirty)
    }
}

private struct SharedRelease: Decodable, Identifiable, Sendable {
    let id: String
    let app: String
    let platform: String
    let version: String
    let build: String
    let track: String?
    let regions: [String]?
    let next: String?
    let phase: String?
    var checks: [SharedCheck]?
    let images: [SharedImage]?
    let capture_history: [ScreenshotRoute.Event]?
    /// 記録が多く、新しいものだけを受け取ったときの全件数。
    let capture_history_total: Int?
    let console: URL?
    let repo: String?
    struct PastReview: Decodable, Sendable { let message: String }
    struct RegionComparison: Decodable, Sendable { let message, france: String }
    let previous_review: PastReview?
    var region_comparison: RegionComparison?
    var apple_screen: AppleDelivery?
    struct DraftSettings: Decodable, Sendable { let play_production: Bool? }
    let draft_settings: DraftSettings?
    var review_note: ReviewNote?
    var operations: [SharedOperation]?
    var testing: SharedTesting?
    var workflow: ReleaseHandoff?
    var readbacks: ReleaseReadbacks?
    let intake: ReleaseIntake?
    var start_checks: [SharedPreflight.Check]?
    var store_conditions: [StoreCondition]?

    var platformTitle: String {
        switch platform {
        case "ios": "iPhone・iPad"
        case "android": track.map { "Google Play · \(["production": "本番", "internal": "内部テスト", "alpha": "クローズドテスト", "closed": "クローズドテスト", "beta": "オープンテスト"][$0] ?? $0)" } ?? "Google Play"
        default: "Mac App Store"
        }
    }

    var arrival: Arrival?
    var publication_plan: PublicationPlan?
    var publicationRegions: [String] { track == "production" ? publication_plan?.regions ?? regions ?? [] : [] }
    var canCheckPublication: Bool { track == "production" && (publication_plan?.worldwide == true || !publicationRegions.isEmpty) }
}

/// 始めたまま追加を終えていないアプリ。`active` は現在の下書き、ほかは控えてある下書き。
struct StartDraft: Decodable, Sendable, Identifiable, Equatable {
    let id, title, repo: String
    let active: Bool
    let draft_revision: String?

    /// 登録の画面を開くときの引数。
    var opening: [String] {
        if !active { return ["--resume-draft", id] }
        return draft_revision.map { ["--revision", $0] } ?? []
    }
}

private struct SharedResponse: Decodable, Sendable {
    let id: String?
    let readbacks: ReleaseReadbacks?
    let releases: [SharedRelease]?
    let start_drafts: [StartDraft]?
    let legacy: [SharedRelease]?
    let error: String?
    let build_stop: BuildStop?
    let message: String?
    let confirmation: String?
    let state: String?
    let changed_inputs: [String]?
    let migrationError: String?
    /// 台帳の自動の控えを作れていないときの知らせ。
    let ledger_warning: String?
    let checks: [SharedCheck]?
    let testing: SharedTesting?
    let preflight: SharedPreflight?
    let environment: [SharedPreflight.Check]?
    let intake: ReleaseIntake?
    let resume: Resumed?
    let approval_packet: ReleaseApprovalPacket?
    let test_workflow: [HandoffStep]?
    let go: GoReport?
    /// 次のバージョンを追加したときの報告。新しいバージョンの ID だけを読む。
    let update: Updated?

    /// 形が違っても、ほかの応答の読み取りを止めない。
    struct Updated: Decodable, Sendable {
        let id: String?

        private enum Key: String, CodingKey { case id }

        init(from decoder: Decoder) throws {
            id = try? (try? decoder.container(keyedBy: Key.self))?.decode(String.self, forKey: .id)
        }
    }

    /// 失敗したビルドの出力を残した場所。
    struct BuildStop: Decodable, Sendable {
        let log: String?
    }

    struct Resumed: Decodable, Sendable {
        let id: String
        let apple_screen: AppleDelivery?
        let region_comparison: SharedRelease.RegionComparison?
        let workflow: ReleaseHandoff?
        let readbacks: ReleaseReadbacks?
        let checks: [SharedCheck]?
        let local_issue: String?
        let message: String?
        let progress: [Progress]?
        let environment: [SharedPreflight.Check]?
        let store_conditions: [StoreCondition]?
        let publication_plan: PublicationPlan?
        let testing: SharedTesting?
        let operations: [SharedOperation]?
        struct Progress: Decodable, Sendable {
            let check, outcome, device: String?
            let message: String?
            let log: String?
        }
    }
}

private struct SharedPreflight: Decodable, Sendable {
    struct Check: Decodable, Identifiable, Sendable {
        var id: String { name }
        let name: String
        let title: String
        let state: String
        let message: String
        let outcome: String?
        let observed_at: String?

        var status: String {
            switch outcome {
            case "reference_present", "credential_present": return "設定あり"
            case "reference_missing": return "認証の設定なし"
            case "credential_unavailable": return "このMacで未設定"
            case "sign_in_required": return "認証の更新が必要"
            case "none": return "端末なし"
            case "disconnected": return "未接続"
            case "unreadable": return "読み取り不可"
            case "simulator": return "シミュレータのみ"
            case "available": return "実機あり"
            case "na": return "該当なし"
            default: break
            }
            return switch state {
            case "pass": "確認済み"
            case "blocked": "要対応"
            case "stale": "再確認"
            default: "未確認"
            }
        }
    }

    let app: String
    let bundle: String
    let version: String
    let build: String
    let track: String
    let console: URL
    let checks: [Check]
    let store_conditions: [StoreCondition]?
}

@MainActor
struct SharedDeliveryView: View {
    let workspace: URL
    @ObservedObject var delivery: DeliveryStore
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Binding var startAdding: Bool
    /// この起動で開発者アカウントを聞き終えたか。「あとで」を記録できなくても、続けて二度は聞かない。
    @Binding var accountAsked: Bool
    let openMac: (DeliveryProject.ID?) -> Void
    let newMacProject: () -> Void
    let openOnboarding: () -> Void
    let openSample: () -> Void
    @State private var showDetails = false
    @Environment(\.focusChoice) private var focusChoice
    /// 打ち上げをもう一度見た回数。
    @State private var replay = 0
    /// どの状態まで見たか。前に見たときからの変化を出すために使う。
    @State private var flightSeen: FlightSeen
    /// この起動で、もう自動で始めた点検。
    @State private var autoChecked: Set<[String]> = []
    @State private var selectionNote: String?
    @State private var scopeFilter = "すべて"
    @State private var dates = [String: Date]()
    private var location: String { "release-view." + workspace.standardizedFileURL.path }
    private func restoreSelection() {
        let last = selectedID ?? UserDefaults.standard.string(forKey: location)
        if let last, releases.contains(where: { $0.id == last }) { selectedID = last }
        else {
            // 知らせるのも、覚えた選択を消すのも、一覧を読めたときだけ。読めなかったときは前回の選択を覚えたままにする。
            if last != nil, listLoad.attempted, listLoad.failure == nil {
                if releases.isEmpty {
                    // 選び直すものがない。次に追加したアプリを選べるように、覚えた選択を消す。
                    UserDefaults.standard.removeObject(forKey: location)
                    selectionNote = nil
                } else {
                    selectionNote = "前回選んでいたバージョンが一覧にありません。一覧から選び直してください。"
                }
            }
            // 台帳の登録順の先頭は、古いテスト版のことがある。一覧で最初に見える版から始める。
            selectedID = last == nil ? makeListIndex().firstRelease(sectioned: sort == .status) ?? releases.first?.id : nil
        }
    }

    /// 古い出力に鍵がない場合も、依頼文などの内容は保存せず、この作業だけを識別する。
    private func handoffKey(_ release: SharedRelease, phase: String?, next: Journey.Next?) -> String {
        guard let next else { return "" }
        if let key = next.handoff_key, !key.isEmpty { return key }
        guard let ask = next.ask, !ask.isEmpty else { return "" }
        return ReleaseMonitor.handoffKey(location, release.id, phase ?? "", next.code, next.device ?? "",
                                         next.reason ?? "", ask.text ?? "", ask.folder ?? "")
    }

    /// 一覧で誰の番として並べるか。工程を読めないものは、状況の色で分ける。
    private func turn(_ key: ReleaseListKey, _ item: ListItem,
                      handoffStates: [String: SimpleStatus.Handed]) -> ReleaseTurn {
        if case .release(let release) = item, let workflow = release.workflow, let phase = workflow.default_phase,
           let step = Self.orderedSteps(release, phase: phase).next {
            let request = handoffStates.isEmpty ? "" : handoffKey(release, phase: phase, next: workflow.journey?[phase]?.next)
            let owner = step.category == "device_wait" ? "tester" : step.owner
            return ReleaseTurn(code: step.code, owner: owner, state: step.state, category: step.category,
                               arranged: handoffStates[request] == .arranged,
                               heldQA: release.testing?.coverage?.counts?.held ?? 0)
        }
        switch key.tone {
        case .published, .tested: return .done
        case .waiting: return .elsewhere
        default: return .mine
        }
    }

    /// ウインドウ全体の知らせ。シンプル表示と詳細表示のどちらにも、同じ1つの欄に出す。
    @ViewBuilder private var continuity: some View {
        // 見ているアプリの作業は、シンプル表示の題名が言っている。最初の読み込みは、中央が言っている。
        let told = releases.isEmpty || simpleRelease.map { SimpleStatus.concerns(activity?.arguments, release: $0.id) } == true
        let running: JourneyActivity? = busy && !told ? activity.flatMap { $0.state == .running ? $0 : nil } : nil
        let reading = lanes[WorkLane.list]?.busy == true && !releases.isEmpty && !simple && running == nil
        // 一覧が見えているときは、行が言っている。
        let others = simpleRelease != nil && !showList ? otherWork : []
        // 一覧が手元にないまま読めなかったときは、中央の「アプリ一覧を読み込めません」が正本。ここには重ねない。
        let stale: String? = releases.isEmpty ? nil : listLoad.staleNotice
        let pendingStart = !registered.isEmpty && lanes[WorkLane.list]?.busy != true && !registered.contains { id in releases.contains { $0.id == id } } && listLoad.failure == nil && stale == nil
        if pendingStart || selectionNote != nil || stale != nil || running != nil || reading || !others.isEmpty {
            VStack(alignment: .leading, spacing: 6) {
                if pendingStart {
                    HStack(alignment: .firstTextBaseline) {
                        Text("追加したバージョンが一覧に出ていません。一覧を読み直して点検を始めます。")
                        Button("一覧を読み直す") { perform(["list"]) }
                    }
                }
                if let selectionNote { Text(selectionNote) }
                if let stale {
                    HStack(alignment: .firstTextBaseline) {
                        Text(stale)
                            .textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
                        Button("一覧を読み直す") { perform(["list"]) }
                    }
                }
                if let running {
                    let rest = "終わると、このアプリの次の操作を始められます。ほかのアプリは進められます。"
                    Text([runningTarget(running), running.text, rest].compactMap { $0 }.joined(separator: "　"))
                } else if reading {
                    // 裏の読み直し。終わった操作の文を、動いているように見せない。
                    Text("一覧を読み直しています。")
                }
                if !others.isEmpty {
                    Text("ほかに進めているアプリ　" + others.joined(separator: "、")).launchTowerCheckID("other-work")
                }
            }
            .font(.callout)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 16)
            .padding(.vertical, 8)
        }
    }

    /// 見ていないアプリで動いている作業。「名前（いまの部分）」の並び。
    private var otherWork: [String] {
        working.subtracting([laneKey, WorkLane.list, WorkLane.shared]).sorted().compactMap { app in
            guard let release = releases.first(where: { HandsFreeRun.app(of: $0.id) == app }), let lane = lanes[app] else { return nil }
            return "\(aliases[release.id] ?? release.app)（\(SimpleStatus.workingTitle(lane.activity?.arguments, stage: lane.stage, release: release.id))）"
        }
    }

    /// 一覧の行に出す、そのバージョンの作業。動いていなければ nil。
    private func workingStatus(_ release: SharedRelease) -> (label: String, symbol: String, tone: ReleaseTone)? {
        let app = HandsFreeRun.app(of: release.id)
        guard let lane = lanes[app], lane.busy, SimpleStatus.concerns(lane.activity?.arguments, release: release.id),
              lane.activity?.arguments.first != "go" || handsFree(release, toStore: false).targets.contains(release.id) else { return nil }
        let waiting = SimpleStatus.waits(lane.stage?.name)
        return (SimpleStatus.workingTitle(lane.activity?.arguments, stage: lane.stage, release: release.id),
                waiting ? "hourglass" : "arrow.triangle.2.circlepath", waiting ? .waiting : .preparing)
    }

    /// 知らせや結果に出す、バージョンの名前。管理用の ID は出さない。
    private func releaseName(_ id: String, app: Bool = true) -> String {
        guard let release = releases.first(where: { $0.id == id }) else { return GoReport.scope(id) }
        let scope = "\(release.platformTitle)　\(release.version)（ビルド \(release.build)）"
        return app ? "\(aliases[release.id] ?? release.app)　\(scope)" : scope
    }

    /// 実行中の操作の対象。見ているバージョンそのものなら省く（名前は画面の上に出ている）。
    private func runningTarget(_ activity: JourneyActivity) -> String? {
        if let id = activity.release { return id == selectedID ? nil : releaseName(id) }
        guard activity.arguments.first == "go", let app = activity.arguments.dropFirst().first else { return nil }
        if let selectedID, HandsFreeRun.app(of: selectedID) == app { return nil }
        return releases.first { HandsFreeRun.app(of: $0.id) == app }.map { aliases[$0.id] ?? $0.app }
    }

    /// 関心に合わせた1行。点検の結果があるときだけ出す。
    private func focusLine(_ release: SharedRelease, inSimple: Bool) -> String? {
        guard !busy, reports[release.id] != nil, let focusChoice, let checks = release.checks, !checks.isEmpty else { return nil }
        if focusChoice == "checks" {
            let open = checks.filter { !["pass", "not_applicable"].contains($0.state) }.count
            if open == 0 { return "合格していない項目はありません。" }
            return "まだ合格していない項目が\(open)件あります。" + (inSimple ? "「詳細」で見られます。" : "")
        }
        // シンプル表示では、題名が同じ工程を言っている。もう一度は言わない。
        guard !inSimple, let step = Self.orderedSteps(release, phase: currentPhase(release)).next else { return nil }
        return (focusChoice == "starting" ? "まずここから: " : "いまの工程: ") + stepTitle(step)
    }

    /// 自動で進めた後の、バージョンごとの点検の結果。詳細表示の「次にすること」の下に置く。
    /// 見出しは固定にする。次の一手は「次にすること」の1つだけ。
    @ViewBuilder private func goResults(_ release: SharedRelease) -> some View {
        if !busy, reports[release.id] != nil {
            if let line = focusLine(release, inSimple: false) { Text(line).font(.callout).foregroundStyle(Color.subtle) }
            DisclosureGroup("点検の結果を見る") {
                ScrollView {
                    VStack(alignment: .leading, spacing: 8) {
                        let ids = handsFree(release, toStore: false).targets
                        ForEach(ids, id: \.self) { id in
                            if let row = reports[id] {
                                Text(releaseName(id, app: false) + (row.reasons.isEmpty ? "　停止理由の報告なし" : "　要確認")).bold()
                                ForEach(Array((row.reasons + (row.details ?? [])).enumerated()), id: \.offset) { line in
                                    Text(line.element).textSelection(.enabled)
                                }
                                Button("このバージョンだけ再点検…") {
                                    var run = handsFree(release, toStore: false)
                                    run.only = id
                                    storeRun = run
                                }
                            }
                        }
                    }.frame(maxWidth: .infinity, alignment: .leading)
                }.frame(maxHeight: 175)
            }
        }
    }
    @State private var testEntry: TestEntryTarget?
    /// 変わるたびに版を上げ、一覧の並べ替え・絞り込みをやり直させる（変更の経路ごとに上げ忘れないように）。
    @State private var releases: [SharedRelease] = [] {
        didSet { releasesRevision &+= 1 }
    }
    @State private var selectedID: String?
    /// 動いている作業と、直前の結果。アプリごとに分けるので、1つのアプリの作業中も、ほかのアプリを進められる。
    @State private var lanes: [String: Lane] = [:]
    /// 記録が変わった回数。操作の前に読み始めた一覧を、操作の後の表示に重ねないために使う。
    @State private var recordRevision = 0
    /// 一覧を読めるたびに増やす。追加した版の開始と、通知から開く版の選択に使う。
    @State private var listRevision = 0
    @State private var staleReads = 0
    @State private var listLoad = ListLoadState()
    /// 一覧を読めなかったときに message へ出した文。自動の読み直しで読めたら、この文だけを消す。
    @State private var listFailureNote: String?
    @State private var pending: Approval?
    @State private var managedRelease: SharedRelease?
    @State private var review: InlineReview?

    private struct InlineReview {
        let releaseID: String
        let local: ReleaseApprovalPacket
        var confirmation: Approval?
        var playDetails = false
    }
    /// 確認結果を記録するシート。開いた時点のバージョンに固定する（開いている間に選択が変わっても、記録先は変えない）。
    @State private var evidenceTarget: EvidenceTarget?
    @State private var evidenceCheck = "account"
    @State private var evidenceNote = ""
    @State private var evidenceReference = ""
    /// 保存を断られた理由。入力は残したまま、シートの中に出す。
    @State private var evidenceError: String?
    /// 確認結果の記録を保存している間。一覧の読み直しでは立てない。
    @State private var savingEvidence = false

    private struct EvidenceTarget: Identifiable {
        let id: String
    }
    @State private var publicationSelection = Set<String>()
    @State private var publicationOutcome = ""
    @State private var consoleRegions = ""
    @State private var consoleSource = ""
    @State private var preflightID: String?
    @State private var preflightReport: SharedPreflight?
    @State private var showPreflight = false
    @State private var preflightError: String?
    @State private var selectedPhase: String?
    /// シンプル表示の特定の項目から詳細へ移った間だけ有効。手動で選んだ工程とは別に持つ。
    @State private var linkedPhase: String?
    @State private var deviceRead: DeviceRead?
    @State private var recordError: String?
    @State private var deviceAlias = ""
    @State private var deviceIdentifier = ""
    @State private var deviceMode = "connected"
    @State private var appVersion = ""
    @State private var appBuild = ""
    @State private var appEvidence = ""
    @State private var findingReview: FindingReview?
    @State private var buildWait = 10
    @State private var findingOutcome = "not_applicable"
    @State private var findingReason = ""
    @State private var findingEvidence = ""

    @State private var acceptedRisk = false
    private struct FindingReview: Identifiable {
        let riskConfirmation: String?
        let id: String
        let release: String
        let title: String
    }
    @State private var editingIntake: IntakePresentation?
    @State private var intakeError: String?
    @State private var packetIsPlay = false
    @State private var packetID: String?
    @State private var packetAction = "submit"
    @State private var approveAutoPublication = false
    @State private var packetReport: ReleaseApprovalPacket?
    @State private var packetError: String?
    @State private var showPacket = false
    @State private var pagesRelease: SharedRelease?
    @State private var feedback: SharedRelease?
    @State private var feedbackError: String?
    @State private var feedbackResult: String?
    @State private var showPractice = false
    @AppStorage("practice.common.v1") private var practicePhase: DeliveryPractice = .check
    @State private var addAfterPractice = false
    @State private var showStartGuide = false
    @State private var showDeveloper = false
    /// 開発者アカウントを最初の案内として開いているか。
    @State private var firstDeveloper = false
    /// 開発者アカウントを閉じたら、アプリの追加へ進む。
    @State private var addAfterDeveloper = false
    @State private var checkingDeveloper = false
    /// 追加の途中のアプリ。一覧を読むたびに入れ替える。
    @State private var startDrafts: [StartDraft] = []
    /// 消す前の確認を待っている、控えてある途中の回答。
    @State private var draftDiscard: StartDraftDiscard.Ask?
    /// 登録の画面を開くときの引数。閉じたら空に戻す。
    @State private var startOpening: [String] = []
    @State private var storeIdsApp: StoreIdsTarget?
    @State private var missingApp: StoreIdsTarget?
    @State private var aliases: ReleaseAliases
    @State private var aliasTarget: AliasTarget?
    @State private var order: ReleaseOrder
    @State private var query = ""
    @AppStorage("releaseSort") private var sort = ReleaseSort.manual
    @State private var icons: [String: NSImage] = [:]
    @State private var releasesRevision = 0
    @State private var cachedVisibleItems: [(id: String, item: ListItem)] = []
    @State private var listIndex = ListIndex()
    @AppStorage("showJourneyRail") private var showJourney = true
    /// 表示をまだ選んでいないときはシンプル表示。保存済みの選択を優先する。
    @AppStorage("simpleStatus") private var simple = true
    /// シンプル表示で、アプリ一覧の列を出している。起動した直後は出しておく。
    @State private var showList = true
    /// Store only the opaque per-input key and a local handoff state.
    @AppStorage("handoffStates.v1") private var handoffData = Data()
    // クリップボードが書き換わっても、依頼の進捗は変えない。
    @State private var recentCopy: (key: String, change: Int)?
    private var handoffs: SimpleStatus.Handoffs { SimpleStatus.Handoffs(handoffData) }
    /// 追加した直後の版。一覧に出たら選んで、自動の作業を始める。
    @State private var registered: [String] = []
    /// ストアの下書きまで進める前の確認。
    @State private var updateTarget: SharedRelease?
    /// 質問に答えて進める画面で開く、アプリかバージョン。
    @State private var soloTarget: StoreIdsTarget?
    @State private var reports = [String: GoReport.Release]()
    @State private var storeRun: HandsFreeRun?
    /// ストアの処理や審査を待つ間、状態を自動で読み取る。本人がオンにしたときだけ。
    @ObservedObject private var monitor = ReleaseMonitor.shared
    /// 保存した承認で送る前の確認。
    @State private var storedApproval: StoredApprovalConfirmation?
    /// ストアに保存する操作（下書き・ビルド・審査の下書き）の前の確認。
    @State private var storeSave: StoreSaveConfirmation?
    /// 画面とブラウザを、どのアプリの作業が使っているか。
    @StateObject private var claims = ClaimBoard()

    /// 1つのアプリの作業の状態。
    @MainActor @Observable fileprivate final class Lane {
        var busy = false
        var message: String?
        /// 「ストアの状態を確認」などで、確かめられずに終わったときの結果の文。同じ文が出ている間だけ、失敗として見せる。
        var unconfirmedNote: String?
        /// message と buildLog がどの版の操作の結果か。版を問わない操作では nil。
        var messageRelease: String?
        var buildLog: String?
        /// 動いている操作の、いまの部分（配信エンジンの途中の知らせ）。操作が終わると消す。
        var stage: SimpleStatus.Stage?
        var activity: JourneyActivity?
        /// 実行中の呼び出しを「中止」で止めるための手がかり。
        var runningControl: LaunchTowerCallControl?
        var cancelling = false
    }

    private func lane(_ key: String) -> Lane {
        if let lane = lanes[key] { return lane }
        let lane = Lane()
        lanes[key] = lane
        return lane
    }

    /// 見ているアプリ。画面に出す作業の状態と結果は、いつもこのアプリのもの。
    private var laneKey: String { selectedID.map(HandsFreeRun.app(of:)) ?? WorkLane.shared }
    private var working: Set<String> { Set(lanes.filter { $0.value.busy }.keys) }
    /// 見ているアプリの作業中か、すべてのアプリを点検し直している間。ほかのアプリの作業と一覧の読み直しは含めない。
    private var busy: Bool { !WorkLane.canStart(laneKey, working: working, everyApp: everyApp) }
    private var everyApp: Bool { lanes[WorkLane.shared].map { $0.busy && $0.activity?.arguments == ["prepare"] } ?? false }
    private var sharedBusy: Bool { lanes[WorkLane.shared]?.busy == true }
    private var activity: JourneyActivity? { lanes[laneKey]?.activity ?? (everyApp ? lanes[WorkLane.shared]?.activity : nil) }
    private var stage: SimpleStatus.Stage? { lanes[laneKey]?.stage }
    private var buildLog: String? { lanes[laneKey]?.buildLog }
    private var runningControl: LaunchTowerCallControl? {
        lanes[laneKey]?.runningControl ?? (everyApp ? lanes[WorkLane.shared]?.runningControl : nil)
    }
    private var cancelling: Bool { lanes[laneKey]?.cancelling == true || (everyApp && lanes[WorkLane.shared]?.cancelling == true) }
    private var message: String? {
        get { lanes[laneKey]?.message }
        nonmutating set { lane(laneKey).message = newValue }
    }
    private var messageRelease: String? {
        get { lanes[laneKey]?.messageRelease }
        nonmutating set { lane(laneKey).messageRelease = newValue }
    }
    private var unconfirmedNote: String? { lanes[laneKey]?.unconfirmedNote }

    /// 見ているアプリの作業だけを止める。
    private func cancelRunning() {
        let lane = lane(lanes[laneKey]?.busy == true || !everyApp ? laneKey : WorkLane.shared)
        lane.cancelling = true
        lane.runningControl?.cancel()
    }
    /// 実行中に来た一覧の読み直しの予約。
    @State private var listQueue = ListReloadQueue()
    /// 最後に一覧を読んだときの記録の目印。アプリに戻ったときに変わっていれば読み直す（CLI での記録を反映する）。
    @State private var listedStamp: WorkspaceDatabaseStamp?
    /// 最初の配置が決まってから現在地を出す。出すのが早いと、オンボーディング直後に3列目が窓の右へはみ出す。
    @State private var railReady = false
    @State private var jump = Jump()
    /// 現在地から移動した直後だけ強調する見出しの ID。
    @State private var highlighted: String?

    /// 読み込み中は進行表示を現在地に出すので残し、案件がないと分かったら出さない。
    private var hasRail: Bool { !listLoad.attempted || !releases.isEmpty }

    private var listPlaceholder: ListLoadState.Placeholder {
        listLoad.placeholder(hasReleases: !releases.isEmpty, hasProjects: !delivery.workspace.projects.isEmpty)
    }

    /// 現在地パネルから中央への移動先。
    private struct Jump: Equatable {
        var target = ""
        var step: String?
        var request = 0
    }

    private struct TestEntryTarget: Identifiable {
        var id: String { "\(release)/\(stage.rawValue)/\(device ?? "")" }
        let release: String
        let stage: TestStage
        let device: String?
    }

    private struct StoreIdsTarget: Identifiable {
        let id: String
    }

    private struct AliasTarget: Identifiable {
        let id: String
        let name: String
    }

    private struct IconSource: Hashable {
        let folder: String
        let platform: String
        var key: String { "\(platform):\(folder)" }
    }

    init(workspace: URL, delivery: DeliveryStore, startAdding: Binding<Bool>, accountAsked: Binding<Bool> = .constant(false),
         openMac: @escaping (DeliveryProject.ID?) -> Void,
         newMacProject: @escaping () -> Void, openOnboarding: @escaping () -> Void, openSample: @escaping () -> Void) {
        self.workspace = workspace
        self.delivery = delivery
        _startAdding = startAdding
        _accountAsked = accountAsked
        self.openMac = openMac
        self.newMacProject = newMacProject
        self.openOnboarding = openOnboarding
        self.openSample = openSample
        _aliases = State(initialValue: ReleaseAliases(url: workspace.appendingPathComponent("list-aliases.json")))
        let saved = ReleaseOrder(url: workspace.appendingPathComponent("list-order.json"))
        _order = State(initialValue: saved)
        _flightSeen = State(initialValue: FlightSeen(url: workspace.appendingPathComponent("flight-progress.json")))
        // 並べ方をまだ選んでいなければ、あなたの番を先に出す。自分で並べた人の並びは変えない。
        _sort = AppStorage(wrappedValue: saved.ids.isEmpty ? .status : .manual, "releaseSort")
    }

    private var iconSources: Set<IconSource> {
        Set(releases.compactMap { release in release.repo.map { IconSource(folder: $0, platform: release.platform) } }
            + delivery.workspace.projects.map { IconSource(folder: $0.folder, platform: "macos") })
    }

    private func loadIcons() async {
        let sources = iconSources
        let found = await Task.detached(priority: .utility) {
            sources.compactMap { source -> (String, String)? in
                AppIconFinder.find(folder: source.folder, platform: source.platform).map { (source.key, $0.path) }
            }
        }.value
        icons = await ThumbnailCache.shared.loadBatch(items: found, maxPixelSize: 256)
    }

    private func status(_ release: SharedRelease) -> (label: String, symbol: String, tone: ReleaseTone) {
        if let workflow = release.workflow, let phase = workflow.default_phase, let flight = workflow.flight?[phase] {
            return (SimpleStatus.plainState(flight.label), flight.symbol, ReleaseTone(flightState: flight.state, label: flight.label))
        }
        return ("状況を読み取れません", "questionmark.circle", .attention)
    }

    private func status(_ project: DeliveryProject) -> (label: String, symbol: String, tone: ReleaseTone) {
        let tone = ReleaseTone(progress: project.phase)
        let symbol = switch tone {
        case .published: "sparkles"
        case .attention: "exclamationmark.circle.fill"
        case .waiting: "clock"
        case .approval: "flag.fill"
        default: "wrench.and.screwdriver"
        }
        return (project.phase.title, symbol, tone)
    }

    /// 別名があるときは、元のアプリ名を対象の行に残す。
    private func row(id: String, app: String, detail: String, source: IconSource?,
                     status: (label: String, symbol: String, tone: ReleaseTone), flight: Flight? = nil,
                     change: String? = nil, lastStore: String? = nil) -> ReleaseRow {
        ReleaseRow(name: aliases[id] ?? app, detail: aliases[id] == nil ? detail : "\(app) · \(detail)",
                   icon: source.flatMap { icons[$0.key] }, seed: id, status: status, parts: lastStore != nil || ["launched", "confirming"].contains(flight?.state) ? [] : flight?.parts ?? [],
                   change: change, lastStore: lastStore)
    }

    /// 一覧の行に出す発射台。
    private func listFlight(_ release: SharedRelease) -> (key: String, flight: Flight)? {
        guard let phase = release.workflow?.default_phase, let flight = release.workflow?.flight?[phase] else { return nil }
        return (Self.seenKey(release.id, phase), flight)
    }

    /// 配信案件と Mac 専用の案件を、同じ並びで扱う。
    private enum ListItem {
        case release(SharedRelease)
        case project(DeliveryProject)
    }

    private var listItems: [(key: ReleaseListKey, item: ListItem)] {
        func key(id: String, app: String, detail: String, version: String, build: String,
                 status: (label: String, symbol: String, tone: ReleaseTone), cleared: Bool = false,
                 asksIntake: Bool = false, lineage: String = "") -> ReleaseListKey {
            ReleaseListKey(id: id, name: aliases[id] ?? app,
                           text: [aliases[id] ?? "", app, detail, status.label].joined(separator: " "),
                           version: version, build: build, tone: status.tone, cleared: cleared,
                           asksIntake: asksIntake, lineage: lineage)
        }
        return releases.map { release in
            (key(id: release.id, app: release.app, detail: detail(release), version: release.version,
                 build: release.build, status: status(release), cleared: cleared(release), asksIntake: asksIntake(release),
                 lineage: SimpleStatus.app(of: release.id) + "/" + release.platform), .release(release))
        } + delivery.workspace.projects.map { project in
            (key(id: project.id.uuidString, app: project.name, detail: detail(project), version: project.scope.version,
                 build: "", status: status(project)), .project(project))
        }
    }

    /// 審査を通過し、公開前の点検が残っているか。
    private func cleared(_ release: SharedRelease) -> Bool {
        guard let workflow = release.workflow, let phase = workflow.default_phase else { return false }
        return (workflow.journey?[phase]?.next?.before_publish ?? 0) > 0
    }

    private func asksIntake(_ release: SharedRelease) -> Bool {
        Self.orderedSteps(release, phase: release.workflow?.default_phase).intake
    }

    /// 最初の質問が残る版で、ストアを最後に読めた記録。今の状態とは言わず、読んだ日を添える。
    private func lastStoreNote(_ release: SharedRelease) -> String? {
        guard asksIntake(release) else { return nil }
        let rows = (release.readbacks?.history ?? []).filter {
            ["test_store", "production_store"].contains($0.kind) && ($0.release_id ?? release.id) == release.id
                && $0.outcome == "observed"
        }
        // いちばん新しい記録だけを使う。別のビルドや「見つからない」の記録の後に、古い状態を出さない。
        guard let last = rows.max(by: { $0.observed_at < $1.observed_at }), let state = last.state,
              (last.build ?? last.versionCode ?? release.build) == release.build else { return nil }
        return SimpleStatus.lastStore(state: state, observedAt: last.observed_at, platform: release.platform,
                                      test: last.kind == "test_store", source: last.source)
    }

    private func detail(_ release: SharedRelease) -> String {
        "\(release.platformTitle) · \(release.version) (\(release.build))" + (release.testing?.coverage?.rowNote.map { " · " + $0 } ?? "") + (dates[release.id].map { " · 確認 " + $0.formatted(date: .abbreviated, time: .omitted) } ?? "")
    }

    private func detail(_ project: DeliveryProject) -> String {
        ["Mac App Store", project.scope.version].filter { !$0.isEmpty }.joined(separator: " · ")
    }

    /// 提出と公開の確認のチェックに出す対象。管理用の ID ではなく、確認票と同じアプリ名・配信先・バージョン・ビルドで示す。
    private func sendTarget(_ id: String) -> String {
        guard let release = releases.first(where: { $0.id == id }) else { return id }
        return "\(release.app)　\(release.platformTitle)　\(release.version)（ビルド \(release.build)）"
    }

    private struct ArrangeTrigger: Equatable {
        let releasesRevision: Int
        let projects: [DeliveryProject]
        let aliases: [String: String]
        let order: [String]
        let sort: ReleaseSort
        let dates: [String: Date]
        let handoffData: Data
    }

    private var arrangeTrigger: ArrangeTrigger {
        ArrangeTrigger(releasesRevision: releasesRevision, projects: delivery.workspace.projects,
                       aliases: aliases.values, order: order.ids, sort: sort, dates: dates, handoffData: handoffData)
    }

    /// 操作の対象は ID で結び付ける。検索・絞り込みで並び順や担当を作り直さない。
    private struct ListIndex {
        var ordered: [ReleaseListKey] = []
        var items: [String: ListItem] = [:]
        var turns: [String: ReleaseTurn] = [:]

        func visible(query: String, scope: String) -> [(id: String, item: ListItem)] {
            let keys = ReleaseListArrangement.filter(ordered, query: query) { key in
                scope == "すべて" || turns[key.id]?.heading == scope
            }
            return keys.compactMap { key in items[key.id].map { (key.id, $0) } }
        }

        /// 一覧で最初に見える版。区分けして並べているときは、区分けの順に見る。
        func firstRelease(sectioned: Bool) -> String? {
            let shown = sectioned ? ReleaseTurn.allCases.flatMap { turn in ordered.filter { turns[$0.id] == turn } } : ordered
            return shown.first { if case .release = items[$0.id] { true } else { false } }?.id
        }
    }

    private func makeListIndex() -> ListIndex {
        let items = listItems
        let byID = Dictionary(items.map { ($0.key.id, $0.item) }, uniquingKeysWith: { first, _ in first })
        let all = ReleaseListArrangement.arrange(items.map(\.key), query: "", sort: sort, order: order.ids, dates: dates)
        let states = handoffs.byKey
        let turns = Dictionary(items.map { ($0.key.id, turn($0.key, $0.item, handoffStates: states)) },
                               uniquingKeysWith: { first, _ in first })
        return ListIndex(ordered: all, items: byID, turns: turns)
    }

    private func recomputeArranged() {
        let fresh = makeListIndex()
        listIndex = fresh
        cachedVisibleItems = fresh.visible(query: query, scope: scopeFilter)
    }

    /// 絞り込み中や読み込めていないときは一部しか見えないので、並べ替えは全件が見えるときだけ。
    private var canReorder: Bool {
        scopeFilter == "すべて" && sort == .manual && query.trimmingCharacters(in: .whitespaces).isEmpty
            && !(releases.isEmpty && listLoad.failure != nil)
    }

    private func move(from offsets: IndexSet, to destination: Int) {
        // ほかのウインドウで並びが変わっていたら、古い並びで上書きせず、読み直した並びを見せる。
        if order.refresh() {
            messageRelease = nil
            message = "ほかのウインドウで並び順が変わっていたので、読み直しました。もう一度動かしてください。"
            return
        }
        var ids = listIndex.ordered.map(\.id)
        ids.move(fromOffsets: offsets, toOffset: destination)
        if !order.set(ids) {
            messageRelease = nil
            message = "並び順を保存できませんでした。保存先を確認してください。"
        }
    }

    @ViewBuilder private func listRow(_ id: String, _ item: ListItem) -> some View {
        switch item {
        case .release(let release):
            Button {
                selectedID = release.id
                showList = false
            } label: {
                row(id: id, app: release.app, detail: detail(release),
                    source: release.repo.map { IconSource(folder: $0, platform: release.platform) },
                    status: workingStatus(release) ?? status(release), flight: listFlight(release)?.flight,
                    change: listFlight(release).flatMap { flightSeen.change($0.key, to: $0.flight.snapshot) },
                    lastStore: lastStoreNote(release))
            }
            .buttonStyle(.plain)
            .tag(release.id)
            .contextMenu {
                ForEach([0, 1, 3, 7], id: \.self) { day in
                    Button(day == 0 ? "今日確認する" : "\(day)日後に確認する") {
                        dates[id] = Calendar.current.date(byAdding: .day, value: day, to: Date())
                    }
                }
                if dates[id] != nil { Button("確認日を外す") { dates[id] = nil } }
                Divider()
                rowMenu(id: id, app: release.app)
            }
            .launchTowerCheckID("release-\(release.id)")
        case .project(let project):
            Button { openMac(project.id) } label: {
                row(id: id, app: project.name, detail: detail(project),
                    source: IconSource(folder: project.folder, platform: "macos"), status: status(project))
            }
            .buttonStyle(.plain)
            .contextMenu { rowMenu(id: id, app: project.name) }
        }
    }

    @ViewBuilder private func rowMenu(id: String, app: String) -> some View {
        Button("別名を付ける…") { aliasTarget = AliasTarget(id: id, name: app) }
        if canReorder {
            if let index = listIndex.ordered.firstIndex(where: { $0.id == id }) {
                Divider()
                Button("上へ移動") { move(from: [index], to: index - 1) }.disabled(index == 0)
                Button("下へ移動") { move(from: [index], to: index + 2) }.disabled(index == listIndex.ordered.count - 1)
            }
        }
    }

    private var listTools: some View {
        HStack(spacing: 8) {
            HStack(spacing: 6) {
                Image(systemName: "magnifyingglass").foregroundStyle(Color.subtle).accessibilityHidden(true)
                TextField("アプリ名・状況で検索", text: $query)
                    .textFieldStyle(.plain)
                    .accessibilityLabel("アプリを検索")
                if !query.isEmpty {
                    Button("検索を消す", systemImage: "xmark.circle.fill") { query = "" }
                        .labelStyle(SquareIconLabel()).buttonStyle(.borderless).tint(.secondary)
                }
            }
            .padding(.horizontal, 8)
            .frame(minHeight: 28)
            .background(.quaternary, in: RoundedRectangle(cornerRadius: 8))
            Menu {
                Picker("並べ替え", selection: $sort) {
                    ForEach(ReleaseSort.allCases, id: \.self) { choice in
                        if choice != .checkDate || !releases.isEmpty || sort == .checkDate {
                            Text(choice.title).tag(choice)
                        }
                    }
                }
                .pickerStyle(.inline)
                if sort == .manual { Text("行をドラッグするか、右クリックで移動します") }
            } label: {
                Label("並べ替え", systemImage: "arrow.up.arrow.down")
            }
            .labelStyle(.iconOnly)
            .fixedSize()
            .tint(.primary)
            .help("並べ替え：\(sort.title)")
        }
    }

    private struct IntakePresentation: Identifiable {
        var id: String { intake.id }
        let intake: ReleaseIntake
        let scope: String
        let platform: String
    }

    private struct DeviceRead: Identifiable {
        let initialAlias: String
        let id: String
        let phase: String
    }

    private struct Approval: Identifiable {
        var id: String { digest }
        let arguments: [String]
        let digest: String
        let text: String
        /// 承認するものの中身。確認票と同じ形で見せる。
        let packet: ReleaseApprovalPacket

        static let unreadable = "確認票の内容か確認値が不足しています。この操作では承認も送信もしていません。確認票を開き直してください。"

        init?(arguments: [String], digest: String, response: Data, changed: Bool = false) {
            let state = changed ? "approval_changed" : "confirmation_required"
            guard DeliveryCommandText.acceptsApprovalRequest(arguments, state: state),
                  ReleaseApprovalPacket.validConfirmation(digest),
                  let packet = ReleaseApprovalPacket(confirmation: response), packet.hasReviewContent,
                  let document = (try? JSONSerialization.jsonObject(with: response)) as? [String: Any],
                  document["state"] as? String == state, document["confirmation"] as? String == digest,
                  document["error"] == nil else { return nil }
            self.arguments = Array(arguments.prefix(2))
            self.digest = digest
            self.packet = packet
            let summary: Any = changed
                ? ["summary": document["summary"] ?? [:], "changes": document["changes"] ?? []]
                : document["summary"] ?? [:]
            guard JSONSerialization.isValidJSONObject(summary),
                  let data = try? JSONSerialization.data(withJSONObject: summary,
                        options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]) else { return nil }
            self.text = String(decoding: data, as: UTF8.self)
        }
    }

    private var columns: some View {
        HSplitView {
            // シンプル表示では、一覧の列をたたむ。「アプリ一覧」で出し、行を選ぶとまたたたむ。
            if !padIsEmpty, simpleRelease == nil || showList {
            VStack(alignment: .leading, spacing: 12) {
                Text("アプリ一覧").font(.title2.bold()).accessibilityAddTraits(.isHeader)
                // 空のときは、右側の主ボタン1つにする。
                if !releases.isEmpty || !delivery.workspace.projects.isEmpty {
                    LaunchStartButton { openStartGuide(["--new-draft"]) }.launchTowerCheckID("start-guide")
                    if startDrafts.count > 2 {
                        ScrollView {
                            LazyVStack(alignment: .leading, spacing: 8) { startDraftLinks }
                        }.frame(maxHeight: 86)
                    } else {
                        startDraftLinks
                    }
                }
                if delivery.loadProblem != nil || delivery.saveProblem != nil {
                    Button("保存の問題を確認…", systemImage: "exclamationmark.triangle") { openMac(nil) }
                }
                if listIndex.ordered.count > 1 || !query.isEmpty || scopeFilter != "すべて" {
                    listTools
                    Picker("表示", selection: $scopeFilter) {
                        Text("すべて").tag("すべて")
                        ForEach(ReleaseTurn.allCases, id: \.self) { turn in
                            Text(turn.heading).tag(turn.heading)
                        }
                    }
                    if !cachedVisibleItems.isEmpty, let id = selectedID,
                       !cachedVisibleItems.contains(where: { $0.id == id }) {
                        Button("選択中のバージョンを表示") { scopeFilter = "すべて"; query = "" }
                    }
                    if sort == .checkDate, !releases.isEmpty, !releases.contains(where: { dates[$0.id] != nil }) {
                        Text("確認日は配信するバージョンを右クリックして付けます。")
                            .font(.callout).foregroundStyle(Color.subtle)
                    }
                }
                let visibleItems = cachedVisibleItems
                List(selection: $selectedID) {
                    if sort == .status, scopeFilter == "すべて" {
                        ForEach(ReleaseTurn.allCases, id: \.self) { turn in
                            let rows = visibleItems.filter { listIndex.turns[$0.id] == turn }
                            if !rows.isEmpty {
                                Section("\(turn.heading)　\(rows.count)") {
                                    ForEach(rows, id: \.id) { listRow($0.id, $0.item) }
                                }
                            }
                        }
                    } else {
                        ForEach(visibleItems, id: \.id) { entry in
                            listRow(entry.id, entry.item)
                        }
                        .onMove(perform: canReorder ? { move(from: $0, to: $1) } : nil)
                    }
                    if (!query.isEmpty || scopeFilter != "すべて") && visibleItems.isEmpty {
                        Text("条件に合うアプリはありません").foregroundStyle(Color.subtle)
                        Button("すべて表示") { scopeFilter = "すべて"; query = "" }
                            .buttonStyle(.link)
                    }
                }
                .scrollContentBackground(.hidden)
                .accessibilityLabel("配信するアプリとバージョン")
                ClaimStrip(board: claims)
                libraryMenu
            }
            .padding(16)
            .frame(minWidth: 290, idealWidth: 300, maxWidth: 340)
            }

            VStack(spacing: 0) {
            continuity
            // 自動確認の切り替えは詳細表示に置く。シンプル表示では、ストア待ちのときだけボタンの下に出す。
            if selected != nil, !simple { watchToggle }
            if let release = simpleRelease {
                if let review, review.releaseID == release.id, !busy {
                    reviewView(release, review)
                } else {
                    simpleStatus(release)
                }
            } else {
            // スクロールしても同じ場所で開閉できるようにする。現在地はシンプル表示では出さない。
            if hasRail && !simple {
                HStack {
                    if selected != nil {
                        Button("シンプル表示", systemImage: "rectangle.compress.vertical") { simple = true; showList = false }
                            .help("アイコンと次の操作だけの画面にします。")
                            .launchTowerCheckID("simple-open")
                    }
                    Spacer()
                    Button(showJourney ? "現在地を隠す" : "現在地を表示", systemImage: "sidebar.trailing") { showJourney.toggle() }
                        .launchTowerCheckID("journey-toggle")
                }
                .buttonStyle(.borderless)
                .tint(.secondary)
                .padding(.horizontal, 16)
                .padding(.vertical, 8)
                Divider()
            }
            ScrollViewReader { proxy in
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    // 実行中の表示は現在地パネルが正本。閉じている間だけここに出す。
                    if busy {
                        HStack(spacing: 10) {
                            if !(showJourney && hasRail) { ProgressView().controlSize(.small).accessibilityLabel("確認中") }
                            if runningControl != nil {
                                // 止めた処理は、どこまで実行されたか分からない「結果不明」として扱う。
                                Button(cancelling ? "中止しています…" : "中止") {
                                    cancelRunning()
                                }
                                .disabled(cancelling)
                                .help("実行中の処理を止めます。止めた処理の結果は不明として扱います。")
                                .launchTowerCheckID("operation-cancel")
                            }
                        }
                    }
                    if let message = visibleMessage {
                        Text(message).font(.callout).textSelection(.enabled).launchTowerCheckID("operation-message")
                            #if LAUNCHTOWER_UI_CHECK
                            .background {
                                if let activity = visibleActivity, DeliveryCommandText.sends(activity.arguments),
                                   message == DeliveryCommandText.unresolvedApproval(activity.arguments), pending == nil {
                                    DeliveryCheckAnchor(id: "send-outcome-unknown").allowsHitTesting(false)
                                }
                            }
                            #endif
                    }
                    if let buildLog, visibleMessage != nil {
                        Button("ビルドのログをFinderで表示") {
                            NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: buildLog)])
                        }
                    }
                    if let release = releases.first(where: { $0.id == selectedID }) {
                        details(release)
                    } else {
                        switch listPlaceholder {
                        case .loading:
                            Text("アプリを読み込んでいます").foregroundStyle(Color.subtle)
                        case .unavailable(let reason):
                            listUnavailable(reason)
                        case .empty:
                            if startDrafts.isEmpty {
                                emptyPad
                            } else {
                                startDraftsWaiting
                            }
                        case .choose:
                            Text("一覧からアプリを選んでください").foregroundStyle(Color.subtle)
                        }
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(24)
            }
            .task(id: jump.request) {
                guard jump.request > 0 else { return }
                // 開いた直後の項目が配置されるのを待つ。
                try? await Task.sleep(for: .milliseconds(150))
                withAnimation(reduceMotion ? nil : .easeOut(duration: 0.25)) {
                    proxy.scrollTo(jump.target, anchor: .top)
                }
                // 作業の行には行自身の強調があるので、区画の強調は出さない。
                guard jump.step == nil else { return }
                let target = jump.target
                withAnimation(reduceMotion ? nil : .easeOut(duration: 0.2)) { highlighted = target }
                try? await Task.sleep(for: .milliseconds(1800))
                if highlighted == target {
                    withAnimation(reduceMotion ? nil : .easeOut(duration: 0.6)) { highlighted = nil }
                }
            }
            }
            }
            }
            .frame(minWidth: 400, maxWidth: .infinity, maxHeight: .infinity)
        }
    }

    private var libraryMenu: some View {
        Menu("その他", systemImage: "ellipsis.circle") {
            if !releases.isEmpty || !delivery.workspace.projects.isEmpty {
                Button("一覧を更新") { perform(["list"]) }
                if !releases.isEmpty { Button("すべてのアプリを再点検") { perform(["prepare"]) }.disabled(!working.subtracting([WorkLane.list]).isEmpty) }
                Divider()
            }
            Button("開発者アカウント…") {
                addAfterDeveloper = false
                firstDeveloper = false
                showDeveloper = true
            }
            Button(claims.paused ? "AIの画面操作を再開できるようにする" : "AIの画面操作を止める") { claims.setPaused(!claims.paused) }
                .help("予約してから操作するAIの、Macの画面とブラウザの操作を止めます。予約せずに動くAIには効きません。")
            Divider()
            Button("使い方をくわしく見る", action: openOnboarding)
            if !padIsEmpty || !startDrafts.isEmpty {
                Button(practicePhase.entryTitle) { showPractice = true }
            }
            Divider()
            // ふだんは使わないもの。見出しで、どんなときに使うかを分ける。
            Menu("くわしい人向け") {
                Section("質問に答えず、設定ファイルで登録する") {
                    Button("アプリの設定ファイル（JSON）を読み込む…") { importFile(command: "register") }
                    Button("バージョンの設定ファイル（JSON）を読み込む…") { importFile(command: "release") }
                }
                Section("Mac App Storeだけに出すMacアプリ") {
                    Button("Mac専用の手順で追加…", action: newMacProject)
                    Button("Mac専用の手順を見本で練習", action: openSample)
                }
                if let skill = Bundle.main.resourceURL?.appendingPathComponent("skills/launchtower-review/SKILL.md") {
                    Section("AIに審査前の点検を頼む") {
                        Button("AIに渡す手順書をFinderで表示") { NSWorkspace.shared.activateFileViewerSelecting([skill]) }
                    }
                }
            }
        }
        .fixedSize()
        .tint(.primary)
        .disabled(sharedBusy)
    }

    /// 一覧に何もなく、読み終えている。左の列を出さず、発射台と追加だけにする。
    private var padIsEmpty: Bool {
        if case .empty = listPlaceholder { return delivery.loadProblem == nil && delivery.saveProblem == nil }
        return false
    }

    /// 空の発射台。案内で見た絵のまま、最初のアプリを待つ。
    private var emptyPad: some View {
        VStack(spacing: 16) {
            LaunchScene(flight: .empty, onPad: false, reduceMotion: true)
                .scaleEffect(1.2).frame(width: 180, height: 240)
                .accessibilityHidden(true)
            Text("最初のアプリを発射台へ").font(.largeTitle.bold()).multilineTextAlignment(.center)
                .accessibilityAddTraits(.isHeader)
                .launchTowerCheckID("list-empty")
            Text("フォルダを選ぶと、公開までにすることが分かります。ストアには何も送りません。")
                .foregroundStyle(Color.subtle).multilineTextAlignment(.center)
            LaunchStartButton(primary: true) { openStartGuide(["--new-draft"]) }.frame(maxWidth: 260)
                .launchTowerCheckID("start-guide")
            FittingRow {
                if padIsEmpty {
                    Button(practicePhase.entryTitle) { showPractice = true }
                        .buttonStyle(.link).tint(.launchTower)
                        .launchTowerCheckID("practice-open")
                    libraryMenu
                }
            }
        }
        .frame(maxWidth: .infinity)
        .frame(minHeight: 440)
    }

    private func openStartGuide(_ opening: [String]) {
        startOpening = opening
        guard opening == ["--new-draft"] else { showStartGuide = true; return }
        askDeveloperFirst()
    }

    /// 開発者アカウントは、最初に一度だけ聞く。聞き終えていれば、そのまま追加へ進む。
    private func askDeveloperFirst() {
        guard !accountAsked else { showStartGuide = true; return }
        guard !checkingDeveloper else { return }
        checkingDeveloper = true
        let folder = workspace.path
        Task {
            let unasked = await Task.detached { DeveloperAccountPane.unasked(workspace: folder) }.value
            checkingDeveloper = false
            guard unasked else { showStartGuide = true; return }
            accountAsked = true
            firstDeveloper = true
            addAfterDeveloper = true
            showDeveloper = true
        }
    }

    /// 控えてある途中の回答を消す。1回目は消す対象の説明を受け取り、確認の後の2回目で消す。使用中の回答は対象外。
    private func discardDraft(_ id: String, confirmed: Bool) {
        let folder = workspace.path
        Task {
            do {
                let answer = try await Task.detached {
                    try StartDraftDiscard.call(workspace: folder, id: id, confirmed: confirmed)
                }.value
                if let error = answer.error {
                    messageRelease = nil
                    message = error
                } else if let ask = answer.start?.discard, ask.state == "confirm_required" {
                    draftDiscard = StartDraftDiscard.Ask(id: ask.id, message: ask.message ?? "消した回答は元に戻せません。")
                    return
                }
            } catch {
                messageRelease = nil
                message = confirmed ? "途中の回答を消せたか確認できませんでした。一覧で確かめてください。"
                                    : "途中の回答を読み込めませんでした。もう一度試してください。"
            }
            // 消えたか、ほかの画面で変わっていたかは、一覧を読み直して見せる。
            reloadQueuedList()
        }
    }

    /// 発射台が空で、追加の途中のアプリがあるとき。続きを主操作にする。
    @ViewBuilder private var startDraftsWaiting: some View {
        Text("追加の続きから再開").font(.title2.bold())
            .launchTowerCheckID("start-drafts")
        Text("保存した回答を使います。ストアには何も送りません。")
            .foregroundStyle(Color.subtle)
        ForEach(startDrafts) { draft in
            Button { openStartGuide(draft.opening) } label: {
                VStack(alignment: .leading, spacing: 2) {
                    Text(draft.title)
                    if !draft.repo.isEmpty { Text(draft.repo).font(.caption).lineLimit(1).truncationMode(.middle) }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .modifier(NextButtonLook(quiet: draft != startDrafts.first))
            .frame(maxWidth: 340)
            .contextMenu { discardItem(draft) }
            .launchTowerCheckID("start-draft-resume")
        }
        Button("別のアプリを追加") { openStartGuide(["--new-draft"]) }
            .buttonStyle(.link)
        if padIsEmpty { libraryMenu }
    }

    /// 控えてある途中の回答の行を右クリックして消す。消す前に確認する。
    @ViewBuilder private func discardItem(_ draft: StartDraft) -> some View {
        if !draft.active {
            Button("この途中の回答を消す…") { discardDraft(draft.id, confirmed: false) }
        }
    }

    /// 一覧の列で、追加の途中のアプリを忘れないように出す。
    @ViewBuilder private var startDraftLinks: some View {
        ForEach(startDrafts) { draft in
            Button { openStartGuide(draft.opening) } label: {
                Label("追加の途中　\(draft.title)", systemImage: "pencil.line")
                    .lineLimit(1).truncationMode(.middle)
                    .frame(maxWidth: .infinity, alignment: .leading)
            }
            .buttonStyle(.link)
            .help(draft.repo.isEmpty ? "保存した回答の続きから再開します。" : "保存した回答の続きから再開します。\(draft.repo)")
            .contextMenu { discardItem(draft) }
            .launchTowerCheckID("start-draft-link")
        }
    }

    private var workspaceView: some View {
        columns
        // 案件がないうちは現在地に出すものがない。シンプル表示でも出さない。どちらも開閉の好みは変えない。
        .inspector(isPresented: Binding(get: { showJourney && hasRail && railReady && !simple },
                                        set: { if hasRail && !simple { showJourney = $0 } })) {
            JourneyRail(subject: journeySubject, activity: visibleActivity, openStage: openStage,
                        releaseID: selectedID ?? "")
                .inspectorColumnWidth(min: 210, ideal: 240, max: 320)
        }
        .task { perform(["list"]) }
        .task { await claims.watch(workspace.path) }
        .task {
            // 左右の列の幅が決まった次の描画で現在地を出す。
            await Task.yield()
            railReady = true
        }
        .onReceive(NotificationCenter.default.publisher(for: NSApplication.didResignActiveNotification)) { _ in flightSeen.leave() }
        .onReceive(NotificationCenter.default.publisher(for: NSApplication.didBecomeActiveNotification)) { _ in
            if recentCopy?.change != NSPasteboard.general.changeCount { recentCopy = nil }
            if let release = simpleRelease {
                let phase = currentPhase(release)
                look(release.id, phase, phase.flatMap { release.workflow?.flight?[$0] }?.snapshot)
            }
            // 画面の外（CLI など）で記録が変わっていたら、戻ったときに一覧を読み直す。変わっていなければ何もしない。
            guard WorkspaceDatabaseStamp.needsReload(listed: listedStamp,
                                                     now: WorkspaceDatabaseStamp.read(workspace: workspace)) else { return }
            listedStamp = nil
            reloadQueuedList()
        }
        .task(id: iconSources) { await loadIcons() }
        .onAppear { dates = UserDefaults.standard.dictionary(forKey: location + ".dates") as? [String: Date] ?? [:] }
        .onChange(of: dates) { _, value in UserDefaults.standard.set(value, forKey: location + ".dates") }
        .onChange(of: releasesRevision, initial: true) { _, _ in
            flightSeen.learn(Dictionary(releases.compactMap { listFlight($0).map { ($0.key, $0.flight.snapshot) } },
                                        uniquingKeysWith: { first, _ in first }))
        }
        .onChange(of: arrangeTrigger, initial: true) { _, _ in recomputeArranged() }
        .onChange(of: [query, scopeFilter]) { _, _ in
            cachedVisibleItems = listIndex.visible(query: query, scope: scopeFilter)
        }
    }

    private var registrationView: some View {
        workspaceView
        .sheet(item: $aliasTarget) { target in
            AliasSheet(original: target.name, save: { aliases.set($0, for: target.id) }, alias: aliases[target.id] ?? "")
        }
        .onChange(of: startAdding, initial: true) { _, start in
            if start { openStartGuide(["--new-draft"]); startAdding = false }
        }
        .sheet(isPresented: $showDeveloper, onDismiss: {
            guard addAfterDeveloper else { return }
            addAfterDeveloper = false
            showStartGuide = true
        }) {
            DeveloperAccountPane(workspace: workspace, first: firstDeveloper)
        }
        .sheet(item: $updateTarget) { release in
            NextVersionPane(release: release, busy: busy, stopping: cancelling,
                            stop: runningControl == nil ? nil : {
                                cancelRunning()
                            }) { arguments, finish in
                perform(arguments, inlineReview: false, settled: { error in
                    if let error { shownInSheet(error) }
                    finish(error)
                })
            }
        }
        .sheet(isPresented: $showPractice, onDismiss: {
            guard addAfterPractice else { return }
            addAfterPractice = false
            openStartGuide(["--new-draft"])
        }) {
            DeliveryPracticePane(addApp: { addAfterPractice = true })
        }
        .confirmationDialog("この途中の回答を消しますか？",
                            isPresented: Binding(get: { draftDiscard != nil }, set: { if !$0 { draftDiscard = nil } }),
                            presenting: draftDiscard) { ask in
            Button("消す", role: .destructive) { discardDraft(ask.id, confirmed: true) }
            Button("消さない", role: .cancel) {}
        } message: { ask in
            Text(ask.message)
        }
        .sheet(isPresented: $showStartGuide, onDismiss: {
            // 追加せずに閉じても、保存した途中の回答を一覧に出す。
            // 画面を閉じた後の読み直しでは、前の操作の結果（止まった理由やビルドのログのボタン）を消さない。
            startOpening = []
            reloadQueuedList()
        }) {
            StartGuidePane(workspace: workspace, processing: sharedBusy, opening: startOpening) { added in
                registered += added.filter { !registered.contains($0) }
                reloadQueuedList()
            }
        }
        .sheet(item: $storeIdsApp) { target in
            StoreIdsPane(workspace: workspace, app: target.id) { reloadQueuedList() }
        }
        .sheet(item: $soloTarget) { target in
            SoloPane(workspace: workspace, opening: target.id, finished: { reloadQueuedList() }) { approval in
                selectedID = approval.release
                perform([approval.action, approval.release])
            }
        }
        .sheet(item: $missingApp) { target in
            MissingQuestionsPane(workspace: workspace, app: target.id) { reloadQueuedList() }
        }
        #if LAUNCHTOWER_UI_CHECK
        .background {
            DeliveryCheckAnchor(id: working.isEmpty ? "delivery-idle" : "delivery-busy").allowsHitTesting(false)
        }
        #endif
    }

    private var monitoredView: some View {
        registrationView
        .onChange(of: working) { _, _ in startRegistered() }
        .onChange(of: listRevision) { _, _ in startRegistered(); selectNotice() }
        .onChange(of: monitor.revision) { _, _ in reloadQueuedList() }
        .onChange(of: monitor.destination, initial: true) { _, id in
            if id != nil && listLoad.attempted { reloadQueuedList() }
        }
        .onChange(of: UnsavedInput.exists) { _, editing in
            if !editing && monitor.destination != nil { selectNotice() }
        }
    }

    private var confirmationView: some View {
        monitoredView
        .alert(storeRun?.title ?? "", isPresented: Binding(get: { storeRun != nil }, set: { if !$0 { storeRun = nil } }),
               presenting: storeRun) { item in
            Button(item.toStore ? "下書きまで進める" : "点検とビルドを進める") { startRun(item) }
            Button("やめる", role: .cancel) {}
        } message: { item in
            Text(item.scope + "\n\n" + (item.toStore ? HandsFreeRun.message : "ローカルで点検します。署名確認で開発者アカウントへ照会する場合があります。ストアへの書込みはありません。"))
        }
        .alert(storedApproval?.title ?? "", isPresented: Binding(get: { storedApproval != nil },
                                                                 set: { if !$0 { storedApproval = nil } }),
               presenting: storedApproval) { item in
            if item.withdraw {
                Button(item.confirmLabel, role: .destructive) { perform(item.arguments) }
            } else {
                Button(item.confirmLabel) { perform(item.arguments) }
            }
            Button("やめる", role: .cancel) {}
        } message: { item in
            Text(item.message)
        }
        .alert(storeSave?.title ?? "", isPresented: Binding(get: { storeSave != nil }, set: { if !$0 { storeSave = nil } }),
               presenting: storeSave) { item in
            Button(item.confirmLabel) { perform(item.arguments) }
            Button("やめる", role: .cancel) {}
        } message: { item in
            Text(item.message)
        }
    }

    /// 工程やメニューから操作を始める。ストアに保存する操作は、対象と送り先を示す確認を挟む。ほかはそのまま実行する。
    private func start(_ command: [String], release: SharedRelease) {
        guard StoreSaveConfirmation.needed(command) else { return perform(command) }
        storeSave = StoreSaveConfirmation(arguments: command, app: aliases[release.id] ?? release.app,
                                          version: release.version, build: release.build, platform: release.platform,
                                          platformTitle: release.platformTitle)
    }

    private var selectionView: some View {
        confirmationView
        .onChange(of: simple) { _, enabled in
            review = nil
            if enabled { linkedPhase = nil; jump = Jump() }
        }
        .onChange(of: selectedID) { old, _ in
            recentCopy = nil
            linkedPhase = nil
            for phase in old == nil ? [] : ["production", "test"] { flightSeen.leave(Self.seenKey(old ?? "", phase)) }
            review = nil; showDetails = false; jump = Jump()
            if let release = selected {
                selectionNote = nil
                UserDefaults.standard.set(release.id, forKey: location)
                let phase = UserDefaults.standard.string(forKey: location + "." + release.id)
                selectedPhase = phase.flatMap { release.workflow?.phases[$0] != nil ? $0 : nil }
            } else { selectedPhase = nil } }
        .sheet(item: $testEntry) { target in
            if let release = releases.first(where: { $0.id == target.release }), let testing = release.testing {
                TestEntrySheet(
                    releaseID: release.id,
                    scope: "\(release.app) \(release.version)（ビルド \(release.build)） · \(testing.channelTitle)",
                    stage: target.stage, entry: nil, device: target.device, installedDevices: testing.installedDevices,
                    isTestFlight: testing.channel == "TestFlight", invite: testing.invite, busy: busy, save: perform
                )
            }
        }
    }

    private var approvalView: some View {
        selectionView
        .sheet(item: $pending) { item in
            VStack(alignment: .leading, spacing: 12) {
                Text(item.arguments[0] == "submit" ? "審査に提出する内容を確認" : "本番公開の内容を確認").font(.title2.bold())
                ScrollView {
                    VStack(alignment: .leading, spacing: 12) {
                        ApprovalPacketBody(packet: item.packet, changesTitle: "前に承認した内容から変わったところ", expanded: true)
                        DisclosureGroup("送信する操作の詳細") { Text(item.text).textSelection(.enabled) }
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
                .launchTowerCheckID("approval-content")
                SendConfirmation(publishing: item.arguments[0] == "publish", digest: item.digest, target: sendTarget(item.arguments.dropFirst().first ?? "")) { confirmed in
                    HStack {
                        Spacer()
                        Button("戻る", role: .cancel) { pending = nil }.keyboardShortcut(.cancelAction)
                            .launchTowerCheckID("release-sheet-close")
                        // 一覧の読み直し中は押せない（押しても始まらないので、閉じて済んだように見せない）。
                        Button("承認だけ保存") {
                            pending = nil
                            perform(item.arguments + ["--save-approval", item.digest])
                        }.disabled(!confirmed || busy)
                        Button(item.arguments[0] == "submit" ? "承認して審査に提出" : "承認して公開する") {
                            pending = nil
                            perform(item.arguments + ["--approve", item.digest])
                        }.buttonStyle(.borderedProminent).tint(.launchTowerFill).disabled(!confirmed || busy)
                        .launchTowerCheckID("approval-submit")
                    }
                }
                .id(item.digest)
            }
            .padding(22)
            .frame(width: 690, height: 520)
        }
        .sheet(item: $managedRelease) { release in
            ManagedPublishingForm(release: release, busy: busy) { arguments, finish in
                perform(arguments, inlineReview: false, settled: { error in
                    if let error { shownInSheet(error) }
                    finish(error)
                })
            }
        }
        .sheet(item: $evidenceTarget) { target in
            evidenceForm(target.id)
        }
        .sheet(item: $editingIntake) { item in
            ReleaseIntakePane(intake: item.intake, workspace: workspace, scope: item.scope, busy: busy, error: intakeError,
                              close: { editingIntake = nil }) { answers in
                guard let data = try? JSONEncoder().encode(answers) else { return }
                perform(["intake", item.id, "--revision", item.intake.revision, "--answers-json", String(decoding: data, as: UTF8.self)])
            }
        }
    }

    private var preflightView: some View {
        approvalView
        .sheet(isPresented: $showPreflight) {
            VStack(alignment: .leading, spacing: 14) {
                Text("始める前の確認").font(.title2.bold())
                if let preflightReport {
                    Text("\(preflightReport.app) · \(preflightReport.version)（ビルド \(preflightReport.build)）")
                    Text("\(preflightReport.bundle) · \(["internal": "内部テスト", "closed": "クローズドテスト", "production": "本番"][preflightReport.track] ?? preflightReport.track)").foregroundStyle(Color.subtle)
                    ScrollView {
                        VStack(alignment: .leading, spacing: 14) {
                            if let conditions = preflightReport.store_conditions { storeConditions(conditions) }
                            ForEach(preflightReport.checks) { check in
                                VStack(alignment: .leading, spacing: 4) {
                                    LabeledContent(check.title, value: check.status).font(.headline)
                                    Text(check.message).textSelection(.enabled)
                                    if let date = check.observed_at { Text("確認した日時 \(date)").font(.caption).foregroundStyle(Color.subtle) }
                                }
                            }
                        }
                        .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    .launchTowerCheckID("preflight-content")
                }
                if busy { ProgressView().controlSize(.small).accessibilityLabel("確認中") }
                if let error = preflightError { Text(error).foregroundStyle(Color.danger) }
                HStack {
                    if let preflightID, let preflightReport {
                        Link("公式画面を開く", destination: preflightReport.console)
                        Button("ストアに接続して確認（読み取りのみ）") { perform(["preflight", preflightID, "--store"]) }
                            .disabled(busy)
                    }
                    Spacer()
                    Button("閉じる") { showPreflight = false }.keyboardShortcut(.cancelAction)
                        .launchTowerCheckID("release-sheet-close")
                }
            }
            .padding(22)
            .frame(width: 590, height: 520)
        }
        .sheet(item: $deviceRead) { item in
            let dirty = deviceAlias != item.initialAlias || !deviceIdentifier.isEmpty || !appVersion.isEmpty
                || !appBuild.isEmpty || !appEvidence.isEmpty
            VStack(alignment: .leading, spacing: 12) {
                Text("端末に入っているバージョンを確認").font(.title2.bold())
                Picker("確認元", selection: $deviceMode) {
                    Text("接続端末から読み取る").tag("connected")
                    Text("アプリ内表示を記録").tag("running_app")
                }
                TitledField(title: "記録に使う端末名") { TextField("記録に使う端末名", text: $deviceAlias) }
                if deviceMode == "connected" {
                    TitledField(title: "接続した端末のID") {
                        TextField("端末ID", text: $deviceIdentifier)
                            .launchTowerCheckID("device-identifier")
                    }
                } else {
                    TitledField(title: "アプリで表示されたバージョン") { TextField("アプリで表示されたバージョン", text: $appVersion) }
                    TitledField(title: "アプリで表示されたビルド") { TextField("アプリで表示されたビルド", text: $appBuild) }
                    TitledField(title: "確認したアプリ内の画面") { TextField("確認したアプリ内の画面", text: $appEvidence) }
                }
                recordStatus
                HStack {
                    Spacer()
                    CancelEditingButton(dirty: dirty) { deviceRead = nil }
                    Button(deviceMode == "connected" ? "読み取って保存" : "表示を記録") {
                        let arguments = deviceMode == "connected"
                            ? ["resume", item.id, "--phase", item.phase,
                               "--device=\(deviceAlias)", "--device-id=\(deviceIdentifier)"]
                            : ["record-readback", item.id, "running_app", "--device=\(deviceAlias)",
                               "--version=\(appVersion)", "--build=\(appBuild)", "--note=\(appEvidence)"]
                        saveRecord(arguments) { deviceRead = nil }
                    }
                    .launchTowerCheckID("device-save")
                    .buttonStyle(.borderedProminent).tint(.launchTowerFill)
                    .disabled(busy || ([deviceAlias] + (deviceMode == "connected" ? [deviceIdentifier] : [appVersion, appBuild, appEvidence]))
                        .contains { $0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty })
                }
            }
            .padding(22)
            .disabled(busy)
            .tracksUnsavedInput(dirty)
            .interactiveDismissDisabled(busy || dirty)
            .frame(width: 490)
        }
    }

    private var reviewView: some View {
        preflightView
        .sheet(item: $findingReview) { item in
            let dirty = !findingOutcome.isEmpty || !findingReason.isEmpty || !findingEvidence.isEmpty
            VStack(alignment: .leading, spacing: 12) {
                Text("指摘の確認結果を記録").font(.title2.bold())
                Text(item.title).textSelection(.enabled)
                Picker("判断", selection: $findingOutcome) {
                    Text("判断を選択").tag("")
                    Text("このビルドには当てはまらない").tag("not_applicable")
                    Text("このビルドで直っていることを確認した").tag("verified_fixed")
                    Text("問題を確認").tag("confirmed_issue")
                    if item.riskConfirmation != nil {
                        Text("高・未対応のまま進める（本人限定）").tag("accepted_risk")
                    }
                }
                .onChange(of: findingOutcome) { _, _ in acceptedRisk = false }
                if findingOutcome == "accepted_risk" {
                    if let code = item.riskConfirmation {
                        Text("確認票 \(code.prefix(10))　記録時にMacで本人確認します。").font(.callout)
                    }
                    Toggle("本人として \(item.release) のこの成果物に限り、未対応を承知しました。提出・公開は別途承認します。", isOn: $acceptedRisk)
                }
                TitledField(title: "判断理由") { TextField("判断理由", text: $findingReason, axis: .vertical).lineLimit(2...4) }
                    .onChange(of: findingReason) { _, _ in acceptedRisk = false }
                    .onChange(of: findingEvidence) { _, _ in acceptedRisk = false }
                TitledField(title: "点検記録の名前") { TextField("点検記録の名前（URL・連絡先・認証情報は入力しない）", text: $findingEvidence) }
                recordStatus
                HStack {
                    Spacer()
                    CancelEditingButton(dirty: dirty) { findingReview = nil }
                    Button("記録") {
                        let approval = findingOutcome == "accepted_risk" ? ["--owner-confirm", item.riskConfirmation ?? ""] : []
                        saveRecord(["review-finding", item.release, item.id, "--outcome", findingOutcome,
                                    "--checked-by", "person", "--note=\(findingReason)", "--evidence=\(findingEvidence)"]
                                   + approval) { findingReview = nil }
                    }
                    .buttonStyle(.borderedProminent).tint(.launchTowerFill)
                    .disabled(busy || (findingOutcome == "accepted_risk" && !acceptedRisk) || [findingOutcome, findingReason, findingEvidence].contains { $0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty })
                }
            }
            .padding(22)
            .disabled(busy)
            .tracksUnsavedInput(dirty)
            .interactiveDismissDisabled(busy || dirty)
            .frame(width: 530)
        }
        .sheet(item: $pagesRelease) { release in
            PublicPagesForm(release: release, workspace: workspace) { finish in
                answer("pages_status", with: "live", release: release) { failure in
                    if let failure { shownInSheet(failure) } else { pagesRelease = nil }
                    finish(failure)
                }
            }
        }
        .sheet(item: $feedback) { release in
            ReviewFeedbackForm(release: release, busy: busy, error: feedbackError, result: feedbackResult) { command in
                feedbackError = nil
                feedbackResult = nil
                if command == ["resume", release.id, "--phase", "production", "--store"] {
                    perform(command, inlineReview: false, settled: { problem in
                        if let problem {
                            feedbackError = problem
                            shownInSheet(problem)
                        } else {
                            feedbackResult = "ストアの状態を読み直しました。入力はまだ保存していません。"
                        }
                    })
                    return
                }
                if command.first != "record-rejection" { feedback = nil }
                if command.first == "approval-packet" { openPacket(release, action: "submit") }
                else { perform(command) }
            }
        }
    }

    var body: some View {
        reviewView
        .sheet(isPresented: $showPacket) {
            let play = releases.first { $0.id == packetID && $0.platform == "android" }
            let automatic = releases.first { $0.id == packetID }?.apple_screen?.automatic == true
            VStack(alignment: .leading, spacing: 14) {
                let playPublication = packetIsPlay && packetAction == "publish"
                Text(playPublication ? "公開前の確認事項" : "本番の確認票").font(.title2.bold())
                if automatic {
                    Text("審査承認後は自動で公開されます。")
                } else if !packetIsPlay {
                    Picker("確認する操作", selection: $packetAction) {
                        Text("審査に提出").tag("submit")
                        Text("本番公開").tag("publish")
                    }
                    .pickerStyle(.segmented)
                    .disabled(busy)
                    .onChange(of: packetAction) { _, _ in
                        packetReport = nil
                        loadPacket()
                    }
                }
                if let packetReport {
                    ScrollView {
                        VStack(alignment: .leading, spacing: 12) {
                            ApprovalPacketBody(packet: packetReport, expanded: playPublication || packetReport.screen != nil)
                        }
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    .launchTowerCheckID("packet-content")
                }
                if let screen = packetReport?.screen {
                    if !screen.hold.isEmpty { Text(screen.hold).foregroundStyle(Color.warning) }
                    if let notice = screen.owner_notice { Text(notice).foregroundStyle(Color.warning) }
                    if let code = screen.confirmation {
                        Text("提出の確認票 \(code.prefix(10))　Macで本人確認します。").font(.callout)
                        if let publish = screen.publication_confirmation {
                            Text("公開の確認票 \(publish.prefix(10))　両方の本人確認後に承認を保存します。").font(.callout)
                        }
                    }
                    if screen.publication_confirmation != nil {
                        Toggle("本人として審査承認後の自動公開も別途承認します", isOn: $approveAutoPublication)
                    }
                }
                if let packetError {
                    Text(packetError).foregroundStyle(Color.danger).textSelection(.enabled)
                    Button("確認票を読み直す") { loadPacket() }.disabled(busy)
                }
                if busy { ProgressView().controlSize(.small).accessibilityLabel("確認票を作成中") }
                HStack {
                    if !playPublication {
                        Button("次回と比べるために今の内容を保存") { loadPacket(baseline: true) }
                            .disabled(busy || packetReport == nil)
                            .launchTowerCheckID("packet-baseline")
                    }
                    Spacer()
                    Button("閉じる") { showPacket = false }.keyboardShortcut(.cancelAction).launchTowerCheckID("release-sheet-close")
                    // ストアの今の状態と照合してから、承認の画面を開く。ここではまだ何も送らない。
                    if packetIsPlay {
                        if let packetReport, !busy, let url = play?.console,
                           !playPublication || packetReport.play_console_ready == true {
                            Link("Play Console で対象のバージョンと同時変更を確認", destination: url)
                        } else if playPublication, !busy {
                            Text("公開前の必須項目とストアの状態を再確認してください。")
                        }
                    } else if let screen = packetReport?.screen {
                        if let code = screen.confirmation, let packetID {
                            Button("本人として画面提出を承認（送信なし）") {
                                let publication = screen.publication_confirmation.map { ["--approve-publication", $0] } ?? []
                                showPacket = false
                                perform(["apple-screen", packetID, "--approve", code] + publication)
                            }.disabled(busy || (screen.publication_confirmation != nil && !approveAutoPublication))
                        } else if screen.hold.isEmpty {
                            Text(screen.next == "submission" ? "画面提出を承認済み" : "手順に沿って画面の結果を記録してください。")
                        }
                    } else if packetReport != nil, !(automatic && packetAction == "publish") {
                        Button(packetAction == "submit" ? "審査に提出する内容を確認…" : "公開の承認へ…") {
                            guard let packetID else { return }
                            showPacket = false
                            perform([packetAction, packetID])
                        }
                        .buttonStyle(.borderedProminent).tint(.launchTowerFill)
                        .disabled(busy || packetReport == nil)
                        .launchTowerCheckID("packet-proceed")
                    }
                }
            }
            .padding(22)
            .frame(width: 650, height: 540)
        }
    }

    private var selected: SharedRelease? { releases.first { $0.id == selectedID } }

    /// シンプル表示で見ているバージョン。今までの画面と、選んだバージョンがないときは nil。
    private var simpleRelease: SharedRelease? { simple ? selected : nil }

    /// シンプル表示。出すものは `SimpleStatus` が決め、ボタンは「次にすること」と同じものを使う。
    /// 審査への提出だけは要約から全文へ進む。公開は従来の確認票を開く。
    @ViewBuilder private func simpleStatus(_ release: SharedRelease) -> some View {
        let phase = currentPhase(release)
        let (askIntake, step, _) = Self.orderedSteps(release, phase: phase)
        let running: [String]? = activity.flatMap { $0.state == .running ? $0.arguments : nil }
        // 頼める作業・その場の質問・ストアでまとめてする作業は、配信エンジンが次の一手に付けたものだけで決める。
        let journey: Journey? = phase.flatMap { release.workflow?.journey?[$0] }
        let upcoming: Journey.Next? = step.flatMap { chosen in journey?.next?.code == chosen.code ? journey?.next : nil }
        let ask: SimpleStatus.Ask? = upcoming?.ask
        let question: SimpleStatus.Question? = upcoming?.question
        let askKey = handoffKey(release, phase: phase, next: upcoming)
        let via = handoffs.state(askKey)
        let copiedNow = recentCopy?.key == askKey && recentCopy?.change == NSPasteboard.general.changeCount
        // 開く先（管理画面のURL）がないときは、ストアを開く流れにしない。
        let store: String? = release.console == nil ? nil : SimpleStatus.storeName(platform: release.platform)
        let storeKey = askKey
        let shown: SimpleStatus.Step? = step.map { next in
            SimpleStatus.Step(title: [stepTitle(next), next.device].compactMap { $0 }.joined(separator: " · "),
                              state: next.state, category: next.category,
                              reason: SimpleStatus.plainReason(code: next.code, text: next.reason),
                              resumeWhen: SimpleStatus.plainTask(code: next.code, text: next.resume_when),
                              code: next.code, owner: next.owner, ask: ask, question: question,
                              atStore: (upcoming?.at_store ?? []).map { stepTitle(code: $0.code, title: $0.title) })
        }
        let flight: Flight? = phase.flatMap { release.workflow?.flight?[$0] }
        let launched = phase == "production" && flight?.state == "launched"
        let last = SimpleStatus.Last(message: visibleMessage,
                                     failed: visibleActivity?.state == .failed || (unconfirmedNote != nil && unconfirmedNote == visibleMessage))
        let display = SimpleStatus.display(release: release.id, busy: busy, running: running, askIntake: askIntake, step: shown,
                                           fallback: release.next, launched: flight?.state == "launched", phase: phase, last: last,
                                           handed: via, stage: stage, store: store, storeOpened: via == .console,
                                           copiedNow: copiedNow,
                                           openAfterLaunch: launched && FlightProgress.remaining(flight?.parts ?? []) != nil)
        // 審査を待つ間と公開の後のほかは、質問の画面が次の一手を示す。提出と公開の確認票も、そこから開く。
        let solo = Self.answering(release) && display.kind != .working && !["review", "complete", "publication"].contains(step?.code ?? "")
        let icon = icon(release)
        let seenKey = Self.seenKey(release.id, phase)
        let snapshot = flight?.snapshot
        let askButtons: [SimpleStatus.AskButton] = step.flatMap { chosen in
            ask.map { SimpleStatus.askButtons($0, code: chosen.code, title: stepTitle(chosen), handed: via, copiedNow: copiedNow) }
        } ?? []
        let stop: (() -> Void)? = runningControl == nil ? nil : {
            cancelRunning()
        }
        let channel = release.platform == "ios" ? ["test": " · TestFlight", "production": " · 本番配信"][phase ?? ""] ?? "" : ""
        let publication = SimpleStatus.publicationDetails(phase: phase, stage: journey?.current,
                                                          beforePublish: upcoming?.before_publish, launched: launched,
                                                          openAfterLaunch: display.publicationNote != nil)
        let openDetails: () -> Void = {
            if let publication { openTaskDetails(phase: phase, target: publication) }
            else { simple = false }
        }
        SimpleStatusView(display: solo ? SimpleStatus.answering(display) : display, name: aliases[release.id] ?? release.app,
                         scope: "\(release.platformTitle)\(channel)　\(release.version)（ビルド \(release.build)）",
                         icon: icon, seed: release.id, flight: flight,
                         launch: launched && display.kind == .done
                             ? .init(key: release.id + "#production", workspace: workspace, replay: replay) : nil,
                         change: display.kind == .working ? nil : snapshot.flatMap { flightSeen.change(seenKey, to: $0) },
                         beforePublish: phase == "production" && !launched ? upcoming?.before_publish : nil,
                         rest: SimpleStatus.restNote(kind: display.kind, watching: monitor.enabled),
                         cancelling: cancelling, cancel: stop,
                         back: showList ? nil : { showList = true }, openDetails: openDetails) {
            if launched, let flight {
                launchedControls(release, flight: flight, icon: icon)
            } else if solo {
                Button("質問に答えて進める…") { soloTarget = StoreIdsTarget(id: release.id) }
                    .modifier(NextButtonLook(quiet: false))
                    .launchTowerCheckID("simple-solo")
            } else if askIntake, let intake = release.intake {
                Button("質問に答える…") { openIntake(intake, release: release) }
                    .modifier(NextButtonLook(quiet: false))
                    .launchTowerCheckID("simple-intake")
                // ストアの画面で直接進めた版は、質問より先に、ストアの今の状態から続けられる。読み取りだけ。
                if release.track == "production" {
                    VStack(spacing: 4) {
                        Button("ストアの状態を確認") { catchUp(release) }
                            .modifier(NextButtonLook(quiet: true))
                            .launchTowerCheckID("simple-catch-up")
                        Text("\(SimpleStatus.storeName(platform: release.platform))で先に進めたときは、ここで確かめられます。")
                            .font(.callout).foregroundStyle(Color.subtle).multilineTextAlignment(.center)
                    }
                }
            } else if let step, step.code == "review_feedback", let store, let console = release.console {
                // 理由はストアの画面にしかない。まず開き、読んだ後に記録する。
                storeWork(release, phase: phase, step: step, store: store, console: console,
                          key: storeKey.isEmpty ? ReleaseMonitor.handoffKey(release.id, step.code, step.reason) : storeKey)
            } else if let ask, let step, !askButtons.isEmpty {
                FittingRow {
                    ForEach(askButtons) { button in
                        Button(button.label) { runAsk(button.action, ask: ask, key: askKey, release: release, code: step.code) }
                            .modifier(NextButtonLook(quiet: !button.main))
                            .launchTowerCheckID("simple-ask-\(button.action.rawValue)")
                    }
                }
                // 再コピーでは依頼済みにしない。もう一度依頼したときだけ本人が記録する。
                let arranges = ask.text != nil && (via == .received || via == .checked)
                let receives = via != .received && via != .arranged
                let rechecks = !askButtons.contains(where: { $0.action == .done })
                if arranges || receives || rechecks {
                    Menu("ほかの操作") {
                        if via == .opened || (via == .copied && copiedNow), ask.text != nil {
                            Button(via == .copied ? "もう一度コピー" : "頼む文面をコピー") {
                                runAsk(.copy, ask: ask, key: askKey, release: release, code: step.code)
                            }
                        }
                        if via == .copied, ask.folder != nil {
                            Button("フォルダを開く") {
                                runAsk(.open, ask: ask, key: askKey, release: release, code: step.code)
                            }
                        }
                        if arranges {
                            Button("もう一度外部に依頼した") {
                                runAsk(.arrange, ask: ask, key: askKey, release: release, code: step.code)
                            }
                        }
                        if receives {
                            Button("成果を受け取った") {
                                runAsk(.receive, ask: ask, key: askKey, release: release, code: step.code)
                            }
                        }
                        if rechecks {
                            Button("外で済ませたので再点検") { recheck(release, code: step.code, key: askKey) }
                        }
                    }
                    .menuStyle(.borderlessButton)
                    .fixedSize()
                    .foregroundStyle(Color.subtle)
                    .launchTowerCheckID("simple-ask-more")
                }
            } else if step?.code == "public_pages", question?.key != "pages_place" {
                // 続きの質問が残っている間は「質問に答える…」が主ボタン。
                Button("下書きと公開ページの確認…") { pagesRelease = release }
                    .modifier(NextButtonLook(quiet: question != nil))
                    .launchTowerCheckID("public-pages")
                if let question { questionButtons(question, release: release) }
            } else if let question {
                questionButtons(question, release: release)
            } else if let step, step.state != "complete", let store, let console = release.console, !(shown?.atStore.isEmpty ?? true) {
                storeWork(release, phase: phase, step: step, store: store, console: console, key: storeKey)
            } else if upcoming?.review_summary == true, phase == "production", release.track == "production",
                      upcoming?.code == "approval",
                      upcoming?.command == ["approval-packet", release.id, "--action", "submit"] {
                Button("内容を確認…") {
                    perform(["approval-packet", release.id, "--action", "submit"], inlineReview: true)
                }
                .modifier(NextButtonLook(quiet: false))
                .launchTowerCheckID("simple-review-open")
            } else if let step, step.state != "complete" {
                primaryButton(release, phase: phase, step: step, quiet: display.kind == .waiting)
            } else if step == nil {
                Button("詳細を見る", action: openDetails).modifier(NextButtonLook(quiet: false))
            }
            simpleExtras(release, phase: phase, waiting: display.kind == .waiting)
        }
        .onAppear { look(release.id, phase, snapshot) }
        .onChange(of: seenKey) { _, _ in look(release.id, phase, snapshot) }
        .onChange(of: snapshot) { _, now in look(release.id, phase, now) }
        .task(id: autoCheck(release, step: step)) {
            guard let command = autoCheck(release, step: step), !busy, autoChecked.insert(command).inserted else { return }
            perform(command)
        }
    }

    /// 質問に答えて進められるバージョンか（公開中のiOSアプリの更新）。
    private static func answering(_ release: SharedRelease) -> Bool {
        release.platform == "ios" && release.track == "production" && release.checks?.contains { $0.name == "update_readiness" } == true
    }

    /// 次のバージョンの準備。iOSは質問に答えて始め、ほかのストアは番号を入れて始める。
    private func prepareNext(_ release: SharedRelease) {
        if release.platform == "ios" { soloTarget = StoreIdsTarget(id: HandsFreeRun.app(of: release.id)) } else { updateTarget = release }
    }

    private static func seenKey(_ id: String, _ phase: String?) -> String { id + "#" + (phase ?? "") }

    private func icon(_ release: SharedRelease) -> NSImage? {
        release.repo.flatMap { icons[IconSource(folder: $0, platform: release.platform).key] }
    }

    /// 見た状態として残す。アプリが裏にある間に変わったことは、まだ見ていない。
    private func look(_ id: String, _ phase: String?, _ now: FlightProgress.Snapshot?) {
        #if !LAUNCHTOWER_UI_CHECK
        guard NSApp.isActive else { return }
        #endif
        if let now { flightSeen.look(Self.seenKey(id, phase), now) }
    }

    /// 頼まれなくても進める点検。このMacの中を読むだけの自動の点検に限り、同じ内容では一度だけ動かす。
    /// ビルド、ストアの読み取り、送信は始めない。
    private func autoCheck(_ release: SharedRelease, step: HandoffStep?) -> [String]? {
        guard let step, step.owner == "ai", step.state == "ready",
              step.command == ["resume", release.id, "--phase", "production", "--prepare"] else { return nil }
        return step.command
    }

    /// 公開を確認した後の操作。見せる、次へ進む、しまう。
    @ViewBuilder private func launchedControls(_ release: SharedRelease, flight: Flight, icon: NSImage?) -> some View {
        let day = release.arrival.flatMap { SimpleStatus.day($0.date) }
        let name = aliases[release.id] ?? release.app
        if let day {
            Text(day + (release.arrival.map { $0.regions.isEmpty ? "" : "　" + Self.regionNames($0.regions) } ?? ""))
                .font(.title3)
        }
        FittingRow {
            if let card = LaunchCard(flight: flight, name: name, day: day, icon: icon).image {
                let shared = Image(nsImage: card)
                ShareLink(item: shared, preview: SharePreview(name + "を公開しました", image: shared)) {
                    Label("画像で共有…", systemImage: "square.and.arrow.up")
                }
                .modifier(NextButtonLook(quiet: false))
                .launchTowerCheckID("simple-share")
            }
            Button("次のバージョンを準備…") { prepareNext(release) }
                .modifier(NextButtonLook(quiet: true))
                .launchTowerCheckID("simple-next-version")
        }
        FittingRow {
            if !reduceMotion {
                Button("もう一度見る") { replay += 1 }.launchTowerCheckID("simple-replay")
            }
            if let url = release.arrival?.page.flatMap(URL.init(string:)), url.scheme == "https", url.host == "apps.apple.com" {
                Link("ストアページを開く", destination: url)
            }
            Button("次のアプリを追加…") { openStartGuide(["--new-draft"]) }
                .launchTowerCheckID("simple-next-app")
        }
        .buttonStyle(.borderless)
        .tint(.launchTower)
    }

    /// 地域は国の名前で出す。多いときは数だけにする。
    private static func regionNames(_ codes: [String]) -> String {
        let japanese = Locale(identifier: "ja_JP")
        return codes.count > 3 ? "\(codes.count)の国と地域"
            : codes.map { japanese.localizedString(forRegionCode: $0) ?? $0 }.joined(separator: "、")
    }

    /// シンプル表示で、ボタンの下に小さく添えるもの。要る場面でだけ出す。
    @ViewBuilder private func simpleExtras(_ release: SharedRelease, phase: String?, waiting: Bool) -> some View {
        if waiting { storeWatch(release) }
        savedApproval(release)
        // 実機での確認は、テストの工程で、計画があり、残りか保留があるときだけ。全部合格なら出さない。
        if phase == "test", let qa = release.testing?.coverage, let note = qa.counts?.note ?? qa.unreadNote {
            HStack(spacing: 8) {
                Text(note).foregroundStyle(Color.subtle)
                Button("記録を見る") { openTaskDetails(phase: phase, target: "section-test") }
                    .buttonStyle(.borderless)
                    .launchTowerCheckID("simple-test-records")
            }
            .font(.callout)
        }
        if let line = focusLine(release, inSimple: true) {
            Text(line).font(.callout).foregroundStyle(Color.subtle).multilineTextAlignment(.center)
        }
    }

    /// 保存した承認が残っていることと、その取り消し。詳細を開かなくても、決めたことを変えられるようにする。
    @ViewBuilder private func savedApproval(_ release: SharedRelease) -> some View {
        ForEach(["submit", "publish"], id: \.self) { action in
            if let latest = release.operations?.first(where: { $0.action == "authorization-" + action && $0.state != "withdrawn" }),
               latest.state == "needs_owner" {
                Text(action == "submit" ? "以前の提出承認は確認票から再承認してください。" : "以前の公開承認は確認票から再承認してください。")
                    .font(.callout).foregroundStyle(Color.warning)
            } else if (release.operations ?? []).contains(where: { $0.action == "authorization-" + action && $0.state == "approved" }) {
                HStack(spacing: 8) {
                    Text(action == "submit" ? "審査への提出の承認を保存しています。" : "公開の承認を保存しています。")
                        .foregroundStyle(Color.subtle)
                    Button("取り消す…") { storedApproval = confirmation(release, action: action, withdraw: true) }
                        .buttonStyle(.borderless)
                        .tint(.launchTower)
                        .disabled(busy)
                        .launchTowerCheckID("simple-withdraw-" + action)
                }
                .font(.callout)
            }
        }
    }

    /// ストア待ちの間の、自動の確認。既定はオフ。オンにするのはここを押したときだけで、押すと通知の許可を求める。
    @ViewBuilder private func storeWatch(_ release: SharedRelease) -> some View {
        let words = SimpleStatus.watch(enabled: monitor.enabled, running: monitor.running,
                                       next: monitor.next.formatted(date: .omitted, time: .shortened),
                                       failed: monitor.readings[release.id]?.failure != nil, issue: monitor.issue)
        VStack(spacing: 6) {
            if let start = words.start {
                Button(start) { monitor.setEnabled(true) }
                    .modifier(NextButtonLook(quiet: true))
                    .launchTowerCheckID("simple-watch-start")
            }
            Text(words.detail).foregroundStyle(Color.subtle)
            if let trouble = words.trouble { Text(trouble).foregroundStyle(Color.warning) }
            if let stop = words.stop {
                Button(stop) { monitor.setEnabled(false) }
                    .buttonStyle(.borderless)
                    .launchTowerCheckID("simple-watch-stop")
            }
        }
        .font(.callout)
        .multilineTextAlignment(.center)
    }

    private func reviewView(_ release: SharedRelease, _ current: InlineReview) -> some View {
        let confirmed = current.confirmation
        let full = confirmed != nil || current.playDetails
        return VStack(spacing: 0) {
            HStack {
                Button("戻る", systemImage: "chevron.left") {
                    if full { review = InlineReview(releaseID: release.id, local: current.local) }
                    else { review = nil }
                }
                .launchTowerCheckID("simple-review-back")
                Spacer()
                Button("詳細") { openTaskDetails(phase: "production", target: "section-next") }
            }
            .buttonStyle(.borderless).tint(.primary).padding()
            ScrollView {
                VStack(spacing: 16) {
                    if !full {
                        SimpleAppIcon(icon: release.repo.flatMap { icons[IconSource(folder: $0, platform: release.platform).key] },
                                      name: release.app, seed: release.id)
                            .frame(width: 76, height: 76)
                    }
                    Text("審査に提出する内容を確認").font(.title.bold()).accessibilityAddTraits(.isHeader)
                    Text("\(release.app)　\(release.platformTitle)　\(release.version)（ビルド \(release.build)）")
                    if full {
                        VStack(alignment: .leading, spacing: 14) {
                            ApprovalPacketBody(packet: confirmed?.packet ?? current.local, expanded: true)
                            if let confirmed {
                                DisclosureGroup("送信する操作の詳細") {
                                    Text(confirmed.text).textSelection(.enabled)
                                }
                            }
                        }
                        .launchTowerCheckID("simple-review-full")
                        if current.playDetails {
                            Text("Play Console の「公開の概要」で、このバージョンと一緒に送られる変更、公開の管理がオンかを確認してください。オフの場合は審査通過後に自動公開されることがあります。確認してから審査に提出してください。")
                            if let url = release.console { Link("Play Consoleを開く", destination: url) }
                        } else if let confirmed {
                            SendConfirmation(publishing: false, digest: confirmed.digest, target: sendTarget(release.id)) { ready in
                                FittingRow {
                                    Button("承認だけ保存") { submitReviewed(confirmed, saveOnly: true) }
                                        .disabled(!ready)
                                        .launchTowerCheckID("simple-review-save")
                                    Button("承認して審査に提出") { submitReviewed(confirmed, saveOnly: false) }
                                        .modifier(NextButtonLook(quiet: false))
                                        .disabled(!ready)
                                        .launchTowerCheckID("simple-review-submit")
                                }
                            }
                            .id(confirmed.digest)
                        }
                    } else if let summary = current.local.review_summary {
                        ReviewSummaryView(summary: summary)
                        Button("確認票を読む") {
                            if release.platform == "android" { review?.playDetails = true }
                            else { perform(["submit", release.id], inlineReview: true) }
                        }
                        .modifier(NextButtonLook(quiet: false))
                        .launchTowerCheckID("simple-review-read")
                    }
                }
                .multilineTextAlignment(.leading)
                .frame(maxWidth: full ? 620 : 480)
                .padding(24)
                .frame(maxWidth: .infinity)
            }
            .id(full)
        }
    }

    private func submitReviewed(_ item: Approval, saveOnly: Bool) {
        guard !busy, let selectedID, review?.releaseID == selectedID,
              item.arguments == ["submit", selectedID], review?.confirmation?.digest == item.digest else { return }
        review = nil
        perform(item.arguments + [saveOnly ? "--save-approval" : "--approve", item.digest])
    }

    /// その場の質問。選択肢は同じ重さで縦に並べ、どれかを勧める見た目にしない。
    /// この画面で聞かない質問（続きの質問など）は、今までの質問のシートを開く。
    @ViewBuilder private func questionButtons(_ question: SimpleStatus.Question, release: SharedRelease) -> some View {
        if question.asksHere {
            VStack(spacing: 8) {
                ForEach(question.options) { option in
                    Button { answer(question.key, with: option.value, release: release) } label: {
                        Text(option.label).frame(maxWidth: .infinity)
                    }
                    .modifier(NextButtonLook(quiet: true))
                    .launchTowerCheckID("simple-answer-\(option.value)")
                }
            }
            .frame(width: 320)
        } else {
            Button("質問に答える…") { missingApp = StoreIdsTarget(id: SimpleStatus.app(of: release.id)) }
                .modifier(NextButtonLook(quiet: false))
                .launchTowerCheckID("simple-question-sheet")
        }
    }

    /// ストアの画面でする作業。まずストアを開く。開いた後は、その工程の今までの確かめ方（ストアの読み取りか、記録）を出す。
    @ViewBuilder private func storeWork(_ release: SharedRelease, phase: String?, step: HandoffStep, store: String,
                                        console: URL, key: String) -> some View {
        let opened = handoffs.state(key) == .console
        FittingRow {
            Button(opened ? "もう一度開く" : "\(store)を開く") { openStore(console, key: key, release: release) }
                .modifier(NextButtonLook(quiet: opened))
                .launchTowerCheckID(opened ? "simple-store-again" : "simple-store-open")
            if let phase, SimpleStatus.confirmedByStore.contains(step.code) {
                Button("外で済ませたので確認") {
                    perform(["resume", release.id, "--phase", phase, "--store"])
                }
                .modifier(NextButtonLook(quiet: !opened))
                .launchTowerCheckID("simple-store-done")
            } else {
                // 開く前は「〜を開く」だけが主ボタン。開いた後は、済んだことを記録するほうが主になる。
                primaryButton(release, phase: phase, step: step, quiet: !opened)
            }
        }
    }

    /// 質問の前に、ストアで先へ進んでいないかを読む。読めても次にすることが同じなら、そのことを言う。
    private func catchUp(_ release: SharedRelease) {
        perform(["resume", release.id, "--phase", "production", "--store"], inlineReview: false, settled: { problem in
            // 読めなかったとき（unconfirmedNote）は、質問に答えられない理由に見えないように、何が起きたかを先に言う。
            let lane = lane(HandsFreeRun.app(of: release.id))
            if let reason = lane.message, reason == lane.unconfirmedNote {
                lane.message = SimpleStatus.notCaughtUp(reason)
                lane.unconfirmedNote = lane.message
                return
            }
            guard problem == nil, let now = releases.first(where: { $0.id == release.id }),
                  Self.orderedSteps(now, phase: now.workflow?.default_phase).intake else { return }
            lane.message = SimpleStatus.caughtUp(lane.message)
        })
    }

    /// その場の質問の答えを保存する。`start --app <ID> --missing` と同じ保存で、決まっている値は変えない。
    /// ストアには何も送らない。保存の後、一覧を読み直して次の一手へ進む。
    private func answer(_ key: String, with value: String, release: SharedRelease, settled: ((String?) -> Void)? = nil) {
        guard let data = try? JSONSerialization.data(withJSONObject: [key: value]) else { return }
        perform(["start", "--app", SimpleStatus.app(of: release.id), "--missing", "--answers-json",
                 String(decoding: data, as: UTF8.self)], inlineReview: false, settled: settled)
    }

    /// ストアの管理画面をブラウザで開く。開けたときだけ、済んだことを伝えるボタンへ進める。
    private func openStore(_ console: URL, key: String, release: SharedRelease) {
        if NSWorkspace.shared.open(console) {
            message = nil
            handoffData = handoffs.saving(.console, for: key)
        } else {
            report("ブラウザで開けませんでした。", release: release)
        }
    }

    /// 受領の記録はこのMacだけ。「できた」で選択した版を点検する。ストアには何も送らない。
    private func runAsk(_ action: SimpleStatus.AskAction, ask: SimpleStatus.Ask, key: String, release: SharedRelease, code: String) {
        recentCopy = nil
        switch action {
        case .copy:
            guard let text = ask.text else { return }
            NSPasteboard.general.clearContents()
            if NSPasteboard.general.setString(text, forType: .string) {
                // 押した記録の添え書きを出す。前の結果の文は、結果を先に出す決まりなので、ここで下げる。
                recentCopy = (key, NSPasteboard.general.changeCount)
                message = nil
                handoffData = handoffs.saving(.copied, for: key)
            } else {
                report("コピーできませんでした。もう一度押してください。", release: release)
            }
        case .open:
            guard let folder = ask.folder else { return }
            if NSWorkspace.shared.open(URL(fileURLWithPath: folder, isDirectory: true)) {
                message = nil
                handoffData = handoffs.saving(.opened, for: key)
            } else {
                report("フォルダを開けませんでした。", release: release)
            }
        case .arrange:
            message = nil
            handoffData = handoffs.saving(.arranged, for: key)
        case .receive:
            message = nil
            handoffData = handoffs.saving(.received, for: key)
        case .done:
            recheck(release, code: code, key: key)
        }
    }

    private func recheck(_ release: SharedRelease, code: String, key: String) {
        perform(["prepare", release.id], inlineReview: false, handoff: (code, key))
    }

    /// 配信エンジンを通らない操作の結果を、その版の上に出す。
    private func report(_ text: String, release: SharedRelease) {
        let lane = lane(HandsFreeRun.app(of: release.id))
        lane.message = text
        lane.messageRelease = release.id
        lane.unconfirmedNote = text
    }

    private func currentPhase(_ release: SharedRelease) -> String? {
        release.workflow.flatMap {
            SimpleStatus.phase(simple: simple, selected: selectedPhase, defaultPhase: $0.default_phase,
                               available: Array($0.phases.keys), linked: linkedPhase)
        }
    }

    /// 直接開く記録や作業は、その項目を持つ工程に移動する。詳細で選んだ工程の保存値は変えない。
    private func openTaskDetails(phase: String?, target: String, step: String? = nil) {
        if simple {
            linkedPhase = phase
            simple = false
        }
        move(to: target, step: step)
    }

    private var journeySubject: JourneyRail.Subject? {
        selected.map { release in
            let phase = currentPhase(release)
            return JourneyRail.Subject(phase: phase, journey: phase.flatMap { release.workflow?.journey?[$0] },
                                       screenshots: release.checks?.first { $0.name == "screenshots" }?.state)
        }
    }

    /// 操作の結果の文も同じく、その版を見ているときだけ出す。別の版のビルドの失敗を、選び直した版の上に残さない。
    private var visibleMessage: String? {
        if let message, messageRelease == nil || messageRelease == selectedID { return message }
        // アプリを問わない操作（設定ファイルの読み込み、全体の再点検、一覧）の結果。
        return lanes[WorkLane.shared]?.message ?? lanes[WorkLane.list]?.message
    }

    /// 終わった操作の1行は、その版を見ているときだけ出す。
    private var visibleActivity: JourneyActivity? {
        guard let activity, activity.state == .running || activity.release == nil || activity.release == selectedID else { return nil }
        return activity
    }

    private func openStage(_ key: String) {
        guard let release = selected else { return }
        let testing = release.testing != nil && currentPhase(release) != "production"
        let section = ["setup": "section-registration", "preflight": "section-checks", "prepare": "section-checks",
                       "screenshots": "section-screenshots",
                       "build": "section-build", "test": testing ? "section-test" : "section-tasks",
                       "review": "section-build", "publish": "section-store"][key] ?? "section-tasks"
        move(to: section)
    }

    /// 次の一手の正本は `journey.next`。古い出力では工程一覧の先頭を使う。
    /// 自動の確認で読む工程。ストア待ちの版と、最初の質問が残る本番の版（ストアの画面で先に進めたことに気づくため）。
    /// 公開を確認した版は読まない。
    fileprivate static func watchedPhase(_ release: SharedRelease) -> String? {
        guard let phase = release.workflow?.default_phase else { return nil }
        let steps = orderedSteps(release, phase: phase)
        if steps.next?.category == "store_wait" { return phase }
        return steps.intake && release.track == "production" && release.arrival == nil ? "production" : nil
    }

    fileprivate static func orderedSteps(_ release: SharedRelease, phase: String?) -> (intake: Bool, next: HandoffStep?, steps: [HandoffStep]) {
        let steps = phase.flatMap { release.workflow?.phases[$0] } ?? []
        guard let journey = phase.flatMap({ release.workflow?.journey?[$0] }) else {
            let unanswered = release.intake.map { $0.saved_at == nil } ?? false
            return (unanswered, unanswered ? nil : steps.first, steps)
        }
        guard let next = journey.next else { return (false, steps.first, steps) }
        if next.code == "intake" { return (release.intake != nil, nil, steps) }
        guard let index = steps.firstIndex(where: { $0.code == next.code && $0.device == next.device }) else {
            return (false, next.step, steps)
        }
        var ordered = steps
        let chosen = ordered.remove(at: index)
        return (false, chosen, [chosen] + ordered)
    }

    private func move(to target: String, step: String? = nil) {
        if target != "section-next" { showDetails = true }
        jump = Jump(target: target, step: step, request: jump.request + 1)
    }

    @ViewBuilder private func details(_ release: SharedRelease) -> some View {
        HStack(alignment: .firstTextBaseline) {
            Text(aliases[release.id] ?? release.app).font(.largeTitle.bold()).accessibilityAddTraits(.isHeader)
                .launchTowerCheckID("release-detail-\(release.id)")
            Button("別名を付ける…", systemImage: "pencil") { aliasTarget = AliasTarget(id: release.id, name: release.app) }
                .labelStyle(SquareIconLabel()).buttonStyle(.borderless).help("別名を付ける")
        }
        Text("\(release.platformTitle)　\(release.version)（ビルド \(release.build)）")
            .foregroundStyle(Color.subtle)
        let phase = currentPhase(release)
        let (askIntake, nextStep, steps) = Self.orderedSteps(release, phase: phase)
        if let workflow = release.workflow, let phase {
            if workflow.phases.count > 1 {
                Picker("工程", selection: Binding(get: { phase }, set: {
                    linkedPhase = nil
                    selectedPhase = $0
                    UserDefaults.standard.set($0, forKey: location + "." + release.id)
                })) {
                    Text("テスト配信").tag("test")
                    Text("本番配信").tag("production")
                }
                .pickerStyle(.segmented)
            }
            if let flight = workflow.flight?[phase] {
                LaunchTowerView(flight: flight, key: "\(release.id)#\(phase)", workspace: workspace)
                    .id("\(release.id)#\(phase)")
            }
        }
        nextAction(release, phase: phase, step: nextStep, askIntake: askIntake)
            .jumpHighlight(highlighted == "section-next")
            .id("section-next")
            .launchTowerCheckID("section-next")
        goResults(release)
        DisclosureGroup("詳細と操作", isExpanded: $showDetails) {
            VStack(alignment: .leading, spacing: 18) {
                moreDetails(release, phase: phase, steps: steps)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.top, 12)
        }
        .launchTowerCheckID("release-details")
        #if LAUNCHTOWER_UI_CHECK
        .background {
            if release.intake?.saved_at != nil {
                DeliveryCheckAnchor(id: "saved-\(release.id)-\(showDetails ? "expanded" : "collapsed")")
                    .allowsHitTesting(false)
            }
        }
        #endif
    }

    /// The one thing to do now. Everything else lives under 詳細と操作.
    @ViewBuilder private func nextAction(_ release: SharedRelease, phase: String?, step: HandoffStep?, askIntake: Bool) -> some View {
        // 残りの作業がないときは、完了済みの項目を「次にすること」として出さない。
        let finished = !askIntake && (step.map { $0.state == "complete" } ?? false)
        WorkCard(title: finished ? "状況" : "次にすること") {
            if finished {
                Text(phase == "production" ? "本番配信は完了しています" : step?.title ?? "テスト配信の状況").font(.title3.bold())
                    .launchTowerCheckID("next-finished")
                if phase == "test", let coverage = release.testing?.coverage {
                    Text(coverage.title)
                    if !coverage.remaining.isEmpty { Button("未確認の操作を見る") { move(to: "section-test") } }
                }
            } else if askIntake, let intake = release.intake {
                Text("最初の質問に答える").font(.title3.bold())
                Button("質問に答える…") { openIntake(intake, release: release) }
                    .buttonStyle(.borderedProminent).tint(.launchTowerFill).controlSize(.large)
                    .launchTowerCheckID("intake-edit")
            } else if let step {
                Text([stepTitle(step), step.device].compactMap { $0 }.joined(separator: " · ")).font(.title3.bold())
                    .launchTowerCheckID("next-title-\(step.id)")
                // 理由ややることが空のときは、空の行や「やること:」だけの行を出さない。
                if !step.reason.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                    Text(step.reason).foregroundStyle(Color.subtle).textSelection(.enabled)
                        .fixedSize(horizontal: false, vertical: true)
                }
                if !step.resume_when.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                    Text("やること: \(SimpleStatus.plainTask(code: step.code, text: step.resume_when))").textSelection(.enabled)
                }
                primaryButton(release, phase: phase, step: step)
            } else {
                Text(release.next ?? "").font(.title3.bold())
            }
            // 対象が0件（このアプリは公開を確認済みのバージョンだけ）のときは出さない。対象なしで始めると、
            // 配信エンジンは見ている内容との照合を省くので、見ていないバージョンへ進むことがある。
            if !finished, !handsFree(release, toStore: false).targets.isEmpty {
                Divider()
                FittingRow {
                    Button("自動で進める") { storeRun = handsFree(release, toStore: false) }
                        .help("このアプリの進行中の全バージョンで、点検とビルドを続けて行います。ストアには何も送りません。")
                        .launchTowerCheckID("go-run")
                    Button("ストアの下書きまで進める…") { storeRun = handsFree(release, toStore: true) }
                        .launchTowerCheckID("go-store")
                }
            }
        }
        .disabled(busy)
    }

    private func handsFree(_ release: SharedRelease, toStore: Bool) -> HandsFreeRun {
        let app = HandsFreeRun.app(of: release.id)
        // 公開を確認済みのバージョンは対象に入れない（配信エンジンも同じ判定で外す）。
        let ids = HandsFreeRun.targets(app: app, releases: releases.map { item in
            (item.id, HandsFreeRun.isPublished(track: item.track,
                                               productionFlight: item.workflow?.flight?["production"]?.state))
        })
        return HandsFreeRun(app: app, name: aliases[release.id] ?? release.app, toStore: toStore, targets: ids)
    }

    private func startRun(_ run: HandsFreeRun) {
        ReleaseNotice.allow()
        // ビルドはこのMacで1件ずつ。ほかのアプリが先にビルドしていても、止まらずに順番を待つ。
        perform(run.arguments + ["--wait", "120"])
    }

    /// 追加した版が一覧に出たら選び、点検とビルドを始める。ストアには接続しない。
    /// 続けて追加したアプリは、それぞれを始める。点検とビルドの順番は、配信エンジンが待ち合わせる。
    private func startRegistered() {
        guard listLoad.failure == nil else { return }
        var apps = Set<String>()
        let ready = registered.compactMap { id in releases.first { $0.id == id } }.filter { release in
            let app = HandsFreeRun.app(of: release.id)
            return WorkLane.canStart(app, working: working, everyApp: everyApp) && apps.insert(app).inserted
        }
        guard let last = ready.last else { return }
        registered.removeAll { apps.contains(HandsFreeRun.app(of: $0)) }
        query = ""
        scopeFilter = "すべて"
        selectedID = last.id
        showList = false
        for release in ready { startRun(handsFree(release, toStore: false)) }
    }

    private var watchToggle: some View {
        // 下の「シンプル表示／現在地を隠す」のバーと同じ余白と文字の大きさ。オフで読み取りの失敗もないときは、切り替えだけを出す。
        VStack(alignment: .leading, spacing: 4) {
            HStack {
                Toggle("待機中と、最初の質問が残る本番の全バージョンを30分ごとに確認", isOn: Binding(get: { monitor.enabled }, set: { monitor.setEnabled($0) }))
                    .launchTowerCheckID("watch-store")
                if monitor.enabled {
                    Button("今すぐ確認") { Task { await monitor.checkDue(force: true) } }.disabled(busy || monitor.running)
                }
            }
            .font(.body)
            if monitor.enabled {
                Text((monitor.running ? "確認中" : "次回 " + monitor.next.formatted(date: .abbreviated, time: .shortened))
                     + "・終了中は停止・" + monitor.permission)
                if let issue = monitor.issue { Text(issue).foregroundStyle(Color.danger) }
            }
            if let id = selectedID, let result = monitor.readings[id] {
                // 読み取りの失敗は、オフにした後も出す。それ以外の状態の行は、オンのときだけ。
                if let failure = result.failure {
                    Text("このバージョンは取得失敗　" + failure.formatted()).foregroundStyle(Color.danger)
                }
                if !monitor.enabled {
                    EmptyView()
                } else if let success = result.success {
                    Text("このバージョンの最終確認 " + success.formatted() + (result.changed.map { "・変更検知 " + $0.formatted() } ?? "・変化なし"))
                } else { Text("このバージョンは未取得") }
            } else if monitor.enabled {
                let watched = selected.flatMap { Self.watchedPhase($0) } != nil
                Text(watched ? "このバージョンは未取得" : "このバージョンは自動確認の対象外（ストアの処理待ちか、最初の質問が残る本番のバージョンだけを読み取ります）")
            }
        }
        .font(.callout)
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.horizontal, 16)
        .padding(.top, 8)
    }

    private func selectNotice() {
        guard let id = monitor.destination, lanes[WorkLane.list]?.busy != true, !UnsavedInput.exists, listLoad.attempted,
              listLoad.failure == nil else { return }
        monitor.destination = nil
        guard releases.contains(where: { $0.id == id }) else {
            messageRelease = nil
            message = "通知の対象が一覧にありません。対象のバージョンを確認してください。" + StoreWatch.body(id)
            return
        }
        query = ""
        scopeFilter = "すべて"
        selectedID = id
        showList = false
    }

    private func apply(_ result: SharedResponse.Resumed) {
        guard let index = releases.firstIndex(where: { $0.id == result.id }) else { return }
        releases[index].apple_screen = result.apple_screen
        releases[index].region_comparison = result.region_comparison
        releases[index].workflow = result.workflow
        releases[index].readbacks = result.readbacks
        releases[index].checks = result.checks
        releases[index].start_checks = result.environment
        releases[index].store_conditions = result.store_conditions
        releases[index].publication_plan = result.publication_plan
        releases[index].testing = result.testing ?? releases[index].testing
        // Refresh reconciled request states without initiating a second store call.
        releases[index].operations = result.operations ?? releases[index].operations
    }

    private func stepTitle(_ step: HandoffStep) -> String {
        if step.code == "source", step.owner == "owner" { return step.title }
        return stepTitle(code: step.code, title: step.title)
    }

    private func stepTitle(code: String, title: String) -> String {
        SimpleStatus.plainTitle(code: code, title: ["source", "metadata"].contains(code) ? checkTitle(code) : title)
    }

    /// 理由コードごとに、その場で進められる操作を1つ出す。
    @ViewBuilder private func storeButtons(_ release: SharedRelease, phase: String?) -> some View {
        if let phase {
            Button("ストアの状態を確認") { perform(["resume", release.id, "--phase", phase, "--store"]) }
            if release.platform != "macos" {
                Button("端末のバージョンを確認…") { openDeviceRead(release, phase: phase) }
            }
        }
        if let console = release.console { Link("公式画面を開く", destination: console) }
    }

    /// `quiet` は、待つだけの場面（シンプル表示のストア待ち）で主ボタンの見た目にしないために使う。
    @ViewBuilder private func primaryButton(_ release: SharedRelease, phase: String?, step: HandoffStep,
                                            quiet: Bool = false) -> some View {
        let command = step.command ?? []
        Group {
            if step.code == "public_pages" {
                if release.workflow?.journey?["production"]?.next?.question?.key == "pages_place" {
                    Button("公開先を決める…") { missingApp = StoreIdsTarget(id: SimpleStatus.app(of: release.id)) }
                } else {
                    Button("下書きと公開ページの確認…") { pagesRelease = release }
                }
            } else if step.code == "apple_screen", release.apple_screen != nil {
                Button("App Store Connectの手順を確認") {
                    openTaskDetails(phase: phase, target: "section-apple-readback")
                }
                .launchTowerCheckID("apple-readback-open")
            } else if step.code == "managed_publishing", release.platform == "android", release.track == "production" {
                Button("「公開の管理」を記録…") { managedRelease = release }
                    .launchTowerCheckID("managed-publishing-open")
            } else if step.code == "review_feedback" {
                Button("指摘と修正を記録…") { openFeedback(release) }
                    .launchTowerCheckID("review-feedback")
            } else if ["play_publish", "play_resubmit"].contains(step.code) {
                FittingRow {
                    if step.code == "play_resubmit" {
                        Button("再提出の確認票…") { openPacket(release, action: "submit") }
                    }
                    if step.code == "play_publish" {
                        Button("公開前の確認事項…") { openPacket(release, action: "publish") }
                            .launchTowerCheckID("play-publication-checks")
                    } else if let console = release.console {
                        Link("Play Console を開く", destination: console)
                            .modifier(NextButtonLook(quiet: true))
                    }
                    Button("ストアの状態を再確認") { perform(["resume", release.id, "--phase", "production", "--store"]) }
                        .modifier(NextButtonLook(quiet: true))
                        .launchTowerCheckID("play-review-readback")
                }
            } else if let phase, let next = release.workflow?.journey?[phase]?.next, next.code == step.code,
                      next.device == step.device, next.question != nil {
                // 答えると片づく工程（テスターの決め方など）。工程の一覧に行が無いこともあるので、質問を開く。
                Button("質問に答える…") { missingApp = StoreIdsTarget(id: SimpleStatus.app(of: release.id)) }
            } else if let runLabel = DeliveryCommandText.runLabel(command, category: step.category) {
                Button(runLabel) { start(command, release: release) }
            } else if command.first == "approval-packet" {
                Button("内容を確認…") { openPacket(release, action: command.last ?? "submit") }
            } else if step.code == "artifact" {
                Button("アプリをビルド") { perform(["build", release.id, "--wait", String(buildWait)]) }
            } else if step.code == "source", step.owner == "owner", let repo = release.repo {
                let folder = URL(fileURLWithPath: repo, isDirectory: true)
                let record = folder.appendingPathComponent(".app-review-readiness.json")
                let missing = release.checks?.contains { check in
                    check.name == "source" && check.findings?.contains { $0.id == "MANUAL-READINESS-MISSING" } == true
                } == true
                FittingRow {
                    if missing, let template = Bundle.main.resourceURL?.appendingPathComponent("LaunchTowerTools/templates/app-review-readiness.json") {
                        Button("ひな形をFinderで表示") { NSWorkspace.shared.activateFileViewerSelecting([template]) }
                            .modifier(NextButtonLook(quiet: true))
                            .launchTowerCheckID("manual-template")
                    }
                    Button(missing ? "保存先を開く" : "記録をFinderで表示") {
                        if FileManager.default.fileExists(atPath: record.path) {
                            NSWorkspace.shared.activateFileViewerSelecting([record])
                        } else if !NSWorkspace.shared.open(folder) {
                            report("アプリのフォルダを開けません。保存場所を確認してください。", release: release)
                        }
                    }
                    .modifier(NextButtonLook(quiet: true))
                    .launchTowerCheckID("manual-location")
                    Button("再点検") { perform(["prepare", release.id]) }
                        .launchTowerCheckID("resume-run")
                }
            } else if ["source", "metadata", "screenshots", "build_preflight", "conditions", "local_audits"].contains(step.code) {
                Button("点検を実行") { perform(["prepare", release.id]) }
                    .launchTowerCheckID("resume-run")
            } else if ["account", "device", "declarations", "checklist", "storefront"].contains(step.code) {
                Button("確認結果を記録…") { openEvidence(step.code, release: release) }
            } else if step.code == "publication", release.canCheckPublication {
                if release.platform != "android" {
                    Button("App Storeで公開を確認") { perform(["verify-publication", release.id]) }
                }
                Button("地域別の確認結果を記録…") { openEvidence("publication", release: release) }
                    .modifier(NextButtonLook(quiet: quiet || release.platform != "android"))
            } else if phase == "test", let stage = TestStage(rawValue: step.code), stage != .distribution, release.testing != nil {
                let needsInstallation = stage == .qa && release.testing?.installedDevices.isEmpty == true
                Button(needsInstallation ? "インストールした端末を記録…" : "結果を記録…") {
                    testEntry = TestEntryTarget(release: release.id, stage: needsInstallation ? .installation : stage, device: step.device)
                }
                .launchTowerCheckID("next-record")
            } else if let phase, ["device_identity", "device_mismatch", "running_app_mismatch"].contains(step.code), release.platform != "macos" {
                Button("端末のバージョンを確認…") {
                    openDeviceRead(release, phase: phase, device: step.device ?? "",
                                   mode: step.code == "running_app_mismatch" ? "running_app" : "connected")
                }
                .launchTowerCheckID("device-read")
            } else if let intake = release.intake,
                      ["intake_production", "test_audience", "store_declarations", "child_law_attestation"].contains(step.code) {
                Button("質問の回答を編集…") { openIntake(intake, release: release) }
            } else if ["account_setup", "authentication", "connected_devices"].contains(step.code) {
                Button("始める前の確認…") { openPreflight(release) }
            } else if let console = release.console,
                      ["distribution", "test_approval", "registration", "production_access", "store_connection",
                       "store_build", "store_state", "conditions_draft", "play_review_save", "play_edit_reconcile"].contains(step.code) {
                Link("ストアの公式画面を開く", destination: console)
            } else {
                // この場に割り当てたボタンがない工程（AIエージェントの番など）。作業の一覧を開き、その工程の行まで移る。
                // シンプル表示から押したときは、詳細表示に切り替えてから移る。
                Button("作業の一覧で見る") { openTaskDetails(phase: phase, target: "section-tasks", step: step.id) }
            }
        }
        .modifier(NextButtonLook(quiet: quiet))
    }

    private func openPreflight(_ release: SharedRelease) {
        preflightID = release.id
        preflightReport = nil
        showPreflight = true
        perform(["preflight", release.id])
    }

    @ViewBuilder private var recordStatus: some View {
        if busy {
            ProgressView("記録中…").controlSize(.small)
        } else if let recordError {
            ScrollView {
                Text(recordError).foregroundStyle(Color.danger).textSelection(.enabled)
                    .frame(maxWidth: .infinity, alignment: .leading)
            }.frame(maxHeight: 90)
            .launchTowerCheckID("record-failure")
        }
    }

    private func saveRecord(_ arguments: [String], close: @escaping () -> Void) {
        recordError = nil
        perform(arguments, inlineReview: false, settled: { failure in
            if let failure {
                acceptedRisk = false
                recordError = failure
                shownInSheet(failure)
            } else {
                close()
            }
        })
    }

    private func openDeviceRead(_ release: SharedRelease, phase: String, device: String = "", mode: String = "connected") {
        deviceAlias = device
        deviceIdentifier = ""
        deviceMode = mode
        appVersion = ""
        appBuild = ""
        appEvidence = ""
        recordError = nil
        deviceRead = DeviceRead(initialAlias: device, id: release.id, phase: phase)
    }

    /// 保存できたら閉じる。断られたら、入力を残したまま理由をシートに出す。
    private func saveEvidence(_ arguments: [String]) {
        evidenceError = nil
        savingEvidence = true
        perform(arguments, inlineReview: false, settled: { error in
            savingEvidence = false
            if let error {
                evidenceError = error
                shownInSheet(error)
            } else {
                evidenceTarget = nil
            }
        })
    }

    private func evidenceForm(_ releaseID: String) -> some View {
        let dirty = !evidenceReference.isEmpty || !evidenceNote.isEmpty || !publicationSelection.isEmpty
            || !consoleRegions.isEmpty || !consoleSource.isEmpty || !publicationOutcome.isEmpty
        let release = releases.first { $0.id == releaseID }
        return VStack(alignment: .leading, spacing: 14) {
            Text("このバージョンの確認結果を記録").font(.title2.bold())
            if let release {
                Text("\(aliases[release.id] ?? release.app)　\(release.platformTitle)　\(release.version)（ビルド \(release.build)）")
            } else {
                Text("このバージョンは一覧にありません。閉じて、一覧から選び直してください。")
            }
            Picker("確認項目", selection: $evidenceCheck) {
                Text("アカウント・権限").tag("account")
                Text("申告の準備").tag("declaration_plan")
                Text("実機での確認").tag("device")
                Text("担当者による申告").tag("declarations")
                Text("提出前チェックリスト").tag("checklist")
                Text("ストアに保存した内容").tag("storefront")
                if release?.canCheckPublication == true { Text("公開後の入手確認").tag("publication") }
            }
            if evidenceCheck == "publication", let release {
                publicationFields(release)
            }
            TitledField(title: "本人が照合した画面・資料・操作の名前") { TextField("本人が照合した画面・資料・操作の名前", text: $evidenceReference) }
            TitledField(title: "照合した内容と結果") { TextField("照合した内容と結果", text: $evidenceNote, axis: .vertical).lineLimit(3...5) }
            Text("URL・メールアドレス・電話番号・パスワードや鍵は書けません。")
                .font(.caption).foregroundStyle(Color.subtle)
            if let evidenceError { Text(evidenceError).foregroundStyle(Color.danger).textSelection(.enabled) }
            HStack {
                if busy { ProgressView().controlSize(.small).accessibilityLabel("保存中") }
                Spacer()
                // 保存の途中では閉じない。閉じると、保存できなかった理由を出す場所がなくなる。
                CancelEditingButton(dirty: dirty) { evidenceTarget = nil }
                    .disabled(savingEvidence)
                Button(evidenceCheck == "publication" ? "選んだ地域の結果を保存" : "確認済みとして保存") {
                    let scope = evidenceCheck == "publication"
                        ? ["--region-state", publicationOutcome] + publicationSelection.sorted().flatMap { ["--region", $0] } : []
                    saveEvidence(["attest", releaseID, evidenceCheck, "--checked-by", "person", "--evidence=\(evidenceReference)", "--note=\(evidenceNote)"] + scope)
                }
                .buttonStyle(.borderedProminent).tint(.launchTowerFill)
                .disabled(busy || release == nil || evidenceReference.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || evidenceNote.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ||
                          (evidenceCheck == "publication" && (publicationSelection.isEmpty || publicationOutcome.isEmpty ||
                                                              release?.publication_plan?.issue != nil)))
            }
        }.padding(22).frame(width: 480)
        .disabled(savingEvidence)
        .tracksUnsavedInput(dirty)
        .interactiveDismissDisabled(busy || dirty)
    }

    @ViewBuilder private func publicationFields(_ release: SharedRelease) -> some View {
        let plan = release.publication_plan
        if let issue = plan?.issue { Text(issue).foregroundStyle(Color.warning) }
        if plan?.worldwide == true && release.platform == "android" {
            DisclosureGroup("Play Consoleで読み戻した配信対象国を保存", isExpanded: $editingConsoleRegions) {
                Text("管理画面にある対象国をすべて入力してください。配信方針は変わりません。")
                TextField("対象アプリの管理画面URL（クエリなし）", text: $consoleSource)
                TextField("全対象国の二文字コード（例 JP, US）", text: $consoleRegions)
                Button("対象国だけを保存して閉じる") {
                    let codes = IntakeRegionSelection.codes(consoleRegions)
                    guard let data = try? JSONEncoder().encode(["regions": codes]) else { return }
                    saveEvidence(["record-store-conditions", release.id, "--source", consoleSource,
                                  "--values-json", String(decoding: data, as: UTF8.self)])
                }
                .disabled(busy || !ConsoleRegionsInput.ready(note: evidenceNote, selected: !publicationSelection.isEmpty,
                                                             source: consoleSource, regions: consoleRegions))
                // 押せない理由を1行で出す。メモがあると押せないのは、この保存がメモを記録せずに閉じるため。
                if let problem = ConsoleRegionsInput.problem(note: evidenceNote, selected: !publicationSelection.isEmpty,
                                                             source: consoleSource, regions: consoleRegions) {
                    Text(problem).font(.caption).foregroundStyle(Color.subtle)
                }
            }
        }
        if !release.publicationRegions.isEmpty {
            Text("実際に確認した地域を選びます。全対象国の入手を確認すると完了です。")
            ScrollView {
                LazyVStack(alignment: .leading) {
                    ForEach(release.publicationRegions, id: \.self) { code in
                        let country = plan?.countries[code]
                        Toggle("\(code)　\(country?.label ?? "未確認")　\(country?.observed_at ?? "")",
                               isOn: Binding(get: { publicationSelection.contains(code) }, set: { on in
                            if on { publicationSelection.insert(code) } else { publicationSelection.remove(code) }
                        }))
                    }
                }
            }.frame(maxHeight: 145)
            let excluded = plan?.countries.filter { $0.value.state == "excluded" }.keys.sorted() ?? []
            if !excluded.isEmpty { Text("対象外　" + excluded.joined(separator: "、")) }
            Picker("選んだ地域の結果", selection: $publicationOutcome) {
                Text("結果を選ぶ").tag("")
                Text("対象のバージョンの入手を確認").tag("confirmed")
                Text("反映待ち").tag("waiting")
                Text("確認不能").tag("unavailable")
            }
        }
    }

    @State private var editingConsoleRegions = false

    private func openEvidence(_ check: String, release: SharedRelease) {
        publicationSelection = []
        publicationOutcome = ""
        consoleRegions = ""
        consoleSource = ""
        editingConsoleRegions = release.publicationRegions.isEmpty
        evidenceCheck = check
        evidenceNote = ""
        evidenceReference = ""
        evidenceError = nil
        evidenceTarget = EvidenceTarget(id: release.id)
    }

    private func openFeedback(_ release: SharedRelease) {
        feedbackError = nil
        feedbackResult = nil
        feedback = release
    }

    private func openPacket(_ release: SharedRelease, action: String) {
        approveAutoPublication = false
        packetID = release.id
        packetIsPlay = release.platform == "android"
        packetAction = action
        packetReport = nil
        showPacket = true
        loadPacket()
    }

    @ViewBuilder private func moreDetails(_ release: SharedRelease, phase: String?, steps: [HandoffStep]) -> some View {
        detailSection("作業の一覧", id: "section-tasks") {
            ResumePane(steps: steps, history: release.readbacks?.history ?? [],
                       // 中央の「次にすること」に同じ作業が出ていれば、先頭の行は要約だけにする。
                       firstShownAbove: steps.first.map { $0.id == Self.orderedSteps(release, phase: phase).next?.id } ?? false,
                       focus: jump.step, request: jump.step == nil ? 0 : jump.request) { arguments in
                start(arguments, release: release)
            }
            .disabled(busy)
        }
        if let testing = release.testing, phase != "production" {
            Divider()
            if let qa = testing.coverage {
                Text(qa.title).bold()
                ForEach(qa.remaining, id: \.self) { Text($0).textSelection(.enabled) }
            }
            TestingPane(testing: testing, releaseID: release.id, app: release.app, version: release.version,
                        build: release.build, busy: busy, save: perform)
                .id(release.id)
                .jumpHighlight(highlighted == "section-test")
                .id("section-test")
                .launchTowerCheckID("section-test")
        }
        Divider()
        detailSection("ストアと端末の状態", id: "section-store") {
            FittingRow { storeButtons(release, phase: phase) }
            .disabled(busy)
        }
        Divider()
        detailSection("ビルドと提出", id: "section-build") {
            if let previous = release.previous_review {
                Text(previous.message).textSelection(.enabled)
            }
            if let plan = release.apple_screen {
                if plan.preferred == "screen" && !plan.active && release.checks?.contains(where: { $0.name == "artifact" && $0.state != "pass" }) == true {
                    Text("APIキーを用意しておくのがおすすめです。ビルドの送信から審査への提出まで、ここから進められます。キーがなくても、下の手順で進められます。")
                    Button("APIキーの用意のしかた…") {
                        if let app = release.id.split(separator: "/").first { storeIdsApp = StoreIdsTarget(id: String(app)) }
                    }
                    .disabled(busy)
                    .launchTowerCheckID("apple-key-guide")
                }
                AppleReadbackForm(release: release, plan: plan, busy: busy,
                                  openRequest: jump.target == "section-apple-readback" ? jump.request : 0,
                                  open: { openPacket(release, action: "submit") }, perform: { perform($0) })
                    .id(release.id + "#" + plan.next)
                    .jumpHighlight(highlighted == "section-apple-readback")
                    .id("section-apple-readback")
                    .launchTowerCheckID("section-apple-readback")
            }
            Stepper("メモリや他のビルドを待つ上限　\(buildWait)分", value: $buildWait, in: 0...120)
            FittingRow {
                Button("アプリをビルド") { perform(["build", release.id, "--wait", String(buildWait)]) }
                if release.track == "production" {
                    Button("本番の確認票…") { openPacket(release, action: "submit") }
                        .launchTowerCheckID("approval-packet")
                }
                releaseMenu(release)
            }
            .disabled(busy)
            if let operations = release.operations, !operations.isEmpty {
                DisclosureGroup("ストア操作の履歴") {
                    ForEach(operations) { item in
                        LabeledContent(item.title, value: item.status)
                    }
                }
            }
        }
        Divider()
        detailSection("登録内容", id: "section-registration") {
            if release.track == "production" {
                if Self.answering(release) {
                    Button("質問に答えて進める…") { soloTarget = StoreIdsTarget(id: release.id) }.disabled(busy)
                } else {
                    Button("次のバージョンを準備…") { prepareNext(release) }.disabled(busy)
                }
            }
            HStack {
                if let intake = release.intake, intake.saved_at != nil {
                    Button("最初の質問の回答を編集…") { openIntake(intake, release: release) }
                        .launchTowerCheckID("intake-edit-saved")
                }
                Button("ストア側のIDを登録…") {
                    if let app = release.id.split(separator: "/").first { storeIdsApp = StoreIdsTarget(id: String(app)) }
                }
                Button("共通の回答・申告を編集…") {
                    if let app = release.id.split(separator: "/").first { missingApp = StoreIdsTarget(id: String(app)) }
                }
                .launchTowerCheckID("missing-questions")
            }
            .disabled(busy)
            if release.intake?.saved_at != nil && release.intake?.needsReview == true {
                Text("登録した設定が変わっています。回答を見直してください。")
                    .font(.callout).foregroundStyle(Color.subtle)
            }
        }
        Divider()
        detailSection("点検の結果", id: "section-checks") {
            FittingRow {
                Button("点検をやり直す") { perform(["prepare", release.id]) }
                Button("確認結果を記録…") { openEvidence("account", release: release) }
                Button("始める前の確認…") { openPreflight(release) }
                    .launchTowerCheckID("preflight-open")
            }
            .disabled(busy)
            let earlyChecks = (release.start_checks ?? []).filter {
                $0.state == "blocked" || $0.state == "not_checked" ||
                    ($0.name == "authentication" && $0.outcome != "credential_present")
            }
            if !earlyChecks.isEmpty {
                DisclosureGroup("始める前に対応する項目 \(earlyChecks.count)件") {
                    ForEach(earlyChecks) { check in
                        LabeledContent(check.title, value: check.status).padding(.vertical, 3)
                    }
                }
            }
            checkResults(release)
        }
        // 撮影と取り込みができるのは iOS と Google Play の対象版だけ（device-capture）。
        if ["ios", "android"].contains(release.platform) || !(release.images ?? []).isEmpty {
            Divider()
            detailSection("掲載画像", id: "section-screenshots") {
                if ["ios", "android"].contains(release.platform) {
                    captureHistory(release)
                    ScreenshotRouteList(checkState: release.checks?.first { $0.name == "screenshots" }?.state,
                                        releaseID: release.id, platform: release.platform)
                }
                if let images = release.images, !images.isEmpty {
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 110), spacing: 12)], spacing: 12) {
                        ForEach(images) { item in
                            VStack {
                                AsyncThumbnail(path: item.path, height: 106, maxPixelSize: 220, revision: releasesRevision,
                                               accessibilityLabel: "\(item.locale) \(item.slot) \(item.order)枚目")
                                Text("\(item.locale) · \(item.slot) · \(item.order)").font(.caption)
                            }
                        }
                    }
                }
            }
        }
    }

    @ViewBuilder private func captureHistory(_ release: SharedRelease) -> some View {
        if let events = release.capture_history, !events.isEmpty {
            Text("このバージョンの記録（新しい順）").font(.headline)
            if let total = release.capture_history_total, total > events.count {
                Text("全\(total)件のうち、新しい\(events.count)件を表示しています。残りも保存されています。").font(.caption)
            }
            Text("プレビューは現在のファイルです。記録時の画像と同じかは取り込み時に再確認します。")
                .font(.caption)
            LazyVStack(alignment: .leading) {
                ForEach(events) { event in
                    HStack(alignment: .top) {
                        AsyncThumbnail(path: event.path, height: 112, maxPixelSize: 240, revision: releasesRevision,
                                       accessibilityLabel: event.title)
                        VStack(alignment: .leading) {
                            Text(event.title).font(.callout)
                            Text(event.path).font(.caption).textSelection(.enabled)
                            Text("SHA-256　" + String(event.sha256.prefix(12))).font(.caption)
                            if event.backup != nil {
                                Text("別ファイルに復元")
                                Text("python3 delivery/launchtower.py device-capture restore \(release.id) \(event.id) --out <新しいファイル.png>")
                                    .font(.caption.monospaced()).textSelection(.enabled)
                            }
                        }
                    }
                }
            }
        } else {
            Text("このバージョンの作業記録はありません。撮影済みの画像も記録できます。").font(.caption)
        }
    }

    private func detailSection(_ title: String, id: String? = nil, @ViewBuilder content: () -> some View) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            if let id {
                Text(title).font(.headline).accessibilityAddTraits(.isHeader).id(id).launchTowerCheckID(id)
            } else {
                Text(title).font(.headline).accessibilityAddTraits(.isHeader)
            }
            content()
        }
        .jumpHighlight(id != nil && highlighted == id)
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func releaseMenu(_ release: SharedRelease) -> some View {
        let onScreen = release.apple_screen?.active == true
        let canSubmit = !onScreen && (release.platform != "android" || release.draft_settings?.play_production == true)
        let canPublish = release.platform != "android" && release.apple_screen?.automatic != true
        return Menu("その他の操作") {
            Section("テストと素材") {
                Button("登録した実機テストを実行") { perform(["qa", release.id]) }
                Button("CIのテスト結果を読み込む…") { importFile(command: "import-qa", releaseID: release.id) }
                Button("スクリーンショットを撮り直す") { perform(["capture", release.id]) }
            }
            if !onScreen {
                Section("ストアに保存する") {
                    // ストアに書き込むので、メニュー1回では実行しない。アプリ名・版・送り先を示す確認を挟む。
                    Button("紹介文と画像の下書きを保存…") { start(["draft", release.id], release: release) }
                    if release.platform != "android" {
                        Button("提出するビルドをアップロード…") { start(["upload-build", release.id], release: release) }
                        Button("審査の下書きを用意…") { start(["review-draft", release.id], release: release) }
                    }
                }
            }
            Section("審査と公開") {
                if canSubmit {
                    Button("審査に提出する内容を表示…") { perform(["submit", release.id]) }
                } else if onScreen {
                    Button("App Store Connectの手順を確認") {
                        openTaskDetails(phase: "production", target: "section-apple-readback")
                    }
                } else if let console = release.console {
                    Link("Play Consoleを開く", destination: console)
                }
                if release.platform == "android", release.track == "production", canSubmit {
                    Button("「公開の管理」を記録…") { managedRelease = release }
                }
                if canPublish {
                    Button("公開する内容を表示…") { perform(["publish", release.id]) }
                }
                if release.track == "production" {
                    Button("ポリシーとサポートページ…") { pagesRelease = release }
                    Button("審査の指摘と修正を記録…") { openFeedback(release) }
                }
                // ストアへすぐ送るので、メニュー1回では実行しない。アプリ名・版・送信先を示す確認を挟む。
                if (release.operations ?? []).contains(where: { $0.action == "authorization-submit" && $0.state == "approved" }) {
                    if canSubmit {
                        Button("保存した承認で審査に提出…") { storedApproval = confirmation(release, action: "submit") }
                    }
                    // 取り消しはストアに何も送らないが、承認が消えるので、同じく確認を挟む。
                    Button(StoredApprovalConfirmation.withdrawLabel("submit")) {
                        storedApproval = confirmation(release, action: "submit", withdraw: true)
                    }
                }
                if release.platform != "android", (release.operations ?? []).contains(where: { $0.action == "authorization-publish" && $0.state == "approved" }) {
                    if canPublish {
                        Button("保存した承認で公開する…") { storedApproval = confirmation(release, action: "publish") }
                    }
                    Button(StoredApprovalConfirmation.withdrawLabel("publish")) {
                        storedApproval = confirmation(release, action: "publish", withdraw: true)
                    }
                }
                Button("審査と公開の状況を取得") { perform(["store-status", release.id]) }
                if release.platform != "android" {
                    Button("App Storeで公開されたか確認") { perform(["verify-publication", release.id]) }
                        .disabled(!release.canCheckPublication)
                }
            }
        }
        .fixedSize()
    }

    private func confirmation(_ release: SharedRelease, action: String, withdraw: Bool = false) -> StoredApprovalConfirmation {
        StoredApprovalConfirmation(releaseID: release.id, action: action, app: aliases[release.id] ?? release.app,
                                   version: release.version, build: release.build, platform: release.platform,
                                   platformTitle: release.platformTitle, withdraw: withdraw)
    }

    @ViewBuilder private func checkResults(_ release: SharedRelease) -> some View {
        let checks = release.checks ?? []
        // 結果や指摘があるものを先に出し、まだ確かめていないものは件数にまとめる。
        let untouched = checks.filter { !["pass", "blocked", "stale"].contains($0.state) && ($0.findings ?? []).isEmpty }
        ForEach(checks.filter { check in !untouched.contains { $0.name == check.name } }) { check in
            checkRow(check, release: release)
        }
        if !untouched.isEmpty {
            DisclosureGroup("未確認の項目 \(untouched.count)件") {
                ForEach(untouched) { check in checkRow(check, release: release) }
            }
        }
    }

    private func checkRow(_ check: SharedCheck, release: SharedRelease) -> some View {
            DisclosureGroup {
                Text(check.message).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading)
                if check.checked_by != nil || (check.state == "pass" && ["account", "checklist", "declarations", "device", "storefront"].contains(check.name)) {
                    Text(proofLabel(check.checked_by, check.checked_at, check.evidence)).font(.caption).textSelection(.enabled)
                }
                ForEach(check.records ?? []) { row in
                    UpdateObservationForm(row: row, busy: busy) { args in
                        perform(["update-record", release.id, row.id] + args)
                    }.id(release.id + row.id + (row.checked_at ?? ""))
                }
                ForEach(Array((check.findings ?? []).enumerated()), id: \.offset) { _, finding in
                    if let title = finding.title, let key = finding.finding_key {
                        VStack(alignment: .leading, spacing: 4) {
                            Text(title).textSelection(.enabled)
                            if let notice = finding.owner_notice {
                                Text(notice).font(.caption).foregroundStyle(Color.warning)
                            } else if finding.review_stale == true {
                                Text("ビルドまたは確認条件が変わりました").font(.caption)
                            }
                            if finding.accepted_risk != nil { Text("高・未対応（承知のうえ）").foregroundStyle(Color.warning) }
                            if let decision = finding.accepted_risk ?? finding.resolution ?? finding.confirmed_issue {
                                Text(proofLabel(decision.checked_by, decision.checked_at, nil)).font(.caption)
                                Text([decision.note, decision.evidence, decision.packaged_manifest].compactMap { $0 }.joined(separator: "\n"))
                                    .font(.caption).textSelection(.enabled)
                            }
                            if finding.id?.hasPrefix("MANUAL-") == true {
                                Text("手動確認の結果を .app-review-readiness.json に記録し直して、点検をやり直してください。")
                                    .font(.caption).textSelection(.enabled)
                                if finding.id == "MANUAL-READINESS-MISSING",
                                   let template = Bundle.main.resourceURL?.appendingPathComponent("LaunchTowerTools/templates/app-review-readiness.json") {
                                    Button("ひな形をFinderで表示") { NSWorkspace.shared.activateFileViewerSelecting([template]) }
                                }
                            } else if check.audit_complete == true && release.checks?.contains(where: { $0.name == "artifact" && $0.state == "pass" }) == true {
                                Button("この指摘を確認…") {
                                    findingOutcome = ""
                                    findingReason = ""
                                    findingEvidence = ""
                                    acceptedRisk = false
                                    recordError = nil
                                    findingReview = FindingReview(riskConfirmation: finding.risk_confirmation, id: key, release: release.id, title: title)
                                }
                            }
                        }.padding(.vertical, 3)
                    }
                }
                ForEach(check.storefronts ?? []) { storefront in
                    if let url = storefront.url, let version = storefront.version {
                        Link(destination: url) {
                            Label("\(storefront.region) · \(version) · \(storefront.matches ? "一致" : "不一致")",
                                  systemImage: storefront.matches ? "checkmark.circle" : "exclamationmark.triangle")
                        }
                    } else {
                        Text("\(storefront.region) · 公開情報を取得できません")
                    }
                }
            } label: {
                VStack(alignment: .leading, spacing: 3) {
                    let category = ["additional_qa": " · 追加のテスト", "unverified_risk": " · 未確認のリスク",
                                    "observed_failure": " · 確認済みの問題"][check.category ?? ""] ?? ""
                    HStack(alignment: .firstTextBaseline, spacing: 8) {
                        Label(checkTitle(check.name) + category, systemImage: check.symbol)
                        if !check.stateLabel.isEmpty {
                            Text(check.stateLabel).font(.caption)
                                .foregroundStyle(check.state == "blocked" ? Color.warning : Color.subtle)
                        }
                    }
                    if let advice = check.rulesUpdated {
                        Text(advice.message).font(.caption).foregroundStyle(Color.subtle)
                    }
                    if let counts = check.findingCounts {
                        Text(counts.summary).font(.caption).foregroundStyle(Color.subtle)
                        if counts.resolved > 0 {
                            Text("確認済みの指摘 \(counts.resolved)件")
                                .font(.caption).foregroundStyle(Color.subtle)
                        }
                    }
                }
            }
    }

    private func storeConditions(_ conditions: [StoreCondition]) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("ストアで取得した条件").font(.headline)
            ForEach(conditions) { condition in
                if let fields = condition.fields {
                    Text(condition.title).font(.subheadline.bold())
                    ForEach(fields.keys.sorted(), id: \.self) { key in
                        if let entry = fields[key] {
                            conditionRow(key, entry.value.text, entry.source, entry.observed_at, entry.unavailable_since)
                        }
                    }
                } else {
                    conditionRow(condition.title, condition.value?.text ?? "未取得", condition.source,
                                 condition.observed_at, condition.unavailable_since)
                }
            }
        }
        .launchTowerCheckID("store-conditions")
    }

    private func conditionRow(_ title: String, _ value: String, _ source: URL?, _ date: String?, _ unavailable: String?) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            LabeledContent(title, value: value)
            if let source, let date { Link("確認元 · \(date)", destination: source).font(.caption) }
            if let unavailable { Text("再取得できなかった日時 \(unavailable)").font(.caption) }
        }
    }

    private func checkTitle(_ name: String) -> String {
        [
            "conditions": "配信条件", "screenshots": "掲載画像", "artifact": "署名済みのビルド",
            "build_preflight": "配布設定", "source": "ソースコードの点検", "metadata": "ストアの紹介文",
            "account": "アカウントと権限", "device": "対象バージョンの実機確認", "declarations": "申告",
            "checklist": "提出前チェックリスト", "storefront": "ストアに保存した内容",
            "qa": "登録したテスト", "test_regressions": "実機テストで見つかった重大な問題",
            "account_setup": "ストアの認証・契約", "store_declarations": "ストアの未確定申告",
            "child_law_attestation": "児童関連法令の準拠保証", "production_access": "Google Playの製品版アクセス", "publication": "公開確認"
        ][name] ?? name
    }

    private func importFile(command: String, releaseID: String? = nil) {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.json]
        panel.begin { response in
            if response == .OK, let url = panel.url {
                perform([command] + (releaseID.map { [$0] } ?? []) + [url.path])
            }
        }
    }

    /// 一覧を読めなかったとき。空の案内は出さず、読めなかったことと読み直しだけを示す。
    @ViewBuilder private func listUnavailable(_ reason: String) -> some View {
        Label("アプリ一覧を読み込めません", systemImage: "exclamationmark.triangle")
            .font(.title2.bold())
            .accessibilityAddTraits(.isHeader)
            .launchTowerCheckID("list-unavailable")
        Text(reason).textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
        Text("読み込みに失敗しても、保存したデータは消していません。").foregroundStyle(Color.subtle)
        if DeveloperToolsInstallButton.applies(to: reason) { DeveloperToolsInstallButton() }
        Button("読み込みを再試行", systemImage: "arrow.clockwise") { perform(["list"]) }
            .buttonStyle(.borderedProminent).tint(.launchTowerFill)
            .disabled(lanes[WorkLane.list]?.busy == true)
            .launchTowerCheckID("list-retry")
    }

    /// 一覧の読み込みに失敗した。案件が手元にあれば残して上の欄で知らせ、なければ理由は中央の表示だけに出す。
    private func listFailed(_ reason: String) {
        listLoad.failed(reason)
        // 理由は上の知らせの欄（案件がないときは中央）に出す。操作の結果の文には重ねない。
        lane(WorkLane.list).message = nil
        listFailureNote = nil
    }

    private func perform(_ arguments: [String], onFinish: ((String?) -> Void)? = nil) {
        perform(arguments, inlineReview: false, onFinish: onFinish)
    }

    private static let notStarted = "開始していません。ほかの処理が終わってから、もう一度押してください。"

    /// `onFinish` はテストの記録の保存専用。`settled` は、保存できたか（できなければ理由）をシートへ返すだけで、
    /// 結果の反映は今までの経路のまま行う。
    private func perform(_ arguments: [String], inlineReview: Bool, handoff: (code: String, key: String)? = nil,
                         onFinish: ((String?) -> Void)? = nil, settled: ((String?) -> Void)? = nil) {
        let key = WorkLane.key(arguments)
        let lane = lane(key)
        if key == WorkLane.list, !listQueue.request(whileBusy: lane.busy) {
            // 実行中に来た読み直し（追加したアプリの反映など）は捨てずに、終わった後に行う。
            return
        }
        guard WorkLane.canStart(key, working: working, everyApp: everyApp), arguments != ["prepare"] || working.subtracting([WorkLane.list]).isEmpty else {
            // 同じアプリの作業中などに押された操作は始めない。始めなかったことを、押した場所で必ず伝える。
            let notStarted = Self.notStarted
            if let onFinish { onFinish("実行中の処理が終わってから保存してください。") }
            else if let settled { settled(notStarted) }
            else if arguments[0] == "approval-packet", !inlineReview { packetError = notStarted }
            else if arguments[0] == "preflight" { preflightError = notStarted }
            else if arguments[0] == "intake" { intakeError = notStarted }
            else if arguments[0] == "record-rejection" { feedbackError = notStarted }
            else if lane.message == nil {
                lane.messageRelease = nil
                lane.message = notStarted
            } else if lane.message?.contains(notStarted) != true {
                // 始めなかったことを先に置く。シンプル表示は1行目だけを出すので、後ろに足すと見えない。
                lane.message = [notStarted, lane.message].compactMap { $0 }.joined(separator: "\n")
            }
            return
        }
        lane.busy = true
        lane.message = nil
        lane.unconfirmedNote = nil
        lane.buildLog = nil
        let control = LaunchTowerCallControl()
        lane.runningControl = control
        lane.cancelling = false
        // アプリを問わない前の結果は、次の操作を始めたら下げる。
        for other in [WorkLane.shared, WorkLane.list] where other != key { lanes[other]?.message = nil }
        let deviceAlias = deviceAlias.trimmingCharacters(in: .whitespacesAndNewlines)
        let started = recordRevision
        var running = JourneyActivity(arguments: arguments)
        lane.activity = running
        // `go` はアプリ全体の操作。今見ている版がそのアプリのものなら、結果はその版の上に出す。
        lane.messageRelease = running.release
            ?? (arguments[0] == "go" ? selectedID.flatMap { HandsFreeRun.app(of: $0) == arguments[1] ? $0 : nil } : nil)
        let checkingPreflight = arguments[0] == "preflight"
        let checkingPacket = arguments[0] == "approval-packet"
        let previewingApproval = arguments.count == 2 && ["submit", "publish"].contains(arguments[0])
        let savingIntake = arguments[0] == "intake"
        if savingIntake { intakeError = nil }
        if checkingPreflight { preflightError = nil }
        if checkingPacket { packetError = nil }
        let script = Bundle.main.resourceURL?
            .appendingPathComponent("LaunchTowerTools/delivery/launchtower.py").path ?? ""
        let folder = workspace.path
        // 続けて行う作業（`go` と `resume`）は、どの部分が始まったかを途中で受け取り、シンプル表示の言葉にする。
        lane.stage = nil
        let stages: AsyncStream<SimpleStatus.Stage>.Continuation?
        let onProgress: (@Sendable (String, String?) -> Void)?
        if ["go", "resume"].contains(arguments[0]) {
            let (notes, feed) = AsyncStream.makeStream(of: SimpleStatus.Stage.self, bufferingPolicy: .bufferingNewest(1))
            stages = feed
            onProgress = { name, release in _ = feed.yield(SimpleStatus.Stage(name: name, release: release)) }
            // 終わった操作の知らせが遅れて届いても、次の操作の表示にしない。
            Task { for await note in notes where lane.runningControl === control { lane.stage = note } }
        } else {
            stages = nil
            onProgress = nil
        }
        Task {
            // 途中で抜けた場合も含め、成否が分からないままの「実行中」を残さない。
            var outcome = JourneyActivity.State.failed
            // 終了の通知の題を決める材料。止まった作業があるか、次があなたの作業か。
            var stopped = false
            var personTurn = false
            defer {
                stages?.finish()
                if lane.cancelling && outcome == .failed {
                    let confirmed = "中止後は保存済みの記録だけを表示します。実行中だった工程の結果は未確認です。"
                    lane.message = [lane.message, confirmed].compactMap { $0 }.joined(separator: " ")
                    _ = listQueue.request(whileBusy: true)
                }
                lane.stage = nil
                running.state = outcome
                lane.activity = arguments == ["list"] && outcome == .finished ? nil : running
                // 時間のかかる作業は、ほかのアプリを見ている間に終わったら知らせる。本人が中止したときは出さない。
                if !lane.cancelling, !NSApp.isActive, ["go", "build"].contains(arguments[0]), arguments.count > 1 {
                    // `go` はアプリ全体の操作。押したら、見ていたバージョン（なければそのアプリの先頭）へ移る。
                    let sameApp = releases.filter { HandsFreeRun.app(of: $0.id) == arguments[1] }
                    let target = running.release
                        ?? sameApp.first(where: { $0.id == selectedID })?.id ?? sameApp.first?.id
                    let release = releases.first { $0.id == target }
                    let one = running.release != nil || sameApp.count == 1
                    ReleaseNotice.post(
                        title: RunNotice.title(command: arguments[0], failed: outcome == .failed || stopped, mine: personTurn),
                        body: RunNotice.body(app: release.map { aliases[$0.id] ?? $0.app },
                                             version: one ? release?.version : nil, build: one ? release?.build : nil),
                        release: target)
                }
                lane.runningControl = nil
                lane.cancelling = false
                lane.busy = false
                if key != WorkLane.list { recordRevision &+= 1 }
                if lanes[WorkLane.list]?.busy != true, listQueue.take() { reloadQueuedList() }
            }
            do {
                let first: Data
                let reply: SharedResponse?
                do {
                    // 応答の読み取りも画面の外で行う。案件が多いと一覧は数MBになり、画面側で読むと操作が引っかかる。
                    (first, reply) = try await Task.detached { () throws -> (Data, SharedResponse?) in
                        let data = try Self.call(script, folder, arguments, control: control, onProgress: onProgress)
                        return (data, try? JSONDecoder().decode(SharedResponse.self, from: data))
                    }.value
                } catch {
                    throw EngineFailure.launch
                }
                guard let decoded = reply else {
                    throw EngineFailure.unreadable
                }
                if previewingApproval || DeliveryCommandText.sends(arguments),
                   let response = (try? JSONSerialization.jsonObject(with: first)) as? [String: Any],
                   response["outcome"] as? String == "unknown" || (decoded.error != nil && decoded.state != nil) {
                    // 結果不明を「送っていない」に置き換えない。照会だけの場合は catch で区別する。
                    throw EngineFailure.unreadable
                }
                outcome = decoded.error != nil ? .failed : decoded.state == "approval_changed" ? .notRun : .finished
                if arguments[0] == "record-rejection" {
                    let expected = arguments.contains(where: { $0.hasPrefix("--fixed=") }) ? "fix_recorded" : "recorded"
                    if decoded.error == nil && decoded.state != expected { throw EngineFailure.unreadable }
                    if decoded.error?.contains("--phase production --store") == true {
                        feedbackError = "ストアの最新の差し戻しを確認できません。状態を読み直してから、もう一度記録してください。"
                    } else {
                        feedbackError = decoded.error
                    }
                    if decoded.error == nil {
                        feedbackResult = decoded.state == "fix_recorded" ? "対応を記録しました。再点検後、確認票で内容を見直してください。" : "指摘と担当を記録しました。"
                    }
                }
                if savingIntake, let error = decoded.error {
                    intakeError = error
                    return
                }
                if checkingPreflight {
                    // 閉じて別の版で開き直した後に届いた結果は、その版の結果として見せない。
                    guard preflightID == arguments[1] else { return }
                    preflightError = decoded.error
                    if let result = decoded.preflight { preflightReport = result }
                    return
                }
                if inlineReview {
                    guard simple, let selectedID, selectedID == arguments[1] else { return }
                    if let error = decoded.error {
                        review = nil
                        lane.message = error
                        return
                    }
                    if checkingPacket, let packet = decoded.approval_packet,
                       packet.matches(action: "submit", screenActive: false, automatic: nil),
                       selected?.apple_screen?.active != true,
                       packet.review_summary != nil {
                        review = InlineReview(releaseID: arguments[1], local: packet)
                        return
                    }
                    // 確認だけの応答に限る。保存済みの承認を使う呼び出しは行わない。
                    guard arguments == ["submit", selectedID], let current = review, current.releaseID == selectedID,
                          let digest = decoded.confirmation,
                          let approval = Approval(arguments: arguments, digest: digest, response: first),
                          Set(current.local.sections.map(\.id)).isSubset(of: Set(approval.packet.sections.map(\.id))) else {
                        review = nil
                        outcome = .failed
                        lane.message = DeliveryCommandText.sendingResult("submit", state: decoded.state) ?? Approval.unreadable
                        return
                    }
                    review?.confirmation = approval
                    return
                }
                if checkingPacket {
                    guard packetID == arguments[1] else { return }
                    approveAutoPublication = false
                    let apple = releases.first { $0.id == packetID }?.apple_screen
                    guard decoded.error == nil, let report = decoded.approval_packet,
                          report.matches(action: packetAction, screenActive: apple?.active == true, automatic: apple?.automatic) else {
                        packetReport = nil
                        packetError = decoded.error ?? Approval.unreadable
                        outcome = .failed
                        return
                    }
                    packetReport = report
                    return
                }
                lane.buildLog = decoded.build_stop?.log ?? decoded.go?.log ?? decoded.resume?.progress?.compactMap(\.log).first
                if arguments[0] == "resume" {
                    lane.message = decoded.error ?? decoded.resume?.local_issue ?? decoded.resume?.message
                        ?? decoded.resume?.progress?.compactMap(\.message).first
                    // 応答にエラーがなくても、確かめられなかった結果は済んだように見せない（シンプル表示で橙の理由にする）。
                    if decoded.error == nil, let resumed = decoded.resume,
                       SimpleStatus.resumeFailed(localIssue: resumed.local_issue, outcomes: (resumed.progress ?? []).map(\.outcome)) {
                        lane.unconfirmedNote = lane.message
                    }
                    let target = arguments.dropFirst().first
                    if let result = decoded.resume, result.id == target, result.workflow != nil { apply(result) }
                    if let settled, arguments.contains("--store") {
                        let store = decoded.resume?.progress?.first { $0.check == "store" }
                        let observed = decoded.resume?.id == target && store?.outcome == "observed"
                        let problem = decoded.error ?? decoded.resume?.local_issue
                            ?? (observed ? nil : store?.message ?? "ストアの状態を確認できませんでした。接続と権限を確認してください。")
                        if problem != nil { outcome = .failed }
                        settled(problem)
                    } else if let settled {
                        let response = decoded.resume
                        let alias = deviceAlias
                        let row = response?.progress?.first { $0.check == "device" && $0.device == alias }
                        let latest = response?.readbacks?.history.first {
                            $0.kind == "device" && $0.subject == alias && $0.release_id == target
                        }
                        let verified = response?.id == target && row?.outcome == latest?.outcome
                        let problem = decoded.error ?? response?.local_issue ?? SimpleStatus.deviceProblem(
                            requested: alias, returned: verified ? row?.device : nil, outcome: row?.outcome,
                            detail: latest?.message)
                        if problem != nil { outcome = .failed }
                        lane.message = problem ?? "端末のバージョンとビルドが一致しました。"
                        settled(problem)
                    }
                    return
                }
                if let onFinish {
                    if let error = decoded.error {
                        onFinish(error)
                    } else if let testing = decoded.testing, let index = releases.firstIndex(where: { $0.id == arguments[1] }) {
                        releases[index].testing = testing
                        if let testSteps = decoded.test_workflow {
                            releases[index].workflow?.phases["test"] = testSteps
                            if testSteps.first?.state == "complete", releases[index].track == "production" {
                                releases[index].workflow?.default_phase = "production"
                            } else {
                                releases[index].workflow?.default_phase = "test"
                            }
                        }
                        // 打ち上げ状態も保存後の内容に合わせる（対象1案件のみ取得）。待つ間に一覧が入れ替わるので、位置は取り直す。
                        if let data = try? await Task.detached(operation: { try Self.call(script, folder, ["status", arguments[1]]) }).value,
                           let updated = try? JSONDecoder().decode(SharedRelease.self, from: data),
                           let index = releases.firstIndex(where: { $0.id == arguments[1] }) {
                            releases[index].workflow?.flight = updated.workflow?.flight
                            releases[index].workflow?.journey = updated.workflow?.journey
                            if let phase = updated.workflow?.default_phase { releases[index].workflow?.default_phase = phase }
                        }
                        onFinish(nil)
                    } else {
                        outcome = .failed
                        onFinish("テストの保存結果を読み込めませんでした。")
                    }
                    return
                }
                lane.message = decoded.error ?? decoded.migrationError ?? decoded.ledger_warning
                var recordProblem: String?
                if arguments.first == "start", arguments.contains("--missing"), decoded.error == nil {
                    guard let report = try? JSONDecoder().decode(MissingQuestionsResponse.self, from: first).start_missing,
                          report.app == arguments[2], let added = report.added else { throw EngineFailure.unreadable }
                    if added.isEmpty {
                        outcome = .notRun
                        recordProblem = "保存済みの回答は変更していません。「共通の回答・申告を編集」で確認できます。"
                        lane.message = recordProblem
                    }
                } else if arguments.first == "record-readback", arguments.dropFirst(2).first == "running_app", decoded.error == nil {
                    let latest = decoded.readbacks?.history.first
                    let alias = deviceAlias
                    let valid = latest?.kind == "running_app" && latest?.release_id == arguments[1]
                    recordProblem = SimpleStatus.deviceProblem(requested: alias, returned: valid ? latest?.subject : nil,
                                                               outcome: latest?.outcome, detail: nil)
                    if recordProblem != nil { outcome = .failed }
                    lane.message = recordProblem ?? "アプリ内の表示と対象のビルドが一致しました。"
                } else if arguments.first == "review-finding", decoded.error == nil {
                    guard decoded.id == arguments[1], decoded.checks != nil else { throw EngineFailure.unreadable }
                    lane.message = "指摘の確認結果を記録しました。"
                } else if arguments.first == "update", decoded.error == nil {
                    guard decoded.update?.id != nil else { throw EngineFailure.unreadable }
                    lane.message = "次のバージョンを追加しました。点検の結果と、まだ答えていない質問を確かめてください。"
                } else if arguments.first == "apple-screen" && decoded.error == nil {
                    let scopes = releases.first { $0.id == arguments[1] }?.apple_screen?.scopes
                    guard DeliveryCommandText.screenApprovalRecorded(arguments, response: first, scopes: scopes) else {
                        throw EngineFailure.unreadable
                    }
                    lane.message = arguments.contains("--withdraw") ? "承認を取り消しました。" : "画面提出の承認を保存しました。ストアへは送信していません。"
                } else if decoded.state == "approval_saved", decoded.error == nil {
                    guard arguments.count == 4, ["submit", "publish"].contains(arguments[0]),
                          arguments[2] == "--save-approval", decoded.confirmation == arguments[3] else {
                        throw EngineFailure.unreadable
                    }
                    lane.message = DeliveryCommandText.approvalSaved(arguments[0])
                } else if decoded.error == nil,
                          decoded.state == "confirmation_required" || decoded.state == "approval_changed" {
                    guard let digest = decoded.confirmation,
                          let checked = Approval(arguments: arguments, digest: digest, response: first,
                                                 changed: decoded.state == "approval_changed") else {
                        if laneKey == key { pending = nil }
                        throw EngineFailure.unreadable
                    }
                    // 待つ間にほかのアプリへ移っていたら、そのアプリの上に確認票を重ねない。押し直すと開く。
                    guard selectedID == arguments[1], pending == nil else {
                        lane.message = "確認票の準備ができました。もう一度押すと開きます。まだ何も送っていません。"
                        return
                    }
                    if decoded.state == "approval_changed" {
                        lane.message = decoded.message ?? "承認後に配信内容が変わりました。確認票を見直してください。"
                    }
                    pending = checked
                } else if previewingApproval || DeliveryCommandText.sends(arguments), decoded.error == nil,
                          DeliveryCommandText.sendingResult(arguments[0], state: decoded.state) == nil {
                    if laneKey == key { pending = nil }
                    throw EngineFailure.unreadable
                } else if arguments.first == "record-store-state", decoded.error == nil,
                          arguments.dropFirst(2).first == "managed_publishing" {
                    guard let response = (try? JSONSerialization.jsonObject(with: first)) as? [String: Any],
                          let recorded = response["recorded"] as? [String: Any],
                          recorded["item"] as? String == "managed_publishing",
                          let index = arguments.firstIndex(of: "--value"),
                          let value = arguments.dropFirst(index + 1).first, recorded["value"] as? String == value else {
                        throw EngineFailure.unreadable
                    }
                    lane.message = "「公開の管理」が" + (value == "on" ? "オン" : "オフ") + "だったことを記録しました。ストアの設定は変えていません。"
                } else if let report = decoded.go {
                    for row in report.releases ?? [] { reports[row.id] = row }
                    stopped = (report.releases ?? []).contains { !$0.reasons.isEmpty }
                    personTurn = (report.left?["person"] ?? []).contains { $0.optional != true }
                    // 文は、操作を始めたときに見ていた版の上に出す。名前を省くかどうかも、その版で決める
                    // （実行中に別の版へ切り替えても、別の版の結果が名前なしで出ない）。
                    lane.message = report.summary(viewing: lane.messageRelease, name: { releaseName($0) })
                } else if arguments[0] == "verify-publication" {
                    lane.message = decoded.error ?? decoded.message
                } else if ["store-status", "review-draft", "draft", "upload-build"].contains(arguments[0]) ||
                            (["submit", "publish"].contains(arguments[0]) && decoded.error == nil) {
                    // 応答の中身（JSON）は画面に出さない。知らない形のときだけ、結果を確かめる場所を伝える。
                    lane.message = decoded.error ?? DeliveryCommandText.sendingResult(arguments[0], state: decoded.state)
                        ?? (arguments.contains("--withdraw-approval")
                            ? DeliveryCommandText.approvalWithdrawn(arguments[0], state: decoded.state) : nil)
                        ?? DeliveryCommandText.storeResult(arguments[0], response: first)
                        ?? "処理は終わりましたが、結果を読み取れませんでした。「ストアの状態を確認」か、ストアの公式画面で確かめてください。"
                }
                if let handoff, decoded.error == nil {
                    if let check = decoded.checks?.first(where: { $0.name == handoff.code }),
                       ["pass", "blocked"].contains(check.state) {
                        handoffData = handoffs.saving(.checked, for: handoff.key)
                        lane.message = check.state == "pass" ? "このバージョンの再点検に合格しました。" : "再点検で指摘が残りました。"
                    } else {
                        lane.message = "このバージョンの再点検の結果を確認できませんでした。"
                    }
                }
                let directReleaseCommands: Set<String> = [
                    "attest", "check", "build", "qa", "capture", "update-record", "review-finding", "import-qa", "prepare"
                ]
                let singleReleaseCommands: Set<String> = [
                    "record-rejection", "intake", "submit", "publish", "store-status", "review-draft", "draft",
                    "upload-build", "verify-publication", "record-readback", "apple-screen", "record-store-state", "record-store-conditions"
                ]
                let oneRelease = arguments.count >= 2 && releases.contains(where: { $0.id == arguments[1] })
                let sent = releases.first { arguments.count >= 2 && $0.id == arguments[1] }?.operations?.first { $0.action == arguments[0] }?.id
                if arguments[0] == "list" {
                    // 応答が途切れたなどで一覧がないときは、いまの表示を消さない。
                    if decoded.error == nil, let fresh = decoded.releases {
                        show(ListSnapshot(releases: fresh, startDrafts: decoded.start_drafts ?? []), readFrom: started)
                    } else {
                        listFailed(decoded.error
                            ?? LaunchTowerBridge.unknownOutcomeMessage(.unreadable, arguments: arguments))
                    }
                } else if oneRelease,
                          let index = releases.firstIndex(where: { $0.id == arguments[1] }),
                          directReleaseCommands.contains(arguments[0]),
                          decoded.error == nil,
                          var updated = try? JSONDecoder().decode(SharedRelease.self, from: first) {
                    updated.start_checks = updated.start_checks ?? releases[index].start_checks
                    releases[index] = updated
                } else if oneRelease,
                          directReleaseCommands.contains(arguments[0]) || singleReleaseCommands.contains(arguments[0]),
                          let result = try? await Task.detached(operation: { try Self.call(script, folder, ["status", arguments[1]]) }).value,
                          var updated = try? JSONDecoder().decode(SharedRelease.self, from: result),
                          updated.id == arguments[1],
                          let index = releases.firstIndex(where: { $0.id == arguments[1] }) {
                    updated.start_checks = decoded.resume?.environment ?? updated.start_checks ?? releases[index].start_checks
                    releases[index] = updated
                    // 読み直した記録で分かるときだけ、ストアに届いたかを添える。
                    if let failure = decoded.error, DeliveryCommandText.sends(arguments), let rows = updated.operations {
                        let now = rows.first { $0.action == arguments[0] }
                        lane.message = [failure, DeliveryCommandText.failedSending(arguments[0], recorded: now?.id == sent ? nil : now?.state)]
                            .compactMap { $0 }.joined(separator: " ")
                    }
                } else {
                    // 1件の読み直しができなかったときも、全件の読み直しで表示を実際の状態に合わせる。
                    let before = recordRevision
                    switch await Self.readList(script, folder) {
                    case .success(let fresh):
                        show(fresh, readFrom: before)
                    case .failure(let failure):
                        // 操作そのものは終わっている。一覧だけ古いままかもしれないことは、上の知らせの欄だけで伝える。
                        listLoad.failed(failure.reason, afterWork: true)
                    }
                }
                if arguments[0] == "release", let intake = decoded.intake {
                    selectedID = intake.id
                    if let index = releases.firstIndex(where: { $0.id == intake.id }) {
                        releases[index].start_checks = decoded.environment
                    }
                    if intake.saved_at == nil || intake.needsReview,
                       let release = releases.first(where: { $0.id == intake.id }) {
                        openIntake(intake, release: release)
                    }
                } else if arguments[0] == "update", decoded.error == nil, let id = decoded.update?.id,
                          releases.contains(where: { $0.id == id }), laneKey == key {
                    // 追加した次のバージョンへ移る。ビルドまでは始めない（番号だけ先に決めることがある）。
                    query = ""
                    scopeFilter = "すべて"
                    selectedID = id
                    showList = false
                    lane.messageRelease = id
                } else if selectedID == nil || !releases.contains(where: { $0.id == selectedID }) {
                    restoreSelection()
                }
                if savingIntake {
                    lane.message = decoded.resume?.local_issue ?? decoded.resume?.progress?.compactMap(\.message).first
                    if editingIntake?.intake.id == arguments[1] { editingIntake = nil }
                }
                settled?(decoded.error ?? recordProblem)
            } catch let failure {
                outcome = .failed
                if ["submit", "publish", "apple-screen"].contains(arguments[0]), laneKey == key { pending = nil }
                // 起動できなかった（実行していない）のか、動いたが応答を読めなかった（結果が分からない）のかを分けて伝える。
                let error: String
                if (failure as? EngineFailure) == .launch {
                    error = LaunchTowerBridge.launchFailureMessage
                } else if previewingApproval || (checkingPacket && !arguments.contains("--baseline")) {
                    error = Approval.unreadable
                } else {
                    error = DeliveryCommandText.unresolvedApproval(arguments)
                        ?? LaunchTowerBridge.unknownOutcomeMessage(.unreadable, arguments: arguments)
                }
                if inlineReview {
                    if review?.releaseID == arguments[1] { review = nil }
                    lane.message = error
                } else if arguments[0] == "record-rejection" {
                    feedbackError = error
                } else if savingIntake {
                    intakeError = error
                } else if checkingPreflight {
                    preflightError = error
                } else if checkingPacket {
                    packetError = error
                } else if let onFinish {
                    onFinish(error)
                } else if arguments == ["list"] {
                    listFailed(error)
                } else {
                    lane.message = error
                }
                settled?(error)
            }
        }
    }

    /// シートに出した保存の失敗を、閉じた後の画面にもう一度出さない。
    private func shownInSheet(_ error: String) {
        for lane in lanes.values where lane.message == error { lane.message = nil }
    }

    private enum EngineFailure: Error {
        case launch, unreadable
    }

    /// 読めた一覧を出す。読んでいる間に記録が変わっていたら、古い内容で上書きせずに読み直す。
    private func show(_ fresh: ListSnapshot, readFrom revision: Int) {
        if revision == recordRevision || releases.isEmpty || staleReads >= 3 {
            releases = fresh.releases
            startDrafts = fresh.startDrafts
            listedStamp = WorkspaceDatabaseStamp.read(workspace: workspace)
        }
        // 作業が続けて終わる間も、いつまでも読み直さずに、読めた内容を出す。
        staleReads = revision == recordRevision ? 0 : staleReads + 1
        if revision != recordRevision { _ = listQueue.request(whileBusy: true) }
        listLoad.succeeded()
        listRevision &+= 1
    }

    /// 実行中に予約された一覧の読み直しと、画面を閉じた後などの自動の読み直し。
    /// 直前の操作の結果（メッセージ、ビルドのログのボタン、直前の操作の1行）は消さない。
    private func reloadQueuedList() {
        let lane = lane(WorkLane.list)
        guard !lane.busy else {
            _ = listQueue.request(whileBusy: true)
            return
        }
        lane.busy = true
        let script = Bundle.main.resourceURL?
            .appendingPathComponent("LaunchTowerTools/delivery/launchtower.py").path ?? ""
        let folder = workspace.path
        let revision = recordRevision
        Task {
            defer {
                lane.busy = false
                if listQueue.take() { reloadQueuedList() }
            }
            switch await Self.readList(script, folder) {
            case .success(let fresh):
                show(fresh, readFrom: revision)
                // 読み直せたので、読めなかったときの文だけを消す。操作の結果の文は残す。
                if let listFailureNote, lane.message == listFailureNote { lane.message = nil }
                listFailureNote = nil
                if selectedID == nil || !releases.contains(where: { $0.id == selectedID }) {
                    restoreSelection()
                }
            case .failure(let failure):
                // 知らせの欄だけに出す。操作の結果の文には重ねない。
                listLoad.failed(failure.reason)
            }
        }
    }

    private func openIntake(_ intake: ReleaseIntake, release: SharedRelease) {
        intakeError = nil
        let target = release.platform == "ios" ? "App Store Connect · TestFlight／本番" : release.platformTitle
        let platform = ["ios": "iOS／iPadOS", "android": "Android", "macos": "macOS"][release.platform] ?? release.platform
        editingIntake = IntakePresentation(
            intake: intake, scope: "\(release.app) · \(target) · \(release.version)（ビルド \(release.build)）",
            platform: platform
        )
    }

    private func loadPacket(baseline: Bool = false) {
        guard let packetID else { return }
        // 比較基準の保存や操作の切り替えでも、直前の確認内容には同意を引き継がない。
        approveAutoPublication = false
        packetReport = nil
        let suffix = baseline ? ["--baseline"] : []
        perform(["approval-packet", packetID, "--action", packetAction] + suffix)
    }

    private nonisolated static func call(_ script: String, _ folder: String, _ arguments: [String],
                                         control: LaunchTowerCallControl? = nil,
                                         onProgress: (@Sendable (String, String?) -> Void)? = nil) throws -> Data {
        try LaunchTowerBridge.shared.call(script: script, workspace: folder, arguments: arguments, control: control,
                                          onProgress: onProgress)
    }

    fileprivate struct ListFailure: Error {
        let reason: String
    }

    /// 一覧の1回の読み取り。バージョンと、追加の途中のアプリを一緒に入れ替える。
    fileprivate struct ListSnapshot: Sendable {
        let releases: [SharedRelease]
        let startDrafts: [StartDraft]
    }

    /// 一覧だけを読む。読めないときは、起動できなかったのか、応答を読み取れなかったのかを分けて返す。
    fileprivate nonisolated static func readList(_ script: String, _ folder: String) async -> Result<ListSnapshot, ListFailure> {
        await Task.detached { () -> Result<ListSnapshot, ListFailure> in
            guard let data = try? call(script, folder, ["list"]) else {
                return .failure(ListFailure(reason: LaunchTowerBridge.launchFailureMessage))
            }
            let response = try? JSONDecoder().decode(SharedResponse.self, from: data)
            if let response, response.error == nil, let releases = response.releases {
                // 追加の途中のアプリがなければ、配信エンジンはキーごと省く。
                return .success(ListSnapshot(releases: releases, startDrafts: response.start_drafts ?? []))
            }
            return .failure(ListFailure(reason: response?.error
                ?? LaunchTowerBridge.unknownOutcomeMessage(.unreadable, arguments: ["list"])))
        }.value
    }
}

/// 掲載画像のサムネイルをバックグラウンドでダウンサンプリング・キャッシュして表示する。
private struct AsyncThumbnail: View {
    let path: String
    let height: CGFloat
    let maxPixelSize: Int
    /// 一覧を読み直すたびに変わる番号。撮り直しで同じパスの画像が変わっても読み直す。
    let revision: Int
    let accessibilityLabel: String
    @State private var image: NSImage?

    var body: some View {
        Group {
            if let image {
                Image(nsImage: image)
                    .resizable()
                    .scaledToFit()
                    .frame(height: height)
                    .accessibilityLabel(accessibilityLabel)
            } else {
                RoundedRectangle(cornerRadius: 6)
                    .fill(Color.secondary.opacity(0.08))
                    .frame(height: height)
                    .accessibilityHidden(true)
            }
        }
        // ファイルの更新時刻と大きさは、描画の中ではなく、バックグラウンドの読み込みの中で調べる
        // （ThumbnailCache はそれをキャッシュのキーに含める。変わっていなければキャッシュを返す）。
        .task(id: "\(revision)|\(path)") {
            let loaded = await ThumbnailCache.shared.load(path: path, maxPixelSize: maxPixelSize)
            if loaded !== image { image = loaded }
        }
    }
}

private extension View {
    /// 現在地から移動した先を一時的に見分けられるようにする。
    func jumpHighlight(_ on: Bool) -> some View {
        padding(on ? 8 : 0)
            .background(on ? Color.accentColor.opacity(0.15) : Color.clear, in: RoundedRectangle(cornerRadius: 8))
    }
}


private struct ReviewFeedbackForm: View {
    let release: SharedRelease
    let busy: Bool
    let error: String?
    let result: String?
    let run: ([String]) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var guideline = ""
    @State private var note = ""
    @State private var assignee = "operator"
    @State private var fixed = ""
    @State private var saved: [String]?
    @State private var savedFix = ""
    @State private var savingFix: Bool?
    private var fields: [String] { [guideline, note, assignee] }
    private var noteChanged: Bool { saved.map { $0 != fields } ?? false }
    private var dirty: Bool { noteChanged || fixed != savedFix }
    private var needsNumber: Bool {
        !play && noteChanged && guideline.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
    }

    private var play: Bool { release.platform == "android" }
    private var noteArguments: [String] {
        ["record-rejection", release.id, "--note=\(note)", "--assignee", assignee]
            + (play || guideline.isEmpty ? [] : ["--guideline=\(guideline)"])
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("審査の指摘と対応").font(.title2.bold())
            Text("\(release.app)　\(release.platformTitle)　\(release.version)（ビルド \(release.build)）")
            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    if let url = release.console {
                        Link(play ? "Play Console でポリシーのステータスを確認" : "App Store Connect で審査メッセージを確認", destination: url)
                    }
                    Text("指摘の要点だけを書きます。個人情報やログイン情報は含めないでください。URL、電話番号のような数字の並び、「パスワード:」のような書き方があると保存できません。")
                        .fixedSize(horizontal: false, vertical: true)
                    if !play {
                        TitledField(title: "指摘番号") { TextField("指摘番号（例 2.1、取り下げ時は不要）", text: $guideline) }
                    }
                    TitledField(title: "指摘の要点") { TextField("指摘の要点", text: $note, axis: .vertical).lineLimit(2...5) }
                    Picker("修正担当", selection: $assignee) {
                        Text("AIアシスタント").tag("operator")
                        Text("自分").tag("owner")
                    }.pickerStyle(.segmented)
                    if needsNumber {
                        Text("指摘の要点や担当を変えるには指摘番号が必要です。").foregroundStyle(Color.warning)
                    }
                    Button("指摘と担当を保存") { savingFix = false; run(noteArguments) }
                        .disabled(busy || (play ? note : guideline).trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                    Divider()
                    TitledField(title: "修正した内容") { TextField("修正した内容", text: $fixed, axis: .vertical).lineLimit(2...5) }
                    Button("修正を記録") { savingFix = true; run(noteArguments + ["--fixed=\(fixed)"]) }
                        .disabled(busy || needsNumber || fixed.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || (play && note.isEmpty))
                }.frame(maxWidth: .infinity, alignment: .leading)
            }
            // 結果を操作の近くに残す。長い入力でスクロールしていても、失敗と再試行を見失わない。
            if busy {
                ProgressView("処理中…").controlSize(.small)
            } else if let error {
                ViewThatFits(in: .vertical) {
                    Text(error).fixedSize(horizontal: false, vertical: true)
                    ScrollView { Text(error).frame(maxWidth: .infinity, alignment: .leading) }
                }
                .frame(maxHeight: 72, alignment: .bottomLeading)
                .foregroundStyle(Color.danger)
                .textSelection(.enabled)
            } else if let result, !dirty || savingFix == nil {
                Text(result).textSelection(.enabled)
            } else if dirty {
                Text(noteChanged ? "編集中・未保存" : "修正した内容は未保存です。")
                    .font(.callout).foregroundStyle(Color.subtle)
            }
            if !dirty {
                Text("再点検ではストアの状態を読み直します。審査には提出しません。")
            }
            HStack {
                CancelEditingButton(title: "閉じる", dirty: dirty) { dismiss() }
                Spacer()
                if dirty {
                    Button("ストアの状態を読み直す") {
                        savingFix = nil
                        run(["resume", release.id, "--phase", "production", "--store"])
                    }
                    .launchTowerCheckID("feedback-refresh")
                } else {
                    Button("再点検してストアの状態を読み直す") { run(["resume", release.id, "--phase", "production", "--prepare", "--store"]) }
                    Button("提出の確認票…") { run(["approval-packet", release.id, "--action", "submit"]) }
                }
            }
        }
        .padding(24).frame(width: 570, height: 530)
        .disabled(busy)
        .interactiveDismissDisabled(dirty || busy)
        .tracksUnsavedInput(dirty)
        .onChange(of: result) { _, response in
            if response != nil && error == nil, let savingFix {
                if play || !guideline.isEmpty { saved = fields }
                if savingFix { savedFix = fixed }
            }
        }
        .onAppear {
            guard saved == nil else { return }
            guideline = release.review_note?.guideline ?? ""
            note = release.review_note?.note ?? ""
            assignee = release.review_note?.assignee ?? "operator"
            saved = fields
        }
    }
}

/// 窓を閉じても同じアプリの監視を続ける。作業場所ごとに許可・期限・版ごとの結果を分ける。
@MainActor
final class ReleaseMonitor: ObservableObject {
    static let shared = ReleaseMonitor()
    @Published private(set) var enabled = false
    @Published private(set) var next = Date()
    @Published private(set) var running = false
    @Published private(set) var issue: String?
    @Published private(set) var permission = "通知の許可は未確認"
    @Published private(set) var readings: [String: StoreWatch.Reading] = [:]
    @Published private(set) var revision = 0
    @Published var destination: String?
    var reopen: (() -> Void)?
    private(set) var scope = ""
    private var workspace: URL?
    private var timer: Task<Void, Never>?
    private var generation = 0

    static func hash(_ value: String) -> String {
        Data(SHA256.hash(data: Data(value.utf8))).base64EncodedString()
    }

    /// 配信エンジンが鍵を付けない工程で、管理画面を開いた記録に使う鍵。中身は読み戻せない。
    static func handoffKey(_ parts: String...) -> String {
        SHA256.hash(data: Data(parts.joined(separator: "\n").utf8)).map { String(format: "%02x", $0) }.joined()
    }

    func start(_ url: URL) {
        guard workspace == nil else { return }
        workspace = url
        scope = "watch." + Self.hash(url.resolvingSymlinksInPath().path)
        let defaults = UserDefaults.standard
        if let data = defaults.data(forKey: scope + ".results"),
           let saved = try? JSONDecoder().decode([String: StoreWatch.Reading].self, from: data) {
            readings = saved
        }
        issue = defaults.string(forKey: scope + ".issue")
        if defaults.bool(forKey: scope) {
            next = defaults.object(forKey: scope + ".next") as? Date ?? Date()
            enabled = true
            schedule()
        }
    }

    func setEnabled(_ on: Bool) {
        guard workspace != nil, enabled != on else { return }
        generation += 1
        enabled = on
        UserDefaults.standard.set(on, forKey: scope)
        timer?.cancel()
        if on {
            // 入れ直したら、前に見送ったときの文を残さない。
            issue = nil
            UserDefaults.standard.removeObject(forKey: scope + ".issue")
            ReleaseNotice.allow()
            next = Date().addingTimeInterval(StoreWatch.seconds)
            UserDefaults.standard.set(next, forKey: scope + ".next")
            schedule()
        }
    }

    private func schedule() {
        timer = Task {
            while enabled && !Task.isCancelled {
                await checkDue()
                try? await Task.sleep(for: .seconds(max(1, min(60, next.timeIntervalSinceNow))))
            }
        }
    }

    func refreshPermission() async {
        #if !LAUNCHTOWER_UI_CHECK
        let settings = await UNUserNotificationCenter.current().notificationSettings()
        switch settings.authorizationStatus {
        case .authorized, .provisional: permission = "通知を許可済み"
        case .denied: permission = "通知はオフ・結果はアプリ内で確認"
        default: permission = "通知は未許可"
        }
        #endif
    }

    func wake() async {
        guard enabled else { return }
        await refreshPermission()
        await checkDue()
    }

    func checkDue(force: Bool = false) async {
        guard let workspace, enabled, !running, force || next <= Date() else { return }
        running = true
        defer { running = false }
        let current = generation
        let script = Bundle.main.resourceURL?.appendingPathComponent("LaunchTowerTools/delivery/launchtower.py").path ?? ""
        let result = await SharedDeliveryView.readList(script, workspace.path)
        guard current == generation else { return }
        switch result {
        case .failure:
            issue = "一覧を取得できず自動確認を見送りました。"
        case .success(let listed):
            issue = nil
            for release in listed.releases {
                guard current == generation else { return }
                guard let phase = SharedDeliveryView.watchedPhase(release) else { continue }
                let id = release.id
                let data = await Task.detached {
                    try? LaunchTowerBridge.shared.call(script: script, workspace: workspace.path,
                                                       arguments: ["resume", id, "--phase", phase, "--store"])
                }.value
                guard current == generation else { return }
                let response = data.flatMap { try? JSONDecoder().decode(SharedResponse.self, from: $0) }
                let resumed = response?.resume
                let success = response?.error == nil && resumed?.id == id && resumed?.local_issue == nil
                    && resumed?.progress?.contains { $0.check == "store" && $0.outcome == "observed" } == true
                    && resumed?.progress?.contains { $0.outcome == "unconfirmed" } == false
                let before = signature(release.workflow, phase)
                let after = success ? signature(resumed?.workflow, phase) : nil
                var reading = readings[id] ?? StoreWatch.Reading()
                if reading.record(after, previous: before ?? "", at: Date()) {
                    ReleaseNotice.post(title: "配信の状態が変わりました", body: StoreWatch.body(id), release: id)
                }
                readings[id] = reading
                UserDefaults.standard.set(try? JSONEncoder().encode(readings), forKey: scope + ".results")
            }
            revision += 1
        }
        next = Date().addingTimeInterval(StoreWatch.seconds)
        UserDefaults.standard.set(issue, forKey: scope + ".issue")
        UserDefaults.standard.set(next, forKey: scope + ".next")
    }

    private func signature(_ workflow: ReleaseHandoff?, _ phase: String) -> String? {
        guard let flight = workflow?.flight?[phase] else { return nil }
        var parts = [flight.state, flight.label, flight.headline, flight.reason]
        for step in workflow?.phases[phase] ?? [] where step.state == "blocked" || step.category == "store_wait" {
            parts += [step.id, step.state, step.reason, step.resume_when]
        }
        return Self.hash(parts.joined(separator: "\n"))
    }
}

/// 審査への提出と公開の前に、対象を示して、もう一度確かめてもらう。チェックを入れるまで、実行のボタンは押せない。
/// チェックは保存しない。内容が変わると（別の確認値になると）外れる。
private struct SendConfirmation<Buttons: View>: View {
    let publishing: Bool
    let digest: String
    let target: String
    @ViewBuilder let buttons: (Bool) -> Buttons
    @State private var confirmed = false

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Toggle(publishing ? "上の内容を読みました。\(target) を公開します。"
                              : "上の内容を読みました。\(target) を審査に提出します。", isOn: $confirmed)
                .toggleStyle(.checkbox)
                .launchTowerCheckID("send-confirm")
            Text("確認票 \(digest.prefix(10))　Touch IDまたはMacのログインパスワードで本人確認します。\n「承認だけ保存」は後で同じ内容を送信できます。「\(publishing ? "承認して公開する" : "承認して審査に提出")」は今すぐ送信します。")
                .font(.callout).foregroundStyle(Color.subtle)
                .fixedSize(horizontal: false, vertical: true)
            buttons(confirmed)
        }
    }
}

private struct NextVersionPane: View {
    let release: SharedRelease
    let busy: Bool
    let stopping: Bool
    /// 追加と点検を止める。止められる操作が動いていないときは nil。
    let stop: (() -> Void)?
    /// 追加できたら nil、できなければ理由を返す。
    let run: ([String], @escaping (String?) -> Void) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var version = ""
    @State private var build = ""
    @State private var reference = ""
    @State private var confirmed = false
    @State private var regions = false
    @State private var price = false
    @State private var publication = false
    @State private var error: String?

    private var dirty: Bool {
        confirmed || regions || price || publication || !version.isEmpty || !build.isEmpty || !reference.isEmpty
    }

    var body: some View {
        Form {
            Text("次のバージョンを準備").font(.title2.bold())
            Text(release.app + "　" + release.platformTitle)
            Group {
                Toggle("\(release.version)（\(release.build)）が公開中であることを確認した", isOn: $confirmed)
                TextField("公開中のバージョンのGitタグまたはコミット（省略すると差分は未確認）", text: $reference)
                TextField("新しいバージョン", text: $version)
                TextField("ビルド番号", text: $build)
                Section("このストアで再利用する設定") {
                    Toggle("配信地域と除外", isOn: $regions)
                    Toggle("価格とアプリ内購入の有無", isOn: $price)
                    Toggle("公開方式", isOn: $publication)
                }
            }.disabled(busy)
            Text("ストアの登録先は共通です。掲載文・画像・成果物・申告と更新差分は新しいバージョンで確認します。前のバージョンの承認は引き継ぎません。ストアへの書込みはありません。")
            // 追加できなかったときは、入力を残したまま理由を出す。
            if let error { Text(error).foregroundStyle(Color.danger).textSelection(.enabled) }
            HStack {
                if busy { ProgressView().controlSize(.small).accessibilityLabel("追加と点検の実行中") }
                // 追加と点検は長くかかることがある。シートを閉じられない間も、ここで止められるようにする。
                if let stop {
                    Button(stopping ? "中止しています…" : "中止") { stop() }
                        .disabled(stopping)
                        .help("実行中の処理を止めます。止めた処理の結果は不明として扱います。")
                        .launchTowerCheckID("next-version-cancel")
                }
                CancelEditingButton(dirty: dirty) { dismiss() }.disabled(busy)
                Button("新しいバージョンを追加して点検") {
                    var args = ["update", "--app", HandsFreeRun.app(of: release.id), "--platform", release.platform,
                                "--from-release", release.id, "--published-version", release.version,
                                "--version", version, "--build", build]
                    if !reference.isEmpty { args += ["--published-ref", reference] }
                    if price { args += ["--reuse", "price"] }
                    if regions { args += ["--reuse", "regions"] }
                    if publication { args += ["--reuse", "publication"] }
                    error = nil
                    run(args) { failure in
                        if let failure { error = failure } else { dismiss() }
                    }
                }.disabled(busy || !confirmed || version.isEmpty || version == release.version || build.isEmpty)
            }
        }.formStyle(.grouped).frame(width: 540, height: 540)
        .tracksUnsavedInput(dirty)
        .interactiveDismissDisabled(busy || dirty)
    }
}


/// 書き出したファイルの名前だけを受け取る。HTML の中身と公開用の連絡先は、応答に入らない。
/// 連絡先は欄（この画面を開いている間だけ）に持ち、下書きを作るその1回だけ配信エンジンに渡す。保存も表示もしない。
private struct PublicPagesForm: View {
    /// 配信エンジンが連絡先を読む場所（delivery/policy_pages.py の ENV_EMAIL）。引数やファイルでは渡さない。
    static let contactVariable = "LAUNCHTOWER_PAGES_CONTACT_EMAIL"

    struct Reply: Decodable, Sendable {
        struct Draft: Decodable, Sendable {
            struct File: Decodable, Sendable { let path: String }
            let out: String
            let state: String
            let files: [File]
            let gaps: [String]
        }
        struct Check: Decodable, Sendable {
            struct Row: Decodable, Sendable { let state: String; let status: Int? }
            let urls: [Row]
        }
        let pages_draft: Draft?
        let pages_check: Check?
        let error: String?
    }

    let release: SharedRelease
    let workspace: URL
    let recordLive: (@escaping (String?) -> Void) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var draft: Reply.Draft?
    @State private var viewed = Set<String>()
    @State private var approved: Reply.Draft?
    @State private var publishing = false
    @State private var privacy = ""
    @State private var support = ""
    @State private var checked: [String] = []
    @State private var error: String?
    @State private var busy = false
    /// サポートページに載せるメールアドレス。この画面を閉じると消える。
    @State private var contact = ""

    private var dirty: Bool { !contact.isEmpty || !privacy.isEmpty || !support.isEmpty }
    private var contactValue: String { contact.trimmingCharacters(in: .whitespacesAndNewlines) }
    private var urls: [String] { [privacy, support].map { $0.trimmingCharacters(in: .whitespacesAndNewlines) } }
    private var valid: Bool {
        urls.allSatisfy { value in
            guard let url = URLComponents(string: value) else { return false }
            return url.scheme == "https" && !(url.host ?? "").isEmpty && url.user == nil && url.password == nil &&
                url.query == nil && url.fragment == nil
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("プライバシーポリシーとサポート").font(.title2.bold())
            Text("\(release.app)　\(release.platformTitle)　\(release.version)（\(release.build)）")
            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    Text("内容を確認する").font(.headline)
                    Text("公開用の連絡先を含む HTML を、選んだフォルダの中に新しく作ります。下書きは外部に送信しません。")
                    TitledField(title: "サポートページに載せるメールアドレス") {
                        TextField("サポートページに載せるメールアドレス", text: $contact)
                    }
                    Text("このアドレスは、書き出す HTML にだけ入れます。アプリには保存しません。この画面を閉じると消えます。")
                        .font(.caption).foregroundStyle(Color.subtle).fixedSize(horizontal: false, vertical: true)
                    Button("下書きの保存先を選ぶ…") { export(approved: false) }.disabled(contactValue.isEmpty)
                    if let draft {
                        ForEach(draft.files, id: \.path) { file in
                            Button((viewed.contains(file.path) ? "閲覧用に開いた　" : "開く　") + file.path) {
                                let url = URL(fileURLWithPath: draft.out).appendingPathComponent(file.path)
                                if NSWorkspace.shared.open(url) { viewed.insert(file.path) }
                                else { error = "下書きを開けませんでした。" }
                            }
                        }
                        ForEach(draft.gaps, id: \.self) { gap in Text(gap).foregroundStyle(Color.danger) }
                        Text("不足があれば回答を修正して作り直してください。承認版の出力だけでは公開されません。")
                        Button("全ページを読み、内容を承認して別に書き出す…") { export(approved: true) }
                            .disabled(draft.files.isEmpty || viewed != Set(draft.files.map(\.path)) || contactValue.isEmpty)
                    }
                    if let approved {
                        Divider()
                        Text("公開するかを決める").font(.headline)
                        Text("承認版を保存しました。まだ公開していません。公開すると、連絡先も含めて誰でも閲覧できます。")
                        Toggle("この承認版を選んだ掲載先に自分で公開する", isOn: $publishing)
                        if publishing {
                            Button("手動で公開するファイルを Finder で表示") {
                                NSWorkspace.shared.open(URL(fileURLWithPath: approved.out, isDirectory: true))
                            }
                            Text("掲載先の管理画面で承認版だけを公開し、下の欄で公開先を確認してください。")
                        }
                    }
                    Divider()
                    Text("公開済みのページを確認する").font(.headline)
                    Text("既存ページも確認できます。認証情報やクエリを含まない公開 URL に接続します。URL は保存しません。")
                    TextField("ポリシーの https URL", text: $privacy)
                    TextField("サポートの https URL", text: $support)
                    Button("両方の URL に接続して確認") {
                        checked = []
                        request(["pages-check", "--url", urls[0], "--url", urls[1]])
                    }.disabled(!valid)
                    if checked == urls {
                        Text("両方の URL が応答しました。リンク先がこのアプリの正しい内容か、あなたが確認してください。")
                        ForEach(urls.indices, id: \.self) { i in
                            if let url = URL(string: urls[i]) { Link(i == 0 ? "ポリシーを読む" : "サポートを読む", destination: url) }
                        }
                        Button("両ページの内容を確認し、このアプリの公開済み回答を保存") {
                            busy = true
                            error = nil
                            recordLive { failure in error = failure; busy = false }
                        }
                    }
                }.frame(maxWidth: .infinity, alignment: .leading)
            }
            if let error { Text(error).foregroundStyle(Color.danger).textSelection(.enabled) }
            HStack {
                if busy { ProgressView().controlSize(.small) }
                Spacer()
                CancelEditingButton(title: "閉じる", dirty: dirty) { dismiss() }
            }
        }
        .onChange(of: contact) { _, _ in
            draft = nil
            viewed = []
            approved = nil
            publishing = false
        }
        .onChange(of: privacy) { _, _ in checked = [] }
        .onChange(of: support) { _, _ in checked = [] }
        .tracksUnsavedInput(dirty)
        .disabled(busy).interactiveDismissDisabled(busy || dirty).padding(24).frame(width: 580, height: 540)
    }

    private func export(approved: Bool) {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.canCreateDirectories = true
        guard panel.runModal() == .OK, let parent = panel.url else { return }
        let name = (approved ? "Approved-" : "Draft-") + UUID().uuidString
        var args = ["pages-draft", release.id, "--out", parent.appendingPathComponent(name).path]
        if approved {
            guard let draft else { return }
            args += ["--approved", "--reviewed-dir", draft.out]
        }
        request(args)
    }

    private func request(_ args: [String]) {
        busy = true
        error = nil
        let script = Bundle.main.resourceURL?.appendingPathComponent("LaunchTowerTools/delivery/launchtower.py").path ?? ""
        let folder = workspace.path
        let requested = urls
        // 連絡先は、下書きを作る呼び出しにだけ、その1回の環境として渡す。
        let once = args.first == "pages-draft" ? [Self.contactVariable: contactValue] : [:]
        Task {
            defer { busy = false }
            do {
                let data = try await Task.detached {
                    try LaunchTowerBridge.shared.call(script: script, workspace: folder, arguments: args, oneRunEnvironment: once)
                }.value
                let reply = try JSONDecoder().decode(Reply.self, from: data)
                if let problem = reply.error {
                    // 配信エンジンの文は設定の名前で言うので、欄の言葉に直す。
                    error = problem.contains(Self.contactVariable)
                        ? "メールアドレスの形式を確かめてください。アドレスは1件だけ入れます。" : problem
                }
                else if let output = reply.pages_draft {
                    checked = []
                    publishing = false
                    if output.state == "approved" { approved = output }
                    else { draft = output; viewed = []; approved = nil; publishing = false }
                } else if let rows = reply.pages_check?.urls, rows.count == 2 {
                    if rows.allSatisfy({ $0.state == "open" && (200..<300).contains($0.status ?? 0) }) { checked = requested }
                    else {
                        let failed = rows.indices.filter { rows[$0].state != "open" || !(200..<300).contains(rows[$0].status ?? 0) }
                        error = failed.map { $0 == 0 ? "ポリシー" : "サポート" }.joined(separator: "・") + "の公開を確認できません。公開先を確認して再試行してください。"
                    }
                } else { error = "確認結果を読み取れませんでした。" }
            } catch { self.error = "ページの処理結果を読み取れませんでした。保存先と公開先をご確認ください。" }
        }
    }
}
