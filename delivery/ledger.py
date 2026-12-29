"""The ledger: the SQLite file that holds the registered apps, versions, checks and store operations.

Nothing here decides what a record means. That is in launchtower.py and the modules named after each subject."""
import hashlib
import json
import os
import re
import sqlite3
import stat
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

IDENTIFIER = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}\Z")


def now():
    return datetime.now(timezone.utc).isoformat()


def encoded(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def fingerprint(value):
    return hashlib.sha256(encoded(value).encode()).hexdigest()


def token(value):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError("識別子・版・ビルド番号の形式を確認してください。")
    return value


def absolute(base, value):
    return str((Path(base) / value).resolve()) if value else None


def fields_only(value, keys):
    if not isinstance(value, dict) or value.keys() - set(keys.split()):
        raise ValueError("設定に認識できない項目があります。サンプルの項目名を確認してください。")


def fields_needed(value, keys, where):
    """Name the required items a hand-written settings file leaves out, instead of failing on the first use."""
    missing = [key for key in keys.split() if key not in value]
    if missing:
        raise ValueError(f"{where}に必須の項目がありません: {'、'.join(missing)}")


def manifest_path(value):
    if not isinstance(value, str):
        return False
    path = Path(value)
    return (not path.is_absolute() and ".." not in path.parts and value == path.as_posix()
            and path.name == "PrivacyInfo.xcprivacy")


def read_json(path):
    """利用者が指定したJSONを読む。失敗はファイルと行が分かる文にする。"""
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"ファイルが見つかりません。{path}") from None
    except IsADirectoryError:
        raise ValueError(f"フォルダではなく、設定のJSONファイルを指定してください。{path}") from None
    except UnicodeDecodeError:
        raise ValueError(f"UTF-8で保存してください。{path}") from None
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSONの書式を確認してください。{path} の{exc.lineno}行目") from None
    return value


_INITIALIZED_DBS = set()


def schema_key(db, path):
    """Which ledger file, and which version of its schema, this process already created the tables in.

    The file's identity tells a replaced ledger (a restore, another workspace) from the one seen before, and
    schema_version changes whenever a table is created or dropped, so a file overwritten in place with an older
    ledger, or one whose tables were dropped, is set up again instead of failing with "no such table"."""
    try:
        info = path.stat()
        identity = (str(path), info.st_dev, info.st_ino)
    except OSError:
        return None
    return (*identity, db.execute("PRAGMA schema_version").fetchone()[0])


def owner_only(path):
    """The ledger is readable by its owner alone, whatever becomes of the folder around it (a backup, a looser parent).
    SQLite gives the -wal and -shm files it makes the ledger's own mode, so only files left from before are changed."""
    try:
        os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
    except OSError:
        return  # sqlite3 が、開けない理由を自分の言葉で伝える。
    for name in (path, *(path.with_name(path.name + end) for end in ("-wal", "-shm", "-journal"))):
        try:
            if stat.S_IMODE(name.stat().st_mode) & 0o077:
                name.chmod(0o600)
        except OSError:
            pass  # 他の接続が閉じて消えた、または権限を変えられないボリューム。台帳は使える。


@contextmanager
def database(folder):
    folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    path = folder / "delivery.sqlite3"
    owner_only(path)
    with closing(sqlite3.connect(path, timeout=10)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        # synchronous is a setting of the connection, not of the file, so every connection sets it. FULL keeps the last
        # commit through a power loss as well: the record that a submission was sent must not disappear. On macOS a
        # plain fsync leaves the data in the drive's own cache, so fullfsync asks the drive to write it out.
        db.execute("PRAGMA synchronous = FULL")
        db.execute("PRAGMA fullfsync = ON")
        db.execute("PRAGMA checkpoint_fullfsync = ON")
        known = schema_key(db, path)
        if known is None or known not in _INITIALIZED_DBS:
            try:
                # Kept in the file. A file system without shared memory keeps the rollback journal instead.
                db.execute("PRAGMA journal_mode = WAL")
            except sqlite3.OperationalError:
                pass
            db.executescript("""
                CREATE TABLE IF NOT EXISTS profiles (id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS releases (id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS settings (id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS evidence (
                    release TEXT NOT NULL REFERENCES releases(id), name TEXT NOT NULL,
                    digest TEXT NOT NULL, state TEXT NOT NULL, data TEXT NOT NULL, time TEXT NOT NULL,
                    PRIMARY KEY(release, name, digest)
                );
                CREATE TABLE IF NOT EXISTS operations (
                    release TEXT NOT NULL REFERENCES releases(id), action TEXT NOT NULL,
                    digest TEXT NOT NULL, state TEXT NOT NULL, data TEXT NOT NULL, time TEXT NOT NULL,
                    PRIMARY KEY(release, action, digest)
                );
                CREATE INDEX IF NOT EXISTS operations_recent ON operations(release, action, time);
                CREATE TABLE IF NOT EXISTS legacy_mac (
                    id TEXT PRIMARY KEY, data TEXT NOT NULL, time TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS test_observations (
                    id INTEGER PRIMARY KEY, release TEXT NOT NULL REFERENCES releases(id),
                    scope TEXT NOT NULL, stage TEXT NOT NULL, device TEXT NOT NULL,
                    operation TEXT NOT NULL, data TEXT NOT NULL, time TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS test_observations_scope
                    ON test_observations(release, scope, stage, device, operation, id);
                CREATE TABLE IF NOT EXISTS readbacks (
                    id INTEGER PRIMARY KEY, release TEXT NOT NULL REFERENCES releases(id), scope TEXT NOT NULL,
                    kind TEXT NOT NULL, subject TEXT NOT NULL, data TEXT NOT NULL, time TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS store_conditions (
                    id INTEGER PRIMARY KEY, scope TEXT NOT NULL, field TEXT NOT NULL,
                    value TEXT NOT NULL, source TEXT NOT NULL, time TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS store_conditions_scope ON store_conditions(scope, field, id);
                CREATE TABLE IF NOT EXISTS store_states (
                    id INTEGER PRIMARY KEY, release TEXT NOT NULL, scope TEXT NOT NULL, item TEXT NOT NULL,
                    value TEXT NOT NULL, source TEXT NOT NULL, note TEXT NOT NULL, local TEXT NOT NULL, time TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS store_states_scope ON store_states(scope, item, id);
                CREATE INDEX IF NOT EXISTS readbacks_release_scope
                    ON readbacks(release, scope, kind, subject, id);
                CREATE INDEX IF NOT EXISTS readbacks_outcome ON readbacks(release, scope, kind, subject,
                    (CASE WHEN json_valid(data) THEN json_extract(data,'$.outcome') END), id);
                CREATE INDEX IF NOT EXISTS readbacks_source ON readbacks(release, scope, kind, subject,
                    (CASE WHEN json_valid(data) THEN json_extract(data,'$.source') END), id);
                CREATE INDEX IF NOT EXISTS readbacks_state ON readbacks(release, scope, kind,
                    (CASE WHEN json_valid(data) THEN json_extract(data,'$.state') END), id);
                CREATE TABLE IF NOT EXISTS artifact_checks (key TEXT PRIMARY KEY, data TEXT NOT NULL, time TEXT NOT NULL);
            """)
            known = schema_key(db, path)
            if known is not None:
                _INITIALIZED_DBS.add(known)
        yield db


def migrate(db, path):
    try:
        content = path.read_text()
    except FileNotFoundError:
        if path.with_suffix(".json.previous").is_file():
            raise ValueError("既存のMac案件は、Mac App Storeの画面でバックアップから復元してください。")
        return 0
    try:
        projects = json.loads(content)["projects"]
    except (ValueError, KeyError, TypeError):
        raise ValueError(f"既存Mac案件の形式を確認してください。{path}") from None
    if not isinstance(projects, list):
        raise ValueError("既存Mac案件の形式を確認してください。")
    before = db.total_changes
    with db:
        for project in projects:
            db.execute("INSERT OR IGNORE INTO legacy_mac VALUES (?, ?, ?)",
                       (token(project["id"]).lower(), encoded(project), now()))
    return db.total_changes - before


# One record of the ledger cannot be read (the rest can). Nothing was overwritten. Going back to a backup loses what
# was recorded after it, so that is said with the way back.
ROW_DAMAGED = ("案件の保存ファイルに、読めない記録があります。上書きはしていません。`ledger-backup` で自動の控えを一覧し、"
               "壊れる前の控えへ `ledger-backup --restore <名前>` で戻せます（その控えより後の記録は無くなります）。")


def fetch(db, table, key):
    row = db.execute(f"SELECT data FROM {table} WHERE id = ?", (key,)).fetchone()
    if not row:
        hint = version_hint(db, key) if table == "releases" else app_hint(db, key) if table == "profiles" else ""
        raise ValueError(f"登録を確認してください。{key}" + hint)
    try:
        return json.loads(row["data"])
    except ValueError:
        raise ValueError(ROW_DAMAGED) from None


def id_range(prefix):
    """The bounds that select every ID starting with `prefix` (which ends in an ASCII separator) from an index."""
    return prefix, prefix[:-1] + chr(ord(prefix[-1]) + 1)


def version_hint(db, key):
    """版のIDが要るところにアプリIDなどを渡した人へ、次に渡す値を示す。"""
    versions = [row["id"] + ("（アーカイブ済み）" if row["archived"] else "") for row in db.execute(
        "SELECT id, COALESCE(json_extract(data,'$.archived'),0) AS archived FROM releases "
        "WHERE json_extract(data,'$.app')=? ORDER BY id", (key,))]
    if versions:
        return f"　これはアプリのIDです。版のIDを指定してください: {'、'.join(versions)}"
    return "　登録済みの版のIDは `list` で確かめられます。"


def app_hint(db, key):
    """アプリIDが要るところに版のIDなどを渡した人へ、次に渡す値を示す。"""
    app = str(key).split("/")[0]
    if "/" in str(key) and db.execute("SELECT 1 FROM profiles WHERE id = ?", (app,)).fetchone():
        return f"　これは版のIDです。アプリIDを指定してください: {app}"
    return "　登録済みのアプリIDは `list` で確かめられます。"


def save_config(db, table, value):
    with db:
        db.execute(f"INSERT INTO {table} VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",
                   (value["id"], encoded(value)))


def saved_setting(db, identifier):
    row = db.execute("SELECT data FROM settings WHERE id=?", (identifier,)).fetchone()
    return json.loads(row["data"]) if row else None


def release_defaults(db):
    row = db.execute("SELECT data FROM settings WHERE id = 'release_defaults'").fetchone()
    return json.loads(row["data"])["regions"] if row else None


def record(db, release, name, digest, state, data):
    if name in {"source", "metadata", "qa", "qa-attempt", "build_preflight"}:
        data = {"checked_by": "automatic", "checked_at": now(), **data}
    # 以前の公開記録は、同じ条件の再照会で上書きされる前に読む。
    published = name == "publication" and published_record(db, release)
    with db:
        db.execute("INSERT OR REPLACE INTO evidence VALUES (?, ?, ?, ?, ?, ?)",
                   (release["id"], name, digest, state, encoded(data), now()))
        # 公開した事実は、同じ条件の再照会で上書きされない別の行に残す。手動の訂正だけが取り消す。
        if name == "publication" and (state == "pass" or data.get("source") == "manual"):
            db.execute("INSERT OR REPLACE INTO evidence VALUES (?, 'published_record', '', ?, ?, ?)",
                       (release["id"], state, encoded(data), now()))
        elif published:
            db.execute("INSERT OR IGNORE INTO evidence VALUES (?, 'published_record', '', 'pass', '{}', ?)",
                       (release["id"], now()))


def finding(name, state, message, **extra):
    return {"name": name, "state": state, "message": message, **extra}


def observe(db, release, name, digest, missing):
    row = db.execute("SELECT * FROM evidence WHERE release=? AND name=? AND digest=?",
                     (release["id"], name, digest)).fetchone()
    if row:
        evidence = json.loads(row["data"])
        return finding(name, row["state"], evidence.pop("message"), **evidence)
    old = db.execute("SELECT 1 FROM evidence WHERE release=? AND name=? LIMIT 1", (release["id"], name)).fetchone()
    return finding(name, "stale" if old else "pending", missing)


def carry_forward(db, release, name, digest, previous, **extra):
    """Keep a confirmation recorded under the inputs used before (`previous`) when those inputs are still the same now.
    The inputs used before covered the whole tree and Launch Tower's rules, so their being unchanged means the narrower
    inputs are unchanged too. A confirmation that is already stale under them cannot be carried: what changed since is
    not known. The row is copied once with its original time; `extra` is added to its data."""
    if previous == digest or db.execute("SELECT 1 FROM evidence WHERE release=? AND name=? AND digest=?",
                                        (release["id"], name, digest)).fetchone():
        return
    row = db.execute("SELECT state, data, time FROM evidence WHERE release=? AND name=? AND digest=?",
                     (release["id"], name, previous)).fetchone()
    if row:
        with db:
            db.execute("INSERT OR IGNORE INTO evidence VALUES (?, ?, ?, ?, ?, ?)",
                       (release["id"], name, digest, row["state"], encoded({**json.loads(row["data"]), **extra}), row["time"]))


def published_record(db, release, scope=None):
    """公開をストアで確かめて記録した版かどうか。"""
    row = db.execute("SELECT state,data FROM evidence WHERE release=? AND name='published_record'",
                     (release["id"],)).fetchone()
    if row:
        # 登録先のアプリを差し替えた場合は、前のアプリの公開を引き継がない。
        recorded = json.loads(row["data"]).get("target")
        return row["state"] == "pass" and (not scope or not recorded or recorded == scope)
    # この行を持たない以前の記録は、公開確認の記録から判断する。
    return bool(db.execute("SELECT 1 FROM evidence WHERE release=? AND name='publication' AND state='pass'",
                           (release["id"],)).fetchone())


def record_build(db, release, state, data):
    save_operation(db, release, "build", fingerprint([release["id"]]), state, data)


def build_failure_note(db, release):
    """What the last local build attempt said, for the artifact check, while there is still no good artifact."""
    last = history(db, release, "build")
    if not last or last[0]["state"] != "failed":
        return ""
    data = json.loads(last[0]["data"])
    when = datetime.fromisoformat(last[0]["time"]).astimezone().strftime("%Y-%m-%d %H:%M")
    lines = [f"前回のビルド（{when}）は失敗しました。{data.get('cause', '')}",
             *("  " + row for row in data.get("excerpt", [])[-3:])]
    if data.get("log"):
        lines.append(f"ログ: {data['log']}")
    return "\n".join(lines)


def history(db, release, action):
    return list(db.execute("SELECT * FROM operations WHERE release=? AND action=? ORDER BY time DESC",
                           (release["id"], action)))


VIEW_OPERATIONS = 20


def operation_statuses(db, release):
    """The newest operations of each kind. A store check adds a row whenever the store answers something new, so a view
    carries a fixed number per kind; the ledger keeps every row."""
    operations = []
    actions, last = [], ""
    # One jump per kind of operation; SELECT DISTINCT would read every row of the release.
    while row := db.execute("SELECT action FROM operations WHERE release=? AND action>? ORDER BY action LIMIT 1",
                            (release["id"], last)).fetchone():
        last = row["action"]
        actions.append(last)
    rows = [row for action in actions for row in db.execute(
        "SELECT action,state,time,CASE WHEN action='store-status' OR (state='approved' AND action IN "
        "('authorization-submit','authorization-publish','screen-approval')) THEN data END AS data FROM operations "
        "WHERE release=? AND action=? ORDER BY time DESC LIMIT ?", (release["id"], action, VIEW_OPERATIONS))]
    for row in sorted(rows, key=lambda row: row["time"], reverse=True):
        entry = {name: row[name] for name in ("action", "state", "time")}
        if row["action"] == "store-status":
            entry["remoteState"] = json.loads(row["data"]).get("state")
        elif row["data"] and not json.loads(row["data"]).get("owner_proof"):
            # An old row remains visible as history. Actual use always verifies the signature.
            entry["state"] = "needs_owner"
        operations.append(entry)
    return operations


def save_operation(db, release, action, digest, state, data):
    with db:
        db.execute("INSERT OR REPLACE INTO operations VALUES (?, ?, ?, ?, ?, ?)",
                   (release["id"], action, digest, state, encoded(data), now()))
