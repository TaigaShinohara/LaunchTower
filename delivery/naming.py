"""The naming rules an app's IDs can follow: which rule a value already follows, and the ID a rule gives.

The stores' own rules (allowed characters, whether the ID can change) are in data/store-id-rules.json and are checked by
`idrules.bundle_problem`. What is here is custom: writing a domain backwards is usual, not required. Nothing here decides
whether the person owns a domain or whether an ID is already used in a store: neither can be read from the app folder."""
import re

KEEP, DOMAIN, GITHUB, NICKNAME, SAME, SHORT, CUSTOM = "keep", "domain", "github", "nickname", "same", "short", "custom"
LABELS = {KEEP: "今のIDのまま", DOMAIN: "自分のドメインから作る", GITHUB: "GitHubの名前から作る（ドメインがない人）",
          NICKNAME: "ニックネームから作る（どちらもない人）", CUSTOM: "自分で書く"}
# The word in front of a nickname. It is not a top-level domain (IANA list, 2027-01-01), so the ID never reads as
# somebody's domain.
NICKNAME_PREFIX = "apps"
DOMAIN_SHAPE = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])\Z")
GITHUB_SHAPE = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,37}[a-z0-9])?\Z")
# The start of a GitHub access token: never kept as a user name.
TOKEN_SHAPE = re.compile(r"gh[opsur][_-]|github[_-]pat")
NICKNAME_SHAPE = re.compile(r"[a-z][a-z0-9]{1,30}\Z")
# A first part that reads as the end of a domain. Two letters are country codes.
ENDINGS = {"com", "net", "org", "info", "biz", "app", "dev", "page", "site", "online", "tech", "cloud", "studio", "games",
           "xyz", "blog", "shop", "store", "name", "design", "software", "systems", "tools", "world", "works"}
SAMPLES = re.compile(r"(?:com|org|net)\.(?:example|yourcompany|mycompany|companyname)(?:\.|\Z)", re.IGNORECASE)
# A last part that says nothing about which app it is.
GENERIC = {"app", "ios", "android", "mobile", "macos", "mac", "client", "main", "runner", "release"}
WARNING = ("ストアに出したことがあるアプリや、出したか分からないアプリは、今のIDのままにします。"
           "ストアに登録した後やビルドを送った後に変えると、別のアプリとして扱われます。")
SOURCE_NOTE = "アプリのソースは書き換えません。ビルドの前に、ソースのIDも同じにします。"


SAMPLE = "見本のID"


def app_part(bundle, name=""):
    """The app's own short name in lowercase letters and digits, or "" when neither the ID nor the name has one."""
    last = re.sub(r"[^a-z0-9]", "", (bundle or "").split(".")[-1].lower()) if "." in (bundle or "") else ""
    named = re.sub(r"[^a-z0-9]", "", (name or "").lower())
    for part in (last, named):
        if re.search(r"[a-z]", part) and part not in GENERIC:
            return part[:40]
    return ""


def describe(value):
    """(rule name, what it means for this value) for an ID as it stands. Ownership is never stated."""
    parts = [part for part in value.split(".") if part]
    lowered = [part.lower() for part in parts]
    if SAMPLES.match(value):
        return SAMPLE, "作り始めたときの見本のままです。ストアに出す前に、自分のIDに変えるのがおすすめです。"
    if len(parts) >= 3 and lowered[:2] in (["io", "github"], ["com", "github"]):
        return "GitHubの名前から", f"GitHubの「{parts[2]}」さんの名前を使った形です。ドメインがない人がよく使います。"
    if len(parts) >= 3 and lowered[0] == NICKNAME_PREFIX:
        return "ニックネームから", "ニックネームとアプリの短い名前をつないだ形です。広く使われる形ではありませんが、ストアの決まりに合います。"
    if len(parts) >= 3 and (len(parts[0]) == 2 and parts[0].isalpha() or lowered[0] in ENDINGS):
        domain = ".".join(reversed(lowered[:-1]))
        return "ドメインを逆にした形", f"{domain} を逆に並べ、最後にアプリの短い名前を付けた形です。{domain} が自分のものかは確認していません。"
    return "決まった形なし", "よく使われる形（ドメインを逆にした形）ではありません。このままでも、ストアの文字の決まりに合えば使えます。"


def describe_sku(value, bundle):
    if value == bundle:
        return "Bundle IDと同じ", "自分で見分けるための名前です。公式には付け方の決まりがなく、Bundle IDと同じにすると迷いません。"
    return "自分で決めた名前", "自分で見分けるための名前です。公式には付け方の決まりがありません。"


def word(rule, base):
    """The word a rule is made from, as it is kept."""
    base = base.strip().lower()
    return base[4:] if rule == DOMAIN and base.startswith("www.") else base


def identifier(rule, base, app, android=False):
    """The ID the rule gives. Raises ValueError with what to fix; the refused text itself is not repeated."""
    base, app = word(rule, base or ""), re.sub(r"[^a-z0-9]", "", (app or "").lower())
    if not app or not re.search(r"[a-z]", app):
        raise ValueError("アプリの短い名前を、半角の英字と数字で入力してください。例　timer")
    if rule == DOMAIN:
        if not DOMAIN_SHAPE.match(base):
            raise ValueError("持っているドメインを example.com の形で入力してください（https:// やメールアドレスは入れません）。")
        parts = list(reversed(base.split(".")))
    elif rule == GITHUB:
        if not GITHUB_SHAPE.match(base) or TOKEN_SHAPE.match(base):
            raise ValueError("GitHubのユーザー名を、半角の英数字とハイフンで入力してください。")
        parts = ["io", "github", base]
    elif rule == NICKNAME:
        if not NICKNAME_SHAPE.match(base):
            raise ValueError("ニックネームを、英字で始まる半角の英数字2文字以上で入力してください。例　hanako")
        parts = [NICKNAME_PREFIX, base]
    else:
        raise ValueError("命名規則は domain、github、nickname から選んでください。")
    parts.append(app)
    if android and not app[0].isalpha():
        raise ValueError("Androidでは、数字で始まる名前をIDに使えません。アプリの短い名前を、英字で始めてください。")
    if android and any(not part[0].isalpha() for part in parts):
        raise ValueError("Androidでは、数字で始まる名前をIDに使えません。「ニックネームから作る」か「自分で書く」を選んでください。")
    return ".".join(part.replace("-", "_") if android else part for part in parts)


def rules(key, value, bundle, app, owner="", usual=None):
    """The rules offered for one field. A rule with `answer` needs nothing more; one with `base` asks for one word.
    `usual` is the rule the person set for their apps: its word is filled in, and it is not chosen for them."""
    def made(rule, label, example, note, given=""):
        return {"value": rule, "label": LABELS[rule], "base": {"label": label, "example": example, "value": given}, "app": app,
                "note": note}
    if key == "sku":
        rows = [{"value": SAME, "label": "Bundle IDと同じ", "answer": bundle, "recommended": True,
                 "note": "迷ったらこれで大丈夫です。"}] if bundle else []
        if app and app != bundle:
            rows.append({"value": SHORT, "label": "アプリの短い名前", "answer": app, "note": "自分のほかのアプリと重ならない名前にします。"})
        return rows + [{"value": CUSTOM, "label": LABELS[CUSTOM], "note": "先頭は英数字。英数字、ハイフン、ピリオド、アンダースコアが使えます。"}]
    sample = bool(value and SAMPLES.match(value))
    rows = []
    if key == "package_name":
        rows.append({"value": SAME, "label": "Bundle IDと同じ", "answer": SAME, "recommended": value in ("", SAME),
                     "note": "Androidで使えない文字があるときは、保存する前に知らせます。"})
    if value and value != SAME:
        rows.append({"value": KEEP, "label": LABELS[KEEP], "answer": value, "recommended": not sample, "note": WARNING})
    rows += [
        made(DOMAIN, "持っているドメイン", "example.com", "いちばんよく使われる形です。example.com なら com.example.アプリ名 になります。"),
        made(GITHUB, "GitHubのユーザー名", "hanako", "無料のGitHubアカウントがあれば使えます。io.github.ユーザー名.アプリ名 になります。", owner),
        made(NICKNAME, "ニックネーム（英字）", "hanako", f"何も持っていなくても使えます。広く使われる形ではありませんが、ストアの決まりに合います。{NICKNAME_PREFIX}.ニックネーム.アプリ名 になります。"),
    ]
    if usual and (row := next((row for row in rows if row["value"] == usual["rule"] and "base" in row), None)):
        row["base"]["value"] = usual["base"]
        row["note"] = "「開発者アカウント」で決めた付け方です。" + (
            f"このフォルダのGitHubの持ち主は「{owner}」です。" if usual["rule"] == GITHUB and owner not in ("", usual["base"]) else "")
    if key != "package_name" and (sample or not value):
        next(row for row in rows if row["value"] == (usual["rule"] if usual else DOMAIN))["recommended"] = True
    return rows + [{"value": CUSTOM, "label": LABELS[CUSTOM], "note": "例　com.example.timer"}]
