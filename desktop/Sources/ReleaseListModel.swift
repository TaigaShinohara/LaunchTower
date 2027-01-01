import Foundation

/// 一覧の行の状況。色は同じ意味の状態にまとめ、記号と文字を必ず添える。
enum ReleaseTone: Equatable {
    case preparing, attention, hold, approval, waiting, tested, published

    init(flightState: String, label: String) {
        self = switch flightState {
        case "launched": .published
        case "hold": .hold
        case _ where label.contains("要対応"): .attention
        case "go": .approval
        case "countdown", "reviewing", "confirming", "recorded": .waiting
        case "hopped": .tested
        default: .preparing
        }
    }

    init(progress: StoreProgress) {
        self = switch progress {
        case .published: .published
        case .revision: .attention
        case .processing, .reviewQueue, .inReview, .propagation: .waiting
        case .submission, .approved: .approval
        case .upload: .preparing
        }
    }
}

/// 一覧の別名。この Mac の表示だけに使い、ストアや配信エンジンには渡さない。
struct ReleaseAliases {
    let url: URL
    private(set) var values: [String: String] = [:]

    init(url: URL) {
        self.url = url
        if let data = try? Data(contentsOf: url),
           let saved = try? JSONDecoder().decode([String: String].self, from: data) { values = saved }
    }

    subscript(id: String) -> String? { values[id] }

    /// 空にすると別名を外す。保存できなければ表示も変えない。
    /// 保存の直前にファイルを読み直し、この1件だけを変える（ほかのウインドウで付けた別名を消さない）。
    mutating func set(_ alias: String, for id: String) -> Bool {
        var next = values
        if let data = try? Data(contentsOf: url) {
            // 読めないファイルは上書きしない。
            guard let saved = try? JSONDecoder().decode([String: String].self, from: data) else { return false }
            next = saved
        }
        let trimmed = alias.trimmingCharacters(in: .whitespacesAndNewlines)
        next[id] = trimmed.isEmpty ? nil : trimmed
        guard let data = try? JSONEncoder().encode(next), (try? data.write(to: url, options: .atomic)) != nil else { return false }
        values = next
        return true
    }
}

/// 一覧の並べ方。「自分で並べた順」だけが手で動かせる。
enum ReleaseSort: String, CaseIterable {
    case manual, status, name, version, checkDate

    var title: String {
        switch self {
        case .manual: "自分で並べた順"
        case .checkDate: "確認日順"
        case .status: "あなたの番を先に"
        case .name: "名前順"
        case .version: "バージョンが新しい順"
        }
    }
}

/// 検索と並べ替えに使う、一覧の1件分の値。
struct ReleaseListKey {
    let id: String
    let name: String
    /// 行に見えている文字と、別名を付ける前の名前。
    let text: String
    let version: String
    let build: String
    let tone: ReleaseTone
    /// 審査を通過し、公開前の点検だけが残る。色は変えずに、並びだけを承認待ちと同じ順位にする。
    var cleared = false
    /// 次が最初の質問。要対応の印があっても、急ぎの不具合とは分ける。
    var asksIntake = false
    /// 同じアプリ・同じOSの版の組。同じ順位の中では、新しい版を先に置く。
    var lineage = ""

    fileprivate func isNewer(than other: ReleaseListKey) -> Bool {
        let order = version.compare(other.version, options: .numeric)
        return order == .orderedSame ? build.compare(other.build, options: .numeric) == .orderedDescending
            : order == .orderedDescending
    }
}

enum ReleaseListArrangement {
    private static let urgency: [ReleaseTone] = [.attention, .hold, .approval, .preparing, .waiting, .tested, .published]

    private static func rank(_ key: ReleaseListKey) -> Int {
        let tone: ReleaseTone = key.asksIntake && key.tone == .attention ? .preparing
            : key.cleared && key.tone == .preparing ? .approval : key.tone
        return urgency.firstIndex(of: tone) ?? 0
    }

    /// 同じ順位に並ぶ同じアプリの版だけを、新しい順に入れ替える。ほかのアプリの位置は動かさない。
    private static func newestFirst(_ keys: [ReleaseListKey]) -> [ReleaseListKey] {
        var result = keys
        let groups = Dictionary(grouping: keys.indices.filter { !keys[$0].lineage.isEmpty }) { "\(rank(keys[$0]))/\(keys[$0].lineage)" }
        for places in groups.values where places.count > 1 {
            for (place, key) in zip(places, places.map { keys[$0] }.sorted { $0.isNewer(than: $1) }) { result[place] = key }
        }
        return result
    }

    /// 検索語を一度だけ分ける。順序と担当は既に確定している。
    static func filter(_ ordered: [ReleaseListKey], query: String,
                       include: (ReleaseListKey) -> Bool = { _ in true }) -> [ReleaseListKey] {
        let words = query.split(whereSeparator: \.isWhitespace)
        return ordered.filter { key in
            include(key) && words.allSatisfy { key.text.localizedStandardContains($0) }
        }
    }

    /// 同じ順位の行は、自分で並べた順のままにする。並べた記録がない行は後ろに登録順で置く。
    static func arrange(_ keys: [ReleaseListKey], query: String, sort: ReleaseSort, order: [String],
                        dates: [String: Date] = [:]) -> [ReleaseListKey] {
        let place = Dictionary(order.enumerated().map { ($1, $0) }, uniquingKeysWith: { first, _ in first })
        let manual = order.isEmpty ? keys : keys.enumerated().sorted {
            (place[$0.element.id] ?? order.count + $0.offset) < (place[$1.element.id] ?? order.count + $1.offset)
        }.map(\.element)
        // Swift の sorted は安定。同順位では先に用意した手動順を保つ。
        let sorted: [ReleaseListKey]
        switch sort {
        case .manual: sorted = manual
        case .checkDate: sorted = byCheckDate(manual, dates: dates)
        case .name: sorted = manual.sorted { $0.name.localizedStandardCompare($1.name) == .orderedAscending }
        case .version:
            sorted = manual.sorted { a, b in
                "\(b.version) \(b.build)".localizedStandardCompare("\(a.version) \(a.build)") == .orderedAscending
            }
        case .status:
            let ranked = manual.sorted { rank($0) < rank($1) }
            sorted = order.isEmpty ? newestFirst(ranked) : ranked
        }
        return query.isEmpty ? sorted : filter(sorted, query: query)
    }

    /// 確認日順。確認日の近い行を先にし、確認日のない行は隠さずに、元の順のまま後ろに残す。
    static func byCheckDate(_ keys: [ReleaseListKey], dates: [String: Date]) -> [ReleaseListKey] {
        guard !dates.isEmpty else { return keys }
        return keys.sorted { (dates[$0.id] ?? .distantFuture) < (dates[$1.id] ?? .distantFuture) }
    }
}

/// Play Console で読んだ配信対象国だけを保存する欄。押せないときの理由を1行で返す（押せるとき、まだ空のときは nil）。
enum ConsoleRegionsInput {
    static let source = #"^https://play\.google\.com/console/(u/[0-9]+/)?developers/[0-9]+/app/[0-9]+(/[A-Za-z0-9_./-]*)?$"#
    static let regions = #"^[A-Za-z]{2}([,、 ]+[A-Za-z]{2})*$"#

    static func ready(note: String, selected: Bool, source: String, regions: String) -> Bool {
        note.isEmpty && !selected && source.range(of: Self.source, options: .regularExpression) != nil
            && regions.range(of: Self.regions, options: .regularExpression) != nil
    }

    static func problem(note: String, selected: Bool, source: String, regions: String) -> String? {
        // このボタンはメモと地域の選択を保存せずに閉じる。書いたものを黙って捨てないように、先に空にしてもらう。
        if !note.isEmpty || selected {
            return "この保存では、下のメモと地域の選択は記録しません。メモを消し、地域の選択を外すと保存できます。"
        }
        if !source.isEmpty, source.range(of: Self.source, options: .regularExpression) == nil {
            return "URLは、Play Console の対象アプリのページを「?」より前まで入れてください。"
        }
        if !regions.isEmpty, regions.range(of: Self.regions, options: .regularExpression) == nil {
            return "国コードは英字2文字ずつ、カンマか空白で区切って入れてください。"
        }
        return nil
    }
}

/// 点検やビルドが終わったときの通知。題は結果で分け、本文は対象のアプリ名とバージョンだけにする。
/// 指摘や止まった理由の本文は通知に入れない（画面を開いて読む）。
enum RunNotice {
    /// 失敗を先に見る。次があなたの作業のときだけ「あなたの番」と言う。
    static func title(command: String, failed: Bool, mine: Bool) -> String {
        if failed { return "途中で止まりました" }
        if mine { return "あなたの番です" }
        return command == "build" ? "ビルドが終わりました" : "点検とビルドが終わりました"
    }

    static func body(app: String?, version: String?, build: String?) -> String {
        guard let app, !app.isEmpty else { return "Launch Tower で結果を確かめてください。" }
        guard let version, !version.isEmpty else { return app }
        return app + "　" + version + (build.map { "（ビルド \($0)）" } ?? "")
    }
}

/// 自分で並べた順。この Mac の表示だけに使う。
struct ReleaseOrder {
    let url: URL
    private(set) var ids: [String] = []

    init(url: URL) {
        self.url = url
        if let data = try? Data(contentsOf: url),
           let saved = try? JSONDecoder().decode([String].self, from: data) { ids = saved }
    }

    /// ほかのウインドウが保存した並びを読み直す。手元と違っていれば入れ替えて true を返す。
    /// 古い並びのまま動かすと、ほかのウインドウの並べ替えを上書きするので、保存の直前に呼ぶ。
    mutating func refresh() -> Bool {
        guard let data = try? Data(contentsOf: url),
              let saved = try? JSONDecoder().decode([String].self, from: data), saved != ids else { return false }
        ids = saved
        return true
    }

    /// 保存できなければ表示も変えない。読めないファイルは上書きしない。
    mutating func set(_ next: [String]) -> Bool {
        if let data = try? Data(contentsOf: url), (try? JSONDecoder().decode([String].self, from: data)) == nil { return false }
        guard let data = try? JSONEncoder().encode(next), (try? data.write(to: url, options: .atomic)) != nil else { return false }
        ids = next
        return true
    }
}

/// プロジェクトのフォルダからアプリアイコンの画像を探す。読み取りだけで、見つからなければ nil。
enum AppIconFinder {
    private static let skipped: Set<String> = [
        "node_modules", "build", "Pods", "DerivedData", "vendor", "Carthage",
        "target", "dist", "out", "xcuserdata", "SourcePackages", "__pycache__", "venv",
    ]

    private struct CacheKey: Hashable {
        let folder: String
        let platform: String
    }

    /// 見つからなかった結果も覚える。フォルダ直下の更新時刻が変わったとき、覚えた画像が消えたとき、
    /// 覚えてから `lifetime` 秒たったときは探し直すので、あとから置いたよりよいアイコンもその時間内に拾う。
    private struct CacheEntry {
        let url: URL?
        let rootModified: Date?
        let stored: Date
    }

    private static let cacheLock = NSLock()
    private nonisolated(unsafe) static var cache: [CacheKey: CacheEntry] = [:]
    nonisolated(unsafe) static var lifetime: TimeInterval = 60

    static func clearCache() {
        cacheLock.lock()
        cache.removeAll()
        cacheLock.unlock()
    }

    static func find(folder: String, platform: String) -> URL? {
        guard !folder.isEmpty else { return nil }
        let root = URL(fileURLWithPath: folder, isDirectory: true).resolvingSymlinksInPath()
        let key = CacheKey(folder: root.path, platform: platform)
        let rootModified = (try? root.resourceValues(forKeys: [.contentModificationDateKey]))?.contentModificationDate

        cacheLock.lock()
        let cached = cache[key]
        cacheLock.unlock()
        if let cached, cached.rootModified == rootModified, Date().timeIntervalSince(cached.stored) < lifetime,
           cached.url.map({ FileManager.default.fileExists(atPath: $0.path) }) ?? true {
            return cached.url
        }
        let found = search(root: root, platform: platform)
        cacheLock.lock()
        cache[key] = CacheEntry(url: found, rootModified: rootModified, stored: Date())
        cacheLock.unlock()
        return found
    }

    private static func search(root: URL, platform: String) -> URL? {
        guard let walker = FileManager.default.enumerator(at: root, includingPropertiesForKeys: [.isDirectoryKey, .fileSizeKey],
                                                          options: [.skipsHiddenFiles]) else { return nil }
        // 小さいほど優先する。同順位なら大きい画像を使う。
        var best: (url: URL, rank: [Int])?
        var visited = 0
        for case let url as URL in walker {
            visited += 1
            if visited > 20_000 { break }
            let name = url.lastPathComponent
            if skipped.contains(name) || walker.level > 9 { walker.skipDescendants(); continue }
            guard ["png", "webp", "jpg", "jpeg"].contains(url.pathExtension.lowercased()),
                  let kind = priority(of: url, platform: platform) else { continue }
            let size = (try? url.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0
            let rank = kind + [walker.level, -size]
            if best.map({ rank.lexicographicallyPrecedes($0.rank) }) ?? true { best = (url, rank) }
        }
        return best?.url
    }

    private static func priority(of url: URL, platform: String) -> [Int]? {
        let name = url.deletingPathExtension().lastPathComponent
        let parts = url.pathComponents
        let parent = parts.dropLast().last ?? ""
        if platform == "android" {
            // デバッグ版のアイコンは使わない。
            guard !parts.contains("debug") else { return nil }
            if name == "ic_launcher-playstore" { return [0] }
            guard parent.hasPrefix("mipmap") else { return nil }
            return name == "ic_launcher" ? [1] : name == "ic_launcher_round" ? [2] : nil
        }
        guard parent.hasSuffix(".appiconset"), !parent.contains("Debug") else { return nil }
        let wanted = platform == "macos" ? "macos" : "ios"
        return [parent == "AppIcon.appiconset" ? 0 : 1, parts.contains(wanted) ? 0 : 1]
    }
}

/// 依頼文を作っただけでは他の人の番にならない。承認と公開は常に版ごとの本人判断。
enum ReleaseTurn: Equatable, CaseIterable {
    case mine, confirming, elsewhere, deferred, done

    /// 一覧の見出し。
    var heading: String {
        switch self {
        case .mine: "あなたの番"
        case .confirming: "公開の確認が残り"
        case .elsewhere: "待っている"
        case .deferred: "実機の確認を保留中"
        case .done: "済んだ"
        }
    }

    init(code: String, owner: String, state: String, category: String?, arranged: Bool, heldQA: Int = 0) {
        // 記録が終わっていても、実施を保留した操作は完了に含めない。
        if code == "test_complete" && heldQA > 0 { self = .deferred }
        else if state == "complete" { self = .done }
        else if ["approval", "play_publish", "play_resubmit"].contains(code) { self = .mine }
        // ストアで公開を確認した後の、地域ごとの確かめ。急ぎの作業にも、だれかを待つ作業にも混ぜない。
        else if code == "publication" && state == "ready" { self = .confirming }
        else if arranged || owner == "store" || owner == "tester" || category == "store_wait" { self = .elsewhere }
        else { self = .mine }
    }
}
