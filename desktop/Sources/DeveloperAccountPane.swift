import SwiftUI

struct DeveloperAccountReport: Decodable, Sendable {
    struct Candidate: Decodable, Sendable { let value, evidence: String }
    struct Question: Decodable, Identifiable, Sendable {
        var id: String { key }
        let key, title, brief: String
        let options: [StartGuideReport.Option]
        let value: String?
        var candidate: Candidate? = nil
    }
    struct Rule: Decodable, Equatable, Sendable { let rule, base: String }
    struct Naming: Decodable, Sendable {
        let saved: Rule?
        let example: String?
        let rules: [StartGuideReport.Naming.Rule]
    }
    struct Mac: Decodable, Sendable {
        let ready: Bool
        let text: String
    }

    /// 最初の案内を見せた結果。`nil` はまだ見せていない。
    let asked: String?
    let questions: [Question]
    let naming: Naming
    let mac: Mac
}

struct DeveloperAccountResponse: Decodable, Sendable {
    let developer: DeveloperAccountReport?
    var developer_asked: Bool? = nil
    let error: String?
}

/// 本人について一度だけ答える内容。入力のうち、保存したものと違う項目だけをエンジンへ渡す。
struct DeveloperAccountEntry: Equatable {
    var values: [String: String] = [:]
    var rule = ""
    var base = ""

    init() {}

    /// 保存した答えを入れる。最初の案内では、このMacや登録済みのアプリから分かる候補も入れておく。
    /// 一度答えた後は、未回答に戻した項目を候補で埋め直さない。
    init(_ report: DeveloperAccountReport) {
        for question in report.questions { values[question.key] = question.value ?? (report.asked == nil ? question.candidate?.value : nil) }
        rule = report.naming.saved?.rule ?? ""
        base = report.naming.saved?.base ?? ""
    }

    /// 保存する変更。空にした項目は null（消す）。変わっていなければ空。
    func changes(from report: DeveloperAccountReport) -> [String: Any] {
        var result: [String: Any] = [:]
        for question in report.questions where values[question.key] != question.value {
            result[question.key] = values[question.key] ?? NSNull()
        }
        if rule.isEmpty {
            if report.naming.saved != nil { result["naming"] = NSNull() }
        } else if DeveloperAccountReport.Rule(rule: rule, base: base) != report.naming.saved {
            result["naming"] = ["rule": rule, "base": base]
        }
        return result
    }

    var complete: Bool { rule.isEmpty || !base.trimmingCharacters(in: .whitespaces).isEmpty }
}

/// 開発者アカウント：どのアプリにも共通の答えを、最初に一度だけ聞き、後から1か所で変える。
/// 登録済みのアプリと、答え済みの内容は変えない。パスワード・鍵・連絡先は入力させない。
@MainActor
struct DeveloperAccountPane: View {
    let workspace: URL
    /// 最初の案内として開いたか。「あとで」で必ず先へ進める。
    let first: Bool
    /// 短い案内の1ページとして窓の中に置くときの、戻り先と進み先。シートではどちらも使わず、閉じる。
    var back: (() -> Void)?
    var done: (() -> Void)?
    @State private var report: DeveloperAccountReport?
    @State private var entry = DeveloperAccountEntry()
    @State private var opened = DeveloperAccountEntry()
    @State private var busy = false
    @State private var saved = false
    @State private var error: String?
    @State private var discard = false
    @State private var returning = false
    @Environment(\.dismiss) private var dismiss
    @AccessibilityFocusState private var headingFocused: Bool
    /// 答え終えた後に案内で戻ってきて、何も変えていない。主な操作は「次へ」になる。
    private var onlyNext: Bool { first && report?.asked == "saved" && !dirty }

    private var changes: [String: Any] { report.map { entry.changes(from: $0) } ?? [:] }
    private var dirty: Bool { entry != opened }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("開発者アカウント")
                .font(done == nil ? .title2.bold() : .largeTitle.weight(.semibold))
                .frame(maxWidth: .infinity, alignment: done == nil ? .leading : .center)
                .accessibilityAddTraits(.isHeader).accessibilityFocused($headingFocused)
            Text(first ? "答えた内容は、次のアプリにも使います。分からない項目は空のままで大丈夫です。"
                 : "次に追加するアプリから使います。登録済みのアプリは変わりません。")
                .font(.callout).fixedSize(horizontal: false, vertical: true)
            ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    if let report {
                        ForEach(report.questions) { account($0) }
                        mac(report.mac)
                        naming(report.naming)
                    }
                }
                .disabled(busy)
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(12)
            }
            if let error {
                Text(error).font(.callout.bold()).foregroundStyle(Color.danger).fixedSize(horizontal: false, vertical: true)
                if DeveloperToolsInstallButton.applies(to: error) { DeveloperToolsInstallButton() }
                if report == nil { Button("もう一度読み込む") { run([]) }.disabled(busy) }
            }
            if saved { Label("保存しました。", systemImage: "checkmark.circle.fill").font(.callout) }
            HStack {
                Label("このMacの中だけに保存します。パスワードや鍵は入れません。", systemImage: "lock.fill")
                    .font(.caption).foregroundStyle(Color.subtle)
                if busy { ProgressView().controlSize(.small).accessibilityLabel("処理中") }
                Spacer()
                FittingRow {
                    if back != nil {
                        Button("戻る") { returning = true; close() }.disabled(busy)
                    }
                    Button(!first ? "閉じる" : onlyNext ? "次へ" : "あとで") {
                        returning = false
                        close()
                    }
                        .keyboardShortcut(onlyNext ? .defaultAction : .cancelAction).disabled(busy).launchTowerCheckID("developer-later")
                    Button(first ? "保存して進む" : "保存") { save() }
                        .buttonStyle(.borderedProminent).tint(.launchTowerFill)
                        .disabled(busy || changes.isEmpty || !entry.complete)
                        .keyboardShortcut(first && !onlyNext ? .defaultAction : nil)
                        .launchTowerCheckID("developer-save")
                }
            }
        }
        .padding(22)
        .frame(width: done == nil ? 660 : nil, height: done == nil ? 560 : nil)
        .frame(maxWidth: 760, maxHeight: done == nil ? nil : .infinity)
        .interactiveDismissDisabled(busy || dirty || first)
        .tracksUnsavedInput(dirty)
        .confirmationDialog("保存していない入力を破棄しますか？", isPresented: $discard) {
            Button("破棄して閉じる", role: .destructive) { leave() }
            Button("入力に戻る", role: .cancel) {}
        }
        .onChange(of: entry) { if dirty { saved = false } }
        .task {
            if done != nil { headingFocused = true }
            run([])
        }
    }

    private func heading(_ title: String, _ icon: String) -> some View {
        Label(title, systemImage: icon).font(.headline).accessibilityAddTraits(.isHeader)
    }

    private func account(_ question: DeveloperAccountReport.Question) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            heading(question.title, question.key == "apple_account" ? "apple.logo" : "play.fill")
            Text(question.brief).font(.callout).foregroundStyle(Color.subtle)
            HStack(spacing: 12) {
                Picker(question.title, selection: Binding(get: { entry.values[question.key] ?? "" },
                                                          set: { entry.values[question.key] = $0.isEmpty ? nil : $0 })) {
                    ForEach(question.options, id: \.value) { Text($0.label).tag($0.value) }
                }
                .pickerStyle(.segmented).labelsHidden().fixedSize()
                .launchTowerCheckID("developer-\(question.key)")
                if entry.values[question.key] != nil {
                    Button("未回答に戻す") { entry.values[question.key] = nil }.buttonStyle(.link)
                }
            }
            if let candidate = question.candidate, entry.values[question.key] ?? candidate.value == candidate.value {
                let name = question.options.first { $0.value == candidate.value }?.label ?? candidate.value
                Label((entry.values[question.key] == nil ? "候補　\(name)。" : "") + candidate.evidence + "。", systemImage: "magnifyingglass").font(.callout)
                    .fixedSize(horizontal: false, vertical: true)
            }
            if entry.values[question.key] == "none" {
                Text("アプリの準備は進められます。次に追加するときに、もう一度確かめます。").font(.callout)
            }
        }
    }

    private func mac(_ mac: DeveloperAccountReport.Mac) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            heading("このMac", "desktopcomputer")
            Label(mac.text, systemImage: mac.ready ? "checkmark.circle.fill" : "questionmark.circle")
                .font(.callout).foregroundStyle(mac.ready ? Color.primary : Color.warning)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private func naming(_ naming: DeveloperAccountReport.Naming) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            heading("IDの付け方", "tag.fill")
            Text("アプリのIDを作るときに、この言葉を入れておきます。IDはアプリを出すと誰でも見られます。")
                .font(.callout).foregroundStyle(Color.subtle).fixedSize(horizontal: false, vertical: true)
            Picker("IDの付け方", selection: Binding(get: { entry.rule }, set: { entry.rule = $0; entry.base = "" })) {
                Text("アプリごとに決める").tag("")
                ForEach(naming.rules) { Text($0.label).tag($0.value) }
            }
            .labelsHidden().fixedSize().launchTowerCheckID("developer-naming")
            if let rule = naming.rules.first(where: { $0.value == entry.rule }), let word = rule.base {
                Text(rule.note).font(.callout).fixedSize(horizontal: false, vertical: true)
                TextField(word.label, text: $entry.base, prompt: Text(word.example))
                    .textFieldStyle(.roundedBorder).autocorrectionDisabled().frame(maxWidth: 300)
                    .accessibilityLabel(word.label).launchTowerCheckID("developer-base")
                if let example = naming.example, naming.saved == .init(rule: entry.rule, base: entry.base) {
                    Text("例　").foregroundStyle(Color.subtle) + Text(example).bold()
                }
            }
        }
    }

    private func close() {
        if dirty { discard = true } else { leave() }
    }

    /// 最初の案内を「あとで」にしたことを残す。残せなくても、先へは必ず進める。
    private func leave() {
        if returning, let back { return back() }
        guard first, report?.asked == nil else { return end() }
        run(["--later"]) { end() }
    }

    /// 窓の中のページでは dismiss を呼ばない（窓ごと閉じてしまう）。
    private func end() {
        if let done { done() } else { dismiss() }
    }

    private func save() {
        guard let data = try? JSONSerialization.data(withJSONObject: changes, options: .sortedKeys) else { return }
        run(["--set", String(decoding: data, as: UTF8.self)]) {
            if error == nil { if first { end() } else { saved = true } }
        }
    }

    private func run(_ arguments: [String], then: @escaping () -> Void = {}) {
        guard !busy else { return }
        busy = true
        error = nil
        saved = false
        let folder = workspace.path
        Task {
            let answer = try? await Task.detached { try Self.call(workspace: folder, arguments) }.value
            busy = false
            if let value = answer?.developer {
                report = value
                entry = DeveloperAccountEntry(value)
                opened = entry
            } else {
                error = answer?.error ?? "開発者アカウントを読み込めませんでした。"
            }
            then()
        }
    }

    nonisolated static func call(workspace: String, _ arguments: [String]) throws -> DeveloperAccountResponse {
        let script = Bundle.main.resourceURL?.appendingPathComponent("LaunchTowerTools/delivery/launchtower.py").path ?? ""
        let data = try LaunchTowerBridge.shared.call(script: script, workspace: workspace, arguments: ["developer"] + arguments)
        return try JSONDecoder().decode(DeveloperAccountResponse.self, from: data)
    }

    /// 最初の案内をまだ見せていないか。読めないときは見せない（アプリの追加を止めない）。
    nonisolated static func unasked(workspace: String) -> Bool {
        (try? call(workspace: workspace, ["--asked"]))?.developer_asked == false
    }
}
