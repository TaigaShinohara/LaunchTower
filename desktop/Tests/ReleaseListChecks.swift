import Foundation

@main
struct ReleaseListChecks {
    static func main() throws {
        func check(_ condition: Bool, _ message: String) {
            if !condition { print("失敗: \(message)"); exit(1) }
        }
        let queue = (0..<10).map { index in
            ReleaseTurn(code: index == 1 ? "approval" : "source", owner: "ai", state: "ready",
                        category: nil, arranged: index != 0)
        }
        check(queue.filter { $0 == .mine }.count == 2, "未手配の1件と本人承認の1件を取り出す")
        check(ReleaseTurn(code: "test_complete", owner: "none", state: "complete", category: nil, arranged: false) == .done,
              "完了した版を要対応に数えない")
        check(ReleaseTurn(code: "test_complete", owner: "none", state: "complete", category: nil, arranged: false, heldQA: 1) == .deferred
              && ReleaseTone(flightState: "recorded", label: "保留を記録") != .tested, "実機の保留を済んだ欄に入れない")
        check(ReleaseTurn(code: "approval", owner: "owner", state: "waiting", category: nil, arranged: false, heldQA: 1) == .mine,
              "追加の実機確認を保留しても本番の本人承認を隠さない")
        check(ReleaseTurn(code: "publication", owner: "ai", state: "ready", category: "runnable", arranged: false) == .confirming
              && ReleaseTurn(code: "publication", owner: "operator", state: "ready", category: nil, arranged: false) == .confirming,
              "公開の確認が残る版を、あなたの番にも待っているにも混ぜない")
        check(ReleaseTurn.confirming.heading == "公開の確認が残り", "一覧の見出しは、シンプル表示の言葉（SimpleStatus.display）と同じ")
        check(ReleaseTurn(code: "publication", owner: "operator", state: "blocked", category: nil, arranged: false) == .mine,
              "止まった公開の確認は、あなたの番に残す")
        func version(_ id: String, _ version: String, _ build: String, tone: ReleaseTone = .attention, cleared: Bool = false,
                     asks: Bool = true, lineage: String = "a/android") -> ReleaseListKey {
            ReleaseListKey(id: id, name: id, text: id, version: version, build: build, tone: tone, cleared: cleared,
                           asksIntake: asks, lineage: lineage)
        }
        func statusOrder(_ keys: [ReleaseListKey], order: [String] = []) -> [String] {
            ReleaseListArrangement.arrange(keys, query: "", sort: .status, order: order).map(\.id)
        }
        let old = version("old", "1.0.9", "108"), other = version("other", "2.0", "1", lineage: "b/ios")
        let new = version("new", "1.0.12", "111")
        check(statusOrder([old, other, new]) == ["new", "other", "old"], "同じアプリの版は新しい順、ほかのアプリの位置は動かさない")
        check(statusOrder([old, other, new], order: ["old", "other", "new"]) == ["old", "other", "new"], "自分で並べた順は変えない")
        check(statusOrder([version("b9", "1.0", "9"), version("b10", "1.0", "10")]) == ["b10", "b9"], "ビルドは数として比べる")
        check(statusOrder([version("phone", "1.0", "1", lineage: "a/ios"), version("pad", "2.0", "2")]) == ["phone", "pad"],
              "OSが違う版を同じ組にしない")
        for tone in [ReleaseTone.preparing, .attention, .approval] {
            check(statusOrder([new, version("cleared", "1.1", "1", tone: tone, cleared: true, asks: false, lineage: "a/ios")]).first == "cleared",
                  "審査を通過した版は、最初の質問が残る版より先 \(tone)")
        }
        check(statusOrder([new, version("broken", "1.0", "1", asks: false, lineage: "c/ios")]).first == "broken",
              "本当に止まっている版は、最初の質問が残る版より先")
        let manager = FileManager.default
        let root = manager.temporaryDirectory.appendingPathComponent("release-list-\(UUID().uuidString)")
        defer { try? manager.removeItem(at: root) }
        func put(_ path: String, bytes: Int) throws {
            let url = root.appendingPathComponent(path)
            try manager.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
            try Data(count: bytes).write(to: url)
        }
        func found(_ platform: String) -> String? {
            AppIconFinder.find(folder: root.path, platform: platform).map { $0.pathComponents.suffix(3).joined(separator: "/") }
        }
        try manager.createDirectory(at: root, withIntermediateDirectories: true)
        check(found("ios") == nil && found("android") == nil, "画像がなければ仮アイコン")
        try put("ios/Runner/Assets.xcassets/AppIcon.appiconset/small.png", bytes: 1)
        try put("ios/Runner/Assets.xcassets/AppIcon.appiconset/large.png", bytes: 9)
        try put("ios/Runner/Assets.xcassets/AppIconDebug.appiconset/debug.png", bytes: 99)
        try put("macos/Runner/Assets.xcassets/AppIcon.appiconset/mac.png", bytes: 5)
        try put("android/app/src/debug/res/mipmap-xxxhdpi/ic_launcher.png", bytes: 99)
        try put("android/app/src/main/res/mipmap-mdpi/ic_launcher.png", bytes: 2)
        try put("android/app/src/main/res/mipmap-xxxhdpi/ic_launcher.png", bytes: 8)
        check(found("ios") == "Assets.xcassets/AppIcon.appiconset/large.png", "iOS のアイコン \(found("ios") ?? "-")")
        check(found("macos") == "Assets.xcassets/AppIcon.appiconset/mac.png", "Mac のアイコン")
        check(found("android") == "res/mipmap-xxxhdpi/ic_launcher.png", "Android のアイコン \(found("android") ?? "-")")
        // キャッシュヒット後に対象アイコンを削除したら自動で再探索して別の候補に切り替わる。
        try manager.removeItem(at: root.appendingPathComponent("ios/Runner/Assets.xcassets/AppIcon.appiconset/large.png"))
        check(found("ios") == "Assets.xcassets/AppIcon.appiconset/small.png", "削除後の再探索 \(found("ios") ?? "-")")
        // 覚えた結果は、フォルダ直下が変わらず期限内なら探し直さない。消去か期限切れで、あとから置いた画像を拾う。
        try put("ios/Runner/Assets.xcassets/AppIcon.appiconset/later.png", bytes: 50)
        check(found("ios") == "Assets.xcassets/AppIcon.appiconset/small.png", "期限内は覚えた結果を使う")
        AppIconFinder.lifetime = 0
        check(found("ios") == "Assets.xcassets/AppIcon.appiconset/later.png", "期限切れで探し直す \(found("ios") ?? "-")")
        AppIconFinder.lifetime = 60
        let bare = root.appendingPathComponent("bare")
        try manager.createDirectory(at: bare, withIntermediateDirectories: true)
        check(AppIconFinder.find(folder: bare.path, platform: "ios") == nil, "画像がないフォルダ")
        try put("bare/AppIcon.appiconset/icon.png", bytes: 3)
        check(AppIconFinder.find(folder: bare.path, platform: "ios") != nil, "見つからなかった結果もフォルダが変われば探し直す")

        let file = root.appendingPathComponent("list-aliases.json")
        var aliases = ReleaseAliases(url: file)
        check(aliases.set("  本命  ", for: "a") && ReleaseAliases(url: file)["a"] == "本命", "別名の保存と読み直し")
        check(aliases.set("", for: "a") && ReleaseAliases(url: file)["a"] == nil, "空で別名を外す")
        // ウインドウを2つ開いたとき。片方が古い内容のまま保存しても、もう片方で付けた別名を消さない。
        var second = ReleaseAliases(url: file)
        check(aliases.set("一号", for: "a") && second.set("二号", for: "b"), "2つの画面から別名を保存")
        check(ReleaseAliases(url: file)["a"] == "一号" && ReleaseAliases(url: file)["b"] == "二号" && second["a"] == "一号",
              "保存の直前に読み直し、1件だけ変える")
        check(second.set("", for: "a") && aliases.set("三号", for: "c") && ReleaseAliases(url: file)["a"] == nil,
              "ほかの画面で外した別名を戻さない")
        try Data("broken".utf8).write(to: file)
        check(!aliases.set("x", for: "a"), "壊れた保存は上書きしない")

        check(ReleaseTone(flightState: "hold", label: "ホールド") == .hold, "ホールド")
        check(ReleaseTone(flightState: "preparing", label: "打ち上げ準備中・要対応") == .attention, "要対応")
        check(ReleaseTone(flightState: "preparing", label: "打ち上げ準備中") == .preparing, "準備中")
        check(ReleaseTone(flightState: "launched", label: "打ち上げ成功") == .published, "公開")
        check(ReleaseTone(progress: .inReview) == .waiting && ReleaseTone(progress: .revision) == .attention, "Mac の段階")

        func key(_ id: String, _ name: String, _ build: String, _ tone: ReleaseTone) -> ReleaseListKey {
            ReleaseListKey(id: id, name: name, text: "\(name) Google Play", version: "1.0", build: build, tone: tone)
        }
        let keys = [key("a", "Beta", "9", .preparing), key("b", "Alpha", "10", .published), key("c", "Gamma", "8", .attention)]
        func ids(_ sort: ReleaseSort, query: String = "", order: [String] = []) -> String {
            ReleaseListArrangement.arrange(keys, query: query, sort: sort, order: order).map(\.id).joined()
        }
        check(ids(.manual) == "abc" && ids(.manual, order: ["c", "a"]) == "cab", "自分で並べた順と新しい行")
        check(ids(.name) == "bac" && ids(.version) == "bac" && ids(.status) == "cab", "名前・版・状況の順")
        check(ids(.manual, query: "gam play") == "c" && ids(.manual, query: "zzz") == "", "検索")
        let orderFile = root.appendingPathComponent("list-order.json")
        var order = ReleaseOrder(url: orderFile)
        check(order.set(["b", "a"]) && ReleaseOrder(url: orderFile).ids == ["b", "a"], "並び順の保存と読み直し")
        // ほかのウインドウが保存した並びは、動かす前に読み直す。同じなら何もしない。
        var stale = ReleaseOrder(url: orderFile)
        check(!stale.refresh(), "並びが同じなら読み直さない")
        check(order.set(["a", "b"]) && stale.refresh() && stale.ids == ["a", "b"] && !stale.refresh(), "ほかの画面の並びを読み直す")
        try Data("broken".utf8).write(to: orderFile)
        check(!order.set(["a"]), "壊れた並び順は上書きしない")
        check(!order.refresh() && order.ids == ["a", "b"], "壊れた並び順では表示を変えない")

        // 確認日順は並べ替えだけ。確認日のない行は隠さず、元の順のまま後ろに残す。
        let now = Date(timeIntervalSinceReferenceDate: 0)
        let dated = ReleaseListArrangement.byCheckDate(keys, dates: ["c": now, "b": now.addingTimeInterval(86_400)]).map(\.id).joined()
        check(dated == "cba", "確認日の近い順、確認日のない行は後ろ \(dated)")
        check(ReleaseListArrangement.byCheckDate(keys, dates: [:]).map(\.id).joined() == "abc", "確認日がなければ元の順")
        let datedSearch = ReleaseListArrangement.arrange(keys, query: "", sort: .checkDate,
                                                         order: ["c", "b", "a"], dates: ["a": now])
        check(datedSearch.map(\.id).joined() == "acb", "確認日順でも日付のない行の手動順を保つ")
        let manual = ReleaseListArrangement.arrange(keys, query: "", sort: .manual, order: ["c", "b", "a"])
        let sameDate = ReleaseListArrangement.byCheckDate(manual, dates: ["c": now, "a": now])
        check(sameDate.map(\.id) == ["c", "a", "b"], "日付が並んだときも手動順を保つ")
        for phrase in ["", "  ", "gOoGlE   play", "gAm　plAy", "beta", "zzz"] {
            let found = ReleaseListArrangement.filter(sameDate, query: phrase) { $0.id != "a" }
            let expected = sameDate.filter { row in
                row.id != "a" && phrase.split(whereSeparator: \.isWhitespace).allSatisfy { row.text.localizedStandardContains($0) }
            }
            check(found.map(\.id) == expected.map(\.id), "検索と担当の絞り込みを重ねても順序を保つ")
        }
        for sort in ReleaseSort.allCases {
            let tied = [key("1", "同名", "10", .hold), key("2", "同名", "10", .hold), key("3", "同名", "10", .hold)]
            let sorted = ReleaseListArrangement.arrange(tied, query: "同名", sort: sort, order: ["2", "2"])
            check(sorted.map(\.id) == ["2", "1", "3"], "同順位は先に保存した位置と登録順を保つ")
        }

        // Play Console で読んだ対象国だけの保存。押せない理由を1行で言う。メモがあるときは保存させない（黙って捨てない）。
        let console = "https://play.google.com/console/u/0/developers/123/app/456/app-dashboard"
        check(ConsoleRegionsInput.ready(note: "", selected: false, source: console, regions: "JP, US")
              && ConsoleRegionsInput.problem(note: "", selected: false, source: console, regions: "JP, US") == nil, "対象国を保存できる")
        check(!ConsoleRegionsInput.ready(note: "見た", selected: false, source: console, regions: "JP")
              && ConsoleRegionsInput.problem(note: "見た", selected: false, source: console, regions: "JP")?.contains("メモ") == true,
              "メモがあると保存できず、理由を言う")
        check(!ConsoleRegionsInput.ready(note: "", selected: true, source: console, regions: "JP")
              && ConsoleRegionsInput.problem(note: "", selected: true, source: console, regions: "JP") != nil, "地域を選んでいるときも同じ")
        check(!ConsoleRegionsInput.ready(note: "", selected: false, source: console + "?hl=ja", regions: "JP")
              && ConsoleRegionsInput.problem(note: "", selected: false, source: console + "?hl=ja", regions: "JP")?.contains("URL") == true,
              "クエリ付きのURLは理由を言う")
        check(ConsoleRegionsInput.problem(note: "", selected: false, source: console, regions: "JPN")?.contains("国コード") == true,
              "国コードの形式の理由")
        check(!ConsoleRegionsInput.ready(note: "", selected: false, source: "", regions: "")
              && ConsoleRegionsInput.problem(note: "", selected: false, source: "", regions: "") == nil, "まだ空のときは何も言わない")

        // 終了の通知。失敗を先に見て、次があなたの作業のときだけ「あなたの番」と言う。本文は対象の名前だけ。
        check(RunNotice.title(command: "go", failed: true, mine: true) == "途中で止まりました", "通知: 失敗が先")
        check(RunNotice.title(command: "go", failed: false, mine: true) == "あなたの番です", "通知: あなたの番")
        check(RunNotice.title(command: "go", failed: false, mine: false) == "点検とビルドが終わりました"
              && RunNotice.title(command: "build", failed: false, mine: false) == "ビルドが終わりました", "通知: 終わった作業の名前")
        check(RunNotice.body(app: "Sample", version: "1.2", build: "7") == "Sample　1.2（ビルド 7）"
              && RunNotice.body(app: "Sample", version: nil, build: nil) == "Sample"
              && RunNotice.body(app: nil, version: "1.2", build: "7") == "Launch Tower で結果を確かめてください。", "通知: 本文はアプリ名とバージョン")
        print("Release list checks passed.")
    }
}
