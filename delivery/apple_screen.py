"""Offline Apple delivery. Readbacks never double as store sends or standing permission."""
import json

import owner_auth
import standing
from intake import WORLDWIDE, identity, region_label
from ledger import fingerprint, history, id_range, now, save_operation
from requirements import console_source
from workflow import REVIEW_APPROVED, REVIEW_WAIT, PUBLISHED

OPERATIONS = ("upload", "draft", "build_selection", "submission")
KEY_ADVICE = ("App Store ConnectのAPIキーが見つかりません。用意しておくのがおすすめです。ビルドの送信から審査への提出までLaunch Towerで進められます。"
              "キーがなくても、TransporterとApp Store Connectで進め、読み戻した結果をここに記録できます。")
GUIDE = [
    "登録先と署名済みファイルを照合。本人がサインイン・利用許諾を済ませ、未送信の場合だけTransporterで投入。"
    "App Store Connectで処理完了後のアプリ・版・ビルドを読み戻します。返事がなければ再送せず、先に到着を確認します。",
    "配信地域を画面から記録し、暗号化は本人が回答。TestFlight配布は別に承認を得た場合のみ。"
    "対象版の掲載文、画像の言語・順序、価格、公開方式、審査メモ、必要な動画・資料を保存して再読み込みし、確認票と照合します。",
    "対象版で処理済みのビルドを選択・保存。画面を開き直して版とビルドを照合し、審査に追加。まだ提出しません。",
    "同時に送る項目・対象・版・ビルド・公開方式と確認票を本人が照合して承認した後だけ、画面で審査に提出します。"
    "再読み込みして審査待ち・審査中を記録します。結果が分からなければ再送しません。",
]


def previous_review(db, release, target):
    version = release["update"]["published_version"]
    prefix = "/".join((release["app"], release["platform"], version, ""))
    rows = []
    for entry in db.execute("SELECT data FROM releases WHERE id >= ? AND id < ? ORDER BY id", id_range(prefix)):
        prior = json.loads(entry["data"])
        if prior.get("track") != "production" or prior.get("registration_identity") != identity(target):
            continue
        for action in ("rejection-note", "rejection-fix"):
            for op in history(db, prior, action):
                value = json.loads(op["data"])
                details = " · ".join(filter(None, [value.get("guideline"), value.get("note"), value.get("fixed")]))
                if details:
                    rows.append({"build": prior["build"], "time": op["time"], "action": action, "details": details})
    rows.sort(key=lambda row: row["time"])
    store = "Play Console" if release["platform"] == "android" else "App Store Connect"
    message = (f"前の版 {version} の審査記録\n" + "\n".join(
        f"ビルド {row['build']} {'指摘' if row['action'] == 'rejection-note' else '対応'}　{row['details']}" for row in rows)
        if rows else f"前の版の審査の経緯は未確認です。{store}で {version} の審査メッセージと返信、添付資料を確認してください。")
    return {"records": rows, "message": message + "\nビルド前に、今回も実機動画などの添付や撮り直しが必要か判断してください。"}


def comparison(release, conditions):
    # Two-letter codes read on the screen and Apple territory IDs from the API are distinct evidence.
    screen, api = (conditions.get(key, {}) for key in ("regions", "apple_territories"))
    def latest(entry):
        return entry.get("unavailable_since") or entry.get("observed_at") or ""
    source = max((entry for entry in (screen, api) if entry), key=latest, default={})
    values = source.get("value")
    known = isinstance(values, list) and bool(values) and not source.get("unavailable_since")
    if known and source is api:
        reverse = {v: k for k, v in standing.ISO3.items()}
        known = all(value in reverse for value in values)
        values = [reverse.get(value) for value in values]
    if known and not all(value in standing.ISO3 for value in values):
        known = False
    actual = set(values) if known else set()
    france = ("フランス配信あり" if "FR" in actual else "フランス配信なし") if known else "フランス配信は未確認"
    planned = set(release.get("regions") or [])
    worldwide = release.get("region_scope") == WORLDWIDE
    excluded = set(release.get("region_excludes") or [])
    full = conditions.get("available_regions", {})
    if worldwide:
        # A selected list alone cannot establish which storefronts were available to select.
        planned = set(full["value"]) - excluded if (
            isinstance(full.get("value"), list) and not full.get("unavailable_since")
            and full.get("observed_at") == screen.get("observed_at") and source is screen) else set()
    missing = sorted(planned - actual) if known else []
    unexpected = sorted(actual - planned if planned else actual & excluded)
    checked = bool(known and planned)
    message = ("不足 " + (", ".join(missing) or "なし") + " ／ 予定外 " + (", ".join(unexpected) or "なし")
               if checked else "未照合。配信予定を定め、対象版の管理画面で地域を読み戻してください。"
               + ("全世界の場合は選択できる全地域も一緒に記録してください。" if worldwide else ""))
    if checked and not missing and not unexpected:
        message = "予定と一致。 " + message
    return {"message": message, "missing": missing, "unexpected": unexpected, "france": france,
            "matches": checked and not missing and not unexpected, "observed_at": latest(source),
            "actual": sorted(actual) if known else None, "source": source.get("source")}


def active(db, release, action):
    rows = history(db, release, "screen-" + action)
    return rows[0] if rows else None


def api_hold(db, release):
    for action in ("upload-build", "listing-draft", "review-draft", "submit"):
        rows = history(db, release, action)
        if rows and rows[0]["state"] in {"running", "unknown", "requested", "received"}:
            return "APIで処理中または受付済みです。再送せず、先にストアの応答を照合してください。"
    return ""


def approved(release, row):
    if not row or row["state"] != "approved":
        return False
    approval = json.loads(row["data"])
    automatic = release.get("publication") == "automatic"
    if not owner_auth.valid(approval.get("owner_proof"), "screen-submit", release["id"], row["digest"],
                            automatic=automatic):
        return False
    if not automatic:
        return True
    publication = fingerprint(["automatic-publication", row["digest"]])
    return (publication == approval.get("publication_confirmation")
            and owner_auth.valid(approval.get("publication_proof"), "screen-publish", release["id"], publication))


def route(db, target, release, state, keys):
    artifact = next((row for row in state["checks"] if row["name"] == "artifact"), {})
    verified = artifact.get("state") == "pass" and artifact.get("sha256")
    upload = fingerprint([identity(target), release["id"], verified])
    draft = fingerprint([upload, keys.get("storefront"), keys.get("metadata"), keys.get("declarations")])
    scopes = {"upload": upload, "draft": draft, "build_selection": draft}
    rows = {item: active(db, release, item) for item in (*OPERATIONS, "approval")}
    done, details = [], []
    for item, scope in scopes.items():
        row = rows[item]
        if not row or row["digest"] != scope:
            break
        done.append(item)
        details.append(json.loads(row["data"]))
    current = ("upload", "draft", "build_selection", "approval")[len(done)]
    hold = api_hold(db, release)
    receipt = state.get("readbacks", {}).get("production_store", {})
    if rows["submission"] or receipt.get("state") in REVIEW_APPROVED | REVIEW_WAIT | PUBLISHED:
        current = "received"
        hold = "提出済みの記録があります。再送せず、ストアで結果を確認してください。"
    elif not target.get("store_id"):
        hold = "先に管理画面でアプリIDを照合して登録してください。"
    elif not verified:
        hold = "署名と版を照合した成果物が必要です。"
    elif rows["upload"] and not done:
        hold = "投入記録と成果物または登録先が変わりました。再投入せず、対象ビルドを照合してください。"
    elif current == "approval" and approved(release, rows["approval"]):
        current = "submission"
    elif current == "approval" and not state["region_comparison"]["matches"]:
        hold = "配信地域の未照合・差異を解消してください。"
    elif current == "approval" and release.get("publication") not in ("manual", "automatic"):
        hold = "公開方式を確定してください。"
    mode = {"manual": "手動公開", "automatic": "審査承認後に自動公開"}.get(release.get("publication"), "公開方式未定")
    summary = (f"{state.get('app')} · {target.get('bundle')} · Apple ID {target.get('store_id') or '未登録'}\n"
               f"版 {release['version']} · ビルド {release['build']} · {mode}\n"
               f"予定地域 {region_label(release) or '未定'} · {release.get('price') or '価格未定'}")
    renew = current == "approval" and rows["approval"] and rows["approval"]["state"] == "approved"
    return {"next": current, "hold": hold, **({"owner_notice": owner_auth.RENEW} if renew else {}), "steps": GUIDE, "done": done, "records": details,
            "summary": summary, "automatic": release.get("publication") == "automatic",
            "active": bool(rows["upload"]), "artifact": release.get("artifact"), "scopes": scopes,
            "preferred": "api" if state["draft_settings"]["api_ready"] else "screen"}


def save_reading(db, release, target, plan, args):
    if args.item != plan["next"] or plan["hold"] or args.item not in plan["scopes"]:
        raise ValueError(plan["hold"] or "対象の操作を順番に読み戻してください。提出には直前の本人承認が必要です。")
    if args.version != release["version"] or args.build != release["build"]:
        raise ValueError("画面の版とビルドが登録と一致しません。")
    source = console_source(args.source or "", target, app_required=True)
    actor = getattr(args, "checked_by", None)
    if actor not in {"person", "ai", "automatic"}:
        raise ValueError("画面を確認した人または自動検査を指定してください。")
    if args.value not in (("in_review", "waiting_for_review") if args.item == "submission" else ("complete",)):
        raise ValueError("読み戻した完了状態を指定してください。")
    data = {"item": args.item, "checked_by": actor, "source": source, "value": args.value,
            "checked_at": now(), "version": args.version, "build": args.build, "via": "console"}
    save_operation(db, release, "screen-" + args.item, plan["scopes"][args.item], "observed", data)
    return data
