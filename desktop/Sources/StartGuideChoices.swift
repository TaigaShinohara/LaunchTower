import Foundation

/// Lists a question can be answered from by ticking boxes, and the product rows, written back as the same text the
/// engine takes (comma-separated codes; "ID 種類 通貨 金額 [期間]" joined with "; "). Nothing here is sent anywhere.
enum StartGuideChoices {
    /// 専門の言葉に添える、ふつうの言葉の説明。見て分かる項目には付けない。
    static func meaning(_ key: String) -> String? {
        [
            "bundle": "ストアがアプリを見分けるための名前です。公開した後は変えられません。",
            "package_name": "Google Playがアプリを見分けるための名前です。公開した後は変えられません。",
            "framework": "アプリを組み立てる道具です。",
            "version": "使う人に見える番号です。",
            "build": "出し直すたびに増やす、通し番号です。",
            "sku": "App Storeの管理用の名前です。使う人には見えません。",
            "locales": "ストアの紹介文を出す言語です。",
            "default_language": "紹介文のもとになる言語です。",
        ][key]
    }

    struct Choice: Equatable, Sendable {
        let value: String
        let label: String
    }

    /// The codes in an answer, in the order they were chosen, without blanks or repeats.
    static func chosen(_ answer: String) -> [String] {
        var seen = Set<String>()
        return answer.split(whereSeparator: { $0 == "," || $0 == "、" || $0 == " " })
            .map { String($0) }
            .filter { !$0.isEmpty && seen.insert($0.lowercased()).inserted }
    }

    /// The answer after ticking or unticking one box. An exclusive choice ("どれもない") clears the others, and ticking
    /// any other box clears it.
    static func toggled(_ answer: String, value: String, on: Bool, exclusive: [String]) -> String {
        var values = chosen(answer).filter { $0.caseInsensitiveCompare(value) != .orderedSame }
        if on {
            if exclusive.contains(value) {
                values = []
            } else {
                values.removeAll { exclusive.contains($0) }
            }
            values.append(value)
        }
        return values.joined(separator: ",")
    }

    /// The name shown for a language code: the Japanese name macOS has for it, otherwise the store's English name.
    static func languageName(_ code: String, fallback: String) -> String {
        let name = Locale(identifier: "ja").localizedString(forIdentifier: code)
        guard let name, !name.isEmpty, name != code else { return fallback }
        return "\(name)（\(fallback)）"
    }

    /// Every two-letter country or region macOS knows, with its Japanese name, sorted by that name.
    static func regions() -> [Choice] {
        let japanese = Locale(identifier: "ja")
        return Locale.Region.isoRegions
            .map(\.identifier)
            .filter { $0.count == 2 && $0.allSatisfy(\.isLetter) }
            .compactMap { code in
                guard let name = japanese.localizedString(forRegionCode: code), !name.isEmpty else { return nil }
                return Choice(value: code, label: "\(name)（\(code)）")
            }
            .sorted { $0.label.localizedStandardCompare($1.label) == .orderedAscending }
    }

    /// The choices whose label or code contains the typed words. Empty words keep every choice.
    static func filtered(_ choices: [Choice], by words: String) -> [Choice] {
        let words = words.trimmingCharacters(in: .whitespaces)
        guard !words.isEmpty else { return choices }
        return choices.filter { $0.label.localizedCaseInsensitiveContains(words) || $0.value.localizedCaseInsensitiveContains(words) }
    }

    /// One in-app product as the person entered it on the screen.
    struct Product: Equatable, Identifiable, Sendable {
        var id = UUID()
        var productID = ""
        var type = ""
        var currency = "JPY"
        var amount = ""
        var period = ""

        /// 商品IDのない行はエンジンに送れない。ほかの欄を先に書いた場合は保存前に知らせる。
        var needsID: Bool {
            productID.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty &&
                (!type.isEmpty || currency != "JPY" || !amount.isEmpty || !period.isEmpty)
        }

        static func == (lhs: Product, rhs: Product) -> Bool {
            lhs.productID == rhs.productID && lhs.type == rhs.type && lhs.currency == rhs.currency
                && lhs.amount == rhs.amount && lhs.period == rhs.period
        }
    }

    /// The rows read back from a saved answer. A part that does not have the four words is kept as typed in the ID,
    /// so nothing the person wrote disappears; the engine names what is wrong with it when saving.
    static func products(_ answer: String) -> [Product] {
        answer.split(separator: ";").compactMap { part in
            let words = part.split(separator: " ").map(String.init)
            guard !words.isEmpty else { return nil }
            guard words.count >= 4 else { return Product(productID: words.joined(separator: " ")) }
            return Product(productID: words[0], type: words[1], currency: words[2], amount: words[3],
                           period: words.count > 4 ? words[4] : "")
        }
    }

    /// The text the engine takes for the rows. A row with no ID is left out; a period is written only for a type that renews.
    static func encoded(_ rows: [Product], repeating: [String]) -> String {
        rows.compactMap { row -> String? in
            let id = row.productID.trimmingCharacters(in: .whitespaces)
            guard !id.isEmpty else { return nil }
            var words = [id, row.type, row.currency.trimmingCharacters(in: .whitespaces).uppercased(),
                         row.amount.trimmingCharacters(in: .whitespaces)]
            if repeating.contains(row.type), !row.period.isEmpty { words.append(row.period) }
            return words.joined(separator: " ")
        }
        .joined(separator: "; ")
    }
}

extension StartGuideChoices {
    /// The typed codes that are not among the candidates, in the order they were written.
    static func others(_ answer: String, candidates: [Choice]) -> [String] {
        chosen(answer).filter { code in !candidates.contains { $0.value.caseInsensitiveCompare(code) == .orderedSame } }
    }

    /// The answer after the free field changed. The order of `answer` is kept, because the order has a meaning (the
    /// first App Store category is the primary one): each code typed before is replaced in its place by what is typed
    /// now, and anything new goes to the end. A candidate typed in the free field is left out: it is chosen with its box.
    static func withOthers(_ answer: String, typed: String, candidates: [Choice]) -> String {
        var fresh = others(typed, candidates: candidates)
        var result: [String] = []
        for code in chosen(answer) {
            if candidates.contains(where: { $0.value.caseInsensitiveCompare(code) == .orderedSame }) {
                result.append(code)
            } else if !fresh.isEmpty {
                result.append(fresh.removeFirst())
            }
        }
        return (result + fresh).joined(separator: ",")
    }

    /// The candidates whose code was written in the free field. Such a code is not saved from there, so the screen says
    /// to tick the box instead.
    static func typedCandidates(_ typed: String, candidates: [Choice]) -> [Choice] {
        chosen(typed).compactMap { code in candidates.first { $0.value.caseInsensitiveCompare(code) == .orderedSame } }
    }

    /// The line under the free field when a listed code was written there. Nil when there is nothing to say.
    static func typedCandidateNote(_ typed: String, candidates: [Choice]) -> String? {
        let listed = typedCandidates(typed, candidates: candidates)
        guard !listed.isEmpty else { return nil }
        return listed.map { "「\($0.label)」" }.joined(separator: "") + "は候補にあります。この欄に書いても保存されません。上の候補に印を付けてください。"
    }
}

/// Small decisions of the screens that add an app. They hold no screen state, so they can be checked alone.
enum StartGuideRules {
    /// Whether the reload button is offered under an error. A wrong input is fixed in the field that is still on the
    /// screen, so reloading has nothing to add there. A failed launch or an unreadable answer has no kind and keeps it.
    static func offersReload(errorKind: String?) -> Bool { errorKind != "input" }

    /// Whether what was typed can stay after a reload: the saved answers are the ones the screen was showing.
    static func keepsInput(shown: String?, fresh: String?) -> Bool { shown != nil && shown == fresh }

    /// The arguments that show what would be discarded, and, once the person has confirmed, discard it.
    static func discardArguments(id: String, confirmed: Bool) -> [String] {
        ["--discard-draft", id] + (confirmed ? ["--confirm-discard", id] : [])
    }

    /// What is said after the later questions were sent. Nothing is called saved when nothing was added.
    static func savedNote(added: [String]?, sent: [String: String], correcting: Bool) -> String {
        if correcting { return "保存しました。" }
        let open = sent.values.contains("pending")
        guard let added, !added.isEmpty else {
            return open ? "保存した項目はありません。「未定」のままの質問は、決まったときにここで答えます。"
                        : "保存した項目はありません。保存済みの値は変わっていません。"
        }
        return open ? "保存しました。「未定」のままの質問は、決まったときにここで答えます。" : "保存しました。"
    }
}
