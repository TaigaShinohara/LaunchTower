import AppKit
import SwiftUI

struct ReleaseHandoff: Decodable, Sendable {
    var default_phase: String?
    var phases: [String: [HandoffStep]]
    let pending_audits: [String]
    var flight: [String: Flight]?
    /// 古い配信エンジンの出力にはない。
    var journey: [String: Journey]?
}

struct HandoffStep: Decodable, Identifiable, Sendable {
    var id: String { "\(code)/\(device ?? "")" }
    let code: String
    let title: String
    let owner: String
    let state: String
    let reason: String
    let resume_when: String
    let device: String?
    let impact: String?
    let category: String?
    let command: [String]?
    /// 監査の出力そのもの（英語）。`reason` がその日本語の要約のときだけ入る。
    let output: String?

    var ownerLabel: String {
        ["ai": "AI", "operator": "あなたかAIアシスタント", "tester": "テスター", "owner": "あなた", "store": "ストア"][owner] ?? ""
    }

    var stateLabel: String {
        ["ready": "着手可", "blocked": "要対応", "waiting": "確認待ち", "complete": "完了"][state] ?? state
    }
}

struct ReleaseReadbacks: Decodable, Sendable {
    var history: [Observation]

    struct Observation: Decodable, Identifiable, Sendable {
        let id: Int
        let kind: String
        let release_id: String?
        let subject: String
        let source: String
        let outcome: String
        let observed_at: String
        let state: String?
        let message: String?
        let version: String?
        let build: String?
        let versionCode: String?

        var title: String {
            switch kind {
            case "device": "端末 · \(subject)"
            case "running_app": "起動中アプリ · \(subject)"
            case "test_store": "ストア · テスト配信"
            default: "ストア · 本番配信"
            }
        }
    }
}

struct ReleaseApprovalPacket: Decodable, Sendable {
    let action: String?
    let baseline_at: String?
    let changes: [Change]
    let sections: [Section]
    let review_summary: ReviewSummary?
    let play_console_ready: Bool?
    let screen: ScreenApproval?

    struct ScreenApproval: Decodable, Sendable {
        let next, hold: String
        let confirmation, publication_confirmation, owner_notice: String?

        var valid: Bool {
            guard ["upload", "draft", "build_selection", "approval", "submission", "received"].contains(next) else { return false }
            guard let confirmation else {
                return publication_confirmation == nil && (next != "approval" || !hold.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
            }
            return next == "approval" && hold.isEmpty && ReleaseApprovalPacket.validConfirmation(confirmation)
                && publication_confirmation != confirmation
                && (publication_confirmation.map(ReleaseApprovalPacket.validConfirmation) ?? true)
        }
    }

    /// 配信エンジンが返す照合値の形式。内容の再照合と本人認証は実行直前にエンジンが行う。
    static func validConfirmation(_ value: String) -> Bool {
        value.utf8.count == 64 && value.utf8.allSatisfy { (48...57).contains($0) || (97...102).contains($0) }
    }

    /// 根拠などが0件の場合も区分そのものは必要。重複した区分は画面で区別できない。
    var hasReviewContent: Bool {
        let ids = Set(sections.map(\.id))
        guard ids.count == sections.count, ids.contains("checks"), ids.contains("evidence"),
              sections.allSatisfy({ !$0.title.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }),
              screen?.valid != false else { return false }
        let populated = Set(sections.filter { section in
            !section.rows.isEmpty && section.rows.allSatisfy { row in
                !row.label.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty &&
                !row.value.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            }
        }.map(\.id))
        return ["release", "artifact", "listing", "images", "store"].allSatisfy(populated.contains)
    }

    /// 確認票の読み直しでは、操作の種類と画面手順の有無も再確認する。
    func matches(action expected: String, screenActive: Bool, automatic: Bool?) -> Bool {
        guard hasReviewContent, action == expected, (screen != nil) == (screenActive && expected == "submit") else {
            return false
        }
        guard let screen, screen.confirmation != nil else { return true }
        return automatic == (screen.publication_confirmation != nil)
    }

    struct ReviewSummary: Decodable, Sendable {
        let rows: [Section.Row]
        let effect: String
        let source: String?
        let changes: [Change]
    }

    init(baseline_at: String? = nil, changes: [Change], sections: [Section]) {
        self.action = nil
        self.review_summary = nil
        self.play_console_ready = nil
        self.screen = nil
        self.baseline_at = baseline_at
        self.changes = changes
        self.sections = sections
    }

    /// 送信の確認で返る応答（`submit`・`publish`）から作る。変更がない応答には `changes` がない。
    init?(confirmation data: Data) {
        struct Parts: Decodable {
            let sections: [Section]
            let changes: [Change]?
        }
        guard let parts = try? JSONDecoder().decode(Parts.self, from: data), !parts.sections.isEmpty else { return nil }
        self.init(changes: parts.changes ?? [], sections: parts.sections)
    }

    struct Change: Decodable, Identifiable, Sendable {
        let id: String
        let title: String
        let labels: [String]
        let values: [ValueChange]?

        struct ValueChange: Decodable, Identifiable, Sendable {
            var id: String { label }
            let label: String
            let before: [String]
            let after: [String]
        }
    }

    struct Section: Decodable, Identifiable, Sendable {
        let id: String
        let title: String
        let rows: [Row]

        struct Row: Decodable, Sendable {
            let label: String
            let value: String
        }
    }
}

struct WorkCard<Content: View>: View {
    let title: String
    @ViewBuilder var content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(title).font(.headline).accessibilityAddTraits(.isHeader)
            content
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(15)
        .readingGlass()
    }
}

struct ResumePane: View {
    let steps: [HandoffStep]
    let history: [ReleaseReadbacks.Observation]
    /// 先頭の作業が「次にすること」に出ているときは、見出しと理由を繰り返さない。
    let firstShownAbove: Bool
    /// 現在地パネルから移動してきた作業。`request` が変わるたびにフォーカスを移す。
    var focus: String? = nil
    var request = 0
    let run: ([String]) -> Void
    @State private var showRemaining = false
    @FocusState private var focused: String?
    @AccessibilityFocusState private var spoken: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            if let first = steps.first {
                row(first, summarized: firstShownAbove)
                if steps.count > 1 {
                    DisclosureGroup("残りの作業 \(steps.count - 1)件", isExpanded: $showRemaining) {
                        ForEach(steps.dropFirst()) { remaining in
                            row(remaining).padding(.top, 6)
                        }
                    }
                }
            }
            if !history.isEmpty {
                DisclosureGroup("ストアや端末を確認した履歴") {
                    ForEach(history) { observation in
                        VStack(alignment: .leading, spacing: 4) {
                            Text(observation.title).font(.headline)
                            if let state = observation.state { Text(state) }
                            if let message = observation.message { Text(message) }
                            if let build = observation.build ?? observation.versionCode {
                                Text([observation.version, "ビルド \(build)"].compactMap { $0 }.joined(separator: " · "))
                            }
                            Text("\(observation.source) · \(displayTime(observation.observed_at))")
                                .font(.caption).foregroundStyle(Color.subtle)
                        }
                        .padding(.vertical, 4)
                    }
                }
            }
        }
        // 移動先が畳まれていれば開き、行が現れてからフォーカスを移す。
        .task(id: request) {
            guard request > 0, let step = steps.first(where: { $0.id == focus }) else { return }
            if step.id != steps.first?.id { showRemaining = true }
            try? await Task.sleep(for: .milliseconds(100))
            focused = step.id
            spoken = step.id
        }
    }

    private func row(_ step: HandoffStep, summarized: Bool = false) -> some View {
        let here = request > 0 && step.id == focus
        return task(step, summarized: summarized)
            .padding(here ? 8 : 0)
            .background(here ? Color.accentColor.opacity(0.15) : Color.clear, in: RoundedRectangle(cornerRadius: 6))
            .focusable(here)
            .focused($focused, equals: step.id)
            .accessibilityFocused($spoken, equals: step.id)
            .id(Self.anchor(step.id))
            .launchTowerCheckID(Self.anchor(step.id))
    }

    static func anchor(_ id: String) -> String { "resume-step-\(id)" }

    private func task(_ step: HandoffStep, summarized: Bool = false) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            if !summarized {
                Text([step.title, step.device].compactMap { $0 }.joined(separator: " · ")).font(.headline)
            }
            Text([step.stateLabel, step.ownerLabel].filter { !$0.isEmpty }.joined(separator: " · "))
                .font(.callout).foregroundStyle(Color.subtle)
            if !summarized {
                Text(SimpleStatus.plainReason(code: step.code, text: step.reason))
            }
            // 「次にすること」に重ねないのは題と要約、操作だけ。原文はこの行でしか読めない。
            if let output = step.output, !output.isEmpty {
                DisclosureGroup("点検の出力（英語の原文）") {
                    Text(output).font(.caption.monospaced()).textSelection(.enabled)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
                .font(.callout)
                .launchTowerCheckID(Self.anchor(step.id) + "-output")
            }
            if step.state != "complete" {
                if let impact = step.impact { Text(impact).font(.callout) }
                if !summarized { Text(SimpleStatus.plainTask(code: step.code, text: step.resume_when)).foregroundStyle(Color.subtle) }
                // 先頭の作業が「次にすること」に出ているときは、同じボタンを繰り返さない。
                if !summarized, let command = step.command,
                   let label = DeliveryCommandText.runLabel(command, category: step.category) {
                    Button(label) { run(command) }
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

struct ReviewSummaryView: View {
    let summary: ReleaseApprovalPacket.ReviewSummary

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            ForEach(summary.rows, id: \.label) { row in
                HStack(alignment: .firstTextBaseline, spacing: 20) {
                    Text(row.label).foregroundStyle(Color.subtle).fixedSize()
                    Spacer(minLength: 0)
                    Text(row.value).multilineTextAlignment(.trailing)
                }
            }
            Divider()
            if let source = summary.source {
                Text("\(source)との違い").font(.headline)
                if summary.changes.isEmpty { Text("手元の確認票に変更はありません。") }
                ApprovalPacketBody(packet: ReleaseApprovalPacket(changes: summary.changes, sections: [])).changes
            } else {
                Text("比較できる前回の承認はありません。").foregroundStyle(Color.subtle)
            }
            Divider()
            Text(SimpleStatus.plainEffect(summary.effect)).fontWeight(.medium)
        }
        .textSelection(.enabled)
        .launchTowerCheckID("simple-review-summary")
    }
}

struct ApprovalPacketBody: View {
    let packet: ReleaseApprovalPacket
    /// 承認の前に、前回の承認から変わった所を出すときの見出し。
    var changesTitle: String?
    var expanded = false

    var body: some View {
        if let baseline = packet.baseline_at {
            Text("比べる相手: \(displayTime(baseline)) に保存した内容").foregroundStyle(Color.subtle)
                .launchTowerCheckID("packet-baseline-saved")
            if packet.changes.isEmpty { Text("保存した内容から変更はありません") } else { changes }
        } else if let changesTitle, !packet.changes.isEmpty {
            Text(changesTitle).font(.headline)
            changes
        }
        ForEach(packet.sections) { section in
            if expanded || section.id == "release" {
                Text(section.title).font(.headline)
                rows(section)
            } else {
                DisclosureGroup(section.title) { rows(section).padding(.top, 8) }
            }
        }
    }

    var changes: some View {
        ForEach(packet.changes) { change in
            DisclosureGroup {
                ForEach(change.values ?? []) { value in
                    VStack(alignment: .leading, spacing: 4) {
                        Text(value.label).font(.headline)
                        Text("変更前: \(value.before.isEmpty ? "未設定" : value.before.joined(separator: "\n"))")
                        Text("変更後: \(value.after.isEmpty ? "未設定" : value.after.joined(separator: "\n"))")
                    }
                    .textSelection(.enabled)
                    .padding(.vertical, 4)
                }
            } label: {
                LabeledContent(change.title, value: change.labels.joined(separator: "、"))
            }
            .launchTowerCheckID("packet-change-\(change.id)")
        }
    }

    private func rows(_ section: ReleaseApprovalPacket.Section) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            ForEach(section.rows.indices, id: \.self) { index in
                let row = section.rows[index]
                VStack(alignment: .leading, spacing: 3) {
                    Text(row.label).font(.callout).foregroundStyle(Color.subtle)
                    Text(row.value).textSelection(.enabled)
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

private func displayTime(_ date: String) -> String {
    (try? Date.ISO8601FormatStyle(includingFractionalSeconds: true).parse(date))
        .map { $0.formatted(date: .abbreviated, time: .shortened) } ?? date
}

extension View {
    @ViewBuilder func launchTowerCheckID(_ id: String) -> some View {
        #if LAUNCHTOWER_UI_CHECK
        accessibilityIdentifier(id)
            .background { DeliveryCheckAnchor(id: id).allowsHitTesting(false) }
        #else
        accessibilityIdentifier(id)
        #endif
    }
}

#if LAUNCHTOWER_UI_CHECK
@MainActor
struct DeliveryCheckAnchor: NSViewRepresentable {
    private struct Entry { weak var view: Anchor? }
    private static var entries: [Entry] = []

    /// いま画面に出ている目印だけを返す。表示が移動・使い回しされても取り違えない。
    static var views: [String: NSView] {
        entries.removeAll { $0.view == nil }
        return entries.compactMap(\.view).filter { $0.window != nil }.reduce(into: [:]) { $0[$1.key] = $1 }
    }

    private final class Anchor: NSView {
        var key = ""
    }

    let id: String

    func makeNSView(context: Context) -> NSView {
        let view = Anchor()
        view.key = id
        Self.entries.append(Entry(view: view))
        return view
    }

    func updateNSView(_ nsView: NSView, context: Context) { (nsView as? Anchor)?.key = id }
}
#endif
