#!/usr/bin/env python3
"""Shared local Launch Tower workflow for the CLI and the macOS app."""
import argparse
import functools
import json
import os
import re
import shutil
import signal
import sqlite3
import stat
import subprocess
import sys
import time
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from pathlib import Path

import appleauth
import apple_screen
import claims
import envnames
import ledger_backup
from assets import EMPTY_PACK, inspect_images
from approval import approved_sections, changes_since, comparable_sections, packet_sections, section
from buildlog import BuildLog, secret_values
from builds import (DIGEST_SETTLED_NS, NO_GIT, BuildStopped, aab_certificates, build_commands, build_host, declaration_source, digest, file_identity, git_source, lock, wait_for_host,
                    manifest_digest, run, tree_digest)
from intake import (
    play_console_script, APP_DECLARATIONS, BASE, DECLARATIONS, REUSABLE, WORLDWIDE, apple_declarations, checklist,
    identity as intake_identity, open_questions, prefill, registration_matches, save_answers,
    unresolved as unanswered)
from preflight import (TOOL_NEXT, auth_checks, build_inputs, build_outputs, build_readiness, build_tool_problems,
                       capacity_checks, device_choices, device_inventory, local_checks, probe_store, signing_inputs,
                       tool_checks)
import owner_auth
import privacy_text
import standing
import storestate
import wording
from journey import ASKED, DECIDED
from readback import device_readback, store_readback
from requirements import CONDITIONS as STORE_CONDITIONS, console_source, production_access_blocked
from screenshot_sizes import PLATFORM_KINDS as APPLE_SCREENSHOT_PLATFORMS, report as size_report, required_gaps
from testing import latest_qa_issues, save_observation, test_progress, validate_invite
from workflow import (
    ACCEPT_RISK, acceptable_risks, cleared, manual_only, qa_coverage, CHECK_LABELS, NON_GATING,
    apple_build_step, decorate_steps, environment_steps, rejection_step, test_steps,
    workflows)
# These moved out of this file. They stay importable from here, where the commands and the tests look them up.
from ledger import (
    ROW_DAMAGED, VIEW_OPERATIONS, absolute, build_failure_note, carry_forward, database, encoded, fetch, fields_only, finding,
    fields_needed, fingerprint, history, id_range, migrate, now, observe, operation_statuses, published_record, read_json, record,
    record_build, release_defaults, save_config, save_operation, saved_setting, token)
from readings import (
    APPLE_RESULTS, ARTIFACT_CHECK_HOURS, VERSION_STATE_ITEMS, VIEW_HISTORY, account_reading_current,
    apple_results_phase, capture_history, conditions_report, link_filled_ids, managed_publishing, play_production,
    qa_gap_scope, readback_scope, recorded_target, save_artifact_check, save_conditions, save_readback,
    save_store_reading, saved_apple_results, saved_artifact_check, saved_conditions, saved_readbacks,
    store_state_inputs, store_state_report, store_state_scopes, testing_scope, uploaded_record)
from registration import (
    START_ARCHIVE, STORES, another_app, app_purchases, bundle_problem, carry_registered, check_start_files, find_registered,
    NOT_AN_OBJECT, internal_id_taken, open_start_drafts, profile_from, refuse_taken_id, replace_profile, save_targets,
    settings_by_hand, start_draft_row, start_files)
from submission import (
    OPEN_REQUEST, PLAY_REJECTED, approved_view, cover_submitted, discard_play_edits, earlier_upload, latest_rejection_note,
    listing_draft_digest, never_sent, play_return, publication_input, publication_plan, reconcile_requests,
    record_rejection_fix, rejected_since, rejection_fix, returned_submission, review_stage, review_summary,
    review_watch, save_publication, saved_listing_draft, standing_approval, submission_outcome, turn_fix,
    preserve_approval, verified_grant,
    APPROVAL_SAVED, WITHDRAWN_HOLDS, WITHDRAWN_STANDING_NOTE, draft_left, draft_left_message, saved_approvals,
    store_result_message, withdraw_approval, withdrawal_holds)
from cli_parser import APPLE_WAIT_LIMIT, GO_STORE_HELP, MANUAL, build_parser, workspace
from lazy import LazyModule as _LazyModule

glob = _LazyModule("glob")
plistlib = _LazyModule("plistlib")
traceback = _LazyModule("traceback")
app_preview = _LazyModule("app_preview")
workspace_migration = _LazyModule("workspace_migration")
apple_results = _LazyModule("apple_results")
creative_assets = _LazyModule("creative_assets")
android_capture = _LazyModule("android_capture")
device_capture = _LazyModule("device_capture")
device_import = _LazyModule("device_import")
composer = _LazyModule("compose")
feature_composer = _LazyModule("compose_feature")
osg_texts = _LazyModule("osg_texts")
policy_pages = _LazyModule("policy_pages")
store_lookup = _LazyModule("store_lookup")
fixplan = _LazyModule("fixplan")
solo = _LazyModule("solo")
pages = _LazyModule("pages")
catalog = _LazyModule("products")
guide = _LazyModule("start")
autopilot = _LazyModule("autopilot")
audit_text = _LazyModule("audit_text")
existing_listing = _LazyModule("existing_listing")
apple_signing = _LazyModule("apple_signing")
build_settings = _LazyModule("build_settings")
dependencies = _LazyModule("dependencies")
contacts = _LazyModule("contacts")
source_version = _LazyModule("source_version")
locale_check = _LazyModule("locale_check")
health_terms = _LazyModule("health_terms")
play_account = _LazyModule("play_account")
developer = _LazyModule("developer")
listing_copy = _LazyModule("listing_copy")
distribution = _LazyModule("regions")
testers = _LazyModule("testers")
locale_edit = _LazyModule("locale_edit")
uploads = _LazyModule("uploads")
updating = _LazyModule("update")


def resolve_jdk(*args, **kwargs):
    from jdk import resolve_jdk as _fn
    return _fn(*args, **kwargs)


def lead_times(*args, **kwargs):
    from leadtimes import lead_times as _fn
    return _fn(*args, **kwargs)


def suggestions(*args, **kwargs):
    from suggest import suggestions as _fn
    return _fn(*args, **kwargs)

ROOT = Path(__file__).resolve().parents[1]
# Launch Tower自身の検査ルール。変わると自動の監査（source）はやり直す。人の確認は消さず、記録の後に変わったことを
# 「見直しのおすすめ」として示すだけにする（rules_update）。
GUARD_RULES = {
    "agent-os/hooks/launchtower-guard.sh": "ソース監査のガード", "scripts/fleet-sweep.py": "監査結果の読み取り",
    "scripts/macos-source-audit.py": "macOSのソース監査", "scripts/android-target-sdk.py": "Androidの対象SDKの判定",
    "scripts/validate-privacy-manifest.py": "Privacy Manifestの検査", "scripts/deadline-checker.py": "規制の期限の判定",
    "data/regulatory-deadlines.json": "規制の期限データ", "scripts/guard-context.py": "ガードの前後関係の読み取り",
    "data/guard-purpose-strings.json": "ガードが見るパッケージの目的文字列の表",
}
LISTING_RULES = {"scripts/metadata-audit.py": "掲載原稿の監査", "data/listing-vocabulary.json": "掲載原稿の監査の語彙"}
# 入力の組み立てを変えた人の確認。変える前の入力で記録し、その入力が今も同じなら、新しい入力へ引き継ぐ（carry_forward）。
CARRIED = ("declaration_plan", "declarations", "checklist")
REGISTRATION_CHANGED = ("ストア登録先が変わりました。対象版の配信設定を再登録してください。"
                        "ストア側のIDが消えたか変わったときは、先に `store-ids <アプリID>` で入れ直します。"
                        "そのうえで版の設定を `release <設定ファイル>` で登録し直します。")
# `register <file>` replaces the profile as the file is written. What was added to the app afterwards (store IDs, the
# account kind, languages, later answers) is not in that file, so it leaves the ledger: the result names it.
REGISTER_REPLACES = ("register は設定ファイルの内容で丸ごと置き換えます。登録の後で足したストア側のID・アカウントの種類・言語は"
                     "設定ファイルに無いので、register の後に store-ids・play-account・locales で入れ直してください"
                     "（外れた項目は register の結果の dropped に出ます）。")
DROPPED_NOTE = ("設定ファイルに無い項目を、保存してあった設定から外しました（dropped）。要る項目は store-ids・play-account・locales で"
                "入れ直すか、設定ファイルに書いて register をやり直してください。入れ直すまで、対象のバージョンは"
                "「ストア登録先が変わりました」で止まることがあります。")


def dropped_by(old, new):
    """What a saved profile holds and the profile that replaces it does not, as `platform.key` (a whole store as its name)."""
    gone = []
    for platform, target in old.get("targets", {}).items():
        now = new["targets"].get(platform)
        if now is None:
            gone.append(platform)
            continue
        gone += [f"{platform}.{key}" for key in target if key not in now and key not in ("platform", "ids_filled")]
        gone += [f"{platform}.declarations.{key}" for key in target.get("declarations") or {}
                 if "declarations" in now and key not in now["declarations"]]
    return sorted(gone)


# Who hears which part of a long command has started. Set only while the worker runs a request that asked for it
# (serve_worker); a one-shot run has nobody listening.
LISTENER = None
# The parts `announce` names. The Mac app has a short working word for each (`SimpleStatus.stageTitle`); a name it does not
# know keeps the word of the whole command, so a new one works before it has words.
STAGES = ("update_diff", "audit_wait", "release_checks", "store", "device", "build_wait", "memory_wait", "build", "source", "build_preflight", "metadata", "qa", "registered_qa",
          "local_draft", "publication", "upload_build", "apple_draft", "review_draft", "play_edit", "approval")


def announce(stage, release=None):
    """Say which part of a long command starts now (the check, task or step name). It is for the screen only: it changes
    nothing the command does or returns, and a listener that is gone is not an error of the command."""
    if LISTENER is not None:
        try:
            LISTENER(stage, release["id"] if release else None)
        except (OSError, ValueError):
            pass


def release_from(source, profile, value):
    fields_only(value, "app platform version build track pack artifact artifact_pattern metadata regions region_scope region_excludes price purchases publication first test_plan update play_track")
    fields_needed(value, "app platform version build", "版の設定")
    if value["app"] != profile["id"]:
        raise ValueError("配信設定のアプリが一致しません。")
    if value["platform"] not in profile["targets"]:
        raise ValueError(f"版の設定の platform が、このアプリの対象にありません。登録済みの対象: {'、'.join(sorted(profile['targets']))}")
    for name in ("metadata", "pack", "artifact", "artifact_pattern"):
        if value.get(name) is not None and not isinstance(value[name], str):
            raise ValueError(f"版の設定の {name} には、場所を文字列で指定してください。")
    target = profile["targets"][value["platform"]]
    version, build = token(value["version"]), token(value["build"])
    track = token(value.get("track", "production"))
    if target["platform"] != "android" and track != "production":
        raise ValueError("Appleのストア配信案件はproductionを指定してください。")
    if "play_track" in value and (track != "closed" or not isinstance(value["play_track"], str)
                                  or not re.fullmatch(r"[^\s/?#%]{1,50}", value["play_track"])):
        raise ValueError("play_track には、クローズドテストの版で、Play APIでのトラック名を指定してください。")
    for name in ("first", "purchases"):
        if name in value and type(value[name]) is not bool:
            raise ValueError("初回・支援購入には true または false を指定してください。")
    if value.get("publication") not in (None, "manual", "automatic"):
        raise ValueError("公開方式を確認してください。")
    if "test_plan" in value:
        plan = value["test_plan"]
        if (not isinstance(plan, dict) or not plan or
                (value["platform"] != "ios" and (value["platform"] != "android" or track == "production")) or
                any(not isinstance(device, str) or not device.strip() or device != device.strip() or
                    not isinstance(operations, list) or not operations or
                    any(not isinstance(operation, str) or not operation.strip() or operation != operation.strip()
                        for operation in operations) or len(set(operations)) != len(operations)
                    for device, operations in plan.items())):
            raise ValueError("test_plan には端末名と重複のない操作名の配列を指定してください。")
        for device, operations in plan.items():
            privacy_text.refuse(device, "端末名")
            for operation in operations:
                privacy_text.refuse(operation, "操作名")
    if "update" in value:
        if value.get("first") is True or track != "production":
            raise ValueError("update は公開中アプリの本番案件（first は false）に指定してください。")
        value.update(update=updating.settings(value["update"]), first=False)
    regions = value.get("regions", [])
    if not isinstance(regions, list) or any(not isinstance(region, str) or not re.fullmatch(r"[A-Z]{2}", region)
                                            for region in regions):
        raise ValueError("配信地域には二文字の地域コードを指定してください。")
    region_scope = value.pop("region_scope", None)
    if region_scope is not None:
        if region_scope != WORLDWIDE or track == "internal":
            raise ValueError("全世界配信は、内部テスト以外の案件の region_scope に worldwide を指定してください。")
        value["region_scope"] = region_scope
    excluded = value.pop("region_excludes", None)
    if excluded is not None:
        if (region_scope is None or not isinstance(excluded, list)
                or any(not isinstance(c, str) or not re.fullmatch(r"[A-Z]{2}", c) for c in excluded)):
            raise ValueError("region_excludes は region_scope が worldwide の案件に、二文字の地域コードの配列で指定してください。")
        if excluded:
            value["region_excludes"] = sorted(set(excluded))
    value["regions"] = sorted(set(regions))
    for name in ("pack", "artifact", "artifact_pattern", "metadata"):
        value[name] = absolute(source.parent, value.get(name))
    value.update(version=version, build=build, track=track,
                 id="/".join((value["app"], value["platform"], version, build, track)))
    return value


def profile_repo(db, release_id):
    return fetch(db, "profiles", fetch(db, "releases", release_id)["app"])["repo"]


def account_restriction(release, target):
    """The Play account kind against the saved `regulated` answer, for Android releases only."""
    if release["platform"] != "android":
        return None
    values = {item["key"]: item["value"] for item in checklist(release, target)["fields"]}
    regulated = values.get("regulated") or (target.get("declarations") or {}).get("regulated")
    return play_account.assess(target.get("play_account"), regulated)


def account_field(release, target):
    restriction = account_restriction(release, target)
    return {"play_account_restriction": restriction} if restriction and restriction["state"] != "ok" else {}


def rule_digests():
    labels = {**GUARD_RULES, **LISTING_RULES}
    missing = [name for name in labels if not (ROOT / name).is_file()]
    if missing:
        # 欠けた規則では監査も記録の照合もできない。生の OSError ではなく、何が欠けて何をすればよいかを示す。
        names = "、".join(f"{labels[name]}（{name}）" for name in missing)
        raise ValueError(f"Launch Towerの検査ルールが見つかりません: {names}。インストールが不完全です。"
                         "アプリを入れ直すか、リポジトリから実行してください。")
    return {name: digest(ROOT / name) for name in labels}


def contexts(profile, target, release, source, images, artifact, *, declared=None, rules=None):
    """The inputs each piece of evidence is bound to. A change to any of them turns that evidence stale.

    Automatic audits (source, build_preflight, metadata, qa) are cheap to run again, so they follow the whole app tree
    and Launch Tower's own rules. What a person confirmed follows only what the confirmation is about: the declarations
    follow the files a declaration can depend on (`declared`, builds.declaration_source) and the artifact's packaged
    privacy manifests or target SDK, not README edits, code or untracked notes; the checklist follows those, the signed
    artifact, the listing and the release terms, not Launch Tower's rules. Without `declared` the whole tree is used."""
    return context_keys(profile, target, release, source, images, artifact, declared=declared, rules=rules)[0]


def readiness_input(repo):
    """The guard also reads local, potentially gitignored evidence and checks its age."""
    path = Path(repo) / ".app-review-readiness.json"
    required = os.environ.get("APP_STORE_GUARD_REQUIRE_READINESS") == "1"
    try:
        info = path.stat()
    except FileNotFoundError:
        if not path.is_symlink() and not required:
            return None
        return [required, "broken" if path.is_symlink() else "missing"]
    except OSError:
        return [required, "unreadable"]
    return [required, datetime.now().date().isoformat(), info.st_dev, info.st_ino,
            info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns]


def declared_answers(release, target):
    return {item["key"]: item["value"] for item in checklist(release, target)["fields"]
            if item["key"] not in (*BASE, "test_plan") and (
                item["state"] == "saved" and release.get("intake")
                or item["state"] == "prefilled" and item["key"] in DECLARATIONS)
            } if release.get("intake") or target.get("declarations") else {}


def context_keys(profile, target, release, source, images, artifact, *, declared=None, rules=None):
    """(keys, legacy): `legacy` holds, for the evidence in CARRIED, the key the inputs used before gave."""
    identity = [target["platform"], target["bundle"], release["version"], release["build"], release["track"]]
    def store_ids(named):
        ids = [identity, named.get("store_id"), named.get("provider"), named.get("auth_env")]
        if "play_console_app_id" in named:
            ids.extend([named["play_console_developer_id"], named["play_console_app_id"]])
        return ids
    store = store_ids(recorded_target(target))
    local_metadata = release.get("metadata")
    listing = tree_digest(Path(local_metadata)) if local_metadata and Path(local_metadata).is_dir() else None
    assets = [{key: value for key, value in image.items() if key != "path"} for image in images]
    terms = [release.get(key) for key in ("regions", "price", "purchases", "publication", "first")]
    if release.get("region_scope") == WORLDWIDE:
        terms.append(WORLDWIDE)
    if release.get("region_excludes"):
        terms.append(release["region_excludes"])
    artifact_digest = artifact.get("sha256")
    rules = rule_digests() if rules is None else rules
    guard_rules = [rules[name] for name in GUARD_RULES]
    listing_rules = [rules[name] for name in LISTING_RULES]
    declared = source if declared is None else declared
    # 申告に関わる成果物の中身。Appleは同梱のPrivacy Manifest、Androidは対象SDK（DTSDKNameはXcodeの版で変わるので使わない）。
    packaged = ({"sdk": artifact.get("sdk")} if target["platform"] == "android" else
                {"privacy_manifests": artifact.get("privacy_manifests")})
    source_rules = [identity, profile["repo"], source, guard_rules]
    readiness = readiness_input(profile["repo"])
    if readiness is not None:
        source_rules.append(readiness)
    if target["platform"] == "android":
        source_rules.extend([artifact_digest, artifact.get("sdk")])
    if target.get("privacy_manifest_sources"):
        source_rules.extend([target["privacy_manifest_sources"], artifact_digest])
    inputs = {
        "source": source_rules,
        "build_preflight": [identity, source, target.get("preflight")] +
                           ([target["java_home"]] if target.get("java_home") else []),
        "metadata": [identity, listing, target["locales"], listing_rules,
                     *(["review_notes"] if review_notes_required(target, release) else [])],
        "account": store_ids(target),  # This one confirms the IDs themselves, so a newly filled ID asks for it again.
        "declaration_plan": [store, declared, terms],
        "device": [identity, artifact_digest],
        "declarations": [store, declared, packaged, terms],
        "checklist": [store, declared, artifact_digest, assets, listing, terms],
        "storefront": [store, artifact_digest, assets, listing, terms],
        "qa": [identity, artifact_digest, target.get("qa_command")],
        "publication": [store, terms],
    }
    # 変える前の入力には、後から足したガードの補助は入っていなかった。
    recorded_rules = [rules[name] for name in GUARD_RULES if name != "scripts/guard-context.py"]
    legacy = {
        "declaration_plan": [store, source, terms],
        "declarations": [store, source, artifact_digest, terms],
        "checklist": [store, source, artifact_digest, assets, listing, terms, recorded_rules, listing_rules],
    }
    # 版に保存した回答と、`start` で答えて版にまだ保存していない申告の両方を、再確認の判定に入れる。
    answers = declared_answers(release, target)
    declarations = {key: answers[key] for key in DECLARATIONS if key in answers}
    for values in (inputs, legacy):
        if declarations:
            for name in ("declaration_plan", "declarations", "checklist"):
                values[name].append(declarations)
        if answers.get("supported_devices"):
            values["checklist"].append(answers["supported_devices"])
    if answers.get("supported_devices"):
        inputs["storefront"].append(answers["supported_devices"])
    return ({name: fingerprint(value) for name, value in inputs.items()},
            {name: fingerprint(value) for name, value in legacy.items()})


def rules_update(check, rules):
    """A recorded checklist stays valid when Launch Tower's rules change. Say so, and which rules changed, so the person can
    look again where it matters. The digests saved with the record are not shown."""
    recorded = check.pop("rules", None)
    if not isinstance(recorded, dict) or check["state"] not in ("pass", "blocked"):
        return
    labels = {**GUARD_RULES, **LISTING_RULES}
    changed = [labels.get(name, name) for name, value in rules.items() if recorded.get(name) != value]
    if changed:
        check["rules_updated"] = {"rules": changed, "message": (
            f"記録の後に、Launch Towerの確認ルールが更新されました（{'、'.join(dict.fromkeys(changed))}）。"
            "記録は有効なままです。この版に関係する変更か、提出前チェックリストを見直してください。")}


ARTIFACT_VERIFIER_FILES = ("delivery/builds.py", "delivery/build_settings.py", "delivery/jdk.py", "scripts/validate-privacy-manifest.py")


def artifact_signature(path):
    """What changes whenever the bytes can have changed: device, inode, size, mode, modification and change time of the
    file, or of every entry of an archive folder. The change time cannot be set back by a program."""
    def one(item):
        info = item.lstat()
        row = [info.st_dev, info.st_ino, info.st_size, info.st_mode, info.st_mtime_ns, info.st_ctime_ns]
        if stat.S_ISLNK(info.st_mode):
            # A link keeps its own times when the file it points to is rebuilt, so the target is read as well.
            try:
                real = item.stat()
                row += [real.st_dev, real.st_ino, real.st_size, real.st_mode, real.st_mtime_ns, real.st_ctime_ns]
            except OSError:
                row.append(None)
        return row
    real = path.resolve()
    if real.is_dir():
        return [str(real), one(path),
                *([item.relative_to(real).as_posix(), one(item)] for item in sorted(real.rglob("*")))]
    return [str(real), one(path)]


def artifact_settled(path):
    """False when a file was changed moments ago: a later write could still get the same times (see builds.digest)."""
    real = path.resolve()
    times = [value for item in (path, real, *(real.rglob("*") if real.is_dir() else ()))
             for info in (item.lstat(),) for value in (info.st_mtime_ns, info.st_ctime_ns)]
    return time.time_ns() - max(times) >= DIGEST_SETTLED_NS


def artifact_check_key(path, target, jdk, memo):
    """Everything the verification reads: the artifact, the whole store target, the JDK it uses (details) and Launch Tower's
    own verification code. Any change gives another key."""
    if "verifier" not in memo:
        memo["verifier"] = [digest(ROOT / name) for name in ARTIFACT_VERIFIER_FILES]
    return fingerprint([2, artifact_signature(path), target, jdk, memo["verifier"]])


def verified_identity(path, target, db=None, memo=None):
    """file_identity. A view (`memo` given) reads the record of an earlier full verification of the same bytes and
    settings; anything else verifies in full and records the result for the next view."""
    if db is None or not path.exists():
        return file_identity(path, target)
    if memo is None:
        artifact = file_identity(path, target)
        if artifact_settled(path):
            save_artifact_check(db, artifact_check_key(path, target, artifact.jdk, {}), artifact)
        return artifact
    jdk = None
    if target["platform"] == "android" and path.suffix == ".aab":
        import builds
        settings = json.dumps([target.get("java_home"), os.environ.get("JAVA_HOME"), os.environ.get("PATH")])
        known = memo.setdefault("jdk", {})
        if settings not in known:
            known[settings] = builds.resolve_jdk(target)
        jdk = known[settings]
    key = artifact_check_key(path, target, jdk.details() if jdk else None, memo)
    if saved := saved_artifact_check(db, key):
        return saved
    artifact = file_identity(path, target, jdk=jdk) if jdk else file_identity(path, target)
    if artifact_settled(path):
        save_artifact_check(db, key, artifact)
    return artifact


def artifact_status(target, release, db=None, memo=None):
    path = Path(release["artifact"]) if release.get("artifact") else None
    if db is not None and (path is None or not path.exists()) and (uploaded := uploaded_record(db, target, release)):
        # ストアに上げた記録はあるが、手元に成果物がない。未登録・失敗とは別の状態として出す。
        return finding("artifact", "no_local_copy",
                       "ストアに上げた記録はありますが、手元の成果物（控え）がありません。"
                       + (f"登録していた場所: {path}。" if path else "") + "再提出には同じ署名の成果物が要ります。",
                       category="decision", uploaded=uploaded)
    if not release.get("artifact"):
        return finding("artifact", "pending", "署名済み成果物を登録するかビルドしてください。")
    import zipfile
    try:
        path = Path(release["artifact"])
        if target["platform"] == "ios" and path.exists() and db is not None:
            try:
                row = db.execute("SELECT data FROM profiles WHERE id=?", (release["app"],)).fetchone()
            except sqlite3.Error:
                # No cache or profile. Full verification still refuses an unknown iOS declaration.
                row = None
                db = None
            if row:
                target = {**target, "ios_declarations": build_settings.ios_declarations(json.loads(row["data"])["repo"], target["bundle"])}
        artifact = verified_identity(path, target, db, memo)
        if (artifact.bundle, artifact.version, artifact.build) != (target["bundle"], release["version"], release["build"]):
            def shown(value):
                return str(value) if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,49}", str(value)) else "表示できません"
            identity = "アプリIDも異なります。" if artifact.bundle != target["bundle"] else ""
            raise ValueError("成果物のアプリID・版・ビルド番号が案件と一致しません。"
                             f"実物 {shown(artifact.version)}（ビルド {shown(artifact.build)}）。{identity}")
        manifests = {"privacy_manifests": artifact.manifests} if artifact.manifests else {}
        jdk = getattr(artifact, "jdk", None)
        jdk_detail = f"\nJDK: {jdk['home']}（Java {jdk['version']}、{jdk['architecture']}）" if jdk else ""
        return finding("artifact", "pass", "成果物の識別情報と署名を照合しました。" + jdk_detail,
                       sdk=artifact.sdk, sha256=artifact.sha256, format=path.suffix, **manifests,
                       **({"jdk": jdk} if jdk else {}))
    except (ValueError, OSError, zipfile.BadZipFile, subprocess.TimeoutExpired) as exc:
        message = str(exc) if type(exc) is ValueError else "成果物または検査ツールを確認してください。"
        return finding("artifact", "blocked", message)


def testing_status(db, target, release, scope, *, memo=None):
    invite = observe(db, release, "test-invite", scope, "").get("url")
    channel = "TestFlight" if target["platform"] == "ios" else f"Google Play · {release['track']}"
    fields = {item["key"]: item["value"] for item in checklist(release, target)["fields"]}
    decisions = []
    artifact = {}
    if release.get("qa_gaps"):
        # A view can use the same verification record as its artifact check, also for a linked test track.
        artifact = artifact_status(target, release, db, memo)
    if artifact.get("state") == "pass":
        valid_scope = qa_gap_scope(target, release, artifact)
        entries = {(entry["device"], entry["operation"]): entry for entry in release["qa_gaps"] if entry["scope"] == valid_scope}
        decisions = [{key: entry[key] for key in ("device", "operation", "note", "decided_at")} for entry in entries.values()]
    readbacks = saved_readbacks(db, target, release, include_history=False)
    progress = test_progress(db, release, scope, readbacks["identity_conflicts"])
    return {"coverage": qa_coverage(release, {**progress, "qa_decisions": decisions}),
            "channel": channel, "invite": invite, "qa_decisions": decisions, "handoff": {
        "version": release["version"], "build": release["build"], "url": invite,
        "method": fields.get("delivery_method"), "tester_roster": fields.get("tester_roster"),
        "message": f"{channel} · {release['version']}（ビルド {release['build']}）" + (f"\n{invite}" if invite else ""),
    }, **progress}


def record_qa_gap(db, target, release, args):
    scope = testing_scope(target, release)
    if scope is None or args.operation not in release.get("test_plan", {}).get(args.device, ()):
        raise ValueError("対象版のQA計画に登録された端末と操作を指定してください。")
    artifact = artifact_status(target, release, db)
    if artifact["state"] != "pass" or not args.note.strip():
        raise ValueError("署名済み成果物を照合し、本人判断と残るリスクを記録してください。")
    privacy_text.refuse(args.note, "本人判断のメモ")
    conflicts = saved_readbacks(db, target, release, include_history=False)["identity_conflicts"]
    current = test_progress(db, release, scope, conflicts)
    if any(item["device"] == args.device and item["operation"] == args.operation and item["outcome"] == "blocked"
           for item in [*current["stages"]["qa"], *latest_qa_issues(current)]):
        raise ValueError("実施時に失敗した操作は、対応して再検証してください。")
    decision_scope = qa_gap_scope(target, release, artifact)
    decisions = release.get("qa_gaps", [])
    decisions.append({"device": args.device, "operation": args.operation, "note": args.note.strip(),
                      "decided_at": now(), "scope": decision_scope})
    release["qa_gaps"] = decisions
    save_config(db, "releases", release)
    return testing_status(db, target, release, scope)


def testing_section(db, target, release, *, memo=None):
    scope = testing_scope(target, release)
    return {"testing": testing_status(db, target, release, scope, memo=memo)} if scope else {}


APPLE_WAIT_INTERVAL = 60


def read_apple_results(db, profile, release, phase=None, wait=0, *, sleep=None, clock=None):
    """Read Apple's processing of the build and, for production, App Review, and keep the result as evidence.
    Read-only. With `wait`, read again every minute while Apple is still processing, for at most that many seconds."""
    target = profile["targets"][release["platform"]]
    if release["platform"] not in ("ios", "macos"):
        raise ValueError("Appleの対象版を選んでください。")
    if not registration_matches(release, target):
        raise ValueError(REGISTRATION_CHANGED)
    if type(wait) is not int or not 0 <= wait <= APPLE_WAIT_LIMIT:
        raise ValueError(f"待つ時間は0から{APPLE_WAIT_LIMIT}秒の整数で指定してください。")
    phase = apple_results_phase(target, release, phase)
    sleep, clock = sleep or time.sleep, clock or time.monotonic
    deadline, readings = clock() + wait, 0
    # Transporterの送信を受け付けた直後は、ビルドがまだ一覧に現れないことがある。そのときだけ未確認も待つ。
    sent = any(row["state"] == "requested" for row in history(db, release, "upload-build"))
    while True:
        result = store_readback(target, release, phase)
        readings += 1
        results = save_store_reading(db, target, release, phase, result)
        if result["outcome"] != "observed" or not results or results.get("outcome") != "observed":
            message = result.get("message") or (results or {}).get("message") or "ビルド処理と審査の結果を読み取れません。"
            return {"state": "unconfirmed", "message": message, "readings": readings,
                    "previous": saved_apple_results(db, target, release),
                    "browser": [apple_results.BUILD_SCREEN] + ([apple_results.REVIEW_SCREEN] if phase == "production" else [])}
        stage = results["processing"]["stage"]
        remaining = deadline - clock()
        if remaining <= 0 or not (stage == "processing" or stage == "not_found" and sent):
            break
        sleep(min(APPLE_WAIT_INTERVAL, remaining))
    found = saved_apple_results(db, target, release)
    steps = []
    attached = phase == "production" and result.get("build") == release["build"] and result.get("build_state") == "VALID"
    if not attached and (task := apple_build_step(release, found, phase)):
        steps.append(task)
    if results.get("review", {}).get("stage") == "rejected":
        steps.append(rejection_step(release["id"], result.get("state"), found))
    return {"state": results["state"], "message": results["summary"], "phase": phase, "readings": readings,
            "observed_at": found["observed_at"], "processing": results["processing"],
            **({"review": results["review"]} if "review" in results else {}), "steps": steps}


# `start` の登録後に出す続きの案内。
REGISTERED_NEXT = "ストア画面でアプリを作ったら、その直後に `store-ids {app}` で不足しているIDと確認場所を表示し、`--values-json` で登録します（Play は開発者IDとアプリID。未登録だと `record-readback` が失敗します）。続きは `resume <ID>` と `kickoff <ID>` で進めます。"


def name_ids(db, args):
    """`start --name-ids`: the ID a naming rule gives for the draft in use. Read-only: nothing is saved."""
    if args.finish or args.register or getattr(args, "adopt_proposal", False):
        raise ValueError("--name-ids は、保存や登録の操作と一緒には使えません。")
    try:
        typed = json.loads(args.answers_json) if args.answers_json is not None else {}
    except ValueError:
        typed = None
    if not isinstance(typed, dict):
        raise ValueError("回答をJSONオブジェクトで指定してください。")
    draft = saved_setting(db, guide.DRAFT_ID) or {"answers": {}}
    return {"id_names": guide.name_ids(draft, args.name_ids, getattr(args, "name_base", None), getattr(args, "name_app", None),
                                       getattr(args, "name_field", None) or "bundle", typed)}


@contextmanager
def patient_lock(path, seconds=15):
    """`lock`, for work that is over in a moment: wait for the other one instead of refusing at once."""
    end = time.monotonic() + seconds
    while True:
        busy = ValueError("同じ操作が実行中です。状態を再表示してください。")
        held = lock(path, busy)
        try:
            held.__enter__()
            break
        except ValueError as exc:
            if exc is not busy or time.monotonic() >= end:
                raise
        time.sleep(0.1)
    try:
        yield
    finally:
        held.__exit__(None, None, None)


def refuse_unnamed_draft(active, archive, answers, args):
    """Two agents that add two apps share the draft in use. A command line answer that does not say its folder could land
    on the other app, so it is refused while another registration is open. The Mac app sends the revision it showed."""
    if (getattr(args, "screen", False) or getattr(args, "revision", None) is not None or "repo" in answers
            or getattr(args, "resume_draft", None) is not None or getattr(args, "new_draft", False)
            or getattr(args, "proposal_token", None) is not None or getattr(args, "confirm_files", None) is not None):
        return
    saves = (answers or args.finish or args.register or getattr(args, "adopt_proposal", False)
             or getattr(args, "accept_defaults", False) or getattr(args, "app_id", None) is not None)
    others = [item for item in archive.values() if not item.get("registered") and item.get("answers", {}).get("repo")]
    if saves and others and active and not active.get("registered") and active.get("answers", {}).get("repo"):
        raise ValueError("追加の途中のアプリが複数あります。別のアプリに答えを入れないように、--answers-json に repo（アプリのフォルダ）を"
                         f"含めて、もう一度実行してください。いま開いているのは {active['answers']['repo']} です。")


def start_session(folder, db, args):
    screen = getattr(args, "screen", False)
    active = saved_setting(db, guide.DRAFT_ID)
    revision = getattr(args, "revision", None)
    if revision is not None and revision != fingerprint(active):
        raise guide.DraftChanged("別の画面で途中の回答が変わりました。再表示して、対象のアプリと回答を確認してください。")
    archive_id = START_ARCHIVE
    archive = (saved_setting(db, archive_id) or {}).get("items", {})
    discard = discard_start_draft(folder, db, archive, args)
    draft = active
    if not draft or (draft.get("registered") and not (args.finish or args.register)):
        draft = {"id": guide.DRAFT_ID, "answers": {}, "quick": screen}
    resume = getattr(args, "resume_draft", None)
    switching = resume is not None or getattr(args, "new_draft", False)
    if switching:
        if resume is not None and resume not in archive:
            raise guide.DraftChanged("途中の回答の一覧を再表示して、選び直してください。")
        if draft["answers"] and not draft.get("registered"):
            archive[draft.get("session_id") or os.urandom(12).hex()] = draft
        draft = ({**archive.pop(resume), "session_id": resume} if resume is not None else
                 {"id": guide.DRAFT_ID, "answers": {}, "quick": screen})
    adopting = getattr(args, "adopt_proposal", False)
    resumed_title = None
    try:
        answers = json.loads(args.answers_json) if args.answers_json is not None else {}
    except ValueError:
        raise ValueError("回答をJSONオブジェクトで指定してください。") from None
    if not isinstance(answers, dict):
        raise ValueError("回答をJSONオブジェクトで指定してください。")
    refuse_unnamed_draft(active, archive, answers, args)
    old_repo = draft["answers"].get("repo")
    if ("repo" in answers and old_repo not in (None, guide.PENDING)
            and (new_repo := guide.clean("repo", answers["repo"], draft["answers"])) != old_repo):
        # フォルダを選んだだけの途中の回答は控えない（選び直すたびに増えるため）。ほかに答えがあれば控える。
        if set(draft["answers"]) - {"repo"}:
            archive[draft.get("session_id") or os.urandom(12).hex()] = draft
        # 同じフォルダの控えがあれば、新しく作らずにそれを再開する（いちばん新しいもの）。
        back = next((key for key in reversed(archive) if not archive[key].get("registered")
                     and archive[key].get("answers", {}).get("repo") == new_repo), None)
        draft = ({**archive.pop(back), "session_id": back} if back is not None else
                 {"id": guide.DRAFT_ID, "answers": {}, "quick": screen})
        if back is not None:
            resumed_title = start_draft_row(back, draft)["title"]
        switching = True
    if getattr(args, "app_id", None) is not None:
        draft = guide.choose_id(draft, args.app_id)
    if getattr(args, "quick", False) or getattr(args, "full", False):
        draft = {**draft, "quick": bool(getattr(args, "quick", False))}
    if getattr(args, "accept_defaults", False):
        answers = {**guide.default_answers(draft), **answers}
    if adopting:
        draft = guide.adopt(draft, answers, fingerprint=getattr(args, "proposal_token", None),
                            known=screen_candidates(db, draft))
    elif answers or args.answers_json is not None:
        draft = guide.update(draft, answers)
    if switching or (draft != active and (screen or draft["answers"] or getattr(args, "quick", False) or getattr(args, "full", False))):
        draft = {**draft, "revision": os.urandom(12).hex()}
        with db:
            for value in ([{"id": archive_id, "items": archive}, draft] if switching else [draft]):
                db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (value["id"], encoded(value)))
    values = draft["answers"]
    report = guide.report(draft, screen, screen_candidates(db, draft))
    if screen and getattr(args, "check_source", False) and values.get("repo") not in (None, guide.PENDING):
        report["source"] = guide.source_state(values["repo"])
    app = guide.app_id(values)
    report.update(repo_path=values.get("repo"), internal_id=app or None,
                  drafts=[start_draft_row(key, item) for key, item in archive.items()], **discard)
    if added := registered_here(db, values.get("repo")):
        report["registered_apps"] = added
    if resumed_title is not None:
        report["resumed_note"] = f"このフォルダで前に答えた途中の回答（{resumed_title}）を再開しました。"
    confirmation = getattr(args, "confirm_files", None)
    created = []
    if report["state"] == "ready" or args.finish:
        app, profile, releases = guide.files(values)
        target = folder / "starts" / app
        if taken := internal_id_taken(db, folder, app, profile):
            row = db.execute("SELECT data FROM profiles WHERE id=?", (app,)).fetchone()
            try:
                other = json.loads(row["data"]) if row else read_json(target / "profile.json")
            except ValueError:
                other = {}
            report["id_conflict"] = f"{app} は{taken}が使用中です。"
            if isinstance(other, dict):
                report["id_conflict"] += f' {other.get("name", "")} {other.get("repo", "")}'
        else:
            report.update(start_files(folder, draft)[1])
            saved = db.execute("SELECT data FROM profiles WHERE id=?", (app,)).fetchone()
            # Said on the sheet that shows the files, before `--register` refuses it.
            report.update(dropped_stores(json.loads(saved["data"]), profile) if saved else {})
        if args.finish:
            refuse_taken_id(db, folder, app, profile)
            check_start_files(folder, draft, confirmation)
            draft, app, target, _, created = write_start_files(folder, db, draft)
            report.pop("file_token", None)
            report["file_changes"] = []
        if draft.get("written") and (args.finish or report["state"] == "ready"):
            report.update(state="files_ready", folder=str(target), files=["profile.json", *releases],
                          listing={"folder": str(target / guide.LISTING_DIR), "pack": str(target / guide.PACK_DIR),
                                   "created": created, "not_covered": list(guide.NOT_COVERED)},
                          next="内容を確認し、問題なければ `start --register` を実行してください。")
        if report.get("file_token"):
            report.update(folder=str(target), next="変更された設定を確認し、登録または再作成時に --confirm-files <file_token> を指定してください。")
        # 追加するバージョンとビルド番号を、追加の前に見せる。ソースと食い違えば、その文も付ける。
        report.update(version=values["version"], build=values["build"], **start_source_warnings(profile, values["version"]))
    if args.register and not args.finish:
        kept = []
        app, ids = register_start(folder, db, draft, confirmation, kept)
        report.pop("file_token", None)
        later = (f"後回しにした質問は `start --app {app} --missing` で答えます。"
                 if draft.get("quick") and guide.deferred(values) else "")
        report.update(state="registered", releases=ids, app=app, next=later + REGISTERED_NEXT.format(app=app),
                      common_open=common_open(db, app, ids))
        if kept:
            report.update(kept_registered=kept,
                          kept_note="このアプリは追加済みでした。前に保存したストア側のIDと回答は、そのまま残しています。")
    report["draft_revision"] = fingerprint(saved_setting(db, guide.DRAFT_ID))
    return {"start": report}


def registered_here(db, repo):
    """The registered apps whose folder this is, so the screen can say the app is already added before anything is
    answered again. Read-only."""
    if repo in (None, guide.PENDING):
        return []
    path = Path(repo).expanduser().resolve()
    found = []
    for row in db.execute("SELECT data FROM profiles ORDER BY id"):
        item = json.loads(row["data"])
        if isinstance(item.get("repo"), str) and Path(item["repo"]).expanduser().resolve() == path:
            found.append({"id": item["id"], "name": item["name"], "platforms": sorted(item["targets"])})
    return found


def start_version_warnings(profile, version):
    """The answered version against the version name the app folder holds now, so a version raised in the source after
    the answers were saved is seen before the app is added. Nothing is changed or stopped. Silent when the source names
    no version."""
    differing = {}
    for family in dict.fromkeys("android" if platform == "android" else "apple" for platform in profile["targets"]):
        try:
            found = source_version.source_versions(profile.get("repo"), family)
        except (OSError, ValueError):
            found = {}
        differing.update({path: value for path, value in found.items() if value != version})
    if not differing:
        return {}
    where = "、".join(f"{path}: {value}" for path, value in differing.items())
    return {"version_warnings": [f"追加するバージョン {version} と、ソースのバージョン名が違います（{where}）。"
                                 "このまま追加すると、ストアへ出すバージョンと記録が食い違います。回答のバージョンかソースを直してください。"]}


def start_source_warnings(profile, version):
    """The version warning, and the same kind of line for an ID that the source does not hold yet: the build check
    refuses such a build, so it is said before the long build and not after it."""
    found = guide.source_ids(profile.get("repo"))
    texts = start_version_warnings(profile, version).get("version_warnings", [])
    for platform, target in profile["targets"].items():
        here = found.get("android" if platform == "android" else "apple")
        if here and here != target["bundle"]:
            store = "Google Play" if platform == "android" else "App Store"
            text = (f"{store}用に決めたID {target['bundle']} と、ソースのID {here} が違います。"
                    "ビルドの前に、ソースのIDを決めたIDに変えてください。Launch Towerはソースを書き換えません。")
            if text not in texts:
                texts.append(text)
    return {"version_warnings": texts} if texts else {}


def common_open(db, app, ids):
    """How many of the questions shared by every version of the app (`start --app <ID> --missing`) are still open."""
    try:
        return len(guide.open_keys(fetch(db, "profiles", app), fetch(db, "releases", ids[0]))) if ids else 0
    except (KeyError, ValueError, TypeError):
        return None


def discard_start_draft(folder, db, archive, args):
    """`start --discard-draft <ID>`: forget the saved answers of an app that was begun and set aside. The first call only
    says what would go; `--confirm-discard <the same ID>` removes it. The answers in use and a registered app are never
    touched, and no file is deleted."""
    identifier, confirmed = getattr(args, "discard_draft", None), getattr(args, "confirm_discard", None)
    if identifier is None and confirmed is None:
        return {}
    if identifier is None or (confirmed is not None and confirmed != identifier):
        raise ValueError("--confirm-discard には、--discard-draft と同じIDを渡してください。")
    if (args.finish or args.register or args.answers_json is not None or getattr(args, "new_draft", False)
            or getattr(args, "resume_draft", None) is not None or getattr(args, "adopt_proposal", False)
            or getattr(args, "app_id", None) is not None):
        raise ValueError("途中の回答を消す指定は、ほかの操作と一緒には使えません。")
    item = archive.get(identifier)
    if not isinstance(item, dict) or item.get("registered"):
        raise guide.DraftChanged("消せるのは、一覧に出ている途中の回答だけです。一覧を再表示して、選び直してください。")
    row = start_draft_row(identifier, item)
    written = item.get("written")
    files = str(folder / "starts" / written) if written else None
    if confirmed is None:
        return {"discard": {"state": "confirm_required", **row, **({"files": files} if files else {}),
                            "message": f"「{row['title']}」の途中の回答を消します。元に戻せません。"
                                       "追加済みのアプリと、ほかの途中の回答は変わりません。"
                                       + ("作成済みの設定ファイルと掲載文のフォルダは消しません。" if files else "")}}
    del archive[identifier]
    save_config(db, "settings", {"id": START_ARCHIVE, "items": archive})
    return {"discard": {"state": "discarded", **row, **({"files": files} if files else {})}}


def replace_file(path, content):
    """Write a whole file or nothing: a stop halfway leaves the file as it was, never a cut-off one."""
    path = path.resolve()  # a link stays a link; the file it points to is replaced
    data = content.encode("utf-8") if isinstance(content, str) else content
    partial = path.with_name(f".{path.name}.{os.getpid()}.partial")
    try:
        with open(partial, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if path.exists():
            shutil.copymode(path, partial)
        os.replace(partial, path)
    finally:
        partial.unlink(missing_ok=True)


def write_start_files(folder, db, draft):
    """Write the profile, the release files and an empty listing from a draft's answers. A listing file that exists is
    never overwritten. Returns the saved draft, the app ID, the folder, the release file names and the files created."""
    app, profile, releases = guide.files(draft["answers"])
    refuse_taken_id(db, folder, app, profile)
    target_folder = folder / "starts" / app
    target_folder.mkdir(parents=True, exist_ok=True)
    replace_file(target_folder / "profile.json", json.dumps(profile, ensure_ascii=False, indent=2) + "\n")
    for name, release in releases.items():
        replace_file(target_folder / name, json.dumps(release, ensure_ascii=False, indent=2) + "\n")
    # 掲載原稿の雛形。本人が書いた原稿を消さないよう、すでにあるファイルは上書きしない。
    created = []
    for name, text in guide.listing_files(draft["answers"]).items():
        path = target_folder / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            replace_file(path, text)
            created.append(name)
    (target_folder / guide.PACK_DIR).mkdir(exist_ok=True)
    draft = {**draft, "written": app, "written_token": fingerprint({"profile.json": profile, **releases})}
    save_config(db, "settings", draft)
    return draft, app, target_folder, list(releases), created


def register_start(folder, db, draft, confirmation=None, kept=None):
    """Register the files `write_start_files` wrote. Returns the app ID and the release IDs. When the app is registered
    already, what was added to it since (store IDs, later answers, declarations) and these answers do not hold is kept;
    `kept`, a list, receives their names."""
    app, profile, releases = guide.files(draft["answers"])
    if not draft.get("written"):
        raise ValueError("先に --finish で登録用ファイルを作り、内容を確認してください。")
    refuse_taken_id(db, folder, app, profile)
    if draft["written"] != app:
        raise ValueError("回答が変わりました。もう一度 --finish で登録用ファイルを作り直してください。")
    target_folder = folder / "starts" / app
    files = check_start_files(folder, draft, confirmation)
    if not all(isinstance(value, dict) for value in files.values()):
        raise ValueError("登録用のJSONを修正するか、--finish で作り直してください。")
    # Validate all the reviewed documents before writing the first record. Use those same in-memory
    # values for registration, even if an editor saves again while we work.
    checked = profile_from(target_folder / "profile.json", files["profile.json"])
    if checked["id"] != app:
        raise ValueError("管理名を変える場合は --id を使い、設定を作り直してください。")
    refuse_taken_id(db, folder, app, checked)
    row = db.execute("SELECT data FROM profiles WHERE id=?", (app,)).fetchone()
    carried_names = set()
    if row:
        if note := dropped_stores(json.loads(row["data"]), checked):
            # Before the first record is written: `register` replaces the profile as written, and the store that these
            # answers left out would lose its IDs, answers and declarations while its versions stay in the ledger.
            raise ValueError(note["dropped_note"])
        merged, carried = carry_registered(json.loads(row["data"]), checked, guide.defaulted(draft))
        carried_names = set(carried)
        if carried:
            checked = profile_from(target_folder / "profile.json", {**merged, "targets": {
                platform: {key: value for key, value in target.items() if key not in ("platform", "ids_filled")}
                for platform, target in merged["targets"].items()}})
            if kept is not None:
                kept.extend(carried)
    identifiers = set()
    for name in releases:
        platform = files[name]["platform"]
        if (not guide.standard_flutter(checked["targets"][platform], platform)
                and files[name].get("artifact_pattern") == releases[name].get("artifact_pattern")):
            files[name].pop("artifact_pattern", None)
        identifier = release_from(target_folder / name, checked, dict(files[name]))["id"]
        if identifier in identifiers:
            raise ValueError("設定ファイルに同じ配信先・版・ビルドが重複しています。登録前に設定を直してください。")
        identifiers.add(identifier)
    # A version that is in the ledger already keeps what was decided for it since: `first` and `publication` are fixed
    # values in these files, not answers, and its countries stay when the app's own were kept over a default.
    existing = {name: release_from(target_folder / name, checked, dict(files[name])) for name in releases}
    existing = {name: wanted for name, wanted in existing.items()
                if db.execute("SELECT 1 FROM releases WHERE id=?", (wanted["id"],)).fetchone()}
    execute(folder, db, argparse.Namespace(command="register", file=target_folder / "profile.json", reviewed_profile=checked))
    ids = []
    for name in releases:
        keep = ()
        if name in existing:
            keep = ("first", "publication") + (("regions", "region_scope", "region_excludes")
                                               if f"{existing[name]['platform']}.distribution" in carried_names else ())
        ids.append(execute(folder, db, argparse.Namespace(command="release", file=target_folder / name,
                                                          reviewed_release=files[name], keep_saved=keep))["id"])
        if keep and kept is not None:
            saved = fetch(db, "releases", ids[-1])
            kept.extend(f"{saved['platform']}.{saved['track']}.{key}" for key in keep
                        if saved.get(key) != existing[name].get(key))
    fill_build_settings(folder, db, app, account=True)
    save_config(db, "settings", {**draft, "registered": ids})
    return app, ids


def dropped_stores(saved, profile):
    """The stores a registered app has that the answers of this `start` leave out, with the sentence that says so. Empty
    when there is none. Adding the app again must not take a store away: its settings would go while its versions stay."""
    gone = sorted(set(saved.get("targets") or {}) - set(profile.get("targets") or {}))
    if not gone:
        return {}
    names = "、".join(autopilot.STORE_OF.get(platform, platform) for platform in gone)
    return {"dropped_stores": gone,
            "dropped_note": f"このアプリは追加済みで、{names} も対象ストアです。今回の回答の対象ストアには入っていません。"
                            f"このまま追加すると {names} の設定・ストア側のID・回答が消えるため、追加できません。"
                            f"対象ストアの質問で {names} も選んで、答え直してください。保存済みの内容は変えていません。"}


def fill_build_settings(folder, db, app, *, account=False, given=None):
    """Fill the build settings the project's own files settle, for a registered app, and say what is still open. A value
    that is set is replaced only by one given here. Nothing is built."""
    fetch(db, "profiles", app)  # before the lock: an ID that is not an app's makes no lock file
    with lock(folder / (app + ".lock")):
        profile = fetch(db, "profiles", app)
        given = settings_by_hand(profile, given) if given is not None else {}
        others = [(item["name"], target) for item in (json.loads(row["data"]) for row in db.execute("SELECT data FROM profiles ORDER BY id"))
                  if item["id"] != app for target in item["targets"].values()]
        updated, report, written = json.loads(json.dumps(profile)), {}, {}
        before = {platform: build_settings.artifact_pattern(profile["repo"], target) for platform, target in profile["targets"].items()}
        for platform, target in updated["targets"].items():
            target.update(given.get(platform, {}))
            found = build_settings.derive(profile["repo"], target, folder / "builds" / app / platform, others, account=account)
            target.update(found["values"])
            written.update(found["files"])
            report[platform] = {"filled": [{"key": key, "value": value, "evidence": found["evidence"][key]}
                                           for key, value in found["values"].items()], "open": found["open"]}
        for path, data in written.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            replace_file(path, data)
        if updated != profile:
            updated, _ = save_targets(folder, db, app, profile, updated)
        for row in list(db.execute("SELECT data FROM releases WHERE json_extract(data,'$.app')=?", (app,))):
            release = json.loads(row["data"])
            if release["platform"] not in updated["targets"]:
                continue  # a version of a store the profile no longer has: nothing to fill, and nothing to stop for
            pattern = build_settings.artifact_pattern(updated["repo"], updated["targets"][release["platform"]])
            current = release.get("artifact_pattern")
            if pattern and current != pattern and (not current and not release.get("artifact") or current and current == before[release["platform"]]):
                release["artifact_pattern"] = pattern
                save_config(db, "releases", release)
                report[release["platform"]].setdefault("artifact_pattern", pattern)
        return report


def go(folder, db, args):
    """`go`: one sheet of answers, then everything that can run, then what is left divided by who does it."""
    if args.draft_only and not args.to_store:
        raise ValueError("--draft-only は --to-store と一緒に指定してください。")
    if getattr(args, "wait", None) is not None and not 0 <= args.wait <= 120:
        raise ValueError("待つ時間（--wait）は、0から120分の整数で指定してください。")
    if args.expected_release and args.to_store and not args.draft_only:
        raise ValueError("ストア操作で --expected-release を使う場合は --draft-only が必要です。")
    if not str(args.target).strip():
        # An empty name is a lost variable, not "the folder I am in" (`go .` says that).
        raise ValueError("アプリのフォルダか、登録済みのアプリIDを指定してください。")
    profile = find_registered(db, args.target)
    if args.expected_release and (profile is None or args.answers_json is not None):
        raise ValueError("確認した対象版を照合するには、登録済みアプリを選び、回答の変更は別に行ってください。")
    if profile is None:
        path = Path(args.target).expanduser()
        if not path.is_dir():
            raise ValueError("アプリのフォルダか、登録済みのアプリIDを指定してください。")
        result = go_register(folder, db, args, path.resolve())
        if isinstance(result, dict):
            return {"go": result}
        profile = fetch(db, "profiles", result)
    elif args.accept:
        raise ValueError("このアプリは登録済みです。--accept は要りません。")
    elif args.answers_json is not None:
        saved = start_missing(folder, db, argparse.Namespace(app=profile["id"], missing=True, finish=False, register=False,
                                                             answers_json=args.answers_json))["start_missing"]
        profile = fetch(db, "profiles", profile["id"])
        result = go_run(folder, db, args, profile)
        # For a registered app these answers only fill what was open. An answer that was already decided is not
        # changed here, and the result says so: a correction goes through its own confirmation.
        kept = saved.get("kept_unchanged") or []
        result["answers"] = {"added": saved.get("added") or [], "kept_unchanged": kept,
                             "releases_updated": saved.get("releases_updated") or [],
                             **({"kept_answers": saved["kept_answers"]} if saved.get("kept_answers") else {})}
        if kept:
            names = [item["title"] for item in saved.get("kept_answers") or []] or kept
            result["next"] = (f"すでに決めた答えは変えていません: {'、'.join(names)}。申告を訂正するときは "
                              f"`start --app {profile['id']} --missing --review-declarations --answers-json '{{...}}'` で、"
                              "変更が及ぶバージョンを本人に見せてから保存します。" + result.get("next", ""))
        return {"go": result}
    return {"go": go_run(folder, db, args, profile)}


def account_candidates(db, repo=None):
    """{key: (value, where it comes from)}: what is already known about the person for the app in this folder."""
    def said(rows):
        return {key: (value, f"登録済みの「{name}」と同じ") for key, (value, name) in rows.items()}
    profiles = [json.loads(row["data"]) for row in db.execute("SELECT data FROM profiles ORDER BY id")]
    releases = [json.loads(row["data"]) for row in db.execute("SELECT data FROM releases ORDER BY id")]
    here = {item["id"] for item in registered_here(db, str(repo))} if repo else set()
    saved = saved_setting(db, developer.ID)
    known = developer.candidates(saved, said(autopilot.account_answers(profiles, releases)),
                                 said(autopilot.account_answers([item for item in profiles if item["id"] in here], [])))
    return {**known, **({"naming": saved["naming"]} if saved and "naming" in saved else {})}


def screen_candidates(db, draft):
    """The same for the first-run guide, with what this Mac itself shows. Looked up only while it is still unanswered."""
    values = draft["answers"]
    if values.get("repo") in (None, guide.PENDING):
        return {}
    known = account_candidates(db, values["repo"])
    apple = set(guide.platforms_of(values)) & {"ios", "macos"} or values.get("platforms", guide.PENDING) == guide.PENDING
    if apple and "apple_account" not in known and "apple_account" not in values and build_settings.distribution_team():
        known["apple_account"] = ("have", autopilot.CERTIFICATE)
    if apple and "mac" not in values and developer.xcode():
        known["mac"] = ("yes", developer.MAC)
    return known


def developer_settings(db, args):
    """`developer`: the answers about the person, kept once for every app. Registered apps are never changed here."""
    saved = saved_setting(db, developer.ID)
    if args.asked:
        return {"developer_asked": bool(saved)}
    if args.set_json is not None:
        try:
            given = json.loads(args.set_json)
        except ValueError:
            raise ValueError("設定をJSONオブジェクトで指定してください。") from None
        saved = developer.changed(saved, given)
        save_config(db, "settings", saved)
    elif args.later and not saved:
        saved = {"id": developer.ID, "asked": "later"}
        save_config(db, "settings", saved)
    known = account_candidates(db)
    if "apple_account" not in known and build_settings.distribution_team():
        known["apple_account"] = ("have", autopilot.CERTIFICATE)
    return {"developer": developer.report(saved, known)}


def go_register(folder, db, args, repo):
    """The sheet while something is still to be answered or seen, or the app ID once it is registered."""
    identifier = autopilot.draft_id(repo)
    draft = saved_setting(db, identifier) or {}
    if draft.get("registered") or not draft:
        draft = {"id": identifier, "answers": {"repo": str(repo)}}
    if args.app_id is not None:
        draft = {**guide.choose_id(draft, args.app_id), "id": identifier}
        save_config(db, "settings", draft)
    known = account_candidates(db, repo)
    page = autopilot.sheet(draft, known)
    if args.answers_json is not None or args.accept:
        if args.accept != page["confirmation"]:
            raise ValueError("回答は、表示した確認票を本人が見た後に、その確認値を --accept に付けて保存します。"
                             "確認値が違う場合は、内容が変わっています。`go <フォルダ>` で表示し直してください。")
        try:
            answers = json.loads(args.answers_json or "{}")
        except ValueError:
            raise ValueError("回答をJSONオブジェクトで指定してください。") from None
        draft = autopilot.accept(draft, page, answers)
        save_config(db, "settings", draft)
        page = autopilot.sheet(draft, known)
        # What was not on the sheet the person saw (a value worked out from a changed answer) is shown before registering.
        if not page["ask"] and not page["recommended"]:
            if draft["answers"].get("bundle_confirm") != "yes":
                draft = {**guide.update(draft, {"bundle_confirm": "yes"}), "id": identifier, "extra": draft["extra"]}
            draft, app, *_ = write_start_files(folder, db, draft)
            _, ids = register_start(folder, db, draft)
            for release_id in ids:
                release = fetch(db, "releases", release_id)
                answers = autopilot.release_answers(draft["extra"], draft["answers"], release)
                if release["track"] == "production" and answers:
                    save_answers(release, fetch(db, "profiles", app)["targets"][release["platform"]], answers, now())
                    save_config(db, "releases", release)
            return app
    values = page["working"]["answers"]
    platforms = guide.platforms_of(values)
    mac = apple_signing.checks(platforms, build_settings.distribution_team()) if {"ios", "macos"} & set(platforms) else []
    # What `start` shows beside its questions and this one sheet did not: the stores' waiting periods, the countries
    # to check, the state of the source, and what adding the app makes. None of it is part of the confirmation value.
    source = guide.source_state(repo)
    region_notes = guide.regions.notes(values, platforms) if platforms and "distribution" in values else []
    closed = "android" in platforms and values.get("play_account") != "organization"
    creates = ["追加すると、製品版のバージョンを1つ作ります（ストアごと）。初回の公開として扱い、公開は審査の通過後に本人が行う手動にします。"]
    if closed:
        creates.append("Google Play には、クローズドテスト用のバージョンも作ります。" if values.get("play_account") == "personal" else
                       "Google Play のアカウントが個人か未回答のときは、クローズドテスト用のバージョンも作ります。")
    creates.append("すでにストアで公開しているアプリは、go ではなく update で始めます。")
    read = {row["key"] for row in page["recommended"]}
    unread = not {"platforms", "name", "bundle", "framework"} & read and not {"platforms", "name", "bundle", "framework"} & set(draft["answers"])
    notes = (["このフォルダからは、アプリの名前・ID・作り方を読み取れませんでした。アプリのフォルダかどうかを本人に確かめてください。"]
             if unread else [])
    no_git = source["state"] in ("no_git", "no_commit")
    return {"state": "answers_needed", "folder": str(repo), "confirmation": page["confirmation"],
            **({"mac_setup": mac} if mac else {}),
            **({"notes": notes} if notes else {}),
            "source": source, "creates": creates,
            **({"waits": guide.waits(values)} if platforms else {}),
            **({"region_notes": region_notes} if region_notes else {}),
            "recommended": page["recommended"], "questions": page["ask"], "followups": page["followups"],
            "follows": page["follows"], "fixed_after_creation": page["fixed"],
            "owner_steps": [text for text, _ in guide.owner_steps(page["working"]["answers"])]
            if guide.platforms_of(page["working"]["answers"]) else [],
            "next": ("mac_setup で state が missing の項目は、このMacで本人がすぐに用意するものです。what（何か）と next（手順）を最初に伝えてください。"
                     if any(row["state"] == "missing" for row in mac) else "") +
                    "推奨値（recommended）、質問（questions）、答えによって加わる質問（followups）、自動で決まる値の規則（follows）、作成後に変えられない値（fixed_after_creation）を、1回でまとめて本人に見せてください。"
                    "本人が答えたら `go <フォルダ> --accept <confirmation> --answers-json '{...}'` で登録し、そのまま手元の作業まで進みます。"
                    "推奨値を直すときも、同じ --answers-json に書きます。"
                    "待ち時間（waits）、配信の前に確かめる国（region_notes）、追加で作るもの（creates）も一緒に見せてください。"
                    + ("このフォルダはGit管理でないか、コミットがまだありません。そのままではソースの点検が始まりません（source）。"
                       "Git管理にして最初のコミットを作るかを本人に確かめてください。" if no_git else "")}


def failure_words(exc):
    """What to say about a version whose run broke: the kind of failure in Japanese, and the path an OSError names.
    The exception's own text is not repeated (it can carry a value read from the environment), except a ValueError,
    whose text was written here for the person. `error` is the exception's class, for an agent."""
    if isinstance(exc, ValueError):
        return {"message": str(exc)}
    if isinstance(exc, subprocess.TimeoutExpired):
        said = "処理が時間内に終わりませんでした。"
    elif isinstance(exc, OSError):
        said = "ファイルかフォルダを読み書きできませんでした。" + (f"対象：{exc.filename}。" if exc.filename else "")
    else:
        said = "保存してある内容かストアの応答が、想定と違う形でした。"
    return {"message": said + "アプリの設定を確かめて、もう一度進めてください。", "error": type(exc).__name__}


# Adding the app again from the new place would be refused as another app under the same ID: the place is changed
# on the registered app instead, and everything registered and recorded stays.
MOVED_FOLDER = "場所や名前を変えたときは、`move-app <アプリID> --repo <いまの場所>` で新しい場所を確かめて登録する。"


def app_folder_problem(repo):
    """Why the app folder cannot be used right now, as (code, title, message, what to do), or None. A folder that is gone
    (moved, or on a drive that is not connected) and one this Mac may not read are told apart."""
    path = Path(repo)
    try:
        with os.scandir(path):
            return None
    except (FileNotFoundError, NotADirectoryError):
        return ("missing", "アプリのフォルダをつなぐ", f"アプリのフォルダが見つかりません: {path}",
                "ドライブをつなぐか、フォルダを元の場所へ戻す。" + MOVED_FOLDER)
    except OSError:
        return ("unreadable", "アプリのフォルダを読めるようにする", f"アプリのフォルダを読めません: {path}",
                "このMacの設定で、フォルダへのアクセスを許可する。")


def confirmed_published(db, profile, release):
    """Whether this is a production version whose publication was confirmed: its launch pad says "launched"
    (`workflow.flight.production.state`). That is so when the ledger holds the record of the publication
    (`published_record`) or the first step of the production phase is `complete`, so a version that was replaced in the
    store by the next one stays finished. The Mac app reads the same key from `list`, and the two have to agree: the
    versions it shows as the run's scope are checked against this one. Anything that cannot be read is not taken as
    published."""
    if release.get("track") != "production":
        return False
    try:
        state, _ = snapshot(db, profile, release)
        return state["workflow"]["flight"]["production"]["state"] == "launched"
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, OSError, subprocess.TimeoutExpired):
        return False


# The parts of a store draft, as a result names the ones that were not sent. Never a value: a contact or a sign-in is
# named, not shown.
DRAFT_ITEMS = {"review_contact": "審査の連絡先", "review_signin": "審査用のサインイン", "review_notes": "審査メモ",
               "age_rating": "年齢制限の回答", "export_compliance": "輸出コンプライアンスの回答", "categories": "カテゴリ",
               "content_rights": "コンテンツの権利の回答", "version_terms": "公開方式", "copyright": "著作権表示", "price": "価格",
               "app_info": "アプリ名・サブタイトル・プライバシーポリシーのURL", "release_notes": "リリースノート",
               "play_contact": "連絡先"}


SUBMIT_MAYBE_SENT = "審査への提出を送った可能性があります。受け付けられたかは確かめられていません。もう一度提出せず、ストアの画面でこのバージョンを確かめてください。"
SUBMIT_NOT_MATCHED = "審査への提出は、前に受け付けを確かめてあります。いまのストアの状態とは照合できていません。もう一度提出せず、ストアの画面でこのバージョンを確かめてください。"


def submission_in_doubt(db, release, progress):
    """The sentence for a submission that this run could not settle while the ledger holds one that may have reached the
    store (sent and not read back, or sent with no answer) or one that was received before. None when the run settled
    it, or when nothing was sent: a refusal before sending leaves no such row."""
    row = next((row for row in progress if row.get("check") == "submit"), None)
    if not row or row.get("outcome") not in ("unconfirmed", "reconciliation_required"):
        return None
    rows = history(db, release, "submit")
    if rows and rows[0]["state"] in OPEN_REQUEST:
        return SUBMIT_MAYBE_SENT
    if rows and rows[0]["state"] == "received":
        return SUBMIT_NOT_MATCHED
    return None


def store_written(db, release, progress):
    """What a `go --to-store` run wrote to the store for one version: (one sentence for each step, whether any step
    went forward). A sentence says "saved" or "confirmed" only for what the ledger holds as read back; a build that was
    sent and not seen yet is said as sent. Items that were not sent are named, never their values. A submission that may
    have been sent is said as that (`submission_in_doubt`), never as "not submitted", and does not count as forward."""
    def newest(action):
        rows = history(db, release, action)
        return rows[0] if rows else None

    def left_out(names):
        said = list(dict.fromkeys(DRAFT_ITEMS.get(name, "ほかの項目") for name in names or ()))
        return ("送っていない項目: " + "、".join(said) + "。") if said else ""

    lines, wrote, build = [], False, release["build"]
    for row in progress:
        code, outcome = row.get("check"), row.get("outcome")
        if code == "upload_build":
            last = newest("upload-build")
            if outcome == "build_verified" and last and last["state"] == "verified":
                lines.append(f"ビルド {build} がこのバージョンに結び付いたことを、ストアで確かめました。")
                wrote = True
            elif outcome == "processing":
                lines.append(f"ビルド {build} は送信済みです。Appleの処理が終わるのを待っています。")
                wrote |= bool(last and last["state"] == "requested")
            else:
                lines.append(f"ビルド {build} がストアに入ったことは、確かめられていません。")
        elif code == "apple_draft":
            last = newest("listing-draft")
            if outcome == "unconfirmed" or not last or last["state"] not in ("verified", "partial"):
                lines.append("掲載の下書きは、保存できていません。")
            else:
                lines.append(("掲載の下書きを、一部だけ保存しました。" if last["state"] == "partial" else
                              "掲載の下書きを保存し、ストアから読み戻して確かめました。")
                             + left_out(json.loads(last["data"]).get("skipped")))
                wrote = True
        elif code == "review_draft":
            last = newest("review-draft")
            if outcome != "unconfirmed" and last and last["state"] == "verified":
                lines.append("審査用の下書きに、このバージョンを入れました。審査への提出はしていません。")
                wrote = True
            else:
                lines.append("審査用の下書きには、入れられていません。")
        elif code == "play_edit":
            last = newest("play-edit")
            if outcome != "unconfirmed" and last and last["state"] == "validated":
                lines.append("Playの編集に内容を入れて、検証しました。確定も送信もしていません。" + left_out(row.get("skipped")))
                wrote = True
            else:
                lines.append("Playの編集は、検証できていません。")
        elif code == "submit":
            if outcome == "received":
                lines.append("審査への提出を、ストアが受け付けたことを確かめました。")
                wrote = True
            elif outcome == "requested":
                lines.append("審査への提出を送りました。受け付けは、次にストアを読んだときに確かめます。")
                wrote = True
            elif doubt := submission_in_doubt(db, release, [row]):
                lines.append(doubt)
            else:
                lines.append("審査には提出していません。")
    # A submission that reached the store, or may have, is something written: "nothing was written" is not said beside it.
    sent = any(row.get("check") == "submit" and (row.get("outcome") in ("received", "requested")
                                                 or submission_in_doubt(db, release, [row])) for row in progress)
    if not sent and not any(row.get("check") in ("upload_build", "apple_draft", "review_draft", "play_edit") for row in progress):
        read = next((row for row in progress if row.get("check") == "store"), None)
        lines.insert(0, "ストアには何も書いていません。" + ("ストアの状態を読み取れていないためです。" if not read or read.get("outcome") != "observed"
                                                  else "いま書き込める工程がないためです。"))
    return list(dict.fromkeys(lines)), wrote


def go_run(folder, db, args, profile):
    """Run what can run for every current version of the app. Nothing is written to a store without --to-store, and a
    submission still needs the person's approval (per version, or the standing one)."""
    releases = [json.loads(row["data"]) for row in db.execute(
        "SELECT data FROM releases WHERE json_extract(data,'$.app')=? AND COALESCE(json_extract(data,'$.archived'),0)=0 ORDER BY id",
        (profile["id"],))]
    if not releases:
        archived = db.execute("SELECT COUNT(*) FROM releases WHERE json_extract(data,'$.app')=? "
                              "AND COALESCE(json_extract(data,'$.archived'),0)!=0", (profile["id"],)).fetchone()[0]
        raise ValueError("このアプリには、進められる版がありません。" + (
            f"アーカイブ済みのバージョンが {archived} 件あります。続きを進めるなら `archive {profile['id']} --app --restore` で"
            "一覧に戻します。新しいバージョンは update で登録してください。" if archived else "新しい版は update で登録してください。"))
    nothing = {name: [] for name in autopilot.LABELS}
    if problem := app_folder_problem(profile["repo"]):
        # Without the folder nothing can be audited or built, and a store draft cannot be compared with the source.
        code, title, message, how = problem
        left = {**nothing, "person": [{"code": "app_folder", "title": title, "why": message, "do": how,
                                       "releases": [release["id"] for release in releases], "commands": [], "optional": False}]}
        return {"state": "unconfirmed", "app": profile["id"], "left": left,
                "releases": [{"id": release["id"], "progress": [{"check": "app_folder", "outcome": "unconfirmed",
                                                                 "message": f"{message}。{how}"}]} for release in releases],
                "store": "アプリのフォルダを確かめられないため、点検もストアへの書込みもしていません。",
                "next": f"{message}。" + autopilot.outcome(left)}
    # A production version whose publication was confirmed is finished: it is not audited against today's source again.
    published = [release["id"] for release in releases if confirmed_published(db, profile, release)]
    current = {release["id"] for release in releases}
    releases = [release for release in releases if release["id"] not in published]
    expected = getattr(args, "expected_release", None)
    # What the person saw may still list a published version (nothing is done to it). A version they did not see, or one
    # that is gone, stops the run.
    if expected and not {release["id"] for release in releases} <= set(expected) <= current:
        raise ValueError("確認した対象版と現在の対象版が異なります。配信一覧を更新して確認し直してください。")
    only = getattr(args, "only_release", None)
    if only:
        if not expected or (args.to_store and not args.draft_only) or only not in expected:
            raise ValueError("再開する版を対象一覧と照合できません。")
        if only in published and releases:
            # The list the person chose from is older than the store: the chosen version is finished, others are not.
            raise ValueError("選んだバージョンは公開を確認済みのため、もう一度点検しません。進行中のバージョンがほかにあります。"
                             "配信一覧を更新して、進めるバージョンを選び直してください。")
        releases = [r for r in releases if r["id"] == only]
    if not releases:
        return {"state": "complete", "app": profile["id"], "releases": [], "left": nothing, "skipped_published": published,
                "store": "ストアへの書込みはありません。",
                "next": "公開を確認済みのバージョンだけです。進める作業はありません。次のバージョンは update で追加してください。"}
    to_store = bool(args.to_store)
    submit = to_store and not getattr(args, "draft_only", False)
    settings = fill_build_settings(folder, db, profile["id"])
    profile = fetch(db, "profiles", profile["id"])
    releases = [fetch(db, "releases", release["id"]) for release in releases]
    # The store texts the app folder already holds go into the listing files that are still empty, before the audit reads them.
    trace = {r["id"]: [] for r in releases}
    not_taken = {r["id"]: [] for r in releases}
    taken = {release["id"]: filled for release in releases if release.get("metadata")
             and (filled := existing_listing.fill(profile["repo"], release["platform"], profile["targets"][release["platform"]]["locales"],
                                                  release["metadata"], trace[release["id"]], not_taken[release["id"]]))}
    not_taken = {identifier: rows for identifier, rows in not_taken.items() if rows}
    # What signing needs is checked before the first build, so the person hears of it now and not after an archive.
    unbuilt = [release for release in releases if release["platform"] != "android"
               and profile["targets"][release["platform"]]["build_method"] != "ci"
               and not (release.get("artifact") and Path(release["artifact"]).exists())]
    targets = [profile["targets"][release["platform"]] for release in unbuilt]
    mac = apple_signing.checks({release["platform"] for release in unbuilt},
                               next((target["team_id"] for target in targets if target.get("team_id")), None),
                               ask_apple=any(apple_signing.automatic(target.get("export_options")) for target in targets),
                               bundles={release["platform"]: target.get("bundle") for release, target in zip(unbuilt, targets)
                                        if target["build_method"] == "xcode" and apple_signing.automatic(target.get("export_options"))}
                               ) if unbuilt else []
    waiting = {release["id"]: apple_signing.steps(mac, release["platform"]) for release in unbuilt}
    rows, done, warnings, held, built, stalled, failed, wrote, unsure = [], [], [], False, {}, {}, {}, False, False
    broke = (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.TimeoutExpired)
    for release in releases:
        def run(**flags):
            options = {"phase": None, "prepare": True, "run": True, "store": False, "build_missing": False, "apply_drafts": False,
                       "upload_build": False, "submit": False, "device": None, "device_id": None, **flags}
            return execute(folder, db, argparse.Namespace(command="resume", id=release["id"], **options))["resume"]
        identifier, progress, broken = release["id"], [], None
        try:
            same = (release["platform"], release["version"], release["build"])
            if same in built and not release.get("artifact"):
                # The same version on another track ships the same file. The artifact check still reads it for this release.
                release["artifact"] = built[same]
                save_config(db, "releases", release)
            result = run()
            progress = list(result.get("progress", []))
            checks = {item["name"]: item["state"] for item in result.get("checks", [])}
            # An artifact made before the source findings are fixed has to be made again, so the build waits for them.
            # Manual tests need the local binary. Their submission gate stays closed.
            clear = not any(item["name"] in ("source", "build_preflight") and item["state"] == "blocked"
                            and not manual_only(item) for item in result.get("checks", []))
            wanted = (not args.no_build and checks.get("artifact") in ("pending", "blocked") and clear
                      and not waiting.get(release["id"]))
            # A build that did not succeed in this run is not waited for and started again for the next track of the
            # same version: that track is told the same reason. Nothing of this is kept after the run.
            build_now = wanted and same not in stalled
            if wanted and not build_now:
                progress.append(dict(stalled[same]))
            held |= not args.no_build and checks.get("artifact") in ("pending", "blocked") and not clear
            if build_now:
                wait_for_host((10 if getattr(args, "wait", None) is None else args.wait) * 60,
                              waiting=lambda code: announce("memory_wait", release) if code == "memory_pressure" else announce("build_wait", release))
            if build_now or to_store:
                try:
                    again = run(build_missing=build_now, store=to_store, apply_drafts=to_store, upload_build=to_store,
                                submit=submit)
                except broke as exc:
                    # What the first pass found is kept: the version stays in what is left, with this failure added.
                    broken = failure_words(exc)
                    progress.append({"check": "resume", "outcome": "unconfirmed", **broken})
                    if build_now:
                        stalled[same] = {"check": "build", "outcome": "unconfirmed", "message": broken["message"]}
                else:
                    result = again
                    progress += result.get("progress", [])
                    stopped = next((row for row in result.get("progress", [])
                                    if row.get("check") == "build" and row.get("outcome") == "unconfirmed"), None)
                    if build_now and stopped:
                        stalled[same] = stopped
            release = fetch(db, "releases", release["id"])
            if any(item["name"] == "artifact" and item["state"] == "pass" for item in result.get("checks", [])):
                built[same] = release["artifact"]
        except broke as exc:
            words = failure_words(exc)
            failed.setdefault(words["message"], []).append(identifier)
            unsure |= to_store
            done.append({"id": identifier, "progress": [*progress, {"check": "resume", "outcome": "unconfirmed", **words}],
                         **({"store_written": ["途中で止まったため、ストアへ書いたかどうかは、この結果からは分かりません。履歴で確かめてください。"]}
                            if to_store else {})})
            continue
        if broken:
            failed.setdefault(broken["message"], []).append(identifier)
        todo = [*waiting.get(release["id"], []), *result.get("steps", [])]
        rows.append((release, profile["targets"][release["platform"]], todo))
        stops = [s.get("reason", "") + " " + s.get("resume_when", "") for s in todo
                 if s.get("state") in ("blocked", "waiting") or s.get("owner") == "owner" or s.get("left_out")]
        for check in result.get("checks", []):
            if check["state"] != "blocked":
                continue
            text = check.get("message", "")
            if check["name"] in ("source", "metadata", "build_preflight"):
                # An audit's own output is long and in English: the findings are counted and named instead, and the
                # output stays with `resume`. A step that already says the same is not repeated.
                text = audit_text.summary(text, check) or autopilot.short(check["name"], text)
                if any(said.startswith(text) for said in stops):
                    continue
            stops.append(text)
        versions = source_version.source_versions(profile.get("repo"), "android" if release["platform"] == "android" else "apple")
        artifact = next((c for c in result.get("checks", []) if c["name"] == "artifact"), {})
        intended = f'{release["version"]} ({release["build"]})'
        actual = intended if artifact.get("state") == "pass" else artifact.get("message") or "未照合"
        overview = [f"申請予定 {intended}　成果物 {actual}", "ソース " + ("、".join(f"{k} {v}" for k, v in versions.items()) or "未確認")]
        entry = {"id": release["id"], "state": result["state"], "progress": progress,
                 "stops": list(dict.fromkeys(x.strip() for x in stops if x.strip())),
                 "details": overview + trace[release["id"]]}
        if to_store:
            if broken:
                entry["store_written"] = ["途中で止まったため、ストアへ書いたかどうかは、この結果からは分かりません。履歴で確かめてください。"]
                unsure = True
            else:
                entry["store_written"], went = store_written(db, release, progress)
                wrote |= went
                unsure |= bool(submission_in_doubt(db, release, progress))
        done.append(entry)
        warnings += version_warnings(profile, release).get("version_warnings", [])
    # The failed build of a version is one piece of work: the track without an artifact step does not list it again
    # while another track of the same version carries that step.
    carried = {(release["platform"], release["version"], release["build"]) for release, _, steps in rows
               if any(step["code"] == "artifact" and step["state"] != "complete" for step in steps)}
    rows = [(release, target, [step for step in steps if step["code"] != "build_failed"
                               or (release["platform"], release["version"], release["build"]) not in carried])
            for release, target, steps in rows]
    left = autopilot.handoff(rows, profile["repo"], to_store=to_store)
    for message, versions in reversed(failed.items()):
        left["agent"].insert(0, {"code": "recheck", "title": "このバージョンをもう一度確かめる", "why": message,
                                 "do": "少し待ってから、同じ go をやり直す。同じ結果が続くときは、アプリの設定とフォルダを確かめる。",
                                 "releases": versions, "commands": [f"go {profile['id']} --no-build"], "optional": False})
    store = wording.for_stores("ストアへの書込みはありません。署名確認でAppleの開発者アカウントに照会する場合があります。",
                               [release["platform"] for release in releases]) + GO_STORE_HELP
    if to_store:
        store = (("選択した版で" if only else "進行中の全版を対象に、")
                 + ("ストア照会・ビルド投入・下書き反映を進めました。" if wrote else
                    "ストアを照会しました。" + ("" if unsure else "ストアへ書いた工程はありません。"))
                 # What may have reached the store is never said as "nothing was written".
                 + ("ストアへ書いたかどうか分からないバージョンがあります。もう一度送らず、そのバージョンの store_written とストアの画面で確かめてください。"
                    if unsure else "")
                 + "各版でストアに書いたことは releases の store_written に、工程ごとの結果は progress にあります。")
        store += ("版ごとの保存済み承認か事前承認が有効なら審査提出も対象です。公開操作は行いません。" if submit else
                  "下書き限定のため、承認の有無にかかわらず審査提出も公開操作も行いません。")
    # Answers that stand for work still to do (an address to make, a page to publish) are in `left` already.
    missing = [item for item in guide.missing_report(profile, releases[0])["missing"] if item["key"] not in autopilot.FOLLOWS]
    unread = [identifier for versions in failed.values() for identifier in versions]
    # The condition a personal Play account has before production, said once the plan is "only me": the sheet's choice
    # only hints at it. The numbers come from the verified lead-time file; without it nothing is claimed.
    play, minimum = profile["targets"].get("android") or {}, guide.testers.play_minimum()
    personal = next((row for row in guide.lead_times("android") if row["id"] == guide.testers.PERSONAL_ID), None)
    tester_note = (f"テストは自分だけの予定です。個人のPlay開発者アカウントでは、製品版の前に、{minimum[0]}人以上が{minimum[1]}日以上続けて"
                   f"オプトインしたクローズドテストが必要です（{personal['source_url']}）。製品版まで出すなら、テスターを集める予定を本人に確かめてください。"
                   if minimum and personal and play.get("tester_plan") == "self" and play.get("play_account") in (None, "personal")
                   and any(r["platform"] == "android" and r["track"] == "production" for r in releases) else "")
    return {"state": "in_progress" if rows else "unconfirmed", "app": profile["id"], "releases": done, "left": left,
            **({"tester_note": tester_note} if tester_note else {}),
            **({"skipped_published": published} if published else {}),
            **({"unanswered": [{"key": item["key"], "title": item["title"]} for item in missing]} if missing else {}),
            **({"version_warnings": warnings} if warnings else {}),
            **({"listing_taken": {"files": taken, "note": "アプリのフォルダにある文章を、空だった原稿へそのまま写しました。いまのアプリと合うか読み直してください。"}}
               if taken else {}),
            **({"listing_held": {"files": not_taken, "note": "アプリのフォルダにある審査メモは、連絡先やサインイン情報の形を含むため、写していません。"
                                 "連絡先とサインイン情報はApp Store Connectに直接入力し、審査メモにはそれ以外を書いてください。"}}
               if not_taken else {}),
            **({"build_settings": settings} if any(item["filled"] or item["open"] for item in settings.values()) else {}),
            **({"mac_setup": mac} if mac else {}),
            **({"build_held": "ソースか配布設定の指摘を直すまで、ビルドは後回しにしました。"} if held else {}),
            "store": store,
            "next": (f"照合できない版があります: {', '.join(unread)}。" if unread else "") + autopilot.outcome(left)}


def declaration_revision(db, profile, answers, confirmation):
    """Show the affected versions and bind the subsequent save to the same declarations and overrides."""
    updated, changes = guide.revise_declarations(profile, answers)
    impacts, inputs = [], []
    for row in db.execute("SELECT data FROM releases WHERE json_extract(data,'$.app')=? ORDER BY id", (profile["id"],)):
        release = json.loads(row["data"])
        platform = release["platform"]
        before = profile["targets"].get(platform)
        after = updated["targets"].get(platform)
        if not before or before == after:
            continue
        previous, current = checklist(release, before), checklist(release, after)
        inputs.append((release["id"], previous["revision"], current["revision"]))
        old = {item["key"]: item["value"] for item in previous["fields"]}
        new = {item["key"]: item["value"] for item in current["fields"]}
        affected = [guide.FIELDS[key]["title"] for key in APP_DECLARATIONS if old.get(key) != new.get(key)]
        if affected:
            impacts.append(release["id"] + "　" + "、".join(affected) + "を変更。申告の準備・申告・提出前チェックリストを再確認。")
        else:
            impacts.append(release["id"] + "　この版の回答を維持（版別に保存済み、または対象外）。")
    token = fingerprint([profile, updated, inputs])
    preview = {"changes": changes, "impacts": impacts, "confirmation": token}
    if confirmation is None:
        return profile, preview
    if confirmation != token:
        raise ValueError("申告か対象版が変わりました。最新の変更内容を確認し直してください。")
    save_config(db, "profiles", updated)
    return updated, None


def start_missing(folder, db, args):
    if not (args.app and args.missing):
        raise ValueError("登録済みのアプリに足りない質問を出すには、--app <アプリID> と --missing を一緒に指定してください。")
    if args.finish or args.register:
        raise ValueError("--missing は --finish・--register とは一緒に使えません。")
    fetch(db, "profiles", args.app)  # before the lock: an ID that is not an app's makes no lock file
    with lock(folder / (args.app + ".lock")):
        profile = fetch(db, "profiles", args.app)
        row = db.execute("SELECT data FROM releases WHERE json_extract(data,'$.app')=? ORDER BY id", (args.app,)).fetchone()
        if not row:
            raise ValueError("このアプリには登録済みの版がありません。")
        release = json.loads(row["data"])
        review = getattr(args, "review_declarations", False)
        confirmation = getattr(args, "confirm_declarations", None)
        if confirmation is not None and not (review and args.answers_json is not None):
            raise ValueError("訂正する申告と変更内容の確認値を一緒に指定してください。")
        if args.answers_json is None:
            return {"start_missing": guide.declaration_editor(profile, release)}
        try:
            answers = json.loads(args.answers_json)
        except ValueError:
            raise ValueError("回答をJSONオブジェクトで指定してください。") from None
        if review:
            updated, preview = declaration_revision(db, profile, answers, confirmation)
            return {"start_missing": {**guide.declaration_editor(updated, release), "preview": preview}}
        updated, added, kept = guide.apply_missing(profile, release, answers)
        carried = []
        if added:
            check = folder / f".start-missing-{args.app}.json"
            check.write_text(json.dumps({**updated, "targets": {
                platform: {key: value for key, value in target.items() if key not in ("platform", "ids_filled")}
                for platform, target in updated["targets"].items()}}))
            try:
                updated = profile_from(check)
            finally:
                check.unlink(missing_ok=True)
            carried = replace_profile(db, args.app, profile, updated)
        written = regions_to_releases(db, updated, added)
        result = {**guide.declaration_editor(updated, release), "added": added, "kept_unchanged": kept,
                  "releases_updated": carried}
        if written:
            result.update(regions_written=written,
                          regions_note="配信する国・地域の答えを、まだ決まっていなかったバージョンの配信地域に入れました。"
                                       "すでに配信地域を決めたバージョンは変えていません。")
        if kept:
            result.update(kept_answers=guide.kept_words(updated, kept),
                          kept_note="すでに決めた答えは変えていません。" + guide.DECIDED_NOTE)
        return {"start_missing": result}


def regions_to_releases(db, profile, added):
    """An answer to "which countries", given after the app was registered, put on the versions that have no countries
    yet, the way registering with the answer would have written it. Only the production and closed versions of the store
    the answer was added for, and only where neither countries nor "worldwide" is set and the version's own checklist
    has no answer: a version whose countries were decided, by hand or with an approval, is never changed. Returns the
    version IDs written."""
    stores = {name.split(".")[0] for name in added if name.split(".", 1)[-1] in ("distribution", "distribution_countries")}
    written = []
    for row in list(db.execute("SELECT data FROM releases WHERE json_extract(data,'$.app')=? ORDER BY id", (profile["id"],))):
        release = json.loads(row["data"])
        platform, target = release["platform"], profile["targets"].get(release["platform"])
        answered = (release.get("intake") or {}).get("answers", {}).get("regions")
        if (platform not in stores or not target or release.get("track") not in ("production", "closed")
                or release.get("regions") or release.get("region_scope") or answered not in (None, "", guide.PENDING)):
            continue
        # 追加のときと同じ材料で、除く国を決める: アプリ全体の答えと、このバージョンの課金の有無。
        values = {**guide._saved_answers(profile), "distribution": target.get("distribution"),
                  "distribution_countries": ",".join(target.get("distribution_countries") or [])}
        if type(release.get("purchases")) is bool:
            values["purchases"] = "yes" if release["purchases"] else "no"
        fields = distribution.release_fields(values, platform, release["track"])
        if not fields:
            continue
        release.update(fields)
        release["regions"] = sorted(set(release.get("regions") or []))
        save_config(db, "releases", release)
        written.append(release["id"])
    return written


def version_scopes(db, release):
    """The scopes a release's own store readings sit under: the current target's version scope, and the one each saved
    version-level reading was written with (changing a store ID later changes the app scope)."""
    marks = ",".join("?" * len(VERSION_STATE_ITEMS))
    scopes = {row["scope"] for row in db.execute(
        f"SELECT DISTINCT scope FROM store_states WHERE release=? AND item IN ({marks}) AND item NOT IN ({','.join('?' * len(storestate.DECLARATION_ITEMS))})",
        (release["id"], *VERSION_STATE_ITEMS, *storestate.DECLARATION_ITEMS))}
    try:
        target = fetch(db, "profiles", release["app"])["targets"][release["platform"]]
        scopes.add(fingerprint([readback_scope(target), release["id"]]))
    except (KeyError, ValueError, TypeError):
        pass
    return sorted(scopes)


def archive_releases(folder, db, args):
    """版を一覧から外す（既定）、戻す、または確認つきで台帳から消す。台帳は書き換えるが、ストアには何も送らない。"""
    if args.app:
        rows = [json.loads(row["data"]) for row in db.execute("SELECT data FROM releases WHERE json_extract(data,'$.app')=? ORDER BY id", (args.id,))]
    else:
        rows = [fetch(db, "releases", args.id)]
    if not rows:
        raise ValueError("対象の版が見つかりません。`list` でIDを確認してください。")
    ids = [row["id"] for row in rows]
    if args.delete or args.confirm_delete:
        if args.restore:
            raise ValueError("--restore と --delete は同時に指定できません。")
        if not args.confirm_delete:
            return {"archive": {"state": "confirm_required", "releases": ids,
                                "message": "完全な削除です。版の記録・証跡・読み戻し・テスト結果と、この版について画面から読み戻した申告・条件を台帳から消し、元に戻せません"
                                           "（プロファイル、ファイル、アカウント・契約などアプリ単位の読み戻しは残ります。"
                                           "台帳の自動の控えには、控えが入れ替わるまで残ります）。"
                                           "一覧から外すだけなら `archive` だけで足ります。消すなら同じIDを --confirm-delete に渡してください。"}}
        if args.confirm_delete != args.id:
            raise ValueError("--confirm-delete には、対象と同じIDを渡してください。")
        with lock(folder / (rows[0]["app"] + ".lock")), db:
            for release in rows:
                identifier = release["id"]
                for table in ("evidence", "operations", "test_observations", "readbacks"):
                    db.execute(f"DELETE FROM {table} WHERE release=?", (identifier,))
                # Readings kept for this version (declarations, listing text, pricing, the version's store conditions)
                # go with it, so registering the same ID again starts clean. Readings about the app itself (account,
                # agreements, the health or finance declarations) stay: the app and its profile are not removed.
                for scope in version_scopes(db, release):
                    db.execute("DELETE FROM store_conditions WHERE scope=?", (scope,))
                db.execute(f"DELETE FROM store_states WHERE release=? AND item IN ({','.join('?' * len(VERSION_STATE_ITEMS))})",
                           (identifier, *VERSION_STATE_ITEMS))
                db.execute("DELETE FROM releases WHERE id=?", (identifier,))
                if not db.execute("SELECT 1 FROM releases WHERE json_extract(data,'$.app')=? AND json_extract(data,'$.platform')=?",
                                  (release["app"], release["platform"])).fetchone():
                    db.execute("DELETE FROM settings WHERE id=?", (standing.setting_id(release),))
        return {"archive": {"state": "deleted", "releases": ids}}
    changed = []
    with lock(folder / (rows[0]["app"] + ".lock")):
        for identifier in ids:
            # Read again under the lock: another command may have saved the release since it was listed above.
            release = fetch(db, "releases", identifier)
            if bool(release.get("archived")) == (not args.restore):
                continue
            if args.restore:
                release.pop("archived", None)
            else:
                release["archived"] = now()
            save_config(db, "releases", release)
            changed.append(release["id"])
    # What was put away is out of every list from here on: the way back is said with the result.
    back = f"`archive {args.id} {'--app ' if args.app else ''}--restore`"
    return {"archive": {"state": "restored" if args.restore else "archived", "releases": changed, "unchanged": [i for i in ids if i not in changed],
                        **({"note": f"一覧から外しました。記録は残っています。戻すときは {back} を実行します。"}
                           if changed and not args.restore else {})}}


def version_warnings(profile, release, *seen):
    """登録した版（と読み戻した版）が、ソースの版名と食い違うときの警告。保存や判定は変えない。"""
    platform = "android" if release["platform"] == "android" else "apple"
    warnings = []
    for version in dict.fromkeys([release["version"], *seen]):
        for text in source_version.mismatch(profile.get("repo"), platform, version):
            if text not in warnings:
                warnings.append(text)
    return {"version_warnings": warnings} if warnings else {}


def record_identity(db, target, release, args):
    if args.surface in ("test_store", "production_store"):
        if args.device or not args.source or not args.state or not args.build:
            raise ValueError("対象ストアの状態・ビルド・管理画面URLを指定してください。")
        if ((args.surface == "test_store" and testing_scope(target, release) is None)
                or (args.surface == "production_store" and release["track"] != "production")):
            raise ValueError("案件のストア工程と照会種別が一致しません。")
        if release["platform"] == "android":
            import play_screen
            # What was typed is checked first: a wrong URL or a store ID that is not registered is refused without
            # leaving a failed reading in the ledger (that would replace the next steps with one blocked step).
            source = console_source(args.source, target, app_required=True)
            try:
                result = play_screen.verify(target, release, source, args.state, args.build, args.version)
            except ValueError as exc:
                save_readback(db, target, release, args.surface, "",
                              {"source": "play_screen", "outcome": "unconfirmed", "message": str(exc)})
                raise
            save_readback(db, target, release, args.surface, "", result)
            return saved_readbacks(db, target, release)
        source = console_source(args.source, target, app_required=True)
        result = {"source": "console", "reference": source, "outcome": "observed", "state": token(args.state),
                  "build": token(args.build), "version": token(args.version)}
        if args.version != release["version"]:
            raise ValueError("管理画面で対象の版を確認してください。")
        save_readback(db, target, release, args.surface, "", result)
    else:
        if not args.device or not args.device.strip() or not args.note or not args.note.strip() or not args.build:
            raise ValueError("端末名、表示された版・ビルドと確認方法を指定してください。")
        privacy_text.refuse(args.note, "確認方法")
        privacy_text.refuse(args.device, "端末名")
        version, build = token(args.version), token(args.build)
        matches = (version, build) == (release["version"], release["build"])
        result = {"source": "app_settings" if args.surface == "running_app" else "device_manual",
                  "outcome": "matches" if matches else "mismatch", "version": version, "build": build,
                  "message": args.note.strip()}
        save_readback(db, target, release, args.surface, args.device.strip(), result)
    return saved_readbacks(db, target, release)


def record_store_state(db, target, release, args):
    """Take one item that was read back from the store's own screen into the ledger, with the console URL it came from.
    Declarations go to the existing store conditions and the version state to the store readbacks, so `resume` reads
    them the way it reads any store reading. Nothing here approves, submits or publishes."""
    if not args.item:
        return {"store_states": store_state_report(db, target, release), "items": storestate.known()}
    item = storestate.canonical(args.item)
    if item not in storestate.known():
        raise ValueError("項目は次のいずれかを指定してください: " + "、".join(storestate.known()))
    if not args.source:
        raise ValueError("読み戻した管理画面のURLを --source で指定してください。")
    value = storestate.check_value(item, args.value)
    note = storestate.check_note(args.note)
    if item == storestate.RELEASE:
        surface = "production_store" if release["track"] == "production" else "test_store"
        if surface == "test_store" and testing_scope(target, release) is None:
            raise ValueError("案件のストア工程と照会種別が一致しません。")
        record_identity(db, target, release, argparse.Namespace(
            surface=surface, device=None, source=args.source, state=token(storestate.release_state(release["platform"], value)),
            build=args.build, version=args.version, note=None))
    elif item in storestate.DECLARATION_ITEMS:
        save_conditions(db, target, release, argparse.Namespace(
            values_json=json.dumps({"declarations": {item: value}}), source=args.source))
        _, release_scope = store_state_scopes(target, release)
        storestate.save(db, release, release_scope, item, value, console_source(args.source, target), note, "", now())
    else:
        source = console_source(args.source, target, app_required=True)
        if item == "managed_publishing" and release["platform"] != "android":
            raise ValueError("公開の管理はGoogle Playの版に記録します。")
        if item == "listing_text" and not store_state_inputs(release, None)["listing_text"]:
            raise ValueError("掲載文の読み戻しは、版に掲載文のフォルダ（metadata）を登録してから記録してください。"
                             "照合した手元の掲載文がないと、あとで掲載文を変えても記録が古くなったと分かりません。")
        app_scope, release_scope = store_state_scopes(target, release)
        scope = app_scope if storestate.OWN_ITEMS[item][1] == "app" else release_scope
        storestate.save(db, release, scope, item, value, source, note,
                        store_state_inputs(release, None).get(item, ""), now())
    return {"recorded": {"item": item, "value": value}, "store_states": store_state_report(db, target, release),
            "rule": "画面から読み戻した記録です。承認・送信・公開の代わりにはなりません。"}


def observed_intake(release, target, conditions):
    report = checklist(release, target)
    account = conditions.get("account", {}).get("value")
    agreements = conditions.get("agreements", {}).get("value")
    value = (account if account in {"sign_in", "identity"} else "agreement" if agreements == "action_required" else
             "ready" if account == "ready" and agreements == "active" else None)
    if value:
        field = next(item for item in report["fields"] if item["key"] == "account_setup")
        field.update(value=value, state="observed")
    if release["platform"] != "android":
        for field in report["fields"]:
            if field["key"] == "encryption":
                field["hint"] = apple_screen.comparison(release, conditions)["france"] + "。" + field["hint"]
    return report


def attach_workflow(db, target, release, state, keys=None, *, memo=None):
    readbacks = saved_readbacks(db, target, release)
    edit = history(db, release, "play-edit") if release["platform"] == "android" else []
    artifact = next((item for item in state["checks"] if item["name"] == "artifact"), {})
    if artifact.get("state") in ("pending", "blocked") and (note := build_failure_note(db, release)):
        # A build that failed again in this run replaces what the one before it said.
        artifact["message"] = artifact["message"].partition("\n前回のビルド（")[0] + "\n" + note
    edit_current = bool(keys and edit and edit[0]["digest"] == fingerprint([target, keys, artifact.get("sha256")]))
    if keys:
        cover_submitted(db, release, state, keys, readbacks.get("production_store", {}))
    conditions = saved_conditions(db, target, release)
    account_condition = conditions.get("account", {}).get("value")
    agreement_condition = conditions.get("agreements", {}).get("value")
    account_check = next((item for item in state["checks"] if item["name"] == "account"), None)
    if (account_check and account_check["state"] == "pending" and account_condition == "ready" and agreement_condition == "active"
            and account_reading_current(conditions["account"], target, release, app_page=True)
            and account_reading_current(conditions["agreements"], target, release)):
        account_check.update(state="pass", message="対象アプリに紐づくアカウントと契約を、この版の登録後に管理画面で確認済みです。",
                             observed_at=min(conditions["account"]["observed_at"], conditions["agreements"]["observed_at"]))
    if account_condition in {"sign_in", "identity", "restricted"} or agreement_condition == "action_required":
        state["checks"].append(finding("account_setup", "blocked", "管理画面で認証、本人確認または規約・契約への対応が必要です。"))
    declarations = conditions.get("declarations", {}).get("fields", {})
    incomplete = [field for field, entry in declarations.items() if entry["value"] in {"pending", "draft"}]
    if release["track"] != "internal" and "child_law_attestation" in incomplete:
        state["checks"].append(finding("child_law_attestation", "blocked",
                                         "管理画面で児童関連法令の準拠保証が未確定です。"))
        incomplete.remove("child_law_attestation")
    if incomplete and release["track"] != "internal":
        state["checks"].append(finding("store_declarations", "blocked", "管理画面で未確定の申告があります。" + "、".join(incomplete)))
    store_regions = conditions.get("regions", {})
    included = sorted(set(release.get("region_excludes") or []) & set(store_regions["value"])) \
        if isinstance(store_regions.get("value"), list) else []
    if included:
        state["checks"].append(finding("store_regions", "blocked", f"配信から外す予定の国がストアで選ばれています: {', '.join(included)}。",
                                       missing=[], unexpected=included, **store_regions))
    elif release["track"] != "internal" and release.get("regions") and isinstance(store_regions.get("value"), list):
        planned, saved = set(release["regions"]), set(store_regions["value"])
        if planned != saved:
            missing, unexpected = sorted(planned - saved), sorted(saved - planned)
            state["checks"].append(finding("store_regions", "blocked",
                f"予定とストアの配信地域が異なります。未設定: {', '.join(missing) or 'なし'}／予定外: {', '.join(unexpected) or 'なし'}。",
                missing=missing, unexpected=unexpected, **store_regions))
    if "tester_plan" in target and testing_scope(target, release) is not None:
        plan, ready = target["tester_plan"], target.get("tester_emails", "pending")
        # テスター一覧を画面で読み戻して「割り当て済み」と記録した版には、アドレス待ちを出さない（方針が未定なら出す）。
        assigned = storestate.complete(store_state_report(db, target, release), "tester_list")
        if plan == "pending" or ready != "ready" and not assigned:
            state["checks"].append(finding(
                "testers", "blocked" if plan == "pending" else "pending",
                "テスターが未定です（方針: " + {"self": "A 自分のアカウントだけ", "others": "B 知人・協力者も加える"}.get(plan, "未定") + "）。"
                if plan == "pending" else "テスターのメールアドレスがまだ集まっていません。ストア画面に入力する直前に本人から受け取ります（保存しません）。",
                # iOSの製品版はTestFlightの工程も持つが、テスターがいなくても審査には提出できる。
                **({"category": "decision"} if release["track"] == "production" else {})))
    restriction = account_restriction(release, target)
    if restriction and restriction["state"] != "ok":
        state["checks"].append(finding("play_account", restriction["state"] if restriction["state"] == "blocked" else "pending",
                                       restriction["message"], restricted=[row["code"] for row in restriction["restricted"]],
                                       source_url=restriction.get("source_url", "")))
    if release["track"] == "production" and "contact_public" in target:
        chosen = contacts.decision(target)
        if chosen["public"] == "pending" or chosen["private"] == "pending":
            stops = [f"{row['title']}（{row['needed_before']}）" for row in contacts.summary(target)["kinds"]
                     if row["policy"] == "pending" and (row["key"].startswith("play_") and release["platform"] == "android"
                                                      or row["key"].startswith("apple_") and release["platform"] != "android")]
            state["checks"].append(finding(
                "contacts", "blocked", "連絡先メールが未定です。次の画面で止まります: " + "、".join(stops) + "。"
                "使うアドレスの種類を決めてください（アドレス自体は保存しません）。"))
        elif chosen["ready"] != "ready":
            state["checks"].append(finding(
                "contacts", "pending", "連絡先メールのアドレスがまだ作成済みではありません。" + contacts.WHEN_CREATE
                + "ストア画面に入力する直前に、アドレスをあなたから受け取ります（保存しません）。"))
    if release["track"] == "production":
        for item in state["checks"]:
            if item["name"] == "metadata" and item["state"] == "pass":
                item["weak_points"] = listing_copy.weak_points(
                    item.get("message"), "google" if target["platform"] == "android" else "apple", state["images"])
    if release["track"] == "production" and "listing_copy" in target:
        audited = any(item["name"] == "metadata" and item["state"] == "pass" for item in state["checks"])
        message = listing_copy.check_message(target, audited)
        if message:
            state["checks"].append(finding("listing_copy", message[0], message[1]))
    if release["track"] == "production" and target.get("public_pages_status", "live") != "live":
        undecided = target.get("public_pages", "later") == "later"
        published = pages.published_pages(profile_repo(db, release["id"]))
        state["checks"].append(finding(
            "public_pages", "blocked" if undecided else "pending",
            ("プライバシーポリシーとサポートページの置き場所が未定です。" if undecided else
             "プライバシーポリシーとサポートページがまだ公開されていません。") + "決める・公開する期限は " + pages.WHEN
            + (" " + pages.published_message(published) if published else "")))
    if release["platform"] == "android" and release["track"] == "production":
        access = conditions.get("production_access", {"value": "unknown"})
        if production_access_blocked(conditions):
            counts = [f"{STORE_CONDITIONS[key][0]}: {conditions[key]['value']}"
                      for key in ("opted_in_testers", "minimum_testers", "minimum_days")
                      if type(conditions.get(key, {}).get("value")) is int]
            suffix = f"（{'、'.join(counts)}）" if counts else ""
            state["checks"].append(finding("production_access", "blocked", "Play Consoleで製品版アクセスが未付与です。" + suffix, **access))
        elif release.get("first") is True and (access["value"] == "unknown" or access.get("unavailable_since")):
            state["checks"].append(finding("production_access", "pending",
                                            "初回配信の製品版アクセスをPlay Consoleの対象アプリで照合してください。", **access))
    if release["track"] == "production":
        tests = [state["testing"]] if "testing" in state else linked_test_statuses(db, target, release, memo=memo)
        issues = [f"{test['channel']} · {item['device']} · {item['operation']}"
                  for test in tests for item in latest_qa_issues(test) if item["severity"] in {"critical", "high"}]
        if issues:
            state["checks"].append(finding("test_regressions", "blocked", "対象ビルドの実機QAで観測した重大な問題\n" + "\n".join(issues),
                                           category="observed_failure"))
    state.update(readbacks=readbacks, store_conditions=conditions_report(release, conditions),
                 store_states=store_state_report(db, target, release),
                 intake=observed_intake(release, target, conditions), draft_settings={
        "play_staging": bool(target.get("play_staging")), "play_production": play_production(target, release),
        "managed_publishing": managed_publishing(db, target, release), "play_edit_state": (
            edit[0]["state"] if edit_current else "changed" if edit else None),
        "api_ready": auth_checks(target, release)[0]["outcome"] == "credential_present",
        "upload_ready": (target.get("issuer_id") and target.get("transporter_key_id") and
                         (artifact.get("format") in {".ipa", ".pkg"})),
        "listing_verified": bool(keys and (draft := saved_listing_draft(db, target, release, keys, state.get("images", []))) is not None
                                 # Encryption that needs documents is declared on the store's own screen, not through `draft`.
                                 and not set(draft.get("required", ())) - {"export_compliance"}),
        "review_verified": bool(keys and any(row["digest"] == fingerprint([readback_scope(target), keys["storefront"]])
                                               and row["state"] == "verified" for row in history(db, release, "review-draft"))),
        "local_draft_prepared": bool(keys and any(row["digest"] == fingerprint([keys, "test" if release["track"] != "production" else "production"])
                                                   and row["state"] == "console_required" for row in history(db, release, "resume-local_draft"))),
    })
    # What the last `draft` of this listing could not send, in the person's words, so the step that comes back says why.
    kept = saved_listing_draft(db, target, release, keys, state.get("images", [])) if keys else None
    if kept and (left := draft_left(kept.get("required"), review_access(release, target) is None)):
        state["draft_settings"]["listing_left"] = left
    state["checks"] = list({item["name"]: item for item in state["checks"]}.values())
    if found := saved_apple_results(db, target, release):
        state["apple_results"] = found
    state["rejection_fixed"] = bool(rejection_fix(db, target, release))
    if release["platform"] == "android" and not state["rejection_fixed"]:
        state["play_fix_needed"] = bool(returned_submission(db, target, release))
    if note := latest_rejection_note(db, target, release):
        state["review_note"] = note
    state["published_record"] = published_record(db, release, readback_scope(target))
    if release["track"] == "production":
        proof = next((item for item in state["checks"] if item["name"] == "publication"), {})
        plan = publication_plan(db, target, release, conditions, proof)
        state["publication_plan"] = plan
        if plan["issue"] or proof.get("state") == "stale":
            state["published_record"] = False
            if proof.get("state") == "pass":
                proof.update(state="stale", message=plan["issue"])
                state["next"] = plan["issue"]
    if state["published_record"]:
        row = db.execute("SELECT time,data FROM evidence WHERE release=? AND name='published_record' AND state='pass'",
                         (release["id"],)).fetchone()
        if row:
            proof = json.loads(row["data"])
            links = [item["url"] for item in proof.get("storefronts", []) if item.get("matches") and item.get("url")]
            state["arrival"] = {"date": row["time"], "regions": proof.get("regions") or [],
                                "page": links[0] if links else None}
    if release.get("update"):
        state["previous_review"] = apple_screen.previous_review(db, release, target)
    if release["platform"] != "android":
        state["region_comparison"] = apple_screen.comparison(release, conditions)
        if release["track"] == "production" and keys:
            state["apple_screen"] = apple_screen.route(db, target, release, state, keys)
    state["workflow"] = workflows(release, state, readbacks)
    attach_requests(db, target, release, state, keys)
    return state


def attach_requests(db, target, release, state, keys=None):
    """Adds `ask` to the next step of each phase when the Mac app hands that step over (journey.ASKED): the text to paste
    into an AI assistant and the folder to open. Adds `question` when an answer settles the step (journey.DECIDED): what
    the app asks on its own screen. Both are part of the view and nothing is saved. autopilot is loaded only for a
    release that stands on such a step."""
    for phase, trip in state["workflow"]["journey"].items():
        step = trip["next"]
        if step and (step["code"] in ASKED or step.get("at_store")):
            # Persist no paths, request text, declarations or credentials on the Mac.
            ledger = db.execute("PRAGMA database_list").fetchone()[2]
            code = step["code"]
            key = code if code in ASKED and code != "screenshots" else "storefront"
            step["handoff_key"] = fingerprint([ledger, release["id"], phase, code, step.get("device"),
                                                (keys or {}).get(key), target.get("bundle"), target.get("store_id"),
                                                target.get("listing_copy"), target.get("locales"), step.get("at_store"),
                                                step.get("actionable_output") or step.get("output") or step.get("reason"), release.get("pack"),
                                                release.get("metadata")])
        if step and step["code"] in ASKED:
            found = autopilot.request(step, release, target, state.get("app") or release["app"], state.get("repo"),
                                      Path(ledger).parent if ledger else None)
            if found:
                step["ask"] = found
        elif step and step["code"] in DECIDED:
            found = autopilot.question(step, fetch(db, "profiles", release["app"]), release)
            if found:
                step["question"] = found


def incomplete_snapshot(db, target, release, message, *, memo=None):
    # The audits read the source through Git. Without it nothing was found: the step says what makes it readable.
    cause = ({"cause": "no_git"} if message == NO_GIT else
             {"cause": "no_folder"} if message.startswith(("アプリのフォルダが見つかりません", "アプリのフォルダを読めません")) else {})
    state = {"checks": [finding("source", "not_checked", message, **cause)], "regions": release.get("regions", []),
             "can_run_qa": False, **testing_section(db, target, release, memo=memo)}
    return attach_workflow(db, target, release, state, memo=memo)


def update_basis(release, source, artifact):
    metadata = release.get("metadata")
    pack = release.get("pack")
    return {"source": source, "artifact": artifact.get("sha256"),
            "listing": tree_digest(Path(metadata)) if metadata and Path(metadata).is_dir() else None,
            "images": tree_digest(Path(pack)) if pack and Path(pack).is_dir() else None}


def apple_size_classes(platform, images):
    """A report beside the screenshots check: which Apple device size each accepted image can be treated as. It never
    changes the check's state or message."""
    rows = size_report(images) if images and platform in APPLE_SCREENSHOT_PLATFORMS else []
    return {"size_classes": rows} if rows else {}


def required_sizes(target, release, images):
    """The sizes Apple's page names as required for the target's platform (iPhone and iPad for iOS, Mac for macOS),
    judged from each image's pixel size (screenshot_sizes.required_gaps). Empty for a platform Apple's page does not
    cover and while no image was accepted: an unregistered pack stays not started."""
    if target["platform"] not in APPLE_SCREENSHOT_PLATFORMS or not images:
        return {}
    devices = prefill(release, target)[0].get("supported_devices")
    return required_gaps(images, default_locale=target["locales"][0], supported_devices=devices,
                         platform=target["platform"])


def record_capture(folder, db, args):
    release = fetch(db, "releases", args.id)
    target = fetch(db, "profiles", release["app"])["targets"][release["platform"]]
    if args.device_action == "restore":
        row = next((item for item in capture_history(db, release) if item["event"] == args.event and item.get("backup")), None)
        if row is None:
            raise ValueError("この版で退避した画像の記録を指定してください。")
        if release.get("pack") and Path(release["pack"]).resolve() in Path(args.out).expanduser().resolve().parents:
            raise ValueError("復元先は素材パックの外にしてください。")
        device_capture.keep_out_of_guarded(Path(args.out).expanduser().resolve().parent, folder, ROOT)
        return device_import.restore_original(row, args.out)
    if args.device_action == "history":
        return {"history": capture_history(db, release)}
    source = device_capture.check_out(args.source, folder, ROOT)
    if release.get("pack") and Path(release["pack"]).resolve() in (source, *source.parents):
        raise ValueError("素材パックの外にある撮影原本を指定してください。")
    rows = device_import.record_originals(source, target["platform"], target["locales"], args.slot, args.locale, args.locale_map)
    return {"history": capture_history(db, release, "shoot", rows)}


def import_capture(db, args):
    """`device-capture import`: the plan for putting the pictures a capture folder holds into the release's pack, or (with
    the plan's value) the import. The pack and the listing languages are the registered ones, not paths typed here. After
    an import, the pack's own size reports are shown as information; they do not decide whether the import happened."""
    release = fetch(db, "releases", args.id)
    target = fetch(db, "profiles", release["app"])["targets"][release["platform"]]
    record = getattr(args, "record_only", False)
    result = device_import.run(args.id, release.get("pack"), target["platform"], target["locales"], target.get("slots", {}),
                               args.source, locale=args.locale, locale_map=args.locale_map, slot=args.slot, pick=args.pick,
                               reviewed=None if record else args.reviewed, replace_stale=args.replace_stale)
    if record or result["state"] == "imported":
        items = [{**{key: item[key] for key in ("slot", "locale", "number", "source_sha256")},
                  "path": item["source"], "sha256": item["source_sha256"]} for item in result["items"]]
        if record:
            confirmation = result["review"].get("value")
            if not confirmation or (args.reviewed is not None and confirmation != args.reviewed):
                raise ValueError("目視対象の画像と確認値を計画で再確認してください。")
            if not result.get("composed") and args.reviewed is None:
                raise ValueError("撮影原本は device-capture record で記録してください。")
        if result.get("composed"):
            capture_history(db, release, "compose", items)
        if args.reviewed is not None:
            capture_history(db, release, "look", items)
        if not record:
            for row, item in zip(items, result["items"]):
                row.update(path=str(Path(result["pack"]) / item["file"]), sha256=item["sha256"])
                if old := item.get("replaces"):
                    row.update(backup=str(Path(row["path"]).with_name(old["kept_as"])), backup_sha256=old["sha256"])
            capture_history(db, release, "import", items)
        else:
            result["recorded"] = "look" if args.reviewed is not None else "compose"
    images = result.pop("images", None)
    if images is not None:
        result.update(apple_size_classes(target["platform"], images))
        required = required_sizes(target, release, images)
        if required:
            result["required_sizes"] = required
    return result


def move_app(db, profile, new, confirm=None):
    """Point a registered app at the place its folder was moved or renamed to. Only the places change: what was
    registered, answered and recorded stays. The new place has to be a Git folder the audits can read. Nothing in the
    new folder says which app it is, so the first run saves nothing: it shows the two places, what would change and what
    looks wrong (the old folder is still there, a registered place is missing in the new one, the folder is inside
    another Git folder), with a confirmation value. The same value saves. A place saved by mistake is put right the same
    way, although the folder it was pointed at is still there."""
    old = Path(profile["repo"])
    if new == old:
        raise ValueError("登録済みの場所と同じです。変更はありません。")
    if not new.is_dir():
        raise ValueError(f"フォルダが見つかりません: {new}")
    git_source(new)

    def swapped(value):
        if isinstance(value, str) and (value == str(old) or value.startswith(str(old) + os.sep)):
            return str(new) + value[len(str(old)):]
        if isinstance(value, list):
            return [swapped(item) for item in value]
        return value

    places = {key: swapped(target[key]) for target in profile["targets"].values()
              for key in ("project", "workspace", "export_options") if isinstance(target.get(key), str)}
    rows = [json.loads(row["data"]) for row in
            db.execute("SELECT data FROM releases WHERE json_extract(data,'$.app')=? ORDER BY id", (profile["id"],))]
    listings = {swapped(release[key]) for release in rows for key in ("metadata", "pack")
                if isinstance(release.get(key), str) and swapped(release[key]) != release[key]}
    missing = sorted({place for place in (*places.values(), *listings)
                      if place.startswith(str(new) + os.sep) and not Path(place).exists()})
    top = subprocess.run(["git", "-C", str(new), "rev-parse", "--show-toplevel"], capture_output=True, timeout=60, check=False)
    top = Path(os.fsdecode(top.stdout).strip()).resolve() if not top.returncode and top.stdout.strip() else new
    warnings = [
        *([f"元のフォルダがまだあります: {old}。保存すると、このアプリの点検・ビルド・下書きは新しい場所だけを読みます。"
           "フォルダを写しただけのときは、元の場所のまま使えます。"] if old.exists() else []),
        *(["登録済みの場所のうち、新しいフォルダに無いものがあります: " + "、".join(missing)
           + "。別のアプリのフォルダか、中の構成が変わっています。"] if missing else []),
        *([f"このフォルダは、別のGitフォルダ（{top}）の中にあります。登録していたのがその中のフォルダでなければ、場所が違います。"]
          if top != new else [])]
    confirmation = fingerprint(["move-app", profile["id"], str(old), str(new), warnings])
    if confirm != confirmation:
        return {"state": "confirm_required", "app": profile["id"], "name": profile.get("name"), "from": str(old),
                "repo": str(new), "releases": [release["id"] for release in rows], "warnings": warnings,
                "confirmation": confirmation,
                "next": ("確認値が、いま表示した内容と合いません。もう一度確かめてください。" if confirm else "")
                        + "まだ保存していません。新しいフォルダの中身からは、同じアプリかどうかを確かめられません。"
                          f"「{profile.get('name') or profile['id']}」のフォルダがこの場所で合っていることを本人に確かめてから、"
                          f"`move-app {profile['id']} --repo <同じ場所> --confirm <confirmation>` で保存します。"}
    profile["repo"] = str(new)
    for target in profile["targets"].values():
        for key in ("project", "workspace", "export_options", "export_path", "archive", "bundletool"):
            if key in target:
                target[key] = swapped(target[key])
    save_config(db, "profiles", profile)
    changed = []
    for row in list(db.execute("SELECT data FROM releases WHERE json_extract(data,'$.app')=? ORDER BY id", (profile["id"],))):
        release = json.loads(row["data"])
        before = {key: release.get(key) for key in ("metadata", "pack", "artifact", "artifact_pattern")}
        after = {key: swapped(value) for key, value in before.items()}
        if after != before:
            release.update({key: value for key, value in after.items() if key in release})
            save_config(db, "releases", release)
            changed.append(release["id"])
    return {"state": "moved", "app": profile["id"], "from": str(old), "repo": str(new), "releases_updated": changed,
            "next": f"`resume {profile['id']} --prepare` で、新しい場所のソースを点検し直してください。"
                    "フォルダの外に置いた掲載原稿や素材の場所は変えていません。場所を間違えたときは、同じ move-app で正しい場所を登録し直せます。"}


def folder_must_be_there(repo):
    """Say that the app folder is gone (moved, renamed, or on a drive that is not connected) or cannot be read, with
    where it was looked for and what to do, instead of a system error or a general "check the settings"."""
    if problem := app_folder_problem(repo):
        raise ValueError(f"{problem[2]}。{problem[3]}")


def repo_reads(memo, repo):
    """git_source and declaration_source of one repository, read once per view (a list reads several releases of the
    same app). A repository that cannot be read is tried once per view as well: with a folder that does not answer, each
    try waits for git's time limit. Without a memo every call reads the repository again."""
    if memo is None:
        folder_must_be_there(repo)
        return git_source(repo), declaration_source(repo)
    cached = memo.setdefault("repos", {})
    if repo not in cached:
        try:
            folder_must_be_there(repo)
            cached[repo] = (git_source(repo), declaration_source(repo))
        except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
            cached[repo] = exc
    if isinstance(cached[repo], Exception):
        raise cached[repo]
    return cached[repo]


REPO_READERS = 8


def read_repos(memo, repos):
    """Fill `memo` for several repositories at the same time. Reading one waits mostly for git, so a list of many apps
    takes about as long as its slowest repository instead of the sum of all."""
    def read(repo):
        try:
            repo_reads(memo, repo)
        except (ValueError, OSError, subprocess.TimeoutExpired):
            pass  # kept in the memo; the release that needs it reports it
    memo.setdefault("repos", {})
    repos = list(dict.fromkeys(repos))
    if len(repos) > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(min(REPO_READERS, len(repos))) as pool:
            list(pool.map(read, repos))


def snapshot_images(target, release, memo):
    """Share a successful pack inspection across releases in one list. Each release checks its own required sizes."""
    pack, platform = release.get("pack"), target["platform"]
    locales, slots = target["locales"], target.get("slots", {})
    cache = memo.get("images") if memo is not None else None
    if (cache is None or not pack or not isinstance(slots, dict)
            or any(type(count) is not int for count in slots.values())
            or any(not isinstance(locale, str) for locale in locales)):
        return inspect_images(pack, platform, locales, locales[0], slots)
    # Both orders matter to the messages, and the first locale is the default for images without a language.
    key = (pack, platform, tuple(locales), locales[0], tuple(slots.items()))
    if key not in cache:
        images, problems = inspect_images(pack, platform, locales, locales[0], slots)
        if problems:
            return images, problems
        cache[key] = images
    return [image.copy() for image in cache[key]], []


def snapshot(db, profile, release, *, rules=None, memo=None, update_details=None, audit_inputs=False):
    """The state of one release. `memo` is for views only (list, status): it lets the view reuse one reading of a
    repository and a recorded full verification of an unchanged artifact. Gating commands pass none."""
    if release["platform"] not in profile["targets"]:
        # A profile written by hand (`register`) without the store of a version that is still in the ledger.
        raise ValueError(f"このバージョンのストア（{autopilot.STORE_OF.get(release['platform'], release['platform'])}）が、"
                         "アプリの登録にありません。アプリを追加し直すときに、対象ストアにこのストアも選んでください。")
    target = profile["targets"][release["platform"]]
    images, problems = snapshot_images(target, release, memo)
    required = required_sizes(target, release, images)
    problems = problems + required.get("gaps", [])
    notes = required.get("warnings", []) + required.get("unverified", [])
    artifact = artifact_status(target, release, db, memo)
    manifest_notes(profile["repo"], target, artifact)
    source, declared = repo_reads(memo, Path(profile["repo"]))
    rules = rule_digests() if rules is None else rules
    keys, legacy = context_keys(profile, target, release, source, images, artifact, declared=declared, rules=rules)
    # 判定は同じ指摘・成果物・申告・配信条件に限る。従来の記録は掲載内容まで一致する間にだけ移す。
    previous_review = fingerprint([keys["checklist"], artifact.get("sha256")])
    keys["finding_review"] = fingerprint([release["id"], keys["declarations"], artifact.get("sha256")])
    legacy["finding_review"] = fingerprint([keys["source"], legacy["checklist"], artifact.get("sha256")])
    # 素材パックが未登録なのは未着手。登録した内容の不備だけを要対応にする。
    composed = composer.composed_report(release.get("pack"))
    notes = notes + composer.composed_lines(composed)
    # tiger_screen_shot が書いた各画像の文字（osg.texts）。強い表現は止め、翻訳漏れなどは確かめる点として添える。
    texts = osg_texts.osg_report(release.get("pack"), target["platform"])
    text_stops, text_notes = osg_texts.osg_lines(texts)
    if problems != [EMPTY_PACK]:
        problems = problems + text_stops
    notes = notes + text_notes
    shots = ("pending" if not release.get("pack") or problems == [EMPTY_PACK] else "blocked" if problems
             else "stale" if composed.get("stale") else "pass")
    stages = [finding("screenshots", shots,
                      "\n".join(problems + notes) if problems else
                      "\n".join([f"{len(images)} 枚の掲載画像を照合しました。", *notes]),
                      **apple_size_classes(target["platform"], images),
                      **({"required_sizes": required} if required else {}),
                      **({"composed": composed} if composed else {}),
                      **({"osg_texts": texts} if texts else {})), artifact]
    if target.get("preflight"):
        stages.append(observe(db, release, "build_preflight", keys["build_preflight"],
                              "アプリの配布設定を検査してください。"))
    terms_set = (registration_matches(release, target)
                 and (release.get("regions") or release.get("region_scope") == WORLDWIDE) and isinstance(release.get("price"), str)
                 and release["price"].strip() and release.get("publication")
                 and type(release.get("purchases")) is bool and type(release.get("first")) is bool)
    if terms_set and release.get("region_scope") == WORLDWIDE and not release.get("regions"):
        # 予定は「全世界（除外を引く）」で決まっている。ストアが実際に選んでいる国は、読み戻しと送信直前の照合で確かめる。
        conditions = ("配信条件を登録しました。全世界配信の予定です" + (f"（除外: {', '.join(release['region_excludes'])}）"
                      if release.get("region_excludes") else "") + "。公式ストアで選ばれている国は、"
                      + ("送信の直前にApp Store Connectから読み戻し、確認票に出します。" if release["platform"] != "android" else
                         "Play Consoleで設定したあとに record-store-conditions で読み戻して照合します。"))
    elif terms_set:
        conditions = "配信条件を登録しました。"
    else:
        conditions = "価格・地域・支援購入・公開方式・初回扱いを確定してください。"
    stages.append(finding("conditions", "pass" if terms_set else "pending", conditions))
    report = checklist(release, target)
    if release["track"] == "production":
        # 確認リストを保存する前でも、申告の未回答は指摘する。価格や地域は、上の配信条件が指摘する。
        pending = unanswered(report, (*BASE, *DECLARATIONS, "supported_devices") if report["saved_at"] else DECLARATIONS)
        if pending:
            stages.append(finding("intake_production", "pending", "開始時の確認リストで確認する項目\n" + "、".join(pending),
                                  category="decision"))
    source_check = observe(db, release, "source", keys["source"], "ソース監査を実行してください。")
    if source_check["state"] in {"pass", "blocked"} and "findings" in source_check:
        for item in source_check["findings"]:
            if not {"id", "severity", "title", "file", "fix"} <= item.keys():
                continue
            item["finding_key"] = fingerprint({name: item[name] for name in ("id", "severity", "title", "file", "fix")})
            # A recorded manual failure needs a new check. A package inspection cannot clear it.
            if item["id"].startswith("MANUAL-"):
                continue
            if item["severity"] == "high" and artifact["state"] == "pass" and source_check.get("audit_complete"):
                item["risk_confirmation"] = fingerprint(["owner-risk", keys["finding_review"], item["finding_key"]])
            for old in (previous_review, legacy["finding_review"]):
                carry_forward(db, release, "finding-" + item["finding_key"], keys["finding_review"], old)
            decision = observe(db, release, "finding-" + item["finding_key"], keys["finding_review"], "")
            if decision["state"] == "stale" and "resolution" not in item:
                item["review_stale"] = True
            if decision["state"] == "reviewed":
                detail = decision["decision"]
                if detail["outcome"] == "accepted_risk":
                    if (item.get("risk_confirmation") and detail.get("owner_confirm") == item["risk_confirmation"]
                            and detail.get("checked_by") == "person" and detail.get("release") == release["id"]
                            and detail.get("artifact_sha256") == artifact.get("sha256") and detail.get("checked_at")):
                        scope = {key: value for key, value in detail.items() if key != "owner_proof"}
                        if owner_auth.valid(detail.get("owner_proof"), "risk",
                                            release["id"] + "/" + item["id"], scope):
                            item["accepted_risk"] = scope
                            item.pop("resolution", None)
                        else:
                            item["review_stale"] = True
                            item["owner_notice"] = owner_auth.RENEW
                elif detail["outcome"] == "confirmed_issue":
                    item["confirmed_issue"] = decision["decision"]
                    if "resolution" in item:
                        item["automated_resolution"] = item.pop("resolution")
                elif "resolution" not in item:
                    item["resolution"] = decision["decision"]
        if source_check.get("audit_complete"):
            open_items = [item for item in source_check["findings"]
                          if item["severity"] in {"critical", "high"} and "resolution" not in item]
            accepted = [item for item in open_items if "accepted_risk" in item]
            source_check["state"] = ("blocked" if len(open_items) != len(accepted) else
                                     "acknowledged" if accepted else "pass")
            if accepted:
                source_check["message"] = f"未対応（承知のうえ） 高 {len(accepted)}件。本人の判断はこの版と成果物だけに有効です。\n" + source_check["message"]
        unresolved = dict.fromkeys(("critical", "high", "medium"), 0)
        resolved = 0
        for item in source_check["findings"]:
            if "resolution" in item:
                resolved += 1
            else:
                unresolved[item["severity"]] += 1
        source_check["finding_counts"] = {"unresolved": unresolved, "resolved": resolved}
    stages.append(source_check)
    for name, prompt in {"metadata": "掲載原稿を登録して監査してください。", **MANUAL}.items():
        if name in CARRIED:
            # 変える前の入力には検査ルールが入っていた。一致したなら、記録の時のルールは今のルールと同じ。
            carry_forward(db, release, name, keys[name], legacy[name], **({"rules": rules} if name == "checklist" else {}))
        check = observe(db, release, name, keys[name], prompt)
        if name == "checklist":
            rules_update(check, rules)
        stages.append(check)
    if db.execute("SELECT 1 FROM evidence WHERE release=? AND name='publication'", (release["id"],)).fetchone():
        stages.append(observe(db, release, "publication", keys["publication"], "公開状況を再確認してください。"))
    has_qa = db.execute("SELECT 1 FROM evidence WHERE release=? AND name='qa'", (release["id"],)).fetchone()
    if target.get("qa_command") or has_qa or target.get("qa_required"):
        qa = observe(db, release, "qa", keys["qa"], "対象成果物で登録済みQAを実行してください。")
        latest = db.execute("SELECT name FROM evidence WHERE release=? AND digest=? AND name IN ('qa','qa-attempt') "
                            "ORDER BY rowid DESC LIMIT 1", (release["id"], keys["qa"])).fetchone()
        if latest and latest["name"] == "qa-attempt" and qa["state"] != "blocked":
            qa.update({key: value for key, value in observe(db, release, "qa-attempt", keys["qa"], "").items() if key != "name"})
        # Only a recorded test result can establish a failure; an exit code alone cannot.
        qa["category"] = ("observed_failure" if qa["state"] == "blocked" else
                          "required" if target.get("qa_required", bool(target.get("qa_command"))) else
                          "unverified_risk" if qa["state"] == "not_checked" else "additional_qa")
        stages.append(qa)
    if release.get("update") and not audit_inputs:
        basis = update_basis(release, source, artifact)
        evaluation = updating.evaluate(db, profile["repo"], target, release, basis, images)
        stages.append(updating.readiness(db, profile["repo"], target, release, basis, images, evaluation=evaluation))
        if update_details is not None:
            update_details.update(basis=basis, images=images, evaluation=evaluation)
    store, console = STORES[target["platform"]]

    publication = next((item for item in stages if item["name"] == "publication"), None)
    blocked = next((item["message"] for item in stages if not cleared(item)), None)
    if publication and publication["state"] == "pass":
        blocked = "予定地域で対象版の公開を確認しました。"
    state = {"id": release["id"], "app": profile["name"], "platform": target["platform"], "store": store,
            "console": console, "bundle": target["bundle"], "store_id": target.get("store_id"),
            "repo": profile["repo"], "version": release["version"], "build": release["build"], "track": release["track"],
            "regions": release.get("regions", []), "images": images, "checks": stages, "operations": operation_statuses(db, release),
            "can_run_qa": bool(target.get("qa_command")), "answers_sha256": fingerprint(declared_answers(release, target)),
            "next": blocked or "対象版のストア状態を照会してください。",
            **testing_section(db, target, release, memo=memo)}
    return attach_workflow(db, target, release, state, keys, memo=memo), keys


def expand(argv, release):
    values = {key: release.get(key) or "" for key in ("version", "build", "artifact", "pack")}
    return [re.sub(r"\{(version|build|artifact|pack)\}", lambda match: values[match[1]], arg) for arg in argv]


def manifest_notes(repo, target, artifact):
    if target["platform"] != "ios" or artifact["state"] != "pass" or artifact.get("format") != ".ipa":
        return
    root = Path(repo).resolve()
    for raw, resource in target.get("privacy_manifest_sources", {}).items():
        source = root / raw
        if not source.resolve().is_relative_to(root) or not source.is_file() or not artifact.get("privacy_manifests", {}).get(resource):
            artifact.setdefault("unused_manifest_sources", []).append(raw)
            artifact["message"] = artifact.get("message", "") + f"\n未使用のPrivacy Manifest対応（元または同梱先がありません）　{raw} → {resource}"


def privacy_corrections(repo, target, artifact):
    if target["platform"] != "ios" or artifact["state"] != "pass" or artifact.get("format") != ".ipa":
        return {}
    root = Path(repo).resolve()
    packaged = artifact.get("privacy_manifests", {})
    corrections = {}
    for raw, resource in target.get("privacy_manifest_sources", {}).items():
        source = root / raw
        if not source.resolve().is_relative_to(root) or not packaged.get(resource):
            continue
        try:
            plist = plistlib.loads(source.read_bytes())
            if not isinstance(plist, dict) or plist.get("NSPrivacyAccessedAPITypes") != []:
                continue
            del plist["NSPrivacyAccessedAPITypes"]
            if manifest_digest(plist) == packaged[resource]:
                corrections[str(source)] = {"packaged_manifest": resource, "artifact_sha256": artifact["sha256"]}
        except (OSError, ValueError, TypeError):
            continue
    return corrections


def guard_details(report, code, platform, corrections=None):
    # Use the Fleet Sweep parser so deadlines and findings keep the same meaning in both workflows.
    import importlib.util
    spec = importlib.util.spec_from_file_location("storegate_fleet", ROOT / "scripts/fleet-sweep.py")
    fleet = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fleet)
    findings, summaries, coverages = fleet.parse_report(report)
    problem = fleet.integrity_problem(code, findings, summaries, coverages)
    if platform == "ios" and not problem and corrections:
        for item in findings:
            file, marker, _ = item["title"].partition(": NSPrivacyAccessedAPITypes is an empty array.")
            if marker and item["id"] == "APPLE-MANIFEST-API-TYPES-EMPTY" and file in corrections:
                item["resolution"] = corrections[file]
    coverage = False
    if not problem:
        state, ios, android, _web, macos, _reason = coverages[0]
        coverage = state == "complete" and {"ios": ios, "android": android, "macos": macos}[platform] == "1"
    if any(item["severity"] in {"critical", "high"} and "resolution" not in item for item in findings):
        return "blocked", findings, coverage
    return "pass" if coverage else "not_checked", findings, coverage


def guard_result(report, code, platform, corrections=None):
    return guard_details(report, code, platform, corrections)[:2]


def review_finding(db, profile, release, args):
    state, keys = snapshot(db, profile, release)
    checks = {item["name"]: item for item in state["checks"]}
    source = checks["source"]
    if checks["artifact"]["state"] != "pass" or not source.get("audit_complete"):
        raise ValueError("対象成果物の署名と、対象ストアを網羅した最新のソース監査を先に確認してください。")
    items = [item for item in source.get("findings", []) if item.get("finding_key") == args.finding]
    if len(items) != 1:
        raise ValueError("現在の監査から個別の指摘の確認値を指定してください。")
    if items[0]["id"].startswith("MANUAL-"):
        raise ValueError("手動確認の結果を .app-review-readiness.json に記録し直して、点検をやり直してください。")
    note, evidence = args.note.strip(), args.evidence.strip()
    if not note or not evidence:
        raise ValueError("指摘ごとの判断理由と、照合した根拠の参照先を入力してください。")
    privacy_text.refuse(note, "判断理由")
    privacy_text.refuse(evidence, "点検記録の場所")
    if args.outcome not in ("accepted_risk", "not_applicable", "verified_fixed", "confirmed_issue"):
        raise ValueError("指摘の判断を選んでください。")
    by = updating.proof(args, "pass", note, now())["checked_by"]
    decision = {"outcome": args.outcome, "note": note, "evidence": evidence, "checked_by": by,
                "checked_at": now(), "release": release["id"], "artifact_sha256": checks["artifact"]["sha256"]}
    if args.outcome == "accepted_risk":
        expected = items[0].get("risk_confirmation")
        if by != "person" or not expected:
            raise ValueError("未対応を承知して進める判断は、本人が「高」の指摘に限って記録できます。")
        if not getattr(args, "owner_confirm", None):
            return {"risk": {**decision, "title": items[0]["title"], "finding": args.finding, "confirmation": expected,
                             "message": "高・未対応のまま進めます。本人が内容と理由を確認し、承知した場合だけ --owner-confirm で記録します。提出や公開は別に承認が必要です。"}}
        if args.owner_confirm != expected:
            raise ValueError("指摘・版・成果物・配信条件が変わりました。確認し直してください。")
        decision["owner_confirm"] = expected
        decision["owner_proof"] = owner_auth.authorize("risk", release["id"] + "/" + items[0]["id"], decision)
    previous = observe(db, release, "finding-" + args.finding, keys["finding_review"], "").get("decision", {})
    if previous.get("outcome") == "accepted_risk":
        preserve_approval(db, release, "risk", previous)
    record(db, release, "finding-" + args.finding, keys["finding_review"], "reviewed", {"message": note, "decision": decision})
    return snapshot(db, profile, release)[0]


def audit_in_turn(check):
    """Only a few heavy checks run on this Mac at once, whichever app, worker or agent session asked for them."""
    @functools.wraps(check)
    def turn(db, profile, release, *rest):
        with claims.audit_turn(lambda: announce("audit_wait", release)) as waited:
            if waited:
                announce({"audit_source": "source"}.get(check.__name__, "build_preflight"), release)
            return check(db, profile, release, *rest)
    return turn


def audit(db, profile, release, folder=None):
    target = profile["targets"][release["platform"]]
    state, keys = snapshot(db, profile, release, audit_inputs=True)
    artifact = next(item for item in state["checks"] if item["name"] == "artifact")
    if target.get("preflight"):
        audit_build_preflight(db, profile, release, target, keys["build_preflight"], folder)
    audit_source(db, profile, release, target, artifact, keys["source"])
    if release.get("metadata"):
        audit_metadata(db, release, target, keys["metadata"])


@audit_in_turn
def audit_build_preflight(db, profile, release, target, key, folder=None):
    try:
        check_only = {key: target.get(key) for key in ("build_method", "preflight")}
        if problems := build_tool_problems(check_only, profile["repo"]):
            raise ValueError("\n".join([*problems, TOOL_NEXT]))
        environment = resolve_jdk(target).environment() if target["platform"] == "android" else None
        argv = expand(target["preflight"], release)
        result = run(argv, profile["repo"], env=environment, merge=True)
        message = ("アプリの配布設定を検査しました。" if not result.returncode else
                   "アプリの配布設定を確認してください。登録された事前検査が通っていません。")
        outcome = "blocked" if result.returncode else "pass"
        if folder is not None:
            log = build_log(folder, release, profile["repo"], [argv], environment)
            log.add("ビルド前検査", argv, result.returncode, result.stdout)
            if result.returncode:
                message = "\n".join([message, "出力の末尾:", *("  " + row for row in log.excerpt), f"ログ: {log.path}"])
    except ValueError as exc:
        outcome, message = "blocked", str(exc)
    except subprocess.TimeoutExpired as exc:
        outcome, message = "blocked", "登録された事前検査が時間内に終わりませんでした。コマンドと実行環境を確認してください。"
        if folder is not None:
            log = build_log(folder, release, profile["repo"], [exc.cmd if isinstance(exc.cmd, list) else []], None)
            log.add("ビルド前検査", exc.cmd if isinstance(exc.cmd, list) else [], None, exc.output)
            message += f"\nログ: {log.path}"
    except OSError as exc:
        # The command could not be started (permission, a broken interpreter line...): recorded, never a crash.
        outcome = "blocked"
        message = f"登録された事前検査を実行できません（{exc.strerror or type(exc).__name__}）。コマンドと実行権限を確認してください。"
    record(db, release, "build_preflight", key, outcome, {"message": message})


@audit_in_turn
def audit_source(db, profile, release, target, artifact, key):
    command = ["bash", str(ROOT / "agent-os/hooks/launchtower-guard.sh"), profile["repo"], "--platform", release["platform"]]
    sdk_evidence = {}
    if target["platform"] == "android" and artifact["state"] == "pass" and artifact.get("format") == ".aab":
        command.extend(["--android-artifact-sdk", str(int(artifact["sdk"]))])
        sdk_evidence["android_target"] = {"sdk": artifact["sdk"], "artifact_sha256": artifact["sha256"]}
    env = dict(os.environ)
    env.pop("APP_STORE_GUARD_OK", None)
    env["APP_STORE_GUARD_EXPECTED_BUILD"] = f'{release["version"]} ({release["build"]})'
    # The release record reviews every finding itself (review-finding), so a guard waiver never hides one here.
    for name in envnames.both("LAUNCHTOWER_WAIVERS"):
        env.pop(name, None)
    guard = run(command, timeout=180, env=env)
    lines = [line for line in guard.stdout.decode(errors="replace").strip().splitlines() if line]
    # The standalone guard is advisory and can return zero with incomplete evidence.
    text = "\n".join(lines)
    corrections = privacy_corrections(profile["repo"], target, artifact)
    result, findings, complete = guard_details(text, guard.returncode, release["platform"], corrections)
    resolved_count = sum("resolution" in item for item in findings)
    if resolved_count:
        text = f"署名済みIPAでPrivacy Manifestの修正を {resolved_count} 件確認しました。\n" + text
    if sdk_evidence:
        text = f"署名済みAABの対象SDKはAPI {artifact['sdk']}です。Gradleの静的検査結果も記録しています。\n" + text
    record(db, release, "source", key, result,
           {"message": text or "ガードの実行結果を確認してください。", "findings": findings, "audit_complete": complete, **sdk_evidence})


def review_notes_required(target, release):
    """A first Apple production submission is audited with its App Review notes; changing `first` changes the audit."""
    return target["platform"] != "android" and release["track"] == "production" and release.get("first") is True


def listing_gone(path):
    return (f"掲載原稿のフォルダが見つかりません: {path}。フォルダを元の場所へ戻すか、"
            "いまの場所を版の設定（metadata）に書いて登録し直してください。")


def audit_metadata(db, release, target, key):
    if not Path(release["metadata"]).is_dir():
        # The audit would end with its own (English) error and an empty result: say what is missing instead.
        record(db, release, "metadata", key, "not_checked", {"message": listing_gone(release["metadata"])})
        return
    cmd = [sys.executable, str(ROOT / "scripts/metadata-audit.py"), release["metadata"],
           "--platform", "google" if target["platform"] == "android" else "apple", "--check-urls", "--release-check"]
    if review_notes_required(target, release):
        cmd.append("--require-review-notes")
    meta = run(cmd, timeout=240)
    state = {0: "pass", 2: "blocked"}.get(meta.returncode, "not_checked")
    record(db, release, "metadata", key, state,
           {"message": meta.stdout.decode(errors="replace").strip() or "掲載原稿の監査結果を確認してください。"})


def build(db, profile, release, folder):
    target = profile["targets"][release["platform"]]
    repo = Path(profile["repo"])
    if problems := build_tool_problems(target, repo):
        raise BuildStopped("tool_missing", "\n".join(problems) + "\nビルドは始めていません。", TOOL_NEXT, wait="decision")
    inputs = build_inputs(target, release, repo)
    if inputs["state"] != "pass":
        raise ValueError(inputs["message"])
    commands = build_commands(profile, target)
    signing = signing_inputs(target)
    if signing["state"] != "pass":
        raise ValueError(signing["message"])
    environment = resolve_jdk(target).environment() if target["platform"] == "android" else None
    pattern = release.get("artifact_pattern")
    artifact = release.get("artifact")
    if not pattern and not artifact:
        raise ValueError("受け取る署名成果物のパスを配信設定に登録してください。")
    def candidates():
        paths = glob.glob(pattern) if pattern else [artifact]
        return {str(path): path.stat().st_mtime_ns for path in map(Path, paths) if path.exists()}

    with build_host(repo, build_outputs(target, release)):
        log = build_log(folder, release, repo, [*commands, target.get("preflight") or []], environment)
        try:
            if target.get("preflight"):
                run_logged(log, "ビルド前検査", expand(target["preflight"], release), repo, 120, environment,
                           "preflight_failed", "アプリの配布設定が未完了です。登録されたビルド前検査が終了コード {code} を返しました。")
            previous = candidates()
            for argv in commands:
                run_logged(log, "ビルド", expand(argv, release), repo, 7200, environment,
                           "build_failed", "ビルドが終了コード {code} を返しました。")
            changed = [path for path, modified in candidates().items() if previous.get(path) != modified]
            if len(changed) != 1:
                raise BuildStopped("artifact_unidentified", "今回生成した成果物を一意に特定できません。",
                                   "登録した出力パスを確認してください。", wait="decision", log=log.path)
            release["artifact"] = changed[0]
            result = artifact_status(target, release, db)
            if result["state"] != "pass":
                raise BuildStopped("artifact_refused", result["message"], "成果物と登録内容を確認してください。",
                                   wait="decision", log=log.path)
        except BuildStopped as exc:
            record_build(db, release, "failed", exc.info)
            raise
        latest = fetch(db, "releases", release["id"])
        latest["artifact"] = release["artifact"]
        save_config(db, "releases", latest)
        record_build(db, release, "verified", {"log": str(log.path)} if log.path else {})
    state, _ = snapshot(db, profile, release)
    return state


def apple_key_guide(profile):
    """How to set up an App Store Connect key, for an app that goes to Apple. `ready` says every Apple target has one."""
    apple = {name: target for name, target in profile["targets"].items() if name != "android"}
    if not apple:
        return {}
    ready = all(auth_checks(target, {"platform": name, "track": "internal"})[0]["outcome"] == "credential_present"
                for name, target in apple.items())
    return {"apple_key": {**appleauth.KEY_GUIDE, "ready": ready}}


def transporter_problem(target):
    """What stops iTMSTransporter before it sends anything, found before the attempt is recorded."""
    if not shutil.which("xcrun"):
        return "xcrun が見つかりません。Xcodeのコマンドラインツールを入れてから upload-build を実行してください。"
    if not appleauth.transporter_key(target.get("transporter_key_id")):
        return (f"Transporterは AuthKey_{target.get('transporter_key_id')}.p8 を private_keys、~/private_keys、~/.private_keys、"
                "~/.appstoreconnect/private_keys のどれかからしか読みません（環境変数や LAUNCHTOWER_ASC_KEY_PATH は読みません）。"
                "鍵の置き場所を本人が決めてから実行してください。鍵の中身はチャットやリポジトリに貼らないでください。")
    return None


def build_log(folder, release, repo, argvs, environment):
    return BuildLog(folder, release, secret_values(repo, argvs, environment or dict(os.environ)))


def run_logged(log, title, argv, repo, timeout, environment, code, cause):
    """Run one registered command, keep its output in the log, and stop with what is known. The reason a command
    failed is not guessed: the end of its output and the log are what the person reads. A 1Password sign-in failure
    with a known message is the one cause that is named."""
    look = "出力の末尾とログを確認してください。原因は自動では特定できません（不明）。"
    try:
        result = run(argv, repo, timeout=timeout, env=environment, merge=True)
    except subprocess.TimeoutExpired as exc:
        log.add(title, argv, None, exc.output)
        raise BuildStopped("timeout", f"{title}が時間内（{timeout}秒）に完了せず、中断しました。", look,
                           excerpt=log.excerpt, log=log.path) from None
    except OSError as exc:
        log.add(title, argv, 127, f"{exc.strerror}: {exc.filename}".encode())
        raise BuildStopped("not_started", f"{title}のコマンドを起動できません。", look,
                           excerpt=log.excerpt, log=log.path) from None
    log.add(title, argv, result.returncode, result.stdout)
    if result.returncode:
        known = password_manager_signin(argv, result.stdout)
        if known:
            raise BuildStopped(code, f"{cause.format(code=result.returncode)}{known}", PASSWORD_MANAGER_NEXT,
                               wait="decision", excerpt=log.excerpt, log=log.path)
        if gaps := signing_gaps(result.stdout):
            raise BuildStopped(code, f"{cause.format(code=result.returncode)}{gaps[0]}", gaps[1],
                               wait="decision", excerpt=log.excerpt, log=log.path)
        message = cause.format(code=result.returncode)
        if getattr(log, "diagnostic", ""):
            message += " 検査の出力「" + log.diagnostic + "」"
            look = "検査の出力とログを確認してください。"
        raise BuildStopped(code, message, look, excerpt=log.excerpt, log=log.path)


# Messages a 1Password step prints when it could not read the vault: the signing wrapper's own code and the
# 1Password CLI's "not signed in" wording. Only these are recognized; anything else stays "unknown".
PASSWORD_MANAGER_FAILURES = re.compile(rb"AUTH_CHECK_FAILED|account is not signed in|not currently signed in", re.I)
PASSWORD_MANAGER_NEXT = ("1Password アプリを開いてロックを解除（サインイン）してから、もう一度ビルドしてください。"
                         "続くときは `op whoami` でサインインの状態を確かめてください。")


def password_manager_signin(argv, output):
    """A cause to add when a command that goes through 1Password failed with a known sign-in message, or ""."""
    through = any(os.path.basename(str(part)) == "op" or "1password" in str(part).lower() for part in argv)
    output = output or b""
    if not PASSWORD_MANAGER_FAILURES.search(output) or not (through or b"1password" in output.lower()):
        return ""
    return "1Password の認証を確認できず、署名に使う値を読めませんでした。1Password のロック中かサインイン切れが考えられます。"


# xcodebuild's own wording when an export cannot sign for the store (read from Xcode 27 on 2026-12-18).
NO_PROFILES = re.compile(rb"No profiles for '([A-Za-z0-9.-]+)' were found")
NO_INSTALLER = b'No signing certificate "Mac Installer Distribution" found'
SIGNED_OUT = b"Your session has expired. Please log in."


def signing_gaps(output):
    """(what is missing, what the person does about it) when an export stopped at store signing, or None."""
    output = output or b""
    causes, steps = [], []
    bundles = sorted({match.decode() for match in NO_PROFILES.findall(output)})
    if bundles:
        causes.append(f"App Store配布用のプロファイルがありません（{'、'.join(bundles)}）")
        steps.append(f"Apple Developerに、Bundle ID（{'、'.join(bundles)}）とApp Store配布用プロファイルを用意する"
                     "（ビルドを送ったあとはBundle IDを変えられないので、作る前に本人に確かめる）")
    if NO_INSTALLER in output:
        causes.append("Mac App Store用のインストーラ証明書（Mac Installer Distribution）がありません")
        steps.append("XcodeのSettings → Apple Accounts → Manage Certificatesで、Mac Installer Distributionを作る")
    if not causes:
        return None
    if SIGNED_OUT in output:
        causes.append("XcodeのApple Accountのサインインが切れています")
        steps.insert(0, "XcodeのSettings → Apple Accountsでサインインし直す")
    return f"{autopilot.UNSIGNED}。" + "。".join(causes) + "。", "。".join(steps) + "。終わったら同じ go をやり直すと、続きから進みます。"


def list_releases(db, folder=None):
    registered = []
    rules = None
    memo = {"images": {}}
    releases = [json.loads(row["data"]) for row in db.execute(
        "SELECT data FROM releases WHERE COALESCE(json_extract(data,'$.archived'),0)=0 ORDER BY id")]
    used = {release["app"] for release in releases}
    read_repos(memo, [Path(repo) for app, repo in db.execute("SELECT id, json_extract(data,'$.repo') FROM profiles ORDER BY id")
                      if app in used and repo])
    for release in releases:
        profile = None
        try:
            if rules is None:
                rules = rule_digests()
            profile = fetch(db, "profiles", release["app"])
            state, _ = snapshot(db, profile, release, rules=rules, memo=memo)
            target = profile["targets"][release["platform"]]
            state["start_checks"] = (auth_checks(target, release)
                                     + capacity_checks(folder or workspace(), profile["repo"], target, release)
                                     + build_readiness(target, release, profile["repo"], host=False))
        except (ValueError, KeyError, OSError, subprocess.TimeoutExpired) as exc:
            # 保存した版はそのまま広げない。保存形の `intake` などは画面が読む形と違い、1件でも混じると
            # アプリは一覧全体を読めず、登録したアプリが消えたように見える。
            state = {"id": release["id"], "app": (profile or {}).get("name", release["app"]),
                     **{key: release.get(key) for key in ("platform", "version", "build", "track")},
                     "regions": release.get("regions", []), "next": str(exc), "checks": [], "images": []}
            target = profile["targets"].get(release["platform"]) if profile else None
            if target:
                state.update(incomplete_snapshot(db, target, release, str(exc), memo=memo))
                state["console"] = STORES[release["platform"]][1]
        if events := capture_history(db, release, limit=VIEW_HISTORY):
            state["capture_history"] = events
            if len(events) == VIEW_HISTORY:
                state["capture_history_total"] = db.execute("SELECT COUNT(*) FROM settings WHERE id >= ? AND id < ?",
                                                            id_range(f"screens:{release['id']}:")).fetchone()[0]
        registered.append(state)
    legacy = []
    for row in db.execute("SELECT id,data FROM legacy_mac ORDER BY id"):
        item = json.loads(row["data"])
        scope = item.get("scope", {})
        legacy.append({"id": row["id"], "app": item["name"], "platform": "macos",
                       "version": scope.get("version", ""), "build": scope.get("build", ""),
                       "phase": item.get("phase", "upload"), "history_count": len(item.get("records", []))})
    # Versions put away with `archive`: only their IDs, and only when there are any, so a later session can see that
    # they exist and bring them back. They are never mixed into `releases`.
    archived = [row["id"] for row in db.execute(
        "SELECT id FROM releases WHERE COALESCE(json_extract(data,'$.archived'),0)!=0 ORDER BY id")]
    return {"releases": registered, "legacy": legacy,
            **({"archived": archived, "archived_note": "アーカイブ済みの版です。`archive <版のID> --restore` で一覧に戻せます。"}
               if archived else {})}


class Blocked(ValueError):
    def __init__(self, message, result):
        super().__init__(message)
        self.result = result


def require_ready(state, excluded=()):
    open_checks = [item for item in state["checks"] if not cleared(item) and item["name"] not in excluded
                   and item.get("category") not in NON_GATING]
    if open_checks:
        # Named, so a refusal after an approval says what to finish first instead of only that something is left.
        names = list(dict.fromkeys(CHECK_LABELS.get(item["name"], item.get("title") or "ほかの点検") for item in open_checks))
        risks = sum(len(acceptable_risks(item)) for item in open_checks)
        raise Blocked("対象版の必須項目が残っています。先に済ませる点検: " + "、".join(names) + "。済ませてから、もう一度進めてください。"
                      + (f"\nソース監査の未対応の「高」は{risks}件です。{ACCEPT_RISK}" if risks else ""), state)


def linked_test_statuses(db, target, release, *, memo=None):
    if release["platform"] != "android" or release["track"] != "production":
        return []
    prefix = "/".join(release[name] for name in ("app", "platform", "version", "build")) + "/"
    rows = db.execute("SELECT data FROM releases WHERE id >= ? AND id < ? ORDER BY id", id_range(prefix)).fetchall()
    tests = []
    for row in rows:
        sibling = json.loads(row["data"])
        if scope := testing_scope(target, sibling):
            tests.append(testing_status(db, target, sibling, scope, memo=memo))
    return tests


def review_sections(db, target, release, state, action, metadata_digest):
    sections = packet_sections(release, target, state, state["readbacks"], action, metadata_digest,
                               linked_test_statuses(db, target, release))
    if comparison := state.get("region_comparison"):
        sections.append(section("regions", "配信地域の照合", [("予定との差", comparison["message"]),
                                                   ("暗号化の申告", comparison["france"])]))
    if screen := state.get("apple_screen"):
        if screen["records"]:
            sections.append(section("screen", "管理画面での読み戻し", [
                ({"upload": "投入", "draft": "下書き", "build_selection": "ビルド選択"}[row["item"]],
                 " · ".join([{"person": "本人", "ai": "AI", "automatic": "自動検査"}[row["checked_by"]],
                             row["checked_at"], row["source"]])) for row in screen["records"]]))
    if answers := solo.answer_rows(db, release):
        sections.append(section("answers", "この版について本人が答えたこと", answers))
    if action == "submit" and (fix := rejection_fix(db, target, release)):
        rows = [] if release["platform"] == "android" else [("指摘番号", "、".join(fix["guidelines"]) or "なし")]
        if fix.get("note"):
            rows.append(("指摘の要点", fix["note"]))
        sections.append(section("rejection_fix", "差し戻しへの対応", [*rows, ("直した内容", fix["fixed"])]))
    return sections


PACK_FILES = ("review_information/notes.txt", "apple_declarations.json")


def pack_digest(release):
    """Hashes of the owner-written answers that are saved to the store, so an approval covers their exact text."""
    folder = release.get("metadata")
    if not folder:
        return None
    found = {name: digest(Path(folder) / name) for name in PACK_FILES if (Path(folder) / name).is_file()}
    return found or None


def skipped(item, reason):
    return {"item": item, "reason": reason}


NO_LISTING = "この版に掲載原稿フォルダ（metadata）が登録されていません。版の設定に metadata を指定して release をやり直してください。"


def apple_answers(release, target=None):
    """Apple's questionnaire answers for this release, and a reason for each one that cannot be given.
    apple_declarations.json in the listing folder wins. Without it they follow from the declarations asked in `start`."""
    from stores import DECLARATIONS_FILE, apple_declarations_from_pack
    folder = release.get("metadata")
    if folder and (Path(folder) / PACK_FILES[1]).is_file():
        return apple_declarations_from_pack(release), {}
    if target is None:
        reason = f"申告の回答 {DECLARATIONS_FILE} が掲載原稿フォルダにありません。年齢制限と暗号化はApp Store Connectで未設定のままです。"
        return {}, {"age_rating": reason, "export_compliance": reason}
    return apple_declarations({item["key"]: item["value"] for item in checklist(release, target)["fields"]})


def sync_apple_pack(adapter, release, target=None):
    """Save the review notes and declarations that the owner wrote into the listing folder.
    Whatever is not saved is named in `skipped` with the reason, so a quiet no-op cannot pass for done."""
    from stores import REVIEW_NOTES_FILE, review_notes_from_pack
    if not release.get("metadata"):
        return {"skipped": [skipped(name, NO_LISTING) for name in ("review_notes", "age_rating", "export_compliance")]}
    folder, done, left = Path(release["metadata"]), {}, []
    notes = folder / PACK_FILES[0]
    if notes.is_file() and notes.read_text().strip():
        done["review_notes"] = adapter.sync_review_notes(release, review_notes_from_pack(release))["state"]
    else:
        left.append(skipped("review_notes", f"審査メモの原稿 {REVIEW_NOTES_FILE} がないか、空です。書くと反映します。"))
    answers, reasons = apple_answers(release, target)
    if "ageRating" in answers:
        done["age_rating"] = adapter.sync_age_rating(release, answers["ageRating"])["state"]
    if "usesNonExemptEncryption" in answers:
        done["export_compliance"] = adapter.sync_build_encryption(release, answers["usesNonExemptEncryption"])["state"]
    left += [skipped(name, reason) for name, reason in reasons.items()]
    return {**done, **({"skipped": left} if left else {})}


PLAY_SIGNIN_STEPS = (
    "Play Console の App content > Sign-in details（以前の App access）で、制限がある旨を選び、手順を追加する。",
    "ユーザー名・パスワード・手順は、入力する直前に本人から受け取り、ブラウザで入力する。値はファイル・ログ・コミットに書かない。",
    "手順は英語で書く。登録できるのは最大5組。2段階認証や位置の制限を審査で避けられるアカウントにする。",
    "保存できたことだけを読み戻す。Playにはこの欄を書き込むAPIがないため、ここからは反映しません。",
)
PLAY_SIGNIN_SOURCE = "https://support.google.com/googleplay/android-developer/answer/15748846"


PLAY_CONTACT_SOURCE = "https://developers.google.com/android-publisher/api-ref/rest/v3/edits.details"
PLAY_SAFETY_SOURCE = "https://developers.google.com/android-publisher/api-ref/rest/v3/applications/dataSafety"


def play_contact():
    """The contact details for the Play listing, from the environment only, and a `skipped` entry per missing one.
    The values are never returned to the caller's output, stored or logged."""
    from stores import PLAY_CONTACT_ENV, StoreError, play_contact_from_env
    try:
        contact = play_contact_from_env()
    except StoreError as error:
        return {}, [skipped("play_contact", str(error))]
    names = {"contactEmail": "play_contact_email", "contactPhone": "play_contact_phone",
             "contactWebsite": "play_contact_website"}
    return contact, [skipped(names[field], f"{variable} が渡されていないため、Playの値はそのままです。"
                             "認証ランナーから渡すか、Play ConsoleのStore settingsで入力してください。")
                     for field, variable in PLAY_CONTACT_ENV.items() if field not in contact]


def play_listing_urls(release, target):
    """The public URLs a Play declaration screen asks for, read from the listing folder."""
    folder = release.get("metadata")

    def read(*parts):
        path = Path(folder).joinpath(*parts) if folder else None
        text = path.read_text().strip() if path and path.is_file() else ""
        return text if re.fullmatch(r"https://\S+", text) else ""

    privacy = [read(locale, "privacy_url.txt") for locale in target.get("locales", [])]
    return list(dict.fromkeys(url for url in privacy if url)), read("account_deletion_url.txt")


def review_access(release, target):
    """Whether review needs a sign-in, from the declaration asked in `start`: True, False, or None while undecided."""
    answer = {item["key"]: item["value"] for item in checklist(release, target)["fields"]}.get("app_access")
    return {"required": True, "na": False}.get(answer)


# What App Review needs on the draft. While one of these was not sent, the draft is not finished: it is offered again and
# the version is not added to a review submission, where it could no longer be filled in.
REQUIRED_DRAFT = ("review_contact", "review_signin", "age_rating", "export_compliance", "categories", "content_rights",
                  "version_terms", "copyright", "price")


def sync_apple_review(adapter, release, target):
    """Save the review contact and the review sign-in on the store draft, from the environment only.
    A value that was not handed over is named in `skipped` with the variables to set; no value is returned or stored."""
    from stores import REVIEW_CONTACT_ENV, REVIEW_SIGNIN_ENV, StoreError, review_contact_from_env, review_signin_from_env
    done, left = {}, []
    try:
        contact = review_contact_from_env()
    except StoreError as error:
        if adapter.review_details_present(release, REVIEW_CONTACT_ENV) is True:
            done["review_contact"] = "already_in_store"
        else:
            left.append(skipped("review_contact", f"{error} 変数: {'、'.join(REVIEW_CONTACT_ENV.values())}"))
    else:
        done["review_contact"] = adapter.sync_review_contact(release, contact)["state"]
    required = review_access(release, target)
    if required is None:
        left.append(skipped("review_signin", "審査にログインが要るか（申告の「審査での特別なアクセス」）が未定です。"))
    elif not required:
        done["review_signin"] = adapter.sync_review_signin(release, False)["state"]
    else:
        try:
            signin = review_signin_from_env()
        except StoreError as error:
            if adapter.review_details_present(release, REVIEW_SIGNIN_ENV, signin=True) is True:
                done["review_signin"] = "already_in_store"
            else:
                left.append(skipped("review_signin", f"{error} 変数: {'、'.join(REVIEW_SIGNIN_ENV.values())}"))
        else:
            saved = adapter.sync_review_signin(release, True, signin)
            done["review_signin"] = saved["state"]
            if "password" in saved:
                # The password is sent and never read back: say so instead of letting it look verified.
                done["review_signin_password"] = saved["password"]
    return {**done, **({"skipped": left} if left else {})}


APP_INFO_FILES = {"name": "name", "subtitle": "subtitle", "privacy_url": "privacyPolicyUrl"}
CONTENT_RIGHTS = {"owned": False, "na": False, "licensed": True}


def sync_apple_info(adapter, release, target):
    """Save what App Store Connect keeps on the app, not on the version: the name, subtitle and privacy policy URL of each
    listing language, the categories, and the third-party content answer. Whatever is not set is named in `skipped`."""
    if not release.get("metadata"):
        return {"skipped": [skipped(name, NO_LISTING) for name in ("app_info", "categories", "content_rights")]}
    done, left, texts = {}, [], {}
    for locale in target["locales"]:
        folder = Path(release["metadata"]) / locale
        found = {field: (folder / f"{name}.txt").read_text().strip() for name, field in APP_INFO_FILES.items()
                 if (folder / f"{name}.txt").is_file()}
        texts[locale] = {field: value for field, value in found.items() if value}
    if any(texts.values()):
        done["app_info"] = adapter.sync_app_info(release, {locale: fields for locale, fields in texts.items() if fields})["state"]
    empty = sorted(f"{locale}/{name}.txt" for locale, fields in texts.items() for name, field in APP_INFO_FILES.items()
                   if field not in fields)
    if empty:
        left.append(skipped("app_info", "原稿がないか、空です（書くと反映します）: " + "、".join(empty)))
    categories = target.get("categories")
    if categories:
        done["categories"] = adapter.sync_categories(release, *categories)["state"]
    else:
        left.append(skipped("categories", "カテゴリが未定です（主カテゴリは審査提出に必須）。`start` の「App Storeのカテゴリ」か、プロファイルの categories で決めます。"))
    answer = {item["key"]: item["value"] for item in checklist(release, target)["fields"]}.get("rights")
    if answer in CONTENT_RIGHTS:
        done["content_rights"] = adapter.sync_content_rights(release, CONTENT_RIGHTS[answer])["state"]
    else:
        left.append(skipped("content_rights", "申告の「掲載・配信するコンテンツの権利」が未定です。"))
    return {**done, **({"skipped": left} if left else {})}


FREE_BASE_TERRITORY = "USA"


def sync_apple_terms(adapter, release, target=None):
    """Set the release method, copyright and price on the store draft. An existing price is never changed.
    The copyright is the one written in apple_declarations.json, otherwise this year and the holder asked in `start`.
    Whatever is not set is named in `skipped` with the reason."""
    from stores import RELEASE_TYPES, apple_declarations_from_pack
    if not release.get("metadata"):
        return {"skipped": [skipped(name, NO_LISTING) for name in ("version_terms", "price")]}
    answers = apple_declarations_from_pack(release) if (Path(release["metadata"]) / PACK_FILES[1]).is_file() else {}
    holder = (target or {}).get("copyright_holder")
    if "copyright" not in answers and holder:
        answers["copyright"] = f"{datetime.now(timezone.utc).year} {holder}"
    done, left = {}, []
    if target is not None and "copyright" not in answers:
        left.append(skipped("copyright", "権利者名が未定です。`start` の「著作権表示の権利者名」で決めるか、apple_declarations.json の copyright に書きます。"))
    if release.get("publication") in RELEASE_TYPES:
        done["version_terms"] = adapter.sync_version_terms(release, answers.get("copyright"))["state"]
    else:
        left.append(skipped("version_terms", "公開方式（manual か automatic）が未定です。"))
    price = str(release.get("price") or "").strip()
    territory = answers.get("baseTerritory") or (target or {}).get("base_territory")
    if price.lower() == "free":
        # A free app has no price to convert, so the base territory only has to be one Apple has. It is used only when the
        # app has no price schedule yet.
        done["price"] = adapter.sync_free_price(release, territory or FREE_BASE_TERRITORY)["state"]
    elif price and territory:
        from stores import StoreError
        try:
            done["price"] = adapter.sync_paid_price(release, territory)["state"]
        except StoreError as error:
            if error.uncertain:
                raise
            left.append(skipped("price", str(error)))
    elif price:
        left.append(skipped("price", "基準の国が未定です。`start` の「基準の国」で決めるか、apple_declarations.json の baseTerritory に書きます。"))
    else:
        left.append(skipped("price", "価格が未定です。"))
    return {**done, **({"skipped": left} if left else {})}


GUIDELINE = re.compile(r"[0-9]+(?:\.[0-9]+)*(?:\([a-z0-9]+\))*")


def record_rejection(db, release, guideline, note="", *, target=None, assignee="operator"):
    """Record the guideline App Review cited and list the repository's known fixes for it."""
    guideline = (guideline or "").strip()
    play = release.get("platform") == "android"
    returned = returned_submission(db, target, release) if target else None
    if play and (guideline or not (note or "").strip()):
        raise ValueError("Google Play では番号を指定せず、--note に指摘の要点を書いてください。")
    if play and (not returned or saved_readbacks(db, target, release, include_history=False).get("production_store", {}).get("outcome") != "observed"):
        raise ValueError("対象版の差し戻しを Play Console で確認し、ストアを再照会してください。")
    if not play and not GUIDELINE.fullmatch(guideline):
        raise ValueError("指摘番号は 2.1 や 5.1.1 のような形式で入力してください。")
    note = (note or "").strip()
    if len(note) > 2000:
        raise ValueError("メモは2000文字以内にしてください。")
    privacy_text.refuse(note)
    patterns = [] if play else json.loads((ROOT / "data/rejection-patterns.json").read_text())["patterns"]
    found = [{"id": item["id"], "title": item["title"], "severity": item["severity"], "fix": item["fix"]}
             for item in patterns if item.get("platform") in ("apple", "both") and (
                 item.get("guideline") == guideline or str(item.get("guideline", "")).startswith((guideline + ".", guideline + "(")))]
    save_operation(db, release, "rejection-note", fingerprint([returned, guideline, note]), "recorded",
                   {"guideline": guideline, "note": note, "patterns": [item["id"] for item in found], "recorded_at": now(),
                    "assignee": assignee, "returned": returned})
    return {"state": "recorded", "guideline": guideline, "patterns": found,
            "message": "Play の指摘を記録しました。" if play else "" if found else "このリポジトリに該当するパターンはありません。Resolution Centerの文面に沿って対応してください。"}


def submit_with_saved_approval(folder, db, release):
    """Submit for review only when an approval saved earlier matches the current summary exactly, or when the owner's
    standing approval covers it. It never saves an approval itself and never publishes."""
    try:
        result = execute(folder, db, argparse.Namespace(command="submit", id=release["id"], use_approval=True,
                                                        save_approval=None, approve=None), already_locked=True)
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        return {"check": "submit", "outcome": "unconfirmed",
                "message": str(exc) if isinstance(exc, ValueError) else "送信結果を確認できません。再送せず対象版のストア状態を照会してください。"}
    outcome = result.get("state", "unconfirmed")
    row = {"check": "submit", "outcome": outcome}
    if outcome in {"confirmation_required", "approval_changed"}:
        row.update(confirmation=result["confirmation"], changed_inputs=result.get("changed_inputs", []),
                   message="保存済みの承認がないか、承認後に内容が変わりました。確認票(approval-packet)で内容を見て、"
                           "同じ内容を --save-approval で承認すると送信できます。")
        if result.get("message") == owner_auth.RENEW:
            row["message"] = owner_auth.RENEW
        if reasons := result.get("standing_refused"):
            row["standing_refused"] = reasons
            row["message"] = "事前承認では送信しませんでした（" + " ".join(reasons) + "）。" + row["message"]
    elif result.get("authorized_by"):
        row["authorized_by"] = result["authorized_by"]
    return row


def dispatch_store(db, release, action, adapter, state=None, keys=None, approval=None, target=None, *,
                   save_approval=False, use_approval=False):
    from stores import StoreError

    remote = adapter.status(release)
    if target and release["platform"] == "android" and release["track"] == "production":
        if remote.get("state") == PLAY_REJECTED and remote.get("versionCode") == release["build"]:
            save_readback(db, target, release, "production_store", "", {
                **remote, "source": "play_api", "outcome": "observed", "version": release["version"]})
        if action == "submit" and play_return(db, target, release) and not rejection_fix(db, target, release):
            raise StoreError("Play Consoleで確認した指摘と修正を記録し、対象版を再点検してください。")
    if action == "store-status":
        if reconciled := getattr(adapter, "reconciled", None):
            reconcile_requests(db, release, remote, reconciled)
        observation = fingerprint(remote)
        save_operation(db, release, action, observation, "observed", remote)
        return {"remote": remote, "console": state["console"]}
    for previous in history(db, release, action):
        details = json.loads(previous["data"])
        is_open = previous["state"] in {*OPEN_REQUEST, "received"}
        outcome = submission_outcome(adapter, details, remote) if action == "submit" and is_open else None
        if action == "publish" and remote.get("state") == "PENDING_DEVELOPER_RELEASE":
            # Still waiting for the developer's release: the request did not take effect.
            outcome = "draft"
        if is_open and rejected_since(action, details, remote, release, outcome):
            # The store rejected this version after the request: that request is over. A new submission of the same
            # build needs its own approval, because the state it is compared with (`before`) is the rejection now.
            save_operation(db, release, action, previous["digest"], "closed_by_rejection",
                           {**details, "closed_by": remote.get("state"), "closed_at": now()})
            continue
        if previous["state"] in {"running", "unknown", "requested"}:
            if adapter.reconciled(action, details["before"], remote, release, details):
                save_operation(db, release, action, previous["digest"], "received", details)
                return {"state": "received", "remote": remote}
            if never_sent(previous, details, remote, outcome):
                save_operation(db, release, action, previous["digest"], "not_sent", {**details, "closed_at": now()})
                if action == "submit":
                    turn_fix(db, release, "used", "recorded")
                continue
            raise StoreError("送信結果を確定できません。公式画面で対象版を確認してください。")
        if previous["state"] == "received":
            if adapter.reconciled(action, details["before"], remote, release, details):
                return {"state": "received", "remote": remote}
            return {"state": "reconciliation_required", "remote": remote,
                    "message": "受付を確認した操作と現在のストア状態が一致しません。再送せず公式画面で対象版と差分を確認してください。"}

    if release.get("platform") == "android":
        kind = "production_store" if release["track"] == "production" else "test_store"
        proof = state.get("readbacks", {}).get(kind, {})
        if proof.get("outcome") == "unconfirmed":
            raise StoreError(proof["message"])
    require_ready(state, ("publication",))
    operation = adapter.describe(action, release, remote)
    summary = {key: state[key] for key in ("app", "platform", "bundle", "store_id", "version", "build", "track")}
    summary.update({key: release.get(key) for key in ("price", "regions", "purchases", "publication", "first")})
    if release.get("region_scope") == WORLDWIDE:
        summary["region_scope"] = WORLDWIDE
    if release.get("region_excludes"):
        summary["region_excludes"] = release["region_excludes"]
    summary.update(operation, action=action, before=remote, evidence=keys, images=state["images"])
    if pack := pack_digest(release):
        summary["review_pack"] = pack
    artifact = next((item for item in state["checks"] if item["name"] == "artifact"), None)
    if artifact:
        summary["artifact_sha256"] = artifact.get("sha256")
    sections = []
    if target is not None:
        sections = review_sections(db, target, release, state, action, keys["metadata"])
        if "store_price_schedule" in operation:
            pricing = operation["store_price_schedule"]
            rows = [("配信地域（Apple地域ID）", "、".join(operation["store_territories"])),
                    ("基準地域", pricing["base_territory"])]
            rows.extend((item["territory"], f"{item['currency']} {item['price']} · "
                         f"{item['start'] or '開始済み'} 〜 {item['end'] or '期限なし'}") for item in pricing["prices"])
            sections.append(section("live_terms", "操作直前にストアで照合した配信地域・価格", rows))
        summary["approval_packet_sha256"] = fingerprint(comparable_sections(sections))
    if action == "submit" and release.get("platform") == "android" and target:
        if returned := play_return(db, target, release):
            summary["play_return"] = returned["submission"]
    view = approved_view(db, release, action, summary, sections)
    confirmation = fingerprint(view)
    # Beside the approval, not part of it: what the publication of this build is compared with (cover_submitted).
    summary["answers_sha256"] = state.get("answers_sha256")
    authorized_by = None
    if use_approval:
        # A withdrawn approval is not one: only what was saved and not taken back is compared.
        approvals = saved_approvals(db, release, action)
        previous = json.loads(approvals[0]["data"]) if approvals else {}
        same = bool(approvals) and approvals[0]["digest"] == confirmation
        matched = (same and fingerprint(previous.get("approved")) == confirmation
                   and owner_auth.valid(previous.get("owner_proof"), "save-" + action, release["id"], confirmation,
                                        automatic=action == "submit" and release.get("publication") == "automatic"))
        # An approval of this exact version comes first; the standing one is looked at only without it.
        saved = saved_setting(db, standing.setting_id(release)) if action == "submit" and target and not matched else None
        refused = standing.refusals(
            saved, target, release, state, remote, operation,
            any(row["state"] == "closed_by_rejection" for row in history(db, release, action)),
            saved_listing_draft(db, target, release, keys, state["images"])) if saved else []
        if saved and not verified_grant(release, saved):
            refused = [owner_auth.RENEW, *refused]
        if saved and withdrawal_holds(db, release, action, saved.get("granted_at")):
            refused = [WITHDRAWN_HOLDS, *refused]
        if saved and not refused:
            authorized_by = "standing_approval"
        elif not matched:
            return {"state": "approval_changed" if approvals else "confirmation_required",
                    **({"message": owner_auth.RENEW} if same else {}),
                    "confirmation": confirmation, "summary": summary, "sections": sections,
                    "changes": changes_since(approved_sections(previous["sections"]) if "sections" in previous else None,
                                             approved_sections(sections)),
                    "changed_inputs": [key for key, value in view.items() if value != previous.get("approved", {}).get(key)],
                    **({"standing_refused": refused} if refused else {})}
        approval = confirmation
    if approval is None:
        return {"state": "confirmation_required", "confirmation": confirmation, "summary": summary, "sections": sections}
    if approval != confirmation:
        raise StoreError("確認後に内容が変わりました。対象版と差分を確認し直してください。")
    if not use_approval:
        purpose = "save-" + action if save_approval else action
        proof = owner_auth.authorize(purpose, release["id"], confirmation,
                                     automatic=action == "submit" and release.get("publication") == "automatic")
    if save_approval:
        if use_approval:
            raise ValueError("保存する承認には、新しい本人確認が必要です。")
        for row in saved_approvals(db, release, action):
            if row["digest"] == confirmation:
                preserve_approval(db, release, action, json.loads(row["data"]))
        save_operation(db, release, "authorization-" + action, confirmation, "approved",
                       {"summary": summary, "sections": sections, "approved": view, "owner_proof": proof})
        return {"state": "approval_saved", "confirmation": confirmation, "summary": summary,
                **({"message": APPROVAL_SAVED[action]} if action in APPROVAL_SAVED else {})}
    if not use_approval:
        summary["owner_authentication"] = proof
    if authorized_by:
        # Kept apart from the owner's own approvals, with what was sent, so it can be read afterwards.
        save_operation(db, release, "standing-" + action, confirmation, "used",
                       {"granted_at": saved["granted_at"], "summary": summary, "sections": sections})
    by = {"authorized_by": authorized_by} if authorized_by else {}
    if hasattr(adapter, "committing"):
        # Play keeps one open edit per user, and the submission builds its own.
        discard_play_edits(db, release, adapter)

        def committing(edit):
            summary["edit"] = edit
            save_operation(db, release, action, confirmation, "running", summary)
        adapter.committing = committing
    save_operation(db, release, action, confirmation, "running", summary)
    if action == "submit":
        turn_fix(db, release, "recorded", "used")
    try:
        adapter.apply(action, remote, operation)
    except StoreError as exc:
        save_operation(db, release, action, confirmation, "unknown" if exc.uncertain else "rejected", summary)
        if action == "submit" and not exc.uncertain:
            turn_fix(db, release, "used", "recorded")
        raise
    save_operation(db, release, action, confirmation, "requested", summary)
    observed = adapter.status(release)
    if adapter.reconciled(action, remote, observed, release, summary):
        save_operation(db, release, action, confirmation, "received", summary)
        return {"state": "received", "remote": observed, **by}
    return {"state": "requested", "remote": observed, **by}


def attest(db, profile, release, args):
    state, keys = snapshot(db, profile, release)
    if not args.note.strip():
        raise ValueError("確認結果・根拠を記録してください。")
    privacy_text.refuse(args.note, "確認結果")
    if args.check in {"device", "declarations", "storefront"} and any(
        item["name"] == "artifact" and item["state"] != "pass" for item in state["checks"]
    ):
        raise ValueError("対象成果物の署名と版を照合してから記録してください。")
    if args.check == "declarations" and args.outcome == "pass" and getattr(args, "checked_by", None) != "person":
        raise ValueError("申告の確定は本人が行ってください。")
    if (args.check == "checklist" and args.outcome == "pass" and release.get("update") and release["platform"] == "ios"
            and release["track"] == "production"):
        # An update is checked box by box, from the person's answers. One sentence for all of them is not evidence.
        if getattr(args, "checked_by", None) != "person":
            raise ValueError("提出前チェックリストは、本人の答えから記録します。")
        if problem := solo.checklist_problem(db, profile, release, state):
            raise ValueError(problem)
    evidence = {"message": args.note.strip(), **updating.proof(args, args.outcome, args.note, now())}
    if args.check == "checklist":
        # 確認したときのルールを残す。あとでルールだけが変わったら、記録は消さずに見直しをすすめる（rules_update）。
        evidence["rules"] = rule_digests()
    region_state = getattr(args, "region_state", None)
    if region_state and (args.check != "publication" or args.outcome != "pass"):
        raise ValueError("地域別の状態は公開確認の記録で指定してください。")
    if region_state not in (None, "confirmed", "waiting", "unavailable"):
        raise ValueError("地域ごとの確認状態を選んでください。")
    if args.check == "publication" and args.outcome != "pass":
        # 誤った公開記録は、ストアが非公開と答える状態でも取り消せる。
        evidence.update(source="manual")
    elif args.check == "publication":
        from stores import Apple, Google
        target = profile["targets"][release["platform"]]
        adapter = Apple(target) if release["platform"] != "android" and (
            region_state in (None, "confirmed") or release.get("region_scope") == WORLDWIDE) else None
        plan = publication_input(db, target, release, keys["publication"], adapter)
        if not args.region or set(args.region) - set(plan["regions"]):
            raise ValueError("確認した配信対象国だけを指定してください。")
        remote = None
        if region_state in (None, "confirmed"):
            if release["platform"] == "android":
                adapter = Google(target)
            remote = adapter.status(release)
            if not adapter.is_published(release, remote):
                raise ValueError("対象版が配信中であることをストアAPIから確認できません。")
        for code in args.region:
            plan["countries"][code] = {"state": region_state or "confirmed", "note": args.note.strip(),
                                        "source": "manual", "observed_at": now(), **evidence}
        save_publication(db, target, release, keys["publication"], plan, "manual", remote, proof=evidence)
        return snapshot(db, profile, release)[0]
    record(db, release, args.check, keys[args.check], args.outcome, evidence)
    return snapshot(db, profile, release)[0]


def environment_checks(folder, profile, target, release):
    checks = auth_checks(target, release) + capacity_checks(folder, profile["repo"], target, release)
    # 道具の不足は build_inputs（ビルドと成果物）に出るので、ここでは今の実行環境だけを足す。
    checks += build_readiness(target, release, profile["repo"], tools=False)
    checks.extend(device_choices(checklist(release, target)))
    if (inventory := device_inventory(target)) is not None:
        checks.append(inventory)
    return checks


def preflight(db, profile, release, with_store, folder=None):
    target = profile["targets"][release["platform"]]
    _, console = STORES[release["platform"]]
    try:
        source = git_source(Path(profile["repo"]))
        keys, legacy = context_keys(profile, target, release, source, [], {},
                                    declared=declaration_source(Path(profile["repo"])))
        plan_scope = keys["declaration_plan"]
        carry_forward(db, release, "declaration_plan", plan_scope, legacy["declaration_plan"])
    except (ValueError, OSError, subprocess.TimeoutExpired):
        keys, plan_scope = {}, None
    account_scope = keys.get("account") or fingerprint([readback_scope(target), release["id"]])
    checks = local_checks(target, release, profile["repo"])
    checks += environment_checks(folder or workspace(), profile, target, release)
    account = observe(db, release, "account", account_scope,
                      "管理画面で対象アプリ・権限を確認。本人確認・規約同意は表示された場合に本人が対応します。")
    plan_prompt = ("Data safety、年齢、広告、対象者、アプリアクセスの回答と担当を確認してください。" if release["platform"] == "android" else
                   "App Privacy、年齢、輸出コンプライアンスの回答と担当を確認してください。暗号化の回答はTestFlightの前にも確認します。")
    plan = (observe(db, release, "declaration_plan", plan_scope, plan_prompt) if plan_scope else
            finding("declaration_plan", "not_checked", plan_prompt))
    checks.extend([{**account, "title": "アカウント・契約の確認"},
                   {**plan, "title": "申告の準備"}])
    if target.get("preflight") and keys:
        configured = observe(db, release, "build_preflight", keys["build_preflight"],
                             "「監査・準備」でアプリ固有の配布設定を検査してください。")
        checks.append({**configured, "title": "アプリの事前検査"})
    call = "store_probe"
    receipt = observe(db, release, call, account_scope, "APIの読み取り照会は未実施です。")
    if with_store:
        result = probe_store(target, release)
        if target["platform"] != "android" and target.get("store_id"):
            source = f"https://api.appstoreconnect.apple.com/v1/apps/{target['store_id']}/appAvailabilityV2"
            with db:
                db.execute("INSERT INTO store_conditions(scope,field,value,source,time) VALUES (?,?,?,?,?)",
                           (readback_scope(target), "apple_territories", encoded(result.get("apple_territories", "unknown")), source, now()))
        if remote := result.get("remote"):
            phase = "production" if release["track"] == "production" else "test"
            save_readback(db, target, release, phase + "_store", "",
                          {**remote, "source": result["source"], "outcome": "observed", "version": release["version"]})
        elif target["platform"] == "android":
            kind = "production_store" if release["track"] == "production" else "test_store"
            save_readback(db, target, release, kind, "", {"source": "play_api", "outcome": "unconfirmed",
                                                         "message": result["message"]})
        if receipt["state"] == "pass":
            record(db, release, "store_probe_verified", account_scope, "pass",
                   {"message": receipt["message"], "observed_at": receipt.get("observed_at")})
        data = {key: result[key] for key in ("message", "outcome", "source") if key in result}
        record(db, release, call, account_scope, result["state"], {**data, "observed_at": now()})
        receipt = observe(db, release, call, account_scope, "")
    checks.append({**receipt, "title": "APIの読み取り結果"})
    if receipt["state"] != "pass":
        previous = observe(db, release, "store_probe_verified", account_scope, "")
        if previous["state"] == "pass":
            checks.append({**previous, "title": "前回の読み取り成功"})
    return {"preflight": {"app": profile["name"], "bundle": target["bundle"], "version": release["version"],
                          "build": release["build"], "track": release["track"], "console": console, "checks": checks,
                          "store_conditions": conditions_report(release, saved_conditions(db, target, release)),
                          "lead_times": lead_times(release["platform"], saved_conditions(db, target, release))}}


def verify_publication(db, profile, release):
    from stores import Apple, StoreError

    if release["platform"] == "android":
        raise ValueError("Google Playの予定地域で配布版を確認し、公開確認の根拠を記録してください。")
    _, keys = snapshot(db, profile, release)
    target = profile["targets"][release["platform"]]
    adapter = Apple(target)
    digest = keys["publication"]
    plan = publication_input(db, target, release, digest, adapter)
    remote = adapter.status(release)
    rows = []
    source = "apple_public_storefront"
    if not adapter.is_published(release, remote):
        return save_publication(db, target, release, digest, plan, source, remote, storefronts=rows,
                                problem="App Store Connectで対象版・ビルドの配信開始を確認できません。")
    regions = plan["regions"]
    remaining = [code for code in regions if plan["countries"][code]["state"] != "confirmed"]
    # 大きな配信先は未照合を先に進め、照会が中断しても次回は続きから照合する。
    if remaining and (plan["worldwide"] or len(regions) > 20):
        regions = sorted(remaining, key=lambda code: plan["countries"][code].get("observed_at", ""))
    for code in regions:
        try:
            row = adapter.public_storefront(code)
        except (StoreError, OSError):
            row = {"region": code, "state": "unavailable"}
        matches = row.get("region") == code and row.get("state") == "observed" and row.get("version") == release["version"]
        rows.append({**row, "matches": matches})
        result = "confirmed" if matches else "waiting" if row.get("state") in ("observed", "not_observed") else "unavailable"
        plan["countries"][code] = {"state": result, "source": source, "observed_at": now()}
        if len(rows) % 10 == 0 and len(rows) < len(regions) and remaining:
            save_publication(db, target, release, digest, plan, source, remote, storefronts=rows, problem="公開確認を続けています。")
    return save_publication(db, target, release, digest, plan, source, remote, storefronts=rows)


def screen_plan(db, target, release, state, keys, args=None):
    if "apple_screen" not in state:
        raise ValueError("App Storeの製品版を指定してください。")
    plan = {**state["apple_screen"], "scopes": dict(state["apple_screen"]["scopes"])}
    sections = review_sections(db, target, release, state, "submit", keys["metadata"])
    plan.update(sections=sections, regions=state["region_comparison"], previous_review=state.get("previous_review"))
    if plan["next"] == "submission" and not state["region_comparison"]["matches"]:
        plan["hold"] = "配信地域を再照合してください。提出前の場合は、先に承認を取り消してください。"
    if plan["next"] in {"approval", "submission"} and not plan["hold"]:
        try:
            require_ready(state, ("publication",))
        except Blocked as exc:
            plan["hold"] = str(exc)
        else:
            digest = fingerprint(["screen-submit", release["id"], plan["scopes"], sections, plan["records"]])
            if plan["next"] == "approval":
                plan["confirmation"] = digest
                if plan["automatic"]:
                    plan["publication_confirmation"] = fingerprint(["automatic-publication", digest])
            else:
                approved = apple_screen.active(db, release, "approval")
                if approved["digest"] != digest:
                    plan["hold"] = "承認後に内容が変わりました。再送せず、未提出を確認して承認を取り消してください。"
                plan["scopes"]["submission"] = digest
    if args and getattr(args, "approve", None):
        if args.approve != plan.get("confirmation") or (plan["automatic"] and
                getattr(args, "approve_publication", None) != plan["publication_confirmation"]):
            raise ValueError(plan["hold"] or "今回の確認票への本人承認が必要です。自動公開には別途、公開の承認が必要です。")
        proof = owner_auth.authorize("screen-submit", release["id"], args.approve, automatic=plan["automatic"])
        publication = plan.get("publication_confirmation")
        public_proof = (owner_auth.authorize("screen-publish", release["id"], publication) if publication else None)
        prior = apple_screen.active(db, release, "approval")
        if prior and prior["digest"] == args.approve:
            preserve_approval(db, release, "screen-approval", json.loads(prior["data"]))
        save_operation(db, release, "screen-approval", args.approve, "approved",
                       {"checked_by": "person", "checked_at": proof["at"], "sections": sections, "owner_proof": proof,
                        "publication_confirmation": publication, "publication_proof": public_proof})
        plan.update(next="submission")
        plan.pop("confirmation", None)
    elif args and getattr(args, "withdraw", False):
        row = apple_screen.active(db, release, "approval")
        if not row or row["state"] != "approved" or plan["next"] == "received":
            raise ValueError("取り消せる画面提出の承認はありません。")
        save_operation(db, release, "screen-approval", row["digest"], "withdrawn",
                       {**json.loads(row["data"]), "withdrawn_at": now()})
        plan.update(next="approval", hold="承認を取り消しました。提出済みかどうかは管理画面で確認してください。")
    return plan


def screen_readback(db, profile, release, args):
    target = profile["targets"][release["platform"]]
    state, keys = snapshot(db, profile, release)
    plan = screen_plan(db, target, release, state, keys)
    data = apple_screen.save_reading(db, release, target, plan, args)
    if args.item == "submission":
        record_identity(db, target, release, argparse.Namespace(
            surface="production_store", device=None, source=data["source"], state=args.value.upper(),
            build=args.build, version=args.version, note=None))
    return {"recorded": data, "message": "管理画面で読み戻した結果を保存しました。Launch Towerからの送信はありません。"}


def approval_packet(db, profile, release, action, save_baseline):
    state, keys = snapshot(db, profile, release)
    target = profile["targets"][release["platform"]]
    sections = review_sections(db, target, release, state, action, keys["metadata"])
    name = "approval-packet-" + action
    previous = observe(db, release, name, readback_scope(target), "")
    if save_baseline:
        recorded_at = now()
        record(db, release, name, readback_scope(target), "saved",
               {"message": "", "sections": sections, "recorded_at": recorded_at})
        previous = {"sections": sections, "recorded_at": recorded_at}
    packet = {"action": action, "sections": sections, "baseline_at": previous.get("recorded_at"),
              "changes": changes_since(previous.get("sections"), sections)}
    if action == "publish" and release["platform"] == "android":
        steps = state.get("workflow", {}).get("phases", {}).get("production", [])
        packet["play_console_ready"] = bool(steps and steps[0]["code"] == "play_publish")
    if action == "submit" and release["track"] == "production":
        packet["review_summary"] = review_summary(db, release, sections, previous)
    if action == "submit" and state.get("apple_screen", {}).get("active"):
        plan = screen_plan(db, target, release, state, keys)
        packet["screen"] = {k: plan[k] for k in ("next", "hold", "confirmation", "publication_confirmation", "owner_notice") if k in plan}
    return {"approval_packet": packet}


UPLOAD_DESTINATION = {"android": "Play Consoleの対象トラックのリリース画面（App bundleのアップロード欄）"}


def upload_plan(release, files=None, readable_roots=None, stage_dir=None, *, verified=None):
    """Size and place of what must go through a store screen, and the planned manual step if a browser tool cannot carry it.
    Read-only, except that `stage_dir` copies the non-secret files into that folder."""
    paths = list(files or ([release["artifact"]] if release.get("artifact") else []))
    if not paths:
        return {"route": "none", "summary": "アップロードする成果物が未登録です。署名済み成果物を登録してください。"}
    destination = UPLOAD_DESTINATION.get(release["platform"], "ストアのアップロード画面")
    result = uploads.plan(paths, destination, readable_roots or None, verified=verified)
    if stage_dir:
        result["staged"] = uploads.stage(paths, stage_dir, verified=verified)
        result["staged"]["note"] = ("コピーで解決するのは読める範囲の問題だけです。10MB以上は手動のドラッグ＆ドロップが必要です。鍵・認証情報とリンクはコピーせず、"
                                    "同じ名前のファイルは元の場所の構造のまま置き、既にあるファイルには上書きしません（collided）。")
    return result


def resume_release(db, profile, release, args, folder=None, *, inspect_devices=True):
    target = profile["targets"][release["platform"]]
    platform = target["platform"]
    if args.device and (platform not in ("ios", "android") or not args.device.strip() or len(args.device.strip()) > 120
                        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:%\[\]-]{0,255}", args.device_id)):
        raise ValueError("対象プラットフォームと端末の表示名、端末IDを確認してください。")
    local_issue = None
    try:
        state, keys = snapshot(db, profile, release)
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        local_issue = str(exc) if isinstance(exc, ValueError) else "ローカルの配信設定・ソースを確認してください。" + (
            f"対象：{exc.filename}" if isinstance(exc, OSError) and exc.filename else "")
        state = incomplete_snapshot(db, target, release, local_issue)
    phase = args.phase or state["workflow"]["default_phase"]
    if phase not in state["workflow"]["phases"]:
        return {"resume": {"id": release["id"], "phase": phase, "state": "skipped",
                            "message": "この版は指定した工程の対象外です。"}}
    progress = []
    advance = getattr(args, "run", False)
    folder = folder or workspace()
    environment = auth_checks(target, release) + capacity_checks(folder, profile["repo"], target, release)
    environment.extend(device_choices(state["intake"]))
    if inspect_devices and (inventory := device_inventory(target)) is not None:
        environment.append(inventory)
    results = None
    if state.get("apple_screen", {}).get("active") and not args.store:
        environment = [row for row in environment if row["name"] not in {"authentication", "transporter", "review_contact"}]
    if args.store:
        announce("store", release)
        result = store_readback(target, release, phase)
        results = save_store_reading(db, target, release, phase, result)
        store_progress = {"check": "store", "outcome": result["outcome"]}
        if phase == "production" and result.get("source") == "app_store_connect_api" and result["outcome"] == "observed":
            from stores import Apple
            if any(row["state"] in {"running", "unknown", "requested"} for action in ("submit", "publish")
                   for row in history(db, release, action)):
                try:
                    if received := reconcile_requests(db, release, result, Apple(target).reconciled):
                        store_progress["received_operations"] = received
                except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired):
                    progress.append({"check": "store_operation", "outcome": "unconfirmed",
                                     "message": "送信した操作の受付は未確認です。再送せず対象の審査IDを公式画面で確認してください。"})
        if result.get("message"):
            store_progress["message"] = result["message"]
        progress.append(store_progress)
        if results:
            observed = results.get("outcome") == "observed"
            progress.append({"check": APPLE_RESULTS, "outcome": results["state"] if observed else "unconfirmed",
                             "message": results["summary"] if observed else results.get("message", "")})
    if args.device:
        alias = args.device.strip()
        announce("device", release)
        result = device_readback(target, release, args.device_id)
        save_readback(db, target, release, "device", alias, result)
        progress.append({"check": "device", "outcome": result["outcome"], "device": alias})
    if (getattr(args, "build_missing", False) and local_issue is None and target["build_method"] != "ci"
            and not (release.get("artifact") and Path(release["artifact"]).exists())):
        try:
            announce("build", release)
            build(db, profile, release, folder)
            state, keys = snapshot(db, profile, release)
            progress.append({"check": "build", "outcome": "verified"})
        except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
            issue = str(exc) if isinstance(exc, ValueError) else "ビルドを完了できません。登録した出力を確認してください。"
            progress.append({"check": "build", "outcome": "unconfirmed", "message": issue,
                             **(exc.info if isinstance(exc, BuildStopped) else {})})
        save_operation(db, release, "resume-build", fingerprint([keys, phase]), progress[-1]["outcome"],
                       {"message": progress[-1].get("cause") or progress[-1].get("message")})
    environment.extend(build_readiness(target, release, profile["repo"]))
    selected = []
    if (args.prepare or advance) and local_issue is None:
        selected = state["workflow"]["pending_audits" if args.prepare else "automatic_audits"]
        for name in selected:
            announce(name, release)
            try:
                if name == "source":
                    artifact = next(item for item in state["checks"] if item["name"] == "artifact")
                    audit_source(db, profile, release, target, artifact, keys[name])
                elif name == "metadata":
                    audit_metadata(db, release, target, keys[name])
                else:
                    audit_build_preflight(db, profile, release, target, keys[name], folder)
                progress.append({"check": name, "outcome": "checked"})
            except (ValueError, OSError, subprocess.TimeoutExpired):
                message = "この確認を完了できませんでした。設定とツールを確認してください。"
                record(db, release, name, keys[name], "not_checked", {"message": message})
                progress.append({"check": name, "outcome": "unconfirmed",
                                 "message": message})
    if selected:
        try:
            state, keys = snapshot(db, profile, release)
        except (ValueError, OSError, subprocess.TimeoutExpired):
            local_issue = "ローカルの準備結果を読み戻せません。配信設定・ソースを確認してください。"
            attach_workflow(db, target, release, state)
    else:
        state.update(testing_section(db, target, release))
        attach_workflow(db, target, release, state, keys if local_issue is None else None)
    if advance and local_issue is None:
        attempted = set()
        while True:
            steps = state["workflow"]["phases"][phase]
            task = next((item for item in steps if item["code"] not in attempted and item["category"] == "runnable"
                         and item.get("command") and (args.prepare or not item.get("retry_only")) and (
                             item["code"] in {"qa", "registered_qa", "local_draft"}
                             or item["code"] == "publication" and args.store
                             or item["code"] == "upload_build" and getattr(args, "upload_build", False)
                             or item["code"] in {"apple_draft", "review_draft", "play_edit"}
                             and getattr(args, "apply_drafts", False)
                         )), None)
            if task is None:
                break
            code = task["code"]
            attempted.add(code)
            announce(code, release)
            issue = None
            try:
                result = execute(folder, db, argparse.Namespace(command=task["command"][0], id=release["id"]),
                                 already_locked=True)
                if code in {"qa", "registered_qa"}:
                    outcome = next(item["state"] for item in result["checks"] if item["name"] == "qa")
                else:
                    outcome = result.get("state", "checked")
                if code == "upload_build" and outcome == "build_verified":
                    save_readback(db, target, release, "production_store", "", {
                        **result["remote"], "source": "app_store_connect_api", "outcome": "observed", "version": release["version"]})
            except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
                outcome = "unconfirmed"
                issue = str(exc) if isinstance(exc, ValueError) else "実行を完了できません。対象版と保存済みの結果を再照合してください。"
            left_out = [item["item"] for item in result.get("skipped") or () if isinstance(item, dict) and item.get("item")] \
                if issue is None and code in {"apple_draft", "play_edit"} and isinstance(result, dict) else []
            not_sent = result.get("left_out") if issue is None and code == "apple_draft" and isinstance(result, dict) else None
            progress.append({"check": code, "outcome": outcome, **({"message": issue} if issue else {}),
                             **({"skipped": left_out} if left_out else {}),
                             # The draft is saved in part: what is missing and how it gets there, never a value.
                             **({"left_out": not_sent, "message": draft_left_message(not_sent)} if not_sent else {})})
            save_operation(db, release, "resume-" + code, fingerprint([keys, phase]), outcome, {"message": issue})
            try:
                state, keys = snapshot(db, profile, release)
            except (ValueError, OSError, subprocess.TimeoutExpired):
                local_issue = "準備後の状態を読み戻せません。配信設定とソースを確認してください。"
                break
    if (advance and getattr(args, "submit", False) and phase == "production" and local_issue is None
            and (platform in ("ios", "macos") or play_production(target, release))):
        # Nothing is sent here without an approval saved earlier, so the check is announced, not a submission.
        announce("approval", release)
        progress.append(submit_with_saved_approval(folder, db, release))
        try:
            state, keys = snapshot(db, profile, release)
        except (ValueError, OSError, subprocess.TimeoutExpired):
            local_issue = "送信後の状態を読み戻せません。対象版のストア状態を公式画面で確認してください。"
            attach_workflow(db, target, release, state)
    workflow = state["workflow"]
    steps = workflow["phases"][phase]
    if steps[0]["state"] != "complete":
        rows = environment
        # 成果物の手順が無い工程（テスト配信など）でも、失敗したビルドは次にすることに出す。
        artifact = next((item for item in state["checks"] if item["name"] == "artifact"), {})
        if (artifact.get("state") in ("pending", "blocked") and not any(item["code"] == "artifact" for item in steps)
                and (note := build_failure_note(db, release))):
            rows = [{"name": "build_failed", "title": "前回のビルド", "state": "blocked", "message": note,
                     "scope": "build_host", "resume_when": "ログで原因を確かめて直し、ビルドをやり直す。"}, *environment]
        steps.extend(decorate_steps(release, state, phase, environment_steps(rows)))
    runnable = list({tuple(item.get("command") or [item["code"]]): item for item in steps
                     if item["category"] == "runnable" and (item.get("command") or item.get("surface"))}.values())
    if phase == "test" and workflow["automatic_audits"] and not (args.prepare or advance):
        runnable.extend(decorate_steps(release, state, phase, [{
            "code": "local_audits", "title": "未確認の点検", "owner": "ai", "state": "ready",
            "command": ["resume", release["id"], "--phase", phase, "--prepare"],
            "reason": "未実施のソース・掲載原稿・アプリ固有の配布設定を確認できます。",
            "resume_when": "ローカルの監査を実行し、対象版に結果を記録する。"}]))
    if any(item["check"] in ("source", "metadata", "build_preflight") and item["outcome"] == "unconfirmed" for item in progress):
        runnable = [item for item in runnable if "--prepare" not in item.get("command", ())]
    locale_problems = locale_check.check(release.get("metadata"), target["locales"], platform)
    return {"resume": {"id": release["id"], "phase": phase, "state": steps[0]["state"], "steps": steps,
                       **({"locale_warnings": locale_problems} if locale_problems else {}),
                       "progress": progress, "workflow": workflow, "readbacks": state["readbacks"],
                       **{key: state[key] for key in ("previous_review", "apple_screen", "region_comparison") if key in state},
                       "checks": state["checks"], "runnable": runnable, "local_issue": local_issue,
                       "intake": state["intake"], "environment": environment, "store_conditions": state["store_conditions"],
                       "publication_plan": state.get("publication_plan"),
                       "store_states": state.get("store_states", []),
                       "operations": operation_statuses(db, release),
                       **({"declaration_dependencies": dependencies.summary(dependencies.scan(profile["repo"], platform))}
                          if platform == "android" and phase == "production" else {}),
                       **({"apple_results": state["apple_results"]} if state.get("apple_results") else {}),
                       **({"upload_plan": upload_plan(release)} if release.get("artifact") and platform == "android" else {}),
                       **({"testing": state["testing"]} if "testing" in state else {})}}


def update_report(db, profile, release, audits=(), *, state=None, details=None):
    target = profile["targets"][release["platform"]]
    if state is None:
        details = {}
        state, _ = snapshot(db, profile, release, update_details=details)
    rows = audits or [{"name": item["name"], "state": item["state"]} for item in state["checks"]
                      if item["name"] in ("source", "metadata", "build_preflight")]
    report = updating.report(db, profile["repo"], target, release,
                           open_titles=[item["title"] for item in open_questions(checklist(release, target))],
                           audits=rows, **details)
    report.update({k: state[k] for k in ("previous_review", "region_comparison", "apple_screen") if k in state})
    if audits and state.get("apple_screen", {}).get("preferred") == "screen" and not state["apple_screen"]["active"]:
        scope = readback_scope(target)
        if observe(db, release, "apple-route-notice", scope, "")["state"] != "shown":
            report["apple_screen"]["advice"] = apple_screen.KEY_ADVICE
            record(db, release, "apple-route-notice", scope, "shown", {"message": apple_screen.KEY_ADVICE})
    return report


def older_version(version, published):
    """Whether `version` is below `published`, when both are plain dotted numbers (1.2, 1.2.0). Anything else
    (1.2.0-beta, 1.2.0+7) is not compared: it is not said to be older or newer."""
    if not all(re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", text) for text in (version, published)):
        return False
    one, other = ([int(part) for part in text.split(".")] for text in (version, published))
    width = max(len(one), len(other))
    return one + [0] * (width - len(one)) < other + [0] * (width - len(other))


def adopt_update(folder, db, args):
    """Bring an already published app into the ledger for its next version, and audit it right away."""
    platform = args.platform
    app = args.app or guide.id_from(args.name, args.bundle)
    if not app:
        raise ValueError("登録済みの --app か、英字を含む --name、または --bundle を指定してください。")
    token(app)
    version, build_number = token(args.version), token(args.build)
    update = updating.settings({"published_version": args.published_version,
                                **({"published_ref": args.published_ref} if args.published_ref else {})})
    if version == update["published_version"]:
        raise ValueError("公開中の版より新しい版を指定してください。")
    notes = []
    if older_version(version, update["published_version"]):
        # The App Store asks for a higher version number than the one on sale. Google Play orders by the version code
        # (the build here), not by the version name, so there it is only said.
        if platform != "android":
            raise ValueError("公開中の版より新しい版を指定してください。")
        notes.append(f"指定したバージョン {version} は、公開中の {update['published_version']} より小さい番号です。"
                     "Google Play はバージョン名の順序を問いませんが、意図した番号かを確かめてください。")
    if getattr(args, "reuse", None) and not getattr(args, "from_release", None):
        raise ValueError("--reuse は、引き継ぐ元の版を --from-release で指定したときだけ使えます。")
    row = db.execute("SELECT data FROM profiles WHERE id=?", (app,)).fetchone()
    if row and args.name and args.name != json.loads(row["data"])["name"]:
        notes.append(f"登録済みのアプリ名は「{json.loads(row['data'])['name']}」です。--name の指定は使っていません。")
    repo = Path(json.loads(row["data"])["repo"]) if row else args.repo and args.repo.expanduser().resolve()
    if repo:
        folder_must_be_there(repo)
        git_source(repo)  # Fail before anything is registered: the audits need the source under Git.
    # A folder that is not there is refused before anything is registered: afterwards no result would say it is missing.
    for given, title in ((args.metadata, "掲載原稿"), (args.pack, "素材パック")):
        if given and not given.expanduser().resolve().is_dir():
            raise ValueError(f"{title}のフォルダが見つかりません: {given.expanduser().resolve()}。場所を確かめて指定し直してください。")
    inputs = folder / "updates" / app
    inputs.mkdir(parents=True, exist_ok=True)
    if row:
        profile = json.loads(row["data"])
        if platform not in profile["targets"]:
            raise ValueError("登録済みのプロファイルに対象ストアがありません。プロファイルへ追加して register してください。"
                             + REGISTER_REPLACES)
        target = profile["targets"][platform]
        stated = (("--repo", args.repo and str(args.repo.expanduser().resolve()), profile["repo"]),
                  ("--bundle", args.bundle, target["bundle"]), ("--method", args.method, target["build_method"]),
                  ("--store-id", args.store_id, target.get("store_id")))
        differing = [flag for flag, given, current in stated if given and given != current]
        if differing:
            raise ValueError(f"登録済みの内容と異なります（{'、'.join(differing)}）。ストアIDの追加は store-ids、"
                             "その他の変更は設定ファイルを直して register してください。" + REGISTER_REPLACES)
    else:
        if not (args.name and args.repo and args.bundle and args.method):
            raise ValueError("未登録のアプリは --name --repo --bundle --method を指定してください。")
        target = {"bundle": args.bundle, "build_method": args.method}
        if args.method == "flutter" and platform in guide.COMMANDS:
            target["build_command"] = guide.COMMANDS[platform][0]
        if platform == "android":
            target["store_id"] = args.bundle
        if args.store_id:
            target["store_id"] = args.store_id
        source = inputs / "profile.json"
        source.write_text(json.dumps({"id": app, "name": args.name, "repo": str(args.repo.expanduser().resolve()),
                                      "targets": {platform: target}}, ensure_ascii=False, indent=2) + "\n")
        execute(folder, db, argparse.Namespace(command="register", file=source))
        profile = fetch(db, "profiles", app)
    identifier = "/".join((app, platform, version, build_number, "production"))
    paths = {key: str(path.expanduser().resolve()) for key, path in (("metadata", args.metadata), ("pack", args.pack)) if path}
    existing = db.execute("SELECT data FROM releases WHERE id=?", (identifier,)).fetchone()
    if existing and json.loads(existing["data"]).get("archived"):
        # It would be updated and still be out of every list: say where it is and how to bring it back.
        raise ValueError(f"このバージョンは登録済みで、アーカイブされています。続けるなら `archive {identifier} --restore` で"
                         "一覧に戻してから、もう一度実行してください。")
    parent = getattr(args, "from_release", None)
    if parent:
        prior = fetch(db, "releases", parent)
        if existing or any(prior.get(key) != expected for key, expected in
                           (("app", app), ("platform", platform), ("track", "production"),
                            ("version", args.published_version))):
            raise ValueError("元の本番版と対象ストアを確認し、未登録の版・ビルドを指定してください。")
        if prior.get("registration_identity") != intake_identity(profile["targets"][platform]):
            raise ValueError("ストアの登録先が変わっています。元の版の登録内容を確認してください。")
        fields = {"regions": ("regions", "region_scope", "region_excludes"),
                  "price": ("price", "purchases"), "publication": ("publication",)}
        paths.update({key: prior[key] for part in args.reuse for key in fields[part] if key in prior})
        paths.setdefault("regions", [])
    if existing:
        # Keep everything already recorded for this version; only add what this call states.
        with lock(folder / (app + ".lock")):
            release = fetch(db, "releases", identifier)
            release.update(paths, update=update, first=False)
            save_config(db, "releases", release)
    else:
        source = inputs / (f"release-{platform}-{version}-{build_number}.json" if parent else f"release-{platform}.json")
        value = {"app": app, "platform": platform, "version": version, "build": build_number,
                 "track": "production", "first": False, "update": update, **paths}
        if guide.standard_flutter(profile["targets"][platform], platform):
            value["artifact_pattern"] = str(Path(profile["repo"]) / guide.COMMANDS[platform][1])
        elif profile["targets"][platform]["build_method"] == "flutter":
            notes.append("独自のビルド手順です。開始前に署名済み成果物の受け取り先を artifact_pattern で指定してください。")
        if not parent:
            source.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        execute(folder, db, argparse.Namespace(command="release", file=source, reviewed_release=value, new_only=bool(parent)))
    fill_build_settings(folder, db, app, account=not row)
    with lock(folder / (app + ".lock")):
        profile, release = fetch(db, "profiles", app), fetch(db, "releases", identifier)
        # The audits are part of starting an update, so an update can never proceed without them having been tried.
        try:
            announce("source", release)
            audit(db, profile, release)
        except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
            failed = str(exc) if isinstance(exc, ValueError) else "監査を完了できません。ツールと設定を確認してください。"
        else:
            failed = ""
        details = {}
        announce("update_diff", release)
        state, _ = snapshot(db, profile, release, update_details=details)
        audits = [{"name": item["name"], "state": item["state"]} for item in state["checks"]
                  if item["name"] in ("source", "metadata", "build_preflight")]
        if not release.get("metadata"):
            audits = [item for item in audits if item["name"] != "metadata"]
            audits.append({"name": "metadata", "state": "pending", "message": "--metadata で掲載原稿を指定すると監査します。"})
        if failed:
            audits.append({"name": "audit", "state": "not_checked", "message": failed})
        return {"update": {**update_report(db, profile, release, audits, state=state, details=details), **({"notes": notes} if notes else {})}}


def record_update(db, profile, release, args):
    if not release.get("update"):
        raise ValueError("公開中アプリの更新として登録した版を指定してください（`update`）。")
    target = profile["targets"][release["platform"]]
    state, _ = snapshot(db, profile, release)
    artifact = next(item for item in state["checks"] if item["name"] == "artifact")
    item = next((row for row in updating.checks_for(release["platform"]) if row["id"] == args.item), {})
    if item.get("depends") == "artifact" and args.outcome == "ok" and artifact["state"] != "pass":
        raise ValueError("対象成果物の署名と版を照合してから記録してください。")
    if args.values_json is not None:
        if args.item != "store.listing_text":
            raise ValueError("--values-json は store.listing_text の照合に使います。")
        try:
            values = json.loads(args.values_json)
        except ValueError:
            raise ValueError("値をJSONオブジェクトで指定してください。") from None
        outcome, message = updating.compare_listing(release.get("metadata"), target["locales"], release["platform"], values)
    else:
        if not args.outcome:
            raise ValueError("--outcome を指定してください。")
        if args.item == "store.listing_text" and args.outcome == "ok":
            raise ValueError("掲載文の一致は --values-json で画面の文を渡して照合してください。")
        outcome, message = args.outcome, updating.checked_note(args.note)
    timestamp = now()
    details = updating.proof(args, outcome, message, timestamp)
    if item.get("who") == "person" and outcome in updating.RESOLVED and details["checked_by"] != "person":
        raise ValueError("サインイン・署名の準備は本人が確認してください。")
    if args.item == "store.public_pages":
        details.update(updating.page_evidence(release, target, args, outcome))
        source = args.source
    else:
        if getattr(args, "page", None) or getattr(args, "point", None):
            raise ValueError("公開ページのURL・確認点は store.public_pages だけに記録できます。")
        source = console_source(args.source, target, app_required=True) if args.source else None
        if item.get("who") == "browser" and outcome == "ok" and not args.values_json and not source:
            raise ValueError("確認した対象アプリの管理画面URLを --source で指定してください。")
    updating.save(db, target, release, update_basis(release, git_source(Path(profile["repo"])), artifact),
                  args.item, outcome, message, timestamp, source, details=details)
    return {"recorded": {"item": args.item, "state": outcome, "note": message},
            "update": update_report(db, profile, release)}


def parse(argv=None, parser=None):
    """Read the command line. The worker builds the parser once and passes it in: building it takes tens of ms."""
    return (parser or build_parser()).parse_args(argv)


def import_qa(db, profile, release, path):
    receipt = read_json(path)
    fields_only(receipt, "artifact_sha256 suite run outcome")
    state, keys = snapshot(db, profile, release)
    artifact = next(item for item in state["checks"] if item["name"] == "artifact")
    if artifact["state"] != "pass" or receipt["artifact_sha256"] != artifact["sha256"]:
        raise ValueError("CIのQA結果が対象の署名済み成果物と一致しません。")
    if receipt["outcome"] not in {"pass", "blocked"} or any(
        not isinstance(receipt[key], str) or not receipt[key].strip() for key in ("suite", "run")
    ):
        raise ValueError("CIのテスト名、実行記録、結果を確認してください。")
    record(db, release, "qa", keys["qa"], receipt["outcome"],
           {"message": f"CIのQA結果を取り込みました。{receipt['suite']} · {receipt['run']}", "kind": "ci"})
    return snapshot(db, profile, release)[0]


def run_claim(db, args):
    action = args.claim_action
    if action == "list":
        return claims.listing()
    if action == "take":
        if args.token:
            return claims.take(None, None, None, None, None, token=args.token, person_present=args.person_present)
        if not args.id:
            raise ValueError("対象バージョンのIDを指定してください。一覧は `list` で見られます。")
        release = fetch(db, "releases", args.id)
        return claims.take(release, fetch(db, "profiles", release["app"]), args.use, args.by, args.purpose,
                           writes=args.writes, person_present=args.person_present)
    if action == "check":
        return claims.check(args.token, {"bundle": args.seen_bundle, "store_id": args.seen_store_id,
                                         "version": args.seen_version, "build": args.seen_build})
    if action == "release":
        return claims.release(args.token)
    if action == "clear":
        return claims.clear(args.claim_id, args.checked)
    return claims.pause(action == "pause")


def execute(folder, db, args, *, already_locked=False):
    command = args.command
    if command == "claim":
        return {"claim": run_claim(db, args)}
    if command == "start" and (getattr(args, "app", None) or getattr(args, "missing", False) or
                               getattr(args, "review_declarations", False) or getattr(args, "confirm_declarations", None) is not None):
        return start_missing(folder, db, args)
    if command == "start" and getattr(args, "name_ids", None):
        return name_ids(db, args)
    if command == "start":
        # Another app may be added at the same moment (the Mac app, a second agent session): each step is short, so wait.
        with patient_lock(folder / ".start.lock"):
            return start_session(folder, db, args)
    if command == "go":
        return go(folder, db, args)
    if command == "solo":
        return solo.command(folder, db, args)
    if command == "update":
        return adopt_update(folder, db, args)
    if command == "tester-check":
        return {"testers": testers.check(sys.stdin.read())}
    if command == "published-check":
        return {"published_check": store_lookup.check(args.store_id, args.country, args.published_version, args.bundle,
                                                      fetch=store_lookup.fetch)}
    if command == "preview-check":
        return {"preview_check": app_preview.check(args.path, args.kind)}
    if command == "creative-check":
        return {"creative_check": creative_assets.check(args.pack)}
    if command == "device-capture":
        android = getattr(args, "platform", "ios") == "android"
        if args.device_action == "list":
            return {"device_capture": android_capture.list_devices() if android else device_capture.list_devices()}
        if args.device_action in ("record", "history", "restore"):
            return {"device_capture": record_capture(folder, db, args)}
        if args.device_action == "import":
            return {"device_capture": import_capture(db, args)}
        turn = claims.device(args.device, getattr(args, "claim", None))
        if android:
            android_capture.refuse_ios_options(args.relaunch, args.locale,
                                               require_system_language=getattr(args, "require_system_language", False),
                                               open_url=getattr(args, "open_url", None), open_wait=getattr(args, "open_wait", None))
            with turn:
                return {"device_capture": android_capture.shot(args.device, args.out, args.app, folder, ROOT, allow_physical=args.allow_physical,
                                                           language=args.language, recreate=args.recreate, wait=args.wait,
                                                           clean_status_bar=args.clean_status_bar,
                                                           drop_alpha=getattr(args, "drop_alpha", False))}
        if getattr(args, "allow_physical", False) or getattr(args, "recreate", False):
            raise ValueError("--allow-physical と --recreate は、--platform android のときだけ指定できます。")
        if getattr(args, "drop_alpha", False):
            raise ValueError("--drop-alpha は、--platform android のときだけ指定できます。iOSの画像は、`device-capture import` が"
                             "素材パックへ入れるときにアルファチャンネルを外します（全画素が不透明なときだけ）。")
        with turn:
            return {"device_capture": device_capture.shot(args.device, args.out, args.app, args.clean_status_bar, folder, ROOT, language=args.language, relaunch=args.relaunch, locale=args.locale, wait=args.wait, require_system_language=getattr(args, "require_system_language", False), open_url=getattr(args, "open_url", None), open_wait=getattr(args, "open_wait", None))}
    if command == "screenshot-compose":
        release = fetch(db, "releases", args.id)
        target = fetch(db, "profiles", release["app"])["targets"][release["platform"]]
        if args.compose_action == "feature":
            return {"screenshot_compose": feature_composer.run(args.id, target["platform"], target["locales"], release.get("metadata"),
                                                               args.template, args.out, folder, locale=args.locale, icon=args.icon,
                                                               font=args.font)}
        return {"screenshot_compose": composer.run(args.id, target["platform"], target["locales"], release.get("metadata"),
                                                   args.source, args.template, args.out, folder, locale=args.locale,
                                                   locale_map=args.locale_map, pick=args.pick, size=args.size, font=args.font)}
    if command == "pages-check":
        if not args.repo and not args.url:
            raise ValueError("--repo か --url を指定してください。")
        if args.repo and not Path(args.repo).expanduser().is_dir():
            raise ValueError("アプリのフォルダを確認してください。")
        return {"pages_check": pages.check(Path(args.repo).expanduser() if args.repo else None, args.url)}
    if command == "pages-connect":
        repo = Path(args.repo).expanduser() if args.repo else None
        if repo and not repo.is_dir():
            raise ValueError("アプリのフォルダを確認してください。")
        result = pages.connection({"pages_connect": args.method} if args.method else {}, repo)
        if not args.method:
            result["choices"] = [{"value": key, "label": label} for key, label in pages.CONNECT]
            result["ask"] = "接続の仕方はあなたが選びます。選んだら `--method <値>` を付けて、もう一度実行してください。"
        if args.check:
            if not repo:
                raise ValueError("--check には --repo が必要です。")
            result["check"] = pages.connection_check(repo)
        return {"pages_connect": result}
    if command == "store-ids":
        fetch(db, "profiles", args.app)  # before the lock: an ID that is not an app's makes no lock file
        with lock(folder / (args.app + ".lock")):
            profile = fetch(db, "profiles", args.app)
            if args.values_json is None:
                return {"store_ids": {"app": args.app, "platforms": guide.id_guide(profile), **apple_key_guide(profile)}}
            try:
                values = json.loads(args.values_json)
            except ValueError:
                raise ValueError("値をJSONオブジェクトで指定してください。") from None
            updated = guide.apply_ids(profile, values)
            updated, carried = save_targets(folder, db, args.app, profile, updated)
            return {"store_ids": {"app": args.app, "platforms": guide.id_guide(updated), "releases_updated": carried,
                                  **apple_key_guide(updated), "next": "`preflight <ID>` で、残りの不足項目を確認してください。"}}
    if command == "build-settings":
        if args.certificate_of:
            target = fetch(db, "profiles", args.app)["targets"].get("android")
            path = args.certificate_of.expanduser()
            if not target or path.suffix != ".aab" or not path.is_file():
                raise ValueError("Androidの対象があるアプリと、署名済みのAABを指定してください。")
            found = sorted(aab_certificates(path, resolve_jdk(target)))
            return {"certificate": {"sha256": found, "next": (
                "この値を本人に見せ、自分のアップロード鍵のものだと確かめてから store-ids の signer_sha256 に登録してください。" if len(found) == 1
                else "証明書を1つに決められません。登録せずに、署名の手順を確認してください。")}}
        given = None
        if args.values_json is not None:
            try:
                given = json.loads(args.values_json)
            except ValueError:
                raise ValueError("値をJSONオブジェクトで指定してください。") from None
        return {"build_settings": fill_build_settings(folder, db, args.app, given=given)}
    if command == "locales":
        fetch(db, "profiles", args.app)  # before the lock: an ID that is not an app's makes no lock file
        with lock(folder / (args.app + ".lock")):
            profile = fetch(db, "profiles", args.app)
            updated = json.loads(json.dumps(profile))
            changes = locale_edit.apply(updated["targets"], args.platform, args.add, args.remove)
            carried = replace_profile(db, args.app, profile, updated) if changes else []
            return {"locales": {"app": args.app, "targets": {name: target["locales"] for name, target in updated["targets"].items()},
                                "changes": changes, "releases_updated": carried,
                                "next": "足した言語の掲載文は listing/<platform>/<言語>/ に置きます。`resume <ID>` が、フォルダと登録の食い違いを locale_warnings に出します。"
                                if changes else "--add <言語> で足し、--remove <言語> で外します。"}}
    if command == "move-app":
        fetch(db, "profiles", args.app)  # before the lock: an ID that is not an app's makes no lock file
        with lock(folder / (args.app + ".lock")):
            return {"moved": move_app(db, fetch(db, "profiles", args.app), args.repo.expanduser().resolve(),
                                      getattr(args, "confirm", None))}
    if command == "play-account":
        fetch(db, "profiles", args.app)  # before the lock: an ID that is not an app's makes no lock file
        with lock(folder / (args.app + ".lock")):
            profile = fetch(db, "profiles", args.app)
            target = profile["targets"].get("android")
            if not target:
                raise ValueError("このアプリにはAndroidの対象がありません。")
            if args.set:
                target["play_account"] = args.set
                save_config(db, "profiles", profile)
            declared = (target.get("declarations") or {}).get("regulated")
            return {"play_account": {"app": args.app, "account": target.get("play_account", "unknown"),
                                     "regulated": declared, "assessment": play_account.assess(target.get("play_account"), declared),
                                     "note": "申告の回答はプロファイルの初期回答です。版ごとの回答は `resume <ID>` と `play-script <ID>` が照合します。",
                                     "source": play_account.PAGE}}
    if command == "play-api":
        fetch(db, "profiles", args.app)  # before the lock: an ID that is not an app's makes no lock file
        with lock(folder / (args.app + ".lock")):
            profile = fetch(db, "profiles", args.app)
            target = profile["targets"].get("android")
            if not target:
                raise ValueError("このアプリにはAndroidの対象がありません。")
            if args.set:
                target["play_staging"] = args.set == "on"
                save_config(db, "profiles", profile)
            return {"play_api": {"app": args.app, "enabled": bool(target.get("play_staging")),
                                 "note": "オンにすると、テストの下書きと、公開済みアプリの更新版の下書き・審査送信をPlay APIで行います。"
                                         "審査送信には版ごとの本人の承認が必要です。初回の公開はPlay Consoleで行います。"}}
    if command == "fix-plan":
        if bool(args.id) == bool(args.repo):
            raise ValueError("対象版のIDか --repo のどちらか一つを指定してください。")
        repo = Path(profile_repo(db, args.id)) if args.id else args.repo.expanduser().resolve()
        if not repo.is_dir():
            raise ValueError("リポジトリの場所を確認してください。")
        return {"fix_plan": {"repo": str(repo), "applied": False, "proposals": fixplan.proposals(repo)}}
    if command == "doctor":
        if args.id:
            release = fetch(db, "releases", args.id)
            profile = fetch(db, "profiles", release["app"])
            target = profile["targets"][release["platform"]]
            return {"doctor": {"platforms": [release["platform"]], "checks": tool_checks(
                [release["platform"]], target, profile["targets"], repo=profile["repo"])}}
        if not args.platform:
            raise ValueError("対象版のIDか --platform（ios・android・macos、複数可）を指定してください。")
        return {"doctor": {"platforms": sorted(set(args.platform)), "checks": tool_checks(args.platform)}}
    if command == "kickoff":
        # Resolve the entire selection before any network activity.
        selected = [fetch(db, "releases", identifier) for identifier in dict.fromkeys(args.ids)]
        batch = []
        for release in selected:
            identifier = release["id"]
            profile = fetch(db, "profiles", release["app"])
            if not registration_matches(release, profile["targets"][release["platform"]]):
                batch.append({"id": identifier, "platform": release["platform"], "open_questions": [],
                              "preflight": {"error": REGISTRATION_CHANGED}})
                continue
            extra = {}
            if args.store:
                try:
                    extra["preflight"] = execute(folder, db, argparse.Namespace(command="preflight", id=identifier, store=True))["preflight"]
                except (ValueError, OSError, subprocess.TimeoutExpired):
                    extra["preflight"] = {"error": "事前確認を完了できません。対象アプリの登録と接続を確認してください。"}
            current = execute(folder, db, argparse.Namespace(command="intake", id=identifier, answers_json=None, revision=None))
            target = profile["targets"][release["platform"]]
            batch.append({"id": identifier, "platform": release["platform"], **current,
                          "open_questions": open_questions(current["intake"]), **extra,
                          "lead_times": lead_times(release["platform"], saved_conditions(db, target, release)),
                          **({"update": update_report(db, profile, release)} if release.get("update") else {})})
        return {"platforms": sorted({release["platform"] for release in selected}), "releases": batch}
    if command == "resume":
        # アプリIDだけを渡されたら、そのアプリの版をまとめて照合する。1つの版にしか使えない指定は、版のIDを添えて断る。
        versions = [] if not args.id or db.execute("SELECT 1 FROM releases WHERE id = ?", (args.id,)).fetchone() else [
            row["id"] for row in db.execute(
                "SELECT id FROM releases WHERE json_extract(data,'$.app')=? AND COALESCE(json_extract(data,'$.archived'),0)=0 ORDER BY id",
                (args.id,))]
        if (args.id and not versions and db.execute("SELECT 1 FROM profiles WHERE id = ?", (args.id,)).fetchone()
                and not db.execute("SELECT 1 FROM releases WHERE id = ?", (args.id,)).fetchone()):
            # An app whose versions are all archived (or that has none): asking for "a version's ID" would mislead.
            archived = db.execute("SELECT COUNT(*) FROM releases WHERE json_extract(data,'$.app')=?", (args.id,)).fetchone()[0]
            raise ValueError("このアプリには、進められる版がありません。" + (
                f"版はすべてアーカイブ済みです（{archived} 件）。`archive {args.id} --app --restore` で一覧に戻せます。"
                if archived else "新しい版は update で登録してください。"))
        whole = not args.id or bool(versions)
        named = f"版のIDを指定してください: {'、'.join(versions)}。" if versions else ""
        if (getattr(args, "apply_drafts", False) or getattr(args, "upload_build", False)
                or getattr(args, "submit", False)) and (whole or not args.run or not args.store):
            raise ValueError("下書き更新・ビルド投入・審査送信には対象版と --run --store を指定してください。" + named)
        if getattr(args, "build_missing", False) and (whole or not args.run):
            raise ValueError("ビルドには対象版と --run を指定してください。" + named)
        if bool(args.device) != bool(args.device_id) or (args.device and whole):
            raise ValueError("端末を照合する場合は、対象版、端末名と端末IDを指定してください。" + named)
        if whole:
            batch = []
            for row in [{"id": key} for key in versions] or list(db.execute("SELECT id FROM releases WHERE COALESCE(json_extract(data,'$.archived'),0)=0 ORDER BY id")):
                try:
                    batch.append(execute(folder, db, argparse.Namespace(**{**vars(args), "id": row["id"]}))["resume"])
                except (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.TimeoutExpired) as exc:
                    batch.append({"id": row["id"], "state": "unconfirmed", **failure_words(exc)})
            pending = db.execute("SELECT data FROM settings WHERE id = ?", (guide.DRAFT_ID,)).fetchone()
            draft = json.loads(pending["data"]) if pending else {}
            return {"releases": batch, **({"start": "初回ガイドが途中です。`start` で続きから答えられます。"}
                                          if draft and not draft.get("registered") and not versions else {})}
    if command == "archive":
        return archive_releases(folder, db, args)
    if command == "migrate":
        return {"imported": migrate(db, folder / "delivery-workspace.json")}
    if command == "list":
        if getattr(args, "has_releases", False):
            # 初回案内の判定だけ。案件の点検、下書きの取得、旧Mac案件の取り込みは本画面の一覧で行う。
            row = db.execute("SELECT 1 FROM releases WHERE COALESCE(json_extract(data,'$.archived'),0)=0 LIMIT 1").fetchone()
            return {"has_releases": row is not None}
        drafts = open_start_drafts(db)
        drafts = {"start_drafts": drafts} if drafts else {}
        if warned := ledger_backup.warning(folder):
            drafts["ledger_warning"] = warned
        result = {**list_releases(db, folder), **drafts}
        try:
            added = migrate(db, folder / "delivery-workspace.json")
            return {**list_releases(db, folder), **drafts} if added else result
        except (ValueError, KeyError, TypeError, OSError):
            return {**result, "migration_error": "既存Mac案件の読み込みに失敗しました。Mac App Store画面から確認してください。"}
    if command == "legacy":
        return fetch(db, "legacy_mac", args.legacy_id)
    if command == "developer":
        return developer_settings(db, args)
    if command == "defaults":
        if args.regions:
            save_config(db, "settings", {"id": "release_defaults",
                                         "regions": WORLDWIDE if args.regions == WORLDWIDE else None})
        return {"defaults": {"regions": release_defaults(db)}}
    if command == "register":
        profile = getattr(args, "reviewed_profile", None) or profile_from(args.file.resolve())
        with lock(folder / (profile["id"] + ".lock")):
            row = db.execute("SELECT data FROM profiles WHERE id=?", (profile["id"],)).fetchone()
            if row and another_app(json.loads(row["data"]), profile, strict=False):
                raise ValueError(f"アプリID「{profile['id']}」は、フォルダもBundle IDも違う別のアプリがすでに使っています。"
                                 "上書きしないよう止めました。設定ファイルの id を別の値にしてください。")
            for platform, target in profile["targets"].items():
                if row and (old := json.loads(row["data"])["targets"].get(platform)):
                    link_filled_ids(old, target)
            dropped = dropped_by(json.loads(row["data"]), profile) if row else []
            save_config(db, "profiles", profile)
        return {"app": profile["id"], **({"dropped": dropped, "dropped_note": DROPPED_NOTE} if dropped else {})}
    if command == "release":
        source = args.file.resolve()
        value = getattr(args, "reviewed_release", None) or read_json(source)
        if not isinstance(value, dict):
            raise ValueError(NOT_AN_OBJECT)
        fields_needed(value, "app", "版の設定")
        # `keep_saved`: fields of the file that are not the person's answer (adding an app again), so a saved value stays.
        supplied = set(value) - set(getattr(args, "keep_saved", ()))
        profile = fetch(db, "profiles", value["app"])
        with lock(folder / (profile["id"] + ".lock")):
            profile = fetch(db, "profiles", profile["id"])
            release = release_from(source, profile, value)
            previous_row = db.execute("SELECT data FROM releases WHERE id=?", (release["id"],)).fetchone()
            if previous_row and getattr(args, "new_only", False):
                raise ValueError("この版は登録済みです。一覧から開いてください。" + (
                    f"アーカイブ済みのため一覧には出ていません。`archive {release['id']} --restore` で戻せます。"
                    if json.loads(previous_row["data"]).get("archived") else ""))
            previous = json.loads(previous_row["data"]) if previous_row else None
            path_fields = {"metadata", "pack", "artifact", "artifact_pattern"}
            preserve = set()
            target = profile["targets"][release["platform"]]
            identity = intake_identity(target)
            if previous and previous.get("registration_identity", previous.get("intake", {}).get("identity", identity)) == identity:
                preserve = (path_fields | {"price", "first", "purchases", "publication", "test_plan", "play_track"}) - supplied
                if not supplied & {"regions", "region_scope", "region_excludes"}:
                    preserve.update(("regions", "region_scope", "region_excludes"))
                preserve.update({"intake", "qa_gaps", "archived"} | ({"update"} - supplied))
                release.update({key: previous[key] for key in preserve if key in previous})
                for key in {"regions", "region_scope", "region_excludes"} & set(getattr(args, "keep_saved", ())) - set(previous):
                    release.pop(key, None)  # the saved countries are kept as they are: no part of the file's is mixed in
            elif not supplied & {"regions", "region_scope"} and release["track"] == "production" and release_defaults(db) == WORLDWIDE:
                release["region_scope"] = WORLDWIDE
            release["registration_identity"] = identity
            # When the version was first registered: a store reading taken before it says nothing about this version.
            release["registered_at"] = (previous or {}).get("registered_at") or now()
            save_config(db, "releases", release)
        target = profile["targets"][release["platform"]]
        announce("release_checks", release)
        return {"id": release["id"], "intake": checklist(release, target),
                "paths": {"kept": sorted(k for k in path_fields & preserve if release.get(k)),
                          "cleared": sorted(k for k in path_fields if (previous or {}).get(k) and not release.get(k))},
                "environment": environment_checks(folder, profile, target, release),
                **version_warnings(profile, release)}
    if command == "prepare" and not args.id:
        batch = []
        for row in list(db.execute("SELECT id FROM releases WHERE COALESCE(json_extract(data,'$.archived'),0)=0 ORDER BY id")):
            try:
                batch.append({"id": row["id"], "result": execute(folder, db, argparse.Namespace(command="prepare", id=row["id"]))})
            except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
                batch.append({"id": row["id"], "error": str(exc)})
        return {"releases": batch}
    release = fetch(db, "releases", args.id)
    profile = fetch(db, "profiles", release["app"])
    if command == "test-status":
        result = testing_section(db, profile["targets"][release["platform"]], release)
        if not result:
            raise ValueError("iOSのTestFlight案件またはGoogle Playのテストトラック案件を選んでください。")
        return result
    if command == "status":
        return snapshot(db, profile, release, memo={})[0]
    if command == "upload-plan":
        path = release.get("artifact")
        verified = None
        if path and uploads.secret_name(Path(path)) and not Path(path).is_symlink() and Path(path).suffix in (".ipa", ".aab", ".pkg"):
            target = profile["targets"][release["platform"]]
            if registration_matches(release, target) and artifact_status(target, release, db)["state"] == "pass":
                verified = path
        return {"upload_plan": upload_plan(release, args.file, args.readable_root, args.stage_dir, verified=verified)}
    if command == "apple-results":
        # 読み取りだけで、待つ間に他の作業を止めないよう、案件のロックは取らない。
        return {"apple_results": read_apple_results(db, profile, release, args.phase, args.wait)}
    if command == "update-status":
        if not release.get("update"):
            raise ValueError("公開中アプリの更新として登録した版を指定してください（`update`）。")
        return {"update": update_report(db, profile, release)}
    # A local build owns the release configuration, but unrelated update notes live in separate evidence rows.
    independent = command == "update-record" and any(
        row["id"] == args.item and row.get("depends") != "artifact" for row in updating.checks_for(release["platform"]))
    local_resume = (command == "resume" and getattr(args, "build_missing", False) and not args.store)
    shared = command == "build" or independent or local_resume
    busy = ValueError("ビルドが実行中か、設定を更新中です。終了を待って再実行してください。")
    with (nullcontext() if already_locked else lock(folder / (profile["id"] + ".lock"), busy, shared=shared)), (
            lock(folder / (profile["id"] + ".building"), busy) if local_resume else nullcontext()):
        release = fetch(db, "releases", args.id)
        profile = fetch(db, "profiles", release["app"])
        target = profile["targets"][release["platform"]]
        if not registration_matches(release, target):
            if command == "intake" and args.answers_json is None and not getattr(args, "reuse", None):
                return {"intake": checklist(release, target), "store_conditions": conditions_report(release, {}), "error": REGISTRATION_CHANGED}
            if command != "preflight" or args.store:
                raise ValueError(REGISTRATION_CHANGED)
        if command == "update-record":
            return record_update(db, profile, release, args)
        if command == "resume":
            return wording.for_stores(resume_release(db, profile, release, args, folder), [release["platform"]])
        if command == "approval-packet":
            return approval_packet(db, profile, release, args.action, args.baseline)
        if command == "record-readback":
            return {"readbacks": record_identity(db, target, release, args),
                    **version_warnings(profile, release, args.version)}
        if command == "review-finding":
            return review_finding(db, profile, release, args)
        if command == "apple-screen":
            state, keys = snapshot(db, profile, release)
            return {"apple_screen": screen_plan(db, target, release, state, keys, args)}
        if command == "record-store-state":
            if args.item in apple_screen.OPERATIONS:
                return screen_readback(db, profile, release, args)
            if args.item and storestate.canonical(args.item) == storestate.RELEASE and not (args.version and args.build):
                raise ValueError("release は画面で見た --version と --build も指定してください。")
            return record_store_state(db, target, release, args)
        if command == "record-store-conditions":
            return {"store_conditions": conditions_report(release, save_conditions(db, target, release, args))}
        if command == "preflight":
            return preflight(db, profile, release, args.store, folder)
        if command == "intake":
            report = checklist(release, target)
            reuse_from = getattr(args, "reuse_from", None)
            reuse = getattr(args, "reuse", None)
            if bool(reuse_from) != bool(reuse):
                raise ValueError("引継ぎ元と引き継ぐ項目を両方指定してください。")
            if args.answers_json is None and not reuse:
                conditions = saved_conditions(db, target, release)
                intake = observed_intake(release, target, conditions)
                intake["fields"] = guide.declaration_evidence(intake["fields"], profile["repo"], [release["platform"]])
                return {"intake": intake, "store_conditions": conditions_report(release, conditions),
                        **account_field(release, target)}
            if args.revision is not None and args.revision != report["revision"]:
                raise ValueError("確認リストが更新されました。対象版を開き直し、差分を確認してください。")
            try:
                answers = json.loads(args.answers_json) if args.answers_json is not None else {}
            except ValueError:
                raise ValueError("回答をJSONオブジェクトで指定してください。") from None
            inherited = {}
            if reuse:
                previous = fetch(db, "releases", reuse_from)
                if (previous["id"] == release["id"] or any(previous[key] != release[key] for key in ("app", "platform", "track"))
                        or previous.get("intake", {}).get("identity") != intake_identity(target)):
                    raise ValueError("同じアプリ・同じストア登録・同じトラックの確認済み方針を指定してください。")
                fields = {item["key"]: item for item in checklist(previous, target)["fields"]}
                if (not isinstance(answers, dict) or set(reuse) & answers.keys() or set(reuse) - REUSABLE
                        or any(fields.get(key, {}).get("state") != "saved" for key in reuse)):
                    raise ValueError("確認済みの項目を、今回の回答と重複しないよう指定してください。")
                inherited = {key: fields[key]["value"] for key in reuse}
            save_answers(release, target, {**inherited, **answers} if inherited else answers, now())
            release["intake"]["reused_from"].update({key: reuse_from for key in inherited})
            save_config(db, "releases", release)
            request = argparse.Namespace(phase=None, prepare=True, store=False, device=None)
            result = resume_release(db, profile, release, request, folder, inspect_devices=False)
            return {"intake": checklist(release, target), **account_field(release, target), **result}
        if command == "review-contact":
            from stores import Apple, review_contact_from_env
            if release["platform"] not in ("ios", "macos") or release["track"] != "production":
                raise ValueError("Appleの本番トラックの対象版を選んでください。")
            contact = review_contact_from_env()
            return Apple(target).sync_review_contact(release, contact)
        if command == "review-signin":
            from stores import Apple, review_signin_from_env
            if release["track"] != "production":
                raise ValueError("本番トラックの対象版を選んでください。")
            required = review_access(release, target)
            if required is None:
                raise ValueError("審査にログインが要るかが未定です。申告の「審査での特別なアクセス」を intake で決めてください。")
            if release["platform"] == "android":
                return {"state": "browser" if required else "not_required", "source": PLAY_SIGNIN_SOURCE,
                        "steps": list(PLAY_SIGNIN_STEPS) if required else
                        ["Play Console の App content > App access で、すべての機能を制限なく使える旨を選ぶ。"]}
            return Apple(target).sync_review_signin(release, required, review_signin_from_env() if required else None)
        if command == "data-safety":
            from stores import PLAY_SAFETY_FILE, Google, play_safety_labels
            if release["platform"] != "android":
                raise ValueError("Google Playの対象版を選んでください。")
            if not release.get("metadata"):
                raise ValueError(NO_LISTING)
            labels, counts = play_safety_labels(release["metadata"])
            report = {"file": PLAY_SAFETY_FILE, **counts, "source": PLAY_SAFETY_SOURCE}
            if not args.send:
                return {"state": "checked", **report,
                        "next": "--send を付けると Play のData safetyの回答をこのCSVで置き換えます。読み戻しはできません。"}
            return {**Google(target).send_safety_labels(labels), **report,
                    "next": "Play Console の App content > Data safety で内容と提出状態を確認してください。"}
        if command == "suggest-answers":
            from suggest import purchase_check
            purchase = purchase_check(profile["repo"], target.get("build_command", []))
            health = health_terms.report(profile["repo"])
            suggested = suggestions(profile["repo"])
            # Both the health words and the suggested `regulated` codes (VPN, background location...) are weighed
            # against the account kind: a personal account with an organization-only code is named now, as a candidate.
            codes = [*(["medical"] if any(item["org_only"] for item in health["candidates"]) else []),
                     *(code for row in suggested if row["key"] == "regulated" for code in row["value"].split(",") if code)]
            account = (play_account.assess(target.get("play_account"), ",".join(dict.fromkeys(codes)) or None)
                       if release["platform"] == "android" else {"state": "ok"})
            return {"suggestions": suggested, "health_candidates": health, **({"purchase_check": purchase} if purchase else {}),
                    "dependencies": dependencies.scan(profile["repo"], release["platform"]),
                    **({"play_account_restriction": {**account, "message": "（候補に基づく参考）" + account["message"]}} if account["state"] != "ok" else {}),
                    "rule": "根拠を本人と確認してから `intake` で保存する。見つからないことは「なし」の根拠にしない。"}
        if command in ("play-script", "record-screen"):
            if release["platform"] != "android":
                raise ValueError("Google Playの対象版を選んでください。")
            values = {item["key"]: item["value"] for item in checklist(release, target)["fields"]}
            for key, value in (target.get("declarations") or {}).items():
                values.setdefault(key, value)
            values["play_account"] = target.get("play_account")
            screens = play_console_script(values, release, *play_listing_urls(release, target),
                                          findings=dependencies.scan(profile["repo"]))
            restriction = account_restriction(release, target)
            marks = {item["screen"]: fingerprint([readback_scope(target), item["enter"]]) for item in screens}
            if command == "record-screen":
                note = args.note.strip()
                if args.screen not in marks or not note or privacy_text.kinds(note):
                    raise ValueError("台本にある画面名と、連絡先を含まない確認内容を指定してください。")
                record(db, release, "screen-" + args.screen, "", "recorded",
                       {"note": note, "mark": marks[args.screen]})
            for item in screens:
                row = db.execute("SELECT data,time FROM evidence WHERE release=? AND name=?",
                                 (release["id"], "screen-" + item["screen"])).fetchone()
                saved = json.loads(row["data"]) if row else None
                # 操作者の記録であって、ストアからの読み戻しではない。入力する値が変われば古くなる。
                item["recorded"] = {"state": "recorded" if saved["mark"] == marks[item["screen"]] else "stale",
                                    "note": saved["note"], "time": row["time"]} if saved else None
            return {"screens": screens, **account_field(release, target),
                    **({"stop": restriction["message"]} if restriction and restriction["state"] == "blocked" else {}),
                    "rule": "画面を公式ページと照合し、違う場合は止めて報告する。保存後に readback を確認するまで完了にしない。"
                            "申告の同意と審査への送信は本人が行う。"}
        if command == "product-script":
            return catalog.script(release, target)
        if command == "pages-draft":
            values = {item["key"]: item["value"] for item in checklist(release, target)["fields"]}
            for key, value in (target.get("declarations") or {}).items():
                values.setdefault(key, value)
            if values.get("purchases") not in ("yes", "no") and (known := app_purchases(db, release, target)) is not None:
                # A test release is not asked about purchases: the policy covers the app, so the production answer is used.
                values["purchases"] = "yes" if known else "no"
            return {"pages_draft": policy_pages.draft(profile["name"], values, target, profile["repo"], args.out,
                                                      folder, ROOT, approved=args.approved, reviewed=getattr(args, "reviewed_dir", None))}
        if command == "review-notes":
            from stores import Apple, review_notes_from_pack
            if release["platform"] not in ("ios", "macos") or release["track"] != "production":
                raise ValueError("Appleの本番トラックの対象版を選んでください。")
            return Apple(target).sync_review_notes(release, review_notes_from_pack(release))
        if command == "review-watch":
            from stores import Apple
            if release["platform"] not in ("ios", "macos") or release["track"] != "production":
                raise ValueError("Appleの本番トラックの対象版を選んでください。")
            return review_watch(db, release, Apple(target))
        if command == "record-rejection":
            if args.guideline is None and args.fixed is None and not (release["platform"] == "android" and args.note):
                raise ValueError("--guideline（指摘番号）か --fixed（直した内容）を指定してください。")
            noted = {}
            if args.guideline is not None or release["platform"] == "android" and args.note:
                noted = record_rejection(db, release, args.guideline, args.note, target=target,
                                         assignee=getattr(args, "assignee", "operator"))
            return {**noted, **(record_rejection_fix(db, target, release, args.fixed) if args.fixed is not None else {})}
        if command == "apple-declarations":
            from stores import Apple
            if release["platform"] not in ("ios", "macos") or release["track"] != "production":
                raise ValueError("Appleの本番トラックの対象版を選んでください。")
            answers, reasons = apple_answers(release, target)
            if not answers:
                raise ValueError("\n".join(reasons.values()))
            adapter, result = Apple(target), {}
            if "ageRating" in answers:
                result["age_rating"] = adapter.sync_age_rating(release, answers["ageRating"])
            if "usesNonExemptEncryption" in answers:
                result["export_compliance"] = adapter.sync_build_encryption(release, answers["usesNonExemptEncryption"])
            return {**result, **({"skipped": [skipped(name, reason) for name, reason in reasons.items()]} if reasons else {})}
        if command == "defer-test-qa":
            return {"testing": record_qa_gap(db, target, release, args)}
        if command in ("test-link", "record-test"):
            scope = testing_scope(target, release)
            if scope is None:
                raise ValueError("iOSのTestFlight案件またはGoogle Playのテストトラック案件を選んでください。")
            if command == "test-link":
                url = None if args.clear else validate_invite(args.url, target, release["track"])
                record(db, release, "test-invite", scope, "pass", {"message": "", "url": url})
            else:
                conflict = None
                if args.stage == "qa" and (args.outcome == "pass" or getattr(args, "severity", None)):
                    readbacks = saved_readbacks(db, target, release, include_history=False)
                    alias = (args.device or "").strip()
                    receipts = [readbacks[key].get(alias, {}) for key in ("devices", "running_apps")]
                    if any(receipt.get("outcome") in {"mismatch", "not_installed"} for receipt in receipts):
                        raise ValueError("端末と起動中アプリの版を対象ビルドに揃え、改めて照合してください。")
                    conflict = readbacks["identity_conflicts"].get(alias)
                save_observation(db, release, scope, args, now(), after_conflict=conflict)
            testing = testing_status(db, target, release, scope)
            return {"testing": testing, "test_workflow": decorate_steps(release, {"app": profile["name"]}, "test",
                    test_steps(release, testing, saved_readbacks(db, target, release), checklist(release, target)))}
        if command in ("check", "prepare"):
            audit(db, profile, release, folder)
            return snapshot(db, profile, release)[0]
        if command == "build":
            minutes = getattr(args, "wait", 0) or 0
            if not 0 <= minutes <= 120:
                raise ValueError("待つ時間（--wait）は、0から120分の整数で指定してください。")
            with lock(folder / (profile["id"] + ".building"), busy):
                if minutes:
                    wait_for_host(minutes * 60, waiting=lambda code: announce(
                        "memory_wait" if code == "memory_pressure" else "build_wait", release))
                announce("build", release)
                try:
                    return build(db, profile, release, folder)
                except BuildStopped as exc:
                    if minutes and exc.info["wait"] == "wait":
                        raise BuildStopped(exc.info["code"], f"{minutes}分の待機枠で開始できません。{exc.info['cause']}",
                                           exc.info["next"], wait="wait") from None
                    raise
        if command == "standing-approval":
            return {"standing_approval": standing_approval(db, target, release, args.grant, args.revoke)}
        if command == "attest":
            return attest(db, profile, release, args)
        if command == "verify-publication":
            return verify_publication(db, profile, release)
        if command == "import-qa":
            return import_qa(db, profile, release, args.file)
        if command in ("qa", "capture"):
            argv = target.get(command + "_command")
            if not argv:
                raise ValueError("アプリの実行手順を登録してください。")
            state, keys = snapshot(db, profile, release)
            if command == "qa" and next(item["state"] for item in state["checks"] if item["name"] == "artifact") != "pass":
                raise ValueError("署名済み成果物を確認してからQAを実行してください。")
            try:
                result = run(expand(argv, release), profile["repo"], timeout=7200)
            except (OSError, subprocess.TimeoutExpired):
                if command != "qa":
                    raise
                record(db, release, "qa-attempt", keys["qa"], "not_checked", {
                    "message": "QAを実行できませんでした。実行環境と登録済み手順を確認して再試行してください。",
                    "outcome": "runner_unavailable"})
                return snapshot(db, profile, release)[0]
            if command == "qa" and result.returncode:
                record(db, release, "qa-attempt", keys["qa"], "not_checked", {
                    "message": f"QAが終了コード {result.returncode} で停止しました。実行ログで環境要因とアプリの問題を切り分けてください。",
                    "outcome": "unclassified_failure", "exit_code": result.returncode})
            elif command == "qa":
                record(db, release, "qa", keys["qa"], "pass", {"message": "登録済みQAが通過しました。"})
            elif result.returncode:
                raise ValueError(f"再撮影の終了コードは {result.returncode} です。")
            return snapshot(db, profile, release)[0]
        if command in ("submit", "publish") and getattr(args, "withdraw_approval", False):
            # Only the ledger changes: no store is asked and nothing is sent.
            result = withdraw_approval(db, release, command)
            if (command == "submit" and result["state"] == "approval_withdrawn"
                    and verified_grant(release, saved_setting(db, standing.setting_id(release)))):
                # What was taken back would otherwise be sent by the standing approval: say what holds now.
                result.update(standing_held=True, message=result["message"] + WITHDRAWN_STANDING_NOTE)
            return result
        from stores import EDITABLE, RETURNED, Apple, Google, StoreError, play_listing, play_release_notes
        state, keys = snapshot(db, profile, release)
        android = release["platform"] == "android"
        if command == "draft" and getattr(args, "discard_edit", False):
            if not android:
                raise ValueError("--discard-edit はGoogle Playの版で使います。")
            gone = discard_play_edits(db, release, Google(target))
            return {"state": "edits_discarded", "discarded": gone,
                    "note": "未確定の編集だけを捨てました。公開中の内容は変わりません。"}
        if command == "draft" and android and (
                not target.get("play_staging") or release["track"] == "production" and not play_production(target, release)):
            require_ready(state, {item["name"] for item in state["checks"]} - {"screenshots", "metadata"})
            return {"state": "console_required", "console": state["console"], "images": state["images"],
                    "metadata": release["metadata"], "bundle": target["bundle"], "track": release["track"],
                    "version": release["version"], "build": release["build"],
                    "listing": {locale: play_listing(release["metadata"], locale) for locale in target["locales"]},
                    "release_notes": {item["language"]: item["text"]
                                      for item in play_release_notes(release["metadata"], target["locales"])}}
        # These two never use the Play API: said before the adapter asks for the store IDs.
        if android and command == "upload-build":
            raise ValueError("AndroidのAABはPlay Consoleまたは登録済みのテストトラック編集中に投入してください。")
        if android and command == "review-draft":
            raise ValueError("Play ConsoleのPublishing overviewで変更の範囲を確認してください。")
        if (command in {"submit", "upload-build", "review-draft", "draft"} and state.get("apple_screen", {}).get("active")):
            raise ValueError("管理画面の投入記録があります。再送せず apple-screen で手順と記録を確認してください。")
        adapter = Google(target) if android else Apple(target)
        if command == "upload-build":
            if release["platform"] == "android":
                raise ValueError("AndroidのAABはPlay Consoleまたは登録済みのテストトラック編集中に投入してください。")
            require_ready(state, set(item["name"] for item in state["checks"]) - {"artifact", "account", "account_setup"})
            path = Path(release["artifact"])
            expected = ".pkg" if release["platform"] == "macos" else ".ipa"
            if path.suffix != expected:
                raise ValueError("ストア提出用に書き出した成果物を選択してください。")
            remote = adapter.status(release)
            if remote["state"] == "registration_required":
                adapter.create_version(release)
                remote = adapter.status(release)
            returned = remote["state"] in RETURNED
            if remote["state"] not in EDITABLE:
                raise ValueError("App Store Connectで対象版の編集可能な下書きを確認してください。")
            sha = next(item["sha256"] for item in state["checks"] if item["name"] == "artifact")
            known = history(db, release, "upload-build")
            existing = adapter.available_build(release, remote["platform"])
            # Another file may take the number only when the store has no build of it and the last upload surely failed.
            if known and known[0]["digest"] != sha and (existing or known[0]["state"] != "failed"):
                raise ValueError("同じビルド番号で異なる成果物の投入履歴があります。ビルド番号を更新してください。")
            if existing:
                if not known:
                    raise ValueError("同じ版・ビルド番号がストアにあります。公式画面で成果物を照合してください。")
                if existing["attributes"].get("processingState") in ("FAILED", "INVALID"):
                    save_operation(db, release, "upload-build", sha, "rejected", {"processing": existing["attributes"]["processingState"]})
                    raise ValueError("Appleのビルド処理が失敗しました。届いたメールとApp Store Connectの表示で原因を直し、"
                                     "ビルド番号を上げて作り直してください（待っても変わりません）。")
                if existing["attributes"].get("processingState") != "VALID":
                    return {"state": "processing", "build": release["build"],
                            "message": "ビルドは送信済みです。Appleの処理が終わるのを待っています。審査には出していません。"}
                # A version that came back from review still holds the rejected build: the new one takes its place.
                if remote["build"] and remote["build"] != release["build"] and not returned:
                    raise ValueError("対象版に別のビルドが紐づいています。App Store Connectで確認してください。")
                if remote["build"] != release["build"]:
                    adapter.bind_build(remote["version_id"], existing["id"])
                readback = adapter.status(release)
                if readback["build_id"] != existing["id"]:
                    raise ValueError("ストアのビルド紐づけを読み戻せません。")
                save_operation(db, release, "upload-build", sha, "verified", {})
                return {"state": "build_verified", "build": release["build"], "remote": readback,
                        "message": store_result_message("upload-build", "build_verified")}
            # An earlier run is reconciled with the store before the build is sent again.
            if known and earlier_upload(db, release, adapter, remote["platform"], known[0]) == "processing":
                return {"state": "processing", "build": release["build"],
                        "message": "ビルドは送信済みです。Appleの処理が終わるのを待っています。審査には出していません。"}
            argv = adapter.transporter(path)
            if problem := transporter_problem(target):
                raise ValueError(problem)
            if digest(path) != sha:
                raise ValueError("投入前に成果物が変更されました。")
            log = build_log(folder, release, profile.get("repo") or folder, [argv], None)
            save_operation(db, release, "upload-build", sha, "running", {})
            try:
                result = run(argv, timeout=3600, merge=True)
            except subprocess.TimeoutExpired as exc:
                log.add("Transporter", argv, None, exc.output)
                save_operation(db, release, "upload-build", sha, "unknown", {"log": str(log.path)})
                raise ValueError(f"Transporterが時間内に終わりませんでした。App Store Connectのビルド処理を照会してください。ログ: {log.path}") from None
            if result.returncode:
                log.add("Transporter", argv, result.returncode, result.stdout)
                save_operation(db, release, "upload-build", sha, "failed", {"log": str(log.path), "returncode": result.returncode})
                tail = "\n".join(log.excerpt)
                raise ValueError(f"Transporterが終了コード {result.returncode} で止まりました。出力は伏せ字にしてログに残しました: {log.path}\n"
                                 f"{tail}\nApp Store Connectにこのビルドが届いていなければ、原因を直して upload-build をもう一度実行できます。")
            save_operation(db, release, "upload-build", sha, "requested", {})
            return {"state": "processing", "build": release["build"],
                    "message": store_result_message("upload-build", "processing")}
        if command == "draft":
            required = {"screenshots", "metadata", "account", "account_setup"}
            require_ready(state, set(item["name"] for item in state["checks"]) - required)
            if release["platform"] == "android":
                require_ready(state, {"device", "declarations", "checklist", "storefront", "qa", "publication", "conditions", "build_preflight"})
                artifact = next(item["sha256"] for item in state["checks"] if item["name"] == "artifact")
                edit_key = fingerprint([target, keys, artifact])
                mine = next((row for row in history(db, release, "play-edit")
                             if row["digest"] == edit_key and row["state"] in ("open", "validated")), None)
                # An edit built from other inputs, or one whose opening never finished, is thrown away (it was never
                # committed) instead of stopping every later draft.
                discard_play_edits(db, release, adapter, keep=mine["digest"] if mine else None)

                def opened():
                    adapter.status(release)
                    save_operation(db, release, "play-edit", edit_key, "opening", {})
                    created = adapter.new_edit()
                    if not isinstance(created, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", created):
                        raise ValueError("Playが返した編集IDを確認できません。")
                    save_operation(db, release, "play-edit", edit_key, "open", {"edit": created})
                    return created

                edit = json.loads(mine["data"])["edit"] if mine else opened()
                # What a production edit holds is what gets approved and sent. Contact details are never stored, so an
                # approval cannot cover them: on production they are changed on Play Console.
                contact, left = play_contact() if release["track"] != "production" else (None, [])
                try:
                    result = adapter.stage_edit(edit, release, state["images"], target["locales"], artifact, contact)
                except StoreError as error:
                    # An edit Play has dropped (it expires, or another edit replaced it) answers 404 or 400: open a
                    # new one once. A second refusal is reported as it is.
                    if not mine or error.status not in (400, 404):
                        raise
                    discard_play_edits(db, release, adapter)
                    edit = opened()
                    result = adapter.stage_edit(edit, release, state["images"], target["locales"], artifact, contact)
                save_operation(db, release, "play-edit", edit_key, "validated", {"edit": edit})
                if not result.get("release_notes"):
                    left.append(skipped("release_notes", "各言語フォルダに release_notes.txt（500文字以内）がないため、"
                                        "リリースノートは送っていません。"))
                words = store_result_message("draft", result.get("state"))
                return {**result, **({"skipped": left} if left else {}), **({"message": words} if words else {})}
            result = adapter.sync_draft(release, state["images"])
            left = []
            if release["track"] == "production":
                parts = [sync_apple_info(adapter, release, target), sync_apple_terms(adapter, release, target),
                         sync_apple_pack(adapter, release, target), sync_apple_review(adapter, release, target)]
                left = [item for part in parts for item in part.pop("skipped", [])]
                for part in parts:
                    result.update(part)
                if left:
                    result["skipped"] = left
            required_left = [item["item"] for item in left if item["item"] in REQUIRED_DRAFT]
            # Recorded only once every part was saved and read back; what was not sent is kept beside it.
            save_operation(db, release, "listing-draft", listing_draft_digest(target, keys, state["images"]),
                           "partial" if required_left else "verified",
                           {**({"skipped": [item["item"] for item in left]} if left else {}),
                            **({"required": required_left} if required_left else {})})
            if not_sent := draft_left(required_left, review_access(release, target) is None) if required_left else []:
                # In the person's words, beside `skipped`: the reasons there name variables an app cannot set.
                result["left_out"] = not_sent
            if words := store_result_message("draft", result.get("state"), not_sent):
                said = {row["item"] for row in not_sent}
                others = list(dict.fromkeys(DRAFT_ITEMS.get(item["item"], "ほかの項目") for item in left if item["item"] not in said))
                result.setdefault("message", words + ("ほかに送っていない項目: " + "、".join(others) + "。" if others else ""))
            return result
        if command == "review-draft":
            if release["platform"] == "android":
                raise ValueError("Play ConsoleのPublishing overviewで変更の範囲を確認してください。")
            require_ready(state, {"intake_production", "publication"})
            remote = adapter.status(release)
            if remote.get("build") != release["build"] or remote["state"] not in EDITABLE | {"READY_FOR_REVIEW"}:
                raise ValueError("App Store Connectで対象版とビルドの下書きを確認してください。")
            if remote["state"] in RETURNED and not rejection_fix(db, target, release):
                raise ValueError("差し戻された版です。指摘に対応し、record-rejection の --fixed で直した内容を記録してから実行してください。")
            result = adapter.review_draft(remote, create=True)
            save_operation(db, release, "review-draft", fingerprint([readback_scope(target), keys["storefront"]]), "verified", {})
            return {"draft": result, "message": store_result_message("review-draft", "verified")}
        if command == "submit" and release["platform"] == "ios" and release["track"] == "production" and release.get("update"):
            solo.before_submit(db, profile, release, state)
        if command == "submit" and play_production(target, release):
            adapter.plan(release, state["images"], target["locales"],
                         next((item.get("sha256") for item in state["checks"] if item["name"] == "artifact"), None),
                         managed_publishing(db, target, release))
        deferred = getattr(args, "save_approval", None)
        return dispatch_store(db, release, command, adapter, state, keys, deferred or getattr(args, "approve", None), target,
                              save_approval=bool(deferred), use_approval=getattr(args, "use_approval", False))


def run_migration(args):
    try:
        return 0, workspace_migration.run(args)
    except workspace_migration.MigrationStopped as exc:
        return 1, {"error": str(exc)}
    except (sqlite3.Error, OSError) as exc:
        # 旧保存先には書いていない。作りかけの移行先は片付け済みで、新しい保存先は現れていない。
        detail = f" 対象：{exc.filename}" if isinstance(exc, OSError) and exc.filename else ""
        return 1, {"error": "移行を止めました。旧保存先も新しい保存先も変わっていません。権限と空き容量を確認してください。" + detail}


LEDGER_DAMAGED = ("案件の保存ファイルが壊れています。上書きはしていません。`ledger-backup` で自動の控えを一覧し、"
                  "`ledger-backup --restore <名前>` で戻せます（今のファイルは別に残します）。")


def run_ledger_backup(args):
    folder = args.workspace.resolve()
    if args.confirm and not args.restore:
        raise ValueError("--confirm は --restore と一緒に指定してください。")
    if args.restore:
        return ledger_backup.restore(folder, args.restore, args.confirm)
    if args.now:
        ledger_backup.create(folder)
    return ledger_backup.describe(folder)


def start_error_kind(args, exc):
    """For `start`: whether the screen is out of date (`draft_changed`, `proposal_changed`, `files_changed`: read again)
    or the answer itself was refused (`input`: the message says what to fix, and reading again changes nothing)."""
    if getattr(args, "command", None) != "start" or not isinstance(exc, ValueError):
        return {}
    return {"error_kind": getattr(exc, "kind", "input")}


# The workspace whose ledger the last command opened, for the backup made after its answer.
USED_WORKSPACE = None


def run_parsed(args):
    global USED_WORKSPACE
    try:
        if args.command == "chrome-trial":
            import chrome_trial
            return 0, {"chrome_trial": chrome_trial.inspect(args.repo, args.archive)}
        if args.command == "chrome-go":
            import chrome_rehearsal
            workspace_path = args.workspace.resolve()
            if args.prepare_only:
                return 0, chrome_rehearsal.prepare_run(args.repo, workspace_path, create_new=args.create_new)
            import chrome_driver
            return chrome_driver.execute(args.repo, workspace_path, create_new=args.create_new)
        if args.command == "chrome-draft":
            import chrome_draft
            return 0, {"chrome_draft": chrome_draft.browser_script(
                args.repo, args.archive, args.publisher, args.item, args.resume_revision, args.resume_crx, args.evidence_dir,
                upload_images=args.upload_images, apply_privacy=args.apply_privacy,
                apply_distribution=args.apply_distribution, create_new=args.create_new)}
        if args.command == "ledger-backup":
            # 台帳を開かない。壊れて開けない台帳を戻すためのコマンドなので。
            return 0, {"ledger_backup": run_ledger_backup(args)}
        if args.command == "claim" and not (args.claim_action == "take" and not args.token):
            # Turns are kept beside the ledgers, one book for this Mac: only a new turn reads the release it is for.
            return 0, {"claim": run_claim(None, args)}
        USED_WORKSPACE = args.workspace.resolve()
        with database(USED_WORKSPACE) as db:
            result = execute(args.workspace.resolve(), db, args)
        return 0, result
    except Blocked as exc:
        return 1, {"error": str(exc), "details": exc.result}
    except BuildStopped as exc:
        return 1, {"error": str(exc), "build_stop": exc.info}
    except subprocess.TimeoutExpired:
        return 1, {"error": "登録された処理が時間内に完了しませんでした。実行状況を確認してください。"}
    except sqlite3.Error as exc:
        if "malformed JSON" in str(exc):
            # One record cannot be read as JSON (its basic code is "error", not "corrupt").
            return 1, {"error": ROW_DAMAGED}
        code = getattr(exc, "sqlite_errorcode", 0)
        if not code:  # Python 3.11未満はコードを持たないので、SQLiteの定型文から読み替える。
            code = next((number for text, number in (("is full", 13), ("is locked", 5), ("malformed", 11),
                                                     ("not a database", 26)) if text in str(exc)), 0)
        # SQLiteの基本コード（拡張コードの下位8ビット）。定数はPython 3.11未満にないので数値で書く。
        message = {
            13: "案件の保存先に空き容量を確保して再実行してください。",
            5: "別の処理が案件を保存中です。終了を待って再実行してください。",
            11: LEDGER_DAMAGED,
            26: LEDGER_DAMAGED,
        }.get(code & 0xFF, "案件の保存先の権限、空き容量、実行中のLaunch Towerを確認してください。")
        return 1, {"error": message}
    except (ValueError, KeyError, OSError, TypeError, AttributeError) as exc:
        message = str(exc) if isinstance(exc, ValueError) else "設定・ファイル・ツールまたはストア応答を確認してください。"
        if isinstance(exc, OSError) and exc.filename:
            message += f" 対象：{exc.filename}"
        return 1, {"error": message, **start_error_kind(args, exc)}
    except Exception as exc:
        # 呼び出し元は常にJSONを読む。例外の本文は秘密値を含み得るので、種類と発生位置だけを出す。
        traceback.print_tb(exc.__traceback__, file=sys.stderr)
        return 1, {"error": f"想定外のエラーで中断しました（{type(exc).__name__}）。"
                            "ストアへの操作中だった場合は、再実行の前に状態を再照会してください。"}


def response_line(payload):
    """One result as one line of JSON. A result that cannot be written as JSON is reported as such, never half-written."""
    try:
        return encoded(payload)
    except (TypeError, ValueError):
        return encoded({"error": "処理結果をJSONにできませんでした。再実行の前に状態を再照会してください。"})


# The resident worker that the macOS app keeps open (LaunchTowerBridge.swift reads the same lines).
# 1. Right after it starts it writes WORKER_HELLO as one line, so the caller knows the requests are understood.
# 2. Each request is one line {"args": [...], "workspace": "<optional folder>"}, and each answer is one line of JSON.
# 3. The requests end when its input closes. A line cut off before its newline is never run.
# 4. A request with "progress": true may get lines before its answer that say which part of the command has started:
#    ["progress", {"stage": "<name>", "release": "<ID, when it is about one>"}]. Every answer is a JSON object, so a
#    line that starts as that array is never one. Without the flag nothing but the answer is written.
WORKER_HELLO = {"worker": "launchtower", "protocol": 1}
WORKER_SIGNALS = tuple(getattr(signal, name) for name in ("SIGTERM", "SIGHUP", "SIGINT") if hasattr(signal, name))
WORKER_STOPPED = ("処理が中断されました。保存やストアへの操作の途中だった場合は、再実行の前に状態を再照会してください。")


# A stop asked from outside (the Mac app's 中止, a closed terminal). Python's default ends the process at once and
# leaves what it started (a build, Transporter, a registered QA command: each in its own session) running. Turning
# the signal into KeyboardInterrupt lets builds.run end that process group, and the ledger roll back, on the way out.
STOP_SIGNALS = tuple(getattr(signal, name) for name in ("SIGTERM", "SIGHUP") if hasattr(signal, name))
STOP_ASKED = []


def stop_on_signals():
    """Make the first terminate or hang-up signal unwind the running command. A later one does nothing: the caller sends
    a second one a few seconds on, and it must not cut the clean-up short. A signal that is already handled or ignored
    (nohup, android_capture inside a command) is left alone. Returns what `restore_signals` puts back."""
    before = {}

    def stop(number, frame):
        if STOP_ASKED:
            return
        STOP_ASKED.append(number)
        raise KeyboardInterrupt

    for number in STOP_SIGNALS:
        try:
            if signal.getsignal(number) is signal.SIG_DFL:
                before[number] = signal.signal(number, stop)
        except (ValueError, OSError):  # handlers can only be set from the main thread
            pass
    return before


def restore_signals(before):
    for number, handler in before.items():
        try:
            signal.signal(number, handler)
        except (ValueError, OSError):
            pass
    del STOP_ASKED[:]


def isolate_worker_streams():
    """Keep private copies of the request and answer pipes, then point descriptor 0 at /dev/null and descriptor 1 at
    stderr. A command, a child process or a stray print can then neither read the next request nor write into an answer.
    os.dup gives descriptors that child processes do not inherit."""
    requests = os.fdopen(os.dup(0), "rb")
    answers = os.fdopen(os.dup(1), "wb")
    sys.stdout.flush()
    null = os.open(os.devnull, os.O_RDONLY)
    try:
        os.dup2(null, 0)
    finally:
        os.close(null)
    os.dup2(2, 1)
    sys.stdin = open(os.devnull, encoding="utf-8")
    return requests, answers


def process_state():
    """What a command may change in the process and the next request must not inherit."""
    try:
        folder = os.getcwd()
    except OSError:
        folder = None
    return dict(os.environ), folder, {number: signal.getsignal(number) for number in WORKER_SIGNALS}


def restore_process_state(state):
    environment, folder, handlers = state
    if dict(os.environ) != environment:
        os.environ.clear()
        os.environ.update(environment)
    if folder is not None:
        try:
            os.chdir(folder)
        except OSError:
            pass
    for number, handler in handlers.items():
        if handler is not None and signal.getsignal(number) is not handler:
            try:
                signal.signal(number, handler)
            except (ValueError, OSError):  # handlers can only be set from the main thread
                pass


STDIN_COMMANDS = {"tester-check"}


def worker_request(raw, default_workspace, parser=None, listener=None):
    """Run one request line. Returns the answer (None for an empty line) and whether the worker has to stop. `listener`
    hears what the command announces, and only for a request that asked for it (`"progress": true`)."""
    global LISTENER
    import contextlib
    import io
    line = raw.strip()
    if not line:
        return None, False
    try:
        request = json.loads(line.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return {"error": "配信エンジンへの要求をJSONとして読めません。"}, False
    if not isinstance(request, dict):
        return {"error": "配信エンジンへの要求はJSONオブジェクトで渡してください。"}, False
    args, folder = request.get("args"), request.get("workspace", default_workspace)
    if not isinstance(args, list) or not args or not all(isinstance(item, str) for item in args):
        return {"error": "配信エンジンへの要求には、コマンドと引数を文字列の配列 args で渡してください。"}, False
    if not isinstance(folder, (str, Path)) or not str(folder).strip():
        return {"error": "保存先 workspace は空でない文字列で渡してください。"}, False
    usage, shown = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(shown), contextlib.redirect_stderr(usage):
            parsed = parse(["--workspace", str(folder), *args], parser)
    except SystemExit as exc:
        if exc.code in (0, None):
            return {"error": "ヘルプは単発の実行（launchtower.py <コマンド> --help）で表示してください。"}, False
        lines = usage.getvalue().strip().splitlines()
        return {"error": lines[-1] if lines else "コマンドの引数を確認してください。"}, False
    if parsed.command == "worker":
        return {"error": "worker の中で worker は起動できません。"}, False
    if parsed.command in STDIN_COMMANDS:
        # The worker's standard input carries the requests: a command that reads its own input there would count nothing.
        return {"error": f"{parsed.command} は標準入力を読むため、単発の実行（launchtower.py {parsed.command}）で使ってください。"}, False
    # The parser is reused, so a list default (action="append") must not be shared with the next request.
    for name, value in vars(parsed).items():
        if isinstance(value, list):
            setattr(parsed, name, list(value))
    state = process_state()
    LISTENER = listener if request.get("progress") is True else None
    try:
        return run_parsed(parsed)[1], False
    except (SystemExit, KeyboardInterrupt):
        # A terminate or hang-up signal unwinds the command (android_capture). Answer, then stop as asked.
        return {"error": WORKER_STOPPED}, True
    finally:
        LISTENER = None
        restore_process_state(state)


def serve_worker(default_workspace, requests, answers):
    """Answer each request line with one line of JSON until the requests end. Returns the exit code."""
    global USED_WORKSPACE

    def answer(payload):
        answers.write(response_line(payload).encode("utf-8") + b"\n")
        answers.flush()

    def progress(stage, release):
        answers.write(encoded(["progress", {"stage": stage, **({"release": release} if release else {})}]).encode("utf-8") + b"\n")
        answers.flush()

    parser = build_parser()
    signals = stop_on_signals()
    try:
        answer(WORKER_HELLO)
        for raw in requests:
            if not raw.endswith(b"\n"):
                break  # cut off: whoever sent it is gone, and part of a command is never run
            payload, stop = worker_request(raw, default_workspace, parser, progress)
            folder, USED_WORKSPACE = USED_WORKSPACE, None
            if stop:
                # Close the requests before answering: once the answer arrives, any later request fails to be written
                # instead of being taken in and never answered, so the caller knows it was not run.
                requests.close()
            if payload is not None:
                answer(payload)
            if stop:
                break
            if folder:
                ledger_backup.create_if_due(folder)  # 答えを返した後なので、画面は待たない。
    except BrokenPipeError:
        pass  # whoever asked is gone; nothing is left to answer
    except KeyboardInterrupt:
        return 130
    finally:
        restore_signals(signals)
    return 0


def main():
    args = parse()
    if args.command == "worker":
        requests, answers = isolate_worker_streams()
        return serve_worker(args.workspace.resolve(), requests, answers)
    signals = stop_on_signals()
    try:
        if args.command == "migrate-workspace":
            # 新しい保存先を台帳ごと作ってしまわないよう、run_parsed（台帳を開く）を通さない。
            code, payload = run_migration(args)
        else:
            code, payload = run_parsed(args)
    except KeyboardInterrupt:
        if not STOP_ASKED:
            raise  # Ctrl-C at a terminal: as before
        print(response_line({"error": WORKER_STOPPED}), flush=True)
        return 128 + int(STOP_ASKED[0])  # whoever asked is waiting for the process to end: no backup now
    finally:
        restore_signals(signals)
    print(response_line(payload), flush=True)
    if USED_WORKSPACE:
        ledger_backup.create_if_due(USED_WORKSPACE)
    return code


if __name__ == "__main__":
    sys.exit(main())
