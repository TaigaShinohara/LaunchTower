"""A short Japanese reading of an audit's output, for the screens a person reads first.

The audits (the source guard, the build settings check, the listing audit) print English. This module counts what they
found and names each finding in Japanese where a name is listed here; the output itself is kept beside the summary and
is never changed. The names say what a finding is about. They decide nothing: the rule, its severity and its fix are
the audit's own, in the output."""
import re

FINDING = re.compile(r"^\s*\[(CRITICAL|HIGH|MEDIUM|LOW)\]\s+([A-Z][A-Z0-9.]*(?:-[A-Z0-9.]+)+)[ \t]*(.*)$", re.M)
DEADLINES = "== Regulatory Compliance Deadline Status =="
DEADLINE = re.compile(r"^\[(?:CRITICAL|HIGH|MEDIUM|LOW)\] ", re.M)
LEVEL = {"CRITICAL": "重大", "HIGH": "高", "MEDIUM": "中", "LOW": "低"}
STOPS = ("CRITICAL", "HIGH")
SHOWN = 8

# What a finding is about, by its ID. A finding not listed keeps the audit's own words.
NAMES = {
    "BOTH-MISSING-REQUIRED-METADATA": "必須の掲載欄が空です",
    "BOTH-MISSING-PRIVACY-POLICY": "掲載情報にプライバシーポリシーのURLがありません",
    "GOOGLE-MISSING-CONTACT-EMAIL": "掲載情報に連絡先メールがありません",
    "APPLE-MISSING-SUPPORT-URL": "掲載情報にサポートURLがありません",
    "BOTH-INVALID-METADATA-URL": "掲載情報のURLの形が正しくありません",
    "BOTH-UNREACHABLE-METADATA-URL": "掲載情報のURLが開けません",
    "BOTH-PLACEHOLDER": "掲載文に仮の文言が残っています",
    "BOTH-METADATA-DECORATION": "掲載文が文字数を超えているか、使えない装飾があります",
    "BOTH-LISTING-COUNT-CLAIM": "掲載文の数字を、アプリの実際の数と照らしてください",
    "BOTH-LISTING-WEAK": "掲載文に、見つけてもらいにくい点があります（審査には関わりません）",
    "BOTH-LISTING-UNTRANSLATED": "別の言語と同じ文のままの欄があります",
    "APPLE-2.3-KEYWORD-FORMAT": "キーワードの書き方を直してください",
    "APPLE-2.3-CURSE-WORD": "掲載文に不適切な語があります",
    "APPLE-2.3-CROSS-PLATFORM-REFERENCE": "掲載文が、ほかのプラットフォームやストアに触れています",
    "APPLE-2.3-FUTURE-FUNCTIONALITY": "掲載文が、この版にない機能を約束しています",
    "APPLE-2.3-NEGATIVE-APPLE-SENTIMENT": "掲載文が、iOSの不具合やAppleを否定的に書いています",
    "APPLE-3.1.2-MISLEADING-PRICING": "サブスクリプションの請求額より、月あたりの金額が目立っています",
    "APPLE-2.1-REVIEW-NOTES-INCOMPLETE": "審査メモに、必要な項目が足りません",
    "CHINA-AI-REFERENCES": "中国向けの掲載文が、外部のAIサービスに触れています",
    "GOOGLE-MISSING-PRIVACY-POLICY": "アプリの中に、プライバシーポリシーのリンクや本文が見つかりません",
    "APPLE-5.1.1-MISSING-PRIVACY-POLICY": "プライバシーポリシーが見つかりません",
    "BOTH-SECURE-STORAGE": "認証情報を、暗号化しない保存先へ書いている行があります",
    "ANDROID-R8-OPTIMIZATION-MISSING": "リリースビルドでR8（縮小・最適化）が有効になっていません",
    "GOOGLE-12-TESTER-RULE": "個人アカウントのクローズドテストの条件を確かめてください",
    "APPLE-EXPORT-COMPLIANCE-MISSING": "暗号化の申告（ITSAppUsesNonExemptEncryption）がありません",
    "GOOGLE-DATASAFETY-MISMATCH": "Data safetyの申告と、アプリの動きが合っていない可能性があります",
    "APPLE-5.1.2-MISSING-ATT": "追跡するSDKがあるのに、App Tracking Transparencyの確認がありません",
}


def findings(output):
    """Each finding the output lists, in its order: severity, ID and the words that follow the ID on its line."""
    listed = (output or "").split(DEADLINES)[0]
    return [{"severity": level, "id": name, "text": text.strip()} for level, name, text in FINDING.findall(listed)]


def summary(output):
    """The findings counted and named in Japanese, or None when the output lists none (a message, not an audit)."""
    found = findings(output)
    if not found:
        return None
    count = {level: sum(1 for row in found if row["severity"] == level) for level in LEVEL}
    stops = count["CRITICAL"] + count["HIGH"]
    others = count["MEDIUM"] + count["LOW"]
    lines = [(f"提出の前に、直すか当てはまらないと確かめる指摘が{stops}件あります（重大{count['CRITICAL']}件・高{count['HIGH']}件）。" if stops else
              "提出を止める指摘はありません。")
             + (f"ほかに、確かめる指摘が{others}件あります（中{count['MEDIUM']}件・低{count['LOW']}件）。" if others else "")]
    ordered = sorted(found, key=lambda row: list(LEVEL).index(row["severity"]))
    for row in ordered[:SHOWN]:
        # 監査の行に続く語は、対象の欄や言語（かっこ書き）か、英語の題。日本語の名前があれば、題は繰り返さない。
        scope = row["text"] if row["text"].startswith("(") else ""
        name = NAMES.get(row["id"]) or (row["text"] if not scope else "")
        lines.append(f"・［{LEVEL[row['severity']]}］" + "　".join(part for part in (name, scope, row["id"]) if part))
    if len(ordered) > SHOWN:
        lines.append(f"・ほか{len(ordered) - SHOWN}件")
    deadlines = len(DEADLINE.findall(output.split(DEADLINES)[1])) if DEADLINES in output else 0
    if deadlines:
        lines.append(f"規制の期限が{deadlines}件挙がっています。このアプリに当てはまるとは限りません。監査の出力で確かめてください。")
    return "\n".join(lines)
