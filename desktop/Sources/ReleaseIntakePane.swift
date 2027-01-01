import SwiftUI

struct ReleaseIntake: Decodable, Identifiable, Sendable {
    struct Field: Decodable, Identifiable, Sendable {
        struct Option: Decodable, Sendable {
            let value: String
            let label: String
        }
        var id: String { key }
        let key: String
        let group: String
        let title: String
        let hint: String
        let value: String
        let state: String
        let options: [Option]
        let previous: String?
        let reused_from: String?
        let primary: Bool?
        let common: String?
        let version_specific: Bool?
        let evidence_hint: String?

        func label(_ code: String) -> String {
            options.first { $0.value == code }?.label ?? (code.isEmpty ? "未記入" : code)
        }

        var status: String? {
            if reused_from != nil { return "確認済み方針を引継ぎ" }
            return ["prefilled": "登録設定から入力済み", "undecided": "未定",
             "changed": "登録設定が変更されました", "observed": "管理画面で確認済み"][state]
        }
    }

    let id: String
    let revision: String
    let saved_at: String?
    let fields: [Field]

    var needsReview: Bool { fields.contains { $0.state == "changed" } }
}

enum IntakeRegionSelection {
    static func customValue(_ value: String) -> String {
        value.hasPrefix("全世界") || value == "pending" ? "" : value
    }

    static func codes(_ value: String) -> [String] {
        customValue(value).uppercased().split { $0.isWhitespace || $0 == "," || $0 == "、" }.map(String.init)
    }
}

struct ReleaseIntakePane: View {
    let intake: ReleaseIntake
    let workspace: URL
    private struct EvidenceResponse: Decodable { let intake: ReleaseIntake }
    @State private var evidence: [String: String] = [:]
    @State private var evidenceIssue: String?
    @State private var confirming = false
    @State private var discard = false
    let scope: String
    let busy: Bool
    let error: String?
    let close: () -> Void
    let save: ([String: String]) -> Void
    @State private var answers: [String: String]
    @State private var choosingRegions: Bool
    @State private var showingOthers = false

    private static let currencies = ["JPY", "USD", "EUR", "GBP", "CNY", "KRW", "TWD"]
    private static let regions = [("JP", "日本"), ("US", "米国"), ("GB", "英国"), ("DE", "ドイツ"), ("FR", "フランス"),
                                  ("CA", "カナダ"), ("AU", "オーストラリア"), ("KR", "韓国"), ("TW", "台湾"), ("CN", "中国本土")]

    init(intake: ReleaseIntake, workspace: URL, scope: String, busy: Bool, error: String?, close: @escaping () -> Void,
         save: @escaping ([String: String]) -> Void) {
        self.intake = intake
        self.workspace = workspace
        self.scope = scope
        self.busy = busy
        self.error = error
        self.close = close
        self.save = save
        _answers = State(initialValue: Dictionary(uniqueKeysWithValues: intake.fields.map { ($0.key, $0.value) }))
        let saved = intake.fields.first { $0.key == "regions" }?.value ?? ""
        _choosingRegions = State(initialValue: !["", "全世界", "JP", "pending"].contains(saved) && !saved.hasPrefix("全世界（"))
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("開始時の確認リスト").font(.title2.bold())
            // プラットフォームは対象の行に含まれる。別の欄で繰り返さない。
            Text(scope).foregroundStyle(Color.subtle).launchTowerCheckID("intake-platform")
            Text("分かる範囲を保存できます。送信・配信開始・公開は、対象の操作ごとに承認します。")
                .font(.callout).foregroundStyle(Color.subtle)
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    let others = intake.fields.filter { $0.primary == false }
                    groups(intake.fields.filter { $0.primary != false })
                    if !others.isEmpty {
                        DisclosureGroup("そのほかの項目（\(others.count)件・あとで回答できます）", isExpanded: $showingOthers) {
                            VStack(alignment: .leading, spacing: 18) { groups(others) }.padding(.top, 10)
                        }
                        .launchTowerCheckID("intake-others")
                    }
                    Text("審査連絡先・テスターの宛先・パスワードは、アプリごとの既存の設定を使います。")
                        .font(.callout).foregroundStyle(Color.subtle)
                }
                .disabled(busy)
                .padding(12)
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            if let evidenceIssue { Text(evidenceIssue).font(.caption).foregroundStyle(Color.warning) }
            if let error { Text(error).foregroundStyle(Color.danger).accessibilityLabel(error) }
            HStack {
                if busy { ProgressView().controlSize(.small).accessibilityLabel("保存・確認中") }
                if dirty { Text("編集中・未保存").font(.caption) }
                Spacer()
                FittingRow {
                    Button("閉じる", role: .cancel) { if dirty { discard = true } else { close() } }
                        .keyboardShortcut(.cancelAction).disabled(busy)
                        .launchTowerCheckID("release-sheet-close")
                    Button(changedDeclarations.isEmpty ? "保存して準備を進める" : "このバージョンの申告変更を確認") {
                        if changedDeclarations.isEmpty { save(answers) } else { confirming = true }
                    }
                    .buttonStyle(.borderedProminent).tint(.launchTowerFill)
                    .disabled(busy)
                    .launchTowerCheckID("intake-save")
                }
            }
            // この画面には申告変更の確認（alert）もあるので、破棄の確認は下の段に付ける。
            .confirmationDialog("保存していない入力を破棄しますか？", isPresented: $discard) {
                Button("破棄して閉じる", role: .destructive, action: close)
                Button("入力に戻る", role: .cancel) {}
            }
        }
        .padding(22)
        // 下部のボタンが、ウィンドウの最小の高さでも切れない大きさにする。
        .frame(width: 660, height: 540)
        .task(id: intake.id) { await loadEvidence() }
        .interactiveDismissDisabled(busy || dirty)
        .tracksUnsavedInput(dirty)
        .alert("このバージョンだけの申告を変更しますか？", isPresented: $confirming) {
            Button("入力に戻る", role: .cancel) {}
            Button("このバージョンに保存") { save(answers) }
        } message: {
            Text(([scope] + changedDeclarations + ["共通設定は変わりません。申告の準備・申告・提出前チェックリストを再確認してください。"]).joined(separator: "\n"))
        }
    }

    /// 開いたときの値から変えた項目があるか。保存済みの値のままなら、確認なしに閉じる。
    private var dirty: Bool { intake.fields.contains { answers[$0.key] != $0.value } }

    private var changedDeclarations: [String] {
        intake.fields.compactMap { field in
            guard field.group == "declarations", let value = answers[field.key], value != field.value else { return nil }
            return "\(field.title)　\(field.label(field.value)) → \(field.label(value))"
        }
    }

    // 一覧の読み込みで全アプリを走査せず、質問を開いた版だけ調べる。
    private func loadEvidence() async {
        guard intake.fields.contains(where: { $0.group == "declarations" }) else { return }
        let script = Bundle.main.resourceURL?.appendingPathComponent("LaunchTowerTools/delivery/launchtower.py").path ?? ""
        let path = workspace.path, identifier = intake.id
        do {
            let data = try await Task.detached {
                try LaunchTowerBridge.shared.call(script: script, workspace: path, arguments: ["intake", identifier])
            }.value
            let result = try JSONDecoder().decode(EvidenceResponse.self, from: data).intake
            guard result.id == identifier, result.revision == intake.revision else {
                evidenceIssue = "回答が更新されました。質問を開き直して確認してください。"
                return
            }
            for field in result.fields { evidence[field.key] = field.evidence_hint }
        } catch {
            evidenceIssue = "依存ライブラリを確認できません。アプリの設定と実際の送信内容を確認してください。"
        }
    }

    private func groups(_ shown: [ReleaseIntake.Field]) -> some View {
        ForEach(["conditions", "declarations", "testing", "devices"], id: \.self) { group in
            let fields = shown.filter { $0.group == group }
            if !fields.isEmpty {
                VStack(alignment: .leading, spacing: 10) {
                    Text(["conditions": "配信条件", "declarations": "申告の方針・根拠", "testing": "テストの案内",
                          "devices": "実機と確認範囲"][group] ?? "").font(.headline)
                    ForEach(fields) { field in entry(field) }
                }
            }
        }
    }

    private func entry(_ field: ReleaseIntake.Field) -> some View {
        let answer = Binding(get: { answers[field.key] ?? "" }, set: { answers[field.key] = $0 })
        return VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text(field.title)
                if let status = field.status { Text(status).font(.caption).foregroundStyle(Color.subtle) }
            }
            if let common = field.common {
                Text("アプリ共通　\(field.label(common))" + (field.version_specific == true ? " ・ このバージョンの回答を優先" : " ・ 共通から入力"))
                    .font(.callout).foregroundStyle(Color.subtle)
            }
            if let hint = evidence[field.key] {
                Text(hint).font(.callout).textSelection(.enabled)
            }
            if field.key == "price" {
                priceInput(answer)
            } else if field.key == "regions" {
                regionInput(answer)
            } else if field.options.isEmpty {
                HStack(alignment: .top) {
                    TextField(field.title, text: answer, prompt: Text(field.key == "test_plan" ? "端末名: 操作名" : field.previous == nil ? "" : field.hint),
                              axis: field.key == "test_plan" ? .vertical : .horizontal)
                        .labelsHidden()
                        .textFieldStyle(.roundedBorder)
                        .disabled(answer.wrappedValue == "pending")
                        .launchTowerCheckID("intake-\(field.key)")
                    Toggle("未定", isOn: Binding(get: { answer.wrappedValue == "pending" },
                                                 set: { answer.wrappedValue = $0 ? "pending" : field.value == "pending" ? "" : field.value }))
                }
            } else {
                Picker(field.title, selection: answer) {
                    Text("未記入").tag("")
                    ForEach(field.options, id: \.value) { option in Text(option.label).tag(option.value) }
                }
                .labelsHidden()
                .launchTowerCheckID("intake-\(field.key)")
            }
            if let previous = field.previous {
                Text("変更前 \(field.options.first { $0.value == previous }?.label ?? (previous.isEmpty ? "未記入" : previous))")
                    .font(.caption).foregroundStyle(Color.subtle)
            } else if !["price", "regions"].contains(field.key) {
                Text(field.hint).font(.caption).foregroundStyle(Color.subtle)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    // 保存する値は従来どおり「free」「JPY 400」「pending」の文字列。
    private func priceInput(_ answer: Binding<String>) -> some View {
        let value = answer.wrappedValue
        let paid = !["", "free", "pending"].contains(value)
        let parts = value.split(separator: " ", maxSplits: 1, omittingEmptySubsequences: false).map(String.init)
        let currency = paid ? parts[0] : "JPY"
        let amount = paid && parts.count > 1 ? parts[1] : ""
        return HStack {
            Picker("価格", selection: Binding(get: { paid ? "paid" : value },
                                             set: { answer.wrappedValue = $0 == "paid" ? "JPY " : $0 })) {
                Text("未記入").tag("")
                Text("無料").tag("free")
                Text("有料").tag("paid")
                Text("未定").tag("pending")
            }
            .labelsHidden()
            .fixedSize()
            .launchTowerCheckID("intake-price-kind")
            if paid {
                Picker("通貨", selection: Binding(get: { currency }, set: { answer.wrappedValue = "\($0) \(amount)" })) {
                    ForEach(Self.currencies.contains(currency) ? Self.currencies : Self.currencies + [currency], id: \.self) {
                        Text($0).tag($0)
                    }
                }
                .labelsHidden()
                .fixedSize()
                TextField("金額", text: Binding(get: { amount }, set: { answer.wrappedValue = "\(currency) \($0)" }),
                          prompt: Text("金額"))
                    .labelsHidden()
                    .textFieldStyle(.roundedBorder)
                    .frame(width: 140)
                    .launchTowerCheckID("intake-price")
            }
        }
    }

    // 保存する値は従来どおり「全世界」「JP, US」「pending」の文字列。
    private func regionInput(_ answer: Binding<String>) -> some View {
        let value = answer.wrappedValue
        let codes = IntakeRegionSelection.codes(value)
        let saved = intake.fields.first { $0.key == "regions" }?.value ?? ""
        let kind = choosingRegions ? "custom" : value
        return VStack(alignment: .leading, spacing: 8) {
            Picker("配信地域", selection: Binding(get: { kind }, set: {
                choosingRegions = $0 == "custom"
                if $0 != "custom" { answer.wrappedValue = $0 }
                else { answer.wrappedValue = IntakeRegionSelection.customValue(value) }
            })) {
                Text("未記入").tag("")
                Text("全世界").tag("全世界")
                if saved.hasPrefix("全世界（") { Text(saved).tag(saved) }
                Text("日本のみ").tag("JP")
                Text("国・地域を選ぶ").tag("custom")
                Text("未定").tag("pending")
            }
            .labelsHidden()
            .fixedSize()
            .launchTowerCheckID("intake-regions")
            if choosingRegions {
                LazyVGrid(columns: [GridItem(.adaptive(minimum: 130), alignment: .leading)], alignment: .leading) {
                    ForEach(Self.regions, id: \.0) { code, name in
                        Toggle(name, isOn: Binding(get: { codes.contains(code) }, set: { on in
                            answer.wrappedValue = (on ? codes + [code] : codes.filter { $0 != code }).joined(separator: ", ")
                        }))
                    }
                }
                TextField("地域コード", text: answer, prompt: Text("一覧にない国は二文字コードを追加（例 BR）"))
                    .textFieldStyle(.roundedBorder)
            }
        }
    }
}
