import Foundation

/// アプリの追加で、コードを打たずに選ぶ部分の確認（StartGuideChoices.swift）。エンジンに渡す文字列が変わらないことを確かめる。
@main
struct StartGuideChoicesChecks {
    nonisolated(unsafe) static var failures = 0

    static func main() {
        let c = StartGuideChoices.self
        expect(c.chosen("ja, en-US,ja、fr-FR") == ["ja", "en-US", "fr-FR"], "chosen keeps order and drops repeats")
        expect(c.toggled("", value: "health", on: true, exclusive: ["none"]) == "health", "tick one")
        expect(c.toggled("health", value: "vpn", on: true, exclusive: ["none"]) == "health,vpn", "tick a second")
        expect(c.toggled("health,vpn", value: "none", on: true, exclusive: ["none"]) == "none", "none clears the rest")
        expect(c.toggled("none", value: "vpn", on: true, exclusive: ["none"]) == "vpn", "another clears none")
        expect(c.toggled("health,vpn", value: "health", on: false, exclusive: ["none"]) == "vpn", "untick")

        let rows = c.products("pro_unlock non_consumable JPY 500; pro_monthly subscription JPY 300 P1M")
        expect(rows.count == 2 && rows[1].period == "P1M" && rows[0].amount == "500", "products read back")
        expect(c.encoded(rows, repeating: ["subscription"]) == "pro_unlock non_consumable JPY 500; pro_monthly subscription JPY 300 P1M",
               "products written back the same")
        var one = c.Product(productID: "coins", type: "consumable", currency: "jpy", amount: "120", period: "P1M")
        expect(c.encoded([one], repeating: ["subscription"]) == "coins consumable JPY 120", "no period for a one-time product")
        expect(!one.needsID && !c.Product().needsID, "a complete or untouched product does not block the form")
        one.productID = "  "
        expect(one.needsID && c.Product(amount: "120").needsID && c.Product(type: "subscription").needsID,
               "price or type entered before an ID must not silently disappear")
        expect(c.encoded([one], repeating: ["subscription"]) == "", "a row without an ID is left out")
        expect(c.products("half typed").first?.productID == "half typed", "a short entry is kept, not lost")

        let regions = c.regions()
        expect(regions.contains { $0.value == "JP" && $0.label.contains("日本") }, "regions have Japanese names")
        expect(regions.allSatisfy { $0.value.count == 2 }, "regions are two-letter codes")
        expect(c.filtered(regions, by: "日本").contains { $0.value == "JP" }, "regions can be searched by name")
        expect(c.languageName("ja", fallback: "Japanese").hasPrefix("日本語"), "language shown in Japanese")

        checkCandidates()
        checkRules()
        checkScreenWords()

        if failures > 0 {
            print("StartGuideChoicesChecks: \(failures) failure(s)")
            exit(1)
        }
        print("StartGuideChoicesChecks: ok")
    }

    /// 候補に印を付ける質問（App Storeのカテゴリ）。保存する値はIDのカンマ区切りのまま。
    static func checkCandidates() {
        let c = StartGuideChoices.self
        let candidates = [c.Choice(value: "PRODUCTIVITY", label: "仕事効率化"), c.Choice(value: "UTILITIES", label: "ユーティリティ")]
        expect(c.others("PRODUCTIVITY, BOOKS", candidates: candidates) == ["BOOKS"], "candidates: a code that is not listed is the other one")
        expect(c.others("productivity", candidates: candidates).isEmpty, "candidates: a listed code is not an other, whatever its case")
        expect(c.withOthers("PRODUCTIVITY", typed: "BOOKS", candidates: candidates) == "PRODUCTIVITY,BOOKS",
               "candidates: ticked ones come first, then what was typed")
        expect(c.withOthers("PRODUCTIVITY,BOOKS", typed: "", candidates: candidates) == "PRODUCTIVITY",
               "candidates: clearing the field takes the typed code out and keeps the ticks")
        expect(c.withOthers("PRODUCTIVITY", typed: "UTILITIES", candidates: candidates) == "PRODUCTIVITY",
               "candidates: a listed code typed in the field is not added a second way")
        expect(c.withOthers("", typed: "", candidates: candidates) == "", "candidates: nothing chosen stays empty")
        // 並びには意味がある（App Storeのカテゴリは主・副の順）。開いただけ、欄を直しただけでは入れ替えない。
        expect(c.withOthers("BOOKS,PRODUCTIVITY", typed: "BOOKS", candidates: candidates) == "BOOKS,PRODUCTIVITY",
               "candidates: a typed code saved first stays first when the field is filled again")
        expect(c.withOthers("BOOKS,PRODUCTIVITY", typed: "BOOK", candidates: candidates) == "BOOK,PRODUCTIVITY",
               "candidates: editing the typed code keeps its place")
        expect(c.withOthers("BOOKS,PRODUCTIVITY", typed: "BOOKS, MUSIC", candidates: candidates) == "BOOKS,PRODUCTIVITY,MUSIC",
               "candidates: a second typed code goes to the end")
        expect(c.withOthers("BOOKS,PRODUCTIVITY,MUSIC", typed: "MUSIC", candidates: candidates) == "MUSIC,PRODUCTIVITY",
               "candidates: a removed typed code leaves, and the rest keep their order")
        // 候補のIDを欄に書いても保存されない。そのことを欄の下で言う。
        expect(c.typedCandidateNote("utilities, BOOKS", candidates: candidates)
               == "「ユーティリティ」は候補にあります。この欄に書いても保存されません。上の候補に印を付けてください。",
               "candidates: a listed code written in the field is answered under the field")
        expect(c.typedCandidateNote("BOOKS", candidates: candidates) == nil && c.typedCandidateNote("", candidates: candidates) == nil,
               "candidates: nothing is said when only unlisted codes are written")
        expect(c.toggled("PRODUCTIVITY,BOOKS", value: "UTILITIES", on: true, exclusive: []) == "PRODUCTIVITY,BOOKS,UTILITIES",
               "candidates: ticking a box keeps the typed code")
    }

    static func checkRules() {
        let r = StartGuideRules.self
        expect(!r.offersReload(errorKind: "input"), "error: a wrong input does not offer a reload")
        expect(r.offersReload(errorKind: "draft_changed") && r.offersReload(errorKind: "proposal_changed")
               && r.offersReload(errorKind: "files_changed"), "error: changed answers offer a reload")
        expect(r.offersReload(errorKind: nil), "error: a failed launch or an old engine still offers a reload")
        expect(r.keepsInput(shown: "a1", fresh: "a1"), "reload: the same saved answers keep what was typed")
        expect(!r.keepsInput(shown: "a1", fresh: "b2") && !r.keepsInput(shown: nil, fresh: "b2") && !r.keepsInput(shown: nil, fresh: nil),
               "reload: changed or unknown saved answers do not")
        expect(r.discardArguments(id: "d1", confirmed: false) == ["--discard-draft", "d1"], "discard: the first call only shows")
        expect(r.discardArguments(id: "d1", confirmed: true) == ["--discard-draft", "d1", "--confirm-discard", "d1"],
               "discard: the confirmed call names the same answers")
        expect(r.savedNote(added: ["ios.declarations.ads"], sent: ["ads": "no"], correcting: false) == "保存しました。", "saved: added")
        let none = r.savedNote(added: [], sent: ["ads": "pending"], correcting: false)
        expect(!none.hasPrefix("保存しました") && none.contains("未定"), "saved: nothing added is not called saved")
        expect(!r.savedNote(added: nil, sent: ["tester_plan": "others"], correcting: false).hasPrefix("保存しました"),
               "saved: a decided value that was kept is not called saved")
        let part = r.savedNote(added: ["ios.categories"], sent: ["apple_category": "GAMES", "ads": "pending"], correcting: false)
        expect(part.hasPrefix("保存しました。") && part.contains("未定"), "saved: a part saved names what stays open")
        expect(r.savedNote(added: nil, sent: ["ads": "yes"], correcting: true) == "保存しました。", "saved: a correction has no added list")
    }

    /// 追加まわりの画面が、直した書き方に戻っていないこと（ソースの文字列で確かめる）。
    static func checkScreenWords() {
        let sources = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
            .appendingPathComponent("Sources")
        func read(_ name: String) -> String {
            (try? String(contentsOf: sources.appendingPathComponent(name), encoding: .utf8)) ?? ""
        }
        let guide = read("StartGuidePane.swift"), missing = read("MissingQuestionsPane.swift")
        let ids = read("StoreIdsPane.swift"), intake = read("ReleaseIntakePane.swift")
        let list = read("SharedDeliveryView.swift"), inputs = read("StartGuideChoiceViews.swift")
        let welcome = read("OnboardingView.swift")

        expect(welcome.contains("Label(\"アプリを追加…\"") && welcome.contains("\"アプリ一覧へ\"")
               && welcome.contains("store.state.showsProgress") && !welcome.contains("store.state.dots"),
               "welcome: add, practice and the optional guide share a single progress display")
        expect(guide.contains("if !value.asksForFolder || !(value.drafts ?? []).isEmpty")
               && !guide.contains("Text(\"新しいアプリ\")") && guide.contains("report != nil || opening.isEmpty"),
               "guide: a fresh start shows one folder action and a failed resume cannot open a different draft")
        expect(guide.contains("value.resumed_note") && guide.contains("report.proposal_dropped")
               && guide.contains("value.dropped_note") && guide.contains("case _ where report.needsStoreCorrection:"),
               "guide: explain a resumed folder and excluded candidates, and offer to restore missing stores")
        expect(guide.contains("StartGuideAnswers.suggestion(") && guide.contains("suggestion == nil ? question.defaultValue")
               && guide.contains("Button(\"この候補に印を付ける\") { answer.wrappedValue = suggestion }"),
               "guide: a partial declaration starts unchecked and has its own explicit action")
        expect(inputs.contains(".onChange(of: answer, initial: true)") && inputs.contains("rows = StartGuideChoices.products(value)")
               && inputs.contains("guard new != StartGuideChoices.products(answer)") && guide.contains(".id(formRevision)"),
               "products: the parent answer restores the displayed rows without creating unsaved input")
        let lines = guide.components(separatedBy: .newlines).map { $0.trimmingCharacters(in: .whitespaces) }.joined(separator: "\n")
        expect(lines.contains("if report?.state != \"registered\" {\nButton(\"閉じる\"")
               && lines.contains(".keyboardShortcut(.cancelAction)\n.launchTowerCheckID(\"guide-open-pad\")"),
               "guide: after registration one action closes the sheet, including Escape")
        // 止まった画面に次の一手がある。
        expect(guide.contains("case \"incomplete\" where !(report.repair ?? []).isEmpty:") && guide.contains("\"未定の項目に答える\") { correcting = true }"),
               "guide: a stopped screen has its next step as the main button")
        // 案内が指す名前は、実際のボタンの名前。
        let editor = "共通の回答・申告を編集…", preflight = "始める前の確認…"
        expect(list.contains("Button(\"\(editor)\")") && guide.contains("「\(editor)」") && !guide.contains("あとで答える質問に答える"),
               "guide: the later questions are named by the button that opens them")
        expect(list.contains("Button(\"\(preflight)\")") && ids.contains("「\(preflight)」") && !ids.contains("配信前の事前確認"),
               "ids: the next place is named by its button")
        // 言葉。
        expect(!guide.contains("下書き\")") && guide.contains("Button(\"保存した回答を読み直す\")") && guide.contains("をこのMacに追加しました"),
               "guide: the saved answers and local addition are named")
        expect(!guide.contains("点検はもう始まっています") && guide.contains("追加したバージョンが一覧に表示されると、点検とビルドを自動で始めます")
               && guide.contains("発射台で進み具合と次の作業を確認できます"),
               "guide: adding succeeds before the list refresh that starts the checks")
        expect(list.contains("追加の途中") && !list.contains("登録の途中"), "list: an app being added is named the same way everywhere")
        expect(!guide.contains("round.number") && !guide.contains("later.count)つ"), "guide: no round numbers that skip, no odd counter")
        expect(guide.contains("TextField(\"管理名（内部ID）\"") && guide.contains("例 beta-2") && guide.contains("管理名が重なっています"),
               "guide: the local name says what it takes and why the button is off")
        // エラーの下の読み直し。
        expect(guide.contains("StartGuideRules.offersReload(errorKind: errorKind)")
               && guide.contains("StartGuideRules.keepsInput(shown: report?.draft_revision, fresh: value.draft_revision)")
               && !guide.contains("別の画面で更新された可能性があります"), "guide: a reload keeps the input unless the saved answers changed")
        // 追加するバージョンと、ソースとの食い違い。
        expect(guide.contains("report.version_warnings") && guide.contains("追加するバージョン"), "guide: the version to add is shown before adding")
        // 途中の回答を消す。確認の後だけ。
        expect(guide.contains("StartGuideRules.discardArguments(id: item.id, confirmed: false)")
               && guide.contains("StartGuideRules.discardArguments(id: ask.id, confirmed: true)")
               && list.contains("discardDraft(ask.id, confirmed: true)") && list.contains("discardDraft(draft.id, confirmed: false)")
               && list.contains("if !draft.active {"), "discard: set-aside answers are discarded only after the confirmation")
        // 入力中に閉じるときの確認。
        for (name, text) in [("missing", missing), ("ids", ids), ("intake", intake), ("guide", guide)] {
            expect(text.contains("保存していない入力を破棄しますか？") && text.contains("編集中・未保存"),
                   "\(name): closing with unsaved input asks first")
            expect(text.contains("FittingRow {") && text.contains(".interactiveDismissDisabled(busy ||") && text.contains(".disabled(busy)")
                   && text.components(separatedBy: "ProgressView()").count == 2,
                   "\(name): saving protects edits and dismissal with one progress indicator")
        }
        expect(intake.contains("if dirty { discard = true } else { close() }") && intake.contains("launchTowerCheckID(\"release-sheet-close\")"),
               "intake: an unchanged sheet closes at once, and the check ID stays")
        expect(ids.contains(".keyboardShortcut(.cancelAction).disabled(busy)"), "ids: the sheet cannot be closed while saving")
        // 後回しの質問。
        expect(missing.contains("StartGuideRules.savedNote(added: value.added, sent: sent, correcting: wasCorrecting)")
               && !missing.contains("Text(\"保存しました。\")"), "missing: saved is said only when something was added")
        expect(missing.contains(".keyboardShortcut(correcting ? nil : .defaultAction)"), "missing: Return saves additions only")
        expect(missing.contains("correcting ? !answers.isEmpty : !given().isEmpty")
               && missing.contains(".disabled(busy || given().isEmpty || productNeedsID)"),
               "missing: clearing a saved choice can be cancelled even if there is no valid answer to save")
        expect(inputs.contains("if row.needsID") && guide.contains("primary(report).disabled(productNeedsID || !unmade.isEmpty)")
               && [guide, missing].allSatisfy { $0.contains(".onPreferenceChange(ProductNeedsID.self)") && $0.contains(".id(formRevision)") },
               "products: block partial rows until fixed or explicitly removed, reset local edits on cancel")
        expect(missing.contains("決めた後はこの画面で変えられません"), "missing: what cannot be changed here is said")
        expect(!guide.contains(".defaultAction") && !ids.contains(".defaultAction"), "guide and ids: Return does not confirm values that cannot be taken back")
        // 短い説明・確かめること・くわしく。
        for (name, text) in [("guide", guide), ("missing", missing)] {
            expect(text.contains("CheckLines(question:") && text.contains("QuestionDetails(question:") && text.contains("question.brief ?? question.shownHint"),
                   "\(name): every question shows one short line, what to check, and folds the rest")
        }
        if let start = inputs.range(of: "struct CheckLines"), let end = inputs.range(of: "struct QuestionDetails") {
            expect(!inputs[start.lowerBound..<end.lowerBound].contains("DisclosureGroup"), "check: what cannot be changed later is never folded")
        } else { expect(false, "check: the lines and the details exist") }
        expect(inputs.contains("Label(\"おすすめ\", systemImage:") && inputs.contains(".accessibilityLabel(\"確かめる：\" + check)"),
               "marks: said in words, not by colour alone")
        // 候補と、商品を消すボタン。
        expect(inputs.contains("CandidateInput(") && inputs.contains("その他（IDを書く）"), "inputs: candidates are ticked, with a field for the rest")
        expect(inputs.contains("StartGuideChoices.typedCandidateNote(other, candidates: candidates)"),
               "inputs: a listed code written in the free field is not dropped without a word")
        expect(guide.components(separatedBy: "「詳細」→「登録内容」→「共通の回答・申告を編集…」").count == 3,
               "guide: the way to the later questions starts from the screen the person is on after adding")
        expect(inputs.contains("\"この商品を消す\", systemImage: \"minus.circle\"") && inputs.contains(".labelStyle(SquareIconLabel())")
               && !inputs.contains(".labelStyle(.iconOnly)"), "inputs: the remove button has a full-size target")
    }

    static func expect(_ condition: Bool, _ message: String) {
        if !condition {
            failures += 1
            print("FAIL: \(message)")
        }
    }
}
