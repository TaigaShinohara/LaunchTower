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
                ForEach(question.options, id: \.value) { option in Text(option.label).tag(option.value) }
            }
            .labelsHidden()
        }
    }
}

/// The stores' rules for an ID or a name, right under its field. When a rule makes the answer permanent, a red line
/// says so first: these are the answers that cannot be taken back once the app exists in the store.
struct IdRulesBox: View {
    let rules: [StartGuideReport.IdRule]
    let permanent: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            if permanent {
                Label("ストアでアプリを作った後は変えられません。", systemImage: "exclamationmark.triangle.fill")
                    .font(.callout.weight(.medium))
                    .foregroundStyle(Color.danger)
            }
            // 書き方の細かい決まりと出典は、要る人だけが開く。
            DisclosureGroup("決まりと公式ページ") {
                VStack(alignment: .leading, spacing: 8) {
                    ForEach(rules) { rule in
                        VStack(alignment: .leading, spacing: 2) {
                            Text(rule.irreversible ? "\(rule.title)（変えられない）" : rule.title).font(.caption.bold())
                            Text(rule.message).font(.caption).foregroundStyle(Color.subtle).fixedSize(horizontal: false, vertical: true)
                            if let page = URL(string: rule.source_url), page.scheme == "https" {
                                Link("公式ページを開く", destination: page).font(.caption)
                            }
                        }
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.top, 4)
            }
            .font(.callout)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .contain)
    }
}
