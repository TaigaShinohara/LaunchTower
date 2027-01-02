import Foundation

/// 次のバージョンを、質問に答えるだけで進める画面の中身。配信エンジン（delivery/solo.py）の応答と、まだ保存していない答え。
struct SoloSheet: Decodable, Equatable, Sendable {
    struct Option: Decodable, Equatable, Identifiable, Sendable {
        let value: String
        let label: String
        var id: String { value }
    }

    struct Point: Decodable, Equatable, Identifiable, Sendable {
        let id: String
        let label: String
    }

    struct Previous: Decodable, Equatable, Sendable {
        let value: String?
        let label: String
        let note: String?

        var text: String {
            guard let note, !note.isEmpty else { return label }
            return "\(label)（\(note)）"
        }
    }

    struct Question: Decodable, Equatable, Identifiable, Sendable {
        let id: String
        let kind: String
        let title: String
        let ask: String
        let how: String
        let link: String
        let evidence: [String]
        let options: [Option]
        let points: [Point]
        let note_for: [String]
        let stamp: String
        let problem: Bool
        let fix: String
        let value: String?
        let previous: Previous?
        let starters: [String]?

        /// 保存した値を、画面の言葉にする。
        func label(_ value: String) -> String {
            value.split(separator: ",").map { part in options.first { $0.value == part }?.label ?? String(part) }.joined(separator: "、")
        }

        var page: URL? { URL(string: link).flatMap { $0.scheme == "https" ? $0 : nil } }
    }

    struct Problem: Decodable, Equatable, Sendable {
        let code: String
        let title: String
        let why: String
        let `do`: String
        let details: [String]?
    }

    struct Approval: Decodable, Equatable, Sendable {
        let action: String
        let title: String
        let release: String
    }

    let app: String
    let name: String
    let release: String?
    let version: String
    let build: String
    let phase: String
    let headline: String
    let questions: [Question]
    let problems: [Problem]
    let waiting: [Problem]
    let approval: Approval?
    let later: Int
    let can_run: Bool

    /// 質問と操作の相手。まだ登録していない版は、アプリの名前で呼ぶ。
    var target: String { release ?? app }
}

struct SoloResponse: Decodable, Sendable {
    let solo: SoloSheet?
    let error: String?
}

/// 1つの質問への、まだ保存していない答え。
struct SoloAnswer: Equatable, Sendable {
    var value = ""
    var note = ""
    var points: Set<String> = []

    /// いくつでも選べる質問で、印を付けたもの。
    var picked: Set<String> { Set(value.split(separator: ",").map(String.init)) }

    /// 印を付け外しする。「どれもない」は、ほかの印と一緒に付けない。
    mutating func toggle(_ choice: String) {
        var now = picked
        if now.contains(choice) { now.remove(choice) } else if choice == "none" { now = ["none"] } else { now.insert(choice); now.remove("none") }
        value = now.sorted().joined(separator: ",")
    }

    /// 用意した文を、書いてある文の次の行に足す。もうあれば足さない。
    mutating func add(_ line: String) {
        let lines = value.split(separator: "\n").map(String.init)
        if !lines.contains(line) { value = (lines + [line]).joined(separator: "\n") }
    }

    func needsNote(_ question: SoloSheet.Question) -> Bool { question.note_for.contains(value) }

    /// 保存できる形か。挙がっている点を全部見るまで、理由が要る答えに理由を書くまでは、次へ進めない。
    func complete(_ question: SoloSheet.Question) -> Bool {
        let written = value.trimmingCharacters(in: .whitespacesAndNewlines)
        if question.kind == "many" { return !picked.isEmpty && picked.isSubset(of: question.options.map(\.value)) }
        guard !written.isEmpty, question.kind != "choice" || question.options.contains(where: { $0.value == value }) else { return false }
        if needsNote(question), note.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty { return false }
        return value != "ok" || points == Set(question.points.map(\.id))
    }
}

enum SoloAnswers {
    private struct Sent: Encodable {
        let value: String
        let stamp: String
        let note: String
        let points: [String]
    }

    /// 保存に渡す文字列。中身が足りない答えは送らない。答えた時の質問の目印（stamp）を一緒に送り、質問が変わっていれば断られる。
    static func json(_ answers: [String: SoloAnswer], for questions: [SoloSheet.Question]) -> String? {
        var sent: [String: Sent] = [:]
        for question in questions {
            guard let answer = answers[question.id], answer.complete(question) else { continue }
            sent[question.id] = Sent(value: answer.value, stamp: question.stamp,
                                     note: answer.needsNote(question) ? answer.note : "", points: answer.points.sorted())
        }
        guard !sent.isEmpty else { return nil }
        let encoder = JSONEncoder()
        encoder.outputFormatting = .sortedKeys
        return (try? encoder.encode(sent)).map { String(decoding: $0, as: UTF8.self) }
    }

    /// 始めの値。番号のように、そのままでよいことが多い欄だけを埋めておく。選ぶ質問は、本人が押すまで空のままにする。
    static func opening(_ questions: [SoloSheet.Question]) -> [String: SoloAnswer] {
        Dictionary(uniqueKeysWithValues: questions.filter { $0.kind != "choice" && $0.kind != "many" && !($0.value ?? "").isEmpty }
            .map { ($0.id, SoloAnswer(value: $0.value ?? "")) })
    }

    /// 次に見せる質問。最後まで答えたら nil。
    static func next(after index: Int, in questions: [SoloSheet.Question], answers: [String: SoloAnswer]) -> Int? {
        let open = questions.indices.filter { !(answers[questions[$0].id] ?? SoloAnswer()).complete(questions[$0]) }
        return open.first { $0 > index } ?? open.first
    }
}
