import AppKit
import SwiftUI

/// シンプル表示。アプリを乗せた発射台、いまの状態の短い言葉、次の操作を1つだけ出す。
/// 何を出すかは `SimpleStatus` が決める。操作の中身（実行とシート）は呼び出し側が `action` で渡す。
struct SimpleStatusView<Action: View>: View {
    let display: SimpleStatus.Display
    /// アプリ名（別名があれば別名）。
    let name: String
    /// 配信先・版・ビルド。別のバージョンと取り違えないよう、いつも上に出す。
    let scope: String
    let icon: NSImage?
    /// 仮アイコンの色を決める種。
    let seed: String
    /// 発射台の状況。読み取れないときは nil で、アイコンだけを出す。
    var flight: Flight? = nil
    /// 練習で画像を見比べる間は、絵の場所を比較用に空ける。未確認の数は常に出す。
    var compactFlight = false
    var partNames: [String: String] = [:]
    /// 公開を確認したバージョンの、打ち上げの場面。
    var launch: Launch? = nil
    /// 前に見たときから変わったこと。
    var change: String? = nil
    var beforePublish: Int? = nil
    /// 閉じてよいかの1文。
    var rest: String? = nil
    let cancelling: Bool
    /// 実行中の作業を止める。止められる作業がないときは nil。
    let cancel: (() -> Void)?
    /// アプリ一覧の列を出す。もう出ているときは nil。
    let back: (() -> Void)?
    let openDetails: () -> Void
    @ViewBuilder var action: Action
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    struct Launch {
        let key: String
        let workspace: URL
        let replay: Int
    }

    private struct Badge {
        let symbol: String
        let color: Color
        let label: String
    }

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                if let back {
                    Button("アプリ一覧", systemImage: "chevron.left", action: back)
                        .launchTowerCheckID("simple-back")
                }
                HStack(spacing: 10) {
                    if flight != nil {
                        SimpleAppIcon(icon: icon, name: name, seed: seed, compact: true).frame(width: 32, height: 32)
                    }
                    VStack(alignment: flight == nil ? .center : .leading, spacing: 2) {
                        Text(name).font(.headline)
                        Text(scope).font(.callout).foregroundStyle(Color.subtle)
                    }
                    .multilineTextAlignment(flight == nil ? .center : .leading)
                }
                .frame(maxWidth: .infinity)
                .accessibilityElement(children: .combine)
                Button("詳細", action: openDetails)
                    .help("点検結果と記録、ほかの操作を表示")
                    .launchTowerCheckID("simple-details")
            }
            .buttonStyle(.borderless)
            .tint(.primary)
            .padding(.horizontal, 16)
            .padding(.vertical, 8)

            GeometryReader { space in
                ScrollView {
                    statusContent(height: space.size.height)
                        .padding(.vertical, 16)
                        .frame(maxWidth: .infinity, minHeight: space.size.height)
                }
                .id(seed)
            }
        }
    }

    /// 発射台の絵の倍率。低い窓では絵を小さくし、題名と次の操作をスクロールなしで見せる。
    private func sceneScale(_ height: CGFloat) -> CGFloat {
        if launch != nil { return min(1.7, max(0.8, (height - 270) / 200)) }
        let extra: CGFloat = (display.quote == nil ? 0 : 60) + (display.attention == nil ? 0 : 24)
            + CGFloat(display.list.count) * 42 + (display.kind == .waiting ? 70 : 0)
        return min(1.3, max(0.55, (height - 330 - extra) / 200))
    }

    private func statusContent(height: CGFloat) -> some View {
        VStack(spacing: 12) {
            if let flight, let launch {
                LaunchMoment(flight: flight, key: launch.key, workspace: launch.workspace, icon: icon,
                             scale: sceneScale(height), replay: launch.replay)
                    .id(launch.key)
                    .launchTowerCheckID("simple-launch")
            } else if let flight {
                if !compactFlight { pad(flight, scale: sceneScale(height)) }
                FlightParts(flight: flight, names: partNames).launchTowerCheckID("simple-parts")
                if let change {
                    Label("前に見たときから：" + change, systemImage: "clock.arrow.circlepath")
                        .font(.callout).foregroundStyle(Color.launchTower)
                        .multilineTextAlignment(.center)
                        .launchTowerCheckID("simple-change")
                }
            } else {
                emblem
            }
            if let beforePublish, beforePublish > 0 {
                Label("審査通過・公開前の点検\(beforePublish)件", systemImage: "checklist")
                    .font(.callout.weight(.medium))
                    .launchTowerCheckID("simple-before-publish")
            }
            if let turn = SimpleStatus.turnWord(display) {
                Label(turn, systemImage: turnSymbol).font(.callout.weight(.medium)).foregroundStyle(turnColor)
                    .padding(.top, 8)
                    .launchTowerCheckID("simple-turn")
            }
            Text(display.title).font(.largeTitle.bold()).multilineTextAlignment(.center)
                .accessibilityAddTraits(.isHeader)
                .launchTowerCheckID("simple-title")
            if let attention = display.attention {
                Label {
                    Text(attention)
                } icon: {
                    Image(systemName: "exclamationmark.circle.fill")
                }
                .foregroundStyle(Color.warning)
                .multilineTextAlignment(.center)
                .textSelection(.enabled)
                .launchTowerCheckID("simple-attention")
            }
            if let detail = display.detail {
                // 旅立ちの場面では、アプリの名前を主語にする。
                Text(launch == nil ? detail : name + "の" + detail).foregroundStyle(Color.subtle).multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
            }
            if let quote = display.quote {
                // コピーされる文面の1行目。画面の言葉と区別するため、ガラスの面に乗せる。
                Text(quote).font(.callout)
                    .fixedSize(horizontal: false, vertical: true)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.horizontal, 20)
                    .padding(.vertical, 14)
                    .readingGlass(radius: 16)
                    .accessibilityLabel("頼む文面: \(quote)")
                    .launchTowerCheckID("simple-quote")
            }
            if !display.list.isEmpty {
                // ストアでまとめてする作業。印は、現在地の「これから」と同じ点線の丸。
                VStack(spacing: 0) {
                    ForEach(Array(display.list.enumerated()), id: \.offset) { index, item in
                        if index > 0 { Divider() }
                        HStack(spacing: 12) {
                            Image(systemName: "circle.dotted").foregroundStyle(Color.subtle).accessibilityHidden(true)
                            Text(item)
                            Spacer(minLength: 0)
                        }
                        .frame(minHeight: 42)
                    }
                }
                .padding(.horizontal, 20)
                .padding(.vertical, 6)
                .readingGlass(radius: 16)
                .launchTowerCheckID("simple-store-list")
            }
            if let publicationNote = display.publicationNote {
                Label(publicationNote, systemImage: "info.circle")
                    .font(.callout).multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
                    .launchTowerCheckID("simple-publication-note")
            }
            controls.padding(.top, 8)
            if let note = display.note {
                Text(note).font(.callout).foregroundStyle(Color.subtle).multilineTextAlignment(.center)
                    .launchTowerCheckID("simple-note")
            }
            if let rest {
                Text(rest).font(.callout).foregroundStyle(Color.subtle).multilineTextAlignment(.center)
                    .launchTowerCheckID("simple-rest")
            }
        }
        .frame(maxWidth: 520)
        .padding(.horizontal, 32)
        .animation(reduceMotion ? nil : .easeOut(duration: 0.25), value: change)
    }

    private var turnSymbol: String {
        switch display.kind {
        case .working: "gearshape.fill"
        case .waiting: "clock.fill"
        case .turn, .done: "person.fill"
        }
    }

    private var turnColor: Color {
        switch display.kind {
        case .waiting: ReleaseTone.waiting.color
        case .turn: display.attention == nil ? .primary : .warning
        case .working, .done: .launchTower
        }
    }

    /// アプリを乗せた発射台。状態が変わっても絵の大きさと位置は変えず、部品の塗りと右下の印だけを変える。
    private func pad(_ flight: Flight, scale: CGFloat) -> some View {
        LaunchScene(flight: flight, onPad: false, reduceMotion: reduceMotion, crew: icon)
            .scaleEffect(scale)
            .frame(width: 150 * scale, height: 200 * scale)
            .accessibilityHidden(true)
            .overlay(alignment: .bottomTrailing) {
                if display.kind == .working {
                    WorkingRing().frame(width: 30, height: 30)
                        .background { Circle().fill(Color(nsColor: .windowBackgroundColor)).padding(-3) }
                        .offset(x: 9, y: 9)
                        .transition(.opacity)
                }
            }
            .animation(reduceMotion ? nil : .easeOut(duration: 0.25), value: display.kind)
    }

    /// アイコンと、状態の印。作業中は輪、待ち・要対応・完了は右下の小さな印。
    /// 状態が変わってもアイコンの大きさと位置は変えず、印だけを入れ替える。
    private var emblem: some View {
        ZStack {
            if display.kind == .working {
                WorkingRing().transition(.opacity)
            }
            SimpleAppIcon(icon: icon, name: name, seed: seed)
                .frame(width: 96, height: 96)
                .overlay(alignment: .bottomTrailing) {
                    if let badge {
                        Image(systemName: badge.symbol)
                            .font(.largeTitle)
                            .foregroundStyle(badge.color)
                            // 印の抜きの部分とアイコンの間を、窓の色で埋める。
                            .background { Circle().fill(Color(nsColor: .windowBackgroundColor)).padding(-2) }
                            .offset(x: 9, y: 9)
                            .transition(.opacity)
                            .accessibilityLabel(badge.label)
                    }
                }
        }
        .frame(width: 132, height: 132)
        .animation(reduceMotion ? nil : .easeOut(duration: 0.25), value: display.kind)
    }

    /// 色は一覧の状況の色に合わせる（青＝ストア待ち、橙＝要対応、緑＝完了）。色だけに頼らず、記号と題名の言葉を添える。
    private var badge: Badge? {
        switch display.kind {
        case .working:
            return nil
        case .waiting:
            return Badge(symbol: "clock.fill", color: ReleaseTone.waiting.color, label: "待ち")
        case .done:
            return Badge(symbol: "checkmark.circle.fill", color: .launchTower, label: "完了")
        case .turn:
            return display.attention == nil ? nil : Badge(symbol: "pause.circle.fill", color: .warning, label: "要対応")
        }
    }

    @ViewBuilder private var controls: some View {
        if display.kind == .working {
            if let cancel {
                // 止めた作業は、どこまで実行されたか分からない「結果不明」として扱う。
                Button(cancelling ? "中止しています…" : "中止", action: cancel)
                    .controlSize(.large)
                    .disabled(cancelling)
                    .help("実行中の作業を止めます。止めた作業の結果は不明として扱います。")
                    .launchTowerCheckID("simple-cancel")
            }
        } else {
            action.disabled(display.locked)
        }
    }
}

/// 作業が続いている間だけ回る輪。「視差効果を減らす」では回さず、止まった形で出す（作業中であることは題名が伝える）。
private struct WorkingRing: View {
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var turning = false

    var body: some View {
        ZStack {
            Circle().stroke(Color.launchTower.opacity(0.18), lineWidth: 3)
            Circle().trim(from: 0, to: 0.25)
                .stroke(Color.launchTower, style: StrokeStyle(lineWidth: 3, lineCap: .round))
                .rotationEffect(.degrees(turning ? 270 : -90))
                .animation(reduceMotion ? nil : Animation.linear(duration: 2.4).repeatForever(autoreverses: false),
                           value: turning)
        }
        .padding(1.5)
        .onAppear { turning = true }
        .accessibilityHidden(true)
    }
}

/// アプリのアイコン。見つからないときは、一覧と同じ点線の仮アイコン。
struct SimpleAppIcon: View {
    let icon: NSImage?
    let name: String
    let seed: String
    var compact = false

    var body: some View {
        let shape = RoundedRectangle(cornerRadius: compact ? 8 : 22, style: .continuous)
        Group {
            if let icon {
                Image(nsImage: icon).resizable().interpolation(.high).clipShape(shape)
            } else {
                let tint = ReleaseRow.placeholderColor(seed.isEmpty ? name : seed)
                shape.fill(tint.opacity(0.28))
                    .overlay { shape.strokeBorder(tint.opacity(0.9), style: StrokeStyle(lineWidth: compact ? 1 : 2, dash: compact ? [3, 3] : [6, 6])) }
                    .overlay { Text(name.prefix(1).uppercased()).font(compact ? .headline : .largeTitle.bold()).foregroundStyle(.primary) }
            }
        }
        .accessibilityHidden(true)
    }
}

/// 次の一手のボタンの見た目。待つだけの場面では、主ボタンにしない。
struct NextButtonLook: ViewModifier {
    let quiet: Bool

    func body(content: Content) -> some View {
        if quiet {
            content.buttonStyle(.bordered).controlSize(.large)
        } else {
            content.buttonStyle(.borderedProminent).tint(.launchTowerFill).controlSize(.large)
        }
    }
}

extension DeliveryPractice {
    /// 練習の発射台。自分で確認したときにだけ掲載画像の部分がそろう。
    var flight: Flight {
        let ready = self == .finished
        return Flight(state: "preparing", label: "", headline: "", reason: "", systems: [
            .init(id: "airframe", title: "機体（ビルド）", status: "complete", passed: 1, total: 1),
            .init(id: "payload", title: "積み荷（練習の掲載画像）", status: ready ? "complete" : "pending",
                  passed: ready ? 1 : 0, total: 1),
            .init(id: "control", title: "管制（アカウントと配信条件）", status: "pending", passed: 0, total: 1),
            .init(id: "trial", title: "試験（実機での動作）", status: "pending", passed: 0, total: 1),
        ])
    }
}

/// 練習の段階だけを専用の設定に保存する。実案件のストア・配信エンジンには接続しない。
struct DeliveryPracticePane: View {
    var addApp: () -> Void
    @Environment(\.dismiss) private var dismiss
    @AppStorage("practice.common.v1") private var phase: DeliveryPractice = .check
    @State private var details = false

    var body: some View {
        VStack(spacing: 12) {
            HStack {
                Label("架空のアプリ（練習）", systemImage: "testtube.2").font(.headline)
                Spacer()
                Button("閉じる") { dismiss() }.keyboardShortcut(.cancelAction)
            }
            Text("練習の進み具合だけをこのMacに保存します。実際のアプリの変更やストアへの送信はありません。")
                .font(.callout).fixedSize(horizontal: false, vertical: true)
            Divider()
            SimpleStatusView(display: phase.display, name: "色メモ（練習）", scope: "Google Play・内部テスト・1.0（ビルド 3）",
                             icon: nil, seed: "practice", flight: phase.flight, compactFlight: phase.comparesImages,
                             partNames: DeliveryPractice.partNames,
                             cancelling: false, cancel: nil, back: nil,
                             openDetails: { details.toggle() }) {
                controls(for: phase)
            }
            .id(phase)
            .popover(isPresented: $details) {
                VStack(alignment: .leading, spacing: 12) {
                    Text("色メモの掲載情報（練習）").font(.headline)
                    Text("紹介文　色でメモを整理")
                    Text(phase == .corrected || phase == .finished ? "1枚目　赤と青のメモ一覧" : "1枚目　白紙")
                    Button("詳細を閉じる") { details = false }
                }
                .padding(20)
            }
        }
        .padding(20)
        .frame(minWidth: 420, idealWidth: 580, maxWidth: 640, minHeight: 400, idealHeight: 540, maxHeight: 640)
    }

    private func controls(for shown: DeliveryPractice) -> some View {
        VStack(spacing: 10) {
            if shown.comparesImages {
                FittingRow {
                    PracticeImage(title: shown == .corrected ? "差し替え前" : "現在の1枚目", blank: true)
                    PracticeImage(title: shown == .corrected ? "新しい1枚目" : "差し替え候補", blank: false)
                }
            }
            if shown.canAddApp {
                // 明示的に選んだときだけ、練習を閉じた後で登録画面を開く。
                Button(shown.primaryTitle) {
                    guard phase == shown else { return }
                    addApp()
                    dismiss()
                }
                .modifier(NextButtonLook(quiet: false))
                .launchTowerCheckID("practice-add")
                Button("もう一度練習する") { phase = .check }
                    .launchTowerCheckID("practice-again")
            } else {
                Button(shown.primaryTitle) {
                    guard phase == shown else { return }
                    phase = shown.next
                }
                .modifier(NextButtonLook(quiet: false))
                .launchTowerCheckID("practice-next")
                if shown == .decide || shown == .held {
                    Button("保留して閉じる") {
                        guard phase == shown else { return }
                        phase = .held
                        dismiss()
                    }
                    .launchTowerCheckID("practice-hold")
                    Text("「練習を再開する」でここに戻れます。").font(.callout).foregroundStyle(Color.subtle)
                } else if shown == .corrected {
                    Button("差し替えをやり直す") { phase = .decide }
                }
            }
        }
    }
}

/// 白紙と色分けされたメモの見本。色に加えて、文字と形でも区別する。
private struct PracticeImage: View {
    let title: String
    let blank: Bool
    @ScaledMetric(relativeTo: .body) private var width: CGFloat = 154

    var body: some View {
        VStack(spacing: 6) {
            Text(title).font(.callout.weight(.medium))
            VStack(alignment: .leading, spacing: 6) {
                Label { Text("赤　買い物").foregroundStyle(.black) } icon: {
                    Image(systemName: "circle.fill").foregroundStyle(.red)
                }
                Label { Text("青　読書").foregroundStyle(.black) } icon: {
                    Image(systemName: "square.fill").foregroundStyle(.blue)
                }
            }
            .font(.body.weight(.medium))
            .opacity(blank ? 0 : 1)
            .padding(12)
            .frame(idealWidth: width, maxWidth: width)
            .background(.white, in: RoundedRectangle(cornerRadius: 10))
            .overlay { RoundedRectangle(cornerRadius: 10).strokeBorder(Color.gray, lineWidth: 1) }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(title + (blank ? "、白紙" : "、赤の買い物メモと青の読書メモが並ぶ画面"))
    }
}
