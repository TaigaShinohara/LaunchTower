import SwiftUI

/// Boxes to tick for a question answered with a list of codes. Long lists get a search field and scroll.
struct ChoiceBoxes: View {
    let title: String
    let choices: [StartGuideChoices.Choice]
    let exclusive: [String]
    /// How many may be ticked. Once reached, the unticked boxes cannot be pressed until one is unticked.
    var limit: Int? = nil
    @Binding var answer: String
    @State private var words = ""

    var body: some View {
        let picked = StartGuideChoices.chosen(answer)
        VStack(alignment: .leading, spacing: 6) {
            if choices.count > 20 {
                TextField("名前で探す", text: $words)
                    .textFieldStyle(.roundedBorder).frame(maxWidth: 260)
                    .accessibilityLabel("\(title)を名前で探す")
            }
            let grid = LazyVGrid(columns: [GridItem(.adaptive(minimum: 260), alignment: .leading)], alignment: .leading, spacing: 4) {
                ForEach(StartGuideChoices.filtered(choices, by: words), id: \.value) { choice in
                    Toggle(choice.label, isOn: Binding(
                        get: { picked.contains { $0.caseInsensitiveCompare(choice.value) == .orderedSame } },
                        set: { answer = StartGuideChoices.toggled(answer, value: choice.value, on: $0, exclusive: exclusive) }))
                    .toggleStyle(.checkbox)
                    .disabled(limit.map { picked.count >= $0 } == true
                              && !picked.contains { $0.caseInsensitiveCompare(choice.value) == .orderedSame })
                }
            }
            if choices.count > 20 {
                ScrollView { grid.padding(.vertical, 4) }.frame(height: 180)
            } else {
                grid
            }
            if !picked.isEmpty {
                let names = picked.map { code in choices.first { $0.value.caseInsensitiveCompare(code) == .orderedSame }?.label ?? code }
                Text("選んだもの: " + names.joined(separator: "、")).font(.caption)
            }
        }
    }
}

/// 商品IDが空だと価格などを書いた行が送信対象から落ちる。完了する前に親のフォームに知らせる。
struct ProductNeedsID: PreferenceKey {
    static let defaultValue = false
    static func reduce(value: inout Bool, nextValue: () -> Bool) {
        let missing = nextValue()
        value = value || missing
    }
}

/// The in-app products, one row each: ID, kind, price and, for a subscription, how often it renews.
struct ProductRows: View {
    let builder: StartGuideReport.ProductBuilder
    @Binding var answer: String
    @State private var rows: [StartGuideChoices.Product] = []

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            ForEach($rows) { $row in
                VStack(alignment: .leading, spacing: 4) {
                    HStack {
                        TextField("商品ID（例 pro_unlock）", text: $row.productID)
                            .textFieldStyle(.roundedBorder).frame(width: 200).accessibilityLabel("商品ID")
                        Picker("種類", selection: $row.type) {
                            Text("種類を選ぶ").tag("")
                            ForEach(builder.types, id: \.value) { Text($0.label).tag($0.value) }
                        }
                        .labelsHidden().frame(width: 220).accessibilityLabel("種類")
                        Button("この商品を消す", systemImage: "minus.circle") { rows.removeAll { $0.id == row.id } }
                            .labelStyle(SquareIconLabel()).buttonStyle(.borderless).help("この商品を消す")
                    }
                    if row.needsID {
                        Text("商品IDを入力するか、この商品を消してください。").foregroundStyle(Color.warning)
                    }
                    HStack {
                        TextField("通貨", text: $row.currency)
                            .textFieldStyle(.roundedBorder).frame(width: 64).accessibilityLabel("通貨（例 JPY）")
                        TextField("金額", text: $row.amount)
                            .textFieldStyle(.roundedBorder).frame(width: 100).accessibilityLabel("金額")
                        if builder.repeating.contains(row.type) {
                            Picker("更新の間隔", selection: $row.period) {
                                Text("間隔を選ぶ").tag("")
                                ForEach(builder.periods, id: \.value) { Text($0.label).tag($0.value) }
                            }
                            .frame(width: 240)
                        }
                    }
                }
                .padding(8)
                .background(RoundedRectangle(cornerRadius: 8).strokeBorder(Color.subtle.opacity(0.3)))
            }
            Button("商品を足す", systemImage: "plus") { rows.append(StartGuideChoices.Product()) }
        }
        .preference(key: ProductNeedsID.self, value: rows.contains(where: \.needsID))
        .onChange(of: answer, initial: true) { _, value in
            // 取消・再読込は親の回答に戻す。入力中は行のIDや未入力の欄を作り直さない。
            if value != StartGuideChoices.encoded(rows, repeating: builder.repeating) {
                rows = StartGuideChoices.products(value)
            }
        }
        .onChange(of: rows) { _, new in
            // 保存済みの行を開いただけで未保存の入力にしない。
            guard new != StartGuideChoices.products(answer) else { return }
            answer = StartGuideChoices.encoded(new, repeating: builder.repeating)
        }
    }
}

/// Common answers to tick, and a field for one that is not listed. What is saved stays the codes, in the order they were chosen.
struct CandidateInput: View {
    let title: String
    let candidates: [StartGuideChoices.Choice]
    let limit: Int?
    let freeEntry: Bool
    @Binding var answer: String
    @State private var typing = false
    @State private var other = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            ChoiceBoxes(title: title, choices: candidates, exclusive: [], limit: limit, answer: $answer)
            if freeEntry {
                Toggle("その他（IDを書く）", isOn: $typing).toggleStyle(.checkbox)
                if typing {
                    TextField("\(title)のID", text: $other, prompt: Text("候補にないもののID"))
                        .textFieldStyle(.roundedBorder).frame(maxWidth: 320).autocorrectionDisabled()
                        .accessibilityLabel("\(title)、候補にないもののID")
                    if let note = StartGuideChoices.typedCandidateNote(other, candidates: candidates) {
                        Text(note).font(.caption).foregroundStyle(Color.warning).fixedSize(horizontal: false, vertical: true)
                    }
                }
            }
        }
        .onAppear {
            other = StartGuideChoices.others(answer, candidates: candidates).joined(separator: ", ")
            typing = !other.isEmpty
        }
        .onChange(of: typing) { _, on in if !on { other = "" } }
        .onChange(of: other) { _, typed in
            let next = StartGuideChoices.withOthers(answer, typed: typed, candidates: candidates)
            if next != StartGuideChoices.chosen(answer).joined(separator: ",") { answer = next }
        }
        .onChange(of: answer) { _, value in
            // 入力を取り消したときなど、外から答えが変わったら欄も合わせる。
            let kept = StartGuideChoices.others(value, candidates: candidates)
            if kept != StartGuideChoices.others(other, candidates: candidates) {
                other = kept.joined(separator: ", ")
                if !kept.isEmpty { typing = true }
            }
        }
    }
}

/// One question's answer field: boxes to tick, product rows, a menu or a text field, chosen from what the engine sent.
struct QuestionInput: View {
    let question: StartGuideReport.Question
    var allowsBlank = true
    @Binding var answer: String

    var body: some View {
        if let boxes = question.boxes {
            ChoiceBoxes(title: question.title, choices: boxes, exclusive: question.exclusive ?? [], answer: $answer)
        } else if let builder = question.builder {
            ProductRows(builder: builder, answer: $answer)
        } else if question.options.isEmpty, let candidates = question.candidates, !candidates.isEmpty {
            CandidateInput(title: question.title,
                           candidates: candidates.map { StartGuideChoices.Choice(value: $0.value, label: $0.label) },
                           limit: question.candidatesLimit, freeEntry: question.freeEntry != false, answer: $answer)
        } else if question.options.isEmpty {
            TextField(question.title, text: $answer, prompt: Text(""))
                .labelsHidden().textFieldStyle(.roundedBorder).accessibilityLabel(question.title)
        } else {
            Picker(question.title, selection: $answer) {
                if allowsBlank { Text("未記入").tag("") }
                ForEach(question.options, id: \.value) { option in
                    Text(option.label + (option.value == question.recommend ? "　おすすめ" : "")).tag(option.value)
                }
            }
            .labelsHidden()
        }
    }
}

/// そのまま選んで大丈夫な項目の印。色だけに頼らず、言葉と図形でも示す。
struct RecommendedMark: View {
    var body: some View {
        Label("おすすめ", systemImage: "checkmark.seal.fill")
            .font(.caption.bold()).foregroundStyle(Color.launchTower)
            .padding(.horizontal, 8).padding(.vertical, 2)
            .background(Color.launchTower.opacity(0.14), in: Capsule())
            .fixedSize()
    }
}

struct QuestionTitle: View {
    let title: String
    let recommended: Bool

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            Text(title).font(.headline)
            if recommended { RecommendedMark() }
        }
        .accessibilityElement(children: .combine)
    }
}

/// 確かめること。間違えると困る項目なので、畳まない。変えられない答えは錠の図形と赤で分ける。
struct CheckLines: View {
    let question: StartGuideReport.Question
    /// 読み取った値をこの画面で変えた。読み取った値についての知らせは、もう当てはまらない。
    var changed = false

    private var permanent: Bool { question.irreversible == true }

    var body: some View {
        if let check = question.check ?? (permanent ? "ストアでアプリを作った後は変えられません。" : nil) {
            Label(check, systemImage: permanent ? "lock.fill" : "exclamationmark.circle.fill")
                .font(.callout.weight(.medium)).foregroundStyle(permanent ? Color.danger : Color.warning)
                .fixedSize(horizontal: false, vertical: true)
                .accessibilityLabel("確かめる：" + check)
        }
        if let notice = question.notice, !changed {
            Label(notice, systemImage: "magnifyingglass").font(.callout).foregroundStyle(Color.warning)
                .fixedSize(horizontal: false, vertical: true)
        }
    }
}

/// 長い説明、値の出どころ、ストアの決まり。見たい人だけが開く。
struct QuestionDetails: View {
    let question: StartGuideReport.Question
    var evidence: [String] = []

    private var ownDefault: Bool { evidence.first?.hasPrefix("Launch Towerの既定") == true }
    private var long: String? { question.brief == nil || question.brief == question.shownHint ? nil : question.shownHint }

    var body: some View {
        let rules = question.rules ?? []
        if long != nil || !evidence.isEmpty || !rules.isEmpty || question.naming?.meaning.isEmpty == false {
            DisclosureGroup("くわしく") {
                VStack(alignment: .leading, spacing: 8) {
                    if let meaning = question.naming?.meaning, !meaning.isEmpty { Text(meaning) }
                    if let long { Text(long) }
                    if !evidence.isEmpty {
                        Text((ownDefault ? "" : "読み取った場所: ") + evidence.joined(separator: "、")).textSelection(.enabled)
                    }
                    if !rules.isEmpty { IdRulesList(rules: rules) }
                }
                .font(.caption).foregroundStyle(Color.subtle)
                .fixedSize(horizontal: false, vertical: true)
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.top, 4)
            }
            .font(.caption)
            .accessibilityLabel(question.title + "のくわしい説明")
        }
    }
}

/// The stores' own rules for an ID or a name, each with its official page. Kept apart from what is only customary.
struct IdRulesList: View {
    let rules: [StartGuideReport.IdRule]

    var body: some View {
        Text("ストアの公式の決まり").bold()
        ForEach(rules) { rule in
            VStack(alignment: .leading, spacing: 2) {
                Text(rule.irreversible ? "\(rule.title)（変えられない）" : rule.title).bold()
                Text(rule.message)
                if let page = URL(string: rule.source_url), page.scheme == "https" {
                    Link("公式ページを開く", destination: page)
                }
            }
        }
    }
}

/// IDの欄。先に命名規則を選ぶと、それに合うIDができる。IDの組み立てはエンジンに任せ、ここでは計算しない。
struct NamingInput: View {
    let question: StartGuideReport.Question
    let naming: StartGuideReport.Naming
    @Binding var answer: String
    let bundle: String?
    let make: (_ rule: String, _ base: String, _ app: String) async -> StartGuideResponse?
    let apply: ([String: String]) -> Void
    /// 前に命名規則から入れた値を、入れる前に戻す。
    let revert: () -> Void
    /// 規則を選んだが、まだIDを作っていない。その間は先へ進めない。
    let waiting: (Bool) -> Void
    @State private var chosen: String?
    @State private var base = ""
    @State private var app = ""
    @State private var made: StartGuideReport.NamedIds?
    @State private var problem: String?
    @State private var working = false

    /// まだ選んでいないときは、今の値に合う規則。値がなければ自分で書く。
    private var selected: String {
        chosen ?? naming.rules.first { $0.answer != nil && $0.answer == answer }?.value ?? "custom"
    }
    private var unmade: Bool { rule?.base != nil && made == nil }
    private var original: String? { naming.rules.first { $0.value == "keep" || $0.value == "same" }?.answer }
    private var rule: StartGuideReport.Naming.Rule? { naming.rules.first { $0.value == selected } }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            // Passing the method itself as the setter crashes the Swift 6.3 compiler.
            Picker("命名規則", selection: Binding(get: { selected }, set: { choose($0) })) {
                ForEach(naming.rules) { Text($0.label + ($0.recommended == true ? "　おすすめ" : "")).tag($0.value) }
            }
            .fixedSize()
            .launchTowerCheckID("guide-naming-\(question.key)")
            if let rule {
                Text(rule.note).font(.callout).fixedSize(horizontal: false, vertical: true)
                if selected == "custom" {
                    TextField(question.title, text: $answer, prompt: Text(""))
                        .labelsHidden().textFieldStyle(.roundedBorder).accessibilityLabel(question.title)
                    if let original, !answer.isEmpty, answer != original { notes(naming.changed_notes ?? []) }
                } else if let word = rule.base {
                    HStack(alignment: .bottom) {
                        field(word.label, example: word.example, text: $base)
                        field("アプリの短い名前（英字）", example: "timer", text: $app)
                        Button("このIDにする") { build(rule.value) }
                            .disabled(working || base.isEmpty || app.isEmpty)
                            .launchTowerCheckID("guide-naming-make-\(question.key)")
                    }
                    if unmade, !answer.isEmpty {
                        Text("今の値　").bold() + Text(answer == "same" ? "Bundle IDと同じ" : answer)
                    }
                } else if answer != "same" {
                    Text(answer).font(.body.weight(.medium)).textSelection(.enabled)
                }
            }
            if let problem { Text(problem).font(.callout).foregroundStyle(Color.danger).fixedSize(horizontal: false, vertical: true) }
            if let made { result(made) }
        }
        .onChange(of: base) { discard() }
        .onChange(of: app) { discard() }
        .onChange(of: unmade) { waiting(unmade) }
        .onDisappear { waiting(false) }
    }

    /// 入力を直したら、前に作ったIDを残さない。
    private func discard() {
        guard made != nil else { return }
        made = nil
        revert()
    }

    private func notes(_ texts: [String]) -> some View {
        ForEach(texts, id: \.self) { note in
            Label(note, systemImage: "exclamationmark.circle.fill").font(.callout).foregroundStyle(Color.warning)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private func field(_ label: String, example: String, text: Binding<String>) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(label).font(.caption)
            TextField(label, text: text, prompt: Text("例　\(example)")).labelsHidden().textFieldStyle(.roundedBorder)
                .accessibilityLabel(label)
        }
    }

    private func result(_ made: StartGuideReport.NamedIds) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            if made.changes.isEmpty { Text("今の値と同じです。").font(.callout) }
            ForEach(made.changes) { change in
                VStack(alignment: .leading, spacing: 2) {
                    Text(change.title).font(.caption).foregroundStyle(Color.subtle)
                    Text(change.before).font(.callout).foregroundStyle(Color.subtle)
                    Label(change.after, systemImage: "arrow.turn.down.right").font(.body.weight(.medium)).textSelection(.enabled)
                }
                .accessibilityElement(children: .ignore)
                .accessibilityLabel("\(change.title)を、\(change.before)から\(change.after)に変えます")
            }
            notes(made.notes)
        }
        .padding(10).frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.launchTower.opacity(0.08), in: RoundedRectangle(cornerRadius: 10))
    }

    /// 規則を選び直したら、前の規則で作った値を戻してから新しい規則にする。
    private func choose(_ value: String) {
        made = nil
        revert()
        problem = nil
        chosen = value
        guard let rule = naming.rules.first(where: { $0.value == value }) else { return }
        base = rule.base?.value ?? ""
        app = rule.app ?? ""
        if let fixed = rule.answer { answer = question.key == "sku" && value == "same" ? bundle ?? fixed : fixed }
    }

    private func build(_ rule: String) {
        made = nil
        revert()
        working = true
        problem = nil
        let (sentBase, sentApp) = (base, app)
        Task {
            defer { working = false }
            let response = await make(rule, base, app)
            guard chosen == rule, base == sentBase, app == sentApp else { return }
            if let ids = response?.id_names {
                made = ids
                apply(ids.answers)
            } else {
                problem = response?.error ?? "IDを作れませんでした。もう一度押してください。"
            }
        }
    }
}

/// 追加した後のこと。待つこと、本人がすること、AIに頼めることを、図形と見出しで分ける。1行ずつ開くと全文を読める。
struct OutlookView: View {
    let outlook: StartGuideReport.Outlook
    let waits: [StartGuideReport.Wait]

    private var known: [StartGuideReport.Wait] { waits.filter { $0.state == "verified" } }
    private var unknown: [StartGuideReport.Wait] { waits.filter { $0.state != "verified" } }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            if !waits.isEmpty {
                card("待つ時間", icon: "hourglass", count: nil, id: "guide-waits") {
                    ForEach(known) { wait in
                        Text(wait.title).bold()
                        Text(wait.message).foregroundStyle(Color.subtle)
                        link(wait.source_url)
                    }
                    if !unknown.isEmpty {
                        Text("日数がまだ分からないもの").bold()
                        ForEach(unknown) { wait in
                            HStack {
                                Text("・" + wait.title)
                                link(wait.source_url)
                            }
                        }
                    }
                }
            }
            section("あなたがすること", icon: "person.fill", lines: outlook.person, id: "guide-person-tasks")
            section("AIに頼めること", icon: "sparkles", lines: outlook.agent, id: "guide-agent-tasks")
            section("知っておくこと", icon: "info.circle", lines: outlook.notes, id: "guide-notes")
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    /// 見出しだけを先に見せ、中身は開いた人だけが読む。
    private func card<Content: View>(_ title: String, icon: String, count: Int?, id: String,
                                     @ViewBuilder content: @escaping () -> Content) -> some View {
        DisclosureGroup {
            VStack(alignment: .leading, spacing: 8) { content() }
                .font(.callout)
                .fixedSize(horizontal: false, vertical: true)
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.top, 8)
        } label: {
            Label(title + (count.map { "（\($0)件）" } ?? ""), systemImage: icon).font(.body.bold()).launchTowerCheckID(id)
        }
        .padding(12)
        .background(Color.launchTower.opacity(0.06), in: RoundedRectangle(cornerRadius: 10))
    }

    @ViewBuilder private func section(_ title: String, icon: String, lines: [StartGuideReport.Outlook.Line], id: String) -> some View {
        if !lines.isEmpty {
            card(title, icon: icon, count: lines.count, id: id) {
                ForEach(Array(lines.enumerated()), id: \.offset) { _, line in
                    if line.text.isEmpty && line.source_url.isEmpty {
                        Text("・" + line.title)
                    } else {
                        DisclosureGroup(line.title) {
                            VStack(alignment: .leading, spacing: 4) {
                                if !line.text.isEmpty { Text(line.text).foregroundStyle(Color.subtle) }
                                link(line.source_url)
                            }
                            .fixedSize(horizontal: false, vertical: true)
                            .frame(maxWidth: .infinity, alignment: .leading).padding(.top, 2)
                        }
                    }
                }
            }
        }
    }

    @ViewBuilder private func link(_ address: String) -> some View {
        if let page = URL(string: address), page.scheme == "https" { Link("公式ページを開く", destination: page).font(.caption) }
    }
}
