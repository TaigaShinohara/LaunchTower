import AppKit
import SwiftUI

struct StartGuideReport: Decodable, Sendable {
    struct Option: Decodable, Sendable {
        let value: String
        let label: String
    }

    /// A store or device listed beside the choices as coming soon (準備中), with the kind it is shown under.
    struct ComingSoon: Decodable, Sendable {
        let value: String
        let label: String
        let group: String?
    }

    struct Question: Decodable, Identifiable, Sendable {
        var id: String { key }
        let key: String
        let title: String
        let hint: String
        let options: [Option]
        /// The option taken when the person goes on without choosing (GitHub Pages for the policy place).
        let defaultValue: String?
        /// Stores listed beside the choices as coming soon (準備中). They are shown only and cannot be chosen.
        var comingSoon: [ComingSoon]? = nil
        /// Boxes to tick instead of typing codes. The answer stays the comma-separated codes the engine takes.
        var choices: [Option]? = nil
        var multi: Bool? = nil
        /// What the screen says instead of the typing instructions in `hint`.
        var choiceHint: String? = nil
        /// A choice that cannot be combined with the others ("どれもない").
        var exclusive: [String]? = nil
        /// Choices the app fills in itself ("regions": the countries macOS knows).
        var choicesFrom: String? = nil
        /// Rows entered one at a time (the in-app products).
        var builder: ProductBuilder? = nil
        /// The chosen stores' rules for this ID or name, in Japanese, each with its official page.
        var rules: [IdRule]? = nil
        /// A rule says the answer cannot be changed once the store record exists.
        var irreversible: Bool? = nil
        /// Common answers to tick, with a field left for anything else (`freeEntry`). The answer stays the codes.
        var candidates: [Option]? = nil
        var candidatesLimit: Int? = nil
        var freeEntry: Bool? = nil
        var candidatesHint: String? = nil
        /// いつも見せる1文。`hint` の長い説明は「くわしく」に畳む。
        var brief: String? = nil
        /// 間違えると困る項目で、先に確かめること。畳まない。
        var check: String? = nil
        /// ソースに手がかりが見つかったことの知らせ。畳まない。
        var notice: String? = nil
        /// そのまま選んで大丈夫な答え。取り消せない答えや、本人しか知らない事実には無い。
        var recommend: String? = nil
        var naming: Naming? = nil

        enum CodingKeys: String, CodingKey {
            case key, title, hint, options, choices, multi, exclusive, builder, rules, irreversible, candidates
            case brief, check, notice, recommend, naming
            case defaultValue = "default"
            case comingSoon = "coming_soon"
            case choiceHint = "choice_hint"
            case choicesFrom = "choices_from"
            case candidatesLimit = "candidates_limit"
            case freeEntry = "free_entry"
            case candidatesHint = "candidates_hint"
        }

        /// The line under the field: how to answer on this screen, when the engine's hint describes typing.
        var shownHint: String { choiceHint ?? ((candidates ?? []).isEmpty ? nil : candidatesHint) ?? hint }

        /// The boxes to show, or nil when the question is typed or picked from a menu.
        var boxes: [StartGuideChoices.Choice]? {
            if choicesFrom == "regions" { return StartGuideChoices.regions() }
            guard multi == true, let choices, !choices.isEmpty else { return nil }
            return choices.map { option in
                StartGuideChoices.Choice(value: option.value,
                                         label: key == "locales" ? StartGuideChoices.languageName(option.value, fallback: option.label) : option.label)
            }
        }

        /// How a saved answer reads on the screen: names, not codes.
        func shown(_ value: String) -> String? {
            guard let boxes else { return nil }
            let names = StartGuideChoices.chosen(value).map { code in boxes.first { $0.value.caseInsensitiveCompare(code) == .orderedSame }?.label ?? code }
            return names.isEmpty ? nil : names.joined(separator: "、")
        }
    }

    /// IDの命名規則。今の値がどの規則か（`rule`・`meaning`）と、作り直すときに選べる規則。計算はすべてエンジンが行う。
    struct Naming: Decodable, Sendable {
        struct Base: Decodable, Sendable { let label, example, value: String }
        struct Rule: Decodable, Sendable, Identifiable {
            var id: String { value }
            let value, label, note: String
            var answer: String? = nil
            var base: Base? = nil
            var app: String? = nil
            var recommended: Bool? = nil
        }
        let rule, meaning: String
        /// SKUがBundle IDと同じで、Bundle IDを変えると一緒に変わる。
        let follows: Bool
        let rules: [Rule]
        /// 値を変えたときに出す注意。
        var changed_notes: [String]? = nil
    }

    /// 命名規則から作ったIDと、一緒に変わる値（`start --name-ids`）。保存はまだしない。
    struct NamedIds: Decodable, Sendable {
        struct Change: Decodable, Sendable, Identifiable {
            var id: String { key }
            let key, title, before, after: String
        }
        let answers: [String: String]
        let changes: [Change]
        let notes: [String]
    }

    /// 追加した後のこと。1行の題名と、開くと読める全文。
    struct Outlook: Decodable, Sendable {
        struct Line: Decodable, Sendable { let title, text, source_url: String }
        let notes, person, agent: [Line]
    }

    struct IdRule: Decodable, Sendable, Identifiable {
        var id: String { title }
        let title: String
        let message: String
        let irreversible: Bool
        let source_url: String
    }

    struct ProductBuilder: Decodable, Sendable {
        let types: [Option]
        let periods: [Option]
        let repeating: [String]
    }

    struct Round: Decodable, Sendable {
        let number: Int
        let total: Int
        let title: String
        let questions: [Question]

        enum CodingKeys: String, CodingKey {
            case number, title, questions
            case total = "of"
        }
    }

    struct Wait: Decodable, Identifiable, Sendable {
        let id: String
        let title: String
        let state: String
        let message: String
        let source_url: String

        var status: String {
            switch state {
            case "verified": "公式で確認済み"
            case "stale": "再確認"
            default: "未確認"
            }
        }
    }

    struct Confirmation: Decodable, Identifiable, Sendable {
        var id: String { key }
        let key: String
        let title: String
        let value: String
        let change: String
        let note: String
        let source_url: String

        var changeLabel: String {
            switch change {
            case "fixed": "変更できない"
            case "changeable": "後から変更できる"
            default: "未確認（変更できない前提）"
            }
        }
    }

    /// A recommended answer read from the app folder (or Launch Tower's own default), with what it came from.
    struct Proposal: Decodable, Identifiable, Sendable {
        var id: String { key }
        let key: String
        let title: String
        let hint: String
        let options: [Option]
        let value: String
        let label: String
        let evidence: [String]
        let coming_soon: [ComingSoon]?
        var choices: [Option]? = nil
        var multi: Bool? = nil
        var choice_hint: String? = nil
        var exclusive: [String]? = nil
        var choices_from: String? = nil
        var candidates: [Option]? = nil
        var candidates_limit: Int? = nil
        var free_entry: Bool? = nil
        var candidates_hint: String? = nil
        var rules: [IdRule]? = nil
        var irreversible: Bool? = nil
        var brief: String? = nil
        var check: String? = nil
        var recommend: String? = nil
        var naming: Naming? = nil
        var notice: String? = nil

        /// 開発者アカウントで答えたことや、このMacで確かめたこと。アプリごとに確かめ直さない。
        var settled: Bool? = nil
        /// 先に確かめる項目。確かめることがあるか、おすすめの印を付けられないもの。
        var needsCheck: Bool { settled != true && (check != nil || notice != nil || irreversible == true || recommend != value) }

        var question: Question {
            Question(key: key, title: title, hint: hint, options: options, defaultValue: value, comingSoon: coming_soon,
                     choices: choices, multi: multi, choiceHint: choice_hint, exclusive: exclusive, choicesFrom: choices_from,
                     rules: rules, irreversible: irreversible,
                     candidates: candidates, candidatesLimit: candidates_limit, freeEntry: free_entry,
                     candidatesHint: candidates_hint, brief: brief, check: check, notice: notice,
                     recommend: recommend, naming: naming)
        }

        var shown: String {
            if key == "platforms" {
                return value.split(separator: ",").map { platformNames[String($0)] ?? String($0) }.joined(separator: "、")
            }
            // Androidの「same」は打つための語なので、画面では規則の名前で見せる。
            if let same = naming?.rules.first(where: { $0.value == "same" && $0.answer == value }), key == "package_name" { return same.label }
            return question.shown(value) ?? label
        }
    }

    static let platformNames = ["ios": "iOS／iPadOS", "android": "Android", "macos": "macOS"]

    let state: String
    let round: Round?
    let proposal: [Proposal]?
    let later: [String]?
    let confirmation: [Confirmation]?
    let notes: [String]
    var outlook: Outlook? = nil
    let waits: [Wait]
    let your_tasks: [String]
    /// 本人が行う作業と、ブラウザ操作で進める作業（AIエージェントに頼める）。古いエンジンは返さない。
    let person_tasks: [String]?
    let agent_tasks: [String]?
    let blockers: [String]
    let undecided: [String]
    let next: String
    let folder: String?
    let files: [String]?
    let releases: [String]?
    /// 「まず登録だけ」で進めているか。後回しにした回の題名は `deferred`。
    struct Draft: Decodable, Sendable, Identifiable { let id, title, repo: String }
    struct Source: Decodable, Sendable { let message: String? }
    var source: Source?
    var draft_revision, proposal_fingerprint, file_token, id_conflict, repo_path, internal_id: String?
    var drafts: [Draft]?
    var resumed_note: String?
    var dropped_note: String?
    struct DroppedProposal: Decodable, Sendable {
        let title, value, reason: String
        let evidence: [String]
    }
    var proposal_dropped: [DroppedProposal]?
    var repair: [Question]?
    var file_changes: [String]?
    var quick: Bool? = nil
    var deferred: [String]? = nil
    /// 以下は新しいエンジンだけが返す。無くても読める。
    /// 追加するバージョンとビルド番号。ソースのバージョン名と違えば、その文が `version_warnings` に入る。
    var version: String? = nil
    var build: String? = nil
    var version_warnings: [String]? = nil
    /// 選んだフォルダのアプリが、もう一覧にあるとき。
    struct RegisteredApp: Decodable, Sendable { let id: String; let name: String? }
    var registered_apps: [RegisteredApp]? = nil
    /// 追加した後に残っている、アプリ共通の質問の数。
    var common_open: Int? = nil
    /// 追加済みのアプリを追加し直したとき、前の値を残したことの一文。
    var kept_note: String? = nil
    /// 「このあと質問する項目」の数が見込みであることの一文。
    var later_note: String? = nil
    /// 控えてある途中の回答を消す操作。`confirm_required` は消す前の確認、`discarded` は消した後。
    struct Discard: Decodable, Sendable { let id: String; let state: String; let title: String?; let message: String? }
    var discard: Discard? = nil

    var asksForFolder: Bool { round?.questions.contains { $0.key == "repo" } == true }
    var needsStoreCorrection: Bool {
        dropped_note != nil && repair?.contains { $0.key == "platforms" } == true
            && (state == "ready" || (state == "files_ready" && file_token == nil))
    }
}

struct StartGuideResponse: Decodable, Sendable {
    let start: StartGuideReport?
    var id_names: StartGuideReport.NamedIds? = nil
    let error: String?
    /// エラーの種類。`input` は入力の直し、ほかは再表示。古いエンジンは返さない。
    var error_kind: String? = nil
}

/// 一覧から、控えてある途中の回答を消す。1回目は消す対象の説明を受け取り、確認の後の2回目で消す。
enum StartDraftDiscard {
    struct Ask: Identifiable, Equatable, Sendable {
        let id: String
        let message: String
    }

    nonisolated static func call(workspace: String, id: String, confirmed: Bool) throws -> StartGuideResponse {
        let script = Bundle.main.resourceURL?
            .appendingPathComponent("LaunchTowerTools/delivery/launchtower.py").path ?? ""
        let data = try LaunchTowerBridge.shared.call(
            script: script, workspace: workspace,
            arguments: ["start", "--screen"] + StartGuideRules.discardArguments(id: id, confirmed: confirmed))
        return try JSONDecoder().decode(StartGuideResponse.self, from: data)
    }
}

/// First-run guide. It asks a few questions at a time, keeps the draft in the workspace, and registers the app on
/// this Mac only. Nothing is sent to a store, and no URL, contact address or credential is entered here (the tester
/// plan, the contact email policy and the listing text writer are kinds and states only; the addresses are given at the store step).
@MainActor
struct StartGuidePane: View {
    @Environment(\.folderHint) private var folderHint
    let workspace: URL
    /// 登録した版のIDを渡す。
    let processing: Bool
    /// 開いたときの最初の読み込みに付ける引数。空なら使っている下書きの続き、`--resume-draft <ID>` で控えた下書き、
    /// `--new-draft` でいまの下書きを控えて別のアプリを始める。
    var opening: [String] = []
    let finished: ([String]) -> Void
    @State private var report: StartGuideReport?
    @State private var answers: [String: String] = [:]
    @State private var editing: Set<String> = []
    @State private var correcting = false
    @State private var discard = false
    @State private var showDeveloper = false
    @State private var localName = ""
    @State private var confirmedFiles = false
    @State private var changes = ""
    /// 設問が切り替わったときと明示的な入力取消時に、検索語や書きかけの商品行もリセットする。
    @State private var formRevision = 0
    @AccessibilityFocusState private var errorFocused: Bool
    @State private var productNeedsID = false
    /// 命名規則から入れた値（質問ごと）と、規則を選んだだけでまだIDを作っていない質問。
    @State private var named: [String: StartGuideAnswers.Named] = [:]
    @State private var unmade: Set<String> = []
    private var dirty: Bool { productNeedsID || !unmade.isEmpty || !answers.isEmpty || !localName.isEmpty }
    @State private var busy = false
    @State private var error: String?
    @State private var errorKind: String?
    /// 消す前の確認を待っている、控えてある途中の回答。
    @State private var discarding: StartGuideReport.Discard?
    @State private var done = ""
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            if report?.state != "registered" {
                Text("アプリを追加").font(.title2.bold()).accessibilityAddTraits(.isHeader)
            }
            if let error {
                // 入力の誤りは、画面に残っている欄で直す。読み直しは、途中の回答が変わったときと、読めなかったときに出す。
                // 開く対象が見つからなかったとき、引数なしで別のアプリを開かない。
                if (report != nil || opening.isEmpty), StartGuideRules.offersReload(errorKind: errorKind) {
                    Button("保存した回答を読み直す") { run([]) }.disabled(busy)
                }
                Text(error).foregroundStyle(Color.danger).font(.callout.bold()).textSelection(.enabled)
                    .accessibilityFocused($errorFocused)
                if DeveloperToolsInstallButton.applies(to: error) { DeveloperToolsInstallButton() }
            }
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    if let report {
                        sessions(report)
                        if correcting {
                            ForEach(report.repair ?? []) { question in
                                if question.key == "bundle_confirm", let rows = report.confirmation, !rows.isEmpty {
                                    DisclosureGroup("保存した値の確認表") { confirmation(rows).padding(.top, 4) }
                                }
                                entry(question)
                            }
                        } else { content(report) }
                    }
                }
                .disabled(busy)
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(12)
            }
            .id(formRevision)
            .onPreferenceChange(ProductNeedsID.self) { [missing = $productNeedsID] in missing.wrappedValue = $0 }
            .confirmationDialog("この途中の回答を消しますか？",
                                isPresented: Binding(get: { discarding != nil }, set: { if !$0 { discarding = nil } }),
                                presenting: discarding) { ask in
                Button("消す", role: .destructive) {
                    run(StartGuideRules.discardArguments(id: ask.id, confirmed: true))
                }
                Button("消さない", role: .cancel) {}
            } message: { ask in
                Text(ask.message ?? "消した回答は元に戻せません。")
            }
            HStack {
                if processing, report?.state != "registered" { Text("別の処理が終了するまで回答のみ保存できます。").font(.caption) }
                if busy { ProgressView().controlSize(.small).accessibilityLabel("処理中") }
                if dirty { Text("編集中・未保存").font(.caption) }
                Spacer()
                FittingRow {
                    if report?.state != "registered" {
                        Button("閉じる", role: .cancel) { if dirty { discard = true } else { dismiss() } }
                            .disabled(busy).keyboardShortcut(.cancelAction).launchTowerCheckID("release-sheet-close")
                    }
                    if correcting {
                        Button("訂正を保存") { run(["--answers-json", encodedAnswers()]) }.disabled(busy || productNeedsID || !unmade.isEmpty || encodedAnswers() == "{}")
                            .buttonStyle(.borderedProminent).tint(.launchTowerFill)
                    } else if let report {
                        if !unmade.isEmpty {
                            Text("「このIDにする」を押すか、命名規則を元に戻すと進めます。").font(.caption).foregroundStyle(Color.subtle)
                                .launchTowerCheckID("guide-naming-hint")
                        }
                        primary(report).disabled(productNeedsID || !unmade.isEmpty)
                    }
                }
            }
        }
        .padding(22)
        // 最初の選択だけのときは、案内のすぐ下に主操作を置く。回答やエラーには元の広さを使う。
        .frame(width: 660, height: compactFolder ? 240 : 540)
        .interactiveDismissDisabled(busy || dirty)
        .tracksUnsavedInput(dirty)
        .confirmationDialog("保存していない入力を破棄しますか？", isPresented: $discard) {
            Button("破棄して閉じる", role: .destructive) { dismiss() }
            Button("入力に戻る", role: .cancel) {}
        }
        .onChange(of: error) { _, message in errorFocused = message != nil }
        .task { run(opening) }
    }

    /// どのアプリにも共通の答えを、この場で決める。戻ったら候補だけを読み直し、入力中の値は残す。
    private var developerLink: some View {
        Button("「開発者アカウント」に保存しておく…") { showDeveloper = true }
            .buttonStyle(.link).disabled(busy).launchTowerCheckID("guide-developer")
            .sheet(isPresented: $showDeveloper, onDismiss: { run([]) }) {
                DeveloperAccountPane(workspace: workspace, first: false)
            }
    }

    private var compactFolder: Bool {
        guard error == nil, !correcting, done.isEmpty, changes.isEmpty else { return false }
        guard let report else { return opening.isEmpty || opening == ["--new-draft"] }
        return report.asksForFolder && (report.drafts ?? []).isEmpty && report.dropped_note == nil
            && report.resumed_note == nil && report.source?.message == nil
    }

    @ViewBuilder private func sessions(_ value: StartGuideReport) -> some View {
        if value.state != "registered" {
            if !value.asksForFolder || !(value.drafts ?? []).isEmpty {
                sessionMenu(value)
            }
            if let resumed = value.resumed_note { Text(resumed).font(.callout) }
            if !done.isEmpty { Text(done).font(.callout) }
            if let note = value.dropped_note {
                Label(note, systemImage: "exclamationmark.triangle")
                    .foregroundStyle(Color.warning).fixedSize(horizontal: false, vertical: true)
            } else if let apps = value.registered_apps, !apps.isEmpty {
                Text("このフォルダのアプリは追加済みです（\(apps.map { $0.name ?? $0.id }.joined(separator: "、"))）。更新するには、アプリの画面で「次のバージョンを準備…」を選びます。")
                    .font(.callout)
            }
            if let message = value.source?.message { Text(message).font(.callout) }
            if !changes.isEmpty { Text(changes).foregroundStyle(Color.danger) }
            if correcting || (!(value.repair ?? []).isEmpty && !value.needsStoreCorrection && ["ready", "files_ready"].contains(value.state)) {
                Button(correcting ? "戻る" : "保存した回答・未定の項目を直す") { correcting.toggle() }.disabled(dirty)
            }
            if !correcting, let conflict = value.id_conflict {
                Text(conflict)
                TextField("管理名（内部ID）", text: $localName)
                Text("管理名は、このMacの中だけで使う名前です。英小文字・数字・ハイフンで書きます（例 beta-2）。ストアのIDは変わりません。")
                    .font(.caption).foregroundStyle(Color.subtle)
                Button("管理名を変更") { run(["--id", localName]) }.disabled(localName.isEmpty || !answers.isEmpty)
            }
            if !correcting, let files = value.file_changes, !files.isEmpty {
                Text(files.joined(separator: "\n")).textSelection(.enabled)
                if value.file_token != nil {
                    Toggle("設定ファイルの変更と対象のバージョンを確認しました", isOn: $confirmedFiles)
                }
            }
            if dirty {
                Button("この画面の入力を取り消す") {
                    answers = [:]
                    named = [:]
                    unmade = []
                    localName = ""
                    editing = []
                    confirmedFiles = false
                    formRevision += 1
                }
            }
        }
    }

    private func sessionMenu(_ value: StartGuideReport) -> some View {
        HStack {
            if let path = value.repo_path, !path.isEmpty {
                Label(URL(fileURLWithPath: path).lastPathComponent, systemImage: "folder").help(path)
            }
            Spacer()
            Menu("ほかの操作") {
                // 質問に答えている間は、答え直しを脇に置く。止まったときと確認のときは、画面に出す。
                if value.state == "in_progress", !(value.repair ?? []).isEmpty, !correcting {
                    Button("前の回答を直す") { correcting = true }
                }
                if let path = value.repo_path, !path.isEmpty {
                    Button("ソースの保管状態を確認") { run(["--check-source"]) }
                    Divider()
                    Button("別のアプリを追加…") { run(["--new-draft"]) }
                }
                ForEach(value.drafts ?? []) { item in
                    Button("再開　\(item.title)　\(item.repo)") { run(["--resume-draft", item.id]) }
                }
                if !(value.drafts ?? []).isEmpty {
                    Divider()
                    // 間違えて選んだフォルダの回答を片づける。消す前に、対象を見せて確認する。
                    Menu("途中の回答を消す") {
                        ForEach(value.drafts ?? []) { item in
                            Button("\(item.title)　\(item.repo)…") {
                                run(StartGuideRules.discardArguments(id: item.id, confirmed: false))
                            }
                        }
                    }
                }
            }.fixedSize().disabled(dirty)
        }
    }

    /// 「まず追加だけ」の案内。後回しにした質問は、追加した後にアプリの画面の「共通の回答・申告を編集…」から答える。
    @ViewBuilder private func pace(_ report: StartGuideReport) -> some View {
        if report.quick == true, let later = report.deferred, !later.isEmpty {
            DisclosureGroup {
                VStack(alignment: .leading, spacing: 4) {
                    Text("今は答えなくて大丈夫です。").bold()
                    ForEach(later, id: \.self) { Text("・" + $0) }
                    Text("追加した後に、アプリの画面の「詳細」→「登録内容」→「共通の回答・申告を編集…」で答えられます。").foregroundStyle(Color.subtle)
                    Button("残りの質問も今答える") { run(["--full"]) }.buttonStyle(.link).disabled(busy || dirty)
                }
                .font(.callout).frame(maxWidth: .infinity, alignment: .leading).padding(.top, 4)
            } label: {
                Label("あとで答える質問（\(later.count)件）", systemImage: "clock").font(.callout.bold()).launchTowerCheckID("guide-later")
            }
        } else if report.quick == false, report.state == "in_progress" {
            Button("まず追加に要る質問だけにする") { run(["--quick"]) }.buttonStyle(.link).font(.caption).disabled(busy || dirty)
        }
    }

    @ViewBuilder private func content(_ report: StartGuideReport) -> some View {
        let confirming = report.round?.questions.contains { $0.key == "bundle_confirm" } == true
        if confirming || ["ready", "files_ready"].contains(report.state), let rows = report.confirmation, !rows.isEmpty {
            confirmation(rows)
        }
        if ["ready", "files_ready"].contains(report.state) { versionNote(report) }
        // 回の番号は出さない。聞かない回を飛ばすと番号も飛び、残りの量を誤って伝える。
        if report.asksForFolder {
            Text(folderHint ?? "アプリのソースから配信設定の候補を探します。").font(.headline)
            Text("ファイルは変更しません。保存した回答は一覧から再開できます。")
                .font(.callout).foregroundStyle(Color.subtle)
        } else if report.state == "review", let rows = report.proposal {
            review(rows, dropped: report.proposal_dropped ?? [], later: report.later ?? [], laterNote: report.later_note)
        } else if let round = report.round {
            Text(round.title).font(.headline).accessibilityAddTraits(.isHeader)
            ForEach(round.questions) { question in entry(question) }
            if round.questions.contains(where: { ["apple_account", "play_account"].contains($0.key) }) { developerLink }
            pace(report)
        } else if report.state == "files_ready", let folder = report.folder {
            if !report.needsStoreCorrection {
                Text("追加すると、点検とビルドを自動で始めます。ストアには何も送りません。署名の確認で、開発者アカウントに接続することがあります。")
                    .font(.callout)
            }
            DisclosureGroup("作った設定ファイル") {
                Text(([folder] + (report.files ?? [])).joined(separator: "\n")).textSelection(.enabled).font(.callout)
                    .foregroundStyle(Color.subtle).frame(maxWidth: .infinity, alignment: .leading)
            }
        } else if report.state == "registered" {
            HStack(spacing: 24) {
                LaunchScene(flight: .empty, onPad: false, reduceMotion: true).accessibilityHidden(true)
                VStack(alignment: .leading, spacing: 10) {
                    Text("ロケットが発射台に立ちました").font(.title2.bold()).accessibilityAddTraits(.isHeader)
                    let name = report.confirmation?.first { $0.title.hasPrefix("アプリ名") }?.value ?? "アプリ"
                    Text("「\(name)」をこのMacに追加しました。")
                    Text("追加したバージョンが一覧に表示されると、点検とビルドを自動で始めます。発射台で進み具合と次の作業を確認できます。")
                        .foregroundStyle(Color.subtle).fixedSize(horizontal: false, vertical: true)
                }
            }
            .frame(maxWidth: .infinity)
            .launchTowerCheckID("guide-registered")
            if let note = report.kept_note { Text(note).font(.callout) }
            if let rows = report.confirmation, !rows.isEmpty {
                DisclosureGroup("ストアに入力する値") { confirmation(rows).padding(.top, 4) }
            }
            if (report.quick == true && !(report.deferred ?? []).isEmpty) || (report.common_open ?? 0) > 0 {
                // 案内の名前は、実際のボタンの名前に合わせる。
                Text("残りの質問\(report.common_open.map { $0 > 0 ? "（\($0)件）" : "" } ?? "")は、必要になったときに聞きます。先に答えるなら、「詳細」→「登録内容」→「共通の回答・申告を編集…」です。")
                    .font(.callout)
            }
        } else if !report.blockers.isEmpty {
            Text("先に答える項目").font(.headline)
            Text(report.blockers.joined(separator: "、")).font(.callout)
        }
        if !confirming, ["in_progress", "incomplete"].contains(report.state), let rows = report.confirmation, !rows.isEmpty {
            DisclosureGroup("ストアに入力する値") { confirmation(rows).padding(.top, 4) }
        }
        // フォルダ選びと推奨値の確認では、読むものを画面の主役だけにする。
        if !["review", "registered"].contains(report.state), !report.asksForFolder {
            DisclosureGroup {
                extras(report).padding(.top, 4)
            } label: {
                Label("追加した後の流れ", systemImage: "map").font(.callout.bold()).launchTowerCheckID("guide-outlook")
            }
        }
    }

    /// 追加するバージョンとビルド番号。ソースのバージョン名と違うときは、追加の前にそれを言う。
    @ViewBuilder private func versionNote(_ report: StartGuideReport) -> some View {
        if let version = report.version, !version.isEmpty {
            VStack(alignment: .leading, spacing: 4) {
                Text("追加するバージョン　\(version)" + (report.build.map { $0.isEmpty ? "" : "（ビルド \($0)）" } ?? ""))
                    .font(.callout.bold()).textSelection(.enabled)
                if let warnings = report.version_warnings, !warnings.isEmpty {
                    ForEach(warnings, id: \.self) { Text($0).font(.callout).foregroundStyle(Color.warning).textSelection(.enabled) }
                    if !report.needsStoreCorrection, !(report.repair ?? []).isEmpty {
                        Text("回答のバージョンは、上の「保存した回答・未定の項目を直す」から変えられます。")
                            .font(.caption).foregroundStyle(Color.subtle)
                    }
                }
            }
        }
    }

    private func review(_ rows: [StartGuideReport.Proposal], dropped: [StartGuideReport.DroppedProposal],
                        later: [String], laterNote: String?) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .firstTextBaseline) {
                Text("フォルダから分かったこと").font(.headline)
                Spacer()
                Button("フォルダを選び直す…") { chooseFolder() }.buttonStyle(.link).disabled(busy || dirty)
            }
            ForEach(Array(dropped.enumerated()), id: \.offset) { _, item in
                VStack(alignment: .leading, spacing: 4) {
                    Label("候補から除外　" + item.title + (item.value.isEmpty ? "" : "　" + item.value),
                          systemImage: "exclamationmark.triangle")
                        .font(.callout.bold()).foregroundStyle(Color.warning)
                    Text(item.reason).font(.callout)
                    if !item.evidence.isEmpty {
                        Text(item.evidence.joined(separator: "、")).font(.caption).foregroundStyle(Color.subtle)
                    }
                }
                .accessibilityElement(children: .combine)
            }
            let careful = rows.filter(\.needsCheck)
            let safe = rows.filter { !$0.needsCheck }
            if !careful.isEmpty {
                Label("確かめる項目（\(careful.count)件）", systemImage: "eye.fill").font(.title3.bold()).accessibilityAddTraits(.isHeader)
                ForEach(careful) { reviewRow($0) }
            }
            if !safe.isEmpty {
                Label("そのままで大丈夫な項目（\(safe.count)件）", systemImage: "checkmark.seal.fill").font(.title3.bold())
                    .accessibilityAddTraits(.isHeader)
                ForEach(safe) { reviewRow($0) }
            }
            if !later.isEmpty {
                DisclosureGroup("このあと質問する項目（\(later.count)件）") {
                    VStack(alignment: .leading, spacing: 4) {
                        ForEach(later, id: \.self) { Text("・" + $0) }
                        if let laterNote { Text(laterNote).font(.caption).foregroundStyle(Color.subtle) }
                    }
                    .font(.callout).frame(maxWidth: .infinity, alignment: .leading).padding(.top, 4)
                }
                .font(.callout)
            }
            if !StartGuideAnswers.blanked(answers, keys: rows.map(\.key)).isEmpty {
                Text("空欄にした項目があります。値を入れてから進めてください（空欄のままでは推奨値が使われます）。")
                    .font(.caption).foregroundStyle(Color.danger)
            }
        }
    }

    @ViewBuilder private func reviewRow(_ row: StartGuideReport.Proposal) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            if editing.contains(row.key) {
                // 推奨値の採用では空欄を送っても推奨値が採られるので、「未記入」は出さない。
                entry(row.question, allowsBlank: false, evidence: row.evidence)
            } else {
                HStack(alignment: .firstTextBaseline) {
                    VStack(alignment: .leading, spacing: 2) {
                        QuestionTitle(title: row.title, recommended: row.recommend == row.value)
                        Text(shown(row)).font(.body.weight(.medium)).textSelection(.enabled)
                        if shown(row) != row.shown {
                            Label("変更後の値（まだ保存していません）", systemImage: "pencil").foregroundStyle(Color.warning)
                        } else if let naming = row.naming, !naming.rule.isEmpty {
                            Text("命名規則　").bold() + Text(naming.rule)
                        }
                        if let brief = row.brief { Text(brief).foregroundStyle(Color.subtle) }
                    }
                    .font(.callout)
                    .accessibilityElement(children: .combine)
                    Spacer()
                    Button("変更") { editing.insert(row.key) }
                        .accessibilityLabel("\(row.title)を変更")
                            .launchTowerCheckID("guide-edit-\(row.key)")
                }
                CheckLines(question: row.question, changed: changed(row.key))
                QuestionDetails(question: row.question, evidence: row.evidence)
            }
        }
        Divider()
    }

    @ViewBuilder private func extras(_ report: StartGuideReport) -> some View {
        if let outlook = report.outlook {
            OutlookView(outlook: outlook, waits: report.waits)
        } else {
            plainExtras(report)
        }
    }

    /// 1行の題名を返さない古いエンジンのときの表示。
    @ViewBuilder private func plainExtras(_ report: StartGuideReport) -> some View {
        if !report.notes.isEmpty {
            VStack(alignment: .leading, spacing: 4) {
                ForEach(report.notes, id: \.self) { Text($0).font(.callout) }
            }
        }
        if !report.waits.isEmpty {
            VStack(alignment: .leading, spacing: 6) {
                Text("待ち時間が入る可能性").font(.headline)
                ForEach(report.waits) { wait in
                    VStack(alignment: .leading, spacing: 2) {
                        Text("\(wait.title)（\(wait.status)）").font(.callout.bold())
                        Text(wait.message).font(.callout).textSelection(.enabled)
                        if let link = URL(string: wait.source_url), link.scheme == "https" {
                            Link("公式ページを開く", destination: link).font(.caption)
                        }
                    }
                }
            }
        }
        // 主役は質問。この一覧は必要な人だけ開く。本人の分と、AIエージェントに頼める分を分けて数える。
        if let person = report.person_tasks, let agent = report.agent_tasks {
            taskList("あなたが行うこと（\(person.count)件）", person, id: "guide-person-tasks")
            taskList("ストア画面の操作（\(agent.count)件）　AIアシスタントに頼めます", agent, id: "guide-agent-tasks")
        } else {
            taskList("あなたがストア画面で行う作業（\(report.your_tasks.count)件）", report.your_tasks, id: "guide-your-tasks")
        }
    }

    @ViewBuilder private func taskList(_ title: String, _ tasks: [String], id: String) -> some View {
        if !tasks.isEmpty {
            DisclosureGroup(title) {
                VStack(alignment: .leading, spacing: 4) {
                    ForEach(tasks, id: \.self) { task in
                        // コマンド名は画面の言葉に置き換える。
                        Text("・" + task.replacingOccurrences(of: "`resume` が示す", with: "アプリの画面が示す")
                            .replacingOccurrences(of: "（`approval-packet`）", with: "（確認票）"))
                            .font(.callout)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.top, 8)
            }
            .font(.headline)
            .launchTowerCheckID(id)
        }
    }

    /// The values the store fixes at creation. The same rows are shown to the person before any store screen is touched.
    private func confirmation(_ rows: [StartGuideReport.Confirmation]) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("ストアに入力する値の確認表").font(.headline)
            Text("ストアでアプリを作る前に、この表を見て確定します。変更できない値は、ここで決めたとおりに入力します。")
                .font(.callout).foregroundStyle(Color.subtle)
            Grid(alignment: .leading, horizontalSpacing: 12, verticalSpacing: 6) {
                ForEach(rows) { row in
                    GridRow(alignment: .firstTextBaseline) {
                        Text(row.title).font(.callout.bold())
                        Text(row.value).font(.callout).textSelection(.enabled)
                        Text(row.changeLabel).font(.caption).foregroundStyle(row.change == "fixed" ? Color.danger : Color.subtle)
                    }
                    .accessibilityElement(children: .combine)
                    .accessibilityLabel("\(row.title)、\(row.value)、\(row.changeLabel)。\(row.note)")
                    GridRow {
                        Text(row.note).font(.caption).foregroundStyle(Color.subtle).gridCellColumns(3)
                        if let link = URL(string: row.source_url), link.scheme == "https" {
                            Link("公式", destination: link).font(.caption)
                        }
                    }
                }
            }
        }
        .padding(10)
        .readingGlass(radius: 16)
    }

    @ViewBuilder private func primary(_ report: StartGuideReport) -> some View {
        switch report.state {
        case "in_progress" where report.asksForFolder:
            Button("アプリのフォルダを選ぶ…") { chooseFolder() }
                .buttonStyle(.borderedProminent).tint(.launchTowerFill).disabled(busy)
                .launchTowerCheckID("guide-folder")
        case "in_progress":
            // 押せない理由を黙らせない。答えが1つもないときは、何をすれば進めるかを書く。
            if !busy && !productNeedsID && unmade.isEmpty && encodedAnswers() == "{}" {
                Text("1つ答えると進めます。")
                    .font(.caption).foregroundStyle(Color.subtle).launchTowerCheckID("guide-answer-hint")
            }
            Button("保存して次へ") { run(["--answers-json", encodedAnswers()]) }
                .buttonStyle(.borderedProminent).tint(.launchTowerFill).disabled(busy || encodedAnswers() == "{}")
        case "review":
            Button("この内容で進める") {
                let changed = encodedAnswers()
                run(["--adopt-proposal"] + (changed == "{}" ? [] : ["--answers-json", changed]))
            }
            .buttonStyle(.borderedProminent).tint(.launchTowerFill)
            .disabled(busy || !StartGuideAnswers.blanked(answers, keys: (report.proposal ?? []).map(\.key)).isEmpty)
            .launchTowerCheckID("guide-adopt")
        case _ where report.needsStoreCorrection:
            Button("対象ストアを見直す") { correcting = true }
                .buttonStyle(.borderedProminent).tint(.launchTowerFill).disabled(busy || dirty)
        case "ready":
            blockedReason(report)
            Button("設定ファイルを作る") { run(["--finish"]) }.buttonStyle(.borderedProminent).tint(.launchTowerFill).disabled(busy)
                .disabled(processing || report.id_conflict != nil || (report.file_token != nil && !confirmedFiles))
                .launchTowerCheckID("guide-finish")
        case "files_ready":
            if report.file_token != nil {
                Button("回答から設定を作り直す") { run(["--finish"]) }.disabled(processing || busy || !confirmedFiles)
            }
            blockedReason(report)
            Button("このMacに追加して始める") { run(["--register"]) }.buttonStyle(.borderedProminent).tint(.launchTowerFill).disabled(busy)
                .disabled(processing || report.id_conflict != nil || (report.file_token != nil && !confirmedFiles))
                .launchTowerCheckID("guide-register")
        case "incomplete" where !(report.repair ?? []).isEmpty:
            // 止まった画面に、次の一手を主操作として出す。直す画面は、追加に要る項目が先頭に並ぶ。
            Button(report.undecided.isEmpty ? "この項目に答える" : "未定の項目に答える") { correcting = true }
                .buttonStyle(.borderedProminent).tint(.launchTowerFill).disabled(busy || dirty)
                .launchTowerCheckID("guide-answer-open")
        case "registered":
            Button("発射台を見る") { dismiss() }.buttonStyle(.borderedProminent).tint(.launchTowerFill)
                .keyboardShortcut(.cancelAction)
                .launchTowerCheckID("guide-open-pad")
        default:
            EmptyView()
        }
    }

    /// 主ボタンを押せない理由を、ボタンのそばに書く。
    @ViewBuilder private func blockedReason(_ report: StartGuideReport) -> some View {
        if report.id_conflict != nil {
            Text("管理名が重なっています。上の欄で管理名を変えると進めます。").font(.caption).foregroundStyle(Color.subtle)
        } else if report.file_token != nil && !confirmedFiles {
            Text("上の確認に印を付けると進めます。").font(.caption).foregroundStyle(Color.subtle)
        }
    }

    /// 閉じた行に出す値。Bundle IDと同じにしてあるSKUは、この画面で変えたBundle IDで見せる（保存でも同じ値になる）。
    private func shown(_ row: StartGuideReport.Proposal) -> String {
        if let typed = answers[row.key], !typed.isEmpty { return row.question.shown(typed) ?? typed }
        if row.naming?.follows == true, let bundle = answers["bundle"], !bundle.isEmpty { return bundle }
        return row.shown
    }

    private func changed(_ key: String) -> Bool {
        guard let typed = answers[key], !typed.isEmpty, let row = report?.proposal?.first(where: { $0.key == key }) else { return false }
        return typed != row.value
    }

    /// この画面で変える前のBundle ID。
    private var savedBundle: String? {
        report?.proposal?.first { $0.key == "bundle" }?.value
            ?? (report?.repair ?? []).first { $0.key == "bundle" }?.defaultValue
    }

    private func nameIDs(_ key: String, rule: String, base: String, app: String) async -> StartGuideResponse? {
        let script = Bundle.main.resourceURL?.appendingPathComponent("LaunchTowerTools/delivery/launchtower.py").path ?? ""
        let folder = workspace.path
        guard let typed = try? JSONEncoder().encode(answers.filter { !$0.value.isEmpty }) else { return nil }
        // 「=」でつなぐ。先頭が「-」の入力を、別の引数と取り違えない。
        let command = ["start", "--screen", "--name-ids", rule, "--name-field", key, "--name-base=" + base, "--name-app=" + app,
                       "--answers-json", String(decoding: typed, as: UTF8.self)]
        return await Task.detached {
            guard let data = try? Self.call(script, folder, command) else { return nil }
            return try? JSONDecoder().decode(StartGuideResponse.self, from: data)
        }.value
    }

    private func entry(_ question: StartGuideReport.Question, allowsBlank: Bool = true, evidence: [String] = []) -> some View {
        let suggestion = StartGuideAnswers.suggestion(key: question.key, value: question.defaultValue, correcting: correcting)
        // Bundle IDと同じにしてあるSKUは、開いた欄でも、保存したときの値で見せる。
        let following = question.naming?.follows == true ? answers["bundle"] : nil
        let answer = Binding(get: { answers[question.key] ?? following ?? (suggestion == nil ? question.defaultValue ?? "" : "") },
                             set: {
                                 answers = StartGuideAnswers.followingAgain(
                                    StartGuideAnswers.answering(question.key, $0, in: answers, bundle: savedBundle),
                                    follows: question.key == "sku" && question.naming?.follows == true, bundle: savedBundle)
                             })
        return VStack(alignment: .leading, spacing: 4) {
            QuestionTitle(title: question.title, recommended: question.recommend != nil && question.recommend == answer.wrappedValue)
            Text(question.brief ?? question.shownHint).font(.callout).foregroundStyle(Color.subtle)
            if let suggestion {
                if answer.wrappedValue.isEmpty {
                    Text("検出した候補　" + (question.shown(suggestion) ?? suggestion)).font(.callout)
                    Button("この候補に印を付ける") { answer.wrappedValue = suggestion }
                        .accessibilityLabel("\(question.title)の候補に印を付ける")
                        .launchTowerCheckID("guide-suggestion-\(question.key)")
                }
            }
            if question.key == "platforms" {
                // 決まった3つから選ぶので、文字を打たせない。送る値はエンジンの形式のまま。
                HStack(spacing: 16) {
                    ForEach([("ios", "iOS／iPadOS"), ("android", "Android"), ("macos", "macOS")], id: \.0) { value, label in
                        Toggle(label, isOn: Binding(
                            get: { chosen(answer.wrappedValue).contains(value) },
                            set: { on in
                                var values = chosen(answer.wrappedValue).filter { $0 != value }
                                if on { values.append(value) }
                                answer.wrappedValue = values.joined(separator: ",")
                            }))
                    }
                }
                if let soon = question.comingSoon, !soon.isEmpty { comingSoon(soon) }
            } else if let naming = question.naming {
                NamingInput(question: question, naming: naming, answer: answer, bundle: answers["bundle"] ?? savedBundle,
                            make: { rule, base, app in await nameIDs(question.key, rule: rule, base: base, app: app) },
                            apply: { given in
                                let applied = StartGuideAnswers.naming(given, in: answers, bundle: savedBundle)
                                answers = applied.answers
                                named[question.key] = applied.named
                            },
                            revert: {
                                if let last = named.removeValue(forKey: question.key) { answers = StartGuideAnswers.undoing(last, in: answers) }
                            },
                            waiting: { on in if on { unmade.insert(question.key) } else { unmade.remove(question.key) } })
            } else {
                QuestionInput(question: question, allowsBlank: allowsBlank, answer: answer)
            }
            CheckLines(question: question, changed: changed(question.key))
            QuestionDetails(question: question, evidence: evidence)
        }
    }

    private struct ComingSoonGroup: Identifiable {
        let id: String
        var stores: [StartGuideReport.ComingSoon]
    }

    /// Stores and devices that are on the way, by kind. They sit with the choices so the person knows they are planned,
    /// but are drawn smaller, stay off and cannot be switched on until Launch Tower supports them.
    private func comingSoon(_ stores: [StartGuideReport.ComingSoon]) -> some View {
        let groups = stores.reduce(into: [ComingSoonGroup]()) { groups, store in
            let kind = store.group ?? ""
            if let index = groups.firstIndex(where: { $0.id == kind }) {
                groups[index].stores.append(store)
            } else {
                groups.append(ComingSoonGroup(id: kind, stores: [store]))
            }
        }
        return VStack(alignment: .leading, spacing: 8) {
            Text("Chromeの個別試行は通常の配信対象に含みません。").font(.caption)
            ForEach(groups) { group in
                DisclosureGroup(group.id + "（準備中）") {
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 170), alignment: .leading)], alignment: .leading, spacing: 4) {
                        ForEach(group.stores, id: \.value) { store in
                            Toggle(store.label, isOn: .constant(false))
                                .disabled(true)
                                .accessibilityLabel("\(store.label)、準備中")
                        }
                    }
                    .controlSize(.small)
                }
            }
        }
        .padding(.top, 6)
    }

    private func chooseFolder() {
        let panel = NSOpenPanel()
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = false
        panel.message = "アプリのソースがあるフォルダを選びます"
        panel.prompt = "このフォルダを使う"
        guard panel.runModal() == .OK, let folder = panel.url?.path,
              let data = try? JSONEncoder().encode(["repo": folder]) else { return }
        run(["--answers-json", String(decoding: data, as: UTF8.self)])
    }

    private func chosen(_ answer: String) -> [String] {
        answer.split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }
    }

    private func encodedAnswers() -> String {
        // 未記入の回答と、本人が選んでいない申告の候補は送らない。
        let defaults = (correcting ? [] : report?.round?.questions ?? []).map { (key: $0.key, value: $0.defaultValue) }
        let given = StartGuideAnswers.encode(answers, defaults: defaults)
        guard let data = try? JSONEncoder().encode(given) else { return "{}" }
        return String(decoding: data, as: UTF8.self)
    }

    private func run(_ arguments: [String]) {
        guard !busy else { return }
        busy = true
        error = nil
        errorKind = nil
        let script = Bundle.main.resourceURL?
            .appendingPathComponent("LaunchTowerTools/delivery/launchtower.py").path ?? ""
        let folder = workspace.path
        Task {
            defer { busy = false }
            var args = arguments
            if !args.isEmpty, let revision = report?.draft_revision { args += ["--revision", revision] }
            if args.contains("--adopt-proposal"), let token = report?.proposal_fingerprint { args += ["--proposal-token", token] }
            if confirmedFiles, let token = report?.file_token, args.contains("--register") || args.contains("--finish") {
                args += ["--confirm-files", token]
            }
            let command = ["start", "--screen"] + args
            let data: Data
            do {
                data = try await Task.detached { try Self.call(script, folder, command) }.value
            } catch {
                self.error = LaunchTowerBridge.launchFailureMessage
                return
            }
            do {
                let decoded = try JSONDecoder().decode(StartGuideResponse.self, from: data)
                if let message = decoded.error {
                    error = message
                    errorKind = decoded.error_kind
                    return
                }
                guard let value = decoded.start else {
                    error = "初回ガイドの結果を読み込めませんでした。"
                    return
                }
                changes = ""
                done = ""
                confirmedFiles = false
                if arguments.isEmpty, let old = report, old.draft_revision == value.draft_revision,
                   let rows = value.proposal, old.proposal_fingerprint != value.proposal_fingerprint {
                    let keys = Set(rows.map(\.key))
                    let removed = (old.proposal ?? []).filter { !keys.contains($0.key) }
                    answers = answers.filter { keys.contains($0.key) }
                    editing.formIntersection(keys)
                    changes = removed.map { $0.title + " は提案から外れたため送信しません。\n" }.joined()
                    changes += "推奨値または根拠が変わりました。引き続き表示されている項目の入力は保持しています。\n" + rows.compactMap { row in
                        let before = old.proposal?.first { $0.key == row.key }?.shown
                        return before == row.shown ? nil : "\(row.title)　\(before ?? "未設定") → \(row.shown)"
                    }.joined(separator: "\n")
                } else if arguments.isEmpty && dirty {
                    // 途中の回答が変わっていなければ、入力はそのまま残す。変わっていたときだけ、入力を取り消してもらう。
                    guard StartGuideRules.keepsInput(shown: report?.draft_revision, fresh: value.draft_revision) else {
                        error = "別の画面で途中の回答が変わりました。この画面の入力を控えてから「この画面の入力を取り消す」を押し、読み直してください。"
                        errorKind = "draft_changed"
                        return
                    }
                } else {
                    answers = [:]
                    named = [:]
                    unmade = []
                    editing = []
                    correcting = false
                    localName = ""
                    formRevision += 1
                }
                report = value
                if let ask = value.discard {
                    if ask.state == "confirm_required" {
                        discarding = ask
                    } else if ask.state == "discarded" {
                        done = "「\(ask.title ?? "選んだアプリ")」の途中の回答を消しました。"
                    }
                }
                if value.state == "registered" { finished(value.releases ?? []) }
            } catch {
                self.error = LaunchTowerBridge.unknownOutcomeMessage(.unreadable, arguments: command)
            }
        }
    }

    private nonisolated static func call(_ script: String, _ folder: String, _ arguments: [String]) throws -> Data {
        try LaunchTowerBridge.shared.call(script: script, workspace: folder, arguments: arguments)
    }
}

private struct FolderHintKey: EnvironmentKey {
    static let defaultValue: String? = nil
}

extension EnvironmentValues {
    var folderHint: String? {
        get { self[FolderHintKey.self] }
        set { self[FolderHintKey.self] = newValue }
    }
}
