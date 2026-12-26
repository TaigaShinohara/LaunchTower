import SwiftUI

struct AboutView: View {
    private static let lines: [String] = {
        guard let url = Bundle.main.url(forResource: "Story", withExtension: "md"),
              let story = try? String(contentsOf: url, encoding: .utf8) else {
            return ["本文を読み込めませんでした。"]
        }
        return story.split(separator: "\n").map(String.init)
    }()

    /// アプリに同梱した NOTICE（原作者、著作権、ライセンス）。desktop/build.sh が LaunchTowerTools に入れる。
    private static let notice: String = {
        guard let url = Bundle.main.url(forResource: "NOTICE", withExtension: nil, subdirectory: "LaunchTowerTools"),
              let text = try? String(contentsOf: url, encoding: .utf8) else {
            return "同梱の著作権表示を読み込めませんでした。"
        }
        return text
    }()

    var body: some View {
        ScrollViewReader { proxy in
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                HStack(spacing: 16) {
                    Image(nsImage: NSApp.applicationIconImage)
                        .resizable().frame(width: 72, height: 72).accessibilityHidden(true)
                    VStack(alignment: .leading) {
                        Text("Launch Tower").font(.largeTitle.bold())
                        let info = Bundle.main.infoDictionary
                        Text("バージョン \(info?["CFBundleShortVersionString"] as? String ?? "—")（\(info?["CFBundleVersion"] as? String ?? "—")）")
                            .foregroundStyle(.secondary)
                    }
                }
                Text(TrademarkNotice.text).font(.callout).foregroundStyle(.secondary)
                VStack(alignment: .leading, spacing: 6) {
                    Text(Bundle.main.infoDictionary?["NSHumanReadableCopyright"] as? String ?? "")
                        .font(.callout).foregroundStyle(.secondary)
                    if let license = URL(string: "https://openroots.org/licenses/ora/2.3/legalcode.txt") {
                        Link("ライセンスの全文を開く（英語）", destination: license).font(.callout)
                    }
                    DisclosureGroup("著作権とライセンスの表示（NOTICE、英語）") {
                        Text(Self.notice).font(.callout)
                    }
                }
                Divider()
                Text("今できること").font(.title2.bold())
                Text("iOS・iPadOS、Android、macOS の配信準備を、このMacで管理します。照会や下書きの対応範囲はストアによって異なります。")
                DisclosureGroup("使い方と再開方法") {
                    Text("一覧の「アプリを追加」からフォルダを選びます。追加の途中で閉じても、同じ入口で続きから始められます。追加した後は、一覧でバージョンを選びます。「その他」から案内を見返せます。")
                }
                Menu("対話の章へ移動") {
                    ForEach(Array(Self.lines.enumerated()), id: \.offset) { index, line in
                        if line.hasPrefix("## ") {
                            Button(String(line.dropFirst(3))) { proxy.scrollTo(index, anchor: .top) }
                        }
                    }
                }
                Text("つくることに夢中でいられるように。").font(.title.bold())
                Text("Launch Tower が目指す体験について、2026年12月21日の対話から全文を掲載しています。理想や検証状況は当時のものです。")
                    .font(.callout).foregroundStyle(.secondary)
                ForEach(Array(Self.lines.enumerated()), id: \.offset) { index, line in
                    paragraph(line).id(index)
                }
            }
            .frame(maxWidth: 590, alignment: .leading)
            .font(.title3)
            .lineSpacing(5)
            .textSelection(.enabled)
            .padding(32)
            .frame(maxWidth: .infinity)
        }
        }
        .frame(minWidth: 460, minHeight: 380)
    }

    private func inline(_ text: String) -> Text {
        Text((try? AttributedString(markdown: text, options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace)))
             ?? AttributedString(text))
    }

    // 原文で使っている見出し、引用、箇条書き、2列の対照表を表示する。
    @ViewBuilder private func paragraph(_ line: String) -> some View {
        if line.hasPrefix("## ") || line.hasPrefix("### ") {
            let major = line.hasPrefix("## ")
            Text(String(line.dropFirst(major ? 3 : 4)))
                .font(major ? .title2.bold() : .title3.bold())
                .padding(.top, major ? 20 : 8)
                .accessibilityAddTraits(.isHeader)
        } else if line == "---" {
            Divider()
        } else if line.hasPrefix("|") {
            let cells = line.split(separator: "|").map { $0.trimmingCharacters(in: .whitespaces) }
            if cells.count == 2 && cells[0] != "---" {
                let header = cells[0] == "開発者が抱えていた負担" || cells[0] == "実際に起きていること"
                HStack(alignment: .top, spacing: 16) {
                    inline(cells[0]).frame(maxWidth: .infinity, alignment: .leading)
                    inline(cells[1]).frame(maxWidth: .infinity, alignment: .leading)
                }
                .fontWeight(header ? .bold : .regular)
                .padding(10)
                .background(Color.secondary.opacity(header ? 0.14 : 0.05))
                .accessibilityElement(children: .combine)
            }
        } else if line.hasPrefix("- ") {
            HStack(alignment: .firstTextBaseline) {
                Text("•").accessibilityHidden(true)
                inline(String(line.dropFirst(2)))
            }
        } else if line.hasPrefix("> ") {
            inline(String(line.dropFirst(2))).padding(.leading, 16)
                .overlay(alignment: .leading) { Rectangle().fill(Color.launchTower).frame(width: 3) }
        } else if line != ">" {
            inline(line)
        }
    }
}
