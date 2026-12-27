import Foundation

enum OnboardingFocus: String, Codable, CaseIterable {
    case starting, checks, exploring

    var choice: String {
        switch self {
        case .starting: "アプリはできたけど、何から始めるか迷う"
        case .checks: "審査に出す前に、確認漏れがないか気になる"
        case .exploring: "まだわからない。まずは流れを見たい"
        }
    }

    var response: String {
        switch self {
        case .starting: "何から始めるか迷ったら、ここを見れば大丈夫。次の作業を一つ示します。"
        case .checks: "確認漏れが気になるときは、まだ確かめていない項目を見返せます。"
        case .exploring: "まずは、アプリを預けてから公開を見届けるまでの流れを見てみましょう。"
        }
    }

    var folderHint: String {
        switch self {
        case .starting: "まずはソースが入ったフォルダを選びましょう。設定の候補が見つかれば、ここに表示します。"
        case .checks: "点検したいアプリのソースが入ったフォルダを選びましょう。設定の候補を出典と一緒に確認できます。"
        case .exploring: "フォルダを選ぶと設定の候補を確認できます。この段階ではストアに送信しません。"
        }
    }
}

enum OnboardingPage: String, Codable, CaseIterable, Identifiable {
    case welcome, concern, answer, control, continuation, review, folder, stores, settings, launch, start
    case practice, practiceResult
    var id: Self { self }

    /// 入口から直接追加しても、案内を読み終えたことにはしない。
    var addCompletion: OnboardingCompletion {
        self == .start || self == .practiceResult ? .completed : .skipped
    }

    var offersPractice: Bool { self == .welcome || self == .start }

    // 以前の13ページ版で保存した位置も、近いページとして読み込む。
    init(from decoder: Decoder) throws {
        let raw = try decoder.singleValueContainer().decode(String.self)
        switch raw {
        case "goal", "match", "identity", "nextTask", "remainingChecks", "register", "verify", "record": self = .welcome
        case "expectation": self = .start
        default:
            guard let value = Self(rawValue: raw) else {
                throw DecodingError.dataCorrupted(.init(codingPath: decoder.codingPath, debugDescription: "unknown page"))
            }
            self = value
        }
    }

    var step: Int? {
        switch self {
        case .folder: 1
        case .stores: 2
        case .settings: 3
        default: nil
        }
    }

    var title: String {
        switch self {
        case .welcome: "つくることに夢中でいられるように。"
        case .concern: "公開の準備で、気になることは？"
        case .answer: "ようこそ、あなたの管制室へ"
        case .control: "大切な判断は、あなたの手に"
        case .continuation: "今日は、ここで休んでも大丈夫"
        case .review: "まだ確かめていないことが見える"
        case .folder: "アプリのフォルダを選ぶ"
        case .stores: "届けたいストアを決める"
        case .settings: "設定を確認して追加する"
        case .launch: "世界に届いたら、打ち上げです"
        case .start: "あなたのアプリを、発射台へ"
        case .practice: "次の作業を、開いてみる"
        case .practiceResult: "最初の作業が見つかりました"
        }
    }

    var subtitle: String {
        switch self {
        case .welcome: "アプリのフォルダを選ぶと、配信の設定候補がわかります。追加した後は、点検の結果と次にすることをお知らせします。"
        case .concern, .answer, .practice: ""
        case .control: "自動でできる点検は任せて、審査に提出するかどうかはあなたが決めます。"
        case .continuation: "次に開いたときも、アプリごとに進み具合と次の作業がわかります。"
        case .review: "点検が済んだところから、少しずつロケットが組み上がります。"
        case .folder: "ソースが入ったフォルダから、配信に使える設定を読み取ります。"
        case .stores: "一つのアプリを、複数のストアに向けて準備できます。"
        case .settings: "提案の根拠を見て、必要なところだけ直します。追加する先はこのMacです。"
        case .launch: "予定した地域で公開を確認できたら、ロケットが飛び立ちます。"
        case .start: "フォルダを選ぶと始まります。読み取れないことだけ、少しずつ聞きます。"
        case .practiceResult: "この画面から、配信するバージョンを設定していきます。"
        }
    }
}

enum OnboardingCompletion: String, Codable { case completed, skipped, deferred }

struct OnboardingState: Codable, Equatable {
    static let currentVersion = 1
    var version = Self.currentVersion
    var completedVersion = 0
    var page: OnboardingPage = .welcome
    // 案内の順序と最初の提案にだけ使う。
    var focus: OnboardingFocus?
    var practicedThisRun = false
    var hasPracticed = false
    var completion: OnboardingCompletion?
    // Local aggregate counts only: no session IDs, timestamps or answer values.
    var counters: [String: Int] = [:]

    var isComplete: Bool { completedVersion >= Self.currentVersion }
    var pages: [OnboardingPage] {
        if page == .practice || page == .practiceResult { return [.practice, .practiceResult] }
        let values: [OnboardingPage] = focus == .checks ? [.review, .continuation] : [.continuation, .review]
        return [.welcome, .concern, .answer, .control] + values + [.folder, .stores, .settings, .launch, .start]
    }
    var dots: Range<Int> {
        let count = min(5, pages.count)
        let first = min(max(0, index - 2), pages.count - count)
        return first..<(first + count)
    }
    // ドットは最大5個しか出ないので、全体の長さは数字で伝える。
    var progressText: String { "\(index + 1) / \(pages.count)" }
    var progressSpokenText: String { "\(pages.count)ページ中\(index + 1)ページ目" }
    mutating func choose(_ choice: OnboardingFocus) -> Bool {
        guard page == .concern else { return false }
        focus = choice
        page = .answer
        return true
    }
    var index: Int { pages.firstIndex(of: page) ?? 0 }

    mutating func count(_ key: String) {
        counters[key] = min(999_999, max(0, counters[key] ?? 0)) + 1
    }
    mutating func practice() -> Bool {
        guard page == .practice else { return false }
        practicedThisRun = true
        hasPracticed = true
        count("practice.open")
        return true
    }
    mutating func advance(from expected: OnboardingPage) -> Bool {
        guard page == expected, page != .concern, index + 1 < pages.count, page != .practice || practicedThisRun else { return false }
        page = pages[index + 1]
        return true
    }
    mutating func back() -> Bool {
        guard index > 0 else { return false }
        page = pages[index - 1]
        return true
    }
    mutating func finish(_ reason: OnboardingCompletion) -> Bool {
        guard reason != .completed || page.addCompletion == .completed,
              reason != .deferred || page == .practice else { return false }
        completedVersion = Self.currentVersion
        completion = reason
        count("finish.\(reason.rawValue)")
        return true
    }
    mutating func restart(at entry: OnboardingPage) -> Bool {
        guard entry == .welcome || entry == .practice else { return false }
        page = entry
        practicedThisRun = false
        completion = nil
        // A replay must not make a previously completed guide mandatory again.
        count("replay.\(entry.rawValue)")
        return true
    }
}
