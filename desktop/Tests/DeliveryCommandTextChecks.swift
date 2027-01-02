import Foundation

/// 配信画面の言葉と決まりごとの確認（DeliveryCommandText.swift）。画面の組み立てに頼らない部分だけを確かめ、
/// 画面のファイルは、直した書き方に戻っていないかを文字列で確かめる。
@main
struct DeliveryCommandTextChecks {
    nonisolated(unsafe) static var failures = 0

    static func main() throws {
        checkOperationNames()
        checkStoredApprovalConfirmation()
        checkApprovalResponses()
        checkStartGuideAnswers()
        checkListReloadQueue()
        checkWorkLanes()
        try checkSoloAnswers()
        try checkWorkspaceDatabaseStamp()
        checkListLoadState()
        checkScreenshotRoute()
        try checkHandsFree()
        try checkEngineResults()
        checkStoreSaving()
        try checkScreenSources()

        if failures > 0 {
            print("DeliveryCommandTextChecks: \(failures) failure(s)")
            exit(1)
        }
        print("DeliveryCommandTextChecks: ok")
    }

    /// 質問に答えて進める画面。足りない答えは送らず、選ぶ質問を先に埋めない。
    static func checkSoloAnswers() throws {
        let data = Data(#"""
        {"solo":{"app":"a","name":"A","release":"a/ios/1.1/2/production","version":"1.1","build":"2","phase":"begin","headline":"h",
        "problems":[],"waiting":[],"approval":null,"later":3,"can_run":false,"questions":[
        {"id":"look","kind":"choice","title":"t","ask":"q","how":"","link":"javascript:x","evidence":[],"note_for":["problem"],"stamp":"s1",
         "options":[{"value":"ok","label":"はい"},{"value":"problem","label":"いいえ"}],"points":[{"id":"p1","label":"x"},{"id":"p2","label":"y"}],"problem":false,"fix":""},
        {"id":"version","kind":"text","title":"t","ask":"q","how":"","link":"https://example.com","evidence":[],"note_for":[],"stamp":"s2",
         "options":[],"points":[],"problem":false,"fix":"","value":"1.1"}]}}
        """#.utf8)
        guard let sheet = try JSONDecoder().decode(SoloResponse.self, from: data).solo else { return expect(false, "solo: decodes") }
        let look = sheet.questions[0]
        var answers = SoloAnswers.opening(sheet.questions)
        expect(answers["look"] == nil && answers["version"]?.value == "1.1", "solo: a choice is never filled in for the person")
        expect(look.page == nil && sheet.questions[1].page != nil, "solo: only https pages open")
        answers["look"] = SoloAnswer(value: "ok", points: ["p1"])
        expect(!answers["look"]!.complete(look), "solo: every point is looked at before an OK")
        expect(SoloAnswers.json(answers, for: sheet.questions) == #"{"version":{"note":"","points":[],"stamp":"s2","value":"1.1"}}"#, "solo: an unfinished answer is not sent")
        expect(SoloAnswers.next(after: 1, in: sheet.questions, answers: answers) == 0, "solo: returns to the unfinished question")
        answers["look"] = SoloAnswer(value: "problem")
        expect(!answers["look"]!.complete(look), "solo: a problem needs its reason")
        answers["look"]?.note = "写真がずれる"
        expect(answers["look"]!.complete(look) && SoloAnswers.next(after: 0, in: sheet.questions, answers: answers) == nil, "solo: all answered")
        answers["look"] = SoloAnswer(value: "maybe", note: "x", points: ["p1", "p2"])
        expect(!answers["look"]!.complete(look), "solo: only an offered choice counts")
        expect(SoloAnswers.json([:], for: sheet.questions) == nil, "solo: nothing to send")
        var many = SoloAnswer()
        many.toggle("health"); many.toggle("none")
        expect(many.value == "none", "solo: none stands alone")
        many.toggle("usage"); many.toggle("health")
        expect(many.value == "health,usage", "solo: any number of boxes")
        var notes = SoloAnswer(value: "・自分で書いた文")
        notes.add("・不具合を直しました。"); notes.add("・不具合を直しました。")
        expect(notes.value == "・自分で書いた文\n・不具合を直しました。", "solo: an offered sentence is added once")
        expect(WorkLane.key(["solo", "a", "--run"]) == WorkLane.key(["go", "a"]) && WorkLane.key(["solo", "a/ios/1.1/2/production"]) == "a",
               "solo: shares the app's lane")
    }

    /// 履歴に内部の操作名を出さない。
    static func checkOperationNames() {
        expect(DeliveryCommandText.operationTitle("submit") == "審査に提出", "names: submit")
        expect(DeliveryCommandText.operationTitle("authorization-submit") == "審査に提出するための承認", "names: authorization-submit")
        expect(DeliveryCommandText.operationTitle("authorization-publish") == "本番公開の承認", "names: authorization-publish")
        expect(DeliveryCommandText.operationTitle("resume-upload_build") == "自動でできる作業", "names: resume-*")
        for action in ["store-status", "submit", "publish", "upload-build", "play-edit", "build", "authorization-submit",
                       "authorization-publish", "listing-draft", "review-draft", "review-watch", "rejection-note", "resume-build"] {
            let title = DeliveryCommandText.operationTitle(action)
            expect(title != action && !title.contains("-"), "names: \(action) has a screen name (\(title))")
        }
        expect(DeliveryCommandText.operationStatus("approved") == "承認を保存済み", "status: approved")
        expect(DeliveryCommandText.operationStatus("unknown") == "結果未確定", "status: unknown")
    }

    /// 掲載画像の手順は 撮影 → 加工 → 目視 → 取り込み の順。位置は照合の状態だけから言い、言えないときは言わない。
    static func checkScreenshotRoute() {
        expect(ScreenshotRoute.steps.map(\.title) == ["撮影", "加工", "目視", "取り込み"], "route: order")
        expect(ScreenshotRoute.steps.first { $0.key == "look" }?.owner == "owner", "route: looking is the person's")
        expect(!ScreenshotRoute.summary(checkState: "pending").contains("撮影から"), "pack cannot prove whether photos exist")
        expect(ScreenshotRoute.command("look", releaseID: "demo", platform: "ios", stale: true).contains("--record-only --reviewed"), "review is separate from import")
        let id = "demo/ios/1.0.0/1/production"
        expect(ScreenshotRoute.command("import", releaseID: id, platform: "ios", stale: true).hasSuffix("--replace-stale"),
               "route: a stale pack is replaced")
        expect(!ScreenshotRoute.command("import", releaseID: id, platform: "ios", stale: false).contains("--reviewed"),
               "route: the shown import is the plan; --reviewed comes after looking")
        expect(ScreenshotRoute.command("shoot", releaseID: id, platform: "android", stale: false).contains("--platform android"),
               "route: android shots name the platform")
        expect(ScreenshotRoute.command("compose", releaseID: id, platform: "ios", stale: false).contains("screenshot-compose render \(id)"),
               "route: composing names the release")
        for step in ScreenshotRoute.steps {
            expect(!ScreenshotRoute.command(step.key, releaseID: id, platform: "ios", stale: false).isEmpty, "route: \(step.key) has a command")
        }
    }

    static func checkApprovalResponses() {
        let id = "demo/ios/1/7/production"
        for action in ["submit", "publish"] {
            let preview = [action, id]
            expect(DeliveryCommandText.unresolvedApproval(preview) == nil, "approval: a preview never reports a possible send")
            for suffix in [["--approve", "x"], ["--use-approval"]] {
                let problem = DeliveryCommandText.unresolvedApproval(preview + suffix) ?? ""
                expect(problem.contains("送信結果は未確認") && problem.contains("送り直さず") && !problem.contains("送信もしていません"),
                       "approval: an unreadable reply to a send does not deny sending")
            }
            for state in ["confirmation_required", "approval_changed"] {
                expect(DeliveryCommandText.acceptsApprovalRequest(preview, state: state) == (state == "confirmation_required"),
                       "approval: previews never claim a previous approval changed")
                expect(DeliveryCommandText.acceptsApprovalRequest(preview + ["--use-approval"], state: state),
                       "approval: a saved approval may be missing or outdated")
                for suffix in [["--approve", "x"], ["--withdraw-approval"], ["--save-approval", "x"], ["--use-approval", "x"]] {
                    expect(!DeliveryCommandText.acceptsApprovalRequest(preview + suffix, state: state),
                           "approval: a reply after \(suffix[0]) must not trigger a second approval")
                }
            }
        }
        let scopes = ["upload": "u", "draft": "d", "build_selection": "d"]
        let approve = ["apple-screen", id, "--approve", "x"]
        let cancel = ["apple-screen", id, "--withdraw"]
        let saved = Data(#"{"apple_screen":{"next":"submission","hold":"","active":true,"automatic":false,"scopes":{"upload":"u","draft":"d","build_selection":"d"}}}"#.utf8)
        let withdrawn = Data(#"{"apple_screen":{"next":"approval","hold":"未提出を確認","active":true,"automatic":false,"scopes":{"upload":"u","draft":"d","build_selection":"d"}}}"#.utf8)
        expect(DeliveryCommandText.screenApprovalRecorded(approve, response: saved, scopes: scopes)
               && DeliveryCommandText.screenApprovalRecorded(cancel, response: withdrawn, scopes: scopes),
               "approval: screen approval and withdrawal have different completed steps")
        expect(!DeliveryCommandText.screenApprovalRecorded(approve, response: withdrawn, scopes: scopes)
               && !DeliveryCommandText.screenApprovalRecorded(cancel, response: saved, scopes: scopes)
               && !DeliveryCommandText.screenApprovalRecorded(approve, response: saved, scopes: ["upload": "different"]),
               "approval: a mismatched step or target never confirms a change")
        for command in [approve, cancel] {
            expect(!DeliveryCommandText.screenApprovalRecorded(command, response: Data("{}".utf8), scopes: scopes),
                   "approval: an empty screen reply never confirms a change")
        }
    }

    /// 保存した承認で送る前の確認は、アプリ名・版・送信先を示し、確認した後にだけ --use-approval を渡す。
    static func checkStoredApprovalConfirmation() {
        let submit = StoredApprovalConfirmation(releaseID: "demo/ios/1.2.0/34/production", action: "submit", app: "デモ",
                                                version: "1.2.0", build: "34", platform: "ios", platformTitle: "iPhone・iPad")
        expect(submit.arguments == ["submit", "demo/ios/1.2.0/34/production", "--use-approval"], "confirm: submit arguments")
        expect(submit.message.contains("デモ") && submit.message.contains("1.2.0") && submit.message.contains("ビルド 34"),
               "confirm: app, version and build are shown (\(submit.message))")
        expect(submit.message.contains("App Storeの審査"), "confirm: the destination is the review (\(submit.message))")
        expect(submit.title == "保存した承認で審査に提出しますか？" && submit.confirmLabel == "審査に提出", "confirm: submit wording")
        let publish = StoredApprovalConfirmation(releaseID: "demo/android/1.2.0/34/production", action: "publish", app: "デモ",
                                                 version: "1.2.0", build: "34", platform: "android",
                                                 platformTitle: "Google Play · 本番")
        expect(publish.arguments == ["publish", "demo/android/1.2.0/34/production", "--use-approval"], "confirm: publish arguments")
        expect(publish.message.contains("Google Playでの本番公開"), "confirm: the destination is production (\(publish.message))")
        expect(publish.title.contains("公開") && publish.confirmLabel == "公開する", "confirm: publish wording")
        expect(submit.id != publish.id, "confirm: distinct ids")
    }

    /// 「未記入」を選んだ問いと、まだ触っていない問いを分ける。
    static func checkStartGuideAnswers() {
        let defaults: [(key: String, value: String?)] = [
            (key: "pages_place", value: "github_pages"), (key: "distribution", value: "worldwide"), (key: "name", value: nil),
            (key: "data_types", value: "identifiers,usage"), (key: "regulated", value: "vpn"),
        ]
        // Bundle IDと同じSKUだけが、Bundle IDの変更に付いていく。
        expect(StartGuideAnswers.answering("bundle", "com.example.b", in: ["sku": "com.example.a"], bundle: "com.example.a")
               == ["bundle": "com.example.b", "sku": "com.example.b"], "answers: a SKU that equals the bundle ID follows it")
        expect(StartGuideAnswers.answering("bundle", "com.example.c", in: ["bundle": "com.example.b", "sku": "com.example.b"], bundle: "com.example.a")
               == ["bundle": "com.example.c", "sku": "com.example.c"], "answers: the SKU follows an unsaved bundle ID too")
        expect(StartGuideAnswers.answering("bundle", "com.example.b", in: ["sku": "timer"], bundle: "com.example.a")
               == ["bundle": "com.example.b", "sku": "timer"], "answers: a SKU the person chose stays")
        expect(StartGuideAnswers.answering("name", "Timer", in: [:], bundle: nil) == ["name": "Timer"], "answers: other keys change alone")
        expect(StartGuideAnswers.followingAgain(["sku": "com.example.a"], follows: true, bundle: "com.example.a") == [:]
               && StartGuideAnswers.followingAgain(["sku": "com.example.a"], follows: false, bundle: "com.example.a") == ["sku": "com.example.a"]
               && StartGuideAnswers.followingAgain(["sku": "timer"], follows: true, bundle: "com.example.a") == ["sku": "timer"],
               "answers: a SKU put back to the bundle ID is not sent as the person's own")
        // 命名規則から作り直しても、規則を戻しても、前に作ったAndroidのIDを残さない。
        let first = StartGuideAnswers.naming(["bundle": "io.github.hana-ko.t", "package_name": "io.github.hana_ko.t"], in: ["name": "T"], bundle: "com.example.t")
        expect(StartGuideAnswers.undoing(first.named, in: first.answers) == ["name": "T"], "naming: undone as a whole")
        var own = first.answers
        own["package_name"] = "com.example.own"
        expect(StartGuideAnswers.undoing(first.named, in: own) == ["name": "T", "package_name": "com.example.own"], "naming: a value typed after stays")
        let typed = StartGuideAnswers.naming(["bundle": "apps.h.t"], in: ["bundle": "com.example.b", "sku": "com.example.b"], bundle: "com.example.t")
        expect(typed.answers["sku"] == "apps.h.t" && StartGuideAnswers.undoing(typed.named, in: typed.answers) == ["bundle": "com.example.b", "sku": "com.example.b"],
               "naming: the values before it come back, the SKU too")
        let untouched = StartGuideAnswers.encode([:], defaults: defaults)
        expect(untouched == ["pages_place": "github_pages", "distribution": "worldwide"], "answers: untouched questions take the default (\(untouched))")
        let blank = StartGuideAnswers.encode(["pages_place": "", "distribution": ""], defaults: defaults)
        expect(blank.isEmpty, "answers: a chosen 未記入 is not replaced by the default (\(blank))")
        let mixed = StartGuideAnswers.encode(["pages_place": "", "distribution": "list", "name": "デモ"], defaults: defaults)
        expect(mixed == ["distribution": "list", "name": "デモ"], "answers: given values are sent as they are (\(mixed))")
        expect(StartGuideAnswers.blanked(["a": "", "b": "x"], keys: ["a", "b", "c"]) == ["a"], "answers: blanked review rows")
        let declarations = Array(defaults.suffix(2))
        expect(StartGuideAnswers.encode(["tracking": "no"], defaults: declarations) == ["tracking": "no"],
               "answering another question does not confirm a detection")
        let selected = ["data_types": "usage", "regulated": "none"]
        expect(StartGuideAnswers.encode(selected, defaults: declarations) == selected, "only the chosen answers are saved")
        for item in declarations {
            guard let value = item.value else { expect(false, "missing test declaration"); continue }
            let suggested = StartGuideAnswers.suggestion(key: item.key, value: item.value, correcting: false)
            expect(suggested == value, "the detected list is offered separately")
            expect(StartGuideAnswers.suggestion(key: item.key, value: item.value, correcting: true) == nil,
                   "a saved declaration being corrected is not a detection")
            expect(StartGuideAnswers.encode([item.key: suggested ?? ""], defaults: declarations) == [item.key: value],
                   "adopting one list explicitly does not adopt the other")
        }
    }

    /// 実行中に来た一覧の読み直しは捨てず、終わった後に1回だけ行う。
    static func checkListReloadQueue() {
        var queue = ListReloadQueue()
        expect(queue.request(whileBusy: false) && !queue.queued, "reload: runs now when idle")
        expect(!queue.request(whileBusy: true) && queue.queued, "reload: queued while busy")
        expect(!queue.request(whileBusy: true), "reload: queued again while busy")
        expect(queue.take(), "reload: the queued reload runs after the work")
        expect(!queue.take(), "reload: two requests become one reload")
    }

    /// 違うアプリの作業は同時に進め、同じアプリの作業は1件ずつにする。
    static func checkWorkLanes() {
        let a = "a/ios/1.0/1/production"
        for arguments in [["go", "a", "--wait", "120"], ["resume", a, "--store"], ["submit", a, "--approve", "x"],
                          ["start", "--app", "a", "--missing"]] {
            expect(WorkLane.key(arguments) == "a", "lane: \(arguments[0]) belongs to its app")
        }
        for arguments in [["prepare"], ["register", "/tmp/a/profile.json"], ["release", "/tmp/a/r.json"]] {
            expect(WorkLane.key(arguments) == WorkLane.shared, "lane: \(arguments[0]) names no app")
        }
        expect(WorkLane.key(["list"]) == WorkLane.list, "lane: reading the list")
        expect(!WorkLane.canStart("a", working: ["a"], everyApp: false), "lane: one at a time for one app")
        expect(WorkLane.canStart("b", working: ["a", WorkLane.list, WorkLane.shared], everyApp: false), "lane: another app goes on")
        expect(!WorkLane.canStart("b", working: [WorkLane.shared], everyApp: true), "lane: checking every app again holds them all")
        expect(WorkLane.canStart(WorkLane.list, working: ["a", WorkLane.shared], everyApp: true), "lane: the list can always be read")
    }

    /// 画面の外（CLI）で記録が変わったら、アプリに戻ったときに一覧を読み直す。
    static func checkWorkspaceDatabaseStamp() throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let empty = WorkspaceDatabaseStamp.read(workspace: folder)
        expect(!WorkspaceDatabaseStamp.needsReload(listed: nil, now: empty), "stamp: nothing listed yet, no reload")
        expect(!WorkspaceDatabaseStamp.needsReload(listed: empty, now: WorkspaceDatabaseStamp.read(workspace: folder)),
               "stamp: unchanged files do not reload")
        try Data("a".utf8).write(to: folder.appendingPathComponent("delivery.sqlite3"))
        let created = WorkspaceDatabaseStamp.read(workspace: folder)
        expect(WorkspaceDatabaseStamp.needsReload(listed: empty, now: created), "stamp: a created database reloads")
        try Data("ab".utf8).write(to: folder.appendingPathComponent("delivery.sqlite3-wal"))
        let logged = WorkspaceDatabaseStamp.read(workspace: folder)
        expect(WorkspaceDatabaseStamp.needsReload(listed: created, now: logged), "stamp: a write to the WAL reloads")
        // 長さが変わらない書き込みも、更新時刻で拾う（CLI が閉じるときに WAL を本体へ戻した後など）。
        let database = folder.appendingPathComponent("delivery.sqlite3")
        try FileManager.default.setAttributes([.modificationDate: Date(timeIntervalSince1970: 1_000)], ofItemAtPath: database.path)
        let before = WorkspaceDatabaseStamp.read(workspace: folder)
        try FileManager.default.setAttributes([.modificationDate: Date(timeIntervalSince1970: 2_000)], ofItemAtPath: database.path)
        expect(WorkspaceDatabaseStamp.needsReload(listed: before, now: WorkspaceDatabaseStamp.read(workspace: folder)),
               "stamp: a write that keeps the size still reloads")
    }

    /// 読めていない一覧を、空の一覧と取り違えない。
    static func checkListLoadState() {
        let reason = "配信エンジンの応答を読み取れませんでした。"
        var load = ListLoadState()
        expect(load.placeholder(hasReleases: false, hasProjects: false) == .loading, "list load: nothing is claimed while reading")
        load.failed(reason)
        expect(load.placeholder(hasReleases: false, hasProjects: false) == .unavailable(reason),
               "list load: a failed first read is not an empty list")
        expect(load.placeholder(hasReleases: false, hasProjects: true) == .unavailable(reason),
               "list load: Mac projects do not hide the failure")
        load.succeeded()
        expect(load.failure == nil && load.placeholder(hasReleases: false, hasProjects: false) == .empty,
               "list load: empty only after a read")
        expect(load.placeholder(hasReleases: false, hasProjects: true) == .choose, "list load: Mac projects to choose from")
        load.failed(reason)
        expect(load.placeholder(hasReleases: true, hasProjects: false) == .choose,
               "list load: releases read before stay on screen")
        expect(load.placeholder(hasReleases: false, hasProjects: false) == .unavailable(reason),
               "list load: a failed reload of an empty list is not empty either")
        // 読み直せなかった知らせは、この1つの文だけ。操作の後の読み直しなら、操作が済んだことも言う。
        expect(load.staleNotice == "一覧を読み直せませんでした。表示しているのは、前に読み込んだ一覧です。\n" + reason,
               "list load: a failed reload is said once, with its reason")
        load.failed(reason, afterWork: true)
        expect(load.staleNotice?.hasPrefix("操作は終わりましたが、一覧を読み直せませんでした。表示しているのは、前に読み込んだ一覧です。") == true,
               "list load: after an operation the notice says the operation itself finished")
        load.failed(reason)
        expect(load.afterWork, "list load: a later failed reload keeps saying the operation finished")
        load.succeeded()
        expect(load.staleNotice == nil && !load.afterWork, "list load: a good read clears the notice")
    }

    /// 自動で進める操作、画面から押せる作業、待っている間の通知。
    static func checkHandsFree() throws {
        expect(DeliveryCommandText.runLabel(["upload-build", "a/ios/1/1/production"], category: "runnable") != nil,
               "run: an upload that can run has a button")
        expect(DeliveryCommandText.runLabel(["upload-build", "a/ios/1/1/production"], category: "operator_action") == nil,
               "run: a step that waits for something has no button")
        expect(DeliveryCommandText.runLabel(["resume", "a/ios/1/1/production", "--store"], category: "store_wait") != nil,
               "run: a store read can always be pressed")
        for action in ["submit", "publish", "approval-packet"] {
            expect(DeliveryCommandText.runLabel([action, "x"], category: "runnable") == nil, "run: \(action) goes through the packet")
        }
        expect(DeliveryCommandText.sendingResult("submit", state: "received") != nil
               && DeliveryCommandText.sendingResult("draft", state: "received") == nil, "run: only sending has its own result line")

        expect(HandsFreeRun.app(of: "myapp/ios/1.0/1/production") == "myapp", "go: the app comes from the release ID")
        expect(HandsFreeRun(app: "myapp", name: "App", toStore: false).arguments == ["go", "myapp"], "go: nothing goes to the store")
        expect(HandsFreeRun(app: "myapp", name: "App", toStore: true).arguments == ["go", "myapp", "--to-store", "--draft-only"], "go: drafts on request")
        let target = "myapp/ios/1.0/1/production"
        let draft = HandsFreeRun(app: "myapp", name: "App", toStore: true, targets: [target])
        expect(draft.arguments.suffix(2) == ["--expected-release", target] && draft.scope.contains("ビルド 1"), "scope matches submitted list")
        expect(HandsFreeRun.message.contains("審査への提出・公開はしません"), "draft scope is explicit")

        let report = try JSONDecoder().decode(GoReport.self, from: Data(#"""
        {"state":"in_progress","app":"a","releases":[{"id":"a/ios/1/1/production","progress":[
          {"check":"source","outcome":"checked"},
          {"check":"build","outcome":"unconfirmed","message":"ビルドできません","log":"/tmp/build.log"}]}],
         "left":{"person":[{"code":"account","title":"契約","optional":false},{"code":"x","title":"任意","optional":true}],
                 "agent":[{"code":"metadata","title":"紹介文","optional":false}],"store":[]},
         "unanswered":[{"key":"k","title":"質問"}]}
        """#.utf8))
        expect(report.log == "/tmp/build.log", "go: the build log is found")
        expect(report.summary.contains("止まった作業") && report.summary.contains("ビルドできません"), "go: a stopped step is named")
        expect(report.summary.contains("あなたの作業 1件: 契約") && report.summary.contains("AIアシスタントの作業 1件: 紹介文"),
               "go: what is left is divided by who does it")
        let setup = try JSONDecoder().decode(GoReport.self, from: Data(#"""
        {"left":{"person":[{"code":"mac_setup","title":"証明書","why":"署名に使います。","do":"＋から選ぶ。","optional":false}]}}
        """#.utf8))
        expect(setup.summary.contains("先に用意するもの: 証明書\n署名に使います。\n手順: ＋から選ぶ。"),
               "go: what signing needs is explained with its steps")
        expect(!report.summary.contains("任意") && !report.summary.contains("ストアの処理待ち"), "go: optional and empty groups are left out")
        // 1行目は次の一手。内部のIDは出さず、見ているバージョンと同じなら名前も省く。
        func first(_ text: String) -> String { String(text.split(separator: "\n").first ?? "") }
        expect(first(report.summary) == "ios　1（ビルド 1）・production　止まった作業　ビルドできません"
               && !report.summary.contains("a/ios/1/1/production"), "go: a stopped step names the version without its internal ID")
        expect(first(report.summary(viewing: "a/ios/1/1/production")) == "止まった作業　ビルドできません",
               "go: the version being viewed is not named again")
        expect(first(report.summary(viewing: "a/android/1/1/closed", name: { _ in "A　Google Play　1（ビルド 1）" }))
               == "A　Google Play　1（ビルド 1）　止まった作業　ビルドできません", "go: another version is named in the screen's words")
        // 止まっていない作業（順番前、あなたの番）は「止まった作業」と呼ばない。残った作業はアプリ全体の一覧なので、
        // その先頭を1行目で「次は」と言わない（見ているバージョンの題名の次の一手と食い違う）。件数の行で伝える。
        let waiting = try JSONDecoder().decode(GoReport.self, from: Data(#"""
        {"releases":[{"id":"a/android/1/3/closed","stops":["対象ビルドのテスト配信が未確認です。"],"progress":[{"check":"source","outcome":"checked"}]}],
         "left":{"person":[{"code":"x","title":"任意","optional":true},{"code":"distribution","title":"テスト配信","optional":false}],
                 "agent":[{"code":"metadata","title":"紹介文","optional":false}]}}
        """#.utf8))
        expect(first(waiting.summary) == "自動でできるところまで進めました。" && !waiting.summary.contains("止まった作業")
               && !waiting.summary.contains("次は") && waiting.summary.contains("あなたの作業 1件: テスト配信")
               && !waiting.summary.contains("a/android"), "go: a step that only waits is not a stop, and is not called the next step")
        let agent = try JSONDecoder().decode(GoReport.self, from: Data(#"""
        {"left":{"person":[],"agent":[{"code":"metadata","title":"紹介文","optional":false}]}}
        """#.utf8))
        expect(first(agent.summary) == "自動でできるところまで進めました。" && !agent.summary.contains("次は")
               && agent.summary.contains("AIアシスタントの作業 1件: 紹介文"), "go: the agent's work is counted, not called the next step")
        // iOS と Android があるアプリ: 残った作業の先頭が別のバージョンのものでも、見ているバージョンの上で「次は」と言わない。
        let twoVersions = try JSONDecoder().decode(GoReport.self, from: Data(#"""
        {"releases":[{"id":"a/ios/1/1/production","progress":[{"check":"source","outcome":"checked"}]},
                     {"id":"a/android/1/1/closed","progress":[{"check":"source","outcome":"checked"}]}],
         "left":{"person":[{"code":"account","title":"アカウント・権限","optional":false}],
                 "agent":[{"code":"metadata","title":"紹介文を用意する","optional":false}]}}
        """#.utf8))
        expect(first(twoVersions.summary(viewing: "a/ios/1/1/production")) == "自動でできるところまで進めました。"
               && !twoVersions.summary(viewing: "a/ios/1/1/production").contains("次は"),
               "go: the first line does not name another version's work as the next step")
        // 署名に要るものだけが残るときも、1行目にその題が出る（シンプル表示は1行目だけを出す）。
        expect(first(setup.summary) == "先に用意するもの: 証明書"
               && setup.summary.components(separatedBy: "先に用意するもの: 証明書").count == 2, "go: what signing needs leads, once")
        let held = try JSONDecoder().decode(GoReport.self, from: Data(#"{"build_held":"指摘が残っているので、ビルドを見送りました。"}"#.utf8))
        expect(held.summary == "指摘が残っているので、ビルドを見送りました。", "go: a held build is the first line, once")
        let nothing = try JSONDecoder().decode(GoReport.self, from: Data(#"{"left":{"store":[{"code":"review","title":"審査","optional":false}]}}"#.utf8))
        expect(first(nothing.summary) == "自動でできるところまで進めました。", "go: nothing left for a person or an agent")
        expect(GoReport.scope("a/ios/1.0/7/production") == "ios　1.0（ビルド 7）・production" && GoReport.scope("odd") == "odd",
               "go: an ID is shown as platform, version, build and track")

        var reading = StoreWatch.Reading()
        let now = Date()
        expect(!reading.record("a", previous: "a", at: now), "watch: unchanged")
        expect(!reading.record(nil, previous: "a", at: now) && reading.success == now && reading.failure == now, "watch: failure keeps success")
        expect(reading.record("b", previous: "b", at: now) && reading.failure == nil, "watch: new reason after failure")
        expect(StoreWatch.body("app/android/1/12/closed").contains("12") &&
               StoreWatch.body("app/android/1/12/closed") != StoreWatch.body("app/android/1/12/production"), "watch: build and track")
        expect(StoreWatch.notice(app: "A", version: "1", before: "審査中", after: "公開済み") == "A 1: 公開済み", "watch: a change is told")
        expect(StoreWatch.notice(app: "A", version: "1", before: "審査中", after: "審査中") == nil, "watch: no change, no notice")
    }

    /// 配信エンジンが足した結果（ストアに書いたこと、公開済みの版、アプリのフォルダ、やり直し）を、文にして出す。
    static func checkEngineResults() throws {
        func first(_ text: String) -> String { String(text.split(separator: "\n").first ?? "") }
        let id = "a/ios/1/1/production"
        // ストアへの書き込みの結果は、残りの作業より前に出す。見ている版だけなら名前を省く。
        let wrote = try JSONDecoder().decode(GoReport.self, from: Data(#"""
        {"state":"in_progress","releases":[{"id":"a/ios/1/1/production","store_written":["ビルド 1 は送信済みです。","掲載の下書きを保存しました。"],
          "progress":[{"check":"apple_draft","outcome":"draft_verified","skipped":["review_notes"]}]}],
         "left":{"person":[{"code":"account","title":"契約","optional":false}],"agent":[],"store":[]},
         "skipped_published":["a/ios/0.9/7/production"]}
        """#.utf8))
        let text = wrote.summary(viewing: id)
        let lines = text.components(separatedBy: "\n")
        expect(lines.first == "自動でできるところまで進めました。", "results: the first line says what this run did")
        expect(lines.dropFirst().first == "ストアへの書き込み: ビルド 1 は送信済みです。掲載の下書きを保存しました。",
               "results: what was written to the store comes before what is left (\(text))")
        expect((lines.firstIndex { $0.hasPrefix("ストアへの書き込み") } ?? 99) < (lines.firstIndex { $0.hasPrefix("あなたの作業") } ?? -1),
               "results: written lines precede the counts")
        expect(wrote.summary(viewing: "a/android/1/1/closed", name: { _ in "A　iPhone　1（ビルド 1）" })
                .contains("A　iPhone　1（ビルド 1）　ストアへの書き込み: "), "results: another version is named")
        // 文を出す版が決まっていないとき（nil）は、どの版のことかを必ず言う。
        expect(wrote.summary(viewing: nil, name: { _ in "A　iPhone　1（ビルド 1）" })
                .contains("A　iPhone　1（ビルド 1）　ストアへの書き込み: "), "results: without a version to show it on, the version is named")
        // 送ったかもしれない審査への提出: 配信エンジンの文をそのまま出す。見出しで「書いた」と言い切らず、
        // この画面の言葉で「提出していません」とも足さない。
        let doubt = try JSONDecoder().decode(GoReport.self, from: Data(#"""
        {"state":"unconfirmed","releases":[{"id":"a/ios/1/1/production",
          "store_written":["審査への提出を送った可能性があります。送り直さず、ストアで確かめてください。"],
          "progress":[{"check":"submit","outcome":"unconfirmed","message":"ストアの読み戻しに失敗しました。"}]}],
         "left":{"person":[],"agent":[],"store":[]}}
        """#.utf8)).summary(viewing: id)
        expect(doubt.contains("ストアへの書き込み: 審査への提出を送った可能性があります。送り直さず、ストアで確かめてください。")
               && !doubt.contains("提出していません") && !doubt.contains("ストアに書いたこと"),
               "results: a submission that may have been sent is not said as written, nor as not submitted (\(doubt))")
        expect(lines.last == "公開を確認済みのバージョン 1件は、対象から外しました。" && !text.contains("0.9/7"),
               "results: published versions left out are counted, without their IDs")
        expect(wrote.releases?.first?.progress?.first?.skipped == ["review_notes"] && wrote.releases?.first?.progress?.first?.check == "apple_draft",
               "results: the new keys of a progress row are read")
        // 古い出力（足したキーが無い）も読める。
        let old = try JSONDecoder().decode(GoReport.self, from: Data(#"{"releases":[{"id":"a/ios/1/1/production","progress":[{"outcome":"checked"}]}]}"#.utf8))
        expect(old.releases?.first?.store_written == nil && old.skipped_published == nil && !old.summary.contains("ストアへの書き込み"),
               "results: an answer without the new keys still reads")
        // 公開を確認済みのバージョンだけのアプリ。コマンド名（update）は出さない。
        let done = try JSONDecoder().decode(GoReport.self, from: Data(#"""
        {"state":"complete","releases":[],"left":{"person":[],"agent":[],"store":[]},"skipped_published":["a/ios/1/1/production"],
         "next":"公開を確認済みのバージョンだけです。進める作業はありません。次のバージョンは update で追加してください。"}
        """#.utf8))
        expect(done.summary.hasPrefix("公開を確認済みのバージョンだけです。") && done.summary.contains("「次のバージョンを準備…」")
               && !done.summary.contains("update") && !done.summary.contains("自動でできるところまで"),
               "results: an app with only published versions says so (\(done.summary))")
        // アプリのフォルダが無いとき: 全部の版が同じ理由で止まる。1つの版の名前を付けず、理由を1回だけ出す。
        let folder = try JSONDecoder().decode(GoReport.self, from: Data(#"""
        {"state":"unconfirmed","releases":[
          {"id":"a/ios/1/1/production","progress":[{"check":"app_folder","outcome":"unconfirmed","message":"アプリのフォルダが見つかりません。フォルダを戻す。"}]},
          {"id":"a/android/1/1/closed","progress":[{"check":"app_folder","outcome":"unconfirmed","message":"アプリのフォルダが見つかりません。フォルダを戻す。"}]}],
         "left":{"person":[{"code":"app_folder","title":"アプリのフォルダを戻す","why":"アプリのフォルダが見つかりません","do":"フォルダを戻す。","optional":false}],"agent":[],"store":[]}}
        """#.utf8))
        expect(first(folder.summary(viewing: "x")) == "止まった作業　アプリのフォルダが見つかりません。フォルダを戻す。"
               && folder.summary.components(separatedBy: "アプリのフォルダが見つかりません。").count == 2
               && folder.summary.contains("あなたの作業 1件: アプリのフォルダを戻す"),
               "results: a missing app folder leads once, for every version (\(folder.summary))")
        // 途中で落ちた版: 理由が1行目、やり直しは AIエージェントの作業に数える。
        let broke = try JSONDecoder().decode(GoReport.self, from: Data(#"""
        {"releases":[{"id":"a/ios/1/1/production","store_written":["途中で止まったため、ストアへ書いたかどうかは、この結果からは分かりません。履歴で確かめてください。"],
          "progress":[{"check":"resume","outcome":"unconfirmed","message":"処理が時間内に終わりませんでした。","error":"TimeoutExpired"}]}],
         "left":{"person":[],"agent":[{"code":"recheck","title":"このバージョンをもう一度確かめる","optional":false}],"store":[]}}
        """#.utf8))
        expect(first(broke.summary(viewing: id)) == "止まった作業　処理が時間内に終わりませんでした。"
               && broke.summary.contains("AIアシスタントの作業 1件: このバージョンをもう一度確かめる")
               && broke.summary.contains("ストアへ書いたかどうかは、この結果からは分かりません") && !broke.summary.contains("TimeoutExpired"),
               "results: a version that broke says why, what to redo, and that the store is unknown (\(broke.summary))")
        expect(!wrote.summary.contains("あとで答える質問に答える"), "results: the questions are answered from the button that exists")

        // 自動で進める対象から、公開を確認済みのバージョンを外す（配信エンジンと同じ判定）。
        // 判定は本番の発射台の「打ち上げ成功」。公開の記録があれば、工程の先頭が完了でなくなっても（ストアで次の
        // バージョンに置き換わった後など）公開済みのまま。
        expect(HandsFreeRun.isPublished(track: "production", productionFlight: "launched"), "targets: published")
        expect(!HandsFreeRun.isPublished(track: "production", productionFlight: "countdown")
               && !HandsFreeRun.isPublished(track: "closed", productionFlight: "launched")
               && !HandsFreeRun.isPublished(track: "production", productionFlight: nil)
               && !HandsFreeRun.isPublished(track: nil, productionFlight: "launched"),
               "targets: anything that cannot be read as published stays a target")
        let targets = HandsFreeRun.targets(app: "a", releases: [("a/ios/2/9/production", false), ("a/ios/1/1/production", true),
                                                                 ("a/android/2/9/closed", false), ("b/ios/1/1/production", false)])
        expect(targets == ["a/android/2/9/closed", "a/ios/2/9/production"], "targets: same app, not published, sorted (\(targets))")
    }

    /// ストアに保存する3つの操作は、対象と送り先を示す確認を挟み、結果を人の言葉で出す。
    static func checkStoreSaving() {
        let id = "a/ios/1.2/7/production"
        for action in ["draft", "upload-build", "review-draft"] {
            expect(StoreSaveConfirmation.needed([action, id]), "save: \(action) is confirmed first")
            let item = StoreSaveConfirmation(arguments: [action, id], app: "色メモ", version: "1.2", build: "7", platform: "ios",
                                             platformTitle: "iPhone・iPad")
            expect(item.arguments == [action, id] && item.title.hasSuffix("か？") && !item.confirmLabel.isEmpty,
                   "save: \(action) runs the command it showed")
            expect(item.message.contains("色メモ 1.2（ビルド 7）· iPhone・iPad") && item.message.contains("送り先: App Store Connect")
                   && item.message.hasSuffix("審査には提出しません。") && !item.message.contains(id),
                   "save: \(action) names the app, version and destination (\(item.message))")
        }
        for action in ["submit", "publish", "qa", "build", "resume", "go", "store-status"] {
            expect(!StoreSaveConfirmation.needed([action, id]), "save: \(action) is not this confirmation")
        }
        expect(!StoreSaveConfirmation.needed([]), "save: nothing to confirm without a command")
        let upload = StoreSaveConfirmation(arguments: ["upload-build", id], app: "A", version: "1", build: "7", platform: "ios", platformTitle: "iPhone")
        expect(upload.message.contains("ビルド番号は、使い直せません"), "save: an upload says the build number cannot be used again")
        let play = StoreSaveConfirmation(arguments: ["draft", "a/android/1/7/closed"], app: "A", version: "1", build: "7",
                                         platform: "android", platformTitle: "Google Play · クローズド")
        expect(play.message.contains("送り先: Google Play") && play.message.contains("確定はしない"), "save: Play is named, and nothing is committed")

        func result(_ action: String, _ json: String) -> String? { DeliveryCommandText.storeResult(action, response: Data(json.utf8)) }
        let verified = result("upload-build", #"{"state":"build_verified","build":"7","remote":{"state":"PREPARE_FOR_SUBMISSION"}}"#) ?? ""
        expect(verified.contains("ストアで確かめました") && verified.contains("この操作では、審査に提出していません"), "result: a verified build")
        expect(result("upload-build", #"{"state":"processing","build":"7"}"#)?.contains("処理が終わるのを待っています") == true, "result: a build being processed")
        let whole = result("draft", #"{"state":"draft_verified","localizations":["ja"],"screenshots":3}"#) ?? ""
        expect(whole.hasPrefix("紹介文と画像の下書きをストアに保存し、読み戻して確かめました。") && !whole.contains("項目"), "result: a whole draft")
        let partial = result("draft", #"""
        {"state":"draft_verified","screenshots":3,"skipped":[
          {"item":"review_contact","reason":"認証ランナー経由で環境変数に渡してください。 変数: LAUNCHTOWER_REVIEW_CONTACT_EMAIL"},
          {"item":"review_signin","reason":"x"},{"item":"release_notes","reason":"y"},{"item":"unknown_code","reason":"z"}]}
        """#) ?? ""
        // 入れ方（left_out）が無い応答（古い配信エンジン）は、今までの文のまま。
        expect(partial.hasPrefix("紹介文と画像の下書きを、一部だけストアに保存しました。")
               && partial.contains("まだ入っていない項目: 審査の連絡先、審査用のサインイン。")
               && partial.contains("ストアの画面で入力するか、AIアシスタントに頼みます。")
               && partial.contains("送っていない項目: リリースノート、ほかの項目。"),
               "result: what a draft could not send is named, with the way forward (\(partial))")
        // 入れ方が付いた応答は、その言葉で案内する。このアプリの質問に答える項目を「ストアの画面で入力」と言わない。
        let told = result("draft", #"""
        {"state":"draft_verified","skipped":[{"item":"categories","reason":"x"},{"item":"price","reason":"x"},
          {"item":"export_compliance","reason":"x"},{"item":"release_notes","reason":"y"}],
         "left_out":[{"item":"categories","title":"App Storeのカテゴリ","how":"このアプリの残りの質問で「App Storeのカテゴリ」に答える。"},
                     {"item":"price","title":"価格","how":"このバージョンの価格を決める。"},
                     {"item":"brand_new","title":"brand_new","how":"このバージョンの設定で、この項目を決める。"}],
         "message":"掲載の下書きは一部だけ保存しました。"}
        """#) ?? ""
        expect(told.hasPrefix("紹介文と画像の下書きを、一部だけストアに保存しました。")
               && told.contains("まだ入っていない項目: App Storeのカテゴリ、価格、ほかの項目。入るまで、この作業は終わりになりません。")
               && told.contains("入れ方: このアプリの残りの質問で「App Storeのカテゴリ」に答える。 このバージョンの価格を決める。")
               && told.contains("「このアプリの残りの質問」は、「詳細と操作」の「共通の回答・申告を編集…」から答えます")
               && told.contains("済んだら、もう一度下書きを保存します") && !told.contains("ストアの画面で入力するか")
               && !told.contains("brand_new")
               && told.contains("送っていない項目: 輸出コンプライアンスの回答、リリースノート。要るときは、ストアの画面で入力します。")
               && told.hasSuffix("この操作では、審査に提出していません。"),
               "result: what is left is told with the engine's own way in (\(told))")
        // 輸出コンプライアンスだけが残った下書きは、配信エンジンと同じく完了として言う。
        let exportOnly = result("draft", #"{"state":"draft_verified","skipped":[{"item":"export_compliance","reason":"x"}]}"#) ?? ""
        expect(exportOnly.hasPrefix("紹介文と画像の下書きをストアに保存し、読み戻して確かめました。")
               && !exportOnly.contains("終わりになりません") && exportOnly.contains("送っていない項目: 輸出コンプライアンスの回答。"),
               "result: export compliance alone does not keep the draft open (\(exportOnly))")
        expect(!DeliveryCommandText.requiredDraftItems.contains("export_compliance")
               && DeliveryCommandText.draftItems["version_terms"] == "公開方法", "result: the engine's rule and word")
        for raw in ["LAUNCHTOWER", "環境変数", "{", "review_contact", "state"] {
            expect(!partial.contains(raw) && !verified.contains(raw), "result: no \(raw) on the screen")
        }
        expect(result("draft", #"{"state":"uncommitted_edit_verified","edit":"e1","track":"closed","versionCode":"7"}"#)?
                .contains("まだ確定していないので、ストアの内容は変わっていません。") == true, "result: a Play edit is not committed")
        expect(result("draft", #"{"state":"console_required","console":"https://example.com"}"#)?.contains("何も送っていません") == true,
               "result: a draft that is entered on Play Console sent nothing")
        expect(result("review-draft", #"{"draft":{"id":"1"}}"#)?.contains("審査用の下書きに、このバージョンを入れました。") == true, "result: review draft")
        expect(result("store-status", #"{"remote":{"state":"WAITING_FOR_REVIEW"},"console":"https://example.com"}"#)
               == "ストアの状況を読み取りました。ストアの表示: 審査待ち（WAITING_FOR_REVIEW）", "result: the store's own word is kept beside ours")
        expect(result("store-status", #"{"remote":{"track":"closed"}}"#) == "ストアの状況を読み取りました。", "result: a reading without a state")
        expect(DeliveryCommandText.storeState("SOMETHING_NEW") == "SOMETHING_NEW", "result: an unknown store state is shown as it is")
        // 知らない形・エラー・JSON でないものは nil（画面は、結果を確かめる場所を伝える）。
        expect(result("draft", #"{"state":"brand_new"}"#) == nil && result("upload-build", "not json") == nil
               && result("draft", #"{"error":"x","state":"draft_verified"}"#) == nil && result("submit", #"{"state":"received"}"#) == nil,
               "result: an unknown answer has no sentence")
        expect(Set(DeliveryCommandText.requiredDraftItems).isSubset(of: Set(DeliveryCommandText.draftItems.keys)),
               "result: every required item has a name")

        // 承認の保存の後は、まだ送っていないことと、いつ使われるかを言う。
        let saved = DeliveryCommandText.approvalSaved("submit")
        expect(saved.contains("まだ審査に提出していません") && saved.contains("内容が変わらない限り") && saved.contains("AIアシスタント")
               && saved.contains("確認が出ます") && saved.contains("使う前なら、「その他の操作」の「保存した審査への提出の承認を取り消す…」で取り消せます。"),
               "approval: saving says it is not sent, when it is used, and how to take it back")
        let publish = DeliveryCommandText.approvalSaved("publish")
        expect(publish.contains("まだ公開していません") && !publish.contains("審査に提出")
               && publish.contains("「保存した公開の承認を取り消す…」で取り消せます。"), "approval: a saved publish approval speaks of publishing")
        // 取り消しは、確認を挟んでから。ストアには何も送らないことを、前にも後にも言う。
        let takeBack = StoredApprovalConfirmation(releaseID: id, action: "submit", app: "A", version: "1", build: "7", platform: "ios",
                                                  platformTitle: "iPhone", withdraw: true)
        let use = StoredApprovalConfirmation(releaseID: id, action: "submit", app: "A", version: "1", build: "7", platform: "ios",
                                             platformTitle: "iPhone")
        expect(takeBack.arguments == ["submit", id, "--withdraw-approval"] && use.arguments == ["submit", id, "--use-approval"]
               && takeBack.id != use.id, "withdraw: its own command, never the one that sends")
        expect(takeBack.title == "保存した審査への提出の承認を取り消しますか？" && takeBack.confirmLabel == "承認を取り消す"
               && takeBack.message.contains("A 1（ビルド 7）· iPhone") && takeBack.message.contains("ストアには何も送りません")
               && takeBack.message.contains("すでに送った操作は取り消されません") && !takeBack.message.contains("すぐにストアへ送ります")
               && use.message.contains("すぐにストアへ送ります") && use.confirmLabel == "審査に提出",
               "withdraw: the confirmation says what happens, and using an approval reads as before")
        expect(DeliveryCommandText.sends(["submit", "a", "--approve", "x"]) && DeliveryCommandText.sends(["publish", "a", "--use-approval"])
               && !DeliveryCommandText.sends(["submit", "a"]) && !DeliveryCommandText.sends(["submit", "a", "--save-approval", "x"])
               && !DeliveryCommandText.sends(["submit", "a", "--withdraw-approval"]), "failed sending: only what goes to the store")
        expect(DeliveryCommandText.failedSending("submit", recorded: nil) == "審査には提出していません。"
               && DeliveryCommandText.failedSending("publish", recorded: nil) == "公開していません。"
               && DeliveryCommandText.failedSending("submit", recorded: "rejected") == "審査への提出は完了していません。"
               && DeliveryCommandText.failedSending("publish", recorded: "rejected") == "公開は完了していません。"
               && DeliveryCommandText.failedSending("submit", recorded: "unknown")?.hasPrefix("ストアに届いたかは分かりません。") == true
               && DeliveryCommandText.failedSending("submit", recorded: "running")?.hasPrefix("ストアに届いたかは分かりません。") == true
               && DeliveryCommandText.failedSending("submit", recorded: "received") == nil, "failed sending: says what did and did not reach the store")
        let gone = DeliveryCommandText.approvalWithdrawn("submit", state: "approval_withdrawn") ?? ""
        expect(gone.contains("保存した審査への提出の承認を取り消しました。") && gone.contains("ストアには何も送っていません")
               && gone.contains("承認し直します"), "withdraw: the result says nothing was sent")
        expect(DeliveryCommandText.approvalWithdrawn("publish", state: "no_saved_approval") == "取り消す承認はありません。このバージョンの公開の承認は保存されていません。"
               && DeliveryCommandText.approvalWithdrawn("submit", state: "received") == nil
               && DeliveryCommandText.approvalWithdrawn("submit", state: nil) == nil, "withdraw: nothing to take back, and other states")
        expect(DeliveryCommandText.operationStatus("withdrawn") == "取り消し済み", "withdraw: the history says it in our words")
    }

    /// 画面と同梱ファイルが、直した書き方に戻っていないこと。
    static func checkScreenSources() throws {
        let desktop = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
        func read(_ path: String) throws -> String {
            try String(contentsOf: desktop.appendingPathComponent(path), encoding: .utf8)
        }
        let view = try read("Sources/SharedDeliveryView.swift")
        expect(view.contains("ReviewFeedbackForm(") && view.contains("\"record-rejection\", release.id") &&
               view.contains("\"--prepare\", \"--store\""), "review: record and recheck the same release without sending")
        expect(view.contains("play_publish") && view.contains("play-review-readback") &&
               view.contains("if !packetIsPlay {") && view.contains("packetReport.play_console_ready == true") && view.contains("play-publication-checks"), "Play publishing opens the console and reads back")
        expect(view.contains("PublicPagesForm(") && view.contains("\"--approved\", \"--reviewed-dir\", draft.out") &&
               view.contains("viewed != Set(draft.files.map(\\.path))"), "pages: approval requires the opened draft")
        expect(view.contains("\"pages-check\", \"--url\", urls[0], \"--url\", urls[1]") &&
               view.contains("if checked == urls") && view.contains("answer(\"pages_status\", with: \"live\""),
               "pages: recheck both addresses and keep a separate owner decision")
        expect(!view.contains("attributesOfItem"), "screen: thumbnails do not read file attributes while drawing")
        expect(!view.contains("\"--use-approval\""), "screen: stored approvals run only through the confirmation")
        expect(view.contains("StoredApprovalConfirmation(") && view.contains(".alert(storedApproval"),
               "screen: the stored approval confirmation is shown")
        // ストアに保存する3つの操作は、どの入口（メニュー・次の工程・作業の一覧）からも確認を通る。JSON を結果に出さない。
        for action in ["draft", "upload-build", "review-draft"] {
            expect(!view.contains("perform([\"\(action)\", release.id])") && view.contains("start([\"\(action)\", release.id], release: release)"),
                   "screen: \(action) runs only through the confirmation")
        }
        expect(view.contains(".alert(storeSave?.title") && view.contains("Button(runLabel) { start(command, release: release) }")
               && view.contains("start(arguments, release: release)"), "screen: every way into a store save is confirmed")
        expect(!view.contains("String(decoding: first, as: UTF8.self)") && view.contains("DeliveryCommandText.storeResult(arguments[0], response: first)"),
               "screen: a store answer is never shown as JSON")
        expect(view.contains("DeliveryCommandText.approvalSaved(arguments[0])"), "screen: saving an approval says when it is used")
        expect(view.contains("report.summary(viewing: lane.messageRelease, name:") && !view.contains("report.summary(viewing: selectedID"),
               "screen: a run's result omits the name only of the version it is shown on")
        expect(view.contains("storedApproval = confirmation(release, action: \"submit\", withdraw: true)")
               && view.contains("storedApproval = confirmation(release, action: \"publish\", withdraw: true)")
               && view.contains("DeliveryCommandText.approvalWithdrawn(arguments[0], state: decoded.state)")
               && !view.contains("perform([\"submit\", release.id, \"--withdraw-approval\"])"),
               "screen: taking an approval back goes through a confirmation, and says its result")
        // 直前の操作の名前は「承認の取り消し」。「審査に提出する内容の確認」とは出さない。
        expect(try read("Sources/JourneyRail.swift")
                .contains("if arguments.contains(\"--withdraw-approval\") { return \"承認の取り消し\" }"),
               "screen: the last operation is named as taking an approval back")
        expect(view.contains("HandsFreeRun.targets(app: app")
               && view.contains("productionFlight: item.workflow?.flight?[\"production\"]?.state"),
               "screen: published versions are left out of the hands-free run")
        // 公開ページの連絡先は、その1回の呼び出しにだけ渡す。保存する場所（UserDefaults・AppStorage）に入れない。
        if let from = view.range(of: "private struct PublicPagesForm: View {") {
            let form = String(view[from.lowerBound...])
            expect(form.contains("@State private var contact = \"\"") && form.contains("oneRunEnvironment: once")
                   && form.contains("args.first == \"pages-draft\" ? [Self.contactVariable: contactValue] : [:]"),
                   "pages: the contact is passed for one run only")
            expect(!form.contains("UserDefaults") && !form.contains("@AppStorage") && !form.contains("message = ")
                   && !form.contains("print("), "pages: the contact is not stored or logged")
        } else {
            expect(false, "pages: the form is found")
        }
        expect(view.contains("startRun(handsFree(release, toStore: false))") && !view.contains("\"--to-store\""),
               "screen: registering starts the local work, and store drafts run only through the confirmation")
        expect(!view.contains("配信エンジンを読み込めませんでした"), "screen: launch and unreadable answers are told apart")
        expect(view.contains("case .unavailable(let reason):") && view.contains("読み込みを再試行"),
               "screen: a list that could not be read offers a retry instead of the empty pad")
        expect(view.contains("listQueue.request(whileBusy: lane.busy)") && view.contains("listQueue.take()"),
               "screen: a list reload during work is queued")
        expect(view.contains("control: control") && view.contains("runningControl?.cancel()"), "screen: work can be cancelled")
        // 一覧の読み直し中に押された操作は、無言で捨てない。確定のボタンは押せなくして、シートを閉じない。
        if let from = view.range(of: "            // 同じアプリの作業中などに押された操作は始めない。"),
           let to = view.range(of: "\n        lane.busy = true\n", range: from.upperBound..<view.endIndex) {
            let dropped = String(view[from.lowerBound..<to.lowerBound])
            expect(dropped.contains("lane.message = notStarted") && dropped.contains("settled(notStarted)")
                   && dropped.contains("packetError = notStarted") && dropped.contains("return"),
                   "screen: a press that was not started says so where it was pressed")
            expect(dropped.contains("lane.message = [notStarted, lane.message]") && !dropped.contains("[lane.message, notStarted]"),
                   "screen: 'not started' comes first, because the simple view shows only the first line")
        } else {
            expect(false, "screen: a press while busy has one place that answers it")
        }
        // 待つ間にほかのアプリへ移っていたら、承認の画面を別のアプリの上に重ねない。
        expect(view.contains("guard selectedID == arguments[1], pending == nil else {"),
               "screen: an approval opens only over the version it is for")
        expect(view.contains("guard preflightID == arguments[1] else { return }") && view.contains("guard packetID == arguments[1] else { return }"),
               "screen: a late answer is not shown in a sheet that was opened for another version")
        expect(!view.contains("staleListNotes") && view.contains("listLoad.failed(failure.reason, afterWork: true)")
               && view.contains("let stale: String? = releases.isEmpty ? nil : listLoad.staleNotice"),
               "screen: a list that could not be read again is said in the notice bar only, not in the result as well")
        expect(view.contains("savingEvidence = true\n        perform(arguments, inlineReview: false, settled: { error in\n            savingEvidence = false")
               && view.contains("CancelEditingButton(dirty: dirty) { evidenceTarget = nil }\n                    .disabled(savingEvidence)"),
               "screen: the record sheet cannot be closed while its save is running, so a refusal has a place to be shown")
        expect(view.contains("stop: runningControl == nil ? nil : {\n                                cancelRunning()")
               && view.contains("Button(stopping ? \"中止しています…\" : \"中止\") { stop() }"),
               "screen: adding the next version can be stopped from its own sheet")
        expect(view.contains("if !finished, !handsFree(release, toStore: false).targets.isEmpty {"),
               "screen: hands-free buttons are not offered when no version would be a target")
        expect(HandsFreeRun.targets(app: "a", releases: [("a/ios/1.0/1/production", true)]).isEmpty,
               "targets: an app with only a published version has nothing to run")
        if let from = view.range(of: "    private var watchToggle: some View {"),
           let to = view.range(of: "    private func selectNotice", range: from.upperBound..<view.endIndex) {
            let toggle = String(view[from.lowerBound..<to.lowerBound])
            expect(!toggle.contains("自動確認なし") && toggle.contains(".launchTowerCheckID(\"watch-store\")")
                   && toggle.contains(".padding(.horizontal, 16)") && toggle.contains(".padding(.top, 8)") && !toggle.contains(".font(.caption)")
                   && toggle.contains("if !monitor.enabled {\n                    EmptyView()"),
                   "screen: the watch toggle has the bar's margins and size, and no status line while it is off without a failure")
        } else {
            expect(false, "screen: the watch toggle is found")
        }
        expect(view.contains("guard !inSimple, let step = Self.orderedSteps(release, phase: currentPhase(release)).next"),
               "screen: the simple view does not name the step a second time under the buttons")
        let pad = try read("Sources/LaunchTowerView.swift")
        expect(view.contains("launch: launched && display.kind == .done"),
               "screen: the simple view hands the published version to its own launch moment")
        expect(pad.contains("if flight.state != \"launched\", !shown.isEmpty {"),
               "screen: the launch pad under 'launched' does not repeat the title's words")
        let app = try read("Sources/LaunchTowerApp.swift")
        expect(app.contains("Self.saveProblemNotice(unsavedInput: UnsavedInput.exists, working: work.count > 0,")
               && app.contains("(unsavedInput ? \"\\n\\n終了すると、開いている画面に入力した内容は消えます。\" : \"\")")
               && app.contains("(working ? \"\\n\\n\" + runningWorkNotice(writesToStore: writesToStore) : \"\")"),
               "quit: the one confirmation for unsaved changes also says that typed input is lost and running work goes on")
        expect(view.contains("}.disabled(!confirmed || busy)\n                        Button(item.arguments[0] == \"submit\"")
               && view.contains(".tint(.launchTowerFill).disabled(!confirmed || busy)")
               && view.contains(".disabled(!ready)\n                                        .launchTowerCheckID(\"simple-review-save\")"),
               "screen: saving and sending both require confirmation and an idle screen")
        expect(DeliveryCommandText.operationStatus("needs_owner") == "本人の再承認が必要"
               && DeliveryCommandText.operationStatus("superseded") == "履歴のみ",
               "screen: distinguish an old approval and a superseded history entry")
        expect(view.contains(".sheet(item: $evidenceTarget)") && view.contains("saveEvidence([\"attest\", releaseID, evidenceCheck")
               && !view.contains("showEvidence") && view.contains("evidenceTarget = nil\n            }\n        })"),
               "screen: a record goes to the version the sheet was opened for, and the sheet closes only after it was saved")
        expect(view.contains("decoded.update?.id") && !view.contains("registered = [id]") && view.contains("finish(error)"),
               "screen: the next version is selected from the engine's answer, without starting a build")
        expect(view.contains("RunNotice.title(command: arguments[0], failed: outcome == .failed || stopped, mine: personTurn)")
               && !view.contains("自動作業が終了しました"), "screen: the finish notice names the result and the app")
        expect(view.contains("StartGuidePane(workspace: workspace, processing: sharedBusy, opening: startOpening) { added in\n                registered += added.filter { !registered.contains($0) }\n                reloadQueuedList()")
               && view.contains("startDrafts = fresh.startDrafts"),
               "screen: closing a sheet reloads the list, drafts included, without clearing the last result")

        // 画面の言葉は用語集（docs/GLOSSARY.md）に合わせる。コメントは対象外。
        // 「承認版」（公開ページの承認した版）と、ストア自身の言葉（製品版アクセス、テスト版）は残す。
        let sources = try FileManager.default.contentsOfDirectory(atPath: desktop.appendingPathComponent("Sources").path)
            .filter { $0.hasSuffix(".swift") }.sorted()
        let avoided = ["版", "自動チェック", "チェック結果", "AIエージェント", "ご本人", "案件", "ストア照合", "監査", "検査"]
        for file in sources {
            for (number, line) in try read("Sources/\(file)").components(separatedBy: "\n").enumerated() {
                let code = line.trimmingCharacters(in: .whitespaces)
                guard !code.hasPrefix("//"), code.contains("\"") else { continue }
                var shown = code.components(separatedBy: " // ")[0]
                for kept in ["承認版", "製品版", "テスト版"] { shown = shown.replacingOccurrences(of: kept, with: "") }
                for word in avoided where shown.contains(word) {
                    expect(false, "words: \(file):\(number + 1) shows 「\(word)」, which the glossary replaces")
                }
            }
        }
        let guide = try read("Sources/StoreIdsPane.swift")
        expect(!guide.contains("prompt: Text(field.key)"), "screen: a store ID field does not show its internal key")
        let missing = try read("Sources/MissingQuestionsPane.swift")
        expect(missing.contains("if preview.impacts.isEmpty { Text(\"変更が及ぶバージョンはありません。\") }"),
               "screen: a correction that reaches no version does not leave a bare heading")

        let usesDefaults = sources
            .contains { (try? read("Sources/\($0)"))?.contains("@AppStorage") == true }
        let privacy = try read("Resources/PrivacyInfo.xcprivacy")
        expect(!usesDefaults || (privacy.contains("NSPrivacyAccessedAPICategoryUserDefaults") && privacy.contains("CA92.1")),
               "privacy: @AppStorage is declared as UserDefaults (CA92.1)")

        let build = try read("build.sh")
        if let validate = build.range(of: "validate-privacy-manifest.py\" \"$here/Resources/PrivacyInfo.xcprivacy\""),
           let copy = build.range(of: "cp \"$here/Resources/PrivacyInfo.xcprivacy\" \"$privacy_dst\"") {
            expect(validate.lowerBound < copy.lowerBound, "build.sh: the privacy manifest is validated before it is copied")
            expect(build.contains("rm -f \"$privacy_dst\""), "build.sh: a failed validation removes the copy")
        } else {
            expect(false, "build.sh: privacy manifest validation and copy not found")
        }
    }

    static func expect(_ condition: Bool, _ message: @autoclosure () -> String) {
        if !condition {
            failures += 1
            print("FAIL: \(message())")
        }
    }
}
