"""What happens around a submission: what an approval covers, a lost answer, a returned version, and the publication plan.

The requests themselves are sent by dispatch_store in launchtower.py."""
import heapq
import json
from datetime import datetime, timedelta, timezone

import owner_auth
import privacy_text
import standing
from approval import approved_sections, changes_since
from intake import WORLDWIDE
from lazy import LazyModule
from ledger import fingerprint, history, now, observe, record, save_config, save_operation, saved_setting
from readings import READ_OUTCOME, READ_STATE, readback_scope, readback_subjects, saved_apple_results, saved_conditions
from workflow import DRAFT_AGAIN, PUBLISHED, REVIEW_APPROVED, REVIEW_REJECTED, REVIEW_WAIT, SUBMISSION_READY

apple_results = LazyModule("apple_results")


def discard_play_edits(db, release, adapter, keep=None):
    """Throw away every uncommitted Play edit the ledger holds for the release except `keep` (a digest).
    These are staged only and were never committed, so this never touches what is published. Returns how many were thrown away."""
    gone = 0
    for row in history(db, release, "play-edit"):
        if row["digest"] == keep or row["state"] == "discarded":
            continue
        edit = json.loads(row["data"]).get("edit")
        if edit:
            adapter.discard_edit(edit)
        save_operation(db, release, "play-edit", row["digest"], "discarded", {"edit": edit} if edit else {})
        gone += 1
    return gone


OPEN_REQUEST = ("running", "unknown", "requested")
PLAY_REJECTED = "RELEASE_LIFECYCLE_STATE_NOT_APPROVED"


def play_return(db, target, release):
    """Keep a rejection through draft edits, but never across a later review or another target."""
    if release["track"] != "production":
        return None
    owner = (release["id"], readback_scope(target))
    if not db.execute(f"SELECT 1 FROM readbacks WHERE release=? AND scope=? AND kind='production_store' AND {READ_STATE}=? LIMIT 1",
                      (*owner, PLAY_REJECTED)).fetchone():
        return None
    subjects = [subject for kind, subject in readback_subjects(db, *owner) if kind == "production_store"]
    # Read from the newest backwards and only as far as the loop goes, however many readings there are.
    rows = heapq.merge(*(db.execute(f"""SELECT id,data FROM readbacks WHERE release=? AND scope=? AND kind='production_store'
                                        AND subject=? AND {READ_OUTCOME}='observed' ORDER BY id DESC""", (*owner, subject))
                         for subject in subjects), key=lambda row: row["id"], reverse=True)
    rejected = None
    for row in rows:
        fact = json.loads(row["data"])
        if (fact.get("source") not in {"play_api", "play_screen"} or fact.get("play_track") != "production"
                or fact.get("version") != release["version"] or fact.get("build", fact.get("versionCode")) != release["build"]):
            continue
        status = fact.get("state")
        if status == PLAY_REJECTED:
            rejected = row["id"]
        elif rejected or status in REVIEW_WAIT | REVIEW_APPROVED | PUBLISHED:
            break
    if rejected:
        return {"stage": "rejected", "version_state": PLAY_REJECTED, "submission": rejected, "submitted_at": None}


def latest_rejection_note(db, target, release):
    notes = history(db, release, "rejection-note")
    if notes:
        data = json.loads(notes[0]["data"])
        if data.get("returned") and data["returned"] == returned_submission(db, target, release):
            return data


def returned_submission(db, target, release):
    """What identifies the return from review that the last store reading shows, or None when it shows none."""
    if release["platform"] == "android":
        return play_return(db, target, release)
    found = (saved_apple_results(db, target, release) or {}).get("review") or {}
    if found.get("stage") not in ("rejected", "withdrawn"):
        return None
    submission = found.get("submission") or {}
    return {"stage": found["stage"], "version_state": found.get("version_state"),
            "submission": submission.get("id"), "submitted_at": submission.get("submitted_at")}


def rejection_fix(db, target, release):
    """The recorded answer to the return from review that is open now, or None. Sending the version again uses it up, so a
    second rejection needs its own."""
    current = returned_submission(db, target, release)
    rows = history(db, release, "rejection-fix")
    if not current or not rows:
        return None
    sent = any(row["state"] in OPEN_REQUEST for row in history(db, release, "submit"))
    if rows[0]["state"] != "recorded" and not (rows[0]["state"] == "used" and sent):
        return None
    data = json.loads(rows[0]["data"])
    same = all(data["returned"][key] == current[key] for key in ("submission", "submitted_at"))
    return data if same else None


def turn_fix(db, release, before, after):
    """Move the newest recorded fix between `recorded` and `used`."""
    rows = history(db, release, "rejection-fix")
    if rows and rows[0]["state"] == before:
        save_operation(db, release, "rejection-fix", rows[0]["digest"], after, json.loads(rows[0]["data"]))


def open_guidelines(db, release):
    """The guideline numbers noted for this version since its last resubmission. A rebuilt version has its own ID, so the
    notes of every build of the same version count."""
    prefix = "/".join(release[name] for name in ("app", "platform", "version")) + "/"
    rows = list(db.execute("SELECT action,state,time,data FROM operations WHERE substr(release,1,?)=? AND action IN ('rejection-note','rejection-fix')",
                           (len(prefix), prefix)))
    sent = max((row["time"] for row in rows if row["action"] == "rejection-fix" and row["state"] == "used"), default="")
    return sorted({json.loads(row["data"])["guideline"] for row in rows if row["action"] == "rejection-note" and row["time"] > sent})


def record_rejection_fix(db, target, release, fixed):
    """Record what was changed after a rejection, which lets the drafts and the resubmission go on. It sends nothing: the
    resubmission still needs the person's approval of this version."""
    fixed = (fixed or "").strip()
    if not fixed or len(fixed) > 2000:
        raise ValueError("直した内容を2000文字以内で書いてください。")
    privacy_text.refuse(fixed, "直した内容")
    returned = returned_submission(db, target, release)
    if not returned:
        raise ValueError(f"この版の差し戻しを、最新のストア照会で確認できません。先に resume {release['id']} --phase production --store を実行してください。"
                         + ("" if release["platform"] == "android" else
                            f"ストアへ照会できないときは、画面で直して再提出し、record-store-state {release['id']} release --value in_review で記録すると先へ進みます。"))
    note = latest_rejection_note(db, target, release) or {}
    play = release["platform"] == "android"
    if play and not note:
        raise ValueError("Play Console で今回の指摘を確認し、先に --note で要点を記録してください。")
    guidelines = [] if play else open_guidelines(db, release)
    if not play and returned["stage"] == "rejected" and not guidelines:
        raise ValueError("先に、App Reviewのメッセージにある指摘番号を --guideline で記録してください。")
    for row in history(db, release, "submit"):
        if row["state"] in (*OPEN_REQUEST, "received"):
            save_operation(db, release, "submit", row["digest"], "closed_by_rejection", {
                **json.loads(row["data"]), "closed_by": returned["version_state"], "closed_at": now()})
    for row in history(db, release, "review-draft"):
        # The version has to be put back into the submission, even when the listing did not change.
        save_operation(db, release, "review-draft", row["digest"], "closed_by_rejection", {})
    save_operation(db, release, "rejection-fix", fingerprint([returned, guidelines, fixed, now()]), "recorded",
                   {"returned": returned, "guidelines": guidelines, "fixed": fixed, "note": note.get("note"), "recorded_at": now()})
    return {"state": "fix_recorded", "guidelines": guidelines, "fixed": fixed,
            "next": "下書きの保存と再提出の準備へ進めます（resume）。再提出は、この版の確認票を本人が承認してから行います。"}


def reconcile_requests(db, release, remote, reconciled):
    received = []
    for action in ("submit", "publish"):
        for previous in history(db, release, action):
            if previous["state"] not in {"running", "unknown", "requested"}:
                continue
            details = json.loads(previous["data"])
            if reconciled(action, details["before"], remote, release, details):
                save_operation(db, release, action, previous["digest"], "received", details)
                received.append(action)
    return received


REVIEW_STAGES = (("rejected", REVIEW_REJECTED), ("in_review", {"IN_REVIEW"}), ("waiting", REVIEW_WAIT),
                 ("approved", REVIEW_APPROVED), ("published", PUBLISHED), ("draft", SUBMISSION_READY))
REVIEW_NEXT = {
    "draft": "審査にはまだ送信されていません。",
    "waiting": "Appleの審査待ちです。対応は不要です。時間をおいて再確認してください。",
    "in_review": "審査中です。対応は不要です。",
    "approved": "承認されました。公開方法が手動なら、公開の承認(publish)が必要です。",
    "published": "公開されています。ストアページで版と配信地域を確認してください。",
    "rejected": "差し戻されました。理由はApp Store ConnectのResolution Centerとメールで確認し、"
                "record-rejection で指摘番号を記録すると、該当する修正案を表示します。直したら --fixed で内容を記録すると、再提出の準備へ進めます。",
    "unknown": "状態を判定できません。App Store Connectの公式画面で確認してください。",
}


def review_stage(state):
    return next((name for name, states in REVIEW_STAGES if state in states), "unknown")


def review_watch(db, release, adapter):
    """Read where App Review stands and report what changed since the last look. Safe to poll."""
    remote = adapter.status(release)
    if not remote.get("version_id"):
        return {"state": "registration_required", "changed": False, "next": REVIEW_NEXT["unknown"]}
    observed = {"version_state": remote["state"], "submission_state": adapter.review_submission_state(remote),
                "build": remote.get("build")}
    stage = review_stage(remote["state"])
    seen = history(db, release, "review-watch")
    key = fingerprint(observed)
    changed = not seen or seen[0]["digest"] != key
    previous = json.loads(seen[0]["data"]) if seen else None
    if changed:
        save_operation(db, release, "review-watch", key, "observed", {**observed, "stage": stage, "observed_at": now()})
    result = {"state": stage, "observed": observed, "changed": changed, "next": REVIEW_NEXT[stage],
              "previous": {name: previous.get(name) for name in ("version_state", "submission_state", "observed_at")}
              if previous else None}
    if stage == "rejected":
        result["rejection_notes"] = [{name: json.loads(row["data"]).get(name) for name in ("guideline", "note", "patterns")}
                                     for row in history(db, release, "rejection-note")]
    return result


def preserve_approval(db, release, kind, data):
    """Keep superseded approvals for inspection, never as candidates for authorization."""
    if data:
        save_operation(db, release, "prior-" + kind, fingerprint(data), "superseded", data)


def verified_grant(release, saved):
    if not saved or saved.get("id") != standing.setting_id(release) or saved.get("statement") != list(standing.STATEMENT):
        return False
    contents = {key: saved.get(key) for key in ("id", "terms", "statement", "granted_at")}
    return owner_auth.valid(saved.get("owner_proof"), "standing", saved["id"], contents)


def standing_approval(db, target, release, grant=None, revoke=False):
    """Show, grant or revoke the owner's standing approval. Granting needs the confirmation of the exact statement and
    terms shown, so it cannot be given without having been displayed for the current terms."""
    identifier = standing.setting_id(release)
    saved = saved_setting(db, identifier)
    if revoke:
        if saved:
            preserve_approval(db, release, "standing", saved)
            with db:
                db.execute("DELETE FROM settings WHERE id=?", (identifier,))
        return {"state": "revoked" if saved else "off", "app": release["app"], "platform": release["platform"]}
    problem = standing.cannot_grant(target, release)
    terms = standing.terms(target, release)
    confirmation = fingerprint([identifier, standing.STATEMENT, terms])
    if grant is not None:
        if problem:
            raise ValueError(problem)
        if grant != confirmation:
            raise ValueError("表示した文面と条件が、いまの内容と一致しません。表示し直して本人に確認してください。")
        updated = {"id": identifier, "terms": terms, "statement": list(standing.STATEMENT), "granted_at": now()}
        updated["owner_proof"] = owner_auth.authorize("standing", identifier, updated)
        preserve_approval(db, release, "standing", saved)
        save_config(db, "settings", updated)
        saved = updated
    verified = bool(saved and verified_grant(release, saved))
    current = verified and saved["terms"] == terms and not problem
    return {"state": "on" if current else "void" if saved else "off", "app": release["app"], "platform": release["platform"],
            "statement": list(standing.STATEMENT), "terms": {standing.TERMS[key]: value for key, value in terms.items()},
            **({"granted_at": saved["granted_at"]} if saved else {}),
            **({"message": owner_auth.RENEW} if saved and not verified else {}),
            **({"problem": problem} if problem else {"confirmation": confirmation} if not current else {})}


def listing_draft_digest(target, keys, images):
    return fingerprint([readback_scope(target), keys["metadata"], images])


def saved_listing_draft(db, target, release, keys, images):
    """The record of the last `draft` that saved the current listing, or None. `required` names what it could not send."""
    digest_now = listing_draft_digest(target, keys, images)
    row = next((row for row in history(db, release, "listing-draft") if row["digest"] == digest_now), None)
    return json.loads(row["data"]) if row else None


# What `draft` could not put on the App Store draft, in the person's words: (what it is, how it gets there). No value and
# no variable name is written here. The review contact and the sign-in are typed on App Store Connect itself; `draft` reads
# afterwards that they are there. The rest is answered in Launch Tower and sent by the next `draft`.
DRAFT_LEFT = {
    "review_contact": ("審査の連絡先（氏名・電話番号・メールアドレス）",
                       "App Store Connectでこのバージョンの「App Reviewに関する情報」を開き、連絡先を入力して保存する。"),
    "review_signin": ("審査用のサインイン情報",
                      "App Store Connectでこのバージョンの「App Reviewに関する情報」を開き、サインインが必要と選んで、"
                      "審査用のユーザ名とパスワードを入力して保存する。"),
    "review_signin_undecided": ("審査でサインインが要るかどうか", "このアプリの残りの質問で「審査での特別なアクセス」に答える。"),
    "age_rating": ("年齢制限の回答", "このアプリの残りの質問で、対象年齢・広告・利用者の投稿・当てはまる内容に答える。"
                   "当てはまる内容・利用者の投稿・子ども向けの指定があるときは、年齢制限の回答を掲載原稿フォルダの "
                   "apple_declarations.json（ageRating）に書く。App Store Connectで直接答えたときは、ここでは読み直せないので、"
                   "この項目は残ったまま、審査への提出の承認へ進める。"),
    "categories": ("App Storeのカテゴリ", "このアプリの残りの質問で「App Storeのカテゴリ」に答える。"),
    "content_rights": ("コンテンツの権利の回答", "このアプリの残りの質問で「掲載・配信するコンテンツの権利」に答える。"),
    "copyright": ("著作権表示", "このアプリの残りの質問で「著作権表示の権利者名」に答える。"),
    "version_terms": ("公開方法", "このバージョンの公開方法（手動か自動か）を決める。"),
    "price": ("価格", "このバージョンの価格を決める。有料のときは、このアプリの残りの質問で「基準の国」にも答える。"),
}
# Declared on the store's own screen when documents are needed, so it never keeps the draft open (see listing_verified).
DRAFT_LEFT_ELSEWHERE = {"export_compliance"}


def draft_left(required, signin_undecided=False):
    """The required items a `draft` did not send, as [{"item", "title", "how"}] in the person's words. `required` is the
    list the ledger keeps (item codes). Nothing here carries a value."""
    rows = []
    for item in required or ():
        if item in DRAFT_LEFT_ELSEWHERE:
            continue
        key = "review_signin_undecided" if item == "review_signin" and signin_undecided else item
        title, how = DRAFT_LEFT.get(key, (item, "このバージョンの設定で、この項目を決める。"))
        rows.append({"item": item, "title": title, "how": how})
    return rows


def draft_left_message(left):
    """One sentence for a result or a progress row: what is not on the store draft yet and how it gets there."""
    if not left:
        return ""
    return ("掲載の下書きは一部だけ保存しました。まだストアに入っていない項目があります: " + "、".join(row["title"] for row in left)
            + "。" + " ".join(dict.fromkeys(row["how"] for row in left)) + DRAFT_AGAIN)


# What a store step answered, in one sentence. The Mac app shows it instead of the raw answer; a state that is not listed
# gets no sentence, and the raw answer stays as it was.
STORE_RESULT = {
    ("upload-build", "processing"): "ビルドを送信しました。Appleの処理が終わるのを待っています。審査には出していません。",
    ("upload-build", "build_verified"): "ビルドがこのバージョンに結び付いたことを、ストアで確かめました。審査には出していません。",
    ("draft", "draft_verified"): "掲載の下書きを保存し、ストアから読み戻して確かめました。審査には出していません。",
    ("draft", "uncommitted_edit_verified"): "Playの編集に内容を入れて、検証しました。確定も送信もしていません。",
    ("draft", "console_required"): "ストアには何も送っていません。この内容をPlay Consoleの画面と見比べてください。",
    ("review-draft", "verified"): "審査用の下書きに、このバージョンを入れました。審査への提出はしていません。",
}


def store_result_message(command, state, left=()):
    """The sentence for a `draft`, `upload-build` or `review-draft` answer, or "" for a state without one."""
    if command == "draft" and left:
        return draft_left_message(left) + "審査には出していません。"
    return STORE_RESULT.get((command, state), "")


# The audits that follow the whole app tree. Each has to pass again before anything is sent, so an approval does not hang
# on them: a README edit changes their keys and nothing of what is submitted.
AUDIT_KEYS = {"source", "build_preflight", "finding_review"}


def saved_approvals(db, release, action):
    """The approvals of this action that were saved and not withdrawn, newest first."""
    return [row for row in history(db, release, "authorization-" + action) if row["state"] == "approved"]


APPROVAL_SAVED = {
    "submit": "承認を保存しました。まだ審査には提出していません。保存した承認は、この内容のまま審査に提出するときに使います"
              "（ストアまで進める操作を、審査への提出まで含めて始めたときも使います）。内容が変わると使えなくなります。"
              "使う前なら取り消せます。",
    "publish": "承認を保存しました。まだ公開していません。保存した承認は、この内容のまま公開するときに使います。"
               "内容が変わると使えなくなります。使う前なら取り消せます。",
}


def withdraw_approval(db, release, action):
    """Withdraw every saved approval of this action for this version. Nothing is sent to a store and no request that was
    already made is undone. The rows stay in the ledger as `withdrawn`, so what was approved can still be read."""
    saved = saved_approvals(db, release, action)
    what = "審査への提出" if action == "submit" else "公開"
    if not saved:
        return {"state": "no_saved_approval", "withdrawn": 0,
                "message": f"取り消す承認はありません。このバージョンの{what}の承認は保存されていません。"}
    stamp = now()
    for row in saved:
        save_operation(db, release, "authorization-" + action, row["digest"], "withdrawn",
                       {**json.loads(row["data"]), "withdrawn_at": stamp})
    return {"state": "approval_withdrawn", "withdrawn": len(saved),
            "message": f"保存した{what}の承認を取り消しました。ストアには何も送っていません。"
                       "すでに送った操作は取り消されません。もう一度進めるときは、確認票を読んで承認し直してください。"}


# Taking an approval back is the owner saying "not this version". The standing approval would send the same version
# with no question, so it is kept from this version until the owner approves the version again or grants the standing
# approval again. Other versions of the app are not touched.
WITHDRAWN_HOLDS = ("このバージョンの審査への提出の承認を取り消してあります。確認票を読んで承認し直すか、"
                   "事前承認を与え直すまで、このバージョンは事前承認では提出しません。")
WITHDRAWN_STANDING_NOTE = ("このアプリの事前承認は有効なままです。ただし、このバージョンは、承認し直すか事前承認を与え直すまで、"
                           "事前承認では提出しません。ほかのバージョンには事前承認が使われます。"
                           "事前承認そのものをやめるときは `standing-approval <バージョンのID> --revoke` を使います。")


def withdrawal_holds(db, release, action, granted_at):
    """Whether the newest thing the owner said about this version's approval is that it is withdrawn, after the standing
    approval was granted. A later approval of the version, or granting the standing approval again, ends it."""
    rows = history(db, release, "authorization-" + action)
    return bool(rows) and rows[0]["state"] == "withdrawn" and rows[0]["time"] > (granted_at or "")


# What reads the app's folder, the listing folder or the pictures. They go on changing for the next version while the store
# holds the submitted one. The device, the account and QA records are tied to the build itself and are not listed.
SUBMITTED_CHECKS = {"source", "build_preflight", "metadata", "declarations", "checklist", "storefront", "screenshots",
                    "update_readiness"}


def cover_submitted(db, release, state, keys, remote):
    """Keep the checks that the submission of this very build passed, while the approved build waits for the release.

    Submitting needs every check, so what is out of date afterwards is a local folder that moved on, not the build Apple
    approved. Only a missing or out-of-date record is covered. A problem that was observed (blocked), another artifact,
    and changed terms or declared answers still stop the publication, which needs its own approval by the owner."""
    if (release["platform"] == "android" or remote.get("outcome") != "observed" or remote.get("build") != release["build"]
            or remote.get("state") != "PENDING_DEVELOPER_RELEASE"):
        return
    sent = next((row for row in history(db, release, "submit") if row["state"] in ("requested", "received")), None)
    checks = state["checks"]
    artifact = next((item for item in checks if item["name"] == "artifact"), {})
    if not sent or artifact.get("state") != "pass":
        return
    summary = json.loads(sent["data"])
    if (summary.get("evidence", {}).get("publication") != keys["publication"]  # the store, the price, the regions, the way out
            or summary.get("answers_sha256") != state.get("answers_sha256") or summary.get("artifact_sha256") != artifact.get("sha256")):
        return
    # A problem confirmed in the submitted build after it was sent is not hidden by an audit that is merely out of date.
    found = any(json.loads(row["data"]).get("decision", {}).get("outcome") == "confirmed_issue" for row in db.execute(
        "SELECT data FROM evidence WHERE release=? AND name LIKE 'finding-%' AND time>?", (release["id"], sent["time"])))
    for item in checks:
        if item["name"] == "source" and found:
            continue
        if item["name"] in SUBMITTED_CHECKS and item["state"] in ("pending", "stale"):
            item["submitted_at"] = sent["time"]
            item["message"] = ("提出した時に確認済みです。そのあと手元のソースか原稿が変わりましたが、"
                               "公開するのは提出した時と同じ成果物です。\n" + item["message"])


def approved_view(db, release, action, summary, sections):
    """What an approval is tied to: the summary without what a new reading or an audit of the same build changes."""
    before = summary["before"]
    return {**{key: value for key, value in summary.items() if key != "approval_packet_sha256"},
            "before": {key: before.get(key) for key in ("app", "platform", "version_id", "build", "build_id", "release_type")},
            "evidence": {key: value for key, value in summary["evidence"].items() if key not in AUDIT_KEYS},
            "approved_packet_sha256": fingerprint(approved_sections(sections)),
            # An approval ends with the submission it was for, even when nothing else changed after a rejection.
            "returned": sum(row["state"] == "closed_by_rejection" for row in history(db, release, action))}


# How long a request without an answer is left alone before the store's "not sent" is believed. Launch Tower's own margin:
# Apple states no time. Sending again names the same review submission, so it cannot create a second one.
RESEND_AFTER = timedelta(minutes=10)
# The same for a build, by how the Transporter run ended. The run itself is cut off after an hour, and Apple's help names
# 24 hours in processing as the point where something may be wrong (view-builds-and-metadata, read 2026-12-16).
UPLOAD_AGAIN_AFTER = {"requested": timedelta(hours=24)}
UPLOAD_CUT_OFF = timedelta(hours=1)


def earlier_upload(db, release, adapter, platform, row):
    """What became of an earlier upload of this build that shows no build in the store. Returns `processing` while Apple
    has it and `resend` when it never arrived. Raises when Apple refused it, or while it is too early to tell."""
    seen = apple_results.build_upload(adapter, release, platform)
    if seen["lookup"] == "unconfirmed":
        raise ValueError("前回の投入がAppleに届いたかを読み取れません。App Store Connectのビルドのアップロード欄を確認してください。")
    if seen.get("state") in ("PROCESSING", "COMPLETE"):
        return "processing"
    if seen.get("state") == "FAILED" and row["state"] != "failed":
        save_operation(db, release, "upload-build", row["digest"], "failed", {"upload": seen["id"]})
        reasons = "／".join(" ".join(filter(None, (item["code"], item["description"]))) for item in seen["errors"])
        raise ValueError("Appleがこのビルドを受け付けませんでした。" + (f"理由: {reasons}。" if reasons else "理由はApp Store Connectで確認してください。")
                         + "直してビルドし直せば、同じビルド番号で投入できます。")
    if row["state"] == "failed":
        return "resend"
    left = (datetime.fromisoformat(row["time"]) + UPLOAD_AGAIN_AFTER.get(row["state"], UPLOAD_CUT_OFF) - datetime.now(timezone.utc))
    if left > timedelta(0):
        raise ValueError(f"前回の投入は、まだAppleに届いたと確認できません。反映の遅れと区別するため、あと{int(left.total_seconds() // 60) + 1}分待ってから"
                         "同じ操作をやり直してください。届いていなければ、同じビルドを投入し直します。")
    return "resend"


def submission_outcome(adapter, details, remote):
    """The store's own word on an earlier submit request, or None when the adapter has none. `draft`: it was not sent."""
    read = getattr(adapter, "submission_outcome", None)
    # Google Play names a release by its track and has no version ID.
    return read(details, remote.get("version_id")) if read and (remote.get("version_id") or remote.get("track")) else None


def never_sent(row, details, remote, outcome):
    """True when the store still holds the submission as a draft, unchanged, long enough after the request.
    Raises while it is too early to tell."""
    from stores import StoreError
    before = details.get("before") or {}
    if outcome != "draft" or any(before.get(key) != remote.get(key) for key in ("app", "version_id", "build")):
        return False
    left = datetime.fromisoformat(row["time"]) + RESEND_AFTER - datetime.now(timezone.utc)
    if left > timedelta(0):
        raise StoreError(f"応答を受け取れず、ストアにはまだ反映されていません。反映の遅れと区別するため、あと{int(left.total_seconds() // 60) + 1}分待ってから"
                         "同じ操作をやり直してください。反映されないままなら、同じ承認で送り直します。")
    return True


def rejected_since(action, details, remote, release, outcome=None):
    """True when the store shows this same version rejected, so an earlier submit request of it has ended."""
    before = details.get("before") or {}
    if before.get("state") in REVIEW_REJECTED and outcome not in ("rejected", "ended"):
        # It was sent from a rejected state, so that state alone does not tell a new rejection from a late update.
        return False
    if action != "submit" or remote.get("state") not in REVIEW_REJECTED:
        return False
    if before.get("version_id") and remote.get("version_id") and before["version_id"] != remote["version_id"]:
        return False
    return not remote.get("build") or str(remote["build"]) == str(release["build"])


def apple_regions(territories):
    by_id = {identifier: code for code, identifier in standing.ISO3.items()}
    if not territories or any(item not in by_id for item in territories):
        raise ValueError("Appleの全配信地域を二文字コードに対応づけられません。公式画面で地域を確認してください。")
    return sorted({by_id[item] for item in territories})


def publication_plan(db, target, release, conditions, previous, live=None):
    """Keep the observed storefront list independent of the release terms. Never silently narrow a previous check."""
    excluded = release.get("region_excludes", [])
    worldwide = release.get("region_scope") == WORLDWIDE
    named = release.get("regions", [])
    frozen = previous.get("regions") or []
    source, observed = "release", None
    regions = named
    issue = None
    if worldwide:
        source = "play_console" if target["platform"] == "android" else "app_store_connect"
        entry = conditions.get("regions" if source == "play_console" else "apple_territories", {})
        observed = entry.get("observed_at")
        value = entry.get("value")
        regions = []
        if live is not None:
            regions, observed = apple_regions(live), now()
        elif source == "app_store_connect" and frozen and (
                not entry or (previous.get("regions_observed_at") or "") >= (entry.get("unavailable_since") or observed or "")):
            regions, observed = frozen, previous.get("regions_observed_at")
        elif isinstance(value, list) and not entry.get("unavailable_since"):
            if source == "play_console":
                regions = sorted(set(value))
            elif value:
                try:
                    regions = apple_regions(value)
                except ValueError as exc:
                    issue = str(exc)
        if source == "app_store_connect":
            for action in ("publish", "submit"):
                sent = next((json.loads(row["data"]) for row in history(db, release, action)
                             if row["state"] in ("requested", "received")), {})
                if sent.get("store_territories") and sent.get("store_id") == target.get("store_id"):
                    try:
                        approved = apple_regions(sent["store_territories"])
                        if regions and regions != approved:
                            issue = "送信時と現在の配信地域が異なります。公式画面で地域を照合してください。"
                        if not regions and not entry:
                            regions, source = approved, "sent"
                    except ValueError as exc:
                        issue = str(exc)
                    break
        if (named and regions != named) or (frozen and regions and regions != frozen):
            issue = "前回の確認対象とストアの国一覧が異なります。全対象国を再照合してください。"
        if not regions:
            issue = issue or "配信対象国は未確定です。ストアの配信地域を読み戻してください。"
    if set(regions) & set(excluded):
        issue = "除外予定の国がストアで選択されています。配信地域を確認してください。"
    rows = dict(previous.get("countries", {}))
    for code in excluded:
        rows[code] = {"state": "excluded"}
    for code in regions:
        rows.setdefault(code, {"state": "pending"})
    return {"regions": regions, "countries": rows, "region_source": source, "regions_observed_at": observed,
            "worldwide": worldwide, "issue": issue}


def publication_input(db, target, release, digest, adapter=None):
    if release["track"] != "production":
        raise ValueError("公開の確認は本番配信の版で行ってください。")
    previous = observe(db, release, "publication", digest, "")
    live = adapter.configured_territories() if adapter and release.get("region_scope") == WORLDWIDE else None
    plan = publication_plan(db, target, release, saved_conditions(db, target, release), previous, live)
    if plan["issue"] or not plan["regions"]:
        raise ValueError(plan["issue"] or "公開状況を照会する前に配信地域を登録してください。")
    return plan


def save_publication(db, target, release, digest, plan, source, remote, *, storefronts=None, problem=None, proof=None):
    missing = [code for code in plan["regions"] if plan["countries"][code]["state"] != "confirmed"]
    passed = bool(plan["regions"]) and not (missing or problem or plan["issue"])
    message = problem or (f"入手を未確認の地域（残り{len(missing)}件）: {', '.join(missing)}。" if missing else
                          f"全{len(plan['regions'])}地域で版 {release['version']} の公開を確認しました。")
    data = {**plan, **(proof or {"checked_by": "automatic", "checked_at": now()}), "message": message, "source": source, "remote": remote, "target": readback_scope(target)}
    if storefronts is not None:
        data["storefronts"] = storefronts
    record(db, release, "publication", digest, "pass" if passed else "blocked", data)
    return {"state": "verified" if passed else "unconfirmed", **data}


def review_summary(db, release, sections, baseline):
    """Summarize the local packet only. Live terms are read again before approval."""
    fields = next(item["rows"] for item in sections if item["id"] == "release")
    values = {row["label"]: row["value"] for row in fields}
    rows = [{"label": "提出先", "value": values["対象"].removesuffix(" · production")},
            {"label": "予定地域", "value": values["予定地域"]},
            {"label": "価格", "value": "無料" if values["価格"] == "free" else values["価格"]},
            {"label": "公開方式", "value": values["公開方式"]}]
    effect = next(row["value"] for item in sections if item["id"] == "store"
                  for row in item["rows"] if row["label"] == "操作")
    if release.get("publication") == "manual" and release["platform"] != "android":
        effect = "審査に通った後、公開には別の承認が必要です。"
    approvals = saved_approvals(db, release, "submit")
    prior = json.loads(approvals[0]["data"]).get("sections") if approvals else None
    if prior:
        source = "前回の承認"
    else:
        prior = baseline.get("sections")
        source = "保存した比較基準" if prior else None

    def local(items):
        return approved_sections([item for item in items if item["id"] != "live_terms"])

    return {"rows": rows, "effect": effect, "source": source,
            "changes": changes_since(local(prior), local(sections)) if prior else []}
