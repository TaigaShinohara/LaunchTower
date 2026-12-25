import Foundation

/// 配信画面の言葉と小さな決まりごと。画面（SwiftUI）から切り離し、`build.sh --test` の確認で確かめる。
enum DeliveryCommandText {
    /// ストア操作の履歴に出す名前。配信エンジンの内部の操作名を、そのまま画面に出さない。
    static func operationTitle(_ action: String) -> String {
        if action.hasPrefix("resume-") { return "自動でできる作業" }
        return [
            "store-status": "ストアの状況取得", "submit": "審査に提出", "publish": "本番公開",
            "upload-build": "ビルドのアップロード", "play-edit": "Google Playのテスト配信の編集", "build": "ビルド",
            "authorization-submit": "審査に提出するための承認", "authorization-publish": "本番公開の承認",
            "listing-draft": "紹介文と画像の下書き", "review-draft": "審査の下書き",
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

    /// 履歴の状態の言葉。
    static func operationStatus(_ state: String) -> String {
        [
            "running": "実行中", "unknown": "結果未確定", "unconfirmed": "結果未確定",
            "requested": "依頼済み", "received": "ストアで受け付けを確認",
            "verified": "保存内容を確認済み", "rejected": "拒否", "validated": "内容をチェック済み", "failed": "失敗",
            "approved": "承認を保存済み", "opening": "編集を開始中", "open": "編集中",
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
        var reasons: [String] {
            (stops ?? []) + (progress ?? []).filter { $0.outcome == "unconfirmed" }.compactMap(\.message)
        }
    }

    struct Progress: Decodable, Sendable {
        let outcome: String?
        let message: String?
        let log: String?
    }

    struct Unanswered: Decodable, Sendable {
        let title: String
    }

    let releases: [Release]?
    let left: [String: [Item]]?
    let unanswered: [Unanswered]?
    let build_held: String?

    var log: String? { releases?.flatMap { $0.progress ?? [] }.compactMap(\.log).first }

    /// バージョンのID（`アプリ/配信先/バージョン/ビルド/トラック`）を、画面に出す形にする。読めないIDはそのまま返す。
    static func scope(_ id: String) -> String {
        let parts = id.split(separator: "/").map(String.init)
        guard parts.count == 5 else { return id }
        return "\(parts[1])　\(parts[2])（ビルド \(parts[3])）・\(parts[4])"
    }

    var summary: String { summary() }

    /// 画面に出す文。CLIのコマンド名も、内部のIDも出さない。
    /// 1行目は次の一手にする（シンプル表示は1行目だけを添える）。順は、この実行で止まった作業、ビルドの前に要るもの、
    /// 残った作業の先頭（あなたの作業が先）。何もなければ「自動でできるところまで進めました。」。
    /// - Parameters:
    ///   - viewing: 見ているバージョンのID。止まったのが同じバージョンなら、名前を省く。
    ///   - name: バージョンのIDを、アプリ名・配信先・バージョンの言葉にする。
    func summary(viewing: String? = nil, name: (String) -> String = GoReport.scope) -> String {
        var lines: [String] = []
        let stopped = (releases ?? []).flatMap { $0.progress ?? [] }.filter { $0.outcome == "unconfirmed" }.compactMap(\.message)
        var seen = Set<String>()
        let reasons = stopped.filter { seen.insert($0).inserted }
        let setup = (left?["person"] ?? []).first { $0.code == "mac_setup" }
        var setupLeads = false
        if let reason = reasons.first {
            let owner = releases?.first { ($0.progress ?? []).contains { $0.outcome == "unconfirmed" && $0.message == reason } }?.id
            let prefix = owner.flatMap { $0 == viewing ? nil : name($0) + "　" } ?? ""
            lines.append(prefix + "止まった作業　" + reason)
        } else if let build_held {
            lines.append(build_held)
        } else if let setup {
            lines.append("先に用意するもの: \(setup.title)")
            setupLeads = true
        } else if let next = (left?["person"] ?? []).first(where: { $0.optional != true }) {
            lines.append("次は あなた: \(next.title)")
        } else if let next = (left?["agent"] ?? []).first(where: { $0.optional != true }) {
            lines.append("次は AIエージェント: \(next.title)")
        } else {
            lines.append("自動でできるところまで進めました。")
        }
        lines += reasons.dropFirst().map { "・" + $0 }
        // ビルドの前に本人が用意するもの（サインイン・証明書）は、何なのかと手順まで出す。
        for (index, item) in (left?["person"] ?? []).filter({ $0.code == "mac_setup" }).enumerated() {
            if !(setupLeads && index == 0) { lines.append("先に用意するもの: \(item.title)") }
            lines += [item.why, item.do.map { "手順: " + $0 }].compactMap { $0 }
        }
        if let build_held, !reasons.isEmpty { lines.append(build_held) }
        for (side, label) in [("person", "あなたの作業"), ("agent", "AIエージェントの作業"), ("store", "ストアの処理待ち")] {
            let titles = (left?[side] ?? []).filter { $0.optional != true }.map(\.title)
            guard !titles.isEmpty else { continue }
            var known = Set<String>()
            let names = titles.filter { known.insert($0).inserted }
            lines.append("\(label) \(titles.count)件: " + names.prefix(5).joined(separator: "、") + (names.count > 5 ? "ほか" : ""))
        }
        if let unanswered, !unanswered.isEmpty {
            lines.append("まだ答えていない質問 \(unanswered.count)件: 「詳細と操作」の「あとで答える質問に答える…」から答えます。")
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
        return "対象は\(rows.count)件です。ほかの版は含みません。\n" + rows.joined(separator: "\n")
    }

    static func app(of release: String) -> String { String(release.split(separator: "/").first ?? "") }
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
        case "pending": "素材パックに、まだ掲載画像がありません。この版の記録を確認してください。"
        case "stale": "加工した画像の元（撮影画像・キャプション・テンプレートなど）が、取り込んだあとで変わりました。加工からやり直し、差し替えます。"
        case "pass": "素材パックの掲載画像は、点検が済んでいます。"
        case "blocked": "素材パックの点検で止まっている点があります。チェック結果の指摘を直してから、必要な手順をやり直します。"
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

    var id: String { "\(releaseID)#\(action)" }

    /// 確認した後に実行するコマンド。
    var arguments: [String] { [action, releaseID, "--use-approval"] }

    var isSubmission: Bool { action == "submit" }

    var store: String { platform == "android" ? "Google Play" : "App Store" }

    var destination: String {
        if isSubmission {
            return platform == "android" ? "Google Playの審査（Play Console）" : "App Storeの審査（App Store Connect）"
        }
        return "\(store)での本番公開（ストアの利用者に公開されます）"
    }

    var title: String { isSubmission ? "保存した承認で審査に提出しますか？" : "保存した承認で公開しますか？" }

    var confirmLabel: String { isSubmission ? "審査に提出" : "公開する" }

    var message: String {
        "\(app) \(version)（ビルド \(build)）· \(platformTitle)\n送信先: \(destination)\n押すと、保存した承認を使ってすぐにストアへ送ります。"
    }
}

/// 開始ガイドで送る回答。
enum StartGuideAnswers {
    /// 触っていない問い（値がない）は、既定値があればそれで答える（`start --accept-defaults` と同じ）。
    /// 本人が「未記入」を選んだ問い（空文字）は送らない。既定値でも埋めない。
    static func encode(_ answers: [String: String], defaults: [(key: String, value: String?)]) -> [String: String] {
        var given = answers.filter { !$0.value.isEmpty }
        for item in defaults where answers[item.key] == nil {
            if let value = item.value, !value.isEmpty { given[item.key] = value }
        }
        return given
    }

    /// 推奨値の採用では、空欄を送っても推奨値が採られる。空欄にした行のキーを返す（採用の前に埋めてもらう）。
    static func blanked(_ answers: [String: String], keys: [String]) -> [String] {
        keys.filter { answers[$0] == "" }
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
    }

    mutating func failed(_ reason: String) {
        attempted = true
        failure = reason
    }

    /// 前に読めた案件は、失敗しても残して選んでもらう。案件が手元にないまま失敗したときは、空とは言わない。
    func placeholder(hasReleases: Bool, hasProjects: Bool) -> Placeholder {
        if !hasReleases, let failure { return .unavailable(failure) }
        if !attempted { return .loading }
        return hasReleases || hasProjects ? .choose : .empty
    }
}
