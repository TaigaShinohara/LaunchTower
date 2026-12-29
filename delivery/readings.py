"""What was read from a store or confirmed for a version, and which app and version each reading belongs to."""
import json
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import storestate
from builds import tree_digest
from intake import BASE, identity as intake_identity
from ledger import encoded, fingerprint, history, id_range, now, observe, published_record, record
from requirements import (
    APP_CONDITIONS, CONDITIONS as STORE_CONDITIONS, console_source, validate as validate_requirements)


def uploaded_record(db, target, release):
    """The ledger's own record that this release's build reached a store: a store reading of the same build, an upload
    request, or a recorded publication. It says nothing about whether a local copy of the build still exists."""
    readbacks = saved_readbacks(db, target, release, include_history=False)
    for kind in ("production_store", "test_store"):
        seen = readbacks.get(kind) or {}
        if seen.get("outcome") == "observed" and str(seen.get("build", seen.get("versionCode"))) == str(release["build"]):
            return {"source": kind, "observed_at": seen["observed_at"]}
    for row in history(db, release, "upload-build"):
        if row["state"] in {"requested", "received", "build_verified", "verified"}:
            return {"source": "upload-build", "observed_at": row["time"]}
    if published_record(db, release):
        return {"source": "published_record", "observed_at": None}
    return None


# A list or status view verifies each signed artifact again only when something its verification reads has changed. The
# verification runs jarsigner, keytool and bundletool (or codesign) and takes about a second per artifact. Commands that
# gate a store step never read this record: they verify the artifact in full and refresh the record.
ARTIFACT_CHECK_HOURS = 24


def saved_artifact_check(db, key):
    try:
        row = db.execute("SELECT data,time FROM artifact_checks WHERE key=?", (key,)).fetchone()
    except sqlite3.Error:
        return None
    if not row:
        return None
    try:
        age = datetime.now(timezone.utc) - datetime.fromisoformat(row["time"])
        values = json.loads(row["data"])
        if age.total_seconds() < 0 or age.total_seconds() > ARTIFACT_CHECK_HOURS * 3600:
            return None
        from builds import Artifact
        return Artifact(**values)
    except (ValueError, TypeError):
        return None


def save_artifact_check(db, key, artifact):
    """Best effort: a record that cannot be written only means the next view verifies again."""
    oldest = datetime.fromtimestamp(time.time() - ARTIFACT_CHECK_HOURS * 3600, timezone.utc).isoformat()
    try:
        with db:
            db.execute("DELETE FROM artifact_checks WHERE time < ?", (oldest,))
            db.execute("INSERT OR REPLACE INTO artifact_checks(key,data,time) VALUES (?,?,?)",
                       (key, encoded(artifact._asdict()), now()))
    except sqlite3.Error:
        pass


def testing_scope(target, release):
    if release["platform"] == "ios" or (release["platform"] == "android" and release["track"] != "production"):
        return fingerprint(list(intake_identity(recorded_target(target)).values()))
    return None


def qa_gap_scope(target, release, artifact):
    return fingerprint([intake_identity(recorded_target(target)), release["id"], artifact.get("sha256"), release.get("test_plan"),
                        {key: release.get(key) for key in (*BASE, "region_scope")}])


# The IDs that name the store record. `ids_filled` on a target says which of them were still empty when its records began.
SCOPE_IDS = ("store_id", "provider", "auth_env", "play_console_developer_id", "play_console_app_id")


def scope_ids(target):
    return {key: target[key] for key in SCOPE_IDS if target.get(key)}


def recorded_target(target):
    """The target as its saved records name it. Filling an ID that was empty does not make it another store record, so
    the records keep the name they began with. Once an ID is changed, or removed, the link no longer holds."""
    link = target.get("ids_filled")
    if not isinstance(link, dict) or link.get("after") != scope_ids(target):
        return target
    return {**{key: value for key, value in target.items() if key not in SCOPE_IDS}, **link["before"]}


def link_filled_ids(old, new):
    """Keep `ids_filled` on `new`, the edited form of the same target, when the edit only filled IDs that were empty."""
    new.pop("ids_filled", None)
    before, after = scope_ids(old), scope_ids(new)
    if old.get("bundle") != new.get("bundle") or any(after.get(key) != value for key, value in before.items()):
        return
    began = scope_ids(recorded_target(old))
    if began != after:
        new["ids_filled"] = {"before": began, "after": after}


def readback_scope(target):
    target = recorded_target(target)
    scope = [target["platform"], target["bundle"], target.get("store_id"), target.get("provider"), target.get("auth_env")]
    if "play_console_app_id" in target:
        scope.extend([target["play_console_developer_id"], target["play_console_app_id"]])
    return fingerprint(scope)


def saved_conditions(db, target, release):
    scopes = (readback_scope(target), fingerprint([readback_scope(target), release["id"]]))
    rows = db.execute("""SELECT * FROM store_conditions WHERE id IN (
        SELECT MAX(id) FROM store_conditions WHERE scope IN (?, ?) GROUP BY scope, field
        UNION
        SELECT MAX(id) FROM store_conditions WHERE scope IN (?, ?) AND value <> '"unknown"' GROUP BY scope, field
    ) ORDER BY id DESC""", (*scopes, *scopes))
    results = {}
    latest = {}
    for row in rows:
        key = row["field"]
        field, _, declaration = key.partition(".")
        entry = {"value": json.loads(row["value"]), "source": row["source"], "observed_at": row["time"]}
        if key in latest:
            entry["unavailable_since"] = latest[key]["observed_at"]
        latest[key] = entry
        if declaration:
            results.setdefault(field, {"fields": {}})["fields"][declaration] = entry
        else:
            results[field] = entry
    return results


def save_conditions(db, target, release, args):
    try:
        given = json.loads(args.values_json)
    except ValueError:
        raise ValueError("値をJSONオブジェクトで指定してください。") from None
    values = validate_requirements(given, release["platform"])
    source = console_source(args.source, target, app_required=bool(values.keys() - {"account", "agreements"}))
    app_scope = readback_scope(target)
    # The provider name is for Transporter. On the App Store the Apple ID alone names the app, as `store-ids` says.
    needed = ("store_id", "provider") if release["platform"] == "android" else ("store_id",)
    missing = [name for name in needed if not target.get(name)]
    if missing:
        raise ValueError(f"アプリ設定に {' と '.join(missing)} が未登録です。"
                         "store_id はストアのアプリID" + ("、provider はストアアカウントを表す半角の識別子"
                         "（英数字・ハイフン・ピリオド・アンダースコア。例: my-play-account）" if "provider" in missing else "") + "です。"
                         "管理画面で照合したうえで `store-ids <ID> --values-json` などで登録してください。")
    release_scope = fingerprint([app_scope, release["id"]])
    timestamp = now()
    with db:
        for key, value in values.items():
            scope = app_scope if key in APP_CONDITIONS else release_scope
            entries = ({f"declarations.{name}": status for name, status in value.items()}
                       if key == "declarations" and isinstance(value, dict) else {key: value})
            if key == "declarations" and value == "unknown":
                raise ValueError("取得できなかった申告は項目名と unknown を記録してください。")
            db.executemany("INSERT INTO store_conditions(scope,field,value,source,time) VALUES (?,?,?,?,?)",
                           [(scope, name, encoded(status), source, timestamp) for name, status in entries.items()])
    return saved_conditions(db, target, release)


def conditions_report(release, saved):
    rows = [{"key": key, "title": title, **saved.get(key, {"value": "unknown"})}
            for key, (title, _) in STORE_CONDITIONS.items()
            if (key != "available_regions" or key in saved) and (release["platform"] == "android" or key not in {"production_access", "minimum_testers", "minimum_days", "opted_in_testers"})]
    if release["platform"] != "android":
        rows.append({"key": "apple_territories", "title": "Appleのアプリ配信地域設定（ストア地域ID）",
                     **saved.get("apple_territories", {"value": "unknown"})})
    return rows


# The same expressions as the indexes readbacks_outcome, readbacks_source and readbacks_state, so a lookup is a seek. A ledger
# collects a reading at every check of a store; a view must cost the same after a thousand of them as after one.
READ_OUTCOME = "(CASE WHEN json_valid(data) THEN json_extract(data,'$.outcome') END)"
READ_SOURCE = "(CASE WHEN json_valid(data) THEN json_extract(data,'$.source') END)"
READ_STATE = "(CASE WHEN json_valid(data) THEN json_extract(data,'$.state') END)"


def readback_subjects(db, release_id, scope):
    """The (kind, subject) pairs of a release. Each step jumps to the next pair in the index: SELECT DISTINCT would read
    every row of the release."""
    owner = "SELECT kind, subject FROM readbacks WHERE release=? AND scope=?"
    row = db.execute(owner + " ORDER BY kind, subject LIMIT 1", (release_id, scope)).fetchone()
    while row:
        pair = (row["kind"], row["subject"])
        yield pair
        row = (db.execute(owner + " AND kind=? AND subject>? ORDER BY subject LIMIT 1", (release_id, scope, *pair)).fetchone()
               or db.execute(owner + " AND kind>? ORDER BY kind, subject LIMIT 1", (release_id, scope, pair[0])).fetchone())


def readback_groups(db, target, release):
    """{(kind, subject): [release IDs]} of the readings that describe this release. Installation and app settings
    describe the same device/build across Play tracks; publishing and participation are facts about a single track."""
    scope = readback_scope(target)
    low, high = id_range("/".join(str(release.get(name)) for name in ("app", "platform", "version", "build")) + "/")
    siblings = [row["id"] for row in db.execute("SELECT id FROM releases WHERE id >= ? AND id < ? AND id <> ? ORDER BY id",
                                                (low, high, release["id"]))]
    groups = {}
    for identifier in (release["id"], *siblings):
        for kind, subject in readback_subjects(db, identifier, scope):
            if identifier == release["id"] or kind in ("device", "running_app"):
                groups.setdefault((kind, subject), []).append(identifier)
    return scope, groups


def newest_readbacks(db, scope, groups, kind, subject, where="", values=(), limit=1):
    """The newest rows of one (kind, subject), newest first, read from the end of an index."""
    rows = [row for identifier in groups.get((kind, subject), ()) for row in db.execute(
        f"SELECT * FROM readbacks WHERE release=? AND scope=? AND kind=? AND subject=? {where} ORDER BY id DESC LIMIT ?",
        (identifier, scope, kind, subject, *values, limit))]
    return sorted(rows, key=lambda row: row["id"], reverse=True)[:limit]


def saved_readbacks(db, target, release, *, include_history=True):
    scope, groups = readback_groups(db, target, release)
    current = {"devices": {}, "running_apps": {}, "latest_attempts": {}}
    conflicts = {}
    for kind, subject in sorted(groups):
        latest = newest_readbacks(db, scope, groups, kind, subject)[0]
        confirmed = newest_readbacks(db, scope, groups, kind, subject, f"AND {READ_OUTCOME} <> 'unconfirmed'")
        row = confirmed[0] if confirmed else latest
        detail = {"observed_at": row["time"], **json.loads(row["data"])}
        if kind in ("device", "running_app"):
            current["devices" if kind == "device" else "running_apps"][subject] = detail
            for outcome in ("mismatch", "not_installed"):
                for found in newest_readbacks(db, scope, groups, kind, subject, f"AND {READ_OUTCOME} = ?", (outcome,)):
                    if subject not in conflicts or found["id"] > conflicts[subject]["id"]:
                        conflicts[subject] = {"id": found["id"], "observed_at": found["time"]}
        else:
            current[kind] = detail
        current["latest_attempts"].setdefault(kind, {})[subject] = {"observed_at": latest["time"], **json.loads(latest["data"])}
    if release["platform"] == "android":
        from stores import play_track_name
        kind = "production_store" if release["track"] == "production" else "test_store"
        latest = current["latest_attempts"].get(kind, {}).get("")
        if latest:
            # A successful API lookup cannot confirm which page is open in Chrome.
            screens = [row for subject in current["latest_attempts"][kind] for source in ("console", "play_screen")
                       for row in newest_readbacks(db, scope, groups, kind, subject, f"AND {READ_SOURCE} = ?", (source,))]
            screen = max(screens, key=lambda row: row["id"], default=None)
            evidence = [latest] + ([json.loads(screen["data"])] if screen else [])
            current[kind] = latest
            # Play saying that the target build is not on the target track yet is a reading of its own: no release is
            # there to match, and it is newer than any screen reading. Replacing it would hide the steps that put the
            # build there (the API draft, the submission approval) behind a screen that cannot show the release.
            absent = (latest.get("source") == "play_api" and latest.get("outcome") == "observed"
                      and latest.get("state") == "not_observed" and latest.get("play_track") == play_track_name(release)
                      and latest.get("version") == release["version"])
            for fact in [] if absent else reversed(evidence):
                if (fact.get("source") in {"play_screen", "play_api"} and fact.get("outcome") == "observed"
                        and fact.get("play_track") == play_track_name(release)
                        and fact.get("version") == release["version"]
                        and fact.get("build", fact.get("versionCode")) == release["build"]):
                    continue
                current[kind] = {"source": fact.get("source"), "outcome": "unconfirmed",
                                 "observed_at": latest["observed_at"],
                                 "message": fact.get("message") or "トラックとビルドの自動照合が必要です。"}
                break
    current["identity_conflicts"] = conflicts
    if include_history:
        rows = [row for kind, subject in groups for row in newest_readbacks(db, scope, groups, kind, subject, limit=20)]
        return {**current, "history": [
            {"id": row["id"], "kind": row["kind"], "subject": row["subject"], "observed_at": row["time"],
             "release_id": row["release"], **json.loads(row["data"])}
            for row in sorted(rows, key=lambda row: row["id"], reverse=True)[:20]
        ]}
    return current


def save_readback(db, target, release, kind, subject, result):
    with db:
        db.execute("INSERT INTO readbacks (release,scope,kind,subject,data,time) VALUES (?,?,?,?,?,?)",
                   (release["id"], readback_scope(target), kind, subject, encoded(result), now()))


APPLE_RESULTS = "apple_results"


def apple_results_scope(target, release):
    return fingerprint([readback_scope(target), release["id"], release["version"], release["build"]])


def save_store_reading(db, target, release, phase, result):
    """Keep one store reading: the version state as a readback, then Apple's processing and review results as evidence
    of this release. An unconfirmed result is returned but not recorded, so the last confirmed one stays."""
    results = result.pop("apple_results", None)
    save_readback(db, target, release, phase + "_store", "", result)
    if results and results.get("outcome") == "observed":
        data = {key: value for key, value in results.items() if key not in ("summary", "state", "name")}
        record(db, release, APPLE_RESULTS, apple_results_scope(target, release), results["state"],
               {**data, "message": results["summary"], "phase": phase, "observed_at": now()})
    return results


def saved_apple_results(db, target, release):
    if release["platform"] not in ("ios", "macos"):
        return None
    found = observe(db, release, APPLE_RESULTS, apple_results_scope(target, release), "")
    return None if found["state"] in ("pending", "stale") else found


def apple_results_phase(target, release, phase):
    phase = phase or ("production" if release["track"] == "production" else "test")
    if phase == "production" and release["track"] != "production" or phase == "test" and testing_scope(target, release) is None:
        raise ValueError("案件のストア工程と照会種別が一致しません。")
    return phase


VERSION_STATE_ITEMS = (*storestate.DECLARATION_ITEMS,
                       *(item for item, (_, level) in storestate.OWN_ITEMS.items() if level == "release"))


def store_state_scopes(target, release):
    app_scope = readback_scope(target)
    return app_scope, fingerprint([app_scope, release["id"]])


def store_state_inputs(release, keys):
    """What each own-table reading was compared with: the local listing folder and the release terms."""
    listing = None
    if release.get("metadata") and Path(release["metadata"]).is_dir():
        listing = tree_digest(Path(release["metadata"]))
    terms = [release.get(key) for key in ("regions", "price", "purchases", "publication", "first")]
    return {"listing_text": fingerprint([listing]) if listing else "", "pricing": fingerprint(terms)}


def store_state_report(db, target, release):
    app_scope, release_scope = store_state_scopes(target, release)
    return storestate.report(db, release, app_scope, release_scope, store_state_inputs(release, None))


# How long a reading of managed publishing is relied on. Launch Tower's own choice: anyone with access can turn it off.
MANAGED_READING = timedelta(hours=24)


def managed_publishing(db, target, release):
    """True or False as last read from the Publishing overview, or None without a recent reading."""
    row = next((row for row in store_state_report(db, target, release) if row["item"] == "managed_publishing"), None)
    if not row or datetime.now(timezone.utc) - datetime.fromisoformat(row["observed_at"]) > MANAGED_READING:
        return None
    return row["value"] == "on"


def play_production(target, release):
    """Whether this version's production draft and submission go through the Play API. A first release never does."""
    return bool(release["platform"] == "android" and target.get("play_staging") and release["track"] == "production"
                and release.get("first") is False)


# How long a reading of the account and the agreements stands in for the person's own confirmation of a version.
# Launch Tower's own choice, not a store rule: an agreement can lapse or need renewal, so an old reading is asked again.
ACCOUNT_READING_DAYS = 30


def account_reading_current(entry, target, release, *, app_page=False):
    """True when a saved account or agreements reading was taken after this version was registered, within
    ACCOUNT_READING_DAYS, and, for the account, on the target app's own console page."""
    try:
        observed = datetime.fromisoformat(entry["observed_at"])
    except (KeyError, TypeError, ValueError):
        return False
    if entry.get("unavailable_since") or datetime.now(timezone.utc) - observed > timedelta(days=ACCOUNT_READING_DAYS):
        return False
    registered = release.get("registered_at")
    if registered and observed < datetime.fromisoformat(registered):
        return False
    if app_page:
        try:
            console_source(entry.get("source") or "", target, app_required=True)
        except ValueError:
            return False
    return True


# How many entries of a log that only grows a list or status view carries. The commands that show a log show all of it.
VIEW_HISTORY = 100


def capture_history(db, release, stage=None, rows=(), limit=None):
    """A local event log, scoped to this exact release. A later success never upgrades an earlier review."""
    key = "screens:" + release["id"]
    if stage:
        with db:
            for row in rows:
                identity = fingerprint([release["id"], stage, row])[:32]
                event = {**row, "stage": stage, "at": now(), "event": identity}
                db.execute("INSERT OR IGNORE INTO settings VALUES (?, ?)", (key + ":" + identity, encoded(event)))
    return [json.loads(row["data"]) for row in db.execute(
        "SELECT data FROM settings WHERE rowid IN (SELECT rowid FROM settings WHERE id >= ? AND id < ? "
        "ORDER BY rowid DESC LIMIT ?) ORDER BY rowid DESC",
        (*id_range(key + ":"), -1 if limit is None else limit))]
