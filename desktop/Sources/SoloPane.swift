import SwiftUI

/// 次のバージョンを、質問に1つずつ答えて進める。答えが済んだら「続きを進める」で、点検・ビルド・下書き・照合を続けて行う。
/// 審査への提出と公開はここでは行わず、これまでの確認票を開く。
@MainActor
struct SoloPane: View {
    let workspace: URL
    /// アプリ、または進行中のバージョン。
    let opening: String
    let finished: () -> Void
    let approve: (SoloSheet.Approval) -> Void
    @State private var sheet: SoloSheet?
    @State private var answers: [String: SoloAnswer] = [:]
    @State private var index = 0
    @State private var busy = false
    @State private var running = false
    @State private var error: String?
    @State private var control: LaunchTowerCallControl?
    @State private var discard = false
    @Environment(\.dismiss) private var dismiss

    private var questions: [SoloSheet.Question] { sheet?.questions ?? [] }
    private var question: SoloSheet.Question? { questions.indices.contains(index) ? questions[index] : nil }
    private var done: Int { questions.count { (answers[$0.id] ?? SoloAnswer()).complete($0) } }
    private var dirty: Bool { answers != SoloAnswers.opening(questions) }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            header
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    if running { runningView } else if let question { questionView(question) } else if sheet != nil { stateView }
                    else if busy { ProgressView("読み込んでいます") }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.trailing, 12)
            }
            .id(question?.id ?? sheet?.phase)
            .launchTowerCheckID(question.map { "solo-question-\($0.id)" } ?? "solo-state")
            if let error {
                Text(error).foregroundStyle(Color.danger).textSelection(.enabled).launchTowerCheckID("solo-error")
                if DeveloperToolsInstallButton.applies(to: error) { DeveloperToolsInstallButton() }
            }
            footer
        }
        .padding(24)
        .frame(width: 660, height: 580)
        .interactiveDismissDisabled(busy || dirty)
        .tracksUnsavedInput(dirty)
        .confirmationDialog("まだ保存していない答えがあります。", isPresented: $discard, titleVisibility: .visible) {
            Button("保存して閉じる") { save(closing: true) }
            Button("保存せずに閉じる", role: .destructive) { dismiss() }
            Button("続ける", role: .cancel) {}
        }
        .task { call([opening]) }
    }

    private var header: some View {
        HStack(alignment: .firstTextBaseline) {
            Text(sheet.map { $0.release == nil ? "\($0.name) の次のバージョン" : "\($0.name)　\($0.version)（\($0.build)）" } ?? "次のバージョン")
                .font(.title2.bold()).accessibilityAddTraits(.isHeader)
            Spacer()
            if question != nil {
                Text("\(index + 1) / \(questions.count)").font(.callout.monospacedDigit()).foregroundStyle(Color.subtle)
                    .accessibilityLabel("\(questions.count)問のうち\(index + 1)問目")
            }
        }
    }

    // MARK: 質問

    @ViewBuilder private func questionView(_ question: SoloSheet.Question) -> some View {
        let answer = binding(question)
        VStack(alignment: .leading, spacing: 6) {
            Text(question.ask).font(.title3.weight(.semibold)).fixedSize(horizontal: false, vertical: true)
                .launchTowerCheckID("solo-ask")
            if !question.how.isEmpty { Text(question.how).foregroundStyle(Color.subtle).fixedSize(horizontal: false, vertical: true) }
        }
        if question.problem, !question.fix.isEmpty {
            Label(question.fix, systemImage: "wrench.and.screwdriver").foregroundStyle(Color.warning)
        }
        if let page = question.page { Link("開いて確かめる", destination: page) }
        if !question.evidence.isEmpty { EvidenceLines(lines: question.evidence) }
        if question.kind == "choice" || question.kind == "many", let before = question.value, !before.isEmpty {
            Text("前のバージョンの答え: \(question.label(before))").font(.callout).foregroundStyle(Color.subtle)
        }
        if let previous = question.previous {
            Text("前の答え: \(previous.text)")
                .font(.callout).foregroundStyle(Color.subtle)
        }
        if !question.points.isEmpty {
            VStack(alignment: .leading, spacing: 8) {
                ForEach(question.points) { point in
                    Toggle(point.label, isOn: Binding(get: { answer.wrappedValue.points.contains(point.id) },
                                                      set: { if $0 { answer.wrappedValue.points.insert(point.id) }
                                                             else { answer.wrappedValue.points.remove(point.id) } }))
                        .toggleStyle(.checkbox).launchTowerCheckID("solo-point-\(point.id)")
                }
            }
        }
        switch question.kind {
        case "long_text":
            TextEditor(text: answer.value).font(.body).frame(height: 130).accessibilityLabel(question.title)
                .overlay { RoundedRectangle(cornerRadius: 6).strokeBorder(Color.secondary.opacity(0.4)) }
                .launchTowerCheckID("solo-text")
            if let starters = question.starters, !starters.isEmpty {
                VStack(alignment: .leading, spacing: 6) {
                    ForEach(starters, id: \.self) { line in
                        Button { answer.wrappedValue.add(line) } label: { Label(line, systemImage: "plus") }
                            .buttonStyle(.link).launchTowerCheckID("solo-starter-\(starters.firstIndex(of: line) ?? 0)")
                    }
                }
            }
        case "many":
            VStack(alignment: .leading, spacing: 8) {
                ForEach(question.options) { option in
                    Toggle(option.label, isOn: Binding(get: { answer.wrappedValue.picked.contains(option.value) },
                                                       set: { _ in answer.wrappedValue.toggle(option.value) }))
                        .toggleStyle(.checkbox).launchTowerCheckID("solo-many-\(option.value)")
                }
            }
        case "choice":
            VStack(alignment: .leading, spacing: 8) {
                ForEach(question.options) { option in
                    Button { choose(option, question) } label: {
                        HStack(alignment: .firstTextBaseline) {
                            Image(systemName: answer.wrappedValue.value == option.value ? "largecircle.fill.circle" : "circle")
                            Text(option.label).multilineTextAlignment(.leading)
                            Spacer(minLength: 0)
                        }
                        .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    .buttonStyle(.bordered).controlSize(.large)
                    .accessibilityAddTraits(answer.wrappedValue.value == option.value ? .isSelected : [])
                    .launchTowerCheckID("solo-option-\(option.value)")
                }
            }
            if answer.wrappedValue.needsNote(question) {
                TextField("理由", text: answer.note, axis: .vertical).lineLimit(2...5).textFieldStyle(.roundedBorder)
                    .launchTowerCheckID("solo-note")
            }
        default:
            TextField(question.title, text: answer.value).textFieldStyle(.roundedBorder).frame(maxWidth: 320).launchTowerCheckID("solo-text")
        }
    }

    private func binding(_ question: SoloSheet.Question) -> Binding<SoloAnswer> {
        Binding(get: { answers[question.id] ?? SoloAnswer() }, set: { answers[question.id] = $0; error = nil })
    }

    /// 選ぶだけで済む答えは、押したら次の質問へ移る。
    private func choose(_ option: SoloSheet.Option, _ question: SoloSheet.Question) {
        var answer = answers[question.id] ?? SoloAnswer()
        answer.value = option.value
        // 前と同じ判断なら、前の理由を書き直せる形で入れておく。
        if answer.needsNote(question), answer.note.isEmpty, question.previous?.value == option.value { answer.note = question.previous?.note ?? "" }
        answers[question.id] = answer
        error = nil
        if answer.complete(question), !answer.needsNote(question) { advance() }
        else if option.value == "ok", !question.points.isEmpty { error = "上の項目を1つずつ確かめて、印を付けてください。" }
    }

    private func advance() {
        if let next = SoloAnswers.next(after: index, in: questions, answers: answers) { index = next } else { save(closing: false) }
    }

    // MARK: 進み具合

    private var runningView: some View {
        VStack(alignment: .leading, spacing: 12) {
            ProgressView().controlSize(.large).accessibilityLabel("進めています")
            Text("進めています").font(.title3.weight(.semibold))
            Text("ビルドがあると数十分かかることがあります。").foregroundStyle(Color.subtle)
        }
    }

    @ViewBuilder private var stateView: some View {
        if let sheet {
            Text(sheet.headline).font(.title3.weight(.semibold)).launchTowerCheckID("solo-headline")
            ForEach(Array(sheet.problems.enumerated()), id: \.offset) { ProblemRow(problem: $0.element, stopped: true) }
            ForEach(Array(sheet.waiting.enumerated()), id: \.offset) { ProblemRow(problem: $0.element, stopped: false) }
            if sheet.phase == "work", sheet.problems.isEmpty, sheet.waiting.isEmpty, sheet.later > 0 {
                Text("このあと、ビルドと下書きができたら、残り\(sheet.later)問を聞きます。").foregroundStyle(Color.subtle)
            }
        }
    }

    private struct EvidenceLines: View {
        let lines: [String]

        var body: some View {
            if lines.count <= 3 { list } else { DisclosureGroup("読み取った内容（\(lines.count)件）") { list } }
        }

        private var list: some View {
            VStack(alignment: .leading, spacing: 4) {
                ForEach(Array(lines.enumerated()), id: \.offset) { _, line in
                    if let page = URL(string: line), page.scheme == "https" { Link(line, destination: page) } else { Text(line).textSelection(.enabled) }
                }
            }
            .font(.callout).frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    private struct ProblemRow: View {
        let problem: SoloSheet.Problem
        let stopped: Bool

        var body: some View {
            VStack(alignment: .leading, spacing: 4) {
                Label(problem.title, systemImage: stopped ? "exclamationmark.circle.fill" : "clock")
                    .font(.headline).foregroundStyle(stopped ? Color.warning : Color.primary)
                Text(problem.do).fixedSize(horizontal: false, vertical: true)
                DisclosureGroup("理由") {
                    VStack(alignment: .leading, spacing: 4) {
                        Text(problem.why)
                        ForEach(Array((problem.details ?? []).enumerated()), id: \.offset) { Text($0.element) }
                    }
                    .font(.callout).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading)
                }
                .foregroundStyle(Color.subtle)
            }
        }
    }

    // MARK: ボタン

    private var footer: some View {
        HStack {
            if running {
                Button("中止") { control?.cancel() }.help("止めた作業の結果は、次に開いたときに確かめます。")
            } else {
                Button("閉じる", role: .cancel) { if dirty { discard = true } else { dismiss() } }
                    .keyboardShortcut(.cancelAction).disabled(busy).launchTowerCheckID("solo-close")
            }
            Spacer()
            if busy, !running { ProgressView().controlSize(.small).accessibilityLabel("保存しています") }
            if let question, !running {
                if index > 0 { Button("戻る") { index -= 1; error = nil }.disabled(busy) }
                let ready = (answers[question.id] ?? SoloAnswer()).complete(question)
                let last = done == questions.count
                Button(last ? "答えを保存" : "次へ") { advance() }
                    .buttonStyle(.borderedProminent).tint(.launchTowerFill)
                    .keyboardShortcut(.defaultAction).disabled(busy || !ready)
                    .launchTowerCheckID("solo-next")
            } else if let sheet, !running {
                if let approval = sheet.approval {
                    Button("確認票を読む…") { dismiss(); approve(approval) }
                        .buttonStyle(.borderedProminent).tint(.launchTowerFill)
                        .keyboardShortcut(.defaultAction).disabled(busy).launchTowerCheckID("solo-approve")
                } else if sheet.can_run {
                    Button(sheet.phase == "waiting" ? "ストアの状態を確かめる" : "続きを進める") { go() }
                        .buttonStyle(.borderedProminent).tint(.launchTowerFill)
                        .keyboardShortcut(.defaultAction).disabled(busy).launchTowerCheckID("solo-run")
                }
            }
        }
    }

    // MARK: 配信エンジン

    private func save(closing: Bool) {
        guard let sheet, let json = SoloAnswers.json(answers, for: questions) else {
            if closing { dismiss() }
            return
        }
        call([sheet.target, "--answers-json", json], closing: closing)
    }

    private func go() {
        guard let sheet else { return }
        call([sheet.target, "--run", "--to-store"])
    }

    private func call(_ arguments: [String], closing: Bool = false) {
        guard !busy else { return }
        busy = true
        running = arguments.contains("--run")
        error = nil
        let control = LaunchTowerCallControl()
        self.control = control
        let script = Bundle.main.resourceURL?.appendingPathComponent("LaunchTowerTools/delivery/launchtower.py").path ?? ""
        let folder = workspace.path
        let command = ["solo"] + arguments
        Task {
            defer { busy = false; running = false; self.control = nil }
            let data: Data
            do {
                data = try await Task.detached {
                    try LaunchTowerBridge.shared.call(script: script, workspace: folder, arguments: command, control: control)
                }.value
            } catch {
                self.error = LaunchTowerBridge.launchFailureMessage
                return
            }
            guard let decoded = try? JSONDecoder().decode(SoloResponse.self, from: data) else {
                error = LaunchTowerBridge.unknownOutcomeMessage(.unreadable, arguments: command)
                return
            }
            if let message = decoded.error { error = message }
            guard let value = decoded.solo else { return }
            if command.count > 2 { finished() }
            if closing { dismiss(); return }
            sheet = value
            answers = SoloAnswers.opening(value.questions)
            index = 0
        }
    }
}
