import AppKit
import ObjectiveC.runtime
import SwiftUI

@main
@MainActor
struct SharedDeliveryUIChecks {
    static let android = "fixture/android/1.0.12/108/internal"
    static let ios = "fixture/ios/1.0.12/108/production"

    struct Failure: Error, CustomStringConvertible {
        let description: String
    }

    static func main() {
        let excluded = "全世界（除外: CN, US）"
        precondition(IntakeRegionSelection.customValue(excluded).isEmpty)
        precondition(IntakeRegionSelection.codes(excluded).isEmpty)
        precondition(IntakeRegionSelection.codes("JP, br、GB") == ["JP", "BR", "GB"])
        precondition(IntakeRegionSelection.customValue("JP, US") == "JP, US")
        precondition(IntakeRegionSelection.codes("pending").isEmpty)
        guard let folder = ProcessInfo.processInfo.environment["LAUNCHTOWER_WORKSPACE_DIR"] else { exit(2) }
        let workspace = URL(fileURLWithPath: folder, isDirectory: true)
        let result = workspace.appendingPathComponent("ui-result.txt")
        guard let board = isolatedPasteboard() else {
            try? "隔離したクリップボードを準備できません".write(to: result, atomically: true, encoding: .utf8)
            exit(2)
        }
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        // 検査のウィンドウが裏に回っても、待ち（Task.sleep）がApp Napで引き延ばされないようにする。
        let awake = ProcessInfo.processInfo.beginActivity(options: [.userInitiated, .latencyCritical],
                                                          reason: "Launch Tower delivery UI check")
        let window = NSWindow(contentRect: NSRect(x: 50, y: 50, width: 1120, height: 1020),
                              styleMask: [.titled, .closable, .resizable], backing: .buffered, defer: false)
        window.title = "Launch Tower Delivery UI Check"
        // 詳細表示の検査は、前回「詳細」を選んだ状態から始める。未選択の状態は checkSimple で確認する。
        UserDefaults.standard.set(false, forKey: "simpleStatus")
        show(window, workspace: workspace)
        window.makeKeyAndOrderFront(nil)
        app.activate()
        Task {
            do {
                // 実画面を目で確かめるときは、指定した状態の画面を開いたままにする。
                if let hold = ProcessInfo.processInfo.environment["LAUNCHTOWER_UI_HOLD"] {
                    let fixture = workspace.appendingPathComponent("journey-\(hold).json")
                    if let data = try? Data(contentsOf: fixture) {
                        try data.write(to: workspace.appendingPathComponent("journey-fixture.json"))
                    }
                    show(window, workspace: workspace)
                    try await Task.sleep(for: .seconds(600))
                }
                // 1つのアプリを最後まで通す検査は時間がかかるので、もう1つのアプリとして同時に流す。
                if ProcessInfo.processInfo.environment["LAUNCHTOWER_UI_SOLO_WORLD"] != nil {
                    try await checkSoloJourney(window, workspace: workspace)
                    try "pass".write(to: result, atomically: true, encoding: .utf8)
                    app.terminate(nil)
                    return
                }
                try await checkUnreadableList(window, workspace: workspace)
                try await check(window, workspace: workspace, board: board)
                try await checkJourney(window, workspace: workspace)
                try await checkSimple(window, workspace: workspace, board: board)
                try "pass".write(to: result, atomically: true, encoding: .utf8)
            } catch {
                saveScreenshot(window, to: workspace.appendingPathComponent("ui-failure.png"))
                try? String(describing: error).write(to: result, atomically: true, encoding: .utf8)
            }
            ProcessInfo.processInfo.endActivity(awake)
            app.terminate(nil)
        }
        app.run()
    }

    private static func show(_ window: NSWindow, workspace: URL, restore: Bool = false, selecting: String? = android) {
        // 独立したシナリオは、開くバージョンを決めて始める（nil は覚えた選択がない起動）。再開の検査だけは実際に保存した選択を使う。
        if !restore {
            UserDefaults.standard.set(selecting, forKey: "release-view." + workspace.standardizedFileURL.path)
        }
        window.contentView = NSHostingView(rootView: SharedDeliveryView(
            workspace: workspace, delivery: DeliveryStore(url: workspace.appendingPathComponent("delivery-workspace.json")),
            startAdding: .constant(false), openMac: { _ in }, newMacProject: {}, openOnboarding: {}, openSample: {}))
        window.setContentSize(NSSize(width: 1120, height: 1020))
    }

    /// 一覧を読めないときは空の発射台にせず、読み直すと元の一覧に戻る。同梱漏れのある古いビルドが返した形
    /// （保存形のままの intake が混じった一覧）を、架空エンジンにそのまま返させる。
    private static func checkUnreadableList(_ window: NSWindow, workspace: URL) async throws {
        let fault = workspace.appendingPathComponent("list-fault.json")
        try Data(#"{"releases":[{"id":"fixture/ios/1.0.12/108/production","app":"fixture","platform":"ios","version":"1.0.12","build":"108","intake":{"saved_at":null,"answers":{}}}],"legacy":[]}"#.utf8)
            .write(to: fault)
        show(window, workspace: workspace)
        _ = try await anchor("list-unavailable")
        _ = try await anchor("list-retry")
        guard DeliveryCheckAnchor.views["list-empty"] == nil else {
            throw Failure(description: "読めていない一覧を、空の発射台として出しています")
        }
        try await capture(window, workspace: workspace, name: "list-unavailable")
        try FileManager.default.removeItem(at: fault)
        try await click("list-retry", in: window)
        _ = try await anchor("release-detail-\(android)")
        guard DeliveryCheckAnchor.views["list-unavailable"] == nil else {
            throw Failure(description: "読み直した後も、読み込めない表示が残っています")
        }
    }

    /// 現在地パネル。状態ごとに画面を作り直し、レールと実行中表示を確かめる。次の一手は中央にだけ出る。
    private static func checkJourney(_ window: NSWindow, workspace: URL) async throws {
        let manager = FileManager.default
        let live = workspace.appendingPathComponent("journey-fixture.json")
        func journey(_ name: String) throws -> Journey {
            try JSONDecoder().decode(Journey.self, from: Data(contentsOf: workspace.appendingPathComponent("journey-\(name).json")))
        }

        // journey のない出力は、空の案内だけを出す。
        show(window, workspace: workspace)
        _ = try await anchor("release-detail-\(android)")
        _ = try await anchor("journey-empty")
        guard DeliveryCheckAnchor.views["journey-next"] == nil else { throw Failure(description: "次の一手が現在地パネルに出ています") }
        try await capture(window, workspace: workspace, name: "none")

        for name in ["current", "waiting", "attention", "done"] {
            let expected = try journey(name)
            guard expected.stages.map(\.key) == ["setup", "preflight", "prepare", "build", "test", "review", "publish"] else {
                throw Failure(description: "フィクスチャが契約の7段階ではありません \(name)")
            }
            try? manager.removeItem(at: live)
            try manager.copyItem(at: workspace.appendingPathComponent("journey-\(name).json"), to: live)
            show(window, workspace: workspace)
            _ = try await anchor("release-detail-\(android)")
            for stage in expected.stages { _ = try await anchor("journey-stage-\(stage.key)") }
            // 次の一手はパネルに繰り返さない。中央の「次にすること」だけが示す。
            guard DeliveryCheckAnchor.views["journey-next"] == nil, DeliveryCheckAnchor.views["journey-no-next"] == nil else {
                throw Failure(description: "次の一手が現在地パネルに出ています \(name)")
            }
            try await capture(window, workspace: workspace, name: name)
        }

        let current = try journey("current")
        guard current.spoken(current.stages[2]) == "積み込み（点検と素材）、今ここ、AIの番" else {
            throw Failure(description: "段階の読み上げが違います \(current.spoken(current.stages[2]))")
        }
        // 後の段階の要対応は、現在地を動かさずに件数だけ添える。
        guard let review = current.stages.first(where: { $0.key == "review" }), review.flagged,
              current.place(review) == "これから・要対応 1件" else {
            throw Failure(description: "後の段階の要対応が出ていません")
        }
        guard JourneyActivity.name(["prepare", "x"]) == "点検・準備",
              JourneyActivity.name(["resume", "x", "--phase", "test", "--store"]) == "ストアの読み取り照会",
              JourneyActivity.name(["submit", "x"]) == "審査に提出する内容の確認" else {
            throw Failure(description: "操作名の対応が違います")
        }

        // 段階を押すと中央の該当箇所が見える。
        try manager.removeItem(at: live)
        try manager.copyItem(at: workspace.appendingPathComponent("journey-current.json"), to: live)
        show(window, workspace: workspace)
        _ = try await anchor("release-detail-\(android)")
        try await click("journey-stage-build", in: window)
        try await visible("section-build")
        try await click("journey-stage-setup", in: window)
        try await visible("section-registration")
        // 掲載画像の手順は、次の一手が掲載画像のときだけ積み込みの下に出る。押すと中央の手順が見える。
        guard DeliveryCheckAnchor.views["journey-screenshot-route"] == nil else {
            throw Failure(description: "次の一手が掲載画像でないのに、掲載画像の手順が出ています")
        }
        try manager.removeItem(at: live)
        try manager.copyItem(at: workspace.appendingPathComponent("journey-screenshots.json"), to: live)
        show(window, workspace: workspace)
        _ = try await anchor("release-detail-\(android)")
        for key in ["shoot", "compose", "look", "import"] { _ = try await anchor("journey-screenshot-\(key)") }
        try await click("journey-screenshot-route", in: window)
        try await visible("section-screenshots")
        for key in ["shoot", "compose", "look", "import"] { _ = try await anchor("screenshot-route-\(key)") }
        try await capture(window, workspace: workspace, name: "screenshots")

        // 次の一手の正本は journey.next で、中央の「次にすること」がその作業を出す。
        let listed = try cli(workspace, ["list"])["releases"] as? [[String: Any]]
        func steps(_ id: String, _ phase: String?) -> [[String: Any]] {
            let workflow = listed?.first { $0["id"] as? String == id }?["workflow"] as? [String: Any]
            let name = phase ?? workflow?["default_phase"] as? String ?? ""
            return (workflow?["phases"] as? [String: [[String: Any]]])?[name] ?? []
        }
        // 前半でテストを記録し終えた Android は、完了した作業だけが残る。それを指すときは「完了」を出し、作業名は出さない。
        guard let done = steps(android, nil).last, done["state"] as? String == "complete",
              let doneCode = done["code"] as? String else { throw Failure(description: "Androidのテスト完了を読めません") }
        var document = try JSONSerialization.jsonObject(with: Data(contentsOf: live)) as? [String: Any] ?? [:]
        let finished = document.merging(["next": ["code": doneCode, "title": "完了した作業"]]) { $1 }
        try JSONSerialization.data(withJSONObject: finished).write(to: live)
        show(window, workspace: workspace)
        _ = try await anchor("release-detail-\(android)")
        _ = try await anchor("next-finished")
        guard DeliveryCheckAnchor.views["next-title-\(doneCode)/\(done["device"] as? String ?? "")"] == nil else {
            throw Failure(description: "完了した作業が次にすることに出ています")
        }

        // 先頭ではない作業を指すときも、その作業を出す。未完了の作業が並ぶ iOS の本番工程で確かめる。
        let production = steps(ios, "production")
        guard production.count > 1,
              let target = production.last(where: { $0["state"] as? String != "complete" }),
              let code = target["code"] as? String, production.first?["code"] as? String != code else {
            throw Failure(description: "iOSの本番の作業一覧を読めません")
        }
        document["next"] = ["code": code, "title": "最後の作業へ移動"]
        document["phase"] = "production"
        try JSONSerialization.data(withJSONObject: document).write(to: live)
        show(window, workspace: workspace)
        _ = try await anchor("release-detail-\(android)")
        try await click("release-\(ios)", in: window)
        _ = try await anchor("release-detail-\(ios)")
        let device = target["device"] as? String ?? ""
        _ = try await anchor("next-title-\(code)/\(device)")
        try await visible("section-next")
        guard DeliveryCheckAnchor.views["journey-next"] == nil else { throw Failure(description: "次の一手が現在地パネルに出ています") }
        try await capture(window, workspace: workspace, name: "next")
        // 以降は、テストを終えた Android の状態で続ける。
        try JSONSerialization.data(withJSONObject: finished).write(to: live)

        // 実行中の表示と、終了後の1行。
        let delay = workspace.appendingPathComponent("ui-delay")
        try Data().write(to: delay)
        show(window, workspace: workspace)
        _ = try await anchor("release-detail-\(android)")
        try await click("release-details", in: window, disclosure: true)
        try await click("journey-stage-preflight", in: window)
        // 一覧の読み直しは作業に数えない。実行中として出すのは、本人が始めた操作だけ。
        guard DeliveryCheckAnchor.views["journey-activity-running"] == nil else { throw Failure(description: "一覧の読み込みが作業中と表示されています") }
        try await click("preflight-open", in: window)
        _ = try await anchor("journey-activity-running")
        try await capture(window, workspace: workspace, name: "running")
        _ = try await anchor("preflight-content")
        try manager.removeItem(at: delay)
        try await closeSheet(window)
        _ = try await anchor("journey-activity-result")
        try await capture(window, workspace: workspace, name: "finished")

        // 閉じて、開き直せる。
        try await click("journey-toggle", in: window)
        try await Task.sleep(for: .milliseconds(600))
        if let rail = DeliveryCheckAnchor.views["journey-rail"], !rail.isHiddenOrHasHiddenAncestor, !rail.visibleRect.isEmpty {
            let frame = rail.convert(rail.bounds, to: nil)
            if frame.width > 1, frame.minX < (window.contentView?.bounds.width ?? 0) - 1 {
                throw Failure(description: "現在地パネルを閉じられません \(frame)")
            }
        }
        try await click("journey-toggle", in: window)
        _ = try await anchor("journey-rail")
        try manager.removeItem(at: live)
    }

    /// 未選択なら一覧付きのシンプル表示で開き、アプリを選ぶと一覧がたたまれる。
    /// 選んだ表示は、画面を作り直しても同じ。
    private static func checkSimple(_ window: NSWindow, workspace: URL, board: NSPasteboard) async throws {
        defer { UserDefaults.standard.removeObject(forKey: "simpleStatus") }
        window.contentView = nil
        UserDefaults.standard.removeObject(forKey: "simpleStatus")
        show(window, workspace: workspace)
        try await visible("simple-title")
        try await visible("release-\(android)")
        try await visible("release-\(ios)")
        try await gone("release-detail-\(android)")
        try await capture(window, workspace: workspace, name: "simple-initial")

        // 最初から選択されているアプリをもう一度押しても一覧は閉じる。
        try await click("release-\(android)", in: window)
        try await visible("simple-title")
        try await gone("release-\(ios)")
        try await capture(window, workspace: workspace, name: "simple")

        // 一覧を出して別のバージョンを選ぶと、一覧はまたたたまれる。
        try await click("simple-back", in: window)
        try await click("release-\(ios)", in: window)
        _ = try await anchor("simple-title")
        try await gone("release-\(ios)")

        // 「詳細」で、選んだバージョンのまま今までの画面に戻る。
        try await click("simple-details", in: window)
        _ = try await anchor("release-detail-\(ios)")
        try await gone("simple-title")

        // 「詳細」と選択したiOS版の両方が復元される。
        show(window, workspace: workspace, restore: true)
        _ = try await anchor("release-detail-\(ios)")
        try await gone("simple-title")
        try await capture(window, workspace: workspace, name: "saved-detail")

        // 「シンプル表示」に切り替えた直後は一覧が閉じ、開き直すと一覧も出る。
        try await click("simple-open", in: window)
        _ = try await anchor("simple-title")
        try await gone("release-\(ios)")
        guard UserDefaults.standard.object(forKey: "simpleStatus") as? Bool == true else {
            throw Failure(description: "シンプル表示の選択が保存されていません")
        }
        show(window, workspace: workspace)
        _ = try await anchor("simple-title")
        _ = try await anchor("release-\(ios)")
        try await checkSimpleAsk(window, workspace: workspace, board: board)
        try await checkManualRecheck(window, workspace: workspace)
        try await checkDeviceRetry(window, workspace: workspace)
        try await checkSimpleQuestion(window, workspace: workspace)
        try await checkSimpleStore(window, workspace: workspace)
        try await checkSimpleReview(window, workspace: workspace)
        try await checkPractice(window, workspace: workspace)
        try await checkSolo(window, workspace: workspace)
    }

    /// 一覧が空のときに練習を中断。画面を作り直し、明示的に選んだときだけ追加画面に移る。
    private static func checkPractice(_ window: NSWindow, workspace: URL) async throws {
        let empty = workspace.appendingPathComponent("list-fault.json")
        let key = "practice.common.v1"
        let defaults = UserDefaults.standard
        let previous = defaults.string(forKey: key)
        defer {
            defaults.set(previous, forKey: key)
            try? FileManager.default.removeItem(at: empty)
        }
        defaults.removeObject(forKey: key)
        try Data(#"{"releases":[],"legacy":[]}"#.utf8).write(to: empty)
        show(window, workspace: workspace)
        try await capture(window, workspace: workspace, name: "empty-pad")
        try await click("practice-open", in: window)
        try await click("practice-next", in: window)
        try await click("practice-hold", in: window)
        try await waitForSheetToClose(window)
        guard defaults.string(forKey: key) == DeliveryPractice.held.rawValue else {
            throw Failure(description: "保留した画像の確認に戻れません")
        }
        show(window, workspace: workspace)
        try await click("practice-open", in: window)
        try await visible("simple-attention")
        try await capture(window.attachedSheet ?? window, workspace: workspace, name: "practice-held")
        try await click("practice-next", in: window)
        guard defaults.string(forKey: key) == DeliveryPractice.corrected.rawValue,
              DeliveryCheckAnchor.views["practice-add"] == nil else {
            throw Failure(description: "差し替えだけで確認済みになりました")
        }
        try await click("practice-next", in: window)
        try await click("practice-add", in: window)
        // 初めての追加では、開発者アカウントを先に一度だけ聞く。「あとで」で追加へ進み、次からは聞かない。
        // 読み込みの間は「あとで」を押せない。Xcodeを初めて調べるMacでは数秒かかるので、答えの欄が出るまで待つ。
        _ = try await anchor("developer-naming")
        try await capture(window.attachedSheet ?? window, workspace: workspace, name: "developer-first")
        try await click("developer-later", in: window)
        _ = try await anchor("guide-folder")
        try checkDeveloperEntry(workspace)
        try await capture(window.attachedSheet ?? window, workspace: workspace, name: "add-folder")
        try await closeSheet(window)
        try await visible("list-empty")
        try await checkFirstRun(window, workspace: workspace)
    }

    /// 初めて起動した人への短い案内。3画面を順に進み、窓を閉じずに、選んだ行き先と「聞き終えた」ことを渡す。
    private static func checkFirstRun(_ window: NSWindow, workspace: URL) async throws {
        var result: (FirstRunView.Destination, Bool)?
        var touched = 0
        func open(_ size: NSSize) {
            result = nil
            touched = 0
            window.contentView = NSHostingView(rootView: FirstRunView(
                workspace: workspace, touched: { touched += 1 }, finish: { result = ($0, $1) })
                .frame(minWidth: 820, minHeight: 580)
                .background { Color.clear.launchTowerCheckID("delivery-idle") })
            window.setContentSize(size)
        }
        func finished() async throws -> (FirstRunView.Destination, Bool) {
            for _ in 0..<100 {
                if let result { return result }
                try await Task.sleep(for: .milliseconds(80))
            }
            throw Failure(description: "短い案内が終わりません")
        }
        // いちばん小さい窓でも、主なボタンまで届く。
        open(NSSize(width: 820, height: 580))
        try await capture(window, workspace: workspace, name: "first-run-welcome")
        guard touched == 0 else { throw Failure(description: "開いただけで操作したことになっています") }
        try await click("first-run-next", in: window)
        _ = try await anchor("developer-naming")
        try await capture(window, workspace: workspace, name: "first-run-account")
        try await click("developer-later", in: window)
        _ = try await anchor("first-run-add")
        guard window.isVisible, touched > 0 else { throw Failure(description: "「あとで」で窓が閉じたか、操作を伝えていません") }
        try await capture(window, workspace: workspace, name: "first-run-start")
        try await click("first-run-add", in: window)
        guard try await finished() == (.add, true) else { throw Failure(description: "案内からアプリの追加へ進みません") }
        open(NSSize(width: 980, height: 690))
        try await click("first-run-skip", in: window)
        guard try await finished() == (.list, false) else { throw Failure(description: "案内を1回で飛ばせません") }
    }

    /// 実際のローカル確認票と合成したストア応答を組み合わせ、承認の対象と引数を照合する。
    private static func checkSimpleReview(_ window: NSWindow, workspace: URL) async throws {
        let live = workspace.appendingPathComponent("journey-fixture.json")
        let answer = workspace.appendingPathComponent("submit-fixture.json")
        let log = workspace.appendingPathComponent("calls.jsonl")
        func calls() throws -> [[String]] {
            try String(contentsOf: log, encoding: .utf8).split(separator: "\n")
                .map { try JSONDecoder().decode([String].self, from: Data($0.utf8)) }
        }
        let next: [String: Any] = ["code": "approval", "title": "審査への提出の承認", "owner": "owner",
                                   "state": "waiting", "review_summary": true,
                                   "command": ["approval-packet", ios, "--action", "submit"]]
        let journey: [String: Any] = ["phase": "production", "current": "review", "turn": "owner",
                                      "stages": [], "next": next]
        try JSONSerialization.data(withJSONObject: journey).write(to: live)
        defer {
            try? FileManager.default.removeItem(at: live)
            try? FileManager.default.removeItem(at: answer)
        }
        let packet = try cli(workspace, ["approval-packet", ios])["approval_packet"] as? [String: Any]
        guard let sections = packet?["sections"] else { throw Failure(description: "確認票がありません") }
        func respond(_ result: [String: Any]) throws {
            try JSONSerialization.data(withJSONObject: result).write(to: answer, options: .atomic)
        }
        var expected = try calls()
        try respond(["state": "confirmation_required", "confirmation": String(repeating: "a", count: 64), "sections": sections])
        show(window, workspace: workspace)
        try await click("release-\(ios)", in: window)
        try await click("simple-review-open", in: window)
        _ = try await anchor("simple-review-summary")
        guard try calls() == expected, window.attachedSheet == nil,
              DeliveryCheckAnchor.views["simple-review-submit"] == nil,
              DeliveryCheckAnchor.views["simple-review-save"] == nil else {
            throw Failure(description: "全文の確認前に承認へ進みました")
        }
        try await capture(window, workspace: workspace, name: "review-summary")
        try await click("simple-review-read", in: window)
        _ = try await anchor("simple-review-full")
        expected.append(["submit", ios])
        try await capture(window, workspace: workspace, name: "review-full")
        try await click("simple-review-back", in: window)
        _ = try await anchor("simple-review-summary")
        guard try calls() == expected, window.attachedSheet == nil else {
            throw Failure(description: "戻る操作で承認しました")
        }
        for (button, flag) in [("save", "--save-approval"), ("submit", "--approve")] {
            let digest = String(repeating: button == "save" ? "b" : "c", count: 64)
            try respond(["state": "confirmation_required", "confirmation": digest, "sections": sections])
            try await click("simple-review-read", in: window)
            _ = try await anchor("simple-review-full")
            expected.append(["submit", ios])
            guard try calls() == expected else { throw Failure(description: "全文を開くだけで承認しました") }
            try respond(button == "save" ? ["state": "approval_saved", "confirmation": digest] : ["error": "確認後に内容が変わりました。"])
            if button == "save" {
                let submit = try await anchor("simple-review-submit")
                submit.scrollToVisible(submit.bounds)
                try await capture(window, workspace: workspace, name: "review-actions")
            }
            try await click("simple-review-\(button)", in: window)
            guard try calls() == expected else { throw Failure(description: "確認前に承認の保存または提出を始めました") }
            try await click("send-confirm", in: window)
            try await click("simple-review-\(button)", in: window)
            expected.append(["submit", ios, flag, digest])
            _ = try await anchor("simple-review-open")
            guard try calls() == expected else { throw Failure(description: "承認の種類・版・確認値が違います") }
            try await capture(window, workspace: workspace, name: "review-after-\(button)")
            if button == "save" { try await click("simple-review-open", in: window) }
        }
        _ = try await anchor("simple-attention")
        try await click("simple-review-open", in: window)
        try respond(["state": "confirmation_required", "confirmation": String(repeating: "d", count: 64), "sections": []])
        try await click("simple-review-read", in: window)
        _ = try await anchor("simple-attention")
        guard DeliveryCheckAnchor.views["simple-review-submit"] == nil, window.attachedSheet == nil else {
            throw Failure(description: "全文のない確認票で承認できます")
        }
    }

    /// 質問に答えて進める画面。点を全部見るまで「問題ない」で進まず、答えたら保存し、続きを進め、確認票だけを渡す。
    private static func checkSolo(_ window: NSWindow, workspace: URL) async throws {
        let answer = workspace.appendingPathComponent("solo-fixture.json")
        let log = workspace.appendingPathComponent("calls.jsonl")
        func calls() -> [[String]] {
            ((try? String(contentsOf: log, encoding: .utf8)) ?? "").split(separator: "\n")
                .compactMap { try? JSONDecoder().decode([String].self, from: Data($0.utf8)) }.filter { $0.first == "solo" }
        }
        func respond(_ phase: String, _ headline: String, _ rest: [String: Any]) throws {
            var sheet: [String: Any] = ["app": "fixture", "name": "Fixture", "release": ios, "version": "1.0.12", "build": "108", "phase": phase,
                                        "headline": headline, "questions": [], "problems": [], "waiting": [], "later": 0, "can_run": true]
            sheet.merge(rest) { $1 }
            try JSONSerialization.data(withJSONObject: ["solo": sheet]).write(to: answer)
        }
        func question(_ id: String, _ ask: String, points: [[String: String]] = []) -> [String: Any] {
            ["id": id, "kind": "choice", "title": ask, "ask": ask, "how": "iPhoneで開いて確かめます。", "link": "https://example.com", "stamp": "s-\(id)",
             "evidence": ["最新の版 1.0.12（108）"], "points": points, "note_for": ["problem"], "problem": false, "fix": "",
             "options": [["value": "ok", "label": "問題ない"], ["value": "problem", "label": "問題がある"]]]
        }
        defer { try? FileManager.default.removeItem(at: answer) }
        // いくつでも選べる質問と、前の判断がある点検の指摘。見た目だけを残す。
        var many = question("many", "端末の外へ送る情報は、どれですか。")
        many["kind"] = "many"
        many["options"] = [["value": "contact_info", "label": "連絡先（名前・メールアドレス・電話番号など）"], ["value": "usage", "label": "使い方の記録（操作・利用状況）"]]
        var judged = question("judged", "暗号化の申告（ITSAppUsesNonExemptEncryption）がありません。どうしますか。")
        judged["options"] = [["value": "fixed", "label": "アプリを直した（点検をやり直す）"], ["value": "na", "label": "このアプリには当てはまらない（理由を書く）"]]
        judged["note_for"] = ["na"]
        judged["previous"] = ["value": "na", "label": "このアプリには当てはまらない", "note": "App Store Connectの画面で答えている"]
        for (name, item) in [("solo-many", many), ("solo-finding", judged)] {
            try respond("work", "", ["questions": [item]])
            window.contentView = NSHostingView(rootView: SoloPane(workspace: workspace, opening: ios, finished: {}) { _ in })
            window.setContentSize(NSSize(width: 660, height: 580))
            try await Task.sleep(for: .seconds(1))
            _ = try await anchor("solo-ask")
            if name == "solo-finding" { try await click("solo-option-na", in: window, whileBusy: true); _ = try await anchor("solo-note") }
            try await capture(window, workspace: workspace, name: name)
        }
        try? FileManager.default.removeItem(at: log)
        try respond("begin", "", ["questions": [question("first", "起動して、主な画面を開けますか？"),
                                                question("second", "次の点は、すべて合っていますか？", points: [["id": "a", "label": "アプリ名"], ["id": "b", "label": "サポートのURL"]])]])
        var approved: [String] = []
        window.contentView = NSHostingView(rootView: SoloPane(workspace: workspace, opening: ios, finished: {}) { approved.append($0.action) })
        window.setContentSize(NSSize(width: 660, height: 580))
        _ = try await anchor("solo-ask")
        try await capture(window, workspace: workspace, name: "solo-question")
        try await click("solo-option-ok", in: window, whileBusy: true)
        try await Task.sleep(for: .milliseconds(400))
        try await capture(window, workspace: workspace, name: "solo-points")
        // 点を見ていない「問題ない」は、次へ進まず、保存もしない。
        try await click("solo-option-ok", in: window, whileBusy: true)
        _ = try await anchor("solo-error")
        guard calls().count == 1 else { throw Failure(description: "確かめていない点があるのに、答えを保存しました") }
        try respond("work", "答えは済みました。続きを進められます。", [:])
        try await click("solo-option-problem", in: window, whileBusy: true)
        _ = try await anchor("solo-note")
        guard calls().count == 1 else { throw Failure(description: "理由のない「問題がある」を保存しました") }
        try await capture(window, workspace: workspace, name: "solo-note")
        window.contentView = NSHostingView(rootView: SoloPane(workspace: workspace, opening: ios, finished: {}) { approved.append($0.action) })
        _ = try await anchor("solo-headline")
        try respond("work", "止まっている所があります。", ["problems": [["code": "build", "title": "ビルドに失敗しました", "why": "署名の証明書が見つかりません。",
                                                          "do": "Xcodeの設定で、開発者のアカウントにサインインします。", "details": ["No signing certificate"]]]])
        try await click("solo-run", in: window, whileBusy: true)
        for _ in 0..<100 where calls().last != ["solo", ios, "--run", "--to-store"] { try await Task.sleep(for: .milliseconds(100)) }
        guard calls().last == ["solo", ios, "--run", "--to-store"] else { throw Failure(description: "続きの作業が呼ばれていません") }
        try await Task.sleep(for: .milliseconds(600))
        try await capture(window, workspace: workspace, name: "solo-problem")
        try respond("approve", "審査に提出できます。", ["can_run": false, "approval": ["action": "submit", "title": "審査に提出", "release": ios]])
        try await click("solo-run", in: window, whileBusy: true)
        _ = try await anchor("solo-approve")
        try await capture(window, workspace: workspace, name: "solo-approve")
        guard approved.isEmpty else { throw Failure(description: "押す前に確認票へ進みました") }
        try await click("solo-approve", in: window, whileBusy: true)
        for _ in 0..<50 where approved.isEmpty { try await Task.sleep(for: .milliseconds(100)) }
        guard approved == ["submit"] else { throw Failure(description: "確認票へ進みません") }
    }

    /// 公開中のアプリの次のバージョンを、画面を押すだけで、登録から公開の確認まで通す。配信エンジンは本物、ストア・ビルド・Touch ID は模擬。
    private static func checkSoloJourney(_ window: NSWindow, workspace: URL) async throws {
        let script = Bundle.main.resourceURL?.appendingPathComponent("LaunchTowerTools/delivery/launchtower.py").path ?? ""
        func engine(_ arguments: [String]) async throws -> Data {
            try await Task.detached { try LaunchTowerBridge.shared.call(script: script, workspace: workspace.path, arguments: ["solo"] + arguments) }.value
        }
        func sheet(_ target: String) async throws -> SoloSheet {
            let response = try JSONDecoder().decode(SoloResponse.self, from: try await engine([target]))
            guard let sheet = response.solo else { throw Failure(description: "質問を読めません \(response.error ?? "")") }
            return sheet
        }
        func world(_ event: String) async throws -> [String: Any] {
            let answer = try JSONSerialization.jsonObject(with: try await engine(["world", event])) as? [String: Any]
            guard let state = answer?["world"] as? [String: Any] else { throw Failure(description: "模擬のストアが答えません \(answer ?? [:])") }
            return state
        }
        var approval: SoloSheet.Approval?
        func open(_ target: String) async throws {
            // 「確認票を読む」で前の画面は閉じる。もう一度出し、前の画面のボタンを新しい画面のものと取り違えない。
            window.isReleasedWhenClosed = false
            window.contentView = NSView()
            for _ in 0..<100 where DeliveryCheckAnchor.views.keys.contains(where: { $0.hasPrefix("solo-") }) { try await Task.sleep(for: .milliseconds(50)) }
            window.contentView = NSHostingView(rootView: SoloPane(workspace: workspace, opening: target, finished: {}) { approval = $0 })
            window.setContentSize(NSSize(width: 660, height: 580))
            window.makeKeyAndOrderFront(nil)
        }
        func write(_ text: String, at id: String) async throws {
            try await click(id, in: window, whileBusy: true)
            try await Task.sleep(for: .milliseconds(200))
            // アプリが前面にないときは、押しても入力欄が選ばれない。画面にある入力欄を選ぶ。
            if !(window.firstResponder is NSTextView) {
                func field(_ view: NSView) -> NSView? {
                    if (view as? NSTextView)?.isEditable == true || (view as? NSTextField)?.isEditable == true { return view }
                    return view.subviews.lazy.compactMap(field).first
                }
                if let found = window.contentView.flatMap(field) { window.makeFirstResponder(found) }
            }
            guard let field = window.firstResponder as? NSTextView else {
                throw Failure(description: "入力欄を開けません \(id) \(String(describing: window.firstResponder)) key=\(window.isKeyWindow)")
            }
            field.selectAll(nil)
            field.insertText(text, replacementRange: NSRange(location: NSNotFound, length: 0))
        }
        var target = "shelf"
        var answered = 0
        var runs = 0
        var photographed: Set<String> = []
        var known: [String: SoloSheet.Question] = [:]
        // 画面に出ているものだけを見て、本人と同じように押す。確認票のボタンか、公開の終わりまで続ける。
        func advance() async throws {
            var still = 0
            while still < 1500 {
                let shown = DeliveryCheckAnchor.views
                if shown["solo-approve"] != nil {
                    try await capture(window, workspace: workspace, name: "world-approve-\(approval?.action ?? "first")")
                    try await click("solo-approve", in: window, whileBusy: true)
                    return
                }
                if shown["solo-run"] != nil, shown["solo-state"] != nil {
                    runs += 1
                    guard runs <= 40 else { throw Failure(description: "「続きを進める」を押しても先へ進みません") }
                    try await click("solo-run", in: window, whileBusy: true)
                    try await Task.sleep(for: .milliseconds(300))
                    still = 0
                    continue
                }
                guard let id = shown.keys.first(where: { $0.hasPrefix("solo-question-") })?.dropFirst("solo-question-".count).description else {
                    if shown["solo-headline"] != nil, try await sheet(target).phase == "done" { return }
                    still += 1
                    try await Task.sleep(for: .milliseconds(100))
                    continue
                }
                if known[id] == nil {
                    let now = try await sheet(target)
                    target = now.target
                    known = Dictionary(uniqueKeysWithValues: now.questions.map { ($0.id, $0) })
                }
                guard let question = known.removeValue(forKey: id) else { still += 1; try await Task.sleep(for: .milliseconds(100)); continue }
                for point in question.points { try await click("solo-point-\(point.id)", in: window, whileBusy: true) }
                if photographed.insert(question.points.isEmpty ? question.kind : "points").inserted {
                    try await capture(window, workspace: workspace, name: "world-\(question.points.isEmpty ? question.kind : "points")")
                }
                switch question.kind {
                case "choice":
                    guard let first = question.options.first else { throw Failure(description: "選べる答えがありません \(id)") }
                    try await click("solo-option-\(first.value)", in: window, whileBusy: true)
                    if question.note_for.contains(first.value) {
                        try await write("内容を読んで確かめた理由", at: "solo-note")
                        try await click("solo-next", in: window, whileBusy: true)
                    }
                case "many":
                    guard let first = question.options.first else { throw Failure(description: "選べる答えがありません \(id)") }
                    try await click("solo-many-\(first.value)", in: window, whileBusy: true)
                    try await click("solo-next", in: window, whileBusy: true)
                default:
                    if question.starters?.isEmpty == false {
                        // 用意した文を押して入れ、書き足す。
                        try await click("solo-starter-0", in: window, whileBusy: true)
                        try await click("solo-starter-1", in: window, whileBusy: true)
                        try await Task.sleep(for: .milliseconds(200))
                        try await capture(window, workspace: workspace, name: "world-notes")
                    } else if (question.value ?? "").isEmpty { try await write("・並べ替えを速くしました。", at: "solo-text") }
                    try await click("solo-next", in: window, whileBusy: true)
                }
                answered += 1
                still = 0
                // 押した質問が画面から消えるのを待つ。最後の答えは、保存が終わると次の画面に変わる。
                for _ in 0..<600 where DeliveryCheckAnchor.views["solo-question-\(id)"] != nil { try await Task.sleep(for: .milliseconds(50)) }
            }
            throw Failure(description: "画面が先へ進みません \(DeliveryCheckAnchor.views.keys.sorted())")
        }
        try await open(target)
        try await advance()
        guard approval?.action == "submit", let version = approval?.release else { throw Failure(description: "提出の確認票へ進みません \(String(describing: approval))") }
        target = version
        guard try await world("approve")["version"] as? String == "WAITING_FOR_REVIEW" else { throw Failure(description: "審査に出ていません") }
        _ = try await world("reviewed")
        known = [:]
        try await open(target)
        try await advance()
        guard approval?.action == "publish" else { throw Failure(description: "公開の確認票へ進みません \(String(describing: approval))") }
        let published = try await world("approve")["published"] as? [String: String]
        guard published == ["version": "1.1.2", "build": "114"] else { throw Failure(description: "公開したものが違います \(String(describing: published))") }
        known = [:]
        try await open(target)
        try await advance()
        guard try await sheet(target).phase == "done" else { throw Failure(description: "公開の確認まで進みません") }
        try await capture(window, workspace: workspace, name: "world-done")
        FileHandle.standardError.write(Data("solo journey: \(answered) answers, published 1.1.2 (114)\n".utf8))
    }

    /// その場の質問。選択肢が同じ重さのボタンで並び、押すと、その答えだけを保存する。応答は合成で、設定は変えない。
    private static func checkSimpleQuestion(_ window: NSWindow, workspace: URL) async throws {
        let manager = FileManager.default
        let live = workspace.appendingPathComponent("journey-fixture.json")
        let answer = workspace.appendingPathComponent("start-fixture.json")
        let log = workspace.appendingPathComponent("calls.jsonl")
        func calls() -> [[String]] {
            ((try? String(contentsOf: log, encoding: .utf8)) ?? "").split(separator: "\n")
                .compactMap { try? JSONDecoder().decode([String].self, from: Data($0.utf8)) }
        }
        try? manager.removeItem(at: live)
        try manager.copyItem(at: workspace.appendingPathComponent("journey-question.json"), to: live)
        try Data(#"{"start_missing":{"app":"fixture","missing":[],"next":"","added":["ios.public_pages"]}}"#.utf8).write(to: answer)
        defer {
            try? manager.removeItem(at: live)
            try? manager.removeItem(at: answer)
        }
        show(window, workspace: workspace)
        for value in ["existing", "github_pages", "own_site"] { _ = try await anchor("simple-answer-\(value)") }
        guard DeliveryCheckAnchor.views["simple-question-sheet"] == nil, DeliveryCheckAnchor.views["simple-ask-copy"] == nil else {
            throw Failure(description: "質問の選択肢のほかに、別のボタンが出ています")
        }
        try await capture(window, workspace: workspace, name: "simple-question")

        let before = calls().count
        try await click("simple-answer-github_pages", in: window)
        for _ in 0..<100 where calls().count == before { try await Task.sleep(for: .milliseconds(100)) }
        guard calls().count == before + 1,
              calls().last == ["start", "--app", "fixture", "--missing", "--answers-json", #"{"pages_place":"github_pages"}"#] else {
            throw Failure(description: "質問の答えが、選んだ値だけの保存として呼ばれていません \(calls().last ?? [])")
        }
        // 応答は合成なので、質問は残る。保存の後も、同じ画面に戻る。
        _ = try await anchor("simple-answer-existing")
    }

    /// ストアの画面でする作業。まとめて並び、最初はストアを開くボタンだけが出る。
    /// 開くボタンは、あることだけを見る（押すとブラウザが開く）。
    private static func checkSimpleStore(_ window: NSWindow, workspace: URL) async throws {
        let manager = FileManager.default
        let live = workspace.appendingPathComponent("journey-fixture.json")
        try? manager.removeItem(at: live)
        try manager.copyItem(at: workspace.appendingPathComponent("journey-store.json"), to: live)
        defer { try? manager.removeItem(at: live) }
        show(window, workspace: workspace)
        _ = try await anchor("simple-store-list")
        _ = try await anchor("simple-store-open")
        guard DeliveryCheckAnchor.views["simple-store-again"] == nil else {
            throw Failure(description: "ストアを開く前から、終わったことを伝えるボタンが出ています")
        }
        try await capture(window, workspace: workspace, name: "simple-store")
    }

    /// AIアシスタントに頼める作業。文面をコピーすると「できた」に変わり、「できた」は点検をやり直すだけでストアに送らない。
    /// フォルダを開くボタンは、あることだけを見る（押すと Finder が開く）。応答は合成で、ビルドにもストアにも触れない。
    private static func checkSimpleAsk(_ window: NSWindow, workspace: URL, board: NSPasteboard) async throws {
        let manager = FileManager.default
        let live = workspace.appendingPathComponent("journey-fixture.json")
        let answer = workspace.appendingPathComponent("go-fixture.json")
        let log = workspace.appendingPathComponent("calls.jsonl")
        func calls() -> [[String]] {
            ((try? String(contentsOf: log, encoding: .utf8)) ?? "").split(separator: "\n")
                .compactMap { try? JSONDecoder().decode([String].self, from: Data($0.utf8)) }
        }
        let fixture = workspace.appendingPathComponent("journey-ask.json")
        guard let text = try JSONDecoder().decode(Journey.self, from: Data(contentsOf: fixture)).next?.ask?.text else {
            throw Failure(description: "フィクスチャに、頼む文面がありません")
        }
        try? manager.removeItem(at: live)
        var document = try JSONSerialization.jsonObject(with: Data(contentsOf: fixture)) as! [String: Any]
        var next = document["next"] as! [String: Any]
        let key = (UUID().uuidString + UUID().uuidString).replacingOccurrences(of: "-", with: "")
        let saved = UserDefaults.standard.data(forKey: "handoffStates.v1")
        next["handoff_key"] = key
        next["before_publish"] = 2
        document["phase"] = "production"
        document["current"] = "publish"
        document["stages"] = [["key": "publish", "title": "公開", "state": "attention", "owner": "operator"]]
        document["next"] = next
        try JSONSerialization.data(withJSONObject: document).write(to: live)
        defer {
            UserDefaults.standard.set(saved, forKey: "handoffStates.v1")
            try? manager.removeItem(at: live)
            try? manager.removeItem(at: answer)
        }
        show(window, workspace: workspace)
        try await click("release-\(ios)", in: window)
        _ = try await anchor("simple-ask-copy")
        _ = try await anchor("simple-ask-open")
        try await visible("simple-before-publish")
        guard DeliveryCheckAnchor.views["simple-ask-done"] == nil else {
            throw Failure(description: "頼む前から「できた」が出ています")
        }
        try await capture(window, workspace: workspace, name: "simple-ask")

        board.clearContents()
        try await click("simple-ask-copy", in: window)
        _ = try await anchor("simple-ask-done")
        guard board.string(forType: .string) == text else { throw Failure(description: "頼む文面がコピーされていません") }
        try await gone("simple-ask-open")
        try await capture(window, workspace: workspace, name: "simple-ask-copied")

        // 再起動時にクリップボードの内容が違っても、コピーし直せる。貼り付けも送信も自動化しない。
        board.clearContents()
        _ = board.setString("別の内容", forType: .string)
        show(window, workspace: workspace)
        try await click("release-\(ios)", in: window)
        _ = try await anchor("simple-ask-arrange")
        try await click("simple-ask-copy", in: window)
        _ = try await anchor("simple-ask-done")
        guard board.string(forType: .string) == text else { throw Failure(description: "再開した依頼の文面がコピーされていません") }

        // コピーと依頼は別の操作。依頼を記録しても作業を起動しない。
        try Data(#"""
        {"go":{"state":"in_progress","app":"fixture","releases":[],"left":{"person":[],"agent":[],"store":[]},"next":""}}
        """#.utf8).write(to: answer)
        let prior = calls()
        let copied = SimpleStatus.Handoffs(UserDefaults.standard.data(forKey: "handoffStates.v1") ?? Data())
        guard copied.state(key) == .copied else { throw Failure(description: "コピーだけで依頼済みになりました") }
        try await click("simple-ask-arrange", in: window)
        _ = try await anchor("simple-ask-receive")
        let arranged = SimpleStatus.Handoffs(UserDefaults.standard.data(forKey: "handoffStates.v1") ?? Data())
        guard calls() == prior, arranged.state(key) == .arranged else {
            throw Failure(description: "外部への依頼の記録で作業が始まったか、記録が残っていません")
        }
        // 再開後も、再コピーと受領の記録では作業を起動しない。
        show(window, workspace: workspace)
        try await click("release-\(ios)", in: window)
        _ = try await anchor("simple-ask-receive")
        let previous = calls()
        try await click("simple-ask-copy", in: window)
        try await gone("simple-ask-done")
        try await click("simple-ask-receive", in: window)
        _ = try await anchor("simple-ask-done")
        let received = SimpleStatus.Handoffs(UserDefaults.standard.data(forKey: "handoffStates.v1") ?? Data())
        guard calls() == previous, received.state(key) == .received else {
            throw Failure(description: "再コピーと受領だけで作業が始まったか、受領の記録が残っていません")
        }
        let before = calls().count
        try await click("simple-ask-done", in: window)
        for _ in 0..<100 where calls().count == before { try await Task.sleep(for: .milliseconds(100)) }
        _ = try await anchor("delivery-idle")
        guard Array(calls().dropFirst(before)) == [["prepare", ios]] else {
            throw Failure(description: "「できた」で、点検のやり直し以外が呼ばれたか、何も呼ばれていません")
        }
        // 合成した点検結果に掲載原稿の項目がない。受領済みのまま再試行できる。
        _ = try await anchor("simple-ask-copy")
        _ = try await anchor("simple-ask-done")
    }

    private static func checkManualRecheck(_ window: NSWindow, workspace: URL) async throws {
        let live = workspace.appendingPathComponent("journey-fixture.json")
        let answer = workspace.appendingPathComponent("go-fixture.json")
        let log = workspace.appendingPathComponent("calls.jsonl")
        let fixture = workspace.appendingPathComponent("journey-ask.json")
        var document = try JSONSerialization.jsonObject(with: Data(contentsOf: fixture)) as! [String: Any]
        defer {
            try? FileManager.default.removeItem(at: live)
            try? FileManager.default.removeItem(at: answer)
        }
        // The fixture worker records prepare and returns a local result without building or submitting.
        try Data("{}".utf8).write(to: answer)
        document["next"] = ["code": "source", "title": "手動確認の記録", "owner": "owner",
                            "state": "blocked", "category": "owner_action",
                            "reason": "対象版で手動確認が必要です。", "resume_when": "記録を更新して再点検してください。"]
        document["manual_fixture"] = "MANUAL-READINESS-MISSING"
        try JSONSerialization.data(withJSONObject: document).write(to: live, options: .atomic)
        show(window, workspace: workspace)
        try await click("release-\(ios)", in: window)
        try await visible("manual-template")
        try await visible("manual-location")
        try await gone("simple-ask-copy")
        try await capture(window, workspace: workspace, name: "manual-missing")
        document["manual_fixture"] = "MANUAL-DEMO-ACCOUNT-FAILED"
        try JSONSerialization.data(withJSONObject: document).write(to: live, options: .atomic)
        show(window, workspace: workspace, restore: true)
        _ = try await anchor("manual-location")
        try await gone("manual-template")
        try await gone("simple-ask-copy")
        let before = try Data(contentsOf: log).count
        try await click("resume-run", in: window)
        for _ in 0..<100 {
            if try Data(contentsOf: log).count > before { break }
            try await Task.sleep(for: .milliseconds(100))
        }
        _ = try await anchor("delivery-idle")
        let calls = try String(decoding: Data(contentsOf: log).dropFirst(before), as: UTF8.self)
            .split(separator: "\n").map { try JSONDecoder().decode([String].self, from: Data($0.utf8)) }
        guard calls == [["prepare", ios]] else {
            throw Failure(description: "手動確認後の再点検が、選択したiOS版だけに実行されませんでした")
        }
    }

    /// 実機には接続しない。照合拒否の後、入力し直さずに同じ対象を再試行できること。
    private static func checkDeviceRetry(_ window: NSWindow, workspace: URL) async throws {
        let live = workspace.appendingPathComponent("journey-fixture.json")
        let result = workspace.appendingPathComponent("device-result.json")
        defer {
            try? FileManager.default.removeItem(at: live)
            try? FileManager.default.removeItem(at: result)
        }
        let template = workspace.appendingPathComponent("journey-ask.json")
        var journey = try JSONSerialization.jsonObject(with: Data(contentsOf: template)) as! [String: Any]
        journey["next"] = ["code": "device_identity", "device": "Test", "title": "端末を確認", "owner": "operator",
                           "state": "blocked", "category": "operator_action", "reason": "未確認", "resume_when": "照合"]
        try JSONSerialization.data(withJSONObject: journey).write(to: live, options: .atomic)
        func writeResult(_ outcome: String) throws {
            let row: [String: Any] = ["id": 1, "source": "devicectl", "kind": "device", "subject": "Test",
                                      "outcome": outcome, "observed_at": "2026-01-01", "release_id": ios]
            let reply: [String: Any] = ["id": ios, "readbacks": ["history": [row]],
                                        "progress": [["check": "device", "device": "Test", "outcome": outcome]]]
            try JSONSerialization.data(withJSONObject: ["resume": reply]).write(to: result, options: .atomic)
        }
        try writeResult("unconfirmed")
        show(window, workspace: workspace)
        try await click("release-\(ios)", in: window)
        try await click("device-read", in: window)
        try await type("fixture-device", at: "device-identifier", in: window)
        try await click("device-save", in: window)
        _ = try await anchor("record-failure")
        guard let sheet = window.attachedSheet else { throw Failure(description: "端末照合の失敗で入力が消えました") }
        try await capture(sheet, workspace: workspace, name: "device-retry")
        try writeResult("matches")
        try await click("device-save", in: window)
        try await waitForSheetToClose(window)
    }

    private static func gone(_ id: String) async throws {
        for _ in 0..<50 {
            if DeliveryCheckAnchor.views[id] == nil { return }
            try await Task.sleep(for: .milliseconds(80))
        }
        throw Failure(description: "消えるはずのUI項目が残っています \(id)")
    }

    private static func visible(_ id: String) async throws {
        for _ in 0..<50 {
            if let view = DeliveryCheckAnchor.views[id], !view.visibleRect.isEmpty { return }
            try await Task.sleep(for: .milliseconds(80))
        }
        throw Failure(description: "移動先が表示範囲にありません \(id)")
    }

    private static func capture(_ window: NSWindow, workspace: URL, name: String) async throws {
        // 画面外描画でも読めるように、撮影は明るい外観に固定する。
        window.appearance = NSAppearance(named: .aqua)
        defer { window.appearance = nil }
        try await Task.sleep(for: .milliseconds(700))
        let path = workspace.appendingPathComponent("journey-\(name).png")
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/sbin/screencapture")
        process.arguments = ["-x", "-o", "-l", String(window.windowNumber), path.path]
        process.standardError = FileHandle.nullDevice
        try process.run()
        process.waitUntilExit()
        // 画面収録の権限がない場合は、ウィンドウ内の描画を保存する。
        if !FileManager.default.fileExists(atPath: path.path) { saveScreenshot(window, to: path) }
    }

    private static func saveScreenshot(_ window: NSWindow, to path: URL) {
        guard let view = (window.attachedSheet ?? window).contentView,
              let image = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { return }
        view.cacheDisplay(in: view.bounds, to: image)
        try? image.representation(using: .png, properties: [:])?.write(to: path, options: .atomic)
    }

    // Override only this test process. No operation reaches the user's normal pasteboard.
    private static func isolatedPasteboard() -> NSPasteboard? {
        let board = NSPasteboard.withUniqueName()
        let selector = NSSelectorFromString("generalPasteboard")
        guard let getter = class_getClassMethod(NSPasteboard.self, selector) else { return nil }
        let replacement: @convention(block) (AnyObject) -> NSPasteboard = { _ in board }
        method_setImplementation(getter, imp_implementationWithBlock(replacement))
        return NSPasteboard.general.name == board.name ? board : nil
    }

    private static func check(_ window: NSWindow, workspace: URL, board: NSPasteboard) async throws {
        try await click("release-details", in: window, disclosure: true)
        _ = try await anchor("test-copy")
        try await Task.sleep(for: .milliseconds(600))
        try await click("test-copy", in: window)
        let copied = board.string(forType: .string) ?? ""
        guard copied.contains("1.0.12（ビルド 108）"),
              copied.contains("https://play.google.com/apps/testing/org.example.fixture"),
              copied.contains("入手できない場合") else {
            throw Failure(description: "端末向け案内に対象版と参加リンクがありません")
        }
        try await click("test-other-stages", in: window, disclosure: true)
        _ = try await anchor("test-stage-participation")
        try await click("test-stage-availability", in: window)
        try await type("Android QA", at: "test-device", in: window)
        try await type("配布ページが開いた", at: "test-note", in: window)
        // 端末と記録だけでは合格にしない。結果を明示して初めて保存できる。
        try await click("test-save", in: window)
        guard window.attachedSheet != nil else { throw Failure(description: "結果を選ばず保存できました") }
        try await click("test-outcome-pass", in: window)
        try await save(in: window)
        try await click("test-stage-qa", in: window)
        try await type("PDFを開く", at: "test-operation", in: window)
        try await type("合成PDFを表示できた", at: "test-note", in: window)
        try await click("test-outcome-pass", in: window)
        try await save(in: window)
        let first = try testing(workspace, stage: "qa").first
        guard let id = first?["id"] as? Int else { throw Failure(description: "QAを読み戻せません") }
        try await click("test-observation-\(id)", in: window, disclosure: true)
        try await click("test-rerecord-\(id)", in: window)
        try await type("再起動後も表示できた", at: "test-note", in: window)
        try await save(in: window)

        let qa = try testing(workspace, stage: "qa")
        let availability = try testing(workspace, stage: "availability")
        let history = try testing(workspace, stage: nil)
        guard qa.first?["note"] as? String == "再起動後も表示できた",
              qa.first?["build_source"] as? String == "store",
              availability.first?["outcome"] as? String == "pass",
              history.contains(where: { $0["stage"] as? String == "availability" && $0["outcome"] as? String == "blocked" }),
              history.contains(where: { $0["id"] as? Int == id }) else {
            throw Failure(description: "最新の結果、履歴、ビルドの確認元を読み戻せません")
        }

        try await click("release-\(ios)", in: window)
        _ = try await anchor("release-detail-\(ios)")
        // 本番の版は、テスト配信に手を付けるまで本番配信の工程で開く（delivery/workflow.py の default_phase）。
        _ = try await anchor("launch-tower-\(ios)#production")
        let unsaved = try cli(workspace, ["intake", ios])["intake"] as? [String: Any]
        guard unsaved?["saved_at"] is NSNull else { throw Failure(description: "既存案件に開始時の案内がありません") }
        try await click("intake-edit", in: window)
        let platform = try await anchor("intake-platform")
        guard platform.window === window.attachedSheet else { throw Failure(description: "開始時の対応プラットフォームを確認できません") }
        try await type("400", at: "intake-price", in: window, replacing: true)
        try await click("intake-save", in: window)
        try await waitForSheetToClose(window)
        let saved = try cli(workspace, ["intake", ios])["intake"] as? [String: Any]
        guard saved?["saved_at"] is String,
              (saved?["fields"] as? [[String: Any]])?.contains(where: {
                  $0["key"] as? String == "price" && $0["value"] as? String == "JPY 400"
              }) == true else {
            throw Failure(description: "GUIで保存した価格をCLIで読み戻せません")
        }
        let expanded = "saved-\(ios)-expanded"
        let collapsed = "saved-\(ios)-collapsed"
        for _ in 0..<150 {
            let views = DeliveryCheckAnchor.views
            if views[expanded]?.window === window || views[collapsed]?.window === window { break }
            try await Task.sleep(for: .milliseconds(80))
        }
        if DeliveryCheckAnchor.views[collapsed]?.window === window {
            try await click("release-details", in: window, disclosure: true)
        }
        for _ in 0..<100 where DeliveryCheckAnchor.views[expanded]?.window !== window {
            try await Task.sleep(for: .milliseconds(80))
        }
        guard DeliveryCheckAnchor.views[expanded]?.window === window else {
            throw Failure(description: "保存後の詳細が開きません \(ios) collapsed=\(DeliveryCheckAnchor.views[collapsed] != nil)")
        }
        try await click("intake-edit-saved", in: window)
        try await click("intake-price", in: window)
        guard let field = window.attachedSheet?.firstResponder as? NSTextView, field.string == "400" else {
            throw Failure(description: "再表示した金額が400と一致しません")
        }
        try await closeSheet(window)
        try await click("preflight-open", in: window)
        _ = try await anchor("preflight-content")
        let storeConditions = try await anchor("store-conditions")
        guard storeConditions.window === window.attachedSheet else {
            throw Failure(description: "ストア条件が事前確認に表示されません")
        }
        let preflight = try cli(workspace, ["preflight", ios])["preflight"] as? [String: Any]
        guard (preflight?["checks"] as? [[String: Any]])?.contains(where: {
            $0["name"] as? String == "authentication" && $0["outcome"] as? String == "reference_missing"
        }) == true else { throw Failure(description: "認証参照の未設定を照合できません") }
        guard (preflight?["store_conditions"] as? [[String: Any]])?.contains(where: {
            $0["key"] as? String == "agreements" && $0["value"] as? String == "active" && $0["observed_at"] is String
        }) == true else { throw Failure(description: "契約の確認元と値を読み戻せません") }
        try await closeSheet(window)
        try await click("approval-packet", in: window)
        _ = try await anchor("packet-content")
        try await click("packet-baseline", in: window)
        // The CLI shares the app lock. Read back only after the saved timestamp reached the sheet.
        _ = try await anchor("packet-baseline-saved")
        _ = try await anchor("delivery-idle")
        let stored = try cli(workspace, ["approval-packet", ios])["approval_packet"] as? [String: Any]
        guard stored?["baseline_at"] is String else {
            throw Failure(description: "確認票の比較基準が保存されていません")
        }
        try await closeSheet(window)
        _ = try cli(workspace, ["intake", ios, "--answers-json", "{\"price\":\"free\"}"])
        try await click("approval-packet", in: window)
        _ = try await anchor("packet-change-release")
        let compared = try cli(workspace, ["approval-packet", ios])["approval_packet"] as? [String: Any]
        let rows = (compared?["changes"] as? [[String: Any]])?.first { $0["id"] as? String == "release" }?["values"] as? [[String: Any]]
        guard rows?.contains(where: {
            $0["label"] as? String == "価格" && $0["before"] as? [String] == ["JPY 400"] && $0["after"] as? [String] == ["free"]
        }) == true else { throw Failure(description: "確認票の変更前・変更後を読み戻せません") }
        try await checkHandsFree(window, workspace: workspace)
    }

    /// 確認票から承認の画面へ進めることと、自動で進める操作が1回で実行されること。応答は合成で、ストアにもビルドにも触れない。
    private static func checkHandsFree(_ window: NSWindow, workspace: URL) async throws {
        func calls() throws -> [[String]] {
            try String(contentsOf: workspace.appendingPathComponent("calls.jsonl"), encoding: .utf8)
                .split(separator: "\n").map { try JSONDecoder().decode([String].self, from: Data($0.utf8)) }
        }
        let packet = try cli(workspace, ["approval-packet", ios])["approval_packet"] as? [String: Any]
        guard let sections = packet?["sections"] as? [[String: Any]] else { throw Failure(description: "確認票がありません") }
        let digest = String(repeating: "a", count: 64)
        func response(_ rows: [[String: Any]], _ code: String) throws -> Data {
            let result: [String: Any] = ["state": "confirmation_required", "confirmation": code,
                                         "summary": ["version": "1.0.12"], "sections": rows]
            return try JSONSerialization.data(withJSONObject: result)
        }
        for required in ["release", "artifact", "listing", "images", "store", "checks", "evidence"] {
            let missing = try response(sections.filter { $0["id"] as? String != required }, digest)
            guard ReleaseApprovalPacket(confirmation: missing)?.hasReviewContent != true else {
                throw Failure(description: "確認票の必須項目がありません \(required)")
            }
        }
        for code in ["", " ", "abc", String(repeating: "g", count: 64), String(repeating: "1", count: 65)] {
            guard !ReleaseApprovalPacket.validConfirmation(code) else {
                throw Failure(description: "不正な確認値を受け入れました")
            }
        }
        // 画面提出の承認と自動公開は別々。確認値の欠落や取り違えでは進めない。
        func screenPacket(_ publication: String?) throws -> ReleaseApprovalPacket {
            var screen = ["next": "approval", "hold": "", "confirmation": digest]
            screen["publication_confirmation"] = publication
            let report: [String: Any] = ["action": "submit", "sections": sections, "changes": [], "screen": screen]
            return try JSONDecoder().decode(ReleaseApprovalPacket.self, from: JSONSerialization.data(withJSONObject: report))
        }
        let manual = try screenPacket(nil)
        let automatic = try screenPacket(String(repeating: "b", count: 64))
        let reused = try screenPacket(digest)
        guard manual.matches(action: "submit", screenActive: true, automatic: false),
              !manual.matches(action: "submit", screenActive: true, automatic: true),
              automatic.matches(action: "submit", screenActive: true, automatic: true),
              !automatic.matches(action: "publish", screenActive: true, automatic: true),
              !automatic.matches(action: "submit", screenActive: false, automatic: true),
              !reused.matches(action: "submit", screenActive: true, automatic: true) else {
            throw Failure(description: "画面提出と自動公開の確認値を区別できません")
        }
        let answer = workspace.appendingPathComponent("submit-fixture.json")
        var expected = [[String]]()
        for invalid in [try response(sections.filter { $0["id"] as? String != "store" }, digest), try response(sections, " ")] {
            try invalid.write(to: answer, options: .atomic)
            try await click("packet-proceed", in: window)
            expected.append(["submit", ios])
            _ = try await anchor("operation-message")
            _ = try await anchor("delivery-idle")
            guard try calls() == expected, window.attachedSheet == nil, DeliveryCheckAnchor.views["approval-content"] == nil else {
                throw Failure(description: "不完全な確認票で承認へ進みました")
            }
            try await click("approval-packet", in: window)
            _ = try await anchor("packet-content")
        }
        try response(sections, digest).write(to: answer, options: .atomic)
        try await click("packet-proceed", in: window)
        expected.append(["submit", ios])
        let approval = try await anchor("approval-content")
        guard approval.window === window.attachedSheet else { throw Failure(description: "承認の画面を開けません") }
        guard try calls() == expected else { throw Failure(description: "承認の前に送信が呼ばれました") }
        try await closeSheet(window)
        guard try calls() == expected else { throw Failure(description: "「戻る」で送信が呼ばれました") }

        // 送信要求に確認票と同じ応答が返っても、再承認させない。実際の送信先には接続しない。
        try await click("approval-packet", in: window)
        try await click("packet-proceed", in: window)
        expected.append(["submit", ios])
        try await click("send-confirm", in: window)
        try await click("approval-submit", in: window)
        expected.append(["submit", ios, "--approve", digest])
        // 模擬応答はシートの終了アニメーションより先に届くことがある。処理と表示の両方を待つ。
        _ = try await anchor("operation-message")
        _ = try await anchor("delivery-idle")
        guard try calls() == expected else {
            throw Failure(description: "模擬送信の呼び出し回数か対象が違います")
        }
        try await waitForSheetToClose(window)
        let notice = try await anchor("send-outcome-unknown")
        guard notice.window === window, window.attachedSheet == nil,
              DeliveryCheckAnchor.views["approval-content"]?.window?.isVisible != true else {
            throw Failure(description: "送信結果が分からないまま再承認へ進みました")
        }
        guard try calls() == expected else { throw Failure(description: "不明な送信結果の後に再送しました") }

        try Data(#"""
        {"go":{"state":"in_progress","app":"fixture","releases":[{"id":"fixture/ios/1.0.12/108/production","progress":[]}],
         "left":{"person":[{"title":"契約の確認","optional":false}],"agent":[],"store":[]},"next":""}}
        """#.utf8).write(to: workspace.appendingPathComponent("go-fixture.json"))
        try await gone("operation-cancel")
        /// 対象の版を確かめる画面で「点検とビルドを進める」を押し、呼び出しが1件増えたことを返す。
        func startRun(whileBusy: Bool = false) async throws -> [String] {
            let before = try calls().count
            try await click("go-run", in: window, whileBusy: whileBusy)
            guard try calls().count == before, let confirm = window.attachedSheet else {
                throw Failure(description: "対象版の確認前に処理が始まったか、確認が開きません")
            }
            // 承認シートを閉じた直後のReturnは取りこぼしやすい。テスト用のローカル点検の
            // ダイアログが表示されてから、そのボタンを一度だけ押し、実際の呼び出しを照合する。
            func localRunButton(_ view: NSView) -> NSButton? {
                if let button = view as? NSButton, button.title == "点検とビルドを進める" { return button }
                for child in view.subviews {
                    if let button = localRunButton(child) { return button }
                }
                return nil
            }
            var pressed = false
            for turn in 0..<150 where try calls().count == before {
                try await Task.sleep(for: .milliseconds(80))
                guard !pressed, window.attachedSheet === confirm, confirm.isVisible, turn >= 8,
                      let content = confirm.contentView else { continue }
                if let button = localRunButton(content), button.isEnabled {
                    button.performClick(nil)
                    pressed = true
                } else if turn % 25 == 10 {
                    // SwiftUIがNSButtonを公開しない環境では同じ確認のデフォルト操作を使う。
                    pressed = confirm.performKeyEquivalent(with: NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: [],
                        timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: confirm.windowNumber, context: nil,
                        characters: "\r", charactersIgnoringModifiers: "\r", isARepeat: false, keyCode: 36)!)
                }
            }
            guard try calls().count == before + 1, let run = try calls().last else {
                throw Failure(description: "自動で進める操作が実行されていません pressed=\(pressed) sheet=\(window.attachedSheet === confirm)")
            }
            return run
        }
        let run = try await startRun()
        guard run.prefix(3) == ["go", "fixture", "--expected-release"], run.contains(ios), !run.contains("--to-store") else {
            throw Failure(description: "自動で進める操作の対象が違います \(run)")
        }

        // 登録すると、登録した版に移って自動の作業が始まる。
        // 結果の表示後も一覧の再読み込み中は「アプリを追加」が無効。操作の終了を待つ。
        try await gone("operation-cancel")
        try await click("start-draft-link", in: window)
        try await click("guide-finish", in: window)
        try await click("guide-register", in: window)
        for _ in 0..<200 where try calls().last == run { try await Task.sleep(for: .milliseconds(100)) }
        guard let started = try calls().last, started.count >= 4, started.contains("--expected-release"), started[0] == "go", started[1] != "fixture" else {
            throw Failure(description: "登録しても自動の作業が始まりません")
        }
        try await click("guide-open-pad", in: window)
        try await waitForSheetToClose(window)
        let second = "\(started[1])/ios/1.0/1/production"
        _ = try await anchor("release-detail-\(second)")
        // 1つのアプリの作業中に、別のアプリへ移って、そちらの作業も始められる。
        try await gone("operation-cancel")
        let hold = workspace.appendingPathComponent("go-hold")
        try Data().write(to: hold)
        defer { try? FileManager.default.removeItem(at: hold) }
        guard try await startRun()[1] == started[1] else { throw Failure(description: "追加したアプリの作業が始まりません") }
        _ = try await anchor("operation-cancel")
        ReleaseMonitor.shared.destination = ios
        _ = try await anchor("release-detail-\(ios)")
        try await gone("operation-cancel")
        guard try await startRun(whileBusy: true)[1] == "fixture" else { throw Failure(description: "別のアプリの作業中に始められません") }
        _ = try await anchor("operation-cancel")
        try await capture(window, workspace: workspace, name: "parallel")
        try FileManager.default.removeItem(at: hold)
        try await gone("operation-cancel")
        // 覚えた選択がない起動では、登録順の先頭（内部テスト）でも直前に開いた版でもなく、一覧で最初に見えるバージョンを開く。
        show(window, workspace: workspace, selecting: nil)
        _ = try await anchor("release-detail-\(ios)")
        for name in ["submit-fixture.json", "go-fixture.json"] {
            try FileManager.default.removeItem(at: workspace.appendingPathComponent(name))
        }
    }

    private static func anchor(_ id: String) async throws -> NSView {
        for _ in 0..<600 {
            if let view = DeliveryCheckAnchor.views[id], view.window != nil,
               view.bounds.width > 0 && view.bounds.height > 0 { return view }
            try await Task.sleep(for: .milliseconds(80))
        }
        throw Failure(description: "UI項目が見つかりません \(id)")
    }

    private static func click(_ id: String, in window: NSWindow, disclosure: Bool = false, whileBusy: Bool = false) async throws {
        // 再読み込み中にも次の画面のボタンは先に現れる。処理の終了と配置の両方を待つ。
        var previous: NSPoint?
        var ready: NSPoint?
        for _ in 0..<150 {
            try await Task.sleep(for: .milliseconds(80))
            let views = DeliveryCheckAnchor.views
            guard whileBusy || (views["delivery-idle"]?.window === window && views["delivery-busy"] == nil),
                  let view = views[id], view.window === (window.attachedSheet ?? window),
                  !view.isHiddenOrHasHiddenAncestor, !view.bounds.isEmpty else { previous = nil; continue }
            let point = NSPoint(x: disclosure ? view.bounds.minX + 5 : view.bounds.midX, y: view.bounds.midY)
            if previous == nil { view.scrollToVisible(view.bounds.insetBy(dx: 0, dy: -24)) }
            guard view.visibleRect.contains(point) else {
                view.scrollToVisible(NSRect(x: point.x - 6, y: point.y - 24, width: 12, height: 48))
                previous = nil
                continue
            }
            let location = view.convert(point, to: nil)
            if previous == location { ready = location; break }
            previous = location
        }
        guard let location = ready else {
            throw Failure(description: "操作位置が確定しません \(id) busy=\(DeliveryCheckAnchor.views["delivery-busy"] != nil) visible=\(String(describing: DeliveryCheckAnchor.views[id]?.visibleRect))")
        }
        let number = (window.attachedSheet ?? window).windowNumber
        FileHandle.standardError.write(Data("UI click \(id)\n".utf8))
        for type in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
            guard let event = NSEvent.mouseEvent(with: type, location: location, modifierFlags: [],
                                                 timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: number,
                                                 context: nil, eventNumber: 0, clickCount: 1, pressure: 1) else {
                throw Failure(description: "UIイベントを作れません \(id)")
            }
            NSApplication.shared.postEvent(event, atStart: false)
        }
        try await Task.sleep(for: .milliseconds(600))
    }

    private static func type(_ text: String, at id: String, in window: NSWindow, replacing: Bool = false) async throws {
        try await click(id, in: window)
        guard let field = window.attachedSheet?.firstResponder as? NSTextView else {
            throw Failure(description: "入力欄を開けません \(id)")
        }
        if replacing { field.selectAll(nil) }
        field.insertText(text, replacementRange: NSRange(location: NSNotFound, length: 0))
    }

    private static func save(in window: NSWindow) async throws {
        try await click("test-save", in: window)
        try await waitForSheetToClose(window)
    }

    /// 変えた項目だけを渡す。空に戻した項目は null で消し、候補は本人が保存するまで答えにしない。
    private static func checkDeveloperEntry(_ workspace: URL) throws {
        guard let asked = try DeveloperAccountPane.call(workspace: workspace.path, []).developer?.asked, asked == "later",
              !DeveloperAccountPane.unasked(workspace: workspace.path) else {
            throw Failure(description: "「あとで」が記録されていません")
        }
        func report(_ asked: String) throws -> DeveloperAccountReport {
            try JSONDecoder().decode(DeveloperAccountReport.self, from: Data("""
            {"asked": \(asked), "mac": {"ready": false, "text": ""},
             "naming": {"saved": {"rule": "domain", "base": "example.com"}, "example": null, "rules": []},
             "questions": [{"key": "apple_account", "title": "", "brief": "", "options": [], "value": null,
                            "candidate": {"value": "have", "evidence": ""}},
                           {"key": "play_account", "title": "", "brief": "", "options": [], "value": "personal"}]}
            """.utf8))
        }
        let first = try report("null"), again = try report("\"saved\"")
        guard DeveloperAccountEntry(first).changes(from: first).keys.sorted() == ["apple_account"],
              DeveloperAccountEntry(again).changes(from: again).isEmpty else {
            throw Failure(description: "候補の扱いが違います")
        }
        var entry = DeveloperAccountEntry(again)
        entry.values = [:]
        entry.rule = ""
        let changes = entry.changes(from: again)
        guard changes.keys.sorted() == ["naming", "play_account"], changes.values.allSatisfy({ $0 is NSNull }) else {
            throw Failure(description: "空に戻した項目を消していません")
        }
    }

    private static func closeSheet(_ window: NSWindow) async throws {
        try await click("release-sheet-close", in: window)
        try await waitForSheetToClose(window)
    }

    private static func waitForSheetToClose(_ window: NSWindow) async throws {
        for _ in 0..<600 {
            if window.attachedSheet == nil { return }
            try await Task.sleep(for: .milliseconds(80))
        }
        throw Failure(description: "保存後にシートが閉じません")
    }

    private static func testing(_ workspace: URL, stage: String?) throws -> [[String: Any]] {
        let result = try cli(workspace, ["test-status", android])["testing"] as? [String: Any]
        if let stage, let stages = result?["stages"] as? [String: [[String: Any]]] {
            return stages[stage] ?? []
        }
        return result?["history"] as? [[String: Any]] ?? []
    }

    private static func cli(_ workspace: URL, _ argv: [String], line: Int = #line) throws -> [String: Any] {
        guard let script = Bundle.main.resourceURL?.appendingPathComponent("LaunchTowerTools/delivery/launchtower.py") else {
            throw Failure(description: "検証用の配信エンジンがありません")
        }
        let process = Process()
        let output = Pipe()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/env")
        process.arguments = ["python3", script.path, "--workspace", workspace.path] + argv
        process.standardOutput = output
        try process.run()
        let data = output.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        guard process.terminationStatus == 0,
              let result = try JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            throw Failure(description: "配信エンジンを読み戻せません \(argv.first ?? "") (line \(line), status \(process.terminationStatus))")
        }
        return result
    }
}
