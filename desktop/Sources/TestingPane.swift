import AppKit
import SwiftUI

struct SharedTesting: Decodable, Sendable {
    struct Coverage: Decodable, Sendable {
        let title: String
        let remaining: [String]
        /// 件数。古い出力にはない（そのときは題名と残りの行から読む）。
        let planned: Int?
        let passed: Int?
        let held: Int?
        let open: Int?

        /// 計画がないとき、件数を読み取れないときは nil。
        var counts: SimpleStatus.Coverage? {
            SimpleStatus.coverage(title: title, remaining: remaining, planned: planned, passed: passed, held: held, open: open)
        }

        private var noPlan: Bool { planned == 0 || title.hasSuffix("計画なし") }

        /// 件数を読み取れないが、残りがあるときの添え書き（配信エンジンの題名のまま）。
        var unreadNote: String? { counts == nil && !noPlan && !remaining.isEmpty ? title : nil }

        /// 一覧の行に足す短い形。計画がなければ何も足さない。
        var rowNote: String? { counts?.short ?? (noPlan ? nil : title) }
    }
    var coverage: Coverage?
    let channel: String
    let invite: String?
    let stages: [String: [TestObservation]]
    let history: [TestObservation]

    var channelTitle: String {
        ["internal": "内部テスト", "alpha": "クローズドテスト", "beta": "オープンテスト", "production": "本番"]
            .reduce(channel) { $0.replacingOccurrences(of: "· \($1.key)", with: "· \($1.value)") }
    }

    var installedDevices: [String] {
        (stages["installation"] ?? []).filter { $0.outcome == "pass" }.map(\.device)
    }
}

struct TestObservation: Decodable, Identifiable, Sendable {
    let id: Int
    let stage: TestStage
    let device: String
    let operation: String
    let time: String
    let outcome: String
    let source: TestSource
    let note: String
    let severity: String?
    let identityUnconfirmed: Bool?
    let os: String?
    let version: String?
    let build: String?
    let buildSource: TestSource?
    let installationSource: TestSource?

    enum CodingKeys: String, CodingKey {
        case id, stage, device, operation, time, outcome, source, note, severity, os, version, build
        case buildSource = "build_source"
        case installationSource = "installation_source"
        case identityUnconfirmed = "identity_unconfirmed"
    }

    var result: String {
        if identityUnconfirmed == true { return "バージョン違いのため再確認が必要" }
        if let severity { return ["critical": "問題を確認 · 重大", "high": "問題を確認 · 高", "medium": "問題を確認 · 中"][severity] ?? "要対応" }
        return ["pass": "確認済み", "waiting": "反映待ち"][outcome] ?? "要対応"
    }
    /// 現在地の「要対応」と同じ色で示す対象。確認済み・反映待ちは含めない。
    var needsAttention: Bool { identityUnconfirmed == true || !["pass", "waiting"].contains(outcome) }
    var symbol: String { identityUnconfirmed == true ? "exclamationmark.triangle" : ["pass": "checkmark.circle", "waiting": "hourglass"][outcome] ?? "exclamationmark.triangle" }

    var buildDetails: String? {
        guard let version, let build else { return nil }
        let versionText = version.isEmpty ? "バージョン未確認" : "バージョン \(version)（\((installationSource ?? source).title)）"
        let buildText = build.isEmpty ? "ビルド未確認" : "ビルド \(build)（\(buildSource?.title ?? "確認元未記録")）"
        return [os, versionText, buildText].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · ")
    }
}

enum TestSource: String, CaseIterable, Decodable, Identifiable, Sendable {
    case store, device, tester

    var id: Self { self }

    var title: String {
        switch self {
        case .store: "ストア管理画面"
        case .device: "端末で直接確認"
        case .tester: "テスター報告"
        }
    }
}

enum TestStage: String, CaseIterable, Decodable, Identifiable, Sendable {
    case distribution, participation, availability, installation, qa

    var id: Self { self }

    var title: String {
        switch self {
        case .distribution: "ストアのテスト配信"
        case .participation: "テストへの参加"
        case .availability: "配布ページでの入手可否"
        case .installation: "端末へのインストール"
        case .qa: "実機での操作確認"
        }
    }

    var sources: [TestSource] {
        switch self {
        case .distribution: [.store]
        case .participation: [.tester, .device, .store]
        case .availability, .installation, .qa: [.tester, .device]
        }
    }
}

@MainActor
struct TestingPane: View {
    let testing: SharedTesting
    let releaseID: String
    let app: String
    let version: String
    let build: String
    let busy: Bool
    let save: ([String], @escaping (String?) -> Void) -> Void

    @State private var edit: Edit?
    @State private var copied = false
    @State private var showOtherStages = false

    private enum Edit: Identifiable {
        case link
        case observation(TestStage, TestObservation?)

        var id: String {
            switch self {
            case .link: "link"
            case let .observation(stage, item): "\(stage.rawValue)/\(item?.id ?? 0)"
            }
        }

        var observation: (TestStage?, TestObservation?) {
            if case let .observation(stage, item) = self { return (stage, item) }
            return (nil, nil)
        }
    }

    private var isTestFlight: Bool { testing.channel == "TestFlight" }

    private var channelTitle: String { testing.channelTitle }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("\(channelTitle) のテスト").font(.headline).accessibilityAddTraits(.isHeader)
            HStack {
                Button(testing.invite == nil ? "参加リンクを登録…" : "参加リンクを編集…") { edit = .link }
                if let invite = testing.invite {
                    Button("端末向け案内をコピー") {
                        NSPasteboard.general.clearContents()
                        let directions = isTestFlight
                            ? "テスト端末でリンクを開き、TestFlightで対象ビルドを選びます。更新後はアプリを開き直し、設定画面でバージョンとビルド番号を確認してください。"
                            : "テスト端末でリンクを開き、登録済みのGoogleアカウントで参加してください。参加画面の案内からPlayストアを開きます。入手できない場合は表示内容を控え、反映後に同じアカウントで参加リンクを開き直してください。"
                        let text = "\(app) \(version)（ビルド \(build)）\n\(channelTitle)\n\(directions)\n\(invite)"
                        copied = NSPasteboard.general.setString(text, forType: .string)
                    }
                    .launchTowerCheckID("test-copy")
                    if copied { Text("コピー済み").foregroundStyle(Color.subtle) }
                }
            }
            .onChange(of: testing.invite) { _, _ in copied = false }
            if let next = nextStage {
                Text("次に記録する項目").font(.callout).foregroundStyle(Color.subtle)
                if stageSettled(next), let open = openOperations {
                    // 記録は合格だけでも、計画した操作や端末が残っている。
                    Text("計画した操作が、あと\(open.count)件残っています。次: \(open.next)").textSelection(.enabled)
                }
                stageRow(next)
            } else if let held = testing.coverage?.counts?.held, held > 0 {
                Text("保留にした操作が\(held)件あります。ほかの記録は、すべて確認済みです。").foregroundStyle(Color.subtle)
            } else {
                Text("記録のある項目は、すべて確認済みです。").foregroundStyle(Color.subtle)
            }
            DisclosureGroup(otherStagesTitle, isExpanded: $showOtherStages) {
                VStack(alignment: .leading, spacing: 10) {
                    ForEach(TestStage.allCases.filter { $0 != nextStage }) { stageRow($0) }
                }
                .padding(.top, 6)
            }
            .launchTowerCheckID("test-other-stages")
            if !testing.history.isEmpty {
                DisclosureGroup("過去のテスト記録") {
                    ForEach(testing.history) { item in
                        observation(item, inHistory: true)
                    }
                }
            }
        }
        .disabled(busy)
        .sheet(item: $edit) { item in
            let (stage, entry) = item.observation
            TestEntrySheet(
                releaseID: releaseID, scope: "\(app) \(version)（ビルド \(build)） · \(channelTitle)",
                stage: stage, entry: entry, installedDevices: testing.installedDevices, isTestFlight: isTestFlight,
                invite: testing.invite, busy: busy, save: save
            )
        }
    }

    /// 記録が1件以上あり、どれも合格の項目。
    private func stageSettled(_ stage: TestStage) -> Bool {
        let items = testing.stages[stage.rawValue] ?? []
        return !items.isEmpty && !items.contains { $0.outcome != "pass" || $0.identityUnconfirmed == true }
    }

    /// 計画した操作のうち、保留を除いてまだ合格していないもの。件数と、その先頭（端末 · 操作）。
    private var openOperations: (count: Int, next: String)? {
        guard let coverage = testing.coverage else { return nil }
        let rows = coverage.remaining.filter { !$0.hasSuffix("（保留）") }
        let open = coverage.counts?.open ?? rows.count
        guard let first = rows.first, open > 0 else { return nil }
        return (open, first)
    }

    /// 5項目の記録がそろっていても、計画した操作が残っている間は「すべて確認済み」と言わず、操作確認を次の項目にする。
    private var nextStage: TestStage? {
        TestStage.allCases.first { !stageSettled($0) } ?? (openOperations == nil ? nil : .qa)
    }

    private var otherStagesTitle: String {
        let others = TestStage.allCases.filter { $0 != nextStage }
        let items = others.flatMap { testing.stages[$0.rawValue] ?? [] }
        let problems = items.filter { $0.outcome != "pass" || $0.identityUnconfirmed == true }.count
        let recorded = others.filter { !(testing.stages[$0.rawValue] ?? []).isEmpty }.count
        return "ほかの項目 \(others.count)件（記録あり \(recorded)件" + (problems > 0 ? "・要対応 \(problems)件）" : "）")
    }

    @ViewBuilder private func stageRow(_ stage: TestStage) -> some View {
        let items = testing.stages[stage.rawValue] ?? []
        HStack {
            Text(stage.title)
            if items.isEmpty { Text("未記録").foregroundStyle(Color.subtle) }
            Spacer()
            Button("記録…") { edit = .observation(stage, nil) }
                .accessibilityLabel("\(stage.title)を記録")
                .disabled(stage == .qa && testing.installedDevices.isEmpty)
                .launchTowerCheckID("test-stage-\(stage.rawValue)")
        }
        if stage == .qa && testing.installedDevices.isEmpty {
            Button("先にインストールした端末を記録…") { edit = .observation(.installation, nil) }
                .buttonStyle(.link)
        }
        ForEach(items) { item in
            observation(item, inHistory: false)
        }
    }

    private func observation(_ item: TestObservation, inHistory: Bool) -> some View {
        let title = [inHistory ? item.stage.title : "", item.device, item.operation, item.result]
            .filter { !$0.isEmpty }.joined(separator: " · ")
        return DisclosureGroup {
            VStack(alignment: .leading, spacing: 5) {
                if let build = item.buildDetails { Text(build).font(.caption) }
                Text(item.note).textSelection(.enabled)
                if let date = try? Date.ISO8601FormatStyle(includingFractionalSeconds: true).parse(item.time) {
                    Text("\(item.source.title) · \(date.formatted(date: .abbreviated, time: .shortened))")
                        .font(.caption).foregroundStyle(Color.subtle)
                } else {
                    Text(item.source.title).font(.caption).foregroundStyle(Color.subtle)
                }
                if !inHistory {
                    Button("再記録…") { edit = .observation(item.stage, item) }
                        .launchTowerCheckID("test-rerecord-\(item.id)")
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        } label: {
            Label(title, systemImage: item.symbol)
                .foregroundStyle(item.needsAttention ? Color.warning : Color.primary)
        }
        .launchTowerCheckID("test-observation-\(item.id)")
    }
}

@MainActor
struct TestEntrySheet: View {
    let releaseID: String
    let scope: String
    let stage: TestStage?
    let installedDevices: [String]
    let isTestFlight: Bool
    let hadInvite: Bool
    let busy: Bool
    let save: ([String], @escaping (String?) -> Void) -> Void

    @Environment(\.dismiss) private var dismiss
    @State private var device: String
    @State private var source: TestSource
    @State private var outcome: String
    @State private var severity: String
    @State private var operation: String
    @State private var os: String
    @State private var version: String
    @State private var build: String
    @State private var buildSource: TestSource
    @State private var note = ""
    @State private var url: String
    @State private var error: String?

    @State private var initial: [String]?

    private var values: [String] {
        [device, source.rawValue, outcome, severity, operation, os, version, build, buildSource.rawValue, note, url]
    }

    private var dirty: Bool { initial.map { $0 != values } ?? false }

    private func resultChoice(_ code: String, _ title: String) -> some View {
        Button(title, systemImage: outcome == code ? "largecircle.fill.circle" : "circle") {
            outcome = code
        }
        .buttonStyle(.borderless)
        .tint(outcome == code ? Color.launchTower : Color.primary)
        .accessibilityAddTraits(outcome == code ? .isSelected : [])
        .launchTowerCheckID("test-outcome-\(code)")
    }

    init(releaseID: String, scope: String, stage: TestStage?, entry: TestObservation?, device: String? = nil, installedDevices: [String], isTestFlight: Bool,
         invite: String?, busy: Bool, save: @escaping ([String], @escaping (String?) -> Void) -> Void) {
        self.releaseID = releaseID
        self.scope = scope
        self.stage = stage
        self.installedDevices = installedDevices
        self.isTestFlight = isTestFlight
        self.hadInvite = invite != nil
        self.busy = busy
        self.save = save
        _device = State(initialValue: entry?.device ?? device ?? (stage == .qa ? installedDevices.first ?? "" : ""))
        _source = State(initialValue: entry?.source ?? stage?.sources.first ?? .tester)
        _outcome = State(initialValue: entry?.outcome ?? "")
        _severity = State(initialValue: entry?.severity ?? "")
        _operation = State(initialValue: entry?.operation ?? "")
        _os = State(initialValue: entry?.os ?? "")
        _version = State(initialValue: entry?.version ?? "")
        _build = State(initialValue: entry?.build ?? "")
        _buildSource = State(initialValue: entry?.buildSource ?? .device)
        _url = State(initialValue: invite ?? "")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 15) {
            Text(stage?.title ?? "参加リンク").font(.title2.bold())
            Text(scope).foregroundStyle(Color.subtle)
            if let stage {
                Form {
                    if stage == .qa {
                        Picker("端末", selection: $device) {
                            if !installedDevices.contains(device) { Text("端末を選択").tag(device) }
                            ForEach(installedDevices, id: \.self) { Text($0).tag($0) }
                        }
                        TextField("操作名", text: $operation, prompt: Text("例　PDFの取り込み"))
                            .launchTowerCheckID("test-operation")
                    } else if stage != .distribution {
                        TextField("端末名", text: $device, prompt: Text("例　テスト用iPhone"))
                            .launchTowerCheckID("test-device")
                    }
                    if stage != .distribution {
                        Picker("確認方法", selection: $source) {
                            ForEach(stage.sources) { Text($0.title).tag($0) }
                        }
                    }
                    if stage == .installation {
                        TextField("OS（任意）", text: $os)
                        TextField("端末で確認したバージョン（任意）", text: $version)
                        TextField("ビルド番号（任意）", text: $build)
                        if !trim(build).isEmpty {
                            Picker("ビルド番号の確認元", selection: $buildSource) {
                                ForEach(TestSource.allCases) { Text($0.title).tag($0) }
                            }
                        }
                    }
                    LabeledContent("結果") {
                        FittingRow {
                            resultChoice("pass", "確認済み")
                            resultChoice("blocked", "要対応")
                            if stage == .availability { resultChoice("waiting", "ストアの反映待ち") }
                        }
                    }
                    if stage == .qa && outcome == "blocked" {
                        Picker("実際に観測した問題", selection: $severity) {
                            Text("未確定").tag("")
                            Text("中").tag("medium")
                            Text("高").tag("high")
                            Text("重大").tag("critical")
                        }
                    }
                    TextField("結果の点検記録", text: $note, axis: .vertical).lineLimit(2...4)
                        .launchTowerCheckID("test-note")
                }
                .formStyle(.columns).disabled(busy)
            } else {
                TextField("テスト参加URL", text: $url).disabled(busy)
                if isTestFlight {
                    Text("内部テスターにはApp Store Connectから招待します。")
                        .foregroundStyle(Color.subtle)
                }
            }
            if let error { Text(error).foregroundStyle(Color.danger) }
            HStack {
                if stage == nil && hadInvite {
                    Button("リンクを外す") { submit(["test-link", releaseID, "--clear"]) }
                }
                Spacer()
                CancelEditingButton(dirty: dirty) { dismiss() }
                Button("保存") { submit(arguments) }
                    .keyboardShortcut(.defaultAction)
                    .buttonStyle(.borderedProminent).tint(.launchTowerFill)
                    .disabled(!canSave)
                    .launchTowerCheckID("test-save")
            }
            .disabled(busy)
        }
        .padding(22)
        .frame(width: 490)
        .onAppear { if initial == nil { initial = values } }
        .onChange(of: [device, operation, os, version, build, source.rawValue, buildSource.rawValue]) { _, _ in
            // メモだけの追記は同じ確認。対象や確認方法を変えたら前の結果を使わない。
            outcome = ""
            severity = ""
        }
        .tracksUnsavedInput(dirty)
        .interactiveDismissDisabled(busy || dirty)
    }

    private var canSave: Bool {
        guard let stage else { return !trim(url).isEmpty }
        let validOutcome = outcome == "pass" || outcome == "blocked" || (stage == .availability && outcome == "waiting")
        return validOutcome && !trim(note).isEmpty && (stage == .distribution || !trim(device).isEmpty)
            && (stage != .qa || (installedDevices.contains(device) && !trim(operation).isEmpty))
    }

    private var arguments: [String] {
        guard let stage else { return ["test-link", releaseID, "--url", trim(url)] }
        var result = ["record-test", releaseID, stage.rawValue, "--outcome", outcome, "--source", source.rawValue,
                      "--note=\(trim(note))"]
        var fields = [("device", device), ("operation", operation)]
        if stage == .qa && outcome == "blocked" && !severity.isEmpty { fields.append(("severity", severity)) }
        if stage == .installation {
            fields += [("os", os), ("version", version), ("build", build)]
            if !trim(build).isEmpty { result += ["--build-source", buildSource.rawValue] }
        }
        result += fields.filter { !trim($0.1).isEmpty }.map { "--\($0.0)=\(trim($0.1))" }
        return result
    }

    private func submit(_ arguments: [String]) {
        error = nil
        save(arguments) { message in
            if let message { error = message } else { dismiss() }
        }
    }

    private func trim(_ value: String) -> String {
        value.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
