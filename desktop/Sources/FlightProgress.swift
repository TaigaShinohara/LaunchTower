import Foundation

/// 発射台の進み具合を、短い言葉にする。判定は配信エンジン（`delivery/flight.py`）のもので、ここは増やさない。
/// 画面（SwiftUI）から切り離し、`build.sh --test` の確認で確かめる。
enum FlightProgress {
    /// 発射台の系統1つ分の、表示に使う値。
    struct Part: Equatable, Sendable {
        let id: String
        let status: String
        let passed: Int
        let total: Int

        var done: Bool { status == "complete" }

        /// ふだんの画面で使う短い名前。比喩（機体・積み荷）は絵が受け持つ。
        var word: String { FlightProgress.words[id] ?? id }
    }

    static let words = ["airframe": "ビルド", "payload": "説明と申告", "control": "アカウントと条件", "trial": "実機"]

    /// 公開前の個別の点検件数と区別する。対象外は数えない。全部済んでいれば nil。
    static func remaining(_ parts: [Part]) -> String? {
        let open = parts.filter { $0.status != "none" && !$0.done }
        return open.isEmpty ? nil : "残り\(open.count)分野"
    }

    /// 読み上げ用。数と名前を1文で言う。
    static func spoken(_ parts: [Part], names: [String: String] = [:]) -> String {
        let counted = parts.filter { $0.status != "none" }
        let open = counted.filter { !$0.done }
        guard !counted.isEmpty else { return "点検はこれからです" }
        guard !open.isEmpty else { return "\(counted.count)分野すべて点検済み" }
        return "残り\(open.count)分野、" + open.map { names[$0.id] ?? $0.word }.joined(separator: "、")
    }

    /// ある時点の発射台。見た記録として保存する。アプリの中身や指摘の文は入れない。
    struct Snapshot: Codable, Equatable, Sendable {
        let state: String
        let label: String
        let done: [String]
        let passed: Int
        /// 古い記録には合計だけがある。対象外になった系統は再確認として扱わない。
        let passedByPart: [String: Int]?

        init(state: String, label: String, parts: [Part]) {
            self.state = state
            self.label = label
            done = parts.filter(\.done).map(\.id)
            passed = parts.reduce(0) { $0 + $1.passed }
            passedByPart = Dictionary(parts.filter { $0.status != "none" }.map { ($0.id, $0.passed) },
                                      uniquingKeysWith: { _, latest in latest })
        }
    }

    /// 前に見たときから変わったこと。変わっていなければ nil。悪くなったことも隠さない。
    static func change(from old: Snapshot?, to new: Snapshot) -> String? {
        guard let old, old != new else { return nil }
        let lost = old.done.filter { id in
            !new.done.contains(id) && (new.passedByPart == nil || new.passedByPart?[id] != nil)
        }
        if !lost.isEmpty { return names(lost) + "は、確かめ直しになりました" }
        // 途中の確認が減った場合、別の系統が進んで合計が同じでも知らせる。
        if let before = old.passedByPart, let after = new.passedByPart {
            let fewer = after.keys.filter { id in
                !new.done.contains(id) && after[id, default: 0] < before[id, default: 0]
            }.sorted()
            if !fewer.isEmpty { return names(fewer) + "の確認済みの項目が減りました" }
        } else if new.passed < old.passed {
            return "確認済みの項目が減りました"
        }
        // 点検の増減だけで審査が始まったようには見せない。
        let review = ["reviewing", "countdown"]
        if old.state != new.state && !(review.contains(old.state) && review.contains(new.state)) {
            return state(old, new)
        }
        let gained = new.done.filter { !old.done.contains($0) }
        if !gained.isEmpty { return names(gained) + "がそろいました" }
        return new.passed > old.passed ? "確認が\(new.passed - old.passed)つ済みました" : nil
    }

    private static func state(_ old: Snapshot, _ new: Snapshot) -> String {
        switch new.state {
        case "launched": "公開を確認しました"
        case "countdown", "reviewing": "審査に入りました"
        case "go": "あなたの許可を待っています"
        case "hopped": "テスト配信の確認が済みました"
        default: "\(old.label)から\(new.label)に変わりました"
        }
    }

    private static func names(_ ids: [String]) -> String {
        ids.map { words[$0] ?? $0 }.joined(separator: "と")
    }
}

/// どのバージョンを、どの状態まで見たか。このMacの表示だけに使う。
/// `seen` は最後に見た状態で、保存する。`baseline` は比べる相手で、見終えて離れるまで動かさない。
struct FlightSeen {
    let url: URL
    private(set) var seen: [String: FlightProgress.Snapshot] = [:]
    private(set) var baseline: [String: FlightProgress.Snapshot] = [:]

    init(url: URL) {
        self.url = url
        seen = Self.read(url) ?? [:]
        baseline = seen
    }

    func change(_ key: String, to now: FlightProgress.Snapshot) -> String? {
        FlightProgress.change(from: baseline[key], to: now)
    }

    /// 初めて一覧に出たものは、いまの状態から数え始める。
    mutating func learn(_ found: [String: FlightProgress.Snapshot]) {
        let fresh = found.filter { seen[$0.key] == nil }
        guard !fresh.isEmpty else { return }
        for (key, value) in fresh { baseline[key] = value }
        save(fresh)
    }

    /// 画面に出した。次に開いたときは、ここから比べる。
    mutating func look(_ key: String, _ now: FlightProgress.Snapshot) {
        guard seen[key] != now else { return }
        if baseline[key] == nil { baseline[key] = now }
        save([key: now])
    }

    /// 見終えて離れた。ここまでの変化は伝わったものとする。
    mutating func leave(_ key: String? = nil) {
        if let key { baseline[key] = seen[key] } else { baseline = seen }
    }

    /// 保存できなくても画面は止めない（次に開いたとき、同じ変化をもう一度伝えるだけ）。
    /// 直前に読み直し、ほかのウインドウの記録を消さない。読めないファイルは上書きしない。
    private mutating func save(_ values: [String: FlightProgress.Snapshot]) {
        for (key, value) in values { seen[key] = value }
        var merged: [String: FlightProgress.Snapshot] = [:]
        if FileManager.default.fileExists(atPath: url.path) {
            guard let saved = Self.read(url) else { return }
            merged = saved
        }
        for (key, value) in values { merged[key] = value }
        guard let data = try? JSONEncoder().encode(merged) else { return }
        try? data.write(to: url, options: .atomic)
    }

    private static func read(_ url: URL) -> [String: FlightProgress.Snapshot]? {
        (try? Data(contentsOf: url)).flatMap { try? JSONDecoder().decode([String: FlightProgress.Snapshot].self, from: $0) }
    }
}
