"""The answers about the person that are the same for every app of theirs, kept in one place (the ledger's settings row
`developer`): the Apple and Google Play accounts, and the naming rule they use for IDs.

They are only candidates for an app that is being added. Changing one never touches a registered app or an answer already
saved for an app in progress. No address, password or key is taken here. Whether Xcode works is looked up each time and
never kept."""
import subprocess

import naming
from lazy import LazyModule

guide = LazyModule("start")

ID = "developer"
SOURCE = "「開発者アカウント」の設定"
ACCOUNTS = ("apple_account", "play_account")
# Not having an account yet can change any day, so it is kept to be shown and asked about again, never reused as an answer.
NOT_YET = "none"
MAC = "このMacのXcodeが使えます"


_found = ""


def xcode():
    """The version of the Xcode this Mac can run, or "". macOS carries an `xcodebuild` even without Xcode, so it is run.
    Only a version that was found is remembered: the app keeps the engine running while Xcode is being installed."""
    global _found
    if _found:
        return _found
    try:
        done = subprocess.run(["xcodebuild", "-version"], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    _found = done.stdout.split("\n")[0].strip() if done.returncode == 0 else ""
    return _found


def choices(key):
    return [option for option in guide.FIELDS[key]["options"] if option["value"] not in ("na", guide.PENDING)]


def changed(saved, given):
    """The settings with the given items set, or taken out with null. Everything else stays as it is."""
    if not isinstance(given, dict) or not given or given.keys() - {*ACCOUNTS, "naming"}:
        raise ValueError("設定できるのは apple_account、play_account、naming です。")
    result = {key: value for key, value in (saved or {}).items() if key in (*ACCOUNTS, "naming")}
    for key, value in given.items():
        if value is None:
            result.pop(key, None)
        elif key == "naming":
            if not isinstance(value, dict) or value.keys() != {"rule", "base"} or not all(isinstance(part, str) for part in value.values()):
                raise ValueError('IDの付け方は {"rule": "domain", "base": "example.com"} の形で指定してください。')
            naming.identifier(value["rule"], value["base"], "app")
            result[key] = {"rule": value["rule"], "base": naming.word(value["rule"], value["base"])}
        elif value not in [option["value"] for option in choices(key)]:
            raise ValueError(f"{guide.FIELDS[key]['title']}の選択肢を確認してください。")
        else:
            result[key] = value
    return {"id": ID, **result, "asked": "saved"}


def candidates(saved, known, own):
    """{key: (value, where it comes from)} for an app being added. What the same app was registered with wins, then these
    settings, then what every registered app agrees on."""
    result = dict(known)
    for key in ACCOUNTS:
        if (value := (saved or {}).get(key)) and value != NOT_YET:
            result[key] = (value, SOURCE)
    return {**result, **own}


def report(saved, known):
    """What the screen shows: each question with the saved answer, or a candidate that is not saved yet."""
    saved = saved or {}
    questions = []
    for key in ACCOUNTS:
        item = guide.FIELDS[key]
        row = {"key": key, "title": item["title"], "brief": item["brief"] + item.get("check", ""), "options": choices(key), "value": saved.get(key)}
        if row["value"] is None and key in known:
            row["candidate"] = {"value": known[key][0], "evidence": known[key][1]}
        questions.append(row)
    rule = saved.get("naming")
    version = xcode()
    return {"asked": saved.get("asked"), "questions": questions,
            "naming": {"saved": rule, "example": naming.identifier(rule["rule"], rule["base"], "timer") if rule else None,
                       "rules": [row for row in naming.rules("bundle", "", "", "timer") if "base" in row]},
            "mac": {"ready": bool(version),
                    "text": f"{version} が使えます。" if version else
                    "Xcodeを確かめられません。iPhone・iPad・Mac向けのアプリを作るときに必要です。"},
            "next": "`developer --set '{...}'` で変えます。null を渡した項目は消えます。登録済みのアプリと、答え済みの内容は変わりません。"}
