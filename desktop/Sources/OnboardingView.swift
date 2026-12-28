import AppKit
import SwiftUI

enum OnboardingDestination: Equatable { case projects, createProject }

@MainActor
struct OnboardingView: View {
    @ObservedObject var store: OnboardingStore
    let onInteraction: () -> Void
    let finish: (OnboardingDestination) -> Void
    @AccessibilityFocusState private var headingFocused: Bool
    @State private var closed = false
    @State private var demo = false
    @State private var addAfterPractice = false
    @AppStorage("practice.common.v1") private var practicePhase: DeliveryPractice = .check

    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var pending: OnboardingFocus?
    private var subtitle: String {
        page == .answer ? (store.state.focus ?? .exploring).response : page.subtitle
    }
    private var page: OnboardingPage { store.state.page }
    private var isLast: Bool { page.addCompletion == .completed }

    var body: some View {
        VStack(spacing: 16) {
            header
            ScrollView {
                VStack(spacing: 22) {
                    if let problem = store.problem { storageNotice(problem) }
                    if page != .concern { artwork.frame(height: 200) }
                    if let step = page.step {
                        Text("ステップ \(step)").font(.headline).foregroundStyle(Color.launchTower)
                            .accessibilityHidden(true)
                    }
                    Text(page.title)
                        .font(.largeTitle.weight(.semibold))
                        .multilineTextAlignment(.center)
                        .fixedSize(horizontal: false, vertical: true)
                        .accessibilityAddTraits(.isHeader)
                        .accessibilityLabel(page.step.map { "ステップ \($0)、\(page.title)" } ?? page.title)
                        .accessibilityFocused($headingFocused)
                        .accessibilitySortPriority(3)
                    if page == .concern { choices } else if !subtitle.isEmpty {
                        Text(subtitle)
                            .font(.title3)
                            .foregroundStyle(Color.subtle)
                            .multilineTextAlignment(.center)
                            .fixedSize(horizontal: false, vertical: true)
                            .accessibilitySortPriority(2)
                    }
                }
                .id(page)
                .frame(maxWidth: 620)
                .frame(maxWidth: .infinity)
                .padding(.vertical, 24)
            }
            .id(page)
            .frame(maxHeight: .infinity)
            footer.frame(minHeight: 48)
            if page.offersPractice {
                FittingRow {
                    Button(practicePhase.entryTitle) {
                        onInteraction()
                        demo = true
                    }
                    .launchTowerCheckID("onboarding-practice")
                    if page == .welcome {
                        Button("使い方を読む", action: readNext)
                            .launchTowerCheckID("onboarding-guide")
                    }
                }
                Text("保存した回答は一覧から再開できます。この案内ではストアに何も送りません。審査への提出には、あなたの承認が必要です。")
                    .font(.callout).foregroundStyle(Color.subtle)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
            } else if !isLast && page != .practice {
                Button("案内を省いて、アプリを追加…", action: addApp)
            }
        }
        .padding(.horizontal, 36)
        .padding(.vertical, 22)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .task(id: page) {
            store.visit()
            headingFocused = true
        }
        .sheet(isPresented: $demo, onDismiss: {
            guard addAfterPractice else { return }
            addAfterPractice = false
            addApp()
        }) {
            DeliveryPracticePane(addApp: { addAfterPractice = true })
        }
        .onDisappear { pending = nil; store.leave() }
    }

    private func storageNotice(_ problem: String) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            WorkNotice(text: problem)
            FittingRow {
                Button("進み具合を読み直す") { onInteraction(); store.reload() }
                if store.loadFailed {
                    Button("進み具合のファイルをFinderで表示") {
                        onInteraction()
                        NSWorkspace.shared.activateFileViewerSelecting([store.file])
                    }
                }
            }
            if store.loadFailed {
                Text("読み直しても直らないときは、選択されたファイルだけを削除すると、案内の進み具合を最初から記録し直せます。同じフォルダのほかのファイルは、アプリのデータなので消さないでください。")
                    .font(.callout).foregroundStyle(Color.subtle)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    private var choices: some View {
        VStack(spacing: 12) {
            ForEach(OnboardingFocus.allCases, id: \.self) { choice in
                Button {
                    onInteraction()
                    guard pending != choice else { return }
                    NSHapticFeedbackManager.defaultPerformer.perform(.levelChange, performanceTime: .now)
                    withAnimation(reduceMotion ? nil : .easeOut(duration: 0.16)) { pending = choice }
                } label: {
                    HStack {
                        Image(systemName: (pending ?? store.state.focus) == choice ? "checkmark.circle.fill" : "circle")
                            .foregroundStyle(Color.launchTower)
                        Text(choice.choice)
                        Spacer()
                        if pending == choice { Text("ありがとう！").font(.headline) }
                    }
                    .font(.title3)
                    .padding(12)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.bordered)
                .disabled(store.problem != nil)
                .accessibilityAddTraits((pending ?? store.state.focus) == choice ? .isSelected : [])
            }
        }
        .frame(maxWidth: 500)
    }

    private var header: some View {
        HStack {
            Button("戻る", systemImage: "chevron.left") {
                onInteraction()
                pending = nil
                if store.problem != nil || !store.back() { store.browse(forward: false) }
            }
                .buttonStyle(.borderless)
                .foregroundStyle(.primary)
                .keyboardShortcut(.leftArrow, modifiers: [])
                .disabled(store.state.index == 0)
                .opacity(store.state.index == 0 ? 0 : 1)
                .accessibilityHidden(store.state.index == 0)
            Spacer()
            HStack(spacing: 8) {
                Text(store.state.progressText)
                    .font(.callout.monospacedDigit())
                    .foregroundStyle(Color.subtle)
                    .padding(.trailing, 4)
                ForEach(Array(store.state.dots), id: \.self) { index in
                    let size: CGFloat = abs(index - store.state.index) > 1 ? 5 : 7
                    Capsule()
                        .fill(index == store.state.index ? Color.primary : Color.secondary.opacity(0.35))
                        .frame(width: index == store.state.index ? 18 : size, height: size)
                        .transition(.opacity)
                }
            }
            .animation(reduceMotion ? nil : .easeInOut(duration: 0.22), value: store.state.index)
            .accessibilityElement(children: .ignore)
            .accessibilityLabel(store.state.progressSpokenText)
            Spacer()
            Button(store.problem == nil ? "スキップ" : "保存せず閉じる") {
                onInteraction()
                if store.problem != nil || store.finish(.skipped) { close(.projects) }
            }
            .buttonStyle(.borderless)
            .foregroundStyle(.primary)
            .keyboardShortcut(.cancelAction)
        }
        .accessibilitySortPriority(-1)
    }

    @ViewBuilder private var artwork: some View {
        if page == .practice {
            Button { practice() } label: { OnboardingArtwork(page: page, focus: store.state.focus) }
                .buttonStyle(.plain)
                .accessibilityLabel("次の作業「配信の設定」を開く")
                .accessibilityHint("押すと、作業画面の見本が開きます。")
        } else {
            OnboardingArtwork(page: page, focus: store.state.focus).accessibilitySortPriority(1)
        }
    }

    @ViewBuilder private var footer: some View {
        if page == .concern {
            if store.problem != nil {
                // 選択は保存できないので記録しない。選ばずに先を読める。
                Button("選ばずに次へ") { onInteraction(); pending = nil; store.browse(forward: true) }
                    .keyboardShortcut(.defaultAction).buttonStyle(.borderedProminent).tint(.launchTowerFill)
            } else {
                Button("この選択で次へ") {
                    onInteraction()
                    if let choice = pending ?? store.state.focus, store.choose(choice) { pending = nil }
                }.keyboardShortcut(.defaultAction).buttonStyle(.borderedProminent).tint(.launchTowerFill)
                    .disabled(pending == nil && store.state.focus == nil)
            }
        } else if page == .practice {
            Button("あとで試す") {
                onInteraction()
                if store.finish(.deferred) { close(.projects) }
            }
            .buttonStyle(.borderless)
            .foregroundStyle(.primary)
            .disabled(store.problem != nil)
        } else if page == .welcome || isLast {
            Button(action: addApp) {
                Label("自分のアプリを追加…", systemImage: "plus")
                    .padding(.horizontal, 16)
            }
            .buttonStyle(.borderedProminent).tint(.launchTowerFill)
            .controlSize(.large)
            .keyboardShortcut(.defaultAction)
            .launchTowerCheckID("onboarding-add")
        } else {
            Button(action: readNext) {
                Label("次へ", systemImage: "arrow.right").padding(.horizontal, 16)
            }
            .buttonStyle(.borderedProminent).tint(.launchTowerFill)
            .controlSize(.large)
            .keyboardShortcut(.defaultAction)
        }
    }

    private func addApp() {
        onInteraction()
        // 保存できないときは、完了の記録だけ見送って追加へ進む。
        guard !closed, store.problem != nil || store.finish(page.addCompletion) else { return }
        NSHapticFeedbackManager.defaultPerformer.perform(.levelChange, performanceTime: .now)
        close(.createProject)
    }

    /// 保存できるときは進み具合を記録して進む。保存できないときは、記録せず画面の中だけで進む（案内を読めなくしない）。
    private func readNext() {
        onInteraction()
        if (store.problem == nil && store.advance(from: page)) || store.browse(forward: true) {
            NSHapticFeedbackManager.defaultPerformer.perform(.alignment, performanceTime: .now)
        }
    }

    private func practice() {
        onInteraction()
        if store.problem == nil, store.practice() {
            NSHapticFeedbackManager.defaultPerformer.perform(.levelChange, performanceTime: .now)
            _ = store.advance(from: .practice)
        } else {
            // 保存できないときは、試した記録を残さずに見本だけ開く。
            store.browse(forward: true)
        }
    }

    private func close(_ destination: OnboardingDestination) {
        guard !closed else { return }
        pending = nil
        closed = true
        finish(destination)
    }
}

private struct OnboardingArtwork: View {
    let page: OnboardingPage
    let focus: OnboardingFocus?
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var lifted = false
    // 文字の大きさの設定に合わせて、絵記号も同じ割合で変える。
    @ScaledMetric(relativeTo: .largeTitle) private var symbolSize: CGFloat = 48

    // 説明用の見本。実案件の確認結果には一切触れない。
    private var illustration: Flight {
        let parts = ["airframe", "payload", "control", "trial"]
        let ready = page == .review ? 1 : page == .start ? 0 : 4
        return Flight(state: page == .launch ? "launched" : "preparing", label: "", headline: "", reason: "",
                      systems: parts.enumerated().map { index, name in
            Flight.System(id: name, title: name, status: index < ready ? "complete" : "pending",
                          passed: index < ready ? 1 : 0, total: 1)
        })
    }

    var body: some View {
        Group {
            switch page {
            case .welcome, .start, .launch:
                LaunchScene(flight: illustration, onPad: page == .launch && !lifted && !reduceMotion, reduceMotion: reduceMotion)
                    .onAppear {
                        if page == .launch && !reduceMotion {
                            withAnimation(.easeOut(duration: 0.7)) { lifted = true }
                        }
                    }
            case .concern:
                EmptyView()
            case .answer:
                switch focus {
                case .starting: symbol("arrow.right.circle", label: "次にすること")
                case .checks: symbol("checklist", label: "残っている確認")
                default: symbol("map", label: "公開までの道のり")
                }
            case .control:
                HStack(spacing: 36) {
                    symbol("gearshape.2", label: "自動で点検")
                    Image(systemName: "arrow.right")
                    symbol("person.crop.circle.badge.checkmark", label: "あなたが承認")
                }
            case .continuation:
                mockCard {
                    Label("次にすること", systemImage: "bookmark.fill").font(.headline)
                    Label("掲載文を確認する", systemImage: "doc.text").font(.title2)
                }
            case .review:
                HStack(spacing: 24) {
                    LaunchScene(flight: illustration, onPad: false, reduceMotion: reduceMotion)
                    VStack(alignment: .leading, spacing: 14) {
                        Label("ビルドは確認済み", systemImage: "checkmark.circle.fill")
                        Label("掲載画像は未確認", systemImage: "circle.dashed")
                    }.font(.headline)
                }
            case .folder:
                symbol("folder.badge.plus", label: "アプリのフォルダ")
            case .settings:
                mockCard {
                    Text("推奨設定の例").font(.headline)
                    Label("アプリ名　星空ノート", systemImage: "app")
                    Label("出典　Info.plist", systemImage: "doc.text")
                }
            case .stores:
                mockCard {
                    Label("App Store（iPhone・iPad）", systemImage: "iphone")
                    Label("Google Play（Android）", systemImage: "candybarphone")
                    Label("Mac App Store", systemImage: "laptopcomputer")
                }
            case .practice:
                mockCard {
                    Text("配信の工程").font(.callout).foregroundStyle(Color.subtle)
                    HStack {
                        Label(DeliveryStep.scope.title, systemImage: "arrow.right.circle.fill")
                            .font(.title2.weight(.medium))
                        Spacer()
                        Image(systemName: "arrow.right")
                    }
                }
            case .practiceResult:
                mockCard {
                    Label(DeliveryStep.scope.title, systemImage: "slider.horizontal.3").font(.headline)
                    Label("バージョン", systemImage: "pencil")
                    RoundedRectangle(cornerRadius: 6).fill(Color.secondary.opacity(0.12)).frame(height: 24)
                    Text("配信するバージョンの入力欄").font(.callout).foregroundStyle(Color.subtle)
                }
            }
        }
        .frame(maxWidth: 440, maxHeight: .infinity)
        .frame(maxWidth: .infinity)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(description)
    }

    private func symbol(_ name: String, label: String) -> some View {
        VStack(spacing: 12) {
            Image(systemName: name).font(.system(size: symbolSize, weight: .light))
            Text(label).font(.callout)
        }
    }
    private func mockCard<Content: View>(@ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: 14, content: content)
            .padding(24)
            .frame(maxWidth: .infinity, alignment: .leading)
            .readingGlass()
    }
    private var description: String {
        switch page {
        case .welcome: "発射台に立つロケットの見本。"
        case .concern: ""
        case .answer: "管制室の案内。"
        case .control: "自動で点検し、あなたが承認します。"
        case .continuation: "次にすることの例、掲載文を確認する。"
        case .review: "点検の例。ビルドは確認済み、掲載画像は未確認。"
        case .folder: "アプリのフォルダ。"
        case .settings: "設定例。Info.plistから読み取ったアプリ名、星空ノート。"
        case .launch: "公開を確認したときの打ち上げの見本。"
        case .stores: "対応する発射場。App Store、Google Play、Mac App Store。"
        case .start: "発射台に立てるアプリの見本。"
        case .practice: "次の作業として配信の設定を開くカード。"
        case .practiceResult: "配信設定の入力欄が開いた見本。実際のアプリはこのあと追加します。"
        }
    }
}
