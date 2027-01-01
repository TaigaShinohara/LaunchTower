import AppKit
import SwiftUI

@MainActor
final class ReleaseStore: ObservableObject {
    @Published private(set) var progress = ReleaseProgress()
    @Published private(set) var error: String?
    @Published private(set) var archiveIssue: [String] = []
    @Published private(set) var canContinue = true
    private let stateURL: URL

    init(stateURL: URL) {
        self.stateURL = stateURL
        do {
            progress = try .load(from: stateURL)
        } catch {
            self.error = "保存した進捗を読み込めませんでした。最初から試すには訓練をリセットしてください。"
            canContinue = false
        }
    }

    func confirm(_ step: ReleaseStep) {
        var updated = progress
        if updated.confirm(step) { save(updated) }
    }

    func chooseArchive() {
        let panel = NSOpenPanel()
        panel.title = "配布用アーカイブを選ぶ"
        panel.message = "Xcodeで作成した .xcarchive を選んでください。"
        panel.prompt = "点検する"
        panel.canChooseDirectories = true
        panel.canChooseFiles = true
        panel.treatsFilePackagesAsDirectories = false

        panel.begin { [weak self] response in
            if response == .OK, let url = panel.url {
                self?.readArchive(url)
            }
        }
    }

    private func readArchive(_ url: URL) {
        do {
            let identity = try BuildIdentity.readArchive(at: url)
            checkArchive(identity, name: url.lastPathComponent)
        } catch {
            archiveIssue = ["アーカイブ内のアプリ情報を読み取れませんでした。Xcodeで作成した .xcarchive を選び直してください。"]
        }
    }

    func checkSampleArchive() {
        checkArchive(progress.expectedArchive, name: "訓練用のアーカイブ情報")
    }

    func requestChanges(newBuild: Bool) {
        var updated = progress
        updated.requestChanges(newBuild: newBuild)
        save(updated)
    }

    func reset() {
        archiveIssue = []
        save(ReleaseProgress())
    }

    private func checkArchive(_ identity: BuildIdentity, name: String) {
        archiveIssue = identity.differences(from: progress.expectedArchive)
        var updated = progress
        if updated.confirmArchive(identity, name: name) { save(updated) }
    }

    private func save(_ updated: ReleaseProgress) {
        do {
            try updated.save(to: stateURL)
            progress = updated
            canContinue = true
            error = nil
        } catch {
            self.error = "進捗を保存できませんでした。空き容量やフォルダへのアクセスを確認して、もう一度お試しください。"
        }
    }
}

@main
struct LaunchTowerApp: App {
    @Environment(\.openWindow) private var openWindow
    @NSApplicationDelegateAdaptor(DeliveryApplicationDelegate.self) private var applicationDelegate
    @StateObject private var sample = ReleaseStore(stateURL: Self.sampleFile())
    @StateObject private var delivery = DeliveryStore(url: Self.workspaceFile())
    @StateObject private var onboarding = OnboardingStore(
        url: Self.workspaceFile().deletingLastPathComponent().appendingPathComponent("onboarding-state.json")
    )

    init() {
        // 改名前のバンドル ID の設定から、並べ替えと進行表示を1回だけ引き継ぐ（画面が設定を読む前に済ませる）。
        LegacyPreferences.carryOver()
        ReleaseMonitor.shared.start(Self.workspaceFile().deletingLastPathComponent())
        ReleaseNotice.install()
    }

    var body: some Scene {
        WindowGroup("Launch Tower", id: "main") {
            LaunchTowerEntry(delivery: delivery, sample: sample, onboarding: onboarding,
                           workspace: Self.workspaceFile().deletingLastPathComponent())
                .frame(minWidth: 820, minHeight: 580)
                .tint(.launchTower)
                .toggleStyle(LaunchTowerCheckbox())
                .onAppear {
                    applicationDelegate.store = delivery
                    ReleaseMonitor.shared.reopen = { [openWindow] in openWindow(id: "main") }
                }
        }
        .defaultSize(width: 980, height: 690)
        .commands {
            CommandGroup(replacing: .appInfo) {
                Button("Launch Tower について") {
                    openWindow(id: "about")
                }
                Button("プライバシーポリシー") {
                    if let url = URL(string: "https://github.com/TaigaShinohara/LaunchTower/blob/main/docs/desktop-privacy.md") {
                        NSWorkspace.shared.open(url)
                    }
                }
            }
            // ヘルプブックは同梱していない。使い方と見返し方は「Launch Tower について」にある。
            CommandGroup(replacing: .help) {
                Button("Launch Tower について") {
                    openWindow(id: "about")
                }
            }
        }
        Window("Launch Tower について", id: "about") {
            AboutView()
        }
        .defaultSize(width: 720, height: 660)
    }

    /// 保存先の決め方は WorkspaceLocation にある（エンジンの delivery/workspace_location.py と同じ規則）。
    private static func workspaceFile() -> URL { WorkspaceLocation.workspaceFile() }

    private static func sampleFile() -> URL { WorkspaceLocation.sampleFile() }
}

@MainActor
final class DeliveryApplicationDelegate: NSObject, NSApplicationDelegate {
    weak var store: DeliveryStore?

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        // 確認は1つだけ出す。保存できていない変更があれば、そちらを先に確かめる。
        guard let store, store.saveProblem != nil else { return confirmUnsavedInput() }
        let alert = NSAlert()
        alert.messageText = "保存できていない変更があります"
        // 確認は1つのまま、開いている画面の入力が消えることと、実行中の作業が続くことも、ここで伝える。
        let work = LaunchTowerBridge.shared.runningWork()
        alert.informativeText = Self.saveProblemNotice(unsavedInput: UnsavedInput.exists, working: work.count > 0,
                                                       writesToStore: work.writesToStore)
        alert.addButton(withTitle: "作業に戻る")
        alert.addButton(withTitle: "控えを保存して終了")
        guard alert.runModal() == .alertSecondButtonReturn, store.preservePendingAndReload() else {
            return .terminateCancel
        }
        return .terminateNow
    }

    /// 追加や質問の画面に、保存していない入力があるときに確かめる。終了すると、その入力は消える。
    /// 実行中の作業もあるときは、同じ確認の中で伝える（確認は1つだけ）。
    private func confirmUnsavedInput() -> NSApplication.TerminateReply {
        guard UnsavedInput.exists else { return confirmRunningWork() }
        let work = LaunchTowerBridge.shared.runningWork()
        let alert = NSAlert()
        alert.messageText = "保存していない入力があります"
        alert.informativeText = Self.unsavedInputNotice
            + (work.count > 0 ? Self.runningWorkNotice(writesToStore: work.writesToStore) : "")
        alert.addButton(withTitle: "入力に戻る")
        alert.addButton(withTitle: "破棄して終了")
        return alert.runModal() == .alertSecondButtonReturn ? .terminateNow : .terminateCancel
    }

    /// 保存できていない変更があるときの確認の文。入力中の画面と実行中の作業があれば、同じ確認の中で伝える。
    static func saveProblemNotice(unsavedInput: Bool, working: Bool, writesToStore: Bool) -> String {
        "終了する場合は、未保存の内容を別ファイルに保管します。保管できない場合は作業に戻ります。"
            + (unsavedInput ? "\n\n終了すると、開いている画面に入力した内容は消えます。" : "")
            + (working ? "\n\n" + runningWorkNotice(writesToStore: writesToStore) : "")
    }

    static let unsavedInputNotice = "終了すると、開いている画面に入力した内容は消えます。保存してから終了するには、入力に戻ってください。"

    /// 実行中の作業（ビルド・点検・ストアへの送信など）があるときだけ確かめる。終了しても作業は止まらないので、
    /// 止めたつもりの操作が画面なしで進むことを、終了の前に伝える。
    private func confirmRunningWork() -> NSApplication.TerminateReply {
        let work = LaunchTowerBridge.shared.runningWork()
        guard work.count > 0 else { return .terminateNow }
        let alert = NSAlert()
        alert.messageText = "実行中の作業があります"
        alert.informativeText = Self.runningWorkNotice(writesToStore: work.writesToStore)
        alert.addButton(withTitle: "作業に戻る")
        alert.addButton(withTitle: "終了する")
        return alert.runModal() == .alertSecondButtonReturn ? .terminateNow : .terminateCancel
    }

    static func runningWorkNotice(writesToStore: Bool) -> String {
        "終了しても、いまの作業は最後まで続きます。"
            + (writesToStore ? "ストアへ送っている途中なら、送信も最後まで進みます。" : "")
            + "次に開いたとき、一覧で結果を確かめてください。"
    }
}

private struct LaunchTowerEntry: View {
    @ObservedObject var delivery: DeliveryStore
    @ObservedObject var sample: ReleaseStore
    @ObservedObject var onboarding: OnboardingStore
    @ObservedObject private var monitor = ReleaseMonitor.shared
    @State private var showingSample = false
    @State private var showingOnboarding = false
    @State private var startNewProject = false
    @State private var showingShared = true
    @State private var startAdding = false
    /// 初めて起動した人への短い案内。「使い方」とは別で、手動では開かない。
    @State private var showingFirstRun: Bool
    /// この起動で、開発者アカウントを聞き終えたか。
    @State private var accountAsked = false
    /// Mac専用の一覧から開いた案内か。閉じたら、開いた元の一覧へ戻す。
    @State private var guideFromMac = false
    /// 短い案内をまだ操作していない。操作したら、アプリが見つかっても案内を下げない。
    @State private var firstRunUntouched = true
    let workspace: URL

    init(delivery: DeliveryStore, sample: ReleaseStore, onboarding: OnboardingStore, workspace: URL) {
        self.workspace = workspace
        self.delivery = delivery
        self.sample = sample
        self.onboarding = onboarding
        let automatic = onboarding.automaticallyPresents(
            hasProjects: !delivery.workspace.projects.isEmpty, workspaceHealthy: delivery.loadProblem == nil
        )
        _showingFirstRun = State(initialValue: automatic)
    }

    var body: some View {
        Group {
            if showingFirstRun {
                FirstRunView(workspace: workspace, touched: { firstRunUntouched = false }) { destination, asked in
                    // 記録できなくても閉じる。「使い方」は読んでいないので、省いたものとして残す。
                    _ = onboarding.finish(.skipped)
                    accountAsked = asked
                    showingFirstRun = false
                    startAdding = destination == .add
                    if destination == .guide {
                        openGuide(at: .welcome)
                        // 使い方の入口は、いま見た画面とほとんど同じなので飛ばす。
                        if !onboarding.advance(from: .welcome) { onboarding.browse(forward: true) }
                    }
                }
                .task { await lowerFirstRunIfAppsExist() }
            } else if showingOnboarding {
                OnboardingView(store: onboarding) { destination in
                    showingOnboarding = false
                    if guideFromMac {
                        // Mac専用の一覧から開いた案内は、そこへ戻す。追加も Mac専用の手順で始める（見本と同じ「配信の設定」に続く）。
                        guideFromMac = false
                        startNewProject = destination == .createProject
                    } else {
                        startAdding = destination == .createProject
                        showingShared = true
                    }
                }
            } else if showingSample {
                VStack(spacing: 0) {
                    HStack {
                        Button("アプリ一覧に戻る", systemImage: "chevron.left") { showingSample = false }
                        Spacer()
                        Label("訓練モード", systemImage: "testtube.2")
                            .foregroundStyle(Color.subtle)
                    }
                    .padding(12)
                    Divider()
                    ReleaseWindow(store: sample)
                }
            } else if showingShared {
                SharedDeliveryView(workspace: workspace, delivery: delivery, startAdding: $startAdding, accountAsked: $accountAsked,
                                   openMac: { id in delivery.select(id); showingShared = false },
                                   newMacProject: { delivery.select(nil); startNewProject = true; showingShared = false },
                                   openOnboarding: { openGuide(at: .welcome) },
                                   openSample: { showingSample = true })
                    .environment(\.focusChoice, onboarding.state.focus?.rawValue)
                    .environment(\.folderHint, onboarding.state.focus?.folderHint)
            } else {
                WorkspaceShell(store: delivery, openSample: { showingSample = true },
                               openOnboarding: { openGuide(at: .welcome) },
                               practiceOnboarding: { openGuide(at: .practice) },
                               onboardingFocus: onboarding.state.focus,
                               hasPracticed: onboarding.state.hasPracticed,
                               startNewProject: $startNewProject)
                    .toolbar {
                        if delivery.workspace.lastProject == nil { Button("アプリ一覧に戻る") { showingShared = true } }
                    }
                    .onChange(of: delivery.workspace.lastProject) { old, new in
                        if old != nil && new == nil && !startNewProject { showingShared = true }
                    }
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background { AppBackdrop() }
        .onChange(of: monitor.destination, initial: true) { _, id in
            // Mac専用の入力画面を取り外さない。通知の対象は一覧へ戻った時に開く。
            guard id != nil, !UnsavedInput.exists else { return }
            showingSample = false
            showingFirstRun = false
            showingOnboarding = false
            guideFromMac = false
            showingShared = true
        }
        .onReceive(NotificationCenter.default.publisher(for: NSApplication.didBecomeActiveNotification)) { _ in
            Task { await monitor.wake() }
        }
        .onReceive(NSWorkspace.shared.notificationCenter.publisher(for: NSWorkspace.didWakeNotification)) { _ in
            Task { await monitor.wake() }
        }
    }

    private func openGuide(at page: OnboardingPage) {
        startNewProject = false
        guideFromMac = !showingShared
        // 進み具合を保存・読込できないときも、入口のページから読めるようにする（記録はしない）。
        if !onboarding.restart(at: page) { onboarding.browse(to: page) }
        showingOnboarding = true
    }

    /// 共通の台帳にアプリが1件以上あれば、短い案内を下げる（待っている作業を案内で覆わない）。
    /// 台帳のファイルがない保存先では、配信エンジンを起動しない（初めての人の案内の裏で何も動かさない）。
    /// アプリの有無だけを調べ、版ごとの点検を含む一覧は本画面で1回だけ読む。
    private func lowerFirstRunIfAppsExist() async {
        guard firstRunUntouched, showingFirstRun,
              FileManager.default.fileExists(atPath: workspace.appendingPathComponent("delivery.sqlite3").path) else { return }
        let script = Bundle.main.resourceURL?.appendingPathComponent("LaunchTowerTools/delivery/launchtower.py").path ?? ""
        let folder = workspace.path
        let listed = await Task.detached { () -> Bool in
            guard let data = try? LaunchTowerBridge.shared.call(script: script, workspace: folder,
                                                               arguments: ["list", "--has-releases"]) else { return false }
            return OnboardingStore.listHasApps(data)
        }.value
        guard !Task.isCancelled, showingFirstRun, firstRunUntouched, listed else { return }
        // 次の起動で案内を一瞬出さないよう、省いたものとして記録する。保存できなくても、今回は下げる。
        _ = onboarding.finish(.skipped)
        showingFirstRun = false
        showingShared = true
    }
}

private struct ReleaseWindow: View {
    @ObservedObject var store: ReleaseStore
    @State private var showReset = false
    @State private var showChanges = false

    var body: some View {
        HStack(spacing: 0) {
            sidebar
                .frame(width: 236)
                .glassPanel()
            Divider()
            ScrollView {
                VStack(alignment: .leading, spacing: 24) {
                    if let error = store.error {
                        notice("進捗を確認してください", messages: [error])
                    }
                    if let step = store.progress.next {
                        stepContent(step)
                    } else {
                        header("訓練飛行を完了", subtitle: "アプリの追加から公開の確認までの流れを試しました。実際のストアへの送信や公開はありません。")
                        facts
                    }
                }
                .frame(maxWidth: 680, alignment: .leading)
                .padding(.horizontal, 36)
                .padding(.vertical, 32)
                .frame(maxWidth: .infinity, alignment: .leading)
            }
        }
        .alert("訓練を最初からやり直しますか？", isPresented: $showReset) {
            Button("キャンセル", role: .cancel) {}
            Button("リセット", role: .destructive) { store.reset() }
        } message: {
            Text("訓練の進み具合を消去します。")
        }
        .confirmationDialog("どの内容を修正しますか？", isPresented: $showChanges, titleVisibility: .visible) {
            Button("掲載情報を修正") { store.requestChanges(newBuild: false) }
            Button("ビルドを差し替え") { store.requestChanges(newBuild: true) }
            Button("キャンセル", role: .cancel) {}
        }
    }

    private var sidebar: some View {
        VStack(alignment: .leading, spacing: 20) {
            HStack(spacing: 10) {
                Image(nsImage: NSApplication.shared.applicationIconImage)
                    .resizable()
                    .scaledToFit()
                    .frame(width: 36, height: 36)
                    .accessibilityHidden(true)
                VStack(alignment: .leading, spacing: 2) {
                    Text("Launch Tower").font(.title3.weight(.semibold))
                    Text("Mac App Store").font(.caption).foregroundStyle(Color.subtle)
                }
            }

            VStack(alignment: .leading, spacing: 7) {
                ProgressView(value: Double(store.progress.completed.count), total: Double(ReleaseStep.allCases.count))
                    .accessibilityLabel("配信の進捗")
                    .accessibilityValue("\(store.progress.completed.count) / \(ReleaseStep.allCases.count) 完了")
            }
            .accessibilityElement(children: .combine)

            VStack(alignment: .leading, spacing: 4) {
                ForEach(ReleaseStep.allCases) { step in
                    stepRow(step)
                }
            }
            Spacer(minLength: 8)
            Button("訓練をリセット", systemImage: "arrow.counterclockwise") { showReset = true }
                .buttonStyle(.borderless)
                .foregroundStyle(Color.subtle)
                .disabled(store.progress == ReleaseProgress() && store.canContinue)
        }
        .padding(19)
        .frame(maxHeight: .infinity)
    }

    private func stepRow(_ step: ReleaseStep) -> some View {
        let completed = store.progress.completed.contains(step)
        let active = store.progress.next == step
        return HStack(spacing: 9) {
            Image(systemName: completed ? "checkmark.circle.fill" : step.symbol)
                .frame(width: 18)
                .foregroundStyle(completed || active ? Color.launchTower : Color.subtle)
                .accessibilityHidden(true)
            Text(step.title)
                .font(.callout.weight(active ? .semibold : .regular))
            Spacer(minLength: 0)
            if active {
                Image(systemName: "chevron.right").font(.caption2).foregroundStyle(Color.subtle)
                    .accessibilityHidden(true)
            }
        }
        .padding(.horizontal, 8)
        .padding(.vertical, 9)
        .background(active ? Color.launchTower.opacity(0.12) : Color.clear, in: RoundedRectangle(cornerRadius: 7))
        .accessibilityLabel(step.title + (completed ? "、完了" : active ? "、次の作業" : "、未完了"))
    }

    private func stepContent(_ step: ReleaseStep) -> some View {
        VStack(alignment: .leading, spacing: 22) {
            header(step.instruction, subtitle: step == .archive
                ? "Xcodeの .xcarchive と訓練用の識別情報を点検します。"
                : "")

            if step == .scope || step == .archive {
                facts
            }

            VStack(alignment: .leading, spacing: 8) {
                Label("完了の目安", systemImage: "checklist")
                    .font(.headline)
                    .accessibilityAddTraits(.isHeader)
                Text(step.completion)
                    .foregroundStyle(Color.subtle)
                    .fixedSize(horizontal: false, vertical: true)
                if step == .archive {
                    Text("試作で点検するのは識別情報だけです。署名・Sandbox・実機での動作はまだ点検していません。")
                        .font(.callout)
                        .foregroundStyle(Color.subtle)
                }
            }

            if step == .archive, !store.archiveIssue.isEmpty {
                notice("アーカイブを確認できません", messages: store.archiveIssue)
            }

            HStack(spacing: 12) {
                if step == .archive {
                    Button("アーカイブを選ぶ…", systemImage: "folder") { store.chooseArchive() }
                        .buttonStyle(.borderedProminent).tint(.launchTowerFill)
                    Button("訓練用データで点検") { store.checkSampleArchive() }
                } else {
                    Button(step == .publication ? "訓練の公開を確認" : "確認して次へ") { store.confirm(step) }
                        .buttonStyle(.borderedProminent).tint(.launchTowerFill)
                    if step == .publication {
                        Button("差し戻しを試す…") { showChanges = true }
                    }
                }
            }
            .controlSize(.large)
            .disabled(!store.canContinue)

            links(step)
        }
    }

    private func header(_ title: String, subtitle: String) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(title)
                .font(.largeTitle.weight(.semibold))
                .accessibilityAddTraits(.isHeader)
                .fixedSize(horizontal: false, vertical: true)
            if !subtitle.isEmpty {
                Text(subtitle)
                    .foregroundStyle(Color.subtle)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    private var facts: some View {
        VStack(alignment: .leading, spacing: 11) {
            Text("Sample Notes").font(.headline)
            LabeledContent("Bundle ID", value: store.progress.expectedArchive.bundleID)
            LabeledContent("バージョン", value: "\(store.progress.expectedArchive.version) ・ ビルド \(store.progress.expectedArchive.build)")
            LabeledContent("配信", value: "日本 ・ 初回 ・ ログインと課金なし")
            if let archive = store.progress.archiveName {
                LabeledContent("点検した情報", value: archive)
            }
        }
        .font(.callout)
        .padding(18)
        .frame(maxWidth: .infinity, alignment: .leading)
        .readingGlass()
    }

    private func notice(_ title: String, messages: [String]) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Label(title, systemImage: "exclamationmark.triangle").font(.headline)
            ForEach(messages, id: \.self) { Text($0).textSelection(.enabled) }
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.orange.opacity(0.12), in: RoundedRectangle(cornerRadius: 9))
    }

    private func links(_ step: ReleaseStep) -> some View {
        HStack(spacing: 16) {
            if let path = step.referencePath,
               let url = URL(string: "https://github.com/TaigaShinohara/LaunchTower/blob/main/" + path) {
                Link(destination: url) { Label("Launch Towerの資料", systemImage: "book") }
            }
            if let url = step.officialLink {
                Link(destination: url) {
                    Label(step == .account ? "App Store Connectを開く" : "Appleの手順", systemImage: "arrow.up.right.square")
                }
            }
        }
        .font(.callout)
    }
}
