import Foundation

/// シンプル表示に何を出すかの確認（SimpleStatus.swift）。画面の組み立てに頼らない判定だけを確かめ、
/// 画面のファイルは、決めた書き方から外れていないかを文字列で確かめる。
@main
struct SimpleStatusChecks {
    nonisolated(unsafe) static var failures = 0

    static let android = "fixture/android/1.0.12/108/internal"
    static let ios = "fixture/ios/1.0.12/108/production"

    static func main() throws {
        expect(DeliveryPractice.check.next == .decide, "practice: the owner decides after the check")
        let restored = DeliveryPractice(rawValue: DeliveryPractice.held.rawValue)
        expect(restored?.next == .corrected && restored?.next.next.display.kind == .done, "practice: resume and recheck")
        expect(DeliveryPractice.finished.next == .check, "practice: restart")
        expect(DeliveryPractice.check.entryTitle == "架空のアプリで試す", "practice: first visit")
        let payload = FlightProgress.Part(id: "payload", status: "pending", passed: 0, total: 1)
        expect(FlightProgress.spoken([payload], names: DeliveryPractice.partNames) == "残り1分野、掲載画像"
               && FlightProgress.spoken([payload]) == "残り1分野、説明と申告", "practice: only the picture is checked")
        for phase in [DeliveryPractice.decide, .held, .corrected] {
            expect(phase.entryTitle == "練習を再開する" && !phase.canAddApp, "practice: resume without starting a real app")
        }
        expect(!DeliveryPractice.check.canAddApp && restored?.display.attention != nil,
               "practice: a held problem is still open")
        expect(DeliveryPractice.finished.canAddApp && DeliveryPractice.finished.display.detail?.contains("実機") == true,
               "practice: one picture checked, other work still open")
        checkWorkingTitles()
        checkConcerns()
        checkFirstLine()
        checkWorking()
        checkTurnAndWaiting()
        checkResumedPhase()
        checkDone()
        checkLastResult()
        try checkAsk()
        checkHandoffs()
        checkStages()
        try checkQuestion()
        checkStore()
        checkWatchAndCoverage()
        checkPlainWords()
        try checkFlightProgress()
        try checkScreenSources()

        if failures > 0 {
            print("SimpleStatusChecks: \(failures) failure(s)")
            exit(1)
        }
        print("SimpleStatusChecks: ok")
    }

    static func step(_ title: String = "ビルドを作る", state: String = "ready", category: String? = "runnable",
                     reason: String = "ビルドがまだありません。", resumeWhen: String = "ビルドを作って記録する。",
                     code: String = "artifact", ask: SimpleStatus.Ask? = nil, question: SimpleStatus.Question? = nil,
                     atStore: [String] = []) -> SimpleStatus.Step {
        SimpleStatus.Step(title: title, state: state, category: category, reason: reason, resumeWhen: resumeWhen,
                          code: code, ask: ask, question: question, atStore: atStore)
    }

    static func display(release: String = android, busy: Bool = false, running: [String]? = nil, askIntake: Bool = false,
                        step: SimpleStatus.Step? = step(), fallback: String? = nil, launched: Bool = false,
                        phase: String? = "test", last: SimpleStatus.Last = .none,
                        handed: SimpleStatus.Handed? = nil, stage: SimpleStatus.Stage? = nil, store: String? = nil,
                        storeOpened: Bool = false, copiedNow: Bool = false, openAfterLaunch: Bool = false) -> SimpleStatus.Display {
        SimpleStatus.display(release: release, busy: busy, running: running, askIntake: askIntake, step: step,
                             fallback: fallback, launched: launched, phase: phase, last: last, handed: handed, stage: stage,
                             store: store, storeOpened: storeOpened, copiedNow: copiedNow, openAfterLaunch: openAfterLaunch)
    }

    /// 作業中の言葉は短い「〜中」。配信エンジンのコマンド名や引数は出さない。
    static func checkWorkingTitles() {
        expect(SimpleStatus.workingTitle(nil) == "確認中", "working: an automatic read has a plain word")
        expect(SimpleStatus.workingTitle(["go", "fixture"]) == "点検とビルド中", "working: go")
        expect(SimpleStatus.workingTitle(["go", "fixture", "--to-store"]) == "ストアの下書きを準備中", "working: go to the store")
        expect(SimpleStatus.workingTitle(["submit", ios, "--approve", "x"]) == "審査に提出中", "working: approved submit")
        expect(SimpleStatus.workingTitle(["submit", ios, "--use-approval"]) == "審査に提出中", "working: stored approval submit")
        expect(SimpleStatus.workingTitle(["publish", ios, "--approve", "x"]) == "公開中", "working: approved publish")
        expect(SimpleStatus.workingTitle(["submit", ios, "--save-approval", "x"]) == "承認を保存中", "working: saving an approval")
        expect(SimpleStatus.workingTitle(["submit", ios]) == "内容を確認中", "working: a preview sends nothing")
        expect(SimpleStatus.workingTitle(["publish", ios]) == "内容を確認中", "working: a publish preview sends nothing")
        expect(SimpleStatus.workingTitle(["resume", ios, "--store"]) == "ストアを確認中", "working: store read")
        expect(SimpleStatus.workingTitle(["resume", android, "--device-version"]) == "端末を確認中", "working: device read")
        expect(SimpleStatus.workingTitle(["resume", android, "--run"]) == "作業中", "working: resume")
        expect(SimpleStatus.workingTitle(["preflight", ios, "--store"]) == "ストアを確認中", "working: preflight with the store")
        expect(SimpleStatus.workingTitle(["preflight", ios]) == "確認中", "working: preflight")
        expect(SimpleStatus.workingTitle(["build", android]) == "ビルド中", "working: build")
        expect(SimpleStatus.workingTitle(["prepare"]) == "点検中", "working: prepare")
        expect(SimpleStatus.workingTitle(["list"]) == "読み込み中", "working: list")
        expect(SimpleStatus.workingTitle(["something-new", ios]) == "作業中", "working: an unknown command has a plain word")

        let commands = ["go", "submit", "publish", "resume", "preflight", "build", "prepare", "qa", "capture", "draft",
                        "review-draft", "upload-build", "store-status", "verify-publication", "approval-packet", "list",
                        "register", "release", "import-qa", "intake", "attest", "review-finding", "record-readback",
                        "record-test", "test-link", "something-new"]
        for command in commands {
            for extra in [[], ["--store"], ["--to-store"], ["--approve", "x"], ["--device-version"]] {
                let title = SimpleStatus.workingTitle([command, ios] + extra)
                expect(title.hasSuffix("中"), "working: \(command) \(extra) ends with 中 (\(title))")
                expect(!title.contains(command) && !title.contains("--") && !title.contains("/"),
                       "working: \(command) \(extra) shows no command text (\(title))")
            }
        }
    }

    /// 別のアプリの作業を、見ているアプリの作業として見せない。
    static func checkConcerns() {
        expect(SimpleStatus.concerns(nil, release: android), "concerns: an automatic read concerns every app")
        expect(SimpleStatus.concerns(["list"], release: android), "concerns: a list reload concerns every app")
        expect(SimpleStatus.concerns(["prepare"], release: android), "concerns: all-apps work concerns every app")
        expect(SimpleStatus.concerns(["go", "fixture"], release: android), "concerns: go names the app")
        expect(SimpleStatus.concerns(["go", "fixture", "--to-store"], release: ios), "concerns: go covers every version of the app")
        expect(!SimpleStatus.concerns(["go", "other"], release: android), "concerns: go of another app")
        expect(SimpleStatus.concerns(["build", android], release: android), "concerns: the same version")
        expect(!SimpleStatus.concerns(["build", ios], release: android), "concerns: another version")
        expect(SimpleStatus.concerns(["register", "/tmp/app.json"], release: android), "concerns: a file path names no version")
        expect(SimpleStatus.concerns(["record-test", "fixture"], release: android), "concerns: a target without a version is not excluded")
    }

    static func checkFirstLine() {
        expect(SimpleStatus.firstLine("") == nil, "first line: empty")
        expect(SimpleStatus.firstLine("\n  \n") == nil, "first line: only blanks")
        expect(SimpleStatus.firstLine("\n  ビルドできました。 \n2行目") == "ビルドできました。", "first line: trimmed first line")
        expect(SimpleStatus.firstLine("1行だけ") == "1行だけ", "first line: single line")
    }

    /// 作業中は輪と短い言葉だけ。前の結果も、止まっている理由も出さない。
    static func checkWorking() {
        let own = display(busy: true, running: ["go", "fixture"], step: step(state: "blocked"),
                          last: SimpleStatus.Last(message: "前の結果", failed: true))
        expect(own == SimpleStatus.Display(kind: .working, title: "点検とビルド中", detail: nil, attention: nil, note: nil, locked: false),
               "working: only the short word while this app's work runs")
        let reading = display(busy: true, running: nil)
        expect(reading.kind == .working && reading.title == "確認中", "working: an automatic read")

        // ほかのアプリの作業中は、このアプリの次の一手を出したまま、操作だけ止める。
        let other = display(busy: true, running: ["go", "other"], last: SimpleStatus.Last(message: "前の結果", failed: false))
        expect(other.kind == .turn && other.title == "ビルドを作る", "locked: the next step stays")
        expect(other.locked && other.note == SimpleStatus.lockedNote, "locked: says when it can be operated")
        expect(other.attention == nil, "locked: no stale failure")
    }

    static func checkTurnAndWaiting() {
        let ready = display()
        expect(ready == SimpleStatus.Display(kind: .turn, title: "ビルドを作る", detail: "ビルドを作って記録する。", attention: nil,
                                             note: nil, locked: false), "turn: title and what to do")
        let blocked = display(step: step(state: "blocked", reason: "署名の設定がありません。\n詳しい出力"))
        expect(blocked.kind == .turn && blocked.attention == "署名の設定がありません。", "turn: a blocked step says why, in one line")
        expect(blocked.detail == "ビルドを作って記録する。", "turn: a blocked step still says what to do")
        let waitingPerson = display(step: step(state: "waiting", category: "owner_action"))
        expect(waitingPerson.kind == .turn && waitingPerson.attention == nil, "turn: waiting for the person is the person's turn")

        let store = display(step: step("審査の結果を待つ", state: "waiting", category: "store_wait",
                                       reason: "審査中です。", resumeWhen: "審査が終わると、次へ進めます。"))
        expect(store == SimpleStatus.Display(kind: .waiting, title: "審査の結果を待つ", detail: "審査が終わると、次へ進めます。",
                                             attention: nil, note: nil, locked: false), "waiting: the store's turn")
        expect(SimpleStatus.turnWord(store) == "ストアの番", "waiting: only a store wait offers monitoring")

        let remaining = display(step: step("予定地域での入手を確認", state: "ready", reason: "ストアで公開を確認しました。",
                                           resumeWhen: "地域ごとに確かめる。", code: "publication"))
        expect(SimpleStatus.turnWord(remaining) == "公開の確認が残り", "turn: the list and the screen name the last check the same way")
        let japan = TimeZone(identifier: "Asia/Tokyo")!
        func last(_ state: String, _ platform: String, test: Bool, source: String, at: String = "2026-12-17T20:19:48.858598+00:00") -> String? {
            SimpleStatus.lastStore(state: state, observedAt: at, platform: platform, test: test, source: source, zone: japan)
        }
        expect(last("RELEASE_LIFECYCLE_STATE_PUBLISHED", "android", test: true, source: "console")
               == "前回のPlay Console：公開中（2026年12月18日・トラック未照合）", "last store: a copied Play record says it is unmatched")
        expect(last("MISSING_EXPORT_COMPLIANCE", "ios", test: true, source: "app_store_connect_api")
               == "前回のTestFlight：輸出コンプライアンスの回答待ち（2026年12月18日）", "last store: TestFlight is not the review")
        expect(last("PENDING_DEVELOPER_RELEASE", "ios", test: false, source: "console")
               == "前回のApp Store Connect：承認済み・あなたの公開待ち（2026年12月18日）", "last store: the store's own record")
        expect(last("SOMETHING_NEW", "ios", test: false, source: "console") == nil
               && last("IN_REVIEW", "ios", test: false, source: "console", at: "") == nil, "last store: unknown words and undated records stay out")

        let task = "確認する操作は 保存、再起動 です。"
        let instructions = "操作ごとの結果を記録する。"
        var test = step("対象端末での操作確認 · Phone", state: "waiting", category: "device_wait",
                        reason: task, resumeWhen: instructions, code: "qa")
        let tester = display(step: test)
        expect(tester.kind == .turn && SimpleStatus.turnWord(tester) == "テスターの番"
               && tester.detail == task + "\n" + instructions && tester.attention == nil,
               "tester: the named operations stay visible without enabling the store watch")
        test = step(state: "blocked", category: nil, reason: task, resumeWhen: instructions, code: "qa")
        test.owner = "tester"
        let old = display(step: test)
        expect(SimpleStatus.turnWord(old) == "テスターの番" && old.attention == task && old.detail == instructions,
               "tester: an older reply has an owner but no category, and the reason is said once")
        let failed = display(step: test, last: .init(message: "読み取り失敗", failed: true))
        expect(failed.attention == "読み取り失敗" && failed.detail?.contains(task) == true,
               "tester: a newer failure does not hide the next operation")
        expect(SimpleStatus.turnWord(display(step: step(code: "qa"))) == "あなたの番",
               "tester: a runnable automated QA command is not a tester's turn")

        let intake = display(askIntake: true, step: nil)
        expect(intake.kind == .turn && intake.title == "最初の質問に答える", "turn: the first questions")
        let intakeBeforeComplete = display(askIntake: true, step: step(state: "complete"))
        expect(intakeBeforeComplete.kind == .turn && intakeBeforeComplete.title == "最初の質問に答える",
               "turn: unanswered questions come before a finished step")

        let unknown = display(step: nil, fallback: "配信の準備をする\n2行目")
        expect(unknown.kind == .turn && unknown.title == "配信の準備をする", "turn: an older answer falls back to its own next line")
        let nothing = display(step: nil, fallback: nil)
        expect(nothing.kind == .turn && nothing.title == "状況を読み取れません", "turn: nothing to read is said plainly")
    }

    /// 「打ち上げ成功」は、公開を確認できたときだけ。公開を確認した版は、後で確認が古くなっても打ち上げ成功のまま示す
    /// （下に出る打ち上げの図・ボタンと題名を食い違わせない）。残りがあることは添え書きで伝える。
    static func checkDone() {
        let launched = display(step: step(state: "complete"), launched: true, phase: "production")
        expect(launched == SimpleStatus.Display(kind: .done, title: "打ち上げ成功", detail: "公開を確認しました。", attention: nil,
                                                note: nil, locked: false), "done: publication confirmed")
        let production = display(step: step(state: "complete"), launched: false, phase: "production")
        expect(production.kind == .done && production.title == "本番配信は完了しています", "done: production without the launch word")
        let test = display(step: step(state: "complete"), launched: false, phase: "test")
        expect(test.kind == .done && test.title == "テスト配信は完了しています", "done: test")
        let recheck = display(step: step("予定地域での入手を確認", state: "ready", category: "owner_action", code: "publication"),
                              launched: true, phase: "production")
        expect(recheck == SimpleStatus.Display(kind: .done, title: "打ち上げ成功", detail: "公開を確認しました。", attention: nil,
                                               note: nil, locked: false, publicationNote: SimpleStatus.launchedOpenNote),
               "done: a confirmed publication stays a success, and what is open again is a note")
        let recheckFailed = display(step: step(state: "blocked", code: "store_build"), launched: true, phase: "production",
                                    last: SimpleStatus.Last(message: "公開を確認できませんでした。", failed: true))
        expect(recheckFailed.title == "打ち上げ成功" && recheckFailed.attention == "公開を確認できませんでした。",
               "done: a failed recheck is the reason under the success")
        let recheckResult = display(step: step(state: "ready"), launched: true, phase: "production",
                                    last: SimpleStatus.Last(message: "ストアを読み取りました。", failed: false))
        expect(recheckResult.note == "ストアを読み取りました。" && recheckResult.publicationNote == SimpleStatus.launchedOpenNote,
               "done: the last result does not hide an open check")
        let stale = display(step: step(state: "complete"), launched: true, phase: "production",
                            last: .init(message: "読み取れません。", failed: true), openAfterLaunch: true)
        expect(stale.publicationNote == SimpleStatus.launchedOpenNote && stale.attention == "読み取れません。"
               && stale.title == launched.title && launched.publicationNote == nil, "done: a stale part and a failed read coexist")
        // テストの工程では、打ち上げの言葉にしない。最初の質問と作業中は、打ち上げ成功より先。
        let testPhase = display(step: step(state: "ready"), launched: true, phase: "test")
        expect(testPhase.kind == .turn && testPhase.title == "ビルドを作る", "done: a test phase with work left is not a launch")
        let unanswered = display(askIntake: true, step: step(state: "ready"), launched: true, phase: "production")
        expect(unanswered.title == "最初の質問に答える", "done: unanswered questions come before the success")
        let busyLaunched = display(release: ios, busy: true, running: ["verify-publication", ios], step: step(state: "ready"), launched: true,
                                   phase: "production")
        expect(busyLaunched.kind == .working && busyLaunched.title == "公開を確認中", "done: running work comes before the success")
        let notLaunched = display(step: step(state: "ready"), launched: false, phase: "production")
        expect(notLaunched.kind == .turn && notLaunched.title != "打ち上げ成功", "done: without a confirmed publication, never a success")
    }

    /// 直前の結果は、失敗なら理由として、それ以外は下の添え書きとして、1行だけ出す。
    static func checkLastResult() {
        let failed = display(last: SimpleStatus.Last(message: "ビルドに失敗しました。\n出力の末尾…", failed: true))
        expect(failed.attention == "ビルドに失敗しました。" && failed.note == nil, "last: a failure is the reason")
        let failedBlocked = display(step: step(state: "blocked", reason: "古い理由"),
                                    last: SimpleStatus.Last(message: "新しい失敗", failed: true))
        expect(failedBlocked.attention == "新しい失敗", "last: the newest failure comes before the step's reason")
        let succeeded = display(last: SimpleStatus.Last(message: "点検が終わりました。\n詳細", failed: false))
        expect(succeeded.attention == nil && succeeded.note == "点検が終わりました。", "last: a result is a quiet note")
        let silent = display(last: SimpleStatus.Last(message: nil, failed: true))
        expect(silent.attention == nil && silent.note == nil, "last: a failure without words adds nothing")
        let doneNote = display(step: step(state: "complete"), launched: true, last: SimpleStatus.Last(message: "公開を確認しました", failed: false))
        expect(doneNote.kind == .done && doneNote.note == "公開を確認しました", "last: a finished version keeps the note")
    }

    static func checkResumedPhase() {
        let problem = SimpleStatus.deviceProblem
        expect(problem("A", "A", "matches", nil) == nil, "readback: a confirmed match closes the sheet")
        expect(problem("A", "B", "matches", nil) != nil && problem("A", nil, nil, nil) != nil,
               "readback: wrong or missing device keeps the sheet")
        expect(problem("A", "A", "unconfirmed", "接続を確認") == "接続を確認"
               && problem("A", "A", "mismatch", nil) != nil && problem("A", "A", "not_installed", nil) != nil,
               "readback: preserve the reason and input for another attempt")

        let both = ["test", "production"]
        for (current, other) in [("production", "test"), ("test", "production")] {
            expect(SimpleStatus.phase(simple: true, selected: other, defaultPhase: current, available: both) == current,
                   "phase: opening the list or a notification follows the engine")
            expect(SimpleStatus.phase(simple: false, selected: other, defaultPhase: current, available: both) == other,
                   "phase: a manual choice in details still works")
            expect(SimpleStatus.phase(simple: false, selected: other, defaultPhase: current, available: both, linked: current) == current,
                   "phase: a linked record or task temporarily takes precedence over the saved selection")
            expect(SimpleStatus.phase(simple: true, selected: other, defaultPhase: current, available: both, linked: other) == current,
                   "phase: returning to the simple screen ignores the old link")
            expect(SimpleStatus.phase(simple: false, selected: other, defaultPhase: current, available: [current]) == current,
                   "phase: a removed phase is no longer selected")
        }
        func target(_ phase: String, _ stage: String, count: Int? = nil, launched: Bool = false, open: Bool = false) -> String? {
            SimpleStatus.publicationDetails(phase: phase, stage: stage, beforePublish: count, launched: launched,
                                            openAfterLaunch: open)
        }
        expect(target("production", "publish", count: 2) == "section-checks"
               && target("production", "prepare", launched: true, open: true) == "section-checks",
               "phase: unresolved checks before or after launch lead to the production checks")
        expect(target("production", "publish", launched: true) == "section-next"
               && target("production", "review") == "section-next",
               "phase: the current review or publication status remains visible")
        expect(target("production", "prepare") == nil && target("test", "test") == nil,
               "phase: a regular details switch restores the manual choice")
        expect(SimpleStatus.phase(simple: true, selected: nil, defaultPhase: nil, available: ["test"]) == "test"
               && SimpleStatus.phase(simple: true, selected: nil, defaultPhase: nil, available: both) == nil,
               "phase: an older response with one phase is unambiguous")
    }

    /// AIアシスタントに頼める作業。コピーは依頼、受領は合格の証拠にならない。
    static func checkAsk() throws {
        func labels(_ buttons: [SimpleStatus.AskButton]) -> [String] {
            buttons.map { "\($0.action.rawValue):\($0.label):\($0.main ? "main" : "quiet")" }
        }
        let both = SimpleStatus.Ask(text: "頼む文面\n\n対象の工程: 掲載原稿", folder: "/tmp/listing")
        let listing = step("ストアの紹介文", state: "blocked", category: "operator_action", reason: "== 点検 ==\n[HIGH] X",
                           resumeWhen: "紹介文の根拠を確認する。", code: "metadata", ask: both)
        expect(display(step: listing) == SimpleStatus.Display(kind: .turn, title: "紹介文を用意する", detail: SimpleStatus.askDetail,
                                                              attention: nil, note: nil, locked: false, quote: "頼む文面"),
               "ask: the work, in the screen's words, with the first line of what is copied and not the audit's raw line")
        expect(labels(SimpleStatus.askButtons(both, code: "metadata", title: "ストアの紹介文", handed: nil))
               == ["copy:頼む文面をコピー:main", "open:自分で書く:quiet"], "ask: copy the request, or do it yourself")

        let copied = display(step: listing, handed: .copied)
        expect(copied.note == SimpleStatus.copiedNote && copied.detail == nil && copied.quote == nil && copied.attention == nil,
               "ask: copying is answered once without repeating the preview and instructions")
        expect(labels(SimpleStatus.askButtons(both, code: "metadata", title: "ストアの紹介文", handed: .copied))
               == ["arrange:依頼済みと記録:main", "copy:もう一度コピー:quiet"] && copied.note?.contains("貼り付け") == false,
               "ask: after reopening do not invite pasting an unrelated clipboard")
        expect(display(step: listing, handed: .copied, copiedNow: true).note == SimpleStatus.copySuccess,
               "ask: acknowledge a fresh copy once")
        expect(labels(SimpleStatus.askButtons(both, code: "metadata", title: "ストアの紹介文", handed: .copied, copiedNow: true))
               == ["arrange:依頼済みと記録:main", "done:このバージョンを再点検:quiet"], "ask: record a request explicitly, or recheck without it")
        let opened = display(step: listing, handed: .opened)
        expect(opened.note == SimpleStatus.openedNote, "ask: explain how to finish work after opening the folder")
        expect(labels(SimpleStatus.askButtons(both, code: "metadata", title: "ストアの紹介文", handed: .opened))
               == ["done:紹介文ができた:main", "open:もう一度開く:quiet"], "ask: after opening, done is the main button")

        // 文面だけ、フォルダだけ。紹介文を自分で書くと決めている人には、文面が付かない。
        let textOnly = SimpleStatus.Ask(text: "頼む文面", folder: nil)
        expect(display(step: step("ソースコードのチェック", state: "blocked", code: "source", ask: textOnly)).quote == "頼む文面",
               "ask: a request of one line is quoted whole")
        expect(display().quote == nil, "ask: a step with no request quotes nothing")
        expect(labels(SimpleStatus.askButtons(textOnly, code: "source", title: "ソースコードのチェック", handed: nil))
               == ["copy:頼む文面をコピー:main"], "ask: without a folder there is only the request")
        expect(labels(SimpleStatus.askButtons(textOnly, code: "source", title: "ソースコードのチェック", handed: .opened))
               == ["copy:頼む文面をコピー:main"], "ask: a folder that was never offered was not opened")
        let folderOnly = SimpleStatus.Ask(text: nil, folder: "/tmp/listing")
        let own = display(step: step("ストアの紹介文", state: "blocked", category: "operator_action", code: "metadata", ask: folderOnly))
        expect(own.title == "紹介文を用意する" && own.detail == nil && own.quote == nil,
               "ask: the person who writes the text is not told to ask an assistant")
        expect(labels(SimpleStatus.askButtons(folderOnly, code: "metadata", title: "ストアの紹介文", handed: nil))
               == ["open:フォルダを開く:main"], "ask: the folder is the main button for the person who writes")
        expect(labels(SimpleStatus.askButtons(folderOnly, code: "metadata", title: "ストアの紹介文", handed: .copied))
               == ["open:フォルダを開く:main"], "ask: nothing was copied when there is no request")
        expect(labels(SimpleStatus.askButtons(folderOnly, code: "metadata", title: "ストアの紹介文", handed: .opened))
               == ["done:紹介文ができた:main", "open:もう一度開く:quiet"], "ask: the person who writes also says when it is done")

        // 中身のない ask は、頼める作業として扱わない。
        let empty = display(step: step("ストアの紹介文", state: "blocked", category: "operator_action", reason: "指摘があります。",
                                       code: "metadata", ask: SimpleStatus.Ask(text: nil, folder: nil)))
        expect(empty.title == "ストアの紹介文" && empty.attention == "指摘があります。", "ask: an empty request changes nothing")
        expect(SimpleStatus.askButtons(SimpleStatus.Ask(text: nil, folder: nil), code: "metadata", title: "x", handed: nil).isEmpty,
               "ask: an empty request has no button")

        // 直前の失敗、ほかのアプリの作業中。
        let failed = display(step: listing, last: SimpleStatus.Last(message: "点検に失敗しました。", failed: true), handed: .copied)
        expect(failed.attention == "点検に失敗しました。" && failed.note == SimpleStatus.copiedNote, "ask: a failure is still the reason")
        let result = display(step: listing, last: SimpleStatus.Last(message: "自動でできるところまで進めました。", failed: false))
        expect(result.note == "自動でできるところまで進めました。", "ask: the last result stays a quiet note until a button is pressed")
        // 直前の操作の結果の文は、押した記録の添え書きより先。再点検の結果を読めなかった文が、コピーの文に隠れない。
        let unread = display(step: listing, last: SimpleStatus.Last(message: "このバージョンの再点検の結果を確認できませんでした。", failed: false),
                             handed: .copied)
        expect(unread.note == "このバージョンの再点検の結果を確認できませんでした。", "ask: a result comes before the note of what was pressed")
        let arranged = display(step: listing, handed: .arranged)
        expect(arranged.kind == .turn && arranged.title == "成果を待っています"
               && SimpleStatus.turnWord(arranged) == "外部に依頼済み" && SimpleStatus.turnWord(copied) == "あなたの番",
               "ask: only a recorded request waits for the external result, without watching the store")
        expect(labels(SimpleStatus.askButtons(both, code: "metadata", title: "紹介文", handed: .arranged))
               == ["receive:成果を受け取った:main", "copy:もう一度コピー:quiet", "open:フォルダを開く:quiet"],
               "ask: recording receipt is the single main action while waiting")
        let received = display(step: listing, handed: .received)
        expect(received.kind == .turn && SimpleStatus.turnWord(received) == "あなたの番"
               && received.title.contains("再点検") && received.detail?.contains("ストアには何も送りません") == true,
               "ask: receipt returns the turn and does not claim the check passed")
        for via in [SimpleStatus.Handed.received, .checked] {
            let primary = SimpleStatus.askButtons(both, code: "metadata", title: "紹介文", handed: via).filter(\.main)
            expect(labels(primary) == ["done:このバージョンを再点検:main"], "ask: after receipt the check is primary")
        }
        for via in [SimpleStatus.Handed.arranged, .received, .checked] {
            let original = display(step: listing, handed: via)
            let retry = display(step: listing, last: .init(message: "操作に失敗しました。", failed: true), handed: via)
            expect(retry.attention == "操作に失敗しました。" && original.title == retry.title && original.detail == retry.detail
                   && SimpleStatus.turnWord(original) == SimpleStatus.turnWord(retry), "ask: a failure keeps the handoff context")
        }
        // 始めなかった文は1行目に置かれるので、シンプル表示に出る。
        let dropped = display(step: listing, last: SimpleStatus.Last(message: "開始していません。\n自動でできるところまで進めました。", failed: false))
        expect(dropped.note == "開始していません。", "last: only the first line is shown, so what must be read comes first")
        let locked = display(busy: true, running: ["go", "other"], step: listing, handed: .copied)
        expect(locked.locked && locked.note == SimpleStatus.lockedNote && locked.title == "紹介文を用意する", "ask: locked by another app's work")
        let working = display(busy: true, running: ["go", "fixture"], step: listing, handed: .copied)
        expect(working.kind == .working && working.title == "点検とビルド中" && working.note == nil, "ask: after done, only the working word")

        // 言葉は作業ごと。知らない作業は配信エンジンの題名のまま出す。コマンドの文字は出さない。
        let words = ["source": ["ソースコードの指摘を直す", "指摘を直した", "自分で直す"],
                     "build_preflight": ["配布設定の指摘を直す", "指摘を直した", "自分で直す"],
                     "metadata": ["紹介文を用意する", "紹介文ができた", "自分で書く"],
                     "screenshots": ["掲載画像を用意する", "画像ができた", "自分で用意する"],
                     "something_new": ["新しい作業", "できた", "自分でやる"]]
        for (code, expected) in words {
            let found = SimpleStatus.askWords(code, title: "新しい作業")
            expect([found.title, found.done, found.own] == expected, "ask: words for \(code)")
            for handed in [nil, SimpleStatus.Handed.copied, .opened] {
                for button in SimpleStatus.askButtons(both, code: code, title: "新しい作業", handed: handed) {
                    expect(!button.label.contains("go") && !button.label.contains("--") && !button.label.contains("/"),
                           "ask: \(code) shows no command text (\(button.label))")
                }
            }
        }

        // 配信エンジンの出力の形。
        let decoder = JSONDecoder()
        let full = try decoder.decode(SimpleStatus.Ask.self,
                                      from: Data(#"{"text":"頼む文面\n\n対象の工程: 掲載原稿","folder":"/tmp/listing"}"#.utf8))
        expect(full == both, "ask: decodes the text and the folder")
        let folder = try decoder.decode(SimpleStatus.Ask.self, from: Data(#"{"folder":"/tmp/listing"}"#.utf8))
        expect(folder == folderOnly, "ask: decodes a folder alone")
    }

    /// 開き直したとき・依頼文をもう一度コピーしたときも、記録した段階に戻る。
    static func checkHandoffs() {
        let a = String(repeating: "a", count: 64)
        let b = String(repeating: "b", count: 64)
        var data = SimpleStatus.Handoffs(Data()).saving(.copied, for: a)
        data = SimpleStatus.Handoffs(data).saving(.console, for: b)
        for status in [SimpleStatus.Handed.arranged, .received, .checked] {
            data = SimpleStatus.Handoffs(data).saving(status, for: a)
            let reopened = SimpleStatus.Handoffs(data)
            expect(reopened.state(a) == status && reopened.state(b) == .console, "handoff: independent after reopening")
            expect(reopened.state(String(repeating: "c", count: 64)) == nil, "handoff: changed inputs never match")
            for action in [SimpleStatus.Handed.copied, .opened] {
                data = SimpleStatus.Handoffs(data).saving(action, for: a)
                expect(SimpleStatus.Handoffs(data).state(a) == status, "handoff: reviewing inputs preserves \(status)")
            }
        }
        data = SimpleStatus.Handoffs(data).saving(.arranged, for: a)
        expect(SimpleStatus.Handoffs(data).state(a) == .arranged, "handoff: a new explicit request can follow a recheck")
        let duplicated = Data(#"[{"key":"a","via":"arranged"},{"key":"b","via":"opened"},{"key":"a","via":"received"}]"#.utf8)
        let history = SimpleStatus.Handoffs(duplicated)
        let lookup = history.byKey
        expect(lookup["a"] == .received && ["a", "b", "c"].allSatisfy { lookup[$0] == history.state($0) },
               "handoff: the list and the selected release use the same latest record")
        expect(SimpleStatus.Handoffs(Data("broken".utf8)).byKey.isEmpty, "handoff: unreadable data assigns no task")
        let rejected = SimpleStatus.Handoffs(data).saving(.opened, for: "private text")
        expect(!String(decoding: rejected, as: UTF8.self).contains("private text"), "handoff: only opaque keys persist")
    }

    static func checkStages() {
        func stage(_ name: String, _ release: String? = android) -> SimpleStatus.Stage { SimpleStatus.Stage(name: name, release: release) }
        let go = ["go", "fixture"]
        expect(SimpleStatus.workingTitle(go, stage: stage("build"), release: android) == "ビルド中", "stage: the build")
        expect(SimpleStatus.workingTitle(go, stage: stage("build_wait"), release: android) == "別のビルドの終了待ち", "stage: waiting to build")
        expect(SimpleStatus.workingTitle(go, stage: stage("source"), release: android) == "点検中", "stage: the source audit")
        expect(SimpleStatus.workingTitle(go, stage: stage("metadata"), release: android) == "紹介文を点検中", "stage: the listing audit")
        expect(SimpleStatus.workingTitle(go + ["--to-store"], stage: stage("apple_draft", ios), release: ios) == "下書きを保存中",
               "stage: saving the draft")
        expect(SimpleStatus.workingTitle(go, stage: stage("something_new"), release: android) == "点検とビルド中",
               "stage: an unknown part keeps the word of the whole run")
        expect(SimpleStatus.workingTitle(go, stage: nil, release: android) == "点検とビルド中", "stage: no note keeps the word of the whole run")
        // 同じアプリの別のバージョンの部分は出す（`go` はアプリ全体の操作）。別のアプリのものは出さない。
        expect(SimpleStatus.workingTitle(go, stage: stage("build", ios), release: android) == "ビルド中", "stage: another version of the same app")
        expect(SimpleStatus.workingTitle(go, stage: stage("build", "other/ios/1.0/1/production"), release: android) == "点検とビルド中",
               "stage: another app's part is not shown as this app's")
        expect(SimpleStatus.workingTitle(go, stage: stage("store", nil), release: android) == "ストアを確認中", "stage: a note that names no version")
        // 審査に提出する呼び出しの前の知らせは、保存済みの承認の確認。送ったとは言わない。
        let approval = SimpleStatus.workingTitle(["resume", ios, "--run", "--store", "--submit"], stage: stage("approval", ios), release: ios)
        expect(approval == "承認を確認中" && !approval.contains("提出") && !approval.contains("送"), "stage: checking an approval is not a submission")
        for name in ["release_checks", "update_diff", "store", "device", "audit_wait", "build_wait", "build", "source", "build_preflight", "metadata", "qa", "registered_qa", "local_draft",
                     "publication", "upload_build", "apple_draft", "review_draft", "play_edit", "approval"] {
            let title = SimpleStatus.stageTitle(name) ?? ""
            expect(!title.isEmpty && title.count <= 12 && !title.contains(name) && !title.contains("%"), "stage: \(name) has a short word")
        }

        expect(display(busy: true, running: go + ["--wait", "35"], stage: stage("memory_wait")).detail?.contains("35分") == true,
               "wait: the configured limit is shown")
        let waiting = display(busy: true, running: go, stage: stage("memory_wait"))
        expect(waiting.title == "メモリの空き待ち" && waiting.detail == "何もしなくて大丈夫です。空いたら自動で始めます（最大10分待ちます）。",
               "wait: the title says why, and the detail says nothing is needed, without the polling interval")
        expect(display(busy: true, running: go, stage: stage("build_wait")).detail == SimpleStatus.buildWaitDetail
               && !SimpleStatus.buildWaitDetail.contains("秒"), "wait: the same words while another build runs")
        let queued = display(busy: true, running: go + ["--wait", "120"], stage: stage("audit_wait"))
        expect(queued.title == "ほかの点検の終了待ち" && queued.detail == SimpleStatus.auditWaitDetail, "wait: another app's check")
        let working = display(busy: true, running: go, stage: stage("build"))
        expect(working == SimpleStatus.Display(kind: .working, title: "ビルド中", detail: nil, attention: nil, note: nil, locked: false),
               "stage: the working screen shows the part and nothing else")
        let other = display(busy: true, running: ["go", "other"], stage: stage("build", "other/ios/1.0/1/production"))
        expect(other.kind == .turn && other.locked && other.title == "ビルドを作る", "stage: another app's part does not turn this app's ring")
        let idle = display(busy: false, running: nil, stage: stage("build"))
        expect(idle.kind == .turn && idle.title == "ビルドを作る", "stage: a late note changes nothing once the work has ended")

        // 質問の答えの保存は、そのアプリだけの操作。
        let save = ["start", "--app", "fixture", "--missing", "--answers-json", "{}"]
        expect(SimpleStatus.workingTitle(save) == "保存中", "stage: saving an answer")
        expect(SimpleStatus.concerns(save, release: android) && SimpleStatus.concerns(save, release: ios), "concerns: an answer is the app's")
        expect(!SimpleStatus.concerns(["start", "--app", "other", "--missing"], release: android), "concerns: another app's answer")
        expect(SimpleStatus.concerns(["start"], release: android) && SimpleStatus.concerns(["start", "--app"], release: android),
               "concerns: a start that names no app concerns every app")
    }

    /// 選ぶだけで片づく工程は、その場で聞く。何を聞くか・選択肢・言葉は配信エンジンが決める。
    static func checkQuestion() throws {
        let decoder = JSONDecoder()
        let asked = try decoder.decode(SimpleStatus.Question.self, from: Data(#"""
            {"key":"pages_place","title":"ポリシーとサポートのページを、どこに置きますか？",
             "options":[{"value":"existing","label":"すでにあるURL"},{"value":"github_pages","label":"GitHub Pages"},
                        {"value":"own_site","label":"自分のサイト"}]}
            """#.utf8))
        expect(asked.asksHere && asked.options.map(\.value) == ["existing", "github_pages", "own_site"] && asked.detail == nil,
               "question: decodes the key, the words and the choices in the engine's order")
        let pages = step("ポリシーとサポートのページ", state: "blocked", category: "owner_action",
                         reason: "置き場所が決まっていません。", resumeWhen: "置き場所を決める。", code: "public_pages", question: asked)
        expect(display(step: pages) == SimpleStatus.Display(kind: .turn, title: "ポリシーとサポートのページを、どこに置きますか？",
                                                            detail: nil, attention: nil, note: nil, locked: false),
               "question: the question is the title, with no warning mark for a choice nobody made yet")

        let contact = try decoder.decode(SimpleStatus.Question.self, from: Data(#"""
            {"key":"contact_public","title":"ストアに載せる連絡先は、どれにしますか？","detail":"選んだ種類のアドレスが、ストアに表示されます。",
             "options":[{"value":"app","label":"アプリ専用"},{"value":"shared","label":"共通の窓口"},{"value":"personal","label":"個人のアドレス"}]}
            """#.utf8))
        expect(display(step: step(code: "contacts", question: contact)).detail == "選んだ種類のアドレスが、ストアに表示されます。",
               "question: what the choice makes public is said under it")

        // 続きの質問や、選択肢のない質問は、この画面では聞かない。工程の題名のまま、質問のシートを開く。
        let later = try decoder.decode(SimpleStatus.Question.self, from: Data(#"{"key":"pages_connect","options":[]}"#.utf8))
        expect(!later.asksHere, "question: a follow-up is not asked here")
        let sheet = display(step: step("ポリシーとサポートのページ", state: "blocked", category: "owner_action",
                                       reason: "GitHubへのつなぎ方が決まっていません。", resumeWhen: "つなぎ方を決める。",
                                       code: "public_pages", question: later))
        expect(sheet.title == "ポリシーとサポートのページ" && sheet.attention == "GitHubへのつなぎ方が決まっていません。"
               && sheet.detail == "つなぎ方を決める。", "question: a follow-up keeps the step's own words")

        // 直前の失敗（答えを保存できなかった）、ほかのアプリの作業中、保存中。
        let failed = display(step: pages, last: SimpleStatus.Last(message: "保存できませんでした。", failed: true))
        expect(failed.attention == "保存できませんでした。" && failed.title == asked.title, "question: a failed save is the reason, and it asks again")
        let locked = display(busy: true, running: ["go", "other"], step: pages)
        expect(locked.locked && locked.note == SimpleStatus.lockedNote && locked.title == asked.title, "question: locked by another app's work")
        let saving = display(busy: true, running: ["start", "--app", "fixture", "--missing", "--answers-json", "{}"], step: pages)
        expect(saving.kind == .working && saving.title == "保存中", "question: saving shows only the working word")
        // 頼める作業が付いていれば、そちらを先に出す（同じ工程に両方は付かない）。
        let both = display(step: step(code: "metadata", ask: SimpleStatus.Ask(text: "頼む文面", folder: nil), question: asked))
        expect(both.title == "紹介文を用意する", "question: a request comes first")
    }

    /// ストアの画面でする工程は、まずストアを開く。同じ段階に残っている分は、まとめて並べる。
    static func checkStore() {
        let account = step("アカウントと契約", state: "ready", category: "owner_action", reason: "契約の状態を確認していません。",
                           resumeWhen: "管理画面で契約と権限を確認して記録する。", code: "account",
                           atStore: ["アカウントと契約", "申告"])
        let many = display(step: account, store: "App Store Connect")
        expect(many == SimpleStatus.Display(kind: .turn, title: "App Store Connectでやること", detail: nil, attention: nil, note: nil,
                                            locked: false, list: ["アカウントと契約", "申告"]),
               "store: two or more are listed under the store's name")
        let opened = display(step: account, store: "App Store Connect", storeOpened: true)
        expect(opened.note == SimpleStatus.storeOpenedNote && opened.list == many.list && opened.title == many.title,
               "store: opening is answered at once and the list stays")

        // 1つだけなら、並べずに工程の言葉のまま出す。
        let one = step("配信の設定", state: "ready", category: "operator_action", reason: "テスターに配っていません。",
                       resumeWhen: "テスターに配信する。", code: "distribution", atStore: ["配信の設定"])
        let single = display(step: one, store: "Play Console")
        expect(single.title == "配信の設定" && single.detail == "テスターに配信する。" && single.list.isEmpty && single.attention == nil,
               "store: a single step keeps its own words")
        expect(display(step: one, store: "Play Console", storeOpened: true).note == SimpleStatus.storeOpenedNote, "store: a single step is answered too")

        // 開く先がないとき、ストアの工程でないときは、今までと同じ。
        expect(display(step: account, store: nil).title == "アカウントと契約" && display(step: account, store: nil).list.isEmpty,
               "store: without a console to open, nothing changes")
        expect(display(store: "App Store Connect", storeOpened: true).note == nil && display(store: "App Store Connect").title == "ビルドを作る",
               "store: a step that is not the store's is not turned into one")

        // 止まっている理由、直前の失敗、結果、ほかのアプリの作業中。
        let blocked = step("アプリの登録", state: "blocked", category: "owner_action", reason: "ストアにアプリがありません。\n詳細",
                           resumeWhen: "アプリを作成する。", code: "registration", atStore: ["アプリの登録", "アカウントと契約"])
        expect(display(step: blocked, store: "App Store Connect").attention == "ストアにアプリがありません。", "store: the reason it stopped is kept")
        let failed = display(step: blocked, last: SimpleStatus.Last(message: "ストアを読み取れませんでした。", failed: true), store: "App Store Connect")
        expect(failed.attention == "ストアを読み取れませんでした。" && failed.note == nil, "store: a failed read is the reason")
        let result = display(step: account, last: SimpleStatus.Last(message: "ストアを読み取りました。", failed: false), store: "App Store Connect")
        expect(result.note == "ストアを読み取りました。", "store: the last result is a quiet note until the store is opened again")
        // 開いた後に「外で済ませたので確認」を押した結果は、開いた記録の定型文に隠さない。
        let afterOpen = display(step: account, last: SimpleStatus.Last(message: "ストアを読み取りました。変化はありません。", failed: false),
                                store: "App Store Connect", storeOpened: true)
        expect(afterOpen.note == "ストアを読み取りました。変化はありません。", "store: a result after opening comes before the standing note")
        let unread = display(step: one, last: SimpleStatus.Last(message: "ストアを読み取れませんでした。\n認証が切れています。", failed: true),
                             store: "Play Console", storeOpened: true)
        expect(unread.attention == "ストアを読み取れませんでした。" && unread.note == SimpleStatus.storeOpenedNote,
               "store: a read that could not confirm is the reason, and the open record stays below")
        expect(SimpleStatus.resumeFailed(localIssue: "署名がありません。", outcomes: [])
               && SimpleStatus.resumeFailed(localIssue: nil, outcomes: ["observed", "unconfirmed"])
               && !SimpleStatus.resumeFailed(localIssue: nil, outcomes: ["observed", nil, "checked"]),
               "store: only a result that could not be confirmed is shown as a failure")
        let locked = display(busy: true, running: ["go", "other"], step: account, store: "App Store Connect", storeOpened: true)
        expect(locked.locked && locked.note == SimpleStatus.lockedNote && !locked.list.isEmpty, "store: locked by another app's work")
        let reading = display(busy: true, running: ["resume", android, "--phase", "test", "--store"], step: one, store: "Play Console")
        expect(reading.kind == .working && reading.title == "ストアを確認中" && reading.list.isEmpty, "store: reading the store shows only the working word")

        // 終わった工程、ストア待ちは、ストアを開く流れにしない。
        let waiting = step("審査の結果を待つ", state: "waiting", category: "store_wait", reason: "審査中です。", resumeWhen: "結果を待つ。", code: "store_state")
        expect(display(step: waiting, store: "App Store Connect").kind == .waiting, "store: waiting for the store stays a wait")

        expect(SimpleStatus.storeName(platform: "android") == "Play Console" && SimpleStatus.storeName(platform: "ios") == "App Store Connect"
               && SimpleStatus.storeName(platform: "macos") == "App Store Connect", "store: the console's name by platform")
        // 「終わった」はストアの読み取りで確かめる工程だけ。見て記録する工程は、今までの記録のボタンのまま。
        for code in ["account", "account_setup", "declarations", "storefront", "store_declarations", "child_law_attestation", "managed_publishing"] {
            expect(!SimpleStatus.confirmedByStore.contains(code), "store: \(code) is recorded by the person, not by pressing done")
        }
        expect(SimpleStatus.confirmedByStore.contains("distribution") && SimpleStatus.confirmedByStore.contains("registration"),
               "store: a step the store can show is confirmed by reading it")
    }

    /// 工程を人の言葉にする言い換え、誰の番か、閉じてよいか、日付。
    static func checkPlainWords() {
        expect(SimpleStatus.plainTitle(code: "review", title: "審査結果を記録") == "ストアの審査を待っています"
               && SimpleStatus.plainTitle(code: "unknown", title: "原文") == "原文", "words: a known step has a plain title, others keep theirs")
        expect(SimpleStatus.plainState("NO-GO") == "差し戻し" && SimpleStatus.plainState("審査待ち") == "審査待ち", "words: a rejection is named as the store does")
        expect(SimpleStatus.withoutCommands("ストアで確かめます。record-store-state fixture で記録します。") == "ストアで確かめます。"
               && SimpleStatus.withoutCommands("`--approve` を付けて実行します。").isEmpty
               && SimpleStatus.withoutCommands("ストアで確かめます。") == "ストアで確かめます。",
               "words: a sentence that is a command is left out, and nothing else is")
        expect(SimpleStatus.plainReason(code: "review_feedback", text: "x") == "このバージョンは、まだ公開されていません。",
               "words: a rejection first says that nothing was published")
        expect(SimpleStatus.plainEffect("対象版を審査に提出する前に、本人が内容を確認します。 審査承認後に自動公開します。")
               == "まだ何も送りません。確認票を読んでから、送るかどうかを決めます。 審査承認後に自動公開します。",
               "words: the summary says that nothing is sent yet, and keeps what follows")
        let noon = TimeZone(identifier: "Asia/Tokyo")!
        expect(SimpleStatus.day("2026-12-26T16:30:00.123456+00:00", zone: noon) == "2026年12月27日"
               && SimpleStatus.day("2026-12-26T16:30:00Z", zone: noon) == "2026年12月27日"
               && SimpleStatus.day("いつか") == nil, "words: a stamp becomes the owner's own date, and unreadable text is not shown")
        for kind in [SimpleStatus.Kind.working, .waiting, .turn] {
            expect(SimpleStatus.restNote(kind: kind, watching: false) != nil, "rest: it is said whether the window can be closed")
        }
        expect(SimpleStatus.restNote(kind: .done, watching: false) == nil, "rest: nothing more to say when it is done")
        expect(SimpleStatus.restNote(kind: .waiting, watching: true) != SimpleStatus.restNote(kind: .waiting, watching: false),
               "rest: a running watch says what quitting does to it")
    }

    /// 発射台の残りの数、前に見たときからの変化、見た記録の保存。
    static func checkFlightProgress() throws {
        typealias Part = FlightProgress.Part
        func parts(_ build: String, _ trial: String, passed: Int = 0) -> [Part] {
            [Part(id: "airframe", status: build, passed: passed, total: 3), Part(id: "payload", status: "waiting", passed: 0, total: 2),
             Part(id: "control", status: "none", passed: 0, total: 0), Part(id: "trial", status: trial, passed: 0, total: 1)]
        }
        expect(FlightProgress.remaining(parts("waiting", "waiting")) == "残り3分野"
               && FlightProgress.remaining(parts("complete", "waiting")) == "残り2分野"
               && FlightProgress.remaining([Part(id: "airframe", status: "complete", passed: 1, total: 1)]) == nil,
               "progress: parts that do not apply are not counted")
        expect(FlightProgress.spoken(parts("complete", "waiting")) == "残り2分野、説明と申告、実機"
               && FlightProgress.spoken([]) == "点検はこれからです", "progress: spoken as a number and names")

        func shot(_ state: String, _ list: [Part]) -> FlightProgress.Snapshot { .init(state: state, label: state, parts: list) }
        let first = shot("preparing", parts("waiting", "waiting"))
        expect(FlightProgress.change(from: nil, to: first) == nil && FlightProgress.change(from: first, to: first) == nil,
               "change: nothing to say the first time, or when nothing moved")
        let built = shot("preparing", parts("complete", "waiting"))
        expect(FlightProgress.change(from: first, to: built) == "ビルドがそろいました", "change: a finished part")
        expect(FlightProgress.change(from: built, to: first) == "ビルドは、確かめ直しになりました", "change: going back is said too")
        expect(FlightProgress.change(from: first, to: shot("preparing", parts("waiting", "waiting", passed: 2))) == "確認が2つ済みました",
               "change: smaller steps are counted")
        let full = shot("countdown", parts("complete", "complete", passed: 3))
        let reopened = shot("reviewing", parts("waiting", "complete", passed: 2))
        expect(FlightProgress.change(from: full, to: reopened) == "ビルドは、確かめ直しになりました",
               "change: reopening a check during review is not a second review")
        expect(FlightProgress.change(from: reopened, to: full) == "ビルドがそろいました",
               "change: rechecking a part does not restart review")
        let partial = shot("preparing", parts("partial", "waiting", passed: 2))
        let swapped = shot("hold", [Part(id: "airframe", status: "blocked", passed: 1, total: 3),
                                    Part(id: "trial", status: "complete", passed: 1, total: 1)])
        expect(FlightProgress.change(from: partial, to: swapped) == "ビルドの確認済みの項目が減りました",
               "change: a new success cannot cancel a regression in another part")
        let legacy = try JSONDecoder().decode(FlightProgress.Snapshot.self,
            from: Data(#"{"state":"preparing","label":"preparing","done":[],"passed":2}"#.utf8))
        expect(FlightProgress.change(from: legacy, to: partial) == nil &&
               FlightProgress.change(from: legacy, to: first) == "確認済みの項目が減りました",
               "change: old snapshots still give an honest aggregate")
        expect(FlightProgress.change(from: built, to: shot("launched", built.done.map { Part(id: $0, status: "complete", passed: 0, total: 0) }))
               == "公開を確認しました", "change: the store's answer comes first")

        let file = FileManager.default.temporaryDirectory.appendingPathComponent("flight-\(UUID().uuidString).json")
        defer { try? FileManager.default.removeItem(at: file) }
        var seen = FlightSeen(url: file)
        seen.learn(["a": first])
        expect(seen.change("a", to: first) == nil && seen.change("a", to: built) == "ビルドがそろいました", "seen: counted from the first sight")
        seen.look("a", built)
        expect(seen.change("a", to: built) == "ビルドがそろいました", "seen: the change stays while it is being read")
        expect(FlightSeen(url: file).change("a", to: built) == nil, "seen: it is not repeated after a restart")
        seen.leave("a")
        expect(seen.change("a", to: built) == nil, "seen: it is gone once the owner has moved on")
        var other = FlightSeen(url: file)
        other.learn(["b": first])
        seen.look("a", first)
        expect(FlightSeen(url: file).seen.count == 2, "seen: another window's record is kept")
        try Data("broken".utf8).write(to: file)
        seen.look("a", built)
        expect(try String(contentsOf: file, encoding: .utf8) == "broken", "seen: an unreadable file is not overwritten")
    }

    /// ストア待ちの自動の確認、実機での確認の件数、コマンド名の言い換え。
    static func checkWatchAndCoverage() {
        let off = SimpleStatus.watch(enabled: false, running: false, next: "10:30", failed: true, issue: "古い理由")
        expect(off.start == "変わったら知らせる" && off.stop == nil && off.trouble == nil
               && off.detail == "30分ごとにストアを見て、変わったら通知します。",
               "watch: off by default, with one button and what pressing it does")
        let on = SimpleStatus.watch(enabled: true, running: false, next: "10:30", failed: false, issue: nil)
        expect(SimpleStatus.caughtUp(nil) == "ストアの状態を読みました。次にすることは変わりません。", "catch up: no summary")
        expect(SimpleStatus.caughtUp("App Store Connect: 提出準備中").hasPrefix(SimpleStatus.caughtUp(nil) + "\n"),
               "catch up: the first line says nothing changed even when the store returned a summary")
        expect(SimpleStatus.notCaughtUp("鍵がありません。") == "ストアの状態は確認できませんでした。質問には答えられます。鍵がありません。",
               "catch up: a failed read does not look like a reason the questions cannot be answered")
        expect(on.start == nil && on.detail == "30分ごとに確かめて、変わったら知らせます。次は 10:30。" && on.stop == "見張りをやめる" && on.trouble == nil,
               "watch: on says when the next read is, and how to stop")
        expect(SimpleStatus.watch(enabled: true, running: true, next: "10:30", failed: false, issue: nil).detail.contains("いま確認中"),
               "watch: a read in progress is said")
        expect(SimpleStatus.watch(enabled: true, running: false, next: "10:30", failed: true, issue: nil).trouble != nil
               && SimpleStatus.watch(enabled: true, running: false, next: "10:30", failed: true, issue: "一覧を取得できませんでした。\n詳細").trouble
                   == "一覧を取得できませんでした。", "watch: a failed read is one sentence")
        for words in [off, on] {
            expect(!words.detail.contains("%") && !words.detail.contains("残り"), "watch: no percentage or remaining time")
        }

        // 件数は、配信エンジンの題名と残りの行から読む。数が付いていれば、そちらを使う。
        let partly = SimpleStatus.coverage(title: "実機QA　合格 1/3・保留 0・残り 2", remaining: ["Phone · 起動", "Tablet · 起動"])
        expect(partly == SimpleStatus.Coverage(passed: 1, planned: 3, held: 0, open: 2), "coverage: read from the title and the rows")
        expect(partly?.note == "実機での確認　合格 1/3・残り 2" && partly?.short == "実機 1/3", "coverage: the note and the short form")
        let held = SimpleStatus.coverage(title: "実機QA　合格 2/3・保留 1・残り 0", remaining: ["Tablet · 起動（保留）"])
        expect(held?.open == 0 && held?.held == 1 && held?.note == "実機での確認　合格 2/3・保留 1",
               "coverage: a held operation is not counted as left, and is still said")
        let all = SimpleStatus.coverage(title: "実機QA　合格 3/3・保留 0・残り 0", remaining: [])
        expect(all?.note == nil && all?.short == "実機 3/3", "coverage: nothing is added when everything passed")
        expect(SimpleStatus.coverage(title: "実機QAの計画なし", remaining: []) == nil, "coverage: no plan, nothing to show")
        expect(SimpleStatus.coverage(title: "別の言葉", remaining: ["Phone · 起動"]) == nil, "coverage: an unreadable title is not guessed")
        expect(SimpleStatus.coverage(title: "x", remaining: ["Phone · 起動", "Tablet · 起動（保留）"], planned: 4, passed: 2, held: 1, open: 1)
               == SimpleStatus.Coverage(passed: 2, planned: 4, held: 1, open: 1), "coverage: numbers from the engine win")
        expect(SimpleStatus.coverage(title: "x", remaining: [], planned: 0, passed: 0) == nil, "coverage: a plan of zero is no plan")

        // 設定変更と、本人が読んだ結果をこの画面で記録する操作を分ける。
        let asked = SimpleStatus.plainTask(code: "managed_publishing",
                                           text: "Play Consoleの「公開の概要」で、公開の管理がオンかオフかを読む。読んだ結果を、画面のURLと一緒に記録する（記録は24時間有効）。")
        expect(asked == "Play Consoleの「公開の概要」で、公開の管理がオンかを確かめます。見た結果と対象アプリの管理画面URLをここで記録します（24時間有効）。"
               && !asked.contains("AIアシスタント"), "words: the owner records the observed value and URL here")
        let turnOn = SimpleStatus.plainTask(code: "managed_publishing",
                                            text: "Play Consoleの「公開の概要」で公開の管理をオンにする。オンにしたら、オンだったことを画面のURLと一緒に記録し直す（記録は24時間有効）。")
        expect(turnOn.hasPrefix("Play Consoleの「公開の概要」で、公開の管理をオンにします。") && turnOn.contains("見た結果と対象アプリの管理画面URLをここで記録します"),
               "words: turning it on keeps its own instruction")
        // 前の配信エンジンの文（コマンド名入り）も、同じ言い換えになる。
        let old = SimpleStatus.plainTask(code: "managed_publishing",
                                         text: "Play ConsoleのPublishing overviewで読み、record-store-state の managed_publishing に on か off を記録する（24時間有効）。")
        expect(old == asked && !old.contains("record-store-state"), "words: a command name is not shown as what to do")
        expect(SimpleStatus.plainTask(code: "other", text: "ビルドを作って記録する。") == "ビルドを作って記録する。",
               "words: other steps are left as they are")
        expect(SimpleStatus.workingTitle(["submit", "a/ios/1/1/production", "--withdraw-approval"], stage: nil, release: "a/ios/1/1/production")
               == "承認を取り消し中", "words: taking an approval back is not shown as sending")
        expect(SimpleStatus.askDetail == "AIアシスタントに頼めます。文面をコピーして、自分で渡します。", "ask: the request is handed over by the person")
    }

    /// 画面のファイルが、決めた書き方から外れていないか。
    static func checkScreenSources() throws {
        let desktop = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
        func read(_ path: String) throws -> String {
            try String(contentsOf: desktop.appendingPathComponent(path), encoding: .utf8)
        }
        let screen = try read("Sources/SharedDeliveryView.swift")
        if let start = screen.range(of: "private struct ManagedPublishingForm: View {"),
           let end = screen.range(of: "\n}\n", range: start.upperBound..<screen.endIndex) {
            let form = String(screen[start.lowerBound..<end.lowerBound])
            expect(screen.contains("step.code == \"managed_publishing\"") && screen.contains(".sheet(item: $managedRelease)")
                   && form.contains("@State private var value = \"\"") && form.contains("@State private var source = \"\"")
                   && form.contains("ConsoleRegionsInput.source") && form.contains(".disabled(value.isEmpty || !validSource)"),
                   "store: managed publishing starts undecided and needs the app's console URL")
            expect(form.contains(#"save(["record-store-state", release.id, "managed_publishing", "--value", value, "--source", url])"#)
                   && form.contains("if let problem { error = problem } else { dismiss() }")
                   && !form.contains("\"submit\"") && !form.contains("\"publish\""),
                   "store: record only what was observed, keeping the form when refused")
        } else {
            expect(false, "store: managed publishing has a record form")
        }
        expect(screen.contains("SimpleStatus.phase(simple: simple, selected: selectedPhase, defaultPhase: $0.default_phase")
               && screen.contains("owner: next.owner, ask: ask"),
               "screen: use the phase selector and preserve the engine's owner")
        expect(screen.contains("@AppStorage(\"simpleStatus\") private var simple = true"),
               "screen: simple view is the default and the choice is remembered")
        expect(screen.contains("SimpleStatus.display(") && screen.contains("primaryButton(release, phase: phase, step: step, quiet:"),
               "screen: the simple view shows the same next step and the same button as the existing screen")

        // 頼める作業は、配信エンジンが次の一手に付けたものだけ。「できた」は、ストアに何も送らない点検とビルドをやり直す。
        expect(try read("Sources/JourneyRail.swift").contains("let ask: SimpleStatus.Ask?"), "journey: the next step carries the request")
        expect(screen.contains("SimpleStatus.askButtons("), "screen: the request buttons come from the model")
        if let start = screen.range(of: "private func runAsk("), let end = screen.range(of: "\n    }\n", range: start.upperBound..<screen.endIndex) {
            let body = String(screen[start.lowerBound..<end.upperBound])
            expect(body.contains("case .receive:") && body.contains("handoffData = handoffs.saving(.received, for: key)")
                   && body.contains("case .arrange:") && body.contains("handoffData = handoffs.saving(.arranged, for: key)"),
                   "screen: recording receipt changes a local state and a new request needs an explicit action")
            expect(body.contains("recheck(release, code: code, key: key)") && screen.contains("perform([\"prepare\", release.id], inlineReview: false, handoff:"), "screen: done runs the local checks again")
            for forbidden in ["toStore: true", "perform(", "\"submit\"", "\"publish\"", "--to-store"] {
                expect(!body.contains(forbidden), "screen: a request button sends nothing to a store (\(forbidden))")
            }
            expect(body.contains("NSPasteboard.general.setString(text, forType: .string)") && body.contains("NSWorkspace.shared.open("),
                   "screen: the request is copied and the folder is opened")
        } else {
            expect(false, "screen: the request buttons have one place that runs them")
        }

        // その場の質問・ストアの作業・途中の知らせも、配信エンジンが次の一手に付けたものだけで決める。
        let rail = try read("Sources/JourneyRail.swift")
        expect(rail.contains("let question: SimpleStatus.Question?") && rail.contains("let at_store: [Together]?"),
               "journey: the next step carries the question and the store's work")
        func body(of start: String) -> String? {
            guard let from = screen.range(of: start), let to = screen.range(of: "\n    }\n", range: from.upperBound..<screen.endIndex) else { return nil }
            return String(screen[from.lowerBound..<to.upperBound])
        }
        let sending = ["toStore: true", "\"submit\"", "\"publish\"", "--to-store", "--approve", "--use-approval", "--submit", "--run"]
        let details = body(of: "private func openTaskDetails(")
        expect(details?.contains("linkedPhase = phase") == true && details?.contains("selectedPhase =") == false
               && details?.contains("UserDefaults") == false && screen.contains("linked: linkedPhase")
               && screen.contains("if enabled { linkedPhase = nil; jump = Jump() }")
               && screen.contains("if let publication { openTaskDetails(phase: phase, target: publication) }")
               && screen.contains("openTaskDetails(phase: phase, target: \"section-test\")")
               && screen.contains("openTaskDetails(phase: phase, target: \"section-tasks\", step: step.id)"),
               "screen: opening a specific record or task follows that phase without overwriting the preference")
        if let answer = body(of: "private func answer(") {
            expect(answer.contains("[\"start\", \"--app\", SimpleStatus.app(of: release.id), \"--missing\", \"--answers-json\","),
                   "screen: an answer is saved the way the later questions are, and never changes a decided value")
            for forbidden in sending { expect(!answer.contains(forbidden), "screen: an answer sends nothing to a store (\(forbidden))") }
        } else {
            expect(false, "screen: the answers have one place that saves them")
        }
        expect(screen.contains("ForEach(question.options)") && screen.contains("answer(question.key, with: option.value, release: release)"),
               "screen: the choices are the engine's, each saved as its own value")
        expect(screen.contains("missingApp = StoreIdsTarget(id: SimpleStatus.app(of: release.id))"),
               "screen: a question that is not asked here opens the existing questions sheet")
        if let open = body(of: "private func openStore(") {
            expect(open.contains("NSWorkspace.shared.open(console)") && open.contains("handoffs.saving(.console, for: key)"), "screen: the store's console is opened in the browser")
            expect(!open.contains("perform("), "screen: opening the store runs nothing")
        } else {
            expect(false, "screen: the store is opened from one place")
        }
        if let work = body(of: "private func storeWork(") {
            expect(work.contains("if let phase, SimpleStatus.confirmedByStore.contains(step.code)")
                   && work.contains("perform([\"resume\", release.id, \"--phase\", phase, \"--store\"])")
                   && work.contains("primaryButton(release, phase: phase, step: step, quiet: !opened)")
                   && work.contains(".modifier(NextButtonLook(quiet: opened))") && work.contains(".modifier(NextButtonLook(quiet: !opened))"),
                   "screen: done reads the store, a step the person records keeps its record button, and only one of the two is the main button")
            expect(work.components(separatedBy: "perform(").count == 2, "screen: the store's work runs nothing but the store read")
            for forbidden in sending + ["attest", "record-"] {
                expect(!work.contains(forbidden), "screen: pressing done records and sends nothing by itself (\(forbidden))")
            }
        } else {
            expect(false, "screen: the store's work has one place for its buttons")
        }
        expect(screen.contains("[\"go\", \"resume\"].contains(arguments[0])") && screen.contains("onProgress: onProgress")
               && screen.contains("where lane.runningControl === control"),
               "screen: the parts of a long run are asked for, and a late note is not shown on the next run")

        // シンプル表示の上には、切り替えや件数の行を積まない。要る場面でだけ、ボタンの下に出す。
        expect(screen.contains("if selected != nil, !simple { watchToggle }") && screen.contains(".launchTowerCheckID(\"watch-store\")"),
               "screen: the watch toggle stays in the detailed view")
        expect(screen.contains("if waiting { storeWatch(release) }")
               && screen.contains("simpleExtras(release, phase: phase, waiting: display.kind == .waiting)")
               && screen.contains("Button(start) { monitor.setEnabled(true) }\n                    .modifier(NextButtonLook(quiet: true))"),
               "screen: the simple view offers the watch only while waiting for the store, and never as the main button")
        expect(screen.contains("DisclosureGroup(\"点検の結果を見る\")") && !screen.contains("DisclosureGroup(result.reasons.first"),
               "screen: the check results have a fixed heading, so the next step is said in one place")
        expect(screen.contains("message = nil\n                handoffData = handoffs.saving(.copied, for: key)")
               && screen.contains("message = nil\n                handoffData = handoffs.saving(.opened, for: key)")
               && screen.contains("runAsk(.receive, ask: ask, key: askKey, release: release, code: step.code)"),
               "screen: a press that worked clears the older result, so its own note is shown")
        expect(screen.contains("Menu(\"ほかの操作\")") && screen.contains(".modifier(NextButtonLook(quiet: question != nil))"),
               "screen: secondary request actions are one quiet menu, and a follow-up question is the only main button")
        expect(!screen.contains("操作の再送はせず") && !screen.contains("ほかの版の閲覧は続けられます"),
               "screen: the notices say only what applies")

        // シンプル表示は見せ方だけ。操作の実行と、ストアへ送る引数は持たない。
        let view = try read("Sources/SimpleStatusView.swift")
        for forbidden in ["perform(", "LaunchTowerBridge", "\"--approve\"", "\"--use-approval\"", "\"--to-store\"", "\"submit\"", "\"publish\""] {
            expect(!view.contains(forbidden), "view: the simple view runs nothing itself (\(forbidden))")
        }
        expect(view.contains("accessibilityReduceMotion") && view.contains("reduceMotion ? nil :"),
               "view: the ring does not turn with reduced motion")
        expect(view.components(separatedBy: "repeatForever").count == 2, "view: the working ring is the only loop")
        expect(view.contains("if let quote = display.quote") && view.contains(".readingGlass("),
               "view: the first line of the request is shown on the app's own glass")
        expect(!view.contains("%") && !view.contains("残り"), "view: no percentage or remaining time")
        // 出してよいのは、済んでいない部分の数だけ。割合と時間は作らない。
        let progress = try read("Sources/FlightProgress.swift")
        expect(!progress.contains("%") && !progress.contains("残り時間") && !progress.contains("分で"),
               "progress: a count of parts, never a percentage or a time")
        expect(view.contains("if !display.list.isEmpty") && view.contains("\"circle.dotted\"")
               && view.components(separatedBy: ".readingGlass(").count == 3,
               "view: the store's work is one list on the app's own glass, marked like the steps that are still to come")

        let model = try read("Sources/SimpleStatus.swift")
        expect(!model.contains("import SwiftUI") && !model.contains("import AppKit"), "model: the decision does not depend on the screen")

        let build = try read("build.sh")
        expect(build.contains("Tests/SimpleStatusChecks.swift"), "build.sh: --test runs these checks")
        let uiCheck = try read("check-delivery-ui.sh")
        expect(uiCheck.contains("Sources/SimpleStatus.swift") && uiCheck.contains("Sources/SimpleStatusView.swift"),
               "check-delivery-ui.sh: the screen check compiles the simple view")
    }

    static func expect(_ condition: Bool, _ message: @autoclosure () -> String) {
        if !condition {
            failures += 1
            print("FAIL: \(message())")
        }
    }
}
