import Foundation

/// シンプル表示に何を出すかの判定。画面（SwiftUI）から切り離し、`build.sh --test` の確認で確かめる。
/// 次に何をするか・誰の番かは配信エンジンの `journey.next` が決める。ここは見せ方だけを決め、操作は増やさない。
enum SimpleStatus {
    /// 画面の4つの状態。
    enum Kind: Equatable, Sendable {
        /// 自動の作業が動いている。輪が回る。
        case working
        /// ストアの処理や審査を待っている。
        case waiting
        /// 人の操作や判断が要る。
        case turn
        /// この工程は終わっている。
        case done
    }

    /// 次の一手のうち、表示に使う部分。題名は呼び出し側で画面の言葉にしてから渡す。
    struct Step: Equatable, Sendable {
        let title: String
        let state: String
        let category: String?
        let reason: String
        let resumeWhen: String
        var code: String = ""
        /// 以前のエンジンで category がない場合も、テスターの作業を見分ける。
        var owner: String?
        /// AIアシスタントに頼める作業なら、その中身。
        var ask: Ask?
        /// 選ぶだけで片づく工程なら、その質問。
        var question: Question?
        /// ストアの画面でする工程なら、いまの段階でまとめてできる作業の題名（この工程が先頭）。
        var atStore: [String] = []
    }

    /// その場で聞く質問（配信エンジンの `journey.next.question`）。何を聞くか・選択肢・言葉は配信エンジンが決める。
    struct Question: Decodable, Equatable, Sendable {
        struct Option: Decodable, Equatable, Identifiable, Sendable {
            let value: String
            let label: String

            var id: String { value }
        }

        /// 答えを保存する項目（`start --app <ID> --missing` の質問のキー）。
        let key: String
        let title: String?
        let detail: String?
        /// 空なら、この画面では聞かない（続きの質問、文字で答える質問）。質問のシートを開く。
        let options: [Option]

        /// この画面にボタンとして出せるか。
        var asksHere: Bool { title != nil && !options.isEmpty }
    }

    /// 動いている操作の、いまの部分（配信エンジンの途中の知らせ）。
    struct Stage: Equatable, Sendable {
        let name: String
        /// 対象のバージョン。全体に関わる知らせでは nil。
        let release: String?
    }

    /// AIアシスタントに頼める作業（配信エンジンの `journey.next.ask`）。どの作業が頼めるかは配信エンジンが決める。
    struct Ask: Decodable, Equatable, Sendable {
        /// AIアシスタントに貼る文面。紹介文を自分で書くと決めている人には付かない。
        let text: String?
        /// 自分でやるときに開くフォルダ。
        let folder: String?

        var isEmpty: Bool { text == nil && folder == nil }
    }

    /// 文面をコピーしただけでは外部への依頼にならない。依頼と受領は本人の記録、再点検は点検の結果で進める。
    enum Handed: String, Codable, Sendable {
        case copied, opened, arranged, received, checked, console

        var hasProgress: Bool { self == .arranged || self == .received || self == .checked }
    }

    /// The key is an opaque digest of one workspace, release, phase, step and input revision.
    struct Handoffs: Codable {
        struct Item: Codable {
            let key: String
            let via: Handed
        }
        private var items: [Item] = []

        init(_ data: Data) {
            items = (try? JSONDecoder().decode([Item].self, from: data)) ?? []
        }

        func state(_ key: String) -> Handed? {
            items.last { $0.key == key }?.via
        }

        /// 一覧では全行から同じ記録を引く。重複があっても単独の参照と同じく最後の記録を採用する。
        var byKey: [String: Handed] {
            Dictionary(items.map { ($0.key, $0.via) }, uniquingKeysWith: { _, last in last })
        }

        func saving(_ via: Handed, for key: String) -> Data {
            let valid = key.utf8.count == 64 && key.allSatisfy { $0.isHexDigit && $0.isASCII }
            var updated = items
            if valid {
                // 途中で依頼文や作業フォルダを見直しても、依頼・受領・点検の記録は戻さない。
                var recorded = via
                if (via == .copied || via == .opened), let previous = state(key), previous.hasProgress {
                    recorded = previous
                }
                updated.removeAll { $0.key == key }
                updated.append(Item(key: key, via: recorded))
            }
            return (try? JSONEncoder().encode(updated.suffix(512))) ?? Data()
        }
    }

    enum AskAction: String, Equatable, Sendable {
        case copy
        case arrange
        case open
        case receive
        case done
    }

    struct AskButton: Equatable, Identifiable, Sendable {
        let action: AskAction
        let label: String
        /// 主ボタンか。1つ目だけが主ボタン。
        let main: Bool

        var id: String { action.rawValue }
    }

    /// 頼める作業の言葉。
    struct AskWords: Equatable, Sendable {
        let title: String
        /// 終わったことを伝えるボタン。
        let done: String
        /// 自分でやるほうのボタン。
        let own: String
    }

    struct Display: Equatable, Sendable {
        let kind: Kind
        let title: String
        /// 題名の下の短い文（やること、待っているもの）。
        let detail: String?
        /// 止まっている理由。橙の印と一緒に出す。
        let attention: String?
        /// 直前の操作の結果など、下に小さく添える1文。
        let note: String?
        /// 同じアプリのほかの作業が動いていて、いまは操作できない。
        let locked: Bool
        /// AIアシスタントに頼む文面の1行目。コピーされるものを、枠に入れて見せる。
        var quote: String? = nil
        /// ストアでまとめてする作業。2つ以上あるときだけ並べる。
        var list: [String] = []
        /// テスターや外部への依頼を、ストアの自動確認とは分けて伝える。
        var turnLabel: String? = nil
        /// 公開の記録と、今の点検結果は別々に伝える。
        var publicationNote: String? = nil
    }

    /// 直前の操作の結果。
    struct Last: Equatable, Sendable {
        let message: String?
        let failed: Bool

        static let none = Last(message: nil, failed: false)
    }

    static let lockedNote = "このアプリの作業が終わると、操作できます。"
    static let askDetail = "AIアシスタントに頼めます。文面をコピーして、自分で渡します。"
    static let copiedNote = "依頼を送信したら、ここに記録できます。"
    static let copySuccess = "コピーしました。依頼先に貼り付けて送信してください。"
    static let openedNote = "作業が終わったら、このバージョンを再点検します。"
    static let storeOpenedNote = "この工程で管理画面を開いた記録があります。操作結果は未確認です。"
    /// ビルドの順番やメモリの空きを待っている間の説明。待つ理由は題名が言う。
    static let buildWaitDetail = "何もしなくて大丈夫です。空いたら自動で始めます（最大10分待ちます）。"
    static let auditWaitDetail = "何もしなくて大丈夫です。空いたら自動で始めます。"

    /// 順番や空きを待っている部分か。
    static func waits(_ stage: String?) -> Bool { ["audit_wait", "build_wait", "memory_wait"].contains(stage ?? "") }
    /// 公開を確認した後で、確認し直した項目が済んでいないとき。打ち上げ成功は変えず、下に添える。
    static let launchedOpenNote = "現在の点検には未確認の項目があります。「詳細」で確認できます。"

    /// - Parameters:
    ///   - release: 見ているバージョンのID（`アプリ/配信先/版/ビルド/トラック`）。
    ///   - busy: 配信エンジンの操作が動いているか。
    ///   - running: 動いている操作の引数。自動の読み取りや一覧の読み直しでは nil。
    ///   - launched: このバージョンの公開を確認済みか（発射台の `launched`）。
    ///   - handed: この工程の依頼・受領・再点検の記録。
    ///   - stage: 動いている操作の、いまの部分。
    ///   - store: ストアの画面でする工程で使う、管理画面の名前。開く先がないときは nil。
    ///   - storeOpened: その管理画面を、この段階で開いたか。
    static func display(release: String, busy: Bool, running: [String]?, askIntake: Bool, step: Step?, fallback: String?,
                        launched: Bool, phase: String?, last: Last, handed: Handed? = nil, stage: Stage? = nil,
                        store: String? = nil, storeOpened: Bool = false, copiedNow: Bool = false, openAfterLaunch: Bool = false) -> Display {
        if busy, concerns(running, release: release) {
            let waiting = stage.map { waits($0.name) &&
                ($0.release.map { app(of: $0) == app(of: release) } ?? true) } ?? false
            let minutes = running.flatMap { args in args.firstIndex(of: "--wait").flatMap { args.indices.contains($0 + 1) ? args[$0 + 1] : nil } }
            let detail = waiting && stage?.name == "audit_wait" ? auditWaitDetail : waiting ? minutes.map { buildWaitDetail.replacingOccurrences(of: "10分", with: $0 + "分") } ?? buildWaitDetail : nil
            return Display(kind: .working, title: workingTitle(running, stage: stage, release: release), detail: detail,
                           attention: nil, note: nil, locked: false)
        }
        // 作業中は、前の操作の結果を出さない。終わってから、失敗は理由として、それ以外は添え書きとして出す。
        let message = busy ? nil : last.message.flatMap(firstLine)
        let failure = last.failed ? message : nil
        let note = busy ? lockedNote : (last.failed ? nil : message)
        // 公開を確認した版は、後で確認が古くなっても「打ち上げ成功」のまま示す（下に出すのも打ち上げの図とボタン）。
        // 残りがあることは添え書きで伝える。最初の質問と作業中はこれより先に見る。
        if !askIntake, launched, phase == "production" {
            let open = openAfterLaunch || (step != nil && step?.state != "complete")
            return Display(kind: .done, title: "打ち上げ成功", detail: "公開を確認しました。", attention: failure,
                           note: note, locked: busy, publicationNote: open ? launchedOpenNote : nil)
        }
        if !askIntake, let step, step.state == "complete" {
            if step.code == "test_complete" {
                return Display(kind: .done, title: step.title, detail: step.reason, attention: failure, note: note, locked: busy)
            }
            return Display(kind: .done, title: phase == "production" ? "本番配信は完了しています" : "テスト配信は完了しています",
                           detail: nil, attention: failure, note: note, locked: busy)
        }
        if askIntake {
            return Display(kind: .turn, title: "最初の質問に答える", detail: "価格や地域など、あなたが決めることだけを聞きます。", attention: failure, note: note, locked: busy)
        }
        guard let step else {
            let title = fallback.flatMap(firstLine) ?? "状況を読み取れません"
            return Display(kind: .turn, title: title, detail: nil, attention: failure, note: note, locked: busy)
        }
        if let ask = step.ask, !ask.isEmpty {
            // 点検の出力の1行目は出さない。何が指摘されたかは、頼む文面と「詳細」にある。
            let quote = handed == nil ? ask.text.flatMap(firstLine) : nil
            let receipt = note ?? (copiedNow && handed?.hasProgress == true ? "文面をコピーしました。" : nil)
            // 直前の失敗やほかのアプリの作業中の知らせが出るときも、依頼の進み具合は題名と説明に残す。
            if handed == .arranged {
                return Display(kind: .turn, title: "成果を待っています", detail: "受け取ったら、ここに記録して再点検に進めます。",
                               attention: failure, note: receipt, locked: busy, quote: quote, turnLabel: "外部に依頼済み")
            }
            if handed == .received {
                return Display(kind: .turn, title: "受け取った成果を再点検する", detail: "このバージョンだけを点検します。ストアには何も送りません。",
                               attention: failure, note: receipt, locked: busy, quote: quote, turnLabel: "あなたの番")
            }
            if handed == .checked {
                let detail = step.state == "blocked" ? "再点検後も指摘が残っています。「詳細」で内容を確認できます。" : "このバージョンを再点検しました。"
                return Display(kind: .turn, title: askWords(step.code, title: step.title).title, detail: detail,
                               attention: failure, note: receipt, locked: busy, quote: quote)
            }
            let pressed: String? = switch handed {
            case .copied: copiedNow ? copySuccess : copiedNote
            case .opened: openedNote
            default: nil
            }
            return Display(kind: .turn, title: askWords(step.code, title: step.title).title,
                           detail: ask.text == nil || handed != nil ? nil : askDetail, attention: failure,
                           // 直前の操作の結果の文があれば、押した記録の添え書きより先に出す（ストアの作業と同じ順）。
                           note: note ?? pressed, locked: busy, quote: quote)
        }
        if let question = step.question, question.asksHere, let title = question.title {
            // 止まっている理由は出さない。質問そのものが、いま要ることを伝える。
            return Display(kind: .turn, title: title, detail: question.detail, attention: failure, note: note, locked: busy)
        }
        let blocked = step.state == "blocked" ? firstLine(step.reason) : nil
        if let store, !step.atStore.isEmpty {
            // 直前の結果の文があれば、それを先に出す。開いた直後は結果の文がないので、開いた記録の文になる。
            let opened = busy ? lockedNote : note ?? (storeOpened ? storeOpenedNote : nil)
            if step.atStore.count > 1 {
                return Display(kind: .turn, title: "\(store)でやること", detail: nil, attention: failure ?? blocked,
                               note: opened, locked: busy, list: step.atStore)
            }
            return Display(kind: .turn, title: step.title, detail: firstLine(step.resumeWhen), attention: failure ?? blocked,
                           note: opened, locked: busy)
        }
        let detail = firstLine(step.resumeWhen)
        if ["mac_setup", "authentication", "build_inputs", "build_failed"].contains(step.code) {
            return Display(kind: .turn, title: step.title, detail: detail, attention: failure ?? firstLine(step.reason),
                           note: note ?? "あなたの確認が必要です。確認した後で、もう一度実行してください。", locked: busy)
        }
        if step.category == "store_wait" {
            return Display(kind: .waiting, title: step.title, detail: detail, attention: failure, note: note, locked: busy)
        }
        if step.category == "device_wait" || step.owner == "tester" {
            // 実機で確かめる操作名は reason にある。失敗の表示で隠れる場合も説明に残す。
            let operation = step.code == "qa" && (blocked == nil || failure != nil) ? firstLine(step.reason) : nil
            let instructions = [operation, detail].compactMap { $0 }
            return Display(kind: .turn, title: step.title, detail: instructions.isEmpty ? nil : instructions.joined(separator: "\n"),
                           attention: failure ?? blocked, note: note, locked: busy, turnLabel: "テスターの番")
        }
        return Display(kind: .turn, title: step.title, detail: detail, attention: failure ?? blocked, note: note, locked: busy,
                       turnLabel: step.code == "publication" && step.state == "ready" ? "公開の確認が残り" : nil)
    }

    /// 「ストアの状態を確認」などの結果を、失敗として（橙の理由で）出すか。応答にエラーがなくても、
    /// この Mac で止まった理由があるとき、確かめられなかった項目があるときは、済んだように見せない。
    static func resumeFailed(localIssue: String?, outcomes: [String?]) -> Bool {
        localIssue != nil || outcomes.contains("unconfirmed")
    }

    /// 端末名まで一致する今回の読み取りだけで判定する。以前の成功を流用しない。
    static func deviceProblem(requested: String, returned: String?, outcome: String?, detail: String?) -> String? {
        guard !requested.isEmpty, returned == requested else { return "この端末の確認結果を読み取れませんでした。端末名を確認して再試行してください。" }
        switch outcome {
        case "matches": return nil
        case "mismatch": return "記録したバージョンまたはビルドが対象と異なります。端末とビルドを確認してください。"
        case "not_installed": return "対象のアプリが見つかりません。インストールしてから再試行してください。"
        case "unconfirmed": return firstLine(detail ?? "") ?? "端末への接続と読み取りの許可を確認して再試行してください。"
        default: return "今回の照合結果を確認できませんでした。端末の記録を確認してください。"
        }
    }

    /// ストア待ちの間の、自動の確認の言葉。既定はオフ。オンにするのは本人が押したときだけ。
    struct Watch: Equatable, Sendable {
        /// オフのときに出すボタン。オンなら nil。
        let start: String?
        /// いまの状態、または押すと何が起きるか。
        let detail: String
        /// オンのときに出す、やめるボタン。
        let stop: String?
        /// 読み取れなかったときの1文。
        let trouble: String?
    }

    /// 「ストアの状態を確認」で読めても次にすることが同じだったときの文。シンプル表示は1行目だけを添えるので、先頭に置く。
    static func caughtUp(_ summary: String?) -> String {
        ["ストアの状態を読みました。次にすることは変わりません。", summary].compactMap { $0 }.joined(separator: "\n")
    }

    static func notCaughtUp(_ reason: String) -> String {
        "ストアの状態は確認できませんでした。質問には答えられます。" + reason
    }

    /// - Parameters:
    ///   - next: 次に確認する時刻（予定。予測ではない）。
    ///   - failed: このバージョンの前回の自動の確認が、読み取れずに終わったか。
    ///   - issue: 自動の確認の全体が止まった理由。
    static func watch(enabled: Bool, running: Bool, next: String, failed: Bool, issue: String?) -> Watch {
        guard enabled else {
            return Watch(start: "変わったら知らせる", detail: "30分ごとにストアを見て、変わったら通知します。",
                         stop: nil, trouble: nil)
        }
        let trouble = issue.flatMap(firstLine) ?? (failed ? "前回の自動の確認では、ストアを読み取れませんでした。" : nil)
        return Watch(start: nil, detail: running ? "30分ごとに確かめています。いま確認中です。" : "30分ごとに確かめて、変わったら知らせます。次は \(next)。",
                     stop: "見張りをやめる", trouble: trouble)
    }

    /// 実機での確認の件数。配信エンジンの `testing.coverage` から読む。
    struct Coverage: Equatable, Sendable {
        let passed: Int
        let planned: Int
        /// 保留にした操作。
        let held: Int
        /// 保留を除いた、まだ合格していない操作。
        let open: Int

        /// ボタンの下の添え書き。残りも保留もなければ nil（全部合格なら出さない）。
        var note: String? {
            guard open > 0 || held > 0 else { return nil }
            return "実機での確認　合格 \(passed)/\(planned)" + (open > 0 ? "・残り \(open)" : "") + (held > 0 ? "・保留 \(held)" : "")
        }

        /// 一覧の行に足す短い形。
        var short: String { "実機 \(passed)/\(planned)" }
    }

    /// 計画がないとき、件数を読み取れないときは nil。数が付いていればそれを使い、なければ題名（「合格 a/b」）と
    /// 残りの行（保留は末尾に「（保留）」）から読む。
    static func coverage(title: String, remaining: [String], planned: Int? = nil, passed: Int? = nil,
                         held: Int? = nil, open: Int? = nil) -> Coverage? {
        let heldRows = remaining.filter { $0.hasSuffix("（保留）") }.count
        if let planned, let passed {
            guard planned > 0 else { return nil }
            return Coverage(passed: passed, planned: planned, held: held ?? heldRows, open: open ?? remaining.count - heldRows)
        }
        guard let mark = title.range(of: "合格 ") else { return nil }
        let numbers = title[mark.upperBound...].prefix { $0.isNumber || $0 == "/" }.split(separator: "/").compactMap { Int($0) }
        guard numbers.count == 2, numbers[1] > 0 else { return nil }
        return Coverage(passed: numbers[0], planned: numbers[1], held: held ?? heldRows, open: open ?? remaining.count - heldRows)
    }

    /// 画面に出す「やること」。公開の管理の設定変更はPlay Consoleで行い、ここには読み取った結果を記録する。
    static func plainTask(code: String, text: String) -> String {
        if let words = plainWords[code] { return words.detail }
        guard code == "managed_publishing" else { return withoutCommands(text) }
        let look = text.contains("オンにし") ? "Play Consoleの「公開の概要」で、公開の管理をオンにします。"
                                             : "Play Consoleの「公開の概要」で、公開の管理がオンかを確かめます。"
        return look + "見た結果と対象アプリの管理画面URLをここで記録します（24時間有効）。"
    }

    /// 工程の題名と、やることの1文。人がする工程では、なぜ人が要るかも言う。
    /// 配信エンジンの文はAIアシスタントやコマンドでも使うので変えず、画面の言葉はここに置く。
    private static let plainWords: [String: (title: String, detail: String)] = [
        "review": ("ストアの審査を待っています", "いま、することはありません。"),
        "review_feedback": ("審査で差し戻されました", "理由を読んで、直すことをここに残します。直したら、もう一度提出できます。"),
        "account": ("ストアの登録と契約を確かめる", "あなたのアカウントでしか見られません。見た結果だけを記録します。"),
        "account_setup": ("ストアの認証と契約を整える", "あなたの名義で行う手続きです。"),
        "declarations": ("申告がアプリと合っているか見る", "申告は、あなたの名前で出ます。見た結果を記録します。"),
        "store_declarations": ("答えていない申告に答える", "申告は、あなたの名前で出ます。"),
        "child_law_attestation": ("子ども向けの法令への準拠を確かめる", "あなたの名前で保証する項目です。読んで決めます。"),
        "checklist": ("提出前チェックリストを確かめる", "人が見て決める項目です。確かめた結果を記録します。"),
        "storefront": ("ストアに保存された内容を見比べる", "手元の内容と同じかを見て、結果を記録します。"),
        "device": ("提出するビルドを実機で動かす", "使い心地は、人にしか確かめられません。結果を記録します。"),
        "conditions": ("価格と配信する地域を決める", "あなたが決める項目です。"),
        "artifact": ("アプリをビルドする", "ストアに出せる形のファイルを、このMacで作ります。"),
    ]

    static func plainTitle(code: String, title: String) -> String { plainWords[code]?.title ?? title }

    /// 一覧の行に出す状況。審査の結果は、ストアと同じ言葉で言う。
    static func plainState(_ label: String) -> String { label == "NO-GO" ? "差し戻し" : label }

    /// 止まっている理由。差し戻しでは、公開されていないことを先に伝える。
    static func plainReason(code: String, text: String) -> String {
        code == "review_feedback" ? "このバージョンは、まだ公開されていません。" : withoutCommands(text)
    }

    /// 提出する内容の要約の結び。この画面ではまだ送らないことを、先に言う。続く文（自動公開など）は変えない。
    static func plainEffect(_ text: String) -> String {
        guard let end = text.firstIndex(of: "。"), text[..<end].contains("審査に提出する前に") else { return text }
        return "まだ何も送りません。確認票を読んでから、送るかどうかを決めます。" + text[text.index(after: end)...]
    }

    /// コマンドの書き方を含む文は、画面に出さない。残る文がなければ空にする。
    static func withoutCommands(_ text: String) -> String {
        guard text.range(of: commandPattern, options: .regularExpression) != nil else { return text }
        return text.split(separator: "\n", omittingEmptySubsequences: false).map { line in
            line.split(separator: "。").filter { $0.range(of: commandPattern, options: .regularExpression) == nil }
                .map { $0 + "。" }.joined()
        }.joined(separator: "\n")
    }

    private static let commandPattern = #"(^|[\s`（、])--[a-z]|\b(record|move|apple|store|approval|review|verify)-[a-z-]+ |\bresume [a-z0-9]"#

    /// 一覧・通知と同じ工程をシンプル表示で開く。手動の切り替えは詳細に戻ったときに復元する。
    static func phase(simple: Bool, selected: String?, defaultPhase: String?, available: [String], linked: String? = nil) -> String? {
        let manual = selected.flatMap { available.contains($0) ? $0 : nil }
        let current = defaultPhase.flatMap { available.contains($0) ? $0 : nil }
        if !simple, let linked, available.contains(linked) { return linked }
        if !simple, let manual { return manual }
        return current ?? manual ?? (available.count == 1 ? available.first : nil)
    }

    /// 公開前後の「詳細」では、本番の点検結果または現在の工程を示す。通常の詳細切り替えでは移動しない。
    static func publicationDetails(phase: String?, stage: String?, beforePublish: Int?, launched: Bool,
                                   openAfterLaunch: Bool) -> String? {
        guard phase == "production" else { return nil }
        if launched { return openAfterLaunch ? "section-checks" : "section-next" }
        if (beforePublish ?? 0) > 0 { return "section-checks" }
        return stage == "publish" || stage == "review" ? "section-next" : nil
    }

    /// 質問に答えて進めるバージョンの表示。直前の結果と、止まっている理由は残す。
    static func answering(_ display: Display) -> Display {
        Display(kind: .turn, title: "質問に答えて進めます", detail: nil, attention: display.attention, note: display.note, locked: display.locked,
                publicationNote: display.publicationNote)
    }

    /// 誰の番か。題名の上に、記号と一緒に出す。終わった画面では出さない。
    static func turnWord(_ display: Display) -> String? {
        switch display.kind {
        case .working: "自動で進めています"
        case .waiting: "ストアの番"
        case .turn: display.turnLabel ?? (display.quote == nil ? "あなたの番" : "あなたの番・AIに頼めます")
        case .done: nil
        }
    }

    /// いま閉じてよいか。事実だけを言う（作業は終了しても最後まで続き、見張りは終了すると止まる）。
    static func restNote(kind: Kind, watching: Bool) -> String? {
        switch kind {
        case .working: "閉じても、この作業は最後まで続きます。"
        case .waiting: watching ? "ウインドウを閉じても、見張りは続きます。終了した間の変化は、次に開いたときに確かめます。"
                                : "閉じて大丈夫です。次に開いても、ここから続けられます。"
        case .turn: "いつ閉じても、ここから続けられます。"
        case .done: nil
        }
    }

    /// 台帳の時刻（ISO 8601、UTC）を、このMacの暦の日付にする。読めなければ nil。生の文字は出さない。
    static func day(_ stamp: String, zone: TimeZone = .current) -> String? {
        let whole = stamp.replacingOccurrences(of: #"\.\d+"#, with: "", options: .regularExpression)
        guard let date = ISO8601DateFormatter().date(from: whole) else { return nil }
        let words = DateFormatter()
        words.locale = Locale(identifier: "ja_JP")
        words.timeZone = zone
        words.calendar = Calendar(identifier: .gregorian)
        words.dateFormat = "yyyy年M月d日"
        return words.string(from: date)
    }

    /// 一覧の行に出す、最後にストアを読めた記録。言葉は配信エンジン（`storestate.py` の `STATE_WORDS`）と揃える。
    /// 知らない状態と、日付を読めない記録は出さない（API の定数を画面に出さず、今の状態だと思わせない）。
    static func lastStore(state: String, observedAt: String, platform: String, test: Bool, source: String,
                          zone: TimeZone = .current) -> String? {
        let words = [
            "not_observed": "対象ビルドが見つからない", "PREPARE_FOR_SUBMISSION": "提出準備中", "READY_FOR_REVIEW": "審査に未送信",
            "WAITING_FOR_REVIEW": "審査待ち", "IN_REVIEW": "審査中", "PENDING_APPLE_RELEASE": "承認済み・Appleの公開待ち",
            "PROCESSING_FOR_DISTRIBUTION": "承認済み・配信の処理中", "PENDING_DEVELOPER_RELEASE": "承認済み・あなたの公開待ち",
            "READY_FOR_DISTRIBUTION": "配信中", "READY_FOR_SALE": "配信中", "REJECTED": "差し戻し", "METADATA_REJECTED": "差し戻し",
            "DEVELOPER_REJECTED": "取り下げ済み", "INVALID_BINARY": "ビルドが無効", "PROCESSING": "ビルドの処理中",
            "IN_EXPORT_COMPLIANCE_REVIEW": "輸出コンプライアンスの審査中", "MISSING_EXPORT_COMPLIANCE": "輸出コンプライアンスの回答待ち",
            "RELEASE_LIFECYCLE_STATE_DRAFT": "下書き", "RELEASE_LIFECYCLE_STATE_NOT_SENT_FOR_REVIEW": "審査に未送信",
            "RELEASE_LIFECYCLE_STATE_IN_REVIEW": "審査中", "RELEASE_LIFECYCLE_STATE_APPROVED_NOT_PUBLISHED": "承認済み・未公開",
            "RELEASE_LIFECYCLE_STATE_PUBLISHED": "公開中", "RELEASE_LIFECYCLE_STATE_NOT_APPROVED": "差し戻し",
        ]
        guard let word = words[state], let day = day(observedAt, zone: zone) else { return nil }
        let store = platform == "ios" && test ? "TestFlight" : storeName(platform: platform)
        // Play Console の画面から書き写した記録は、配信エンジンもトラックとの照合が済んでいないものとして扱う。
        let unmatched = platform == "android" && source == "console" ? "・トラック未照合" : ""
        return "前回の\(store)：\(word)（\(day)\(unmatched)）"
    }

    /// ストアの管理画面の名前。
    static func storeName(platform: String) -> String {
        platform == "android" ? "Play Console" : "App Store Connect"
    }

    /// ストアの画面でする工程のうち、済んだことをストアの読み取りで確かめるもの。開いた後は「外で済ませたので確認」を主ボタンにする。
    /// それ以外（見て記録する工程）は、今までと同じ記録のボタンを出す。
    static let confirmedByStore: Set<String> = [
        "registration", "store_connection", "distribution", "test_approval", "production_access", "store_build", "store_state",
        "play_review_save", "play_edit_reconcile",
    ]

    /// 配信エンジンの途中の知らせを、短い言葉にする。知らない名前は nil（操作の名前から決めた言葉のままにする）。
    static func stageTitle(_ name: String) -> String? {
        [
            "source": "点検中", "build_preflight": "点検中", "metadata": "紹介文を点検中",
            "release_checks": "ビルド環境を確認中", "update_diff": "公開後の変更を確認中", "build_wait": "別のビルドの終了待ち", "audit_wait": "ほかの点検の終了待ち", "memory_wait": "メモリの空き待ち", "build": "ビルド中", "qa": "テスト中", "registered_qa": "テスト中",
            "store": "ストアを確認中", "device": "端末を確認中", "publication": "公開を確認中",
            "upload_build": "ビルドをアップロード中", "local_draft": "下書きを準備中", "apple_draft": "下書きを保存中",
            "play_edit": "下書きを確認中", "review_draft": "審査の下書きを準備中", "approval": "承認を確認中",
        ][name]
    }

    /// 頼める作業の題名とボタンの言葉。知らない作業は、配信エンジンの題名のまま出す。
    static func askWords(_ code: String, title: String) -> AskWords {
        switch code {
        case "source": AskWords(title: "ソースコードの指摘を直す", done: "指摘を直した", own: "自分で直す")
        case "build_preflight": AskWords(title: "配布設定の指摘を直す", done: "指摘を直した", own: "自分で直す")
        case "metadata": AskWords(title: "紹介文を用意する", done: "紹介文ができた", own: "自分で書く")
        case "screenshots": AskWords(title: "掲載画像を用意する", done: "画像ができた", own: "自分で用意する")
        default: AskWords(title: title, done: "できた", own: "自分でやる")
        }
    }

    /// 頼める作業のボタン。最初は「頼む文面をコピー」と自分でやるほう。コピー直後は依頼を記録する操作を並べる。
    static func askButtons(_ ask: Ask, code: String, title: String, handed: Handed?, copiedNow: Bool = false) -> [AskButton] {
        let words = askWords(code, title: title)
        if !ask.isEmpty, handed?.hasProgress == true {
            let main = handed == .arranged ? AskButton(action: .receive, label: "成果を受け取った", main: true)
                                            : AskButton(action: .done, label: "このバージョンを再点検", main: true)
            return [main]
                + (ask.text == nil ? [] : [AskButton(action: .copy, label: "もう一度コピー", main: false)])
                + (ask.folder == nil ? [] : [AskButton(action: .open, label: "フォルダを開く", main: false)])
        }
        if handed == .copied, ask.text != nil {
            // 再開時やクリップボードの更新後は古い内容の貼り付けを促さず、ここからコピーし直せるようにする。
            let secondary = copiedNow ? AskButton(action: .done, label: "このバージョンを再点検", main: false)
                                      : AskButton(action: .copy, label: "もう一度コピー", main: false)
            return [AskButton(action: .arrange, label: "依頼済みと記録", main: true), secondary]
        }
        if handed == .opened, ask.folder != nil {
            return [AskButton(action: .done, label: words.done, main: true),
                    AskButton(action: .open, label: "もう一度開く", main: false)]
        }
        var buttons: [AskButton] = []
        if ask.text != nil { buttons.append(AskButton(action: .copy, label: "頼む文面をコピー", main: true)) }
        if ask.folder != nil {
            buttons.append(AskButton(action: .open, label: ask.text == nil ? "フォルダを開く" : words.own, main: buttons.isEmpty))
        }
        return buttons
    }

    /// 動いている操作を、短い言葉にする。配信エンジンのコマンド名は出さない。
    /// 途中の知らせがあれば、その部分の言葉にする。別のアプリのバージョンの知らせは使わない。
    static func workingTitle(_ arguments: [String]?, stage: Stage? = nil, release: String = "") -> String {
        if let stage, stage.release.map({ app(of: $0) == app(of: release) }) ?? true, let title = stageTitle(stage.name) {
            return title
        }
        guard let arguments, let command = arguments.first else { return "確認中" }
        switch command {
        case "go":
            return arguments.contains("--to-store") ? "ストアの下書きを準備中" : "点検とビルド中"
        case "submit", "publish":
            if arguments.contains("--approve") || arguments.contains("--use-approval") {
                return command == "submit" ? "審査に提出中" : "公開中"
            }
            if arguments.contains("--withdraw-approval") { return "承認を取り消し中" }
            return arguments.contains("--save-approval") ? "承認を保存中" : "内容を確認中"
        case "resume":
            if arguments.contains("--store") { return "ストアを確認中" }
            if arguments.contains(where: { $0.hasPrefix("--device") }) { return "端末を確認中" }
            return "作業中"
        case "preflight":
            return arguments.contains("--store") ? "ストアを確認中" : "確認中"
        default:
            return [
                "build": "ビルド中", "prepare": "点検中", "qa": "テスト中", "capture": "スクリーンショットを撮影中",
                "draft": "下書きを保存中", "review-draft": "審査の下書きを準備中", "upload-build": "ビルドをアップロード中",
                "store-status": "ストアを確認中", "verify-publication": "公開を確認中", "approval-packet": "内容を確認中",
                "list": "読み込み中", "register": "読み込み中", "release": "読み込み中", "import-qa": "読み込み中",
                "intake": "保存中", "attest": "保存中", "review-finding": "保存中", "record-readback": "保存中",
                "record-test": "保存中", "test-link": "保存中", "start": "保存中",
            ][command] ?? "作業中"
        }
    }

    /// 動いている操作が、見ているバージョンのものか。別のアプリの作業を、このアプリの作業として見せない。
    /// 対象を名指ししない操作（一覧の読み直し、全アプリの点検、待ちの自動の読み取り）は、どのアプリにも関わる。
    static func concerns(_ arguments: [String]?, release: String) -> Bool {
        guard let arguments, arguments.count > 1 else { return true }
        let target = arguments[1]
        if arguments[0] == "go" { return target == app(of: release) }
        // その場の質問の答えの保存は、そのアプリだけの操作。
        if arguments[0] == "start", let named = arguments.firstIndex(of: "--app"), named + 1 < arguments.count {
            return arguments[named + 1] == app(of: release)
        }
        // 「/」で始まるのはファイルの場所（設定ファイルの読み込み）で、バージョンの名指しではない。
        guard target.contains("/"), !target.hasPrefix("/") else { return true }
        return target == release
    }

    /// バージョンのID（`アプリ/配信先/版/ビルド/トラック`）の、アプリの部分。
    static func app(of release: String) -> String {
        release.split(separator: "/").first.map(String.init) ?? release
    }

    /// 空でない最初の行。長い結果や監査の出力から、1文だけを取り出す。
    static func firstLine(_ text: String) -> String? {
        text.split(whereSeparator: \.isNewline).lazy
            .map { $0.trimmingCharacters(in: .whitespaces) }
            .first { !$0.isEmpty }
    }
}

/// 実案件のIDや配信コマンドを持たない、練習専用の進捗。
enum DeliveryPractice: String, Sendable {
    /// 発射台の積み荷のうち、練習で確かめるのは画像だけ。
    static let partNames = ["payload": "掲載画像"]

    case check, decide, held, corrected, finished

    var entryTitle: String {
        switch self {
        case .check: "架空のアプリで試す"
        case .decide, .held, .corrected: "練習を再開する"
        case .finished: "練習の結果を見る"
        }
    }

    var primaryTitle: String {
        switch self {
        case .check: "画像を点検する"
        case .decide, .held: "メモ一覧の画像に差し替える"
        case .corrected: "色分けを確認した"
        case .finished: "自分のアプリを追加…"
        }
    }

    var canAddApp: Bool { self == .finished }
    var comparesImages: Bool { self == .decide || self == .held || self == .corrected }

    var display: SimpleStatus.Display {
        let title: String
        let detail: String
        switch self {
        case .check:
            title = "掲載画像を1枚、点検してみましょう"
            detail = "色メモの紹介文は「色でメモを整理」。点検の後、画像と紹介文が合うかは自分で確かめます。"
        case .decide:
            title = "1枚目を差し替えますか？"
            detail = "「色でメモを整理」が伝わるか、2枚を見比べてください。"
        case .held:
            title = "保留した画像の続きです"
            detail = "「色でメモを整理」が伝わるか、2枚を見比べてください。"
        case .corrected:
            title = "差し替えた画像を確認しましょう"
            detail = "新しい1枚目から、紹介文の「色でメモを整理」が伝わりますか？"
        case .finished:
            title = "掲載画像の練習が終わりました"
            detail = "色メモの1枚目を差し替えました。アカウントと実機の確認はまだ残っています。"
        }
        return SimpleStatus.Display(kind: self == .finished ? .done : .turn, title: title, detail: detail,
                                    attention: self == .decide || self == .held ? "点検結果　1枚目が白一色です。" : nil,
                                    note: nil, locked: false)
    }

    var next: DeliveryPractice {
        switch self {
        case .check: .decide
        case .decide, .held: .corrected
        case .corrected: .finished
        case .finished: .check
        }
    }
}
