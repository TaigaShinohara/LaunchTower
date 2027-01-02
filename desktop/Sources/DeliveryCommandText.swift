import Foundation

/// 配信画面の言葉と小さな決まりごと。画面（SwiftUI）から切り離し、`build.sh --test` の確認で確かめる。
enum DeliveryCommandText {
    /// ストア操作の履歴に出す名前。配信エンジンの内部の操作名を、そのまま画面に出さない。
    static func operationTitle(_ action: String) -> String {
        if action.hasPrefix("prior-") { return "更新前の承認記録" }
        if action.hasPrefix("resume-") { return "自動でできる作業" }
        return [
            "store-status": "ストアの状況取得", "submit": "審査に提出", "publish": "本番公開",
            "upload-build": "ビルドのアップロード", "play-edit": "Google Playのテスト配信の編集", "build": "ビルド",
            "authorization-submit": "審査に提出するための承認", "authorization-publish": "本番公開の承認",
            "listing-draft": "紹介文と画像の下書き", "review-draft": "審査の下書き",
            "screen-upload": "投入の読み戻し", "screen-draft": "下書きの読み戻し", "screen-build_selection": "選択ビルドの読み戻し",
            "screen-approval": "画面提出の承認", "screen-submission": "提出結果の読み戻し",
            "review-watch": "審査状況の読み取り", "rejection-note": "審査の指摘の記録", "rejection-fix": "差し戻しへの対応記録",
        ][action] ?? action
    }

    /// 一覧の作業を、その場で押して進めるボタンの言葉。画面から進められない作業では nil。
    /// 審査への提出と公開はここに入れない。確認票と本人の承認を通す。
    static func runLabel(_ command: [String], category: String?) -> String? {
        if command.first == "resume", command.contains("--store") { return "ストアの状態を確認" }
        guard category == "runnable" else { return nil }
        return ["qa": "登録したテストを実行", "draft": "下書きを作成・保存", "review-draft": "審査の下書きを用意",
                "upload-build": "ビルドをアップロード"][command.first ?? ""]
    }

    /// 審査への提出と公開の結果の文。ほかの操作や知らない状態では nil。
    static func sendingResult(_ action: String, state: String?) -> String? {
        let name = ["submit": "審査への提出", "publish": "公開の依頼"][action]
        guard let name else { return nil }
        return ["received": "\(name)を、ストアが受け付けました。",
                "requested": "\(name)を依頼しました。ストアの受け付けはまだ確認できていません。「ストアの状態を確認」で確かめてください。",
                "reconciliation_required": "前に受け付けた操作と、今のストアの状態が合いません。送り直さず、公式画面で確かめてください。"][state ?? ""]
    }

    /// 承認を保存した後の文。保存しただけで、まだ何も送っていないことと、この承認がいつ使われるか、
    /// 気が変わったときの取り消し方（「その他の操作」）を伝える。
    static func approvalSaved(_ action: String) -> String {
        if action == "publish" {
            return "このバージョンを公開する承認を保存しました。まだ公開していません。\n"
                + "内容が変わらない限り、この承認で公開できます。このアプリから使うときは、確認が出ます。\n"
                + "使う前なら、「その他の操作」の「\(StoredApprovalConfirmation.withdrawLabel("publish"))」で取り消せます。"
        }
        return "このバージョンを審査に提出する承認を保存しました。まだ審査に提出していません。\n"
            + "内容が変わらない限り、この承認で審査に提出できます（AIアシスタントにストアまで進めるよう頼んだときも使われます）。"
            + "このアプリから使うときは、確認が出ます。\n"
            + "使う前なら、「その他の操作」の「\(StoredApprovalConfirmation.withdrawLabel("submit"))」で取り消せます。"
    }

    /// ストアへ提出か公開を送る操作か。確認票を出すだけの操作や、承認の保存と取り消しは含まない。
    static func sends(_ arguments: [String]) -> Bool {
        ["submit", "publish"].contains(arguments.first ?? "") && !Set(arguments).isDisjoint(with: ["--approve", "--use-approval"])
    }

    /// 確認票が返り得るのは照会と、保存済みの承認を使えなかった場合だけ。送信後の応答で再承認させない。
    static func acceptsApprovalRequest(_ arguments: [String], state: String?) -> Bool {
        guard arguments.count >= 2, ["submit", "publish"].contains(arguments[0]), !arguments[1].isEmpty else { return false }
        if arguments.count == 2 { return state == "confirmation_required" }
        return arguments.count == 3 && arguments[2] == "--use-approval"
            && (state == "approval_changed" || state == "confirmation_required")
    }

    /// 不明な応答に対して実行の成否を断定しない。送信か、このMacの承認を変えるだけかで確認先が異なる。
    static func unresolvedApproval(_ arguments: [String]) -> String? {
        if sends(arguments) {
            return "送信結果は未確認です。送り直さず、「審査と公開の状況を取得」かストアの管理画面で受け付けを確認してください。"
        }
        if arguments.first == "apple-screen" {
            return "画面提出の承認が変わったかを確認できません。提出する前に一覧を読み直し、本番の確認票を確認してください。"
        }
        if ["submit", "publish"].contains(arguments.first ?? ""),
           arguments.contains("--save-approval") || arguments.contains("--withdraw-approval") {
            return "承認の変更結果は未確認です。一覧を読み直し、ストア操作の履歴を確認してください。"
        }
        return nil
    }

    /// 画面提出の承認と取り消しでは、対象のビルドと下書きが一致し、工程が進んだ（戻った）応答を必要とする。
    static func screenApprovalRecorded(_ arguments: [String], response: Data, scopes: [String: String]?) -> Bool {
        struct Plan: Decodable {
            let active, automatic: Bool
            let next, hold: String
            let confirmation, publication_confirmation: String?
            let scopes: [String: String]
        }
        struct Reply: Decodable {
            let apple_screen: Plan
            let error, outcome: String?
        }
        guard arguments.first == "apple-screen", arguments.count >= 3, let scopes,
              let reply = try? JSONDecoder().decode(Reply.self, from: response),
              reply.error == nil, reply.outcome == nil else { return false }
        let plan = reply.apple_screen
        guard plan.active, plan.confirmation == nil,
              ["upload", "draft", "build_selection"].allSatisfy({ scopes[$0] != nil && scopes[$0] == plan.scopes[$0] })
        else { return false }
        if arguments[2] == "--withdraw" {
            return arguments.count == 3 && plan.next == "approval" && !plan.hold.isEmpty
        }
        guard arguments[2] == "--approve", plan.next == "submission", plan.hold.isEmpty else { return false }
        if plan.automatic {
            return arguments.count == 6 && arguments[4] == "--approve-publication"
                && plan.publication_confirmation == arguments[5]
        }
        return arguments.count == 4 && plan.publication_confirmation == nil
    }

    /// 提出や公開が失敗で終わったとき、ストアに届いたかを1文で言う。配信エンジンは送る直前に記録を残すので、
    /// 失敗の前後で記録が増えていなければ、送る前に止まっている。言い切れないときは確かめる場所を言う。
    /// - Parameter state: 失敗の後に増えた記録の状態。増えていなければ nil。
    static func failedSending(_ action: String, recorded state: String?) -> String? {
        let done = action == "publish" ? "公開" : "審査への提出"
        switch state {
        case nil: return action == "publish" ? "公開していません。" : "審査には提出していません。"
        case "rejected": return "\(done)は完了していません。"
        case "running", "unknown": return "ストアに届いたかは分かりません。やり直す前に、ストアの画面で確かめてください。"
        default: return nil
        }
    }

    /// 保存した承認を取り消した結果の文。ほかの状態では nil。ストアには何も送っていないことを言う。
    static func approvalWithdrawn(_ action: String, state: String?) -> String? {
        let what = action == "publish" ? "公開" : "審査への提出"
        switch state {
        case "approval_withdrawn":
            return "保存した\(what)の承認を取り消しました。ストアには何も送っていません。すでに送った操作は取り消されません。\n"
                + "もう一度進めるときは、確認票を読んで承認し直します。"
        case "no_saved_approval":
            return "取り消す承認はありません。このバージョンの\(what)の承認は保存されていません。"
        default:
            return nil
        }
    }

    /// 下書きで送らなかった項目の名前（配信エンジンの DRAFT_ITEMS と同じ）。値は応答に入っていない。
    static let draftItems = [
        "review_contact": "審査の連絡先", "review_signin": "審査用のサインイン", "review_notes": "審査メモ",
        "age_rating": "年齢制限の回答", "export_compliance": "輸出コンプライアンスの回答", "categories": "カテゴリ",
        "content_rights": "コンテンツの権利の回答", "version_terms": "公開方法", "copyright": "著作権表示", "price": "価格",
        "app_info": "アプリ名・サブタイトル・プライバシーポリシーのURL", "release_notes": "リリースノート",
        "play_contact": "連絡先", "play_contact_email": "連絡先のメールアドレス", "play_contact_phone": "連絡先の電話番号",
        "play_contact_website": "連絡先のウェブサイト",
    ]

    /// 入るまで下書きが完了にならない項目。配信エンジンの REQUIRED_DRAFT から、輸出コンプライアンスを除いたもの
    /// （ストアの画面で申告する項目で、残っていても配信エンジンは下書きを完了として扱う）。
    /// 応答に入れ方（`left_out`）が無いとき（古い配信エンジン）だけ、この表で見分ける。
    static let requiredDraftItems: Set<String> = [
        "review_contact", "review_signin", "age_rating", "categories", "content_rights",
        "version_terms", "copyright", "price",
    ]

    /// App Store の状態の言葉。ストア自身の言葉は括弧で残す。知らない状態はそのまま出す。
    static func storeState(_ state: String) -> String {
        let words = [
            "PREPARE_FOR_SUBMISSION": "提出の準備中", "READY_FOR_REVIEW": "提出の準備ができています",
            "WAITING_FOR_REVIEW": "審査待ち", "IN_REVIEW": "審査中", "PENDING_DEVELOPER_RELEASE": "承認済み・公開待ち",
            "PENDING_APPLE_RELEASE": "承認済み・Appleの公開待ち", "PROCESSING_FOR_DISTRIBUTION": "配信の処理中",
            "READY_FOR_SALE": "配信中", "READY_FOR_DISTRIBUTION": "配信中", "REJECTED": "差し戻し",
            "METADATA_REJECTED": "差し戻し", "DEVELOPER_REJECTED": "取り下げ済み",
        ]
        if state == "registration_required" { return "このバージョンは、まだストアにありません" }
        return words[state].map { "\($0)（\(state)）" } ?? state
    }

    /// ストアに保存する操作（下書き・ビルド・審査の下書き）と、状況の取得の結果の文。応答の中身（JSON）は画面に出さない。
    /// 送らなかった項目は名前だけを出す（理由の文には設定の名前が入るので出さない）。知らない形の応答では nil。
    static func storeResult(_ action: String, response: Data) -> String? {
        guard let object = try? JSONSerialization.jsonObject(with: response) as? [String: Any], object["error"] == nil else {
            return nil
        }
        let state = object["state"] as? String
        // この操作のことだけを言う。前に送った提出の結果がまだ分からないこともあるので、「まだ提出していない」とは言い切らない。
        let notSubmitted = "この操作では、審査に提出していません。"
        switch action {
        case "upload-build":
            if state == "build_verified" {
                return "ビルドがこのバージョンに結び付いたことを、ストアで確かめました。" + notSubmitted
            }
            if state == "processing" {
                return "ビルドをストアへ送りました。ストアの処理が終わるのを待っています。" + notSubmitted
            }
            return nil
        case "review-draft":
            guard object["draft"] != nil else { return nil }
            return "審査用の下書きに、このバージョンを入れました。" + notSubmitted
        case "store-status":
            guard let remote = object["remote"] as? [String: Any] else { return nil }
            guard let remoteState = remote["state"] as? String, !remoteState.isEmpty else { return "ストアの状況を読み取りました。" }
            return "ストアの状況を読み取りました。ストアの表示: \(storeState(remoteState))"
        case "draft":
            let codes = (object["skipped"] as? [[String: Any]] ?? []).compactMap { $0["item"] as? String }
            func names(_ list: [String]) -> String {
                var seen = Set<String>()
                return list.map { draftItems[$0] ?? "ほかの項目" }.filter { seen.insert($0).inserted }.joined(separator: "、")
            }
            // 入るまで終わらない項目は、配信エンジンが名前と入れ方を言葉で返す（値も設定の名前も入っていない）。
            // 多くはこのアプリの質問に答えると次の下書きで送られるので、「ストアの画面で入力」とは案内しない。
            let left = (object["left_out"] as? [[String: Any]] ?? []).compactMap { row -> (item: String, title: String, how: String)? in
                guard let item = row["item"] as? String, let title = row["title"] as? String, !title.isEmpty else { return nil }
                // 配信エンジンが名前を知らない項目は、内部の名前がそのまま入っているので出さない。
                return (item, title == item ? draftItems[item] ?? "ほかの項目" : title, row["how"] as? String ?? "")
            }
            let told = Set(left.map(\.item))
            let required = left.isEmpty ? codes.filter(requiredDraftItems.contains) : []
            let others = codes.filter { !told.contains($0) && !required.contains($0) }
            var lines: [String]
            switch state {
            case "draft_verified":
                lines = [required.isEmpty && left.isEmpty ? "紹介文と画像の下書きをストアに保存し、読み戻して確かめました。"
                                                          : "紹介文と画像の下書きを、一部だけストアに保存しました。"]
            case "uncommitted_edit_verified":
                lines = ["Google Playに送る内容（紹介文・画像・ビルド）をまとめ、Playの検証を通しました。まだ確定していないので、ストアの内容は変わっていません。"]
            case "console_required":
                return "この配信先の下書きは、Play Consoleの画面で入れます。ここからは、ストアに何も送っていません。"
            default:
                return nil
            }
            if !left.isEmpty {
                var seenTitles = Set<String>(), seenWays = Set<String>()
                let titles = left.map(\.title).filter { seenTitles.insert($0).inserted }
                let ways = left.map(\.how).filter { !$0.isEmpty && seenWays.insert($0).inserted }
                lines.append("まだ入っていない項目: \(titles.joined(separator: "、"))。入るまで、この作業は終わりになりません。")
                if !ways.isEmpty { lines.append("入れ方: " + ways.joined(separator: " ")) }
                // 配信エンジンの「このアプリの残りの質問」は、この画面では「共通の回答・申告を編集…」から答える。
                if ways.contains(where: { $0.contains("このアプリの残りの質問") }) {
                    lines.append("「このアプリの残りの質問」は、「詳細と操作」の「共通の回答・申告を編集…」から答えます（シンプル表示では、先に「詳細」を押します）。")
                }
                lines.append("済んだら、もう一度下書きを保存します（ストアに入ったことを読み直します）。")
            } else if !required.isEmpty {
                lines.append("まだ入っていない項目: \(names(required))。入るまで、この作業は終わりになりません。"
                             + "ストアの画面で入力するか、AIアシスタントに頼みます。")
            }
            if !others.isEmpty { lines.append("送っていない項目: \(names(others))。要るときは、ストアの画面で入力します。") }
            lines.append(notSubmitted)
            return lines.joined(separator: "\n")
        default:
            return nil
        }
    }

    /// 履歴の状態の言葉。
    static func operationStatus(_ state: String) -> String {
        [
            "running": "実行中", "unknown": "結果未確定", "unconfirmed": "結果未確定",
            "requested": "依頼済み", "received": "ストアで受け付けを確認",
            "verified": "保存内容を確認済み", "rejected": "拒否", "validated": "内容をチェック済み", "failed": "失敗",
            "needs_owner": "本人の再承認が必要", "superseded": "履歴のみ",
            "approved": "承認を保存済み", "withdrawn": "取り消し済み", "opening": "編集を開始中", "open": "編集中",
            "observed": "読み取り済み", "recorded": "記録済み", "checked": "確認済み",
        ][state] ?? state
    }
}

/// `go` の結果。進めた後に何が残ったかを、担当ごとに短く伝える。
struct GoReport: Decodable, Sendable {
    struct Item: Decodable, Sendable {
        let title: String
        let optional: Bool?
        let code: String?
        let why: String?
        let `do`: String?
    }

    struct Release: Decodable, Sendable {
        let id: String
        let progress: [Progress]?
        var stops: [String]?
        var details: [String]?
        /// ストアの下書きまで進めたときに、この版でストアに書いたこと（文の配列）。古い出力と、ストアへ進めない実行にはない。
        var store_written: [String]?
        var reasons: [String] {
            (stops ?? []) + (progress ?? []).filter { $0.outcome == "unconfirmed" }.compactMap(\.message)
        }
    }

    struct Progress: Decodable, Sendable {
        let outcome: String?
        let message: String?
        let log: String?
        /// 工程の名前。古い出力にはない。
        var check: String?
        /// 失敗の種類（AIエージェント向けの名前）。画面には出さない。
        var error: String?
        /// 下書きで送らなかった項目の名前。画面では `store_written` の文で伝える。
        var skipped: [String]?
    }

    struct Unanswered: Decodable, Sendable {
        let title: String
    }

    let releases: [Release]?
    let left: [String: [Item]]?
    let unanswered: [Unanswered]?
    let build_held: String?
    /// 公開を確認済みなので、対象から外したバージョンのID。古い出力にはない。
    var skipped_published: [String]?

    var log: String? { releases?.flatMap { $0.progress ?? [] }.compactMap(\.log).first }

    /// バージョンのID（`アプリ/配信先/バージョン/ビルド/トラック`）を、画面に出す形にする。読めないIDはそのまま返す。
    static func scope(_ id: String) -> String {
        let parts = id.split(separator: "/").map(String.init)
        guard parts.count == 5 else { return id }
        return "\(parts[1])　\(parts[2])（ビルド \(parts[3])）・\(parts[4])"
    }

    var summary: String { summary() }

    /// 画面に出す文。CLIのコマンド名も、内部のIDも出さない。
    /// 1行目は、この実行で分かったことにする（シンプル表示は1行目だけを添える）。順は、この実行で止まった作業、
    /// ビルドの前に要るもの。どちらもなければ「自動でできるところまで進めました。」。残った作業の先頭は1行目に出さない
    /// （アプリ全体の一覧の先頭で、見ているバージョンの次の一手と食い違うことがある）。
    /// - Parameters:
    ///   - viewing: この文を出すバージョンのID（操作を始めたときに見ていたバージョン）。止まったのが同じバージョンなら、名前を省く。
    ///   - name: バージョンのIDを、アプリ名・配信先・バージョンの言葉にする。
    func summary(viewing: String? = nil, name: (String) -> String = GoReport.scope) -> String {
        var lines: [String] = []
        let stopped = (releases ?? []).flatMap { $0.progress ?? [] }.filter { $0.outcome == "unconfirmed" }.compactMap(\.message)
        var seen = Set<String>()
        let reasons = stopped.filter { seen.insert($0).inserted }
        let setup = (left?["person"] ?? []).first { $0.code == "mac_setup" }
        var setupLeads = false
        let published = skipped_published ?? []
        if let reason = reasons.first {
            // 同じ理由で全部の版が止まったとき（アプリのフォルダが無いなど）は、1つの版の名前を付けない。
            let owners = (releases ?? []).filter { ($0.progress ?? []).contains { $0.outcome == "unconfirmed" && $0.message == reason } }
            let owner = owners.count == 1 ? owners.first?.id : nil
            let prefix = owner.flatMap { $0 == viewing ? nil : name($0) + "　" } ?? ""
            lines.append(prefix + "止まった作業　" + reason)
        } else if (releases ?? []).isEmpty, !published.isEmpty, (left ?? [:]).values.allSatisfy(\.isEmpty) {
            // 公開を確認済みのバージョンだけのアプリ。進めるものがない。
            return "公開を確認済みのバージョンだけです。進める作業はありません。次のバージョンは「次のバージョンを準備…」から追加します。"
        } else if let build_held {
            lines.append(build_held)
        } else if let setup {
            lines.append("先に用意するもの: \(setup.title)")
            setupLeads = true
        } else {
            // 残った作業はアプリ全体（全部のバージョン）の一覧なので、その先頭を「次は」と言わない。
            // 見ているバージョンの次の一手は画面の題名が示す。残りは下の件数の行で伝える。
            lines.append("自動でできるところまで進めました。")
        }
        lines += reasons.dropFirst().map { "・" + $0 }
        // ストアへの書き込みの結果は、残りの作業より前に、版ごとに出す。見ている版だけなら名前を省く。
        // 見出しは「書いた」と言い切らない。配信エンジンの文は「書いていません」「送った可能性があります」
        // 「書いたかどうか分かりません」のこともある。
        let written = (releases ?? []).filter { !($0.store_written ?? []).isEmpty }
        for row in written {
            let prefix = written.count == 1 && row.id == viewing ? "" : name(row.id) + "　"
            lines.append(prefix + "ストアへの書き込み: " + (row.store_written ?? []).joined())
        }
        // ビルドの前に本人が用意するもの（サインイン・証明書）は、何なのかと手順まで出す。
        for (index, item) in (left?["person"] ?? []).filter({ $0.code == "mac_setup" }).enumerated() {
            if !(setupLeads && index == 0) { lines.append("先に用意するもの: \(item.title)") }
            lines += [item.why, item.do.map { "手順: " + $0 }].compactMap { $0 }
        }
        if let build_held, !reasons.isEmpty { lines.append(build_held) }
        for (side, label) in [("person", "あなたの作業"), ("agent", "AIアシスタントの作業"), ("store", "ストアの処理待ち")] {
            let titles = (left?[side] ?? []).filter { $0.optional != true }.map(\.title)
            guard !titles.isEmpty else { continue }
            var known = Set<String>()
            let names = titles.filter { known.insert($0).inserted }
            lines.append("\(label) \(titles.count)件: " + names.prefix(5).joined(separator: "、") + (names.count > 5 ? "ほか" : ""))
        }
        if let unanswered, !unanswered.isEmpty {
            lines.append("まだ答えていない質問 \(unanswered.count)件: 「詳細と操作」の「共通の回答・申告を編集…」から答えます（シンプル表示では、先に「詳細」を押します）。")
        }
        if !published.isEmpty {
            lines.append("公開を確認済みのバージョン \(published.count)件は、対象から外しました。")
        }
        return lines.joined(separator: "\n")
    }
}

/// 自動で進める操作。ストアに書き込むほうは、押した後に範囲を示して確かめる。
struct HandsFreeRun: Identifiable, Equatable, Sendable {
    let app: String
    let name: String
    let toStore: Bool
    var targets: [String] = []

    var only: String?
    var id: String { app }
    var arguments: [String] {
        var result = ["go", app]
        if toStore { result += ["--to-store", "--draft-only"] }
        result += targets.flatMap { ["--expected-release", $0] }
        if let only { result += ["--only-release", only] }
        return result
    }
    var title: String { toStore ? "\(name)を、ストアの下書きまで進めますか？" : "\(name)の点検とビルドを進めますか？" }

    static let message = "点検とビルドの後、ストアへビルドをアップロードし、下書きを保存します。保存済みの承認があっても、審査への提出・公開はしません。"

    var scope: String {
        let rows = targets.filter { only == nil || $0 == only }.map(GoReport.scope)
        return "対象は\(rows.count)件です。ほかのバージョンは含みません。\n" + rows.joined(separator: "\n")
    }

    static func app(of release: String) -> String { String(release.split(separator: "/").first ?? "") }

    /// 公開を確認済みのバージョンか。本番のトラックで、本番の発射台が「打ち上げ成功」（`launched`）のとき
    /// （配信エンジンの判定と同じキー。シンプル表示の「打ち上げ成功」とも同じ読み）。公開の記録があれば、ストアで
    /// 次のバージョンに置き換わって工程の先頭が完了でなくなった後も、公開済みのまま。読めないものは、公開済みとして扱わない。
    static func isPublished(track: String?, productionFlight: String?) -> Bool {
        track == "production" && productionFlight == "launched"
    }

    /// 自動で進める対象。同じアプリのバージョンから、公開を確認済みのものを外す。終わった版を、今のソースで点検し直さない。
    static func targets(app: String, releases: [(id: String, published: Bool)]) -> [String] {
        releases.filter { HandsFreeRun.app(of: $0.id) == app && !$0.published }.map(\.id).sorted()
    }
}

/// ストアに保存する操作（下書き・ビルドのアップロード・審査の下書き）の前に、1回だけ出す確認。
/// アプリ名・バージョン・送り先と、押すと何が起きるかを示す。審査への提出は含まない。
struct StoreSaveConfirmation: Identifiable, Equatable, Sendable {
    /// 確認した後に実行するコマンド。
    let arguments: [String]
    let app: String
    let version: String
    let build: String
    let platform: String
    /// 一覧に出す配信先の名前（「iPhone・iPad」「Google Play · 本番」など）。
    let platformTitle: String

    var id: String { arguments.joined(separator: " ") }

    var action: String { arguments.first ?? "" }

    /// 確認を挟む操作か。ストアに書き込み、審査には提出しない3つ。
    static func needed(_ arguments: [String]) -> Bool {
        ["draft", "upload-build", "review-draft"].contains(arguments.first ?? "")
    }

    private var android: Bool { platform == "android" }

    var destination: String { android ? "Google Play（Play Console）" : "App Store Connect" }

    var title: String {
        switch action {
        case "upload-build": "ビルドをストアにアップロードしますか？"
        case "review-draft": "審査の下書きを、ストアに用意しますか？"
        default: android ? "Google Playに送る内容をまとめますか？" : "紹介文と画像の下書きを、ストアに保存しますか？"
        }
    }

    var confirmLabel: String {
        switch action {
        case "upload-build": "アップロードする"
        case "review-draft": "下書きを用意"
        default: android ? "内容をまとめる" : "下書きを保存"
        }
    }

    var message: String {
        let what: String
        switch action {
        case "upload-build":
            what = "このビルドをストアへ送ります。一度送ったビルド番号は、使い直せません。"
        case "review-draft":
            what = "このバージョンを、審査用の下書きに入れます。"
        default:
            what = android
                ? "紹介文・画像・ビルドをまとめて、Playの検証にかけます。確定はしないので、ストアの内容は変わりません。"
                : "紹介文・画像と、審査に要る項目を、ストアの下書きに保存します。ストアにある下書きは、この内容に置き換わります。"
        }
        return "\(app) \(version)（ビルド \(build)）· \(platformTitle)\n送り先: \(destination)\n\(what)審査には提出しません。"
    }
}

/// ストアの処理や審査を待っている間の、自動の読み取り。
enum StoreWatch {
    /// 読み取りの間隔。
    static let seconds: TimeInterval = 30 * 60

    struct Reading: Codable {
        var success: Date?
        var failure: Date?
        var changed: Date?
        var signature: String?

        mutating func record(_ value: String?, previous: String, at time: Date) -> Bool {
            guard let value else { failure = time; return false }
            let different = value != (signature ?? previous)
            if different { changed = time }
            signature = value
            success = time
            failure = nil
            return different
        }
    }

    static func body(_ id: String) -> String {
        let parts = id.split(separator: "/")
        guard parts.count == 5 else { return "アプリ内で対象を確認してください。" }
        return "\(parts[0])　\(parts[1])・\(parts[4])　\(parts[2])（ビルド \(parts[3])）"
    }

    /// 状態が変わったときの通知の文。変わっていなければ nil。
    static func notice(app: String, version: String, before: String?, after: String?) -> String? {
        guard let after, let before, before != after else { return nil }
        return "\(app) \(version): \(after)"
    }
}

/// 掲載画像を作る4つの手順: 撮影 → 加工 → 目視 → 取り込み（docs/SCREENSHOT-COMPOSE.md）。
/// 版・言語・端末の履歴と素材パックの検査は別に表示する。
enum ScreenshotRoute {
    struct Event: Identifiable, Decodable, Sendable {
        let event, slot, locale, number, stage, path, at, sha256: String
        let backup: String?
        var id: String { event }
        var title: String {
            let name = ScreenshotRoute.steps.first { $0.key == stage }?.title ?? stage
            return "\(slot)・\(locale)・\(number)　\(name)　\(at.prefix(16)) UTC"
        }
    }

    struct Step: Identifiable, Equatable, Sendable {
        let key: String
        let title: String
        /// その手順をするのは誰か（`Journey.ownerLabel` と同じ値）。
        let owner: String
        let detail: String
        var id: String { key }
    }

    static let steps = [
        Step(key: "shoot", title: "撮影", owner: "ai",
             detail: "起動中のシミュレータやエミュレータの画面を、1枚ずつPNGで撮ります。原本を記録すると画像の隣に .bak も残します。"),
        Step(key: "compose", title: "加工", owner: "ai",
             detail: "あなたが書いたキャプションとテンプレートで、背景・枠・文字を付けます。新しい空のフォルダに書き出し、撮った画像は変えません。"
                 + "写り込んだメールアドレス・電話番号・仮の文言らしい文字は、位置だけを警告します。"),
        Step(key: "look", title: "目視", owner: "owner",
             detail: "書き出したフォルダの contact-sheet.html で、全部の画像と警告を見て確かめます。電話・タブレットと言語別に、小さくても読めること、1枚目から実際の主要な内容が見えることを確認してください。"),
        Step(key: "import", title: "取り込み", owner: "ai",
             detail: "計画を表示してから、見たあとで --reviewed <値> を付けて素材パックに入れます。古くなった画像は --replace-stale で差し替え、元の画像は .bak として残します。"),
    ]

    /// 照合の状態を、手順の前置きの1文にする。
    static func summary(checkState: String?) -> String {
        switch checkState {
        case "pending": "素材パックに、まだ掲載画像がありません。このバージョンの記録を確認してください。"
        case "stale": "加工した画像の元（撮影画像・キャプション・テンプレートなど）が、取り込んだあとで変わりました。加工からやり直し、差し替えます。"
        case "pass": "素材パックの掲載画像は、点検が済んでいます。"
        case "blocked": "素材パックの点検で止まっている点があります。点検の結果の指摘を直してから、必要な手順をやり直します。"
        default: "掲載画像は、この順に作ります。"
        }
    }

    /// 表示するコマンドの例。< > の部分は自分のフォルダやファイルに置き換える。
    static func command(_ key: String, releaseID: String, platform: String, stale: Bool) -> String {
        let id = releaseID.isEmpty ? "<ID>" : releaseID
        let plan = "python3 delivery/launchtower.py device-capture import \(id) --from <新しいフォルダ>" + (stale ? " --replace-stale" : "")
        switch key {
        case "shoot":
            let device = platform == "android" ? " --platform android" : ""
            return "python3 delivery/launchtower.py device-capture shot --device <端末ID> --out <撮影フォルダ>/<言語>\(device)\npython3 delivery/launchtower.py device-capture record \(id) --from <撮影フォルダ> --slot <端末枠>"
        case "compose":
            return "python3 delivery/launchtower.py screenshot-compose render \(id) --from <端末枠>=<撮影フォルダ> --template <テンプレート.json> --out <新しいフォルダ>\n\(plan) --record-only"
        case "look":
            return "open <新しいフォルダ>/contact-sheet.html\n\(plan) --record-only --reviewed <確認値>"
        case "import":
            let replace = stale ? " --replace-stale" : ""
            return "python3 delivery/launchtower.py device-capture import \(id) --from <新しいフォルダ>\(replace)"
        default:
            return ""
        }
    }
}

/// 保存した承認で審査に提出する・公開する前に、1回だけ出す確認。アプリ名・版・送信先を示す。
struct StoredApprovalConfirmation: Identifiable, Equatable, Sendable {
    let releaseID: String
    /// `submit` か `publish`。
    let action: String
    let app: String
    let version: String
    let build: String
    let platform: String
    /// 一覧に出す配信先の名前（「iPhone・iPad」「Google Play · 本番」など）。
    let platformTitle: String
    /// 保存した承認を使わずに、取り消す。ストアには何も送らない。
    var withdraw = false

    var id: String { "\(releaseID)#\(action)" + (withdraw ? "#withdraw" : "") }

    /// 確認した後に実行するコマンド。
    var arguments: [String] { [action, releaseID, withdraw ? "--withdraw-approval" : "--use-approval"] }

    /// 取り消す操作の名前（メニューと、承認を保存した後の文で同じ言葉にする）。
    static func withdrawLabel(_ action: String) -> String {
        action == "publish" ? "保存した公開の承認を取り消す…" : "保存した審査への提出の承認を取り消す…"
    }

    var isSubmission: Bool { action == "submit" }

    var store: String { platform == "android" ? "Google Play" : "App Store" }

    var destination: String {
        if isSubmission {
            return platform == "android" ? "Google Playの審査（Play Console）" : "App Storeの審査（App Store Connect）"
        }
        return "\(store)での本番公開（ストアの利用者に公開されます）"
    }

    var title: String {
        if withdraw { return isSubmission ? "保存した審査への提出の承認を取り消しますか？" : "保存した公開の承認を取り消しますか？" }
        return isSubmission ? "保存した承認で審査に提出しますか？" : "保存した承認で公開しますか？"
    }

    var confirmLabel: String { withdraw ? "承認を取り消す" : (isSubmission ? "審査に提出" : "公開する") }

    var message: String {
        if withdraw {
            return "\(app) \(version)（ビルド \(build)）· \(platformTitle)\n"
                + "押すと、このバージョンの保存した承認を取り消します。ストアには何も送りません。すでに送った操作は取り消されません。\n"
                + "もう一度進めるときは、確認票を読んで承認し直します。"
        }
        return "\(app) \(version)（ビルド \(build)）· \(platformTitle)\n送信先: \(destination)\n押すと、保存した承認を使ってすぐにストアへ送ります。"
    }
}

/// 開始ガイドで送る回答。
enum StartGuideAnswers {
    /// ソースから見つかるのは申告の一部。訂正時の保存済みの値とは区別する。
    static func suggestion(key: String, value: String?, correcting: Bool) -> String? {
        guard !correcting, key == "data_types" || key == "regulated",
              let value, !value.isEmpty else { return nil }
        return value
    }

    /// 未操作の質問では、部分的な候補を除く既定値だけを使う。
    /// 本人が「未記入」を選んだ問い（空文字）は送らない。既定値でも埋めない。
    static func encode(_ answers: [String: String], defaults: [(key: String, value: String?)]) -> [String: String] {
        var given = answers.filter { !$0.value.isEmpty }
        for item in defaults where answers[item.key] == nil {
            guard suggestion(key: item.key, value: item.value, correcting: false) == nil else { continue }
            if let value = item.value, !value.isEmpty { given[item.key] = value }
        }
        return given
    }

    /// Bundle IDと同じにしてあるSKUは、Bundle IDを変えたら一緒に変える。`bundle` は、この画面で変える前のBundle ID。
    static func answering(_ key: String, _ value: String, in answers: [String: String], bundle: String?) -> [String: String] {
        var result = answers
        if key == "bundle", let sku = answers["sku"], !sku.isEmpty, sku == answers["bundle"] ?? bundle { result["sku"] = value }
        result[key] = value
        return result
    }

    /// SKUを「Bundle IDと同じ」に戻したら、本人が決めた値として送らない。送ると、登録済みのSKUまで置き換わる。
    static func followingAgain(_ answers: [String: String], follows: Bool, bundle: String?) -> [String: String] {
        guard follows, let sku = answers["sku"], sku == answers["bundle"] ?? bundle else { return answers }
        return answers.filter { $0.key != "sku" }
    }

    /// 命名規則から入れた値と、入れる前の値。作り直す前と規則を変える前に、必ずここへ戻す。
    struct Named: Equatable {
        let before, made: [String: String]
    }

    static func naming(_ given: [String: String], in answers: [String: String], bundle: String?) -> (answers: [String: String], named: Named) {
        var result = answers
        for (key, value) in given { result = answering(key, value, in: result, bundle: bundle) }
        let changed = result.keys.filter { result[$0] != answers[$0] }
        return (result, Named(before: answers.filter { changed.contains($0.key) }, made: result.filter { changed.contains($0.key) }))
    }

    /// 入れた後に本人が別の値へ変えた項目は、そのまま残す。
    static func undoing(_ named: Named, in answers: [String: String]) -> [String: String] {
        var result = answers
        for (key, value) in named.made where result[key] == value { result[key] = named.before[key] }
        return result
    }

    /// 推奨値の採用では、空欄を送っても推奨値が採られる。空欄にした行のキーを返す（採用の前に埋めてもらう）。
    static func blanked(_ answers: [String: String], keys: [String]) -> [String] {
        keys.filter { answers[$0] == "" }
    }
}

/// 同時に進める作業の分け方。
enum WorkLane {
    /// アプリを問わない操作（設定ファイルの読み込み、全体の再点検）。
    static let shared = ""
    /// 一覧の読み込み。読むだけなので、ほかの作業を止めない。
    static let list = "#list"

    /// その操作がどのアプリのものか。同じアプリの操作は1件ずつ、違うアプリの操作は同時に進める。
    static func key(_ arguments: [String]) -> String {
        guard let command = arguments.first else { return shared }
        if command == "list" { return list }
        if let named = arguments.firstIndex(of: "--app"), arguments.indices.contains(named + 1) { return arguments[named + 1] }
        guard arguments.count > 1 else { return shared }
        if command == "go" || command == "solo" { return HandsFreeRun.app(of: arguments[1]) }
        // 「/」で始まるのはファイルの場所（設定ファイルの読み込み）で、バージョンの名指しではない。
        guard arguments[1].contains("/"), !arguments[1].hasPrefix("/") else { return shared }
        return HandsFreeRun.app(of: arguments[1])
    }

    /// 始めてよいか。同じアプリの作業中と、すべてのアプリを点検し直している間は始めない。
    static func canStart(_ key: String, working: Set<String>, everyApp: Bool) -> Bool {
        !working.contains(key) && (key == list || !everyApp)
    }
}

/// 実行中に来た一覧の読み直しを捨てず、終わった後に1回だけ行うための予約。
struct ListReloadQueue: Equatable, Sendable {
    private(set) var queued = false

    /// 実行中なら予約して false を返す。そうでなければ、今すぐ読んでよいので true を返す。
    mutating func request(whileBusy busy: Bool) -> Bool {
        guard busy else { return true }
        queued = true
        return false
    }

    /// 予約があれば取り出す。何度要求されても、読み直しは1回にまとめる。
    mutating func take() -> Bool {
        defer { queued = false }
        return queued
    }
}

/// 配信の記録（SQLite）が最後に一覧を読んだ後で変わったかを見分ける目印。
/// CLI など画面の外からの記録は、アプリに戻ったときにこれが変わっていれば読み直す。
struct WorkspaceDatabaseStamp: Equatable, Sendable {
    let parts: [String]

    /// 本体と WAL の更新時刻と大きさ。CLI は書き込んで閉じると WAL を本体へ戻して消すので、見出しの変更回数は
    /// 当てにならない（WAL 方式では増えない）。更新時刻（自分の記録ファイルの時刻＝PrivacyInfo の C617.1）で拾う。
    /// 読めないファイルは「無い」として扱う（作られたら変化として拾う）。
    static func read(workspace: URL) -> WorkspaceDatabaseStamp {
        let names = ["delivery.sqlite3", "delivery.sqlite3-wal"]
        return WorkspaceDatabaseStamp(parts: names.map { name in
            let path = workspace.appendingPathComponent(name).path
            guard let attributes = try? FileManager.default.attributesOfItem(atPath: path) else { return name + ":-" }
            let modified = (attributes[.modificationDate] as? Date)?.timeIntervalSinceReferenceDate ?? 0
            let size = (attributes[.size] as? NSNumber)?.int64Value ?? -1
            return "\(name):\(modified):\(size)"
        })
    }

    /// 一覧を読んだ時点の目印がない（まだ読めていない）ときは、読み直しを決めない。
    static func needsReload(listed: WorkspaceDatabaseStamp?, now: WorkspaceDatabaseStamp) -> Bool {
        guard let listed else { return false }
        return listed != now
    }
}

/// 一覧を読めたかどうか。読めていない一覧を「まだ何もない」と取り違えないために、画面はこれで出し分ける。
struct ListLoadState: Equatable, Sendable {
    /// 読み込みの結果（成否を問わない）が一度でも出たか。
    private(set) var attempted = false
    /// 直近の読み込みが失敗した理由。読めていれば nil。
    private(set) var failure: String?
    /// 操作が終わった後の読み直しで失敗したか。操作が済んだことを、知らせの欄で言うために持つ。
    private(set) var afterWork = false

    /// 案件を開いていないときに、中央へ出すもの。
    enum Placeholder: Equatable, Sendable {
        case loading
        case unavailable(String)
        case empty
        case choose
    }

    mutating func succeeded() {
        attempted = true
        failure = nil
        afterWork = false
    }

    /// 裏の読み直しが続けて失敗しても、操作が済んだことの知らせは、読み直せるまで残す。
    mutating func failed(_ reason: String, afterWork: Bool = false) {
        attempted = true
        failure = reason
        if afterWork { self.afterWork = true }
    }

    /// 前に読んだ一覧を出したまま、読み直せなかったときの知らせ。上の知らせの欄だけに出し、操作の結果の文には重ねない。
    var staleNotice: String? {
        failure.map { reason in
            (afterWork ? "操作は終わりましたが、一覧を読み直せませんでした。" : "一覧を読み直せませんでした。")
                + "表示しているのは、前に読み込んだ一覧です。\n" + reason
        }
    }

    /// 前に読めた案件は、失敗しても残して選んでもらう。案件が手元にないまま失敗したときは、空とは言わない。
    func placeholder(hasReleases: Bool, hasProjects: Bool) -> Placeholder {
        if !hasReleases, let failure { return .unavailable(failure) }
        if !attempted { return .loading }
        return hasReleases || hasProjects ? .choose : .empty
    }
}
