import AppKit
import SwiftUI

extension ReleaseTone {
    var color: Color {
        switch self {
        case .preparing: .subtle
        case .attention: .warning
        case .hold: .danger
        case .approval: .purple
        case .waiting: .blue
        case .tested: .teal
        case .published: .launchTower
        }
    }
}

/// アプリ一覧の1行。アイコン、名前（別名があれば別名）、対象、状況。
struct ReleaseRow: View {
    let name: String
    let detail: String
    let icon: NSImage?
    /// 仮アイコンの色を決める種。案件ごとに色が変わり、再描画では変わらない。
    var seed: String = ""
    let status: (label: String, symbol: String, tone: ReleaseTone)
    /// 発射台の部分ごとの進み具合。公開後と、読み取れないときは空。
    var parts: [FlightProgress.Part] = []
    /// 前に見たときから変わったこと。
    var change: String? = nil
    /// ストアを最後に読めた記録と、その日。
    var lastStore: String? = nil

    /// 文字列から決まる色。Swift の `hashValue` は起動ごとに変わるので使わない。
    static func placeholderColor(_ seed: String) -> Color {
        var hash: UInt64 = 5381
        for byte in seed.utf8 { hash = (hash &* 33) &+ UInt64(byte) }
        return Color(hue: Double(hash % 360) / 360, saturation: 0.55, brightness: 0.95)
    }

    var body: some View {
        HStack(spacing: 10) {
            SimpleAppIcon(icon: icon, name: name, seed: seed, compact: true)
                .frame(width: 36, height: 36)
            VStack(alignment: .leading, spacing: 4) {
                Text(name).font(.headline).lineLimit(2)
                Text(detail).font(.caption).foregroundStyle(Color.subtle)
                Label {
                    Text(status.label)
                } icon: {
                    Image(systemName: status.symbol).foregroundStyle(status.tone.color)
                }
                .font(.callout.weight(.medium))
                let counted = parts.filter { $0.status != "none" }
                if !counted.isEmpty {
                    HStack(spacing: 6) {
                        HStack(spacing: 3) {
                            ForEach(counted, id: \.id) { part in
                                Capsule().fill(part.done ? Color.launchTower : .clear)
                                    .overlay { Capsule().strokeBorder(part.done ? Color.launchTower : Color.subtle, lineWidth: 1) }
                                    .frame(width: 16, height: 6)
                            }
                        }
                        Text(FlightProgress.remaining(parts) ?? "すべて点検済み").font(.caption).foregroundStyle(Color.subtle)
                    }
                    .accessibilityElement(children: .ignore)
                    .accessibilityLabel(FlightProgress.spoken(parts))
                }
                if let lastStore {
                    Text(lastStore).font(.caption).foregroundStyle(Color.subtle).fixedSize(horizontal: false, vertical: true)
                }
                if let change {
                    Label(change, systemImage: "clock.arrow.circlepath")
                        .font(.caption.weight(.medium)).foregroundStyle(Color.launchTower)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
    }
}

/// 空の発射台だけで追加を主操作にする。
struct LaunchStartButton: View {
    var primary = false
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Label("アプリを追加", systemImage: "plus")
                .frame(maxWidth: .infinity)
        }
        .modifier(NextButtonLook(quiet: !primary))
    }
}

/// 別名を付けるシート。
struct AliasSheet: View {
    let original: String
    let save: (String) -> Bool
    @State var alias: String
    @State private var initial: String?
    private var dirty: Bool { initial.map { $0 != alias } ?? false }
    @State private var failed = false
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("別名を付ける").font(.title2.bold())
            TextField(original, text: $alias).onSubmit(commit)
            Text("このMacだけで使う名前です。空欄で元の名前に戻ります。")
                .font(.callout).foregroundStyle(Color.subtle)
            if failed { Text("別名を保存できませんでした。保存先を確認してください。").foregroundStyle(Color.danger) }
            HStack {
                Spacer()
                CancelEditingButton(dirty: dirty) { dismiss() }
                Button("保存", action: commit).buttonStyle(.borderedProminent).tint(.launchTowerFill).keyboardShortcut(.defaultAction)
            }
        }
        .padding(22)
        .frame(width: 420)
        .onAppear { if initial == nil { initial = alias } }
        .interactiveDismissDisabled(dirty)
        .tracksUnsavedInput(dirty)
    }

    private func commit() {
        if save(alias) { dismiss() } else { failed = true }
    }
}
