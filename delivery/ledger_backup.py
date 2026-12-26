"""台帳（delivery.sqlite3）の控え。自動で作り、作ったその場で検査し、確認つきで戻す。

- 控えは保存先の `ledger-backups/` に置く。SQLite のバックアップ機能で写すので、アプリやほかのコマンドが台帳を使っていても、
  ある一時点の中身になる。
- 名前を付ける前に、整合性と、各行のJSONが読めることを確かめる。壊れた台帳の写しは控えにせず、前の控えを消さない。
- 自動の控えは、前の控えから1日たち、その後に台帳が書き換わったときだけ作る。残すのは新しい5つと、直近4週の各週で最も新しいもの。
- 戻すときは、今の台帳を `ledger-backups/replaced-…/` に写してから入れ替える。

同じディスクに置くので、ディスクの故障と紛失には備えられない。それはTime Machineなどの別の場所への控えの役目。"""
import os
import re
import shutil
import sqlite3
import stat
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from builds import lock
from workspace_location import LEDGER

FOLDER = "ledger-backups"
NAME = re.compile(r"delivery-(\d{8}T\d{6}Z)\.sqlite3")
PARTIAL = ".partial"
PROBLEM = "problem.txt"
INTERVAL = timedelta(days=1)
RETRY = timedelta(hours=1)
KEEP_NEWEST = 5
KEEP_WEEKS = 4
MARGIN = 256 * 1024 * 1024
SIDECARS = ("-wal", "-shm", "-journal")
JSON_COLUMNS = (("profiles", "data"), ("releases", "data"), ("settings", "data"), ("evidence", "data"),
                ("operations", "data"), ("legacy_mac", "data"), ("test_observations", "data"), ("readbacks", "data"),
                ("store_conditions", "value"), ("store_states", "value"))


class BackupProblem(ValueError):
    pass


def flush(path):
    """ファイルかフォルダの書き込みを、ディスクに届くまで待つ。macOSのfsyncはディスク自身のキャッシュまでしか届かない。"""
    descriptor = os.open(path, os.O_RDONLY)
    try:
        try:
            import fcntl
            fcntl.fcntl(descriptor, fcntl.F_FULLFSYNC)
        except (AttributeError, OSError):
            os.fsync(descriptor)
    finally:
        os.close(descriptor)


def problem_in(path):
    """控えとして使えない理由。使えるなら None。"""
    try:
        with closing(sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro&immutable=1", uri=True)) as db:
            if db.execute("PRAGMA integrity_check(1)").fetchall() != [("ok",)]:
                return "台帳に不整合があります。"
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {"profiles", "releases"} <= tables:
                return "Launch Towerの台帳ではありません。"
            for table, column in JSON_COLUMNS:
                if table in tables and db.execute(f"SELECT 1 FROM {table} WHERE NOT json_valid({column}) LIMIT 1").fetchone():
                    return f"台帳の {table} に、読めない記録があります。"
    except sqlite3.Error:
        return "台帳を読めません。"
    return None


def moment(path):
    return datetime.strptime(NAME.fullmatch(path.name).group(1), "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)


def backups(folder):
    """控えのファイル。新しい順。"""
    try:
        found = [item for item in (Path(folder) / FOLDER).iterdir()
                 if NAME.fullmatch(item.name) and item.is_file() and not item.is_symlink()]
    except OSError:
        return []
    return sorted(found, key=lambda item: item.name, reverse=True)


def surplus(found, now):
    """残す決まりから外れた控え。"""
    keep, weeks = set(found[:KEEP_NEWEST]), set()
    for path in found:
        week = moment(path).isocalendar()[:2]
        if now - moment(path) <= timedelta(weeks=KEEP_WEEKS) and week not in weeks:
            weeks.add(week)
            keep.add(path)
    return [path for path in found if path not in keep]


def changed_at(folder):
    """台帳が最後に書き換わった時刻。WAL方式では、本体より先に -wal が変わる。"""
    times = []
    for name in (LEDGER, LEDGER + "-wal"):
        try:
            info = (Path(folder) / name).stat()
        except OSError:
            continue
        if info.st_size:
            times.append(info.st_mtime)
    return datetime.fromtimestamp(max(times), timezone.utc) if times else None


def create(folder, *, now=None):
    """控えを1つ作り、検査を通ったものだけに名前を付ける。"""
    folder, now = Path(folder), now or datetime.now(timezone.utc)
    ledger, home = folder / LEDGER, folder / FOLDER
    if not ledger.is_file():
        raise BackupProblem("台帳がまだありません。")
    home.mkdir(mode=0o700, exist_ok=True)
    with lock(home / ".lock", BackupProblem("ほかの処理が控えを作成中です。")):
        for left in home.glob("*" + PARTIAL + "*"):
            left.unlink()  # 途中で止まった前回の写し。名前が付いていないので、控えではない。
        size = sum(path.stat().st_size for path in (ledger, ledger.with_name(LEDGER + "-wal")) if path.exists())
        if shutil.disk_usage(home).free < size + MARGIN:
            raise BackupProblem("控えを作る空き容量がありません。")
        target = home / f"delivery-{now:%Y%m%dT%H%M%SZ}.sqlite3"
        partial = home / (target.name + PARTIAL)
        try:
            os.close(os.open(partial, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            try:
                with closing(sqlite3.connect(ledger, timeout=10)) as source, closing(sqlite3.connect(partial)) as copy:
                    source.backup(copy)
                    # 控えを1つのファイルで完結させる。
                    copy.execute("PRAGMA journal_mode = DELETE")
            except sqlite3.Error:
                raise BackupProblem("台帳を読めないため、控えを作れません。") from None
            if problem := problem_in(partial):
                raise BackupProblem(problem)
            flush(partial)
            os.replace(partial, target)
            flush(home)
        finally:
            for left in home.glob(partial.name + "*"):
                left.unlink()
        (home / PROBLEM).unlink(missing_ok=True)
        for old in surplus(backups(folder), now):
            old.unlink()
    return target


def due(folder, now=None):
    now, changed = now or datetime.now(timezone.utc), changed_at(folder)
    if changed is None:
        return False
    try:
        if now - datetime.fromtimestamp((Path(folder) / FOLDER / PROBLEM).stat().st_mtime, timezone.utc) < RETRY:
            return False
    except OSError:
        pass
    found = backups(folder)
    return not found or (now - moment(found[0]) >= INTERVAL and changed > moment(found[0]))


def holds_records(folder):
    """登録が1つもない台帳は控えない。台帳をなくした後の空の台帳が、残っている控えを押し出さないようにする。"""
    with closing(sqlite3.connect(Path(folder) / LEDGER, timeout=10)) as db:
        return any(db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()
                   for table in ("profiles", "releases", "legacy_mac", "settings"))


def create_if_due(folder):
    """コマンドの答えを返した後に呼ぶ。失敗は控えのフォルダに残し、次の `list` が知らせる。呼び出し元の結果は変えない。"""
    try:
        if due(folder) and holds_records(folder):
            create(folder)
    except (BackupProblem, OSError, sqlite3.Error) as exc:
        try:
            home = Path(folder) / FOLDER
            home.mkdir(mode=0o700, exist_ok=True)
            (home / PROBLEM).write_text(str(exc) if isinstance(exc, BackupProblem) else
                                        "台帳を読めません。" if isinstance(exc, sqlite3.Error) else "控えを書き込めません。",
                                        encoding="utf-8")
        except OSError:
            pass


def warning(folder):
    """控えを作れていないときの知らせ。作れているなら None。"""
    try:
        reason = (Path(folder) / FOLDER / PROBLEM).read_text(encoding="utf-8").strip()
    except OSError:
        return None
    found = backups(folder)
    last = f"最後の控えは {moment(found[0]).astimezone():%Y-%m-%d %H:%M} です。" if found else "使える控えはまだありません。"
    return f"台帳の自動の控えを作れませんでした。{reason}{last}"


def describe(folder):
    return {"folder": str(Path(folder) / FOLDER), "backups": [
        {"name": path.name, "at": moment(path).isoformat(), "bytes": path.stat().st_size} for path in backups(folder)],
        **({"warning": found} if (found := warning(folder)) else {}),
        # What a restore replaced is kept beside the backups. It is listed apart (it is not a backup this command
        # restores, and may be the damaged ledger itself), so that a restore made by mistake can be found again.
        **({"replaced": kept, "replaced_note": "復元で置き換えた台帳の写しです。このコマンドでは戻せません。戻すときは、"
            "Launch Towerを終了してから、写しの中の delivery.sqlite3 を保存先へ手で戻します。"}
           if (kept := sorted(path.name for path in (Path(folder) / FOLDER).glob("replaced-*") if path.is_dir())) else {})}


def restore(folder, name, confirm=None, *, holders_of=None):
    """控えへ戻す。confirm に同じ名前がなければ、何が起きるかを返すだけで何も変えない。"""
    folder = Path(folder)
    chosen = next((path for path in backups(folder) if path.name == name), None)
    if chosen is None:
        raise BackupProblem("その名前の控えはありません。`ledger-backup` で一覧を確かめてください。")
    if problem := problem_in(chosen):
        raise BackupProblem(f"この控えは使えません。{problem}")
    ledger = folder / LEDGER
    if confirm != name:
        return {"state": "confirm_required", "name": name, "at": moment(chosen).isoformat(),
                "message": ("--confirm の値が控えの名前と違うため、何も変えていません。" if confirm else "")
                           + "台帳をこの控えの時点へ戻します。その後の記録は一覧から消えます（今の台帳は別に写して残します）。"
                           "ストアの状態は変わらないので、戻した後に照会し直してください。"
                           "戻すなら、Launch Towerを終了し、同じ名前を --confirm に渡してください。"}
    if holders_of is None:
        from workspace_migration import holders as holders_of
    parts = [path for path in (ledger, *(ledger.with_name(LEDGER + end) for end in SIDECARS)) if path.exists()]
    if holders_of(parts):
        raise BackupProblem("ほかの処理が台帳を使っています。Launch Towerを終了してから、もう一度実行してください。")
    home = folder / FOLDER
    with lock(home / ".lock", BackupProblem("ほかの処理が控えを作成中です。")):
        kept = home / f"replaced-{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{time.time_ns() % 10**6:06d}"
        kept.mkdir(mode=0o700)
        for part in parts:
            shutil.copy2(part, kept / part.name)
            flush(kept / part.name)
        flush(kept)
        flush(home)
        ready = folder / f".{LEDGER}{PARTIAL}"
        ready.unlink(missing_ok=True)
        try:
            shutil.copyfile(chosen, ready)
            ready.chmod(stat.S_IRUSR | stat.S_IWUSR)
            flush(ready)
            # 古い -wal が残ると、戻した台帳に前の書きかけが重なって壊れる。写しは kept にある。
            for end in SIDECARS:
                ledger.with_name(LEDGER + end).unlink(missing_ok=True)
            os.replace(ready, ledger)
            flush(folder)
        finally:
            ready.unlink(missing_ok=True)
    return {"state": "restored", "name": name, "at": moment(chosen).isoformat(), "replaced": str(kept),
            "message": "控えの時点へ戻しました。ストアの状態を照会し直してください。"}
