"""取り合いになるものの順番。画面・サインイン済みのブラウザ・端末・点検の枠。

2つの仕組みを使い分ける。
- 配信エンジン自身が動かすもの（点検、撮影、専用ブラウザ）は flock で守る。プロセスが落ちれば OS が外すので、詰まらない。
- AIのセッションが自分の道具で動かすもの（Macの画面、ブラウザ）は、予約の記録で守る。コマンドは1回ごとに終わるので、
  プロセスの生死では使用中かを判断できない。代わりに、使う側が `claim check` で応答し続ける。

予約は保存先ごとではなく、このMacの利用者ごとに1つ。画面やブラウザは、保存先を分けても1つしかない。
予約を守るのは、予約してから操作する相手だけ。予約せずに動くAIや本人の操作は、ここでは止められない。"""
import ctypes
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import envnames
import workspace_location
from builds import lock, temporary_path

SCREEN = "mac-screen"
USES = re.compile(r"mac-screen|browser:[a-z0-9][a-z0-9._-]{0,39}|device:[A-Za-z0-9][A-Za-z0-9._:-]{0,79}")
SILENT_SECONDS = 600
QUIET_SECONDS = 120
AUDIT_SLOTS = 2
AUDIT_WAIT_SECONDS = 20 * 60
PAUSED = "本人がAIの画面操作を止めています。Launch Towerで再開されるまで、画面とブラウザを操作しないでください。"


def home():
    chosen = envnames.get("LAUNCHTOWER_CLAIMS_DIR")
    return Path(chosen) if chosen else workspace_location.support_dir() / "LaunchTower Claims"


def title(use):
    kind, _, name = use.partition(":")
    return {"mac-screen": "Macの画面", "browser": f"ブラウザ（{name}）", "device": f"端末（{name}）"}[kind]


def idle_seconds():
    """本人が最後にキーボードやマウスに触れてからの秒数。読めなければ None。AIの操作も入力として数えられることがある。"""
    if sys.platform != "darwin":
        return None
    try:
        services = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
        since = services.CGEventSourceSecondsSinceLastEventType
        since.restype, since.argtypes = ctypes.c_double, [ctypes.c_int, ctypes.c_uint32]
        seconds = since(1, 0xFFFFFFFF)
    except (OSError, AttributeError):
        return None
    return seconds if seconds >= 0 else None


def notify(entry):
    """画面操作を始めることを本人に知らせる。知らせられなくても、予約は変えない。"""
    if sys.platform != "darwin":
        return
    script = ('on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv)\nend run')
    words = f"{entry['name']} {entry['version']}（ビルド {entry['build']}）　{entry['purpose']}"
    try:
        subprocess.run(["/usr/bin/osascript", "-e", script, "AIがMacの画面を使い始めます", words],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        pass


@contextmanager
def book():
    """予約の記録を、ほかのプロセスと重ならずに読んで書く。"""
    folder = home()
    folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    path = folder / "claims.json"
    fd = os.open(folder / "claims.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            text = None
        try:
            data = {"paused": False, "entries": []} if text is None else json.loads(text)
            if not isinstance(data["entries"], list) or not isinstance(data["paused"], bool):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            # 読めない記録を空と見なすと、使用中のものを二重に渡してしまう。
            raise ValueError(f"画面とブラウザの予約の記録を読めません。だれも操作していないことを確かめてから、"
                             f"次のファイルを別の場所へ移してください: {path}") from None
        before = json.dumps(data, sort_keys=True)
        yield data
        if json.dumps(data, sort_keys=True) != before:
            part = tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=folder, prefix=".claims-", delete=False)
            try:
                with part:
                    json.dump(data, part, ensure_ascii=False)
                    part.flush()
                    os.fsync(part.fileno())
                os.replace(part.name, path)
            except BaseException:
                Path(part.name).unlink(missing_ok=True)
                raise
    finally:
        os.close(fd)


def silent(entry, moment):
    # 時計が戻ったときに、いつまでも「応答あり」に見せない。
    return abs(moment - entry["seen"]) > SILENT_SECONDS


def shown(entry, moment):
    """画面とほかのAIに見せる形。合言葉は出さない。"""
    state = "waiting" if not entry["held"] else "silent" if silent(entry, moment) else "held"
    return {**{key: entry[key] for key in ("id", "release", "app", "name", "platform", "version", "build", "by", "purpose", "uses",
                                           "writes", "since", "seen")},
            "state": state, "titles": [title(use) for use in entry["uses"]]}


def overlaps(one, other):
    return bool(set(one["uses"]) & set(other["uses"]))


def drop_gone(data, moment):
    """応答のない順番待ちを外す。使用中のものは、次に使いたい人が来たときに `take` が判断する。"""
    data["entries"] = [entry for entry in data["entries"] if entry["held"] or not silent(entry, moment)]


def screen_use(entry):
    return any(use == SCREEN or use.startswith("browser:") for use in entry["uses"])


def find(data, token):
    entry = next((entry for entry in data["entries"] if token and entry["token"] == token), None)
    if entry is None:
        raise ValueError("この予約は、もう有効ではありません。操作を止め、`claim take` で取り直してから、画面の今の状態を読み直してください。")
    return entry


def words(text, label, limit=80):
    text = " ".join(str(text or "").split())
    if not text or len(text) > limit:
        raise ValueError(f"{label}を、{limit}文字以内で指定してください。")
    return text


def take(release, profile, uses, by, purpose, *, writes=False, token=None, person_present=False):
    """使う順番を取る。空いていなければ並び、同じ `token` でもう一度呼ぶと、順番が来たときに使用中になる。"""
    moment, started = time.time(), False
    with book() as data:
        drop_gone(data, moment)
        if token:
            entry = find(data, token)
            entry["seen"] = moment
        else:
            uses = list(dict.fromkeys(uses or ()))
            if not uses or any(not USES.fullmatch(use) for use in uses):
                raise ValueError("--use には mac-screen、browser:<名前>（例 browser:chrome）、device:<端末ID> を指定してください。"
                                 "使うものは、1回でまとめて指定します。")
            target = profile["targets"][release["platform"]]
            entry = {"id": os.urandom(4).hex(), "token": os.urandom(16).hex(), "held": False, "release": release["id"],
                     "app": release["app"], "name": profile["name"], "platform": release["platform"], "version": release["version"],
                     "build": release["build"], "bundle": target.get("bundle"), "store_id": target.get("store_id"), "uses": uses,
                     "by": words(by, "--by（使う人やAIの名前）", 40), "purpose": words(purpose, "--for（何をするか）"),
                     "writes": bool(writes), "since": moment, "seen": moment}
            data["entries"].append(entry)
        reason, blockers = None, []
        if not entry["held"]:
            ahead = data["entries"][:data["entries"].index(entry)]
            blockers = [other for other in data["entries"] if other is not entry and overlaps(other, entry)
                        and (other["held"] or other in ahead)]
            # 応答がなくなった読み取りだけの予約は、次の人に渡す。ストアに書く途中だったものは、状態を確かめるまで渡さない。
            gone = [other for other in blockers if other["held"] and silent(other, moment) and not other["writes"]]
            data["entries"] = [other for other in data["entries"] if other not in gone]
            blockers = [other for other in blockers if other not in gone]
            idle = idle_seconds() if SCREEN in entry["uses"] and not blockers and not person_present else None
            if data["paused"] and screen_use(entry):
                reason = PAUSED
            elif any(other["held"] and silent(other, moment) for other in blockers):
                reason = ("前に使っていた作業の応答がなく、ストアへの保存の途中だった可能性があります。ストアの画面で今の状態を読み、"
                          "`claim clear <番号> --checked '<読んだ内容>'` で予約を外してください。")
            elif blockers:
                reason = "ほかの作業が使っているか、先に待っています。少し待ってから、同じ --token でもう一度実行してください。"
            elif idle is not None and idle < QUIET_SECONDS:
                reason = (f"本人がMacを使っています。操作が{QUIET_SECONDS // 60}分止まってから始めます。少し待ってから、"
                          "同じ --token でもう一度実行してください。")
            else:
                entry.update(held=True, since=moment)
                started = SCREEN in entry["uses"]
        answer = {**shown(entry, moment), "token": entry["token"],
                  **({"reason": reason, "blocked_by": [shown(other, moment) for other in blockers]} if reason else {}),
                  "next": "同じ --token で順番が来るまで待ちます。待つ間は操作しないでください。" if reason else
                          "入力・保存・送信の直前ごとに `claim check` で、画面に出ているアプリと版を照合してください。"
                          "本人の承認やサインインを待つ間と、終わったときは `claim release` で返してください。"}
    if started:
        notify(entry)
    return answer


def check(token, seen):
    """操作の直前の照合。予約が続いていて、画面に出ている対象が予約と同じときだけ通る。"""
    moment = time.time()
    with book() as data:
        entry = find(data, token)
        if not entry["held"]:
            raise ValueError("まだ順番が来ていません。操作しないでください。`claim take --token` で確かめてください。")
        if data["paused"] and screen_use(entry):
            raise ValueError(PAUSED)
        given = {key: str(value).strip() for key, value in seen.items() if value is not None}
        if not ({"bundle", "store_id"} & set(given)):
            raise ValueError("画面で読んだアプリを、--seen-bundle か --seen-store-id で指定してください。名前だけでは見分けません。")
        labels = {"bundle": "アプリのID", "store_id": "ストアのアプリID", "version": "バージョン", "build": "ビルド"}
        wrong = [f"{labels[key]}: 予約は「{entry[key] or '未登録'}」、画面は「{value}」" for key, value in given.items()
                 if str(entry[key] or "") != value]
        if wrong:
            raise ValueError("画面に出ている対象が、予約したアプリと違います。入力も保存もしないでください。\n" + "\n".join(wrong))
        entry["seen"] = moment
        return {**shown(entry, moment), "matched": sorted(given)}


def release(token):
    with book() as data:
        entry = find(data, token)
        data["entries"].remove(entry)
        return {"id": entry["id"], "state": "released"}


def clear(identifier, checked):
    """応答のない予約を外す。動いている予約は外さない。"""
    moment = time.time()
    with book() as data:
        entry = next((entry for entry in data["entries"] if entry["id"] == identifier), None)
        if entry is None:
            raise ValueError("その番号の予約はありません。`claim list` で確かめてください。")
        if entry["held"] and not silent(entry, moment):
            raise ValueError(f"この予約は使用中です。最後の応答から{SILENT_SECONDS // 60}分たつまで外せません。")
        if entry["held"] and entry["writes"]:
            words(checked, "--checked（ストアの画面で読んだ今の状態）", 500)
        data["entries"].remove(entry)
        return {"id": entry["id"], "state": "cleared", "release": entry["release"]}


def pause(on):
    with book() as data:
        data["paused"] = on
    return listing()


def listing():
    moment = time.time()
    if not (home() / "claims.json").exists():
        return {"paused": False, "entries": []}
    with book() as data:
        drop_gone(data, moment)
        return {"paused": data["paused"], "entries": [shown(entry, moment) for entry in data["entries"]]}


@contextmanager
def device(identifier, token=None):
    """1台の端末を、撮影が終わるまで1つの作業だけで使う。"""
    use = f"device:{identifier}"
    # 予約がないときに、記録のフォルダを作らない。
    if (home() / "claims.json").exists():
        with book() as data:
            holder = next((entry for entry in data["entries"] if entry["held"] and use.lower() in (item.lower() for item in entry["uses"])
                           and not silent(entry, time.time())), None)
            if holder and holder["token"] != token:
                raise ValueError(f"この端末は、{holder['name']} {holder['version']}（ビルド {holder['build']}）の作業が使っています。"
                                 "終わるのを待つか、別の端末を使ってください。自分の予約なら --claim に合言葉を付けてください。")
    name = hashlib.sha256(identifier.lower().encode()).hexdigest()[:16]
    with lock(temporary_path() / f"launchtower-device-{os.getuid()}-{name}.lock",
              ValueError("この端末は、ほかの撮影が使っています。終わるのを待つか、別の端末を使ってください。")):
        yield


@contextmanager
def audit_turn(waiting=None):
    """重い点検の枠。このMacで同時に動くのは `AUDIT_SLOTS` 件まで。空くまで待つ。待ったかどうかを渡す。"""
    end, told = time.monotonic() + AUDIT_WAIT_SECONDS, False
    while True:
        for slot in range(AUDIT_SLOTS):
            fd = os.open(temporary_path() / f"launchtower-audit-{os.getuid()}-{slot}.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                os.close(fd)
                continue
            try:
                yield told
            finally:
                os.close(fd)
            return
        if time.monotonic() >= end:
            raise ValueError("ほかのアプリの点検が終わらず、この点検を始められませんでした。終わってから、もう一度実行してください。")
        if waiting and not told:
            told = True
            waiting()
        time.sleep(0.5)
