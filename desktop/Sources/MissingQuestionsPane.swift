import SwiftUI

struct MissingQuestionsReport: Decodable, Sendable {
    let app: String
    let missing: [StartGuideReport.Question]
    let next: String
    let added: [String]?
    let editable: [StartGuideReport.Question]?
    let preview: Preview?
    struct Preview: Decodable, Sendable {
        let changes: [String]
        let impacts: [String]
        let confirmation: String
    }
}

struct MissingQuestionsResponse: Decodable, Sendable {
    let start_missing: MissingQuestionsReport?
    let error: String?
}

/// 未回答の追加と、影響するバージョンを確認したうえでの共通申告の訂正を分ける。
@MainActor
struct MissingQuestionsPane: View {
    let workspace: URL
    let app: String
    let finished: () -> Void
    @State private var report: MissingQuestionsReport?
    @State private var answers: [String: String] = [:]
    @State private var busy = false
    @State private var error: String?
    /// 保存の後に出す一文。何も足されなかったときは「保存しました」と言わない。
    @State private var saved: String?
    @State private var discard = false
    @State private var correcting = false
    @State private var preview: MissingQuestionsReport.Preview?
    @Environment(\.dismiss) private var dismiss
    /// 訂正で最後の印を外しても、空欄の送信はせず、保存した値には戻せるようにする。
    @State private var productNeedsID = false
    @State private var formRevision = 0
    private var dirty: Bool { productNeedsID || (correcting ? !answers.isEmpty : !given().isEmpty) }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("アプリ共通の回答 · \(app)").font(.title2.bold()).accessibilityAddTraits(.isHeader)
            Picker("編集する項目", selection: $correcting) {
                Text("あとで答える質問").tag(false)
                Text("保存した申告の訂正").tag(true)
            }.pickerStyle(.segmented).disabled(report == nil || busy || dirty)
                .onChange(of: correcting) { _, _ in
                    answers = [:]
                    saved = nil
                    error = nil
                }
            Text(correcting ? "ここで直せるのは申告だけです。テスター・連絡先・掲載文の書き手・ポリシーの置き場所は、決めた後はこの画面で変えられません。訂正は表示されたストアに共通です。バージョンごとに保存した回答は維持します。今回だけの変更は「最初の質問の回答を編集」から行います。" :
                  "回答した項目だけを追加します。保存済みの値は変わりません。テスター・連絡先・掲載文の書き手・ポリシーの置き場所は、決めた後はこの画面で変えられません。URL・メールアドレス・鍵は入力しません。")
                .font(.callout).foregroundStyle(Color.subtle)
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    if let preview {
                        Text("訂正する申告").font(.headline)
                        ForEach(preview.changes, id: \.self) { Text($0) }
                        Text("変更が及ぶバージョンと再確認").font(.headline)
                        // 見出しだけにしない。
                        if preview.impacts.isEmpty { Text("変更が及ぶバージョンはありません。") }
                        ForEach(preview.impacts, id: \.self) { Text($0) }
                        Text("ストアへの送信はありません。")
                    } else if let report {
                        let questions = correcting ? report.editable ?? [] : report.missing
                        if questions.isEmpty {
                            Text(correcting ? "保存済みの申告はありません。" : "答えていない質問はありません。").font(.callout)
                        }
                        ForEach(questions) { question in
                            VStack(alignment: .leading, spacing: 4) {
                                QuestionTitle(title: question.title, recommended: false)
                                Text(question.brief ?? question.shownHint).font(.callout).foregroundStyle(Color.subtle)
                                QuestionInput(question: question, answer: binding(question))
                                CheckLines(question: question)
                                QuestionDetails(question: question)
                            }
                            Divider()
                        }
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(12)
            }
            .id(formRevision)
            .onPreferenceChange(ProductNeedsID.self) { [missing = $productNeedsID] in missing.wrappedValue = $0 }
            .disabled(busy)
            if let saved { Text(saved).font(.callout) }
            if let error {
                Text(error).foregroundStyle(Color.danger).accessibilityLabel(error)
                if DeveloperToolsInstallButton.applies(to: error) { DeveloperToolsInstallButton() }
            }
            HStack {
                if busy { ProgressView().controlSize(.small).accessibilityLabel("処理中") }
                if dirty { Text("編集中・未保存").font(.caption) }
                Spacer()
                FittingRow {
                    Button("閉じる", role: .cancel) { if dirty { discard = true } else { dismiss() } }
                        .keyboardShortcut(.cancelAction).disabled(busy)
                    if preview != nil {
                        Button("入力に戻る") { preview = nil }.disabled(busy)
                    } else if dirty {
                        Button("入力を取り消す") { answers = [:]; formRevision += 1; error = nil }.disabled(busy)
                    }
                    Button(correcting ? (preview == nil ? "影響するバージョンを確認" : "共通申告を訂正") : "保存") { save() }
                        .buttonStyle(.borderedProminent).tint(.launchTowerFill)
                        // Return で進むのは、足すだけの「保存」に限る。訂正は影響を見てから押す。
                        .keyboardShortcut(correcting ? nil : .defaultAction)
                        .disabled(busy || given().isEmpty || productNeedsID)
                }
            }
        }
        .padding(22)
        .frame(width: 660, height: 540)
        .interactiveDismissDisabled(busy || dirty)
        .tracksUnsavedInput(dirty)
        .confirmationDialog("保存していない入力を破棄しますか？", isPresented: $discard) {
            Button("破棄して閉じる", role: .destructive) { dismiss() }
            Button("入力に戻る", role: .cancel) {}
        }
        .task { run([]) }
    }

    private func binding(_ question: StartGuideReport.Question) -> Binding<String> {
        let original = correcting ? question.defaultValue ?? "" : ""
        return Binding(get: { answers[question.key] ?? original },
                       set: { answers[question.key] = $0 == original ? nil : $0; saved = nil })
    }

    private func given() -> [String: String] {
        answers.filter { !$0.value.trimmingCharacters(in: .whitespaces).isEmpty }
    }

    private func save() {
        guard let data = try? JSONEncoder().encode(given()) else { return }
        var args = ["--answers-json", String(decoding: data, as: UTF8.self)]
        if correcting { args.append("--review-declarations") }
        if let preview { args += ["--confirm-declarations", preview.confirmation] }
        run(args)
    }

    private func run(_ arguments: [String]) {
        guard !busy else { return }
        busy = true
        error = nil
        saved = nil
        let sent = given()
        let wasCorrecting = correcting
        let script = Bundle.main.resourceURL?
            .appendingPathComponent("LaunchTowerTools/delivery/launchtower.py").path ?? ""
        let folder = workspace.path
        let app = app
        Task {
            defer { busy = false }
            let command = ["start", "--app", app, "--missing"] + arguments
            let data: Data
            do {
                data = try await Task.detached { try Self.call(script, folder, command) }.value
            } catch {
                self.error = LaunchTowerBridge.launchFailureMessage
                return
            }
            do {
                let decoded = try JSONDecoder().decode(MissingQuestionsResponse.self, from: data)
                if let message = decoded.error {
                    error = message
                    return
                }
                guard let value = decoded.start_missing else {
                    error = "質問を読み込めませんでした。"
                    return
                }
                report = value
                preview = value.preview
                if !arguments.isEmpty && preview == nil {
                    answers = [:]
                    saved = StartGuideRules.savedNote(added: value.added, sent: sent, correcting: wasCorrecting)
                    // 何も足されなかったときは、一覧を読み直さない。
                    if wasCorrecting || value.added?.isEmpty == false { finished() }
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
