import Foundation

@main
struct OnboardingChecks {
    @MainActor
    static func main() throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: root) }

        var flow = OnboardingState()
        // 入口からの追加は案内を読み終えたことや、Mac専用の練習を済ませたことにはしない。
        var direct = OnboardingState()
        precondition(direct.pages.filter(\.offersPractice) == [.welcome, .start])
        let directResult = direct.page.addCompletion
        precondition(directResult == .skipped && direct.finish(directResult))
        precondition(direct.isComplete && !direct.hasPracticed && direct.focus == nil)
        precondition(direct.restart(at: .welcome) && direct.advance(from: .welcome))
        precondition(direct.page == .concern && direct.page.addCompletion == .skipped)
        for choice in OnboardingFocus.allCases {
            var guide = OnboardingState()
            precondition(!guide.showsProgress && guide.pages.count == 11)
            precondition(guide.pages.compactMap(\.step) == [1, 2, 3])
            precondition(!guide.practice() && !guide.finish(.completed) && !guide.choose(choice))
            precondition(guide.advance(from: .welcome) && guide.page == .concern)
            precondition(guide.showsProgress && guide.progressText == "2 / 11" && guide.progressSpokenText == "11ページ中2ページ目")
            precondition(!guide.advance(from: .welcome) && !guide.advance(from: .concern))
            precondition(guide.choose(.starting) && guide.back() && guide.choose(choice))
            precondition(guide.page == .answer && guide.focus == choice && !guide.choose(choice))
            precondition(guide.pages[4] == (choice == .checks ? .review : .continuation))
            precondition(guide.pages.suffix(5) == [.folder, .stores, .settings, .launch, .start])
            for page in guide.pages.dropFirst(2).dropLast() {
                precondition(guide.showsProgress)
                precondition(guide.advance(from: page))
            }
            precondition(guide.page == .start && guide.showsProgress && !guide.advance(from: .start))
            precondition(guide.page.addCompletion == .completed)
            precondition(guide.progressText == "11 / 11")
            precondition(guide.back() && guide.page == .launch)
        }
        precondition(flow.restart(at: .practice) && flow.pages == [.practice, .practiceResult] && flow.progressText == "1 / 2")
        precondition(flow.showsProgress)
        precondition(!flow.advance(from: .practice) && !flow.finish(.completed))
        precondition(flow.practice() && flow.hasPracticed && flow.practicedThisRun)
        precondition(flow.advance(from: .practice) && flow.page == .practiceResult)
        precondition(!flow.page.offersPractice && flow.page.addCompletion == .completed)
        precondition(flow.back() && flow.page == .practice)
        precondition(flow.finish(.deferred) && flow.isComplete)
        precondition(flow.restart(at: .practice) && flow.isComplete && !flow.practicedThisRun && flow.hasPracticed)
        precondition(!flow.advance(from: .practice), "A replay must wait for this run's practice")
        precondition(flow.practice() && flow.advance(from: .practice) && flow.finish(.completed))
        precondition(!flow.restart(at: .start))

        // 13ページ版が保存した状態（廃止したページと項目を含む）も読める。
        let legacyURL = root.appendingPathComponent("legacy.json")
        for (saved, expected) in [("goal", OnboardingPage.welcome), ("record", .welcome), ("expectation", .start),
                                  ("practice", .practice), ("start", .start)] {
            try Data("""
            {"version":1,"completedVersion":0,"page":"\(saved)","focus":"checks","practicedThisRun":false,
             "hasPracticed":true,"mediumPraiseIndex":2,"largePraiseIndex":2,"counters":{"view.goal":1}}
            """.utf8).write(to: legacyURL)
            let legacy = OnboardingStore(url: legacyURL)
            precondition(!legacy.loadFailed && legacy.state.page == expected && legacy.state.focus == .checks)
            precondition(legacy.state.hasPracticed && legacy.state.counters["view.goal"] == 1)
        }

        let skippedURL = root.appendingPathComponent("skipped/onboarding-state.json")
        let skipped = OnboardingStore(url: skippedURL)
        precondition(skipped.automaticallyPresents(hasProjects: false, workspaceHealthy: true))
        precondition(!skipped.automaticallyPresents(hasProjects: true, workspaceHealthy: true))
        precondition(!skipped.automaticallyPresents(hasProjects: false, workspaceHealthy: false))
        precondition(skipped.finish(.skipped))
        let skippedAgain = OnboardingStore(url: skippedURL)
        precondition(skippedAgain.state.isComplete && !skippedAgain.state.hasPracticed)
        precondition(!skippedAgain.automaticallyPresents(hasProjects: false, workspaceHealthy: true))

        let laterURL = root.appendingPathComponent("later.json")
        var laterState = OnboardingState(); laterState.page = .practice
        try JSONEncoder().encode(laterState).write(to: laterURL)
        let later = OnboardingStore(url: laterURL)
        precondition(later.finish(.deferred))
        let laterAgain = OnboardingStore(url: laterURL)
        precondition(laterAgain.state.completion == .deferred && laterAgain.state.isComplete && !laterAgain.state.hasPracticed)
        precondition(laterAgain.restart(at: .practice) && laterAgain.state.isComplete)

        let completeURL = root.appendingPathComponent("complete.json")
        let complete = OnboardingStore(url: completeURL)
        complete.visit()
        precondition(complete.advance(from: .welcome) && complete.choose(.checks))
        let midway = OnboardingStore(url: completeURL)
        precondition(midway.state.focus == .checks && midway.state.page == .answer)
        for page in complete.state.pages.dropFirst(2).dropLast() {
            precondition(complete.advance(from: page))
        }
        precondition(complete.finish(.completed))
        let completedAgain = OnboardingStore(url: completeURL)
        precondition(completedAgain.state.isComplete && completedAgain.state.counters["view.welcome"] == 1)
        precondition(completedAgain.state.counters["finish.completed"] == 1)
        precondition(!FileManager.default.fileExists(atPath: root.appendingPathComponent("delivery-workspace.json").path))
        precondition(completedAgain.restart(at: .welcome) && completedAgain.state.completion == nil)
        completedAgain.leave()
        precondition(completedAgain.state.counters["leave.welcome"] == 1 && completedAgain.state.isComplete)

        // 共通の台帳にアプリが1件以上あるときだけ、自動で出した案内を下げる。空の台帳・読めない応答・エラーでは下げない。
        precondition(OnboardingStore.listHasApps(Data(#"{"has_releases":true}"#.utf8)))
        for answer in [#"{"has_releases":false}"#, #"{"has_releases":1}"#, #"{"has_releases":"true"}"#,
                       #"{"has_releases":null}"#, #"{"error":"x","has_releases":true}"#, #"{"releases":[{"id":"a"}]}"#,
                       #"{"start_drafts":[{"id":"a"}]}"#, "{}", "", "not JSON"] {
            precondition(!OnboardingStore.listHasApps(Data(answer.utf8)), "no apps: \(answer)")
        }
        let waiting = OnboardingStore(url: root.appendingPathComponent("ledger/onboarding-state.json"))
        waiting.visit()
        precondition(waiting.lowersForExistingApps(listed: true, automaticPage: .welcome))
        precondition(!waiting.lowersForExistingApps(listed: false, automaticPage: .welcome))
        precondition(!waiting.lowersForExistingApps(listed: true, automaticPage: nil), "練習を開いてもページは変わらない")
        precondition(waiting.advance(from: .welcome) && !waiting.lowersForExistingApps(listed: true, automaticPage: .welcome))
        precondition(waiting.back() && !waiting.lowersForExistingApps(listed: true, automaticPage: nil), "元のページに戻っても案内を閉じない")

        let resumeURL = root.appendingPathComponent("resume.json")
        let resume = OnboardingStore(url: resumeURL)
        precondition(resume.advance(from: .welcome))
        let resumed = OnboardingStore(url: resumeURL)
        precondition(resumed.state.page == .concern && !resumed.state.isComplete)
        precondition(resumed.back() && resumed.state.page == .welcome)
        // 保存できている間は、記録しない読み進めを使わない。
        precondition(resumed.problem == nil && !resumed.browse(forward: true) && resumed.state.page == .welcome)
        resumed.browse(to: .practice)
        precondition(resumed.state.page == .welcome)

        // A stale window cannot overwrite completion saved by another window.
        let sharedURL = root.appendingPathComponent("shared.json")
        let a = OnboardingStore(url: sharedURL)
        let b = OnboardingStore(url: sharedURL)
        precondition(a.advance(from: .welcome))
        precondition(!b.finish(.skipped) && b.problem != nil && !b.state.isComplete)
        b.reload()
        precondition(b.finish(.skipped))
        precondition(!a.choose(.starting) && a.problem != nil)
        precondition(OnboardingStore(url: sharedURL).state.isComplete)

        let brokenURL = root.appendingPathComponent("broken.json")
        let brokenBytes = Data("not JSON".utf8)
        try brokenBytes.write(to: brokenURL)
        let broken = OnboardingStore(url: brokenURL)
        precondition(broken.loadFailed && broken.problem != nil)
        precondition(!broken.automaticallyPresents(hasProjects: false, workspaceHealthy: true))
        precondition(!broken.finish(.skipped) && !broken.state.isComplete)
        // 読み込めないときも、画面の中だけでページを送れる。ファイルには書かず、選択・練習・完了は記録しない。
        precondition(broken.state.page == .welcome && broken.browse(forward: true) && broken.state.page == .concern)
        precondition(broken.browse(forward: true) && broken.state.page == .answer && broken.state.focus == nil)
        precondition(broken.browse(forward: false) && broken.state.page == .concern)
        broken.browse(to: .practice)
        precondition(broken.state.page == .practice && broken.browse(forward: true) && broken.state.page == .practiceResult)
        precondition(!broken.browse(forward: true) && !broken.state.hasPracticed && !broken.state.isComplete)
        broken.visit()
        precondition(!broken.finish(.completed) && broken.problem != nil)
        let preservedBroken = try Data(contentsOf: brokenURL)
        precondition(preservedBroken == brokenBytes)

        let blocked = root.appendingPathComponent("not-a-directory")
        try Data("keep".utf8).write(to: blocked)
        let cannotSave = OnboardingStore(url: blocked.appendingPathComponent("state.json"))
        precondition(!cannotSave.finish(.skipped) && !cannotSave.state.isComplete)
        precondition(cannotSave.problem != nil)
        precondition(cannotSave.browse(forward: true) && cannotSave.state.page == .concern && !cannotSave.state.isComplete)
        let preservedBlocked = try Data(contentsOf: blocked)
        precondition(preservedBlocked == Data("keep".utf8))

        let upgradedURL = root.appendingPathComponent("upgrade.json")
        var old = OnboardingState(); old.version = 0; old.page = .start
        try JSONEncoder().encode(old).write(to: upgradedURL)
        let upgraded = OnboardingStore(url: upgradedURL)
        precondition(upgraded.state.version == OnboardingState.currentVersion && upgraded.state.page == .welcome)
        precondition(upgraded.automaticallyPresents(hasProjects: false, workspaceHealthy: true))
        precondition(upgraded.finish(.skipped))
        var future = OnboardingState(); future.version = OnboardingState.currentVersion + 1
        let futureBytes = try JSONEncoder().encode(future)
        try futureBytes.write(to: upgradedURL)
        let unsupported = OnboardingStore(url: upgradedURL)
        precondition(unsupported.loadFailed && !unsupported.finish(.skipped))
        let preservedFuture = try Data(contentsOf: upgradedURL)
        precondition(preservedFuture == futureBytes)

        var counters = OnboardingState(); counters.counters["test"] = Int.max
        counters.count("test")
        precondition(counters.counters["test"] == 1_000_000)
        print("Onboarding: three choices, three steps, page count, practice/defer/skip, legacy states, resume, version gates, conflicts and failed storage passed.")
    }
}
