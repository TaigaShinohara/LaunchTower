import SwiftUI

/// 初めて起動した人だけに出す、3画面の短い案内。くわしい説明は「使い方をくわしく見る」に任せる。
/// 短いので途中の位置は保存しない。途中で終了したら、次も最初の画面から始める。
@MainActor
struct FirstRunView: View {
    enum Page: Int, CaseIterable { case welcome, account, start }
    enum Destination { case list, add, guide }

    let workspace: URL
    /// 何か操作した。起動時に調べている「アプリがもうあるか」の結果で、読んでいる案内を下げない。
    let touched: () -> Void
    /// 行き先と、開発者アカウントを聞き終えたか。
    let finish: (Destination, Bool) -> Void
    @State private var page = Page.welcome
    @State private var asked = false
    @State private var demo = false
    @State private var addAfterPractice = false
    @AppStorage("practice.common.v1") private var practicePhase: DeliveryPractice = .check
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @AccessibilityFocusState private var headingFocused: Bool
    /// キーボードの焦点は、飛ばすボタンではなく主なボタンから始める。
    @FocusState private var primaryFocused: Bool

    var body: some View {
        VStack(spacing: 16) {
            header
            switch page {
            case .welcome: welcome
            case .account:
                // 戻る・あとで・保存は、入力と保存中の状態を持つこの画面の中に置く。
                DeveloperAccountPane(workspace: workspace, first: true, back: { go(.welcome) },
                                     done: { asked = true; go(.start) })
            case .start: start
            }
        }
        .padding(.horizontal, 36).padding(.vertical, 22)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .task(id: page) { headingFocused = true; primaryFocused = true }
        .sheet(isPresented: $demo, onDismiss: {
            guard addAfterPractice else { return }
            addAfterPractice = false
            finish(.add, asked)
        }) {
            DeliveryPracticePane(addApp: { addAfterPractice = true })
        }
    }

    private func go(_ next: Page) {
        touched()
        page = next
    }

    private var header: some View {
        ZStack {
            HStack(spacing: 8) {
                ForEach(Page.allCases, id: \.self) { item in
                    Capsule().fill(item == page ? Color.launchTower : Color.secondary.opacity(0.35))
                        .frame(width: item == page ? 22 : 8, height: 8)
                }
            }
            .accessibilityElement(children: .ignore)
            .accessibilityLabel("\(Page.allCases.count)ページ中\(page.rawValue + 1)ページ目")
            HStack {
                if page == .start {
                    Button("戻る", systemImage: "chevron.left") { go(.account) }
                        .keyboardShortcut(.leftArrow, modifiers: [])
                }
                Spacer()
                if page != .account {
                    Button(page == .welcome ? "スキップ" : "アプリ一覧へ") { touched(); finish(.list, asked) }
                        .keyboardShortcut(.cancelAction)
                        .launchTowerCheckID("first-run-skip")
                }
            }
            .buttonStyle(.borderless).foregroundStyle(.primary)
        }
        .frame(minHeight: 24)
    }

    private func heading(_ text: String) -> some View {
        Text(text).font(.largeTitle.weight(.semibold)).multilineTextAlignment(.center)
            .fixedSize(horizontal: false, vertical: true)
            .accessibilityAddTraits(.isHeader).accessibilityFocused($headingFocused)
    }

    /// 中身は中央に置き、入りきらない大きさの文字ではスクロールする。
    private func centered<Content: View>(@ViewBuilder _ content: @escaping () -> Content) -> some View {
        GeometryReader { space in
            ScrollView {
                VStack(spacing: 28, content: content)
                    .frame(maxWidth: 680).padding(.vertical, 8)
                    .frame(maxWidth: .infinity, minHeight: space.size.height)
            }
        }
    }

    private var welcome: some View {
        VStack(spacing: 16) {
            centered {
                LaunchScene(flight: Self.rocket, onPad: false, reduceMotion: reduceMotion)
                    .frame(height: 190).accessibilityHidden(true)
                heading("作ったアプリを、ストアへ届けよう")
                ViewThatFits(in: .horizontal) {
                    HStack(alignment: .top, spacing: 14) {
                        step(1, "folder.fill", "フォルダを選ぶ")
                        arrow("arrow.right")
                        step(2, "checklist", "次の作業を進める")
                        arrow("arrow.right")
                        step(3, "person.crop.circle.badge.checkmark", "出すかは自分で決める")
                    }
                    .fixedSize()
                    VStack(spacing: 10) {
                        step(1, "folder.fill", "フォルダを選ぶ")
                        arrow("arrow.down")
                        step(2, "checklist", "次の作業を進める")
                        arrow("arrow.down")
                        step(3, "person.crop.circle.badge.checkmark", "出すかは自分で決める")
                    }
                }
            }
            primary("次へ", "arrow.right", id: "first-run-next") { go(.account) }
        }
    }

    // 説明用の見本。組み上がったロケットで、実際のアプリの状態ではない。
    private static let rocket = Flight(state: "preparing", label: "", headline: "", reason: "",
                                       systems: ["airframe", "payload", "control", "trial"].map {
        Flight.System(id: $0, title: $0, status: "complete", passed: 1, total: 1)
    })

    private func step(_ number: Int, _ icon: String, _ title: String) -> some View {
        VStack(spacing: 10) {
            Image(systemName: icon).font(.largeTitle).foregroundStyle(Color.launchTower).frame(minHeight: 40)
            Text(title).font(.headline)
        }
        .padding(.horizontal, 10)
        .frame(minWidth: 160)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("手順\(number)、\(title)")
    }

    private func arrow(_ name: String) -> some View {
        Image(systemName: name).font(.title3).foregroundStyle(Color.subtle).padding(.top, 10).accessibilityHidden(true)
    }

    private var start: some View {
        VStack(spacing: 16) {
            centered {
                Image(systemName: "folder.fill.badge.plus").font(.system(size: 84, weight: .light))
                    .foregroundStyle(Color.launchTower).accessibilityHidden(true)
                heading("最初のアプリを追加しよう")
                Text("分かる設定は読み取り、足りないことだけ聞きます。")
                    .font(.title3).foregroundStyle(Color.subtle).multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
            }
            primary("アプリを追加…", "plus", id: "first-run-add") { touched(); finish(.add, asked) }
            FittingRow {
                Button(practicePhase.entryTitle) { touched(); demo = true }
                Button("使い方をくわしく見る") { touched(); finish(.guide, asked) }
                    .launchTowerCheckID("first-run-guide")
            }
        }
    }

    private func primary(_ title: String, _ icon: String, id: String, action: @escaping () -> Void) -> some View {
        Button(action: action) { Label(title, systemImage: icon).padding(.horizontal, 16) }
            .buttonStyle(.borderedProminent).tint(.launchTowerFill).controlSize(.large)
            .keyboardShortcut(.defaultAction).focused($primaryFocused).launchTowerCheckID(id)
    }
}
