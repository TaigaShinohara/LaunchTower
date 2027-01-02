"""Carry the next version of a published iOS app to the store with scripts and the person's answers only.

`solo` shows one sheet: the questions a person can answer now, what stopped and what the person does about it, and the one
button that goes on. It adds no gate and removes none. Each record that a submission needs is written by the function that
always wrote it (attest, update-record, review-finding), and only from two sources: a value this program read itself, or an
answer the person gave to one question. An answer is kept with a digest of what it was about, so a later change asks again.
Where a value cannot be read, nothing is recorded and the sheet says so."""
import argparse
import functools
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

import audit_text
import autopilot
import dependencies
import intake
import privacy_text
import source_version
import standing
import update as updating
import xcproj
from builds import GIT_READ, digest, run, tree_digest
from intake import WORLDWIDE
from ledger import fetch, fingerprint, history, now, record
from workflow import CHECK_LABELS, cleared

DATA = Path(__file__).resolve().parents[1] / "data" / "solo-questions.json"
CONSOLE = "https://appstoreconnect.apple.com"
READINESS = ".app-review-readiness.json"
BROKE = (ValueError, KeyError, TypeError, AttributeError, IndexError, OSError, subprocess.TimeoutExpired)
ANSWERED = {"ok", "na"}
PASSES = 5
# The EU members and the other countries of the European Economic Area.
EU = set("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE IS LI NO".split())
SEND = "send_to_store"
# These only wait for an earlier step. While something earlier is stopped they are not shown as stops of their own.
WAITING_STEPS = {"distribution", "declarations", "checklist", "update_readiness", "storefront", "device", "qa", "registered_qa", "store_build",
                 "upload_build", "store_readback", "conditions_draft", "review_draft", "account"}
PROBLEM = {"value": "problem", "label": "問題がある、または分からない"}

# What a person does, without an agent, when a step of an iOS update stops. Every step that the engine can hand over has
# an entry (test_solo checks it), and none of them says "ask an agent".
ROUTE = {
    "app_folder": "ドライブをつなぐか、フォルダを元の場所へ戻します。場所を変えたときは、アプリの設定でいまの場所を選び直します。",
    "recheck": "少し待ってから「続きを進める」を押します。同じ結果が続くときは、アプリの設定にあるフォルダの場所を確かめます。",
    "mac_setup": "表示された証明書・プロファイル・サインインを、Xcodeの Settings > Accounts で用意してから「続きを進める」を押します。",
    "source": "下の指摘ごとの直し方のとおりにアプリを直すか、「指摘」の質問に答えてから「続きを進める」を押します。",
    "build_preflight": "配布設定の指摘を、書かれている直し方のとおりに直してから「続きを進める」を押します。",
    "metadata": "掲載原稿のフォルダを開き、指摘された欄の文を直して保存してから「続きを進める」を押します。",
    "screenshots": "掲載画像の画面で、足りない機種の画像を撮って取り込んでから「続きを進める」を押します。",
    "artifact": "ビルドが止まった理由を読み、書かれている所を直してから「続きを進める」を押します。コードの誤りのときは、アプリを直してからです。",
    "build_failed": "ログの最後のエラーが指すファイルを直してから「続きを進める」を押します。",
    "account": "「開発者アカウントと契約」の質問に答えます。",
    "account_setup": "App Store Connect の「ビジネス」で、契約・税金・口座の残りを本人が済ませ、アプリの質問で「準備ができた」と答えます。",
    "intake_production": "残っているアプリの質問に答えます。",
    "conditions": "アプリの質問で、価格・配信する国・公開の方法を決めます。",
    "declarations": "「プライバシーの表示」と「申告の確かめ直し」の質問に答えます。",
    "checklist": "残っている質問に答えます。141項目は、答えから1つずつ記録します。",
    "update_readiness": "残っている質問に答えます。ストアの値は「続きを進める」が読みます。",
    "storefront": "「続きを進める」を押すと、ストアの値を読んで照らします。違いが出たら、書かれている欄を App Store Connect で直します。",
    "device": "TestFlightから入れたこのバージョンを実機で操作し、実機の質問に答えます。",
    "distribution": "TestFlight にこのバージョンが出ているかを App Store Connect で見て、出ていなければテストする人のグループに追加してから「続きを進める」を押します。",
    "qa": "登録してある自動テストの出力を読み、失敗した所を直してから「続きを進める」を押します。",
    "registered_qa": "「続きを進める」を押すと、登録してある自動テストを動かします。",
    "test_regressions": "実機で見つけた問題をアプリで直し、ビルド番号を上げて新しいバージョンとして登録します。",
    "public_pages": "ポリシーとサポートのページを公開し、アプリの質問で「公開済み」と答えます。",
    "contacts": "受信できる連絡先のメールを用意し、アプリの質問で「作成済み」と答えます。",
    "listing_copy": "掲載原稿のフォルダの文を自分で書き、アプリの質問で「自分で書く」と答えます。",
    "listing_strength": "任意です。掲載文をよくしたいときだけ、挙がった欄を書き直します。しなくても先へ進めます。",
    "testers": "テストする人をアプリの質問で決めます。自分だけなら「自分だけ」を選びます。",
    "store_regions": "App Store Connect の「価格および配信状況」で、国の一覧を予定と同じにしてから「続きを進める」を押します。",
    "store_declarations": "App Store Connect で、未回答と出ている申告に本人が答えてから「続きを進める」を押します。",
    "child_law_attestation": "子ども向けの決まりに従っているかを本人が確かめ、App Store Connect の質問に答えます。",
    "authentication": "App Store Connect の API キーを1つ用意して設定します。Launch Tower の設定にある手順のとおりに進めます。",
    "transporter": "Mac App Store から Transporter を入れて、「続きを進める」を押します。",
    "review_contact": "App Store Connect のこのバージョンの「App Reviewに関する情報」に、連絡先を入力して保存します。",
    "connected_devices": "iPhoneをケーブルかWi-Fiでこの Mac につなぐか、TestFlight から入れて操作し、実機の質問に答えます。",
    "test_plan": "実機で見る操作を、アプリの質問の「テストの内容」に書きます。",
    "test_audience": "テストする人をアプリの質問で決めます。自分だけなら「自分だけ」を選びます。",
    "participation": "テストする人が招待を受けたかを TestFlight で見ます。自分だけで試すなら、実機の質問に答えるだけで済みます。",
    "availability": "TestFlight にこのバージョンが出ているかを見ます。",
    "installation": "TestFlight からこのバージョンを入れます。",
    "test_approval": "TestFlight の配信を始めてよいかを、App Store Connect で本人が決めます。",
    "test_complete": "テストの工程は済んでいます。",
    "iphone": "iPhoneの実機を用意して、実機の質問に答えます。",
    "ipad": "iPadの実機を用意して、実機の質問に答えます。",
    "store_connection": "通信を確かめて「続きを進める」を押します。続くときは、API キーの役割が App Manager かを App Store Connect で見ます。",
    "store_readback": "「続きを進める」を押すと、ストアの状態を読みます。",
    "store_state": "App Store Connect でこのバージョンを開き、表示された状態の案内のとおりに済ませてから「続きを進める」を押します。",
    "store_build": "「ストアへ送る」の質問に答えてから「続きを進める」を押します。",
    "registration": "App Store Connect でアプリの登録を確かめ、Apple ID の番号をアプリの設定に入れます。",
    "upload_build": "「ストアへ送る」の質問に答えてから「続きを進める」を押します。",
    "apple_processing": "Appleの処理が終わるのを待ちます。終わるとメールが届きます。そのあと「続きを進める」を押します。",
    "apple_processing_failed": "Appleから届いたメールの理由をアプリで直し、ビルド番号を上げて新しいバージョンとして登録します。",
    "apple_draft": "書かれている項目を App Store Connect に入力して保存してから「続きを進める」を押します。",
    "review_draft": "「続きを進める」を押すと、審査用の下書きに追加します。",
    "conditions_draft": "「続きを進める」を押すと、価格・国・公開の方法をストアから読んで照らします。",
    "apple_screen": "App Store Connect の画面で進めている途中です。「ビルドと提出」の手順の続きを、画面のとおりに済ませます。",
    "approval": "下の確認票を読み、よければ「承認して進める」を押します。Macの本人確認が出ます。",
    "review": "審査の結果を待ちます。結果が出るとメールが届きます。そのあと「続きを進める」を押します。",
    "review_feedback": "App Store Connect で審査からのメッセージを読み、「差し戻し」の質問に答えます。",
    "publication": "「続きを進める」を押すと、国ごとに公開されたかを読みます。反映には最大で24時間ほどかかります。",
    "complete": "このバージョンの作業は終わりです。することはもうありません。",
    "local_audits": "「続きを進める」を押すと、点検をやり直します。",
    "checklist_rules": "任意です。規則が新しくなった項目を読み、関係するときだけ答え直します。",
    "intake": "残っているアプリの質問に答えます。",
    "device_mismatch": "実機に入っているバージョンが違います。TestFlight でこのバージョンを入れ直してから「続きを進める」を押します。",
    "device_identity": "実機に入っているバージョンを TestFlight の画面で見て、このバージョンを入れ直します。",
    "running_app_mismatch": "実機のアプリをいったん終わらせ、TestFlight からこのバージョンを入れ直します。",
    "store_mismatch": "App Store Connect を開き、挙がった所を予定と同じに直してから「続きを進める」を押します。予定のほうが違うときは、アプリの質問か掲載原稿を直します。",
    "store_images": "App Store Connect でこのバージョンのスクリーンショットを開き、前のバージョンから残った画像を枠ごとに消して保存してから「続きを進める」を押します。",
    "readiness": "対応する質問に答えます。",
    "other": "表示された理由のとおりに直してから「続きを進める」を押します。",
}


@functools.lru_cache(maxsize=1)
def catalog():
    return json.loads(DATA.read_text(encoding="utf-8"))


def route(code):
    if code in ROUTE:
        return ROUTE[code]
    # Free space and tools on this Mac carry the name of the folder or the tool.
    return "足りない物や空き容量を、表示された理由のとおりに用意してから「続きを進める」を押します。"


def _tower():
    import launchtower
    return launchtower


# ---- which version

def current(db, identifier):
    """(profile, the version in progress or None, the published version it follows or None)."""
    tower = _tower()
    row = db.execute("SELECT data FROM releases WHERE id=?", (identifier,)).fetchone()
    if row:
        release = json.loads(row["data"])
        profile = fetch(db, "profiles", release["app"])
        if release["platform"] != "ios" or release["track"] != "production":
            raise ValueError("いまは、公開中のiOSアプリの次のバージョンだけを質問で進められます。")
        if release.get("update"):
            return profile, release, None
        if tower.confirmed_published(db, profile, release):
            return profile, None, release
        raise ValueError("初めての公開は、まだ質問だけでは進められません。公開中のアプリの次のバージョンを選んでください。")
    profile = tower.find_registered(db, identifier)
    if profile is None:
        raise ValueError("登録済みのアプリか、バージョンを指定してください。")
    releases = [json.loads(item["data"]) for item in db.execute(
        "SELECT data FROM releases WHERE json_extract(data,'$.app')=? AND COALESCE(json_extract(data,'$.archived'),0)=0",
        (profile["id"],))]
    releases = [item for item in releases if item["platform"] == "ios" and item["track"] == "production"]
    done = [item for item in releases if tower.confirmed_published(db, profile, item)]
    going = [item for item in releases if item.get("update") and item not in done]
    if len(going) > 1:
        raise ValueError("進行中のバージョンが複数あります。進めるバージョンを選んでください: " + "、".join(item["id"] for item in going))
    parent = max(done, key=lambda item: version_key(item["version"]) + version_key(item["build"]), default=None)
    if going:
        return profile, going[0], parent
    if not parent:
        raise ValueError("公開を確かめたバージョンがまだありません。先に、公開中のバージョンを「公開中のアプリを取り込む」で登録してください。")
    return profile, None, parent


def version_key(value):
    return tuple(int(part) for part in re.findall(r"\d+", str(value))[:4])


# ---- what an answer is about

def code_digest(repo):
    """The app's source, committed or not. The record of manual checks that this program writes is left out."""
    listed = run([*GIT_READ, "ls-tree", "-r", "-z", "--full-tree", "HEAD"], repo)
    changed = run([*GIT_READ, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all"], repo)
    root = run([*GIT_READ, "rev-parse", "--show-toplevel"], repo)
    if listed.returncode or changed.returncode or root.returncode:
        raise ValueError("アプリのフォルダをGitで読めません。")
    top, skip = Path(os.fsdecode(root.stdout.rstrip(b"\n"))), READINESS.encode()
    result = hashlib.sha256()
    for entry in listed.stdout.split(b"\0"):
        if not entry.endswith(skip):
            result.update(entry + b"\0")
    for entry in sorted(set(changed.stdout.split(b"\0")) - {b""}):
        if entry.endswith(skip):
            continue
        path = top / os.fsdecode(entry[3:])
        value = (os.readlink(path) if path.is_symlink() else digest(path) if path.is_file()
                 else tree_digest(path) if path.is_dir() else "missing")
        result.update(repr((entry, value)).encode())
    return result.hexdigest()


def basis(profile, release, state):
    target = profile["targets"][release["platform"]]
    checks = {item["name"]: item for item in state["checks"]}
    artifact = checks.get("artifact", {})
    listing, pack = release.get("metadata"), release.get("pack")
    return {
        "source": code_digest(profile["repo"]),
        "declared": fingerprint([{item["key"]: item["value"] for item in intake.checklist(release, target)["fields"]}]),
        "artifact": artifact.get("sha256") if artifact.get("state") == "pass" else None,
        "images": tree_digest(Path(pack)) if pack and Path(pack).is_dir() else None,
        "listing": tree_digest(Path(listing)) if listing and Path(listing).is_dir() else None,
        "terms": [release.get(key) for key in ("regions", "region_scope", "region_excludes", "price", "purchases", "publication")],
        "release": [target["bundle"], target.get("store_id")]}


def stamp(question, parts):
    """What the answer to this question rests on. The wording of the checklist boxes is part of it."""
    boxes = {box: catalog()["box_digests"].get(box) for box in question.get("boxes", [])}
    return fingerprint([question["id"], question["ask"], boxes, {name: parts[name] for name in question["basis"]}])


def saved(db, release, identifier):
    row = db.execute("SELECT digest, state, data, time FROM evidence WHERE release=? AND name=? ORDER BY time DESC, rowid DESC LIMIT 1",
                     (release["id"], "solo:" + identifier)).fetchone()
    return {**json.loads(row["data"]), "digest": row["digest"], "value": row["state"], "time": row["time"]} if row else None


# ---- what the app is

def facts(profile, release, signs=None):
    """{fact: True, False, or None when it is not known}. Only False leaves a question out. A "no" that the source
    contradicts is not taken: the question is asked."""
    target = profile["targets"][release["platform"]]
    values = {item["key"]: item["value"] for item in intake.checklist(release, target)["fields"]}
    signs = autopilot.source_signs(profile["repo"]) if signs is None else signs

    def says(key, no, yes):
        value = values.get(key)
        return True if value in yes else False if value in no and not signs.get(key) else None

    account = says("account_creation", {"no"}, {"yes"})
    access = says("app_access", {"na"}, {"required"})
    local = says("data", {"local"}, {"user_directed", "transmitted"})
    tracking = says("tracking", {"no"}, {"yes"})
    regions, excluded = set(release.get("regions") or []), set(release.get("region_excludes") or [])
    worldwide = release.get("region_scope") == WORLDWIDE

    def sold(codes):
        if worldwide:
            return bool(set(codes) - excluded)
        return bool(set(codes) & regions) if regions else None

    france = sold({"FR"})
    if france and values.get("encryption") == "exempt":
        france = False
    groups = {part for part in target.get("categories") or [] if part}
    plain = values.get("regulated") == "none" and bool(groups) and not any("HEALTH" in item or "MEDICAL" in item for item in groups)
    return {"login": True if True in (account, access) else False if (account, access) == (False, False) else None,
            "account_creation": account, "purchases": says("purchases", {"no"}, {"yes"}), "ai": says("ai", {"no"}, {"yes"}),
            "children": says("age", {"general", "adults"}, {"children"}), "ugc": says("ugc", {"no"}, {"yes"}),
            "collects": local, "tracking": False if local is False and not signs.get("tracking") else tracking,
            "eu": sold(EU), "us": sold({"US"}), "china": sold({"CN"}), "france": france,
            "worldwide": True if worldwide and "SY" not in excluded else sold({"SY"}),
            "medical": False if plain and values.get("sensitive_content") == "none" else None}


def link_to(question, target):
    link = question.get("link") or ""
    if link == "app":
        return f"{CONSOLE}/apps/{target['store_id']}/distribution" if target.get("store_id") else CONSOLE + "/apps"
    return CONSOLE + "/business" if link == "business" else link


def evidence_lines(db, profile, release, state, names):
    """What the program read itself, shown above the question. It never answers the question."""
    target = profile["targets"][release["platform"]]
    lines, reading = [], store_summary(db, release)
    for name in names or ():
        if name in ("permission_diff", "schema_diff"):
            try:
                diff = updating.source_diff(Path(profile["repo"]), release["platform"], release["update"].get("published_ref") or "")
            except BROKE:
                lines.append("公開中のバージョンとの違いを読めません。次のバージョンの登録で、公開中のバージョンのコミットを選んでください。")
                continue
            if name == "permission_diff":
                lines += [f"{label}: {updating.diff_summary(diff[key])}" for key, label in
                          (("removed", "消えた"), ("added", "増えた")) if diff[key]] or ["公開中のバージョンから、権限と説明文の増減はありません。"]
            else:
                before, after = "、".join(diff["schema_before"]), "、".join(diff["schema_after"])
                lines.append(f"保存形式の変化: 前 {before or 'なし'} ／ 後 {after or 'なし'}" if before or after
                             else "機械で読める範囲では、保存形式の変化はありません。")
                lines += [f"{item} は、機械では保存形式を完全に比べられません。" for item in diff["unsupported"]]
        elif name == "declarations":
            lines += [f"{item['title']}: {next((o['label'] for o in item['options'] if o['value'] == item['value']), item['value'])}"
                      for item in intake.checklist(release, target)["fields"]
                      if item["key"] in intake.APP_DECLARATIONS and item["value"]]
        elif name == "sdks":
            found = dependencies.scan(profile["repo"], release["platform"])
            lines += [f"入っている部品: {row['label']}" for row in found] or ["データを送る部品は、機械では見つかりませんでした。"]
        elif name == "pages":
            lines += sorted(updating.registered_pages(release, target))
        elif name == "images":
            images = state.get("images") or []
            lines.append(f"画像 {len(images)}枚。フォルダ: {release.get('pack') or 'なし'}")
        elif name == "listing":
            lines.append(f"掲載原稿のフォルダ: {release.get('metadata') or 'なし'}")
        elif name == "test_plan":
            plan = release.get("test_plan") or {}
            lines += [f"{device}: {'、'.join(steps)}" for device, steps in plan.items()] if isinstance(plan, dict) else []
        elif name == "review_notes":
            notes = Path(release.get("metadata") or "/nonexistent") / "review_information/notes.txt"
            lines.append("審査メモの原稿: " + (notes.read_text()[:400] if notes.is_file() else "なし"))
        elif name in ("territories", "build", "age_rating", "content_rights", "account") and reading:
            lines += reading.get(name) or []
    return lines


# ---- the store, read only

ON_SALE = {"READY_FOR_SALE", "READY_FOR_DISTRIBUTION"}


def already_out(release, state):
    """The store was seen selling this very version, and its publication is not on record yet: it was finished on the store's
    own screens. Its open questions have lost their purpose; what is left is to confirm the publication."""
    receipt = state.get("readbacks", {}).get("production_store", {})
    return receipt.get("state") in ON_SALE and (receipt.get("version"), receipt.get("build")) == (release["version"], release["build"]) \
        and state["workflow"]["phases"]["production"][0]["code"] != "complete"


def store_summary(db, release):
    return saved(db, release, "store-reading") or {}


def read_store(release, target, images):
    """One reading of everything the store keeps for this version. The listing texts are compared and not kept."""
    from stores import Apple
    adapter = Apple(target)
    remote = adapter.status(release)
    adapter.check_app()
    rows = adapter.localizations(remote["version_id"])
    info = adapter.editable_app_info()
    names = {row["attributes"]["locale"]: row["attributes"]
             for row in adapter.client.elements(f"/v1/appInfos/{info['id']}/appInfoLocalizations")}
    fields = {"description": "description", "keywords": "keywords", "promotional_text": "promotionalText", "release_notes": "whatsNew"}
    # The texts are compared here and only the names of the fields that differ leave this function.
    kept = {"description": "description", "keywords": "keywords", "promotional_text": "promotionalText", "release_notes": "whatsNew",
            "support_url": "supportUrl", "marketing_url": "marketingUrl", "name": "name", "subtitle": "subtitle", "privacy_url": "privacyPolicyUrl"}
    unlike = []
    for locale in target["locales"]:
        held = {**(names.get(locale) or {}), **(rows[locale]["attributes"] if locale in rows else {})}
        for ours, theirs in kept.items():
            path = Path(release["metadata"]) / locale / (ours + ".txt")
            if path.is_file() and path.read_text(encoding="utf-8").strip() != (held.get(theirs) or "").strip():
                unlike.append(f"{locale} {ours}")
    texts = {locale: {**{ours: rows[locale]["attributes"].get(theirs) or "" for ours, theirs in fields.items()},
                      "subtitle": (names.get(locale) or {}).get("subtitle") or ""}
             for locale in target["locales"] if locale in rows}
    placed = {locale: len(list(adapter.client.elements(
        f"/v1/appStoreVersionLocalizations/{row['id']}/placements", {"filter[placementType]": "APP_SCREENSHOT"})))
        for locale, row in rows.items()}
    wanted = {locale: sum(image["locale"] == locale for image in images) for locale in {*target["locales"], *rows}}
    sold = adapter.territory_choices()
    territories = sorted(code for code, available in sold.items() if available)
    prices = adapter.price_schedule(territories)
    rights = adapter.client.request(f"/v1/apps/{target['store_id']}", params={"fields[apps]": "contentRightsDeclaration"})[
        "data"]["attributes"].get("contentRightsDeclaration")
    rating = adapter.client.request(f"/v1/appInfos/{info['id']}/ageRatingDeclaration")["data"]["attributes"]
    from apple_assets import picture_gaps
    pictures = picture_gaps(adapter.client, {locale: row["id"] for locale, row in rows.items()}, target, images) if images else ["掲載画像がありません"]
    return {"remote": remote, "texts": texts, "unlike": unlike, "pictures": pictures, "extra_locales": sorted(set(rows) - set(target["locales"])),
            "missing_locales": sorted(set(target["locales"]) - set(rows)), "placed": placed, "wanted": wanted,
            "territories": territories, "not_sold": sorted(set(sold) - set(territories)), "prices": prices, "rights": rights,
            "unanswered": sorted(key for key, value in rating.items() if value is None and not key.startswith("kids")
                                 and key not in ("koreaAgeRatingOverride", "ageRatingOverride", "ageRatingOverrideV2",
                                                 "developerAgeRatingInfoUrl", "gracRatingClassificationNumber")),
            "medical_often": str(rating.get("medicalOrTreatmentInformation") or "") not in ("NONE", "INFREQUENT", "INFREQUENT_OR_MILD")}


def differences(release, target, reading, state):
    """What the store holds that is not what this version is meant to have. Empty only when every value was read and is the same."""
    remote, found = reading["remote"], []
    if remote.get("build") != release["build"] or remote.get("build_state") != "VALID":
        found.append(f"このバージョンに選ばれているビルドは {remote.get('build') or 'なし'}（{remote.get('build_state') or '状態不明'}）です。"
                     f"予定は {release['build']} です。")
    wanted = {"manual": "MANUAL", "automatic": "AFTER_APPROVAL"}.get(release.get("publication"))
    if not wanted or remote.get("release_type") != wanted:
        found.append(f"公開の方法が予定と違います（ストア {remote.get('release_type') or '未設定'}、予定 {wanted or '未定'}）。")
    back = {value: key for key, value in standing.ISO3.items()}
    actual = {back.get(code, code) for code in reading["territories"]}
    excluded = set(release.get("region_excludes") or [])
    if release.get("region_scope") == WORLDWIDE:
        if actual & excluded:
            found.append("配信しないはずの国が入っています: " + "、".join(sorted(actual & excluded)))
        # Countries Apple sells in, as the store itself lists them, that this version neither has nor leaves out.
        if missing := sorted({back.get(code, code) for code in reading["not_sold"]} - excluded):
            found.append("配信する国が予定より少ないです: " + "、".join(missing[:20]) + (f" ほか{len(missing) - 20}か国" if len(missing) > 20 else ""))
    else:
        planned = set(release.get("regions") or [])
        if not planned or planned != actual:
            found.append("配信する国が予定と違います（足りない " + ("、".join(sorted(planned - actual)) or "なし")
                         + "、予定にない " + ("、".join(sorted(actual - planned)) or "なし") + "）。")
    found += price_differences(release, reading["prices"])
    if reading["extra_locales"]:
        found.append("掲載原稿にない言語がストアにあります: " + "、".join(reading["extra_locales"]))
    if reading["missing_locales"]:
        found.append("掲載原稿にある言語がストアにありません: " + "、".join(reading["missing_locales"]))
    if reading["unlike"]:
        found.append("掲載文が原稿と違います: " + "、".join(reading["unlike"]))
    if reading["unanswered"]:
        found.append(f"年齢制限に、未回答の質問が{len(reading['unanswered'])}件あります: " + "、".join(reading["unanswered"][:8]))
    declared = {item["key"]: item["value"] for item in intake.checklist(release, target)["fields"]}.get("rights")
    planned = {"owned": "DOES_NOT_USE_THIRD_PARTY_CONTENT", "na": "DOES_NOT_USE_THIRD_PARTY_CONTENT", "licensed": "USES_THIRD_PARTY_CONTENT"}.get(declared)
    if not reading["rights"] or planned and reading["rights"] != planned:
        found.append("コンテンツの権利の回答が、アプリの質問の答えと違うか、未回答です。")
    return found


def picture_differences(reading):
    return [*reading["pictures"], *(f"{locale} は原稿{reading['wanted'].get(locale, 0)}枚、ストア{count}枚" for locale, count in
                                    sorted(reading["placed"].items()) if count != reading["wanted"].get(locale, 0))]


def before_submit(db, profile, release, state):
    """The last look before an update goes to the review: every question still holds, and the store still has what the
    person agreed to. It only stops a submission; it never makes one possible."""
    rows = [row for row in questions(db, profile, release, state) if row["status"] in ("open", "problem", "later")]
    if rows:
        raise ValueError("答え直す質問があります: " + "、".join(row["question"]["title"] for row in rows[:8]) + "。「続きを進める」から答えてください。")
    try:
        reading = read_store(release, profile["targets"][release["platform"]], state.get("images") or [])
    except BROKE as exc:
        raise ValueError("提出の前にストアの値を読めませんでした。提出していません。" + words_of(exc)) from None
    if found := [*differences(release, profile["targets"][release["platform"]], reading, state), *picture_differences(reading)]:
        raise ValueError("ストアの値が予定と違うため、提出していません。" + " ".join(found))


def price_differences(release, schedule):
    price, today = release.get("price"), now()[:10]
    live = [row for row in schedule["prices"] if (not row["start"] or row["start"] <= today) and (not row["end"] or row["end"] > today)]
    if not price or not live:
        return ["価格を照らせません。アプリの質問で価格を決めてください。"]
    if any(row["start"] and row["start"] > today for row in schedule["prices"]):
        return ["これから変わる価格の予約があります。App Store Connect の「価格および配信状況」で、意図したものかを見てください。"]
    if price == "free":
        return [] if all(float(row["price"]) == 0 for row in live) else ["ストアでは有料になっています。予定は無料です。"]
    currency, amount = price.split(" ")
    same = [row for row in live if row["currency"] == currency]
    if same and all(float(row["price"]) == float(amount) for row in same):
        return []
    return [f"価格が予定と違います（ストア {'、'.join(sorted({row['currency'] + ' ' + row['price'] for row in same})) or currency + ' の価格なし'}、予定 {price}）。"]


# ---- the sheet

def applicable(question, known):
    """("ask" | "na", the reason). Only a fact that is known to be false leaves a question out."""
    fact = question.get("when")
    if fact and known[fact] is False:
        return "na", catalog()["facts"][fact]
    return "ask", ""


def options(question, known):
    rows = [{"value": "ok", "label": question.get("ok") or "はい、確かめた"}]
    if question.get("na") or question.get("when") and known[question["when"]] is None:
        rows.append({"value": "na", "label": question.get("na") or catalog()["facts"][question["when"]]})
    return rows + [PROBLEM]


def questions(db, profile, release, state, *, parts=None, known=None):
    """Every question with its present standing: answered, na, problem, open (asked now) or later (what it is about is not there yet)."""
    parts = parts or basis(profile, release, state)
    known = known or facts(profile, release)
    if release.get("update") and known["medical"] is None and store_summary(db, release).get("medical_plain"):
        known["medical"] = False
    target, rows = profile["targets"][release["platform"]], []
    settings = state.get("draft_settings") or {}
    # Without an API key the draft is made on App Store Connect's own screen and nothing here can read that it is there.
    drafted = bool(settings.get("listing_verified")) or not settings.get("api_ready")
    # With an API key the device test uses the build that TestFlight hands out, so it is asked once the store has that build.
    here = bool(parts["artifact"]) and (not settings.get("api_ready") or state.get("readbacks", {}).get("production_store", {}).get("build") == release["build"])
    for question in catalog()["questions"]:
        kind, reason = applicable(question, known)
        digest_now, answer = stamp(question, parts), saved(db, release, question["id"])
        fresh = answer if answer and answer["digest"] == digest_now else None
        there = {"before": True, "device": here, "draft": bool(parts["artifact"]) and drafted}[question["stage"]]
        there = there and all(parts[name] is not None for name in question["basis"])
        status = ("na" if kind == "na" else "later" if not there and not fresh else "open" if not fresh
                  else "problem" if fresh["value"] == "problem" else "answered")
        rows.append({"question": question, "status": status, "reason": reason, "stamp": digest_now, "answer": fresh, "previous": answer,
                     "options": options(question, known), "link": link_to(question, target)})
    return rows


def boxes(rows, records):
    """{checklist box: None when it is settled, or why it is not}. `records` holds the update checks by ID."""
    settled, book = {}, catalog()
    for row in rows:
        for box in row["question"].get("boxes", []):
            open_now = None if row["status"] in ("answered", "na") else row["question"]["title"]
            settled[box] = settled.get(box) or open_now
    for box, names in book["derived"].items():
        settled[box] = next((name for name in names if records.get(name, {}).get("state") not in updating.RESOLVED), None)
    settled.update(dict.fromkeys(book["fixed_na"]))
    return settled


def checklist_problem(db, profile, release, state):
    """Why the pre-submission checklist cannot be recorded for an update yet, or None. One sentence for all 141 boxes is not
    evidence of any of them, so an update passes only through the answers given one by one."""
    rows = questions(db, profile, release, state)
    records = {row["id"]: row for item in state["checks"] if item["name"] == "update_readiness" for row in item["records"]}
    settled = boxes(rows, records)
    left = [box for box in catalog()["box_digests"] if box not in settled or settled[box]]
    left = [box for box in left if box not in catalog()["advice"]]
    return ("提出前チェックリストは、まとめて合格にできません。「続きを進める」の質問に1つずつ答えてください"
            f"（残り{len(left)}項目: {'、'.join(left[:12])}{' ほか' if len(left) > 12 else ''}）。") if left else None


def answer_rows(db, release):
    """(title, answer) of every question the person answered for this version, for the summary that is approved."""
    titles = {question["id"]: question for question in catalog()["questions"]}
    found = []
    for identifier, question in titles.items():
        if answer := saved(db, release, identifier):
            label = next((item["label"] for item in options(question, dict.fromkeys(catalog()["facts"]))
                          if item["value"] == answer["value"]), answer["value"])
            found.append((question["title"], label + (f"（{answer['note']}）" if answer.get("note") else "")))
    return found


def shown(row, evidence=()):
    question, previous = row["question"], row["previous"]
    labels = {item["value"]: item["label"] for item in row["options"]}
    note_for = [item for item in ("ok", "na") if item in labels and question.get("note_on_" + item) or
                item == "na" and item in labels and question.get("na_note")]
    return {"id": question["id"], "kind": "choice", "title": question["title"], "ask": question["ask"], "how": question.get("how", ""),
            "link": row["link"], "evidence": list(evidence), "options": row["options"],
            "points": [{"id": key, "label": label} for key, label in question.get("points", [])],
            "note_for": note_for, "stamp": row["stamp"], "problem": row["status"] == "problem",
            "fix": question.get("fix", "") if row["status"] == "problem" else "",
            **({"previous": {"value": previous["value"], "label": labels.get(previous["value"], previous["value"]), "note": previous.get("note", ""),
                             "time": previous["time"]}} if previous and row["status"] == "open" else {})}


def simple(identifier, title, ask, digest_value, *, choices=None, how="", evidence=(), link="", value="", long=False, note_for=(), points=()):
    return {"id": identifier, "kind": "choice" if choices else "long_text" if long else "text", "title": title, "ask": ask, "how": how,
            "link": link, "evidence": list(evidence), "options": choices or [], "points": list(points), "note_for": list(note_for),
            "stamp": digest_value, "problem": False, "fix": "", **({"value": value} if value else {})}


def extra_questions(db, profile, release, state):
    """The questions that are not in the catalog: undecided answers about the app, audit findings, a rejection and the
    permission to write to the store."""
    target, rows = profile["targets"][release["platform"]], []
    step = (state["workflow"]["phases"]["production"] or [{}])[0]
    report = intake.checklist(release, target)
    opened = intake.open_questions(report)
    parent = saved(db, release, "carried") or {}
    if opened:
        before = parent.get("answers") or {}
        same = [item for item in opened if before.get(item["key"])]
        if same:
            rows.append(simple("intake-same", "前のバージョンと同じこと", ("前のビルド" if parent.get("rebuild") else "公開中のバージョン") + "で決めた下の答えは、このバージョンでも同じですか。",
                               fingerprint([report["revision"], before]),
                               choices=[{"value": "ok", "label": "全部同じ"}, {"value": "change", "label": "違うものがある（1つずつ答える）"}],
                               evidence=[f"{item['title']}: {choice_label(item, before[item['key']])}" for item in same]))
        if "data" in {item["key"] for item in opened}:
            opened = [item for item in opened if item["key"] != "data_types"]  # Asked only once the app is known to send something.
        individually = [item for item in opened if item not in same or (saved(db, release, "intake-same") or {}).get("value") == "change"]
        if (saved(db, release, "intake-same") or {}).get("value") == "change":
            rows = [row for row in rows if row["id"] != "intake-same"]
        rows += [about_app(item, report["revision"], before.get(item["key"], "")) for item in individually]
    checks = {item["name"]: item for item in state["checks"]}
    source = checks.get("source", {})
    if source.get("state") == "blocked" and source.get("audit_complete"):
        for item in source.get("findings", []):
            if "resolution" in item or item.get("accepted_risk") or item["severity"] not in ("critical", "high") or item["id"].startswith("MANUAL-"):
                continue
            mark = fingerprint([item["finding_key"], code_digest(profile["repo"])])
            previous = saved(db, release, "finding:" + item["finding_key"])
            if previous and previous["digest"] == mark and checks["artifact"]["state"] != "pass":
                continue
            rows.append(finding_question(db, profile, release, item, mark))
    receipt = state.get("readbacks", {}).get("production_store", {})
    built = saved(db, release, "built") or {}
    returned, unusable = step.get("code") == "review_feedback", step.get("code") == "apple_processing_failed"
    changed = receipt.get("build") == release["build"] and built.get("code") not in (None, code_digest(profile["repo"]))
    broken = receipt.get("build") == release["build"] and any((saved(db, release, name) or {}).get("value") == "problem"
                                                              for name in ("device_basic", "device_range", "overwrite_update"))
    if (returned or unusable or changed or broken) and receipt.get("build", release["build"]) == release["build"]:
        mark = fingerprint([release["id"], "rebuild", code_digest(profile["repo"]), receipt.get("state")])
        if (saved(db, release, "rebuild") or {}).get("digest") != mark:
            why = ("審査で差し戻されました。" if returned else "Appleがこのビルドを受け付けませんでした。" if unusable else
                   "ビルドを送ったあとに、アプリのソースが変わりました。" if changed else "実機で問題が見つかっています。")
            rows.append(simple("rebuild", "ビルドの作り直し", why + "アプリを直して、新しいビルドを作りますか。", mark,
                               how=f"作る場合は、先にアプリを直しておきます。ビルド番号は {next_number(release['build'])} に上げ、掲載原稿・画像と、中身が変わっていない答えは引き継ぎます。",
                               choices=[{"value": "new", "label": "直した。新しいビルドを作る"},
                                        *([] if unusable else [{"value": "keep", "label": "このビルドのまま進める（掲載や返信だけで直す）"}])]))
            if returned:
                return rows
    if returned:
        note = state.get("review_note") or {}
        mark = fingerprint([release["id"], state.get("readbacks", {}).get("production_store", {}).get("observed_at"), note.get("guideline")])
        if not note:
            rows.append(simple("reject-guideline", "差し戻し", "審査からのメッセージにある指摘の番号は何ですか。", mark,
                               how="例　2.1 や 5.1.1。メッセージの最初に「Guideline 2.1」のように書かれています。",
                               link=link_to({"link": "app"}, target)))
        else:
            rows.append(simple("reject-fixed", "差し戻しへの対応", "どこをどう直しましたか。", mark, long=True,
                               how="審査の人に伝わるように、直した画面と内容を書きます。アプリを直したときは、ビルド番号を上げて新しいビルドを作ります。",
                               evidence=[f"指摘 {note.get('guideline')}", *rejection_fixes(note)], link=link_to({"link": "app"}, target)))
    if checks.get("artifact", {}).get("state") == "pass" or release.get("artifact") is None:
        if (saved(db, release, SEND) or {}).get("value") != "ok":
            rows.append(simple(SEND, "ストアへ送る", f"{release['version']}（{release['build']}）のビルドと掲載の下書きを、App Store Connect へ送ってよいですか。",
                               fingerprint([release["id"]]), how="審査には出しません。公開もしません。審査への提出と公開は、あとで別に承認します。",
                               choices=[{"value": "ok", "label": "送ってよい"}, {"value": "no", "label": "まだ送らない"}]))
    return rows


def finding_question(db, profile, release, item, mark):
    """One finding of the source audit, in words a person can act on: what it is, how it is put right, and when it does not
    apply. The audit's own words stay underneath."""
    said = catalog()["findings"].get(item["id"])
    root = str(profile["repo"]).rstrip("/") + "/"
    words = item["title"].replace(root, "")
    place = item.get("file") or (match[0] if (match := re.match(r"[^\s:]+/[^:]+(?=:)", words)) else "")
    evidence = [*([f"場所: {place}"] if place else []), *([f"当てはまらないのは、{said['not_applicable']}"] if said else []),
                f"点検の原文: {item['id']} {words} {item.get('fix', '')}".strip()]
    row = simple("finding:" + item["finding_key"], "点検の指摘" + ("（重大）" if item["severity"] == "critical" else "（高）"),
                 (audit_text.NAMES.get(item["id"]) or words).rstrip("。") + "。どうしますか。", mark,
                 how=said["fix"] if said else item.get("fix", ""), evidence=evidence,
                 choices=[{"value": "fixed", "label": "アプリを直した（点検をやり直す）"},
                          {"value": "not_applicable", "label": "このアプリには当てはまらない（理由を書く）"},
                          *([{"value": "accepted_risk", "label": "直さずに、承知のうえで出す（理由を書く。本人確認が出ます）"}]
                            if item["severity"] == "high" else [])],
                 note_for=["not_applicable", "accepted_risk"])
    # The same finding was judged for an earlier version. It is shown, never taken over.
    before = db.execute("SELECT e.data, e.time FROM evidence e JOIN releases r ON r.id=e.release WHERE e.name=? AND e.release<>? AND e.state='reviewed' "
                        "AND json_extract(r.data,'$.app')=? ORDER BY e.time DESC LIMIT 1",
                        ("finding-" + item["finding_key"], release["id"], profile["id"])).fetchone()
    if before:
        decision = json.loads(before["data"]).get("decision") or {}
        label = next((option["label"].split("（")[0] for option in row["options"] if option["value"] == decision.get("outcome")), "問題があると判断")
        row["previous"] = {"value": decision.get("outcome", ""), "label": label, "note": decision.get("note", ""), "time": before["time"]}
    return row


CODES = {"data_types": intake.DATA_TYPE_LABELS, "regulated": intake.REGULATED}


def about_app(item, mark, value):
    """One question about what the app is. A list of codes is a set of boxes to tick, never words to type."""
    said = catalog()["about_app"].get(item["key"], {"ask": item["title"], "how": item.get("hint", "")})
    codes = CODES.get(item["key"])
    choices = [{"value": code, "label": label} for code, label in codes.items()] if codes else \
        [option for option in item["options"] if option["value"] != intake.PENDING] or None
    row = simple("intake:" + item["key"], "アプリについて", said["ask"], mark, choices=choices, how=said["how"], value=value,
                 long=item["key"] == "test_plan")
    return {**row, "kind": "many"} if codes else row


def choice_label(item, value):
    if item["key"] in CODES:
        return "、".join(CODES[item["key"]].get(code, code) for code in value.split(","))
    return next((option["label"] for option in item["options"] if option["value"] == value), value)


def rejection_fixes(note):
    names = set(note.get("patterns") or [])
    patterns = json.loads((DATA.parent / "rejection-patterns.json").read_text(encoding="utf-8"))["patterns"]
    return [f"よくある直し方: {item['title']} — {item['fix']}" for item in patterns if item["id"] in names]


def problems_of(db, profile, release, state, asked):
    """What stopped, with what the person does. A step whose questions are on the sheet is not repeated."""
    last = saved(db, release, "last-run") or {}
    found = [dict(row) for row in last.get("problems", [])]
    codes = {row["code"] for row in found}
    covered = {"source": any(row["id"].startswith("finding:") for row in asked)}
    about = {"account": "membership", "device": "device_", "declarations": ("privacy_labels", "declarations"),
             "intake_production": "intake", "review_feedback": "reject-", "approval": None, "complete": None}
    for step in state["workflow"]["phases"]["production"]:
        code = step["code"]
        if (code in codes or step.get("check_category") in ("decision", "additional_qa", "unverified_risk") or step["owner"] == "store"
                or step["category"] in ("runnable", "complete") or code in about and about[code] is None or covered.get(code)):
            continue
        questions_left = {"checklist", "update_readiness", "storefront", "upload_build", "store_build", "declarations", "device", "account",
                          "intake_production", "review_feedback"}
        if code in questions_left and (asked or not last):
            continue
        reason = autopilot.short(code, step.get("actionable_output") or step.get("output") or step["reason"])
        found.append({"code": code, "title": step["title"], "why": reason, "do": route(code)})
    for name in ("source", "metadata", "build_preflight"):
        check = next((item for item in state["checks"] if item["name"] == name), {})
        if check.get("state") == "blocked" and not covered.get(name):
            lines = [f"{row['severity']} {row['id']} {row['text']}" for row in audit_text.findings(check.get("message"))][:12]
            for row in found:
                if row["code"] == name and lines:
                    row["details"] = lines
    root = [row for row in found if row["code"] not in WAITING_STEPS]
    return root or found


def just_sent(db, release, action):
    """The person has approved it and the store has not been read since. The same approval is not offered a second time;
    after a reading, the approval itself says what became of the request."""
    row = next(iter(history(db, release, action)), None)
    read = (saved(db, release, "last-run") or {}).get("time") or ""
    return bool(row) and row["state"] in ("running", "unknown", "requested", "received") and row["time"] > read


def sheet(folder, db, identifier):
    tower = _tower()
    profile, release, parent = current(db, identifier)
    if release is None:
        return begin_sheet(folder, db, profile, parent)
    state, _ = tower.snapshot(db, profile, release)
    steps = state["workflow"]["phases"]["production"]
    head = {"app": profile["id"], "name": profile["name"], "release": release["id"], "version": release["version"], "build": release["build"]}
    first = steps[0]
    if first["code"] == "complete":
        return {**head, "phase": "done", "headline": "公開を確かめました。このバージョンの作業は終わりです。", "questions": [], "problems": [],
                "waiting": [], "approval": None, "later": 0, "answered": 0, "can_run": False}
    if already_out(release, state):
        problems = (saved(db, release, "last-run") or {}).get("problems") or []
        return {**head, "phase": "work", "headline": f"{release['version']} は、ストアではもう公開されています。「続きを進める」を押すと、公開を確かめてから次のバージョンに移ります。",
                "questions": [], "problems": [row for row in problems if row["code"] == "publication"], "waiting": [], "approval": None,
                "later": 0, "answered": 0, "can_run": True}
    waiting = [{"code": step["code"], "title": step["title"], "why": step["reason"], "do": route(step["code"])}
               for step in steps if step["owner"] == "store"]
    approval = None
    if first["code"] == "approval":
        action = first["command"][-1]
        approval = {"action": action, "title": "審査に提出する" if action == "submit" else "公開する", "release": release["id"]}
    if approval and approval["action"] == "submit" and (
            (saved(db, release, "last-run") or {}).get("problems")
            or any(row["status"] in ("open", "problem", "later") for row in questions(db, profile, release, state))):
        # An answer no longer holds, or the last reading of the store stopped: that comes before the approval.
        approval = None
    if approval and just_sent(db, release, approval["action"]):
        done = "審査に提出しました。" if approval["action"] == "submit" else "公開を頼みました。"
        return {**head, "phase": "waiting", "headline": done + "ストアの状態を確かめます。", "questions": [], "problems": [], "waiting": waiting,
                "approval": None, "later": 0, "answered": 0, "can_run": True}
    in_review = first["code"] == "review"
    rows = [] if in_review or approval and approval["action"] == "publish" else questions(db, profile, release, state)
    asked = [] if in_review or approval else extra_questions(db, profile, release, state)
    about_app = [item for item in asked if item["id"].startswith("intake")]
    if about_app or any(item["id"] == "rebuild" for item in asked):
        # What the app is decides which of the other questions apply, and a new build asks them again.
        asked = about_app or [item for item in asked if item["id"] == "rebuild"]
    elif not approval:
        asked += [shown(row, evidence_lines(db, profile, release, state, row["question"].get("evidence")))
                  for row in rows if row["status"] in ("open", "problem")]
    problems = [] if in_review or approval else problems_of(db, profile, release, state, asked)
    counts = {name: sum(row["status"] == name for row in rows) for name in ("answered", "na", "later", "open", "problem")}
    headline = ("審査の結果を待っています。" if in_review else
                f"{approval['title']}準備ができました。確認票を読んで承認してください。" if approval else
                f"答えていない質問が{len(asked)}件あります。" if asked else
                f"止まっている所が{len(problems)}件あります。" if problems else "「続きを進める」を押すと、次へ進みます。")
    return {**head, "phase": "waiting" if in_review else "approve" if approval else "work", "headline": headline, "questions": asked,
            "problems": problems, "waiting": waiting, "approval": approval, "later": counts["later"],
            "answered": counts["answered"], "not_applicable": counts["na"], "can_run": not approval,
            "ran_at": (saved(db, release, "last-run") or {}).get("time")}


# ---- answers

def keep(db, release, identifier, digest_value, value, **data):
    record(db, release, "solo:" + identifier, digest_value, value, {"message": "", "checked_by": "person", "checked_at": now(), **data})


def note_of(given, name="理由"):
    note = given.get("note") or ""
    if not isinstance(note, str):
        raise ValueError(f"{name}は文で書いてください。")
    note = note.strip()
    return updating.checked_note(note) if note else ""


def answer(folder, db, identifier, answers):
    """Save the person's answers. Each one names the sheet it was read on (`stamp`), so an answer about something that has
    changed since is refused and asked again."""
    tower = _tower()
    if not isinstance(answers, dict) or not answers:
        raise ValueError("答えをJSONオブジェクトで指定してください。")
    profile, release, parent = current(db, identifier)
    if release is None:
        return begin(folder, db, profile, parent, answers)
    shown_now = {item["id"]: item for item in sheet(folder, db, identifier)["questions"]}
    if unknown := sorted(answers.keys() - shown_now.keys()):
        raise ValueError("いまの画面にない質問です。開き直してください: " + "、".join(unknown))
    for name, given in answers.items():
        question = shown_now[name]
        if not isinstance(given, dict) or given.get("stamp") != question["stamp"]:
            raise ValueError(f"「{question['title']}」の中身が、画面を出したあとに変わりました。開き直して読み直してください。")
        value = given.get("value")
        if question["kind"] == "many":
            chosen = value.split(",") if isinstance(value, str) else []
            if not set(chosen) <= {item["value"] for item in question["options"]} or "none" in chosen and len(chosen) > 1:
                raise ValueError(f"「{question['title']}」の答えを選び直してください。")
        if question["kind"] == "choice" and value not in {item["value"] for item in question["options"]} or \
                not isinstance(value, str) or not value.strip():
            raise ValueError(f"「{question['title']}」の答えを選んでください。")
        if value in question["note_for"] and not note_of(given):
            raise ValueError(f"「{question['title']}」には理由を書いてください。")
        if question["points"] and value == "ok" and set(given.get("points") or []) != {item["id"] for item in question["points"]}:
            raise ValueError(f"「{question['title']}」は、挙がっている点を全部見てから答えてください。")
    titles = {item["key"]: item for item in intake.checklist(release, profile["targets"][release["platform"]])["fields"]}
    if (answers.get("rebuild") or {}).get("value") == "new":
        return rebuild(folder, db, profile, release)
    told, decisions = {}, []
    for name, given in answers.items():
        value, mark = given["value"].strip(), given["stamp"]
        if name.startswith("intake:"):
            told[name.removeprefix("intake:")] = value
        elif name == "intake-same":
            keep(db, release, name, mark, value)
            if value == "ok":
                before = (saved(db, release, "carried") or {}).get("answers", {})
                opened = {item["key"] for item in intake.open_questions(
                    intake.checklist(release, profile["targets"][release["platform"]]))}
                told.update({key: text for key, text in before.items() if key in opened and key in titles})
        elif name == "reject-guideline":
            tower.execute(folder, db, argparse.Namespace(command="record-rejection", id=release["id"], guideline=value, note="", fixed=None))
        elif name == "reject-fixed":
            tower.execute(folder, db, argparse.Namespace(command="record-rejection", id=release["id"], guideline=None, note="", fixed=value))
        else:
            if name.startswith("finding:") and value == "fixed":
                continue  # Only a new audit can say that it is fixed.
            decisions.append((name, mark, value, {"note": note_of(given), "points": sorted(given.get("points") or [])}))
    if told:
        report = intake.checklist(release, profile["targets"][release["platform"]])
        tower.execute(folder, db, argparse.Namespace(command="intake", id=release["id"], answers_json=json.dumps(told, ensure_ascii=False),
                                                     revision=report["revision"], reuse=None, reuse_from=None))
    for name, mark, value, data in decisions:
        keep(db, release, name, mark, value, **data)
    settle(folder, db, release["id"])
    return sheet(folder, db, release["id"])


# ---- records

def sentence(question, given, label):
    """What is written for a check: the question, the answer, and what the person added."""
    text = f"本人が質問に答えた。問い「{question['ask']}」答え「{label}」" + (f"補足「{given['note']}」" if given.get("note") else "")
    return text if len(text) <= 500 else text[:499] + "…"


def settle(folder, db, identifier, reading=None):
    """Write the records that the answers and the readings already support, through the commands that always write them.
    Returns what could not be written, in the person's words."""
    tower, left = _tower(), []
    profile, release, _ = current(db, identifier)
    target = profile["targets"][release["platform"]]
    console = f"{CONSOLE}/apps/{target.get('store_id')}/distribution"

    def call(command, **fields):
        return tower.execute(folder, db, argparse.Namespace(command=command, id=release["id"], **fields))

    def see():
        state, _ = tower.snapshot(db, profile, release)
        return state, {item["name"]: item for item in state["checks"]}

    state, checks = see()
    parts, known = basis(profile, release, state), facts(profile, release)
    if carry(db, profile, release, questions(db, profile, release, state, parts=parts, known=known)):
        state, checks = see()
    rows = {row["question"]["id"]: row for row in questions(db, profile, release, state, parts=parts, known=known)}
    records = {row["id"]: row for row in checks.get("update_readiness", {}).get("records", [])}

    def keep_update(item, outcome, note, **fields):
        before = records.get(item, {})
        # A record a person or an agent made for the same inputs stays, unless it says something else now.
        if before.get("state") == outcome and before.get("note") == note:
            return
        call("update-record", **{"item": item, "outcome": outcome, "note": note, "values_json": None, "source": None, "page": None,
                                 "point": None, **fields})

    for row in rows.values():
        question, given = row["question"], row["answer"]
        if row["status"] not in ("answered", "na", "problem"):
            # The thing the answer was about has changed: the record made from it goes back to "needs looking at".
            for item in question.get("update", []):
                if row["previous"] and records.get(item, {}).get("state") in updating.RESOLVED and records[item].get("checked_by") == "person":
                    keep_update(item, "needs_change", "答えたあとに内容が変わったため、もう一度答える。", checked_by="automatic", evidence="答えの照らし合わせ")
            continue
        for item in question.get("update", []):
            if records.get(item, {}).get("state") in updating.RESOLVED and records[item].get("checked_by") == "automatic" and row["status"] != "problem":
                continue
            if row["status"] == "na":
                outcome, note, by = "not_applicable", f"対象外。{row['reason']}", "automatic"
            else:
                label = next(option["label"] for option in row["options"] if option["value"] == given["value"])
                outcome = {"ok": "ok", "na": "not_applicable", "problem": "needs_change"}[given["value"]]
                note, by = sentence(question, given, label), "person"
            fields = {"checked_by": by, "evidence": "登録した申告と配信の設定" if by == "automatic" else "Launch Towerの質問への答え"}
            if item == "store.public_pages":
                pages = sorted(updating.registered_pages(release, target))
                fields.update(source=pages[0] if pages else None, page=pages[1:], point=given.get("points") if given else None)
            elif item.startswith("store."):
                fields["source"] = console
            try:
                keep_update(item, outcome, note, **fields)
            except ValueError as exc:
                left.append({"code": "update_readiness", "title": question["title"], "why": str(exc), "do": question.get("fix") or route("other")})

    def attest(check, outcome, note, by, evidence):
        if checks.get(check, {}).get("state") == ("pass" if outcome == "pass" else outcome):
            return
        call("attest", check=check, outcome=outcome, note=note, region=None, checked_by=by, evidence=evidence)

    for check in ("account", "device", "declarations"):
        about = [row for row in rows.values() if check in row["question"].get("attest", [])]
        if check != "account" and not parts["artifact"]:
            continue
        if any(row["status"] == "problem" for row in about):
            names = "、".join(row["question"]["title"] for row in about if row["status"] == "problem")
            attest(check, "blocked", f"本人が「問題がある、または分からない」と答えた: {names}", "person", "Launch Towerの質問への答え")
        elif all(row["status"] == "answered" for row in about):
            attest(check, "pass", " ".join(f"{row['question']['title']}: {next(o['label'] for o in row['options'] if o['value'] == row['answer']['value'])}。"
                                            for row in about)[:480], "person", "Launch Towerの質問への答え")
    left += settle_findings(call, db, profile, release, checks, parts)
    if reading:
        left += settle_store(call, db, profile, release, state, reading, console)
    write_readiness(profile["repo"], release, rows)
    state, checks = see()
    if checks.get("checklist", {}).get("state") != "pass" and parts["artifact"] and not checklist_problem(db, profile, release, state):
        asked = sum(row["status"] == "answered" for row in rows.values())
        attest("checklist", "pass", f"{len(catalog()['box_digests'])}項目を、本人の答え{asked}件と、機械で読んだ値から1項目ずつ確かめた。", "person", "Launch Towerの質問への答え")
    return left


def settle_findings(call, db, profile, release, checks, parts):
    source, left = checks.get("source", {}), []
    if checks.get("artifact", {}).get("state") != "pass" or not source.get("audit_complete"):
        return left
    for item in source.get("findings", []):
        given = saved(db, release, "finding:" + item["finding_key"])
        if "resolution" in item or item.get("accepted_risk") or not given or given["digest"] != fingerprint([item["finding_key"], parts["source"]]):
            continue
        fields = {"finding": item["finding_key"], "outcome": given["value"], "note": given["note"],
                  "evidence": f"{item.get('file') or 'ソースの点検'} の指摘を本人が読んで判断", "checked_by": "person"}
        try:
            if given["value"] == "accepted_risk":
                # The value only proves which finding this is. The owner's own authentication on this Mac decides.
                fields["owner_confirm"] = call("review-finding", owner_confirm=None, **fields)["risk"]["confirmation"]
            call("review-finding", **{"owner_confirm": None, **fields})
        except ValueError as exc:
            left.append({"code": "source", "title": item["title"], "why": str(exc), "do": route("source")})
    return left


def settle_store(call, db, profile, release, state, reading, console):
    """Records that come from the store's own values. Nothing is written as the same unless every value was read."""
    target, left = profile["targets"][release["platform"]], []
    automatic = {"checked_by": "automatic", "evidence": "App Store Connect APIの読み戻し", "page": None, "point": None}

    def update(item, outcome, note):
        call("update-record", item=item, outcome=outcome, note=note, values_json=None, source=console, **automatic)

    call("update-record", item="store.listing_text", outcome=None, note=None, values_json=json.dumps(reading["texts"], ensure_ascii=False),
         source=None, **automatic)
    images = state.get("images") or []
    wrong = picture_differences(reading)
    if not images or wrong or reading["missing_locales"] or not state["draft_settings"]["listing_verified"]:
        why = "、".join(wrong) or "画像の読み戻しが終わっていない"
        update("store.screenshots", "needs_change", why)
        left.append({"code": "store_images", "title": "掲載画像がストアと違う", "why": why, "do": route("store_images")})
    else:
        update("store.screenshots", "ok", f"枠ごとの画像と順番を読み戻した。全部で{len(images)}枚、どの言語も原稿と同じ枚数。")
    sizes = _tower().required_sizes(target, release, images)
    if images and not sizes.get("gaps") and not sizes.get("unverified"):
        update("store.screenshot_sizes", "ok", "画像の寸法を1枚ずつ測り、必須の機種の枠がそろっていることを照らした。")
    else:
        why = "".join([*sizes.get("gaps", []), *sizes.get("unverified", [])]) or "掲載画像がない"
        update("store.screenshot_sizes", "needs_change", why[:480])
        left.append({"code": "screenshots", "title": "必須の機種の画像が足りない", "why": why, "do": route("screenshots")})
    found = differences(release, target, reading, state)
    listing = next((row for item in _tower().snapshot(db, profile, release)[0]["checks"] if item["name"] == "update_readiness"
                    for row in item["records"] if row["id"] == "store.listing_text"), {})
    if listing.get("state") != "ok" and not reading["unlike"]:
        found.append("掲載文が原稿と違います: " + listing.get("note", "照らせません"))
    if found or wrong:
        for why in found:
            left.append({"code": "store_mismatch", "title": "ストアの値が予定と違う", "why": why, "do": route("store_mismatch")})
        call("attest", check="storefront", outcome="blocked", note=" ".join([*found, *wrong])[:480], region=None, checked_by="automatic",
             evidence="App Store Connect APIの読み戻し")
    else:
        call("attest", check="storefront", outcome="pass", region=None, checked_by="automatic", evidence="App Store Connect APIの読み戻し",
             note=f"ビルド{release['build']}、公開の方法、配信する{len(reading['territories'])}の国と地域、価格、掲載文、画像{len(images)}枚が予定と同じ。")
    return left


def keep_reading(db, release, target, reading):
    """The parts of a reading that the questions show. No listing text and no contact is kept."""
    groups = ",".join(target.get("categories") or [])
    remote = reading["remote"]
    keep(db, release, "store-reading", fingerprint([release["id"]]), "observed", checked_by="automatic",
         territories=[f"ストアに入っている国と地域は{len(reading['territories'])}です。"],
         build=[f"選ばれているビルド {remote.get('build')}、Appleの処理 {remote.get('build_state')}"],
         age_rating=["未回答の質問: " + "、".join(reading["unanswered"]) if reading["unanswered"] else "未回答の質問はありません。"],
         content_rights=[{"USES_THIRD_PARTY_CONTENT": "ストアの回答: 第三者のコンテンツを使う",
                          "DOES_NOT_USE_THIRD_PARTY_CONTENT": "ストアの回答: 第三者のコンテンツを使わない"}.get(reading["rights"], "ストアでは未回答です。")],
         medical_plain=bool(groups and "HEALTH" not in groups and "MEDICAL" not in groups and not reading["medical_often"]
                            and "medicalOrTreatmentInformation" not in reading["unanswered"]
                            and {item["key"]: item["value"] for item in intake.checklist(release, target)["fields"]}.get("regulated") == "none"))


def write_readiness(repo, release, rows):
    """The app's own record of manual checks, only when the app keeps one, and only from answers."""
    path = Path(repo) / READINESS
    if not path.is_file() and os.environ.get("APP_STORE_GUARD_REQUIRE_READINESS") != "1" or path.is_symlink():
        return
    values, notes = {}, {}
    for row in rows.values():
        for name in row["question"].get("readiness", []):
            if row["status"] == "na":
                values[name], notes[name] = "n/a", row["reason"]
            elif row["status"] == "answered":
                values[name] = "pass" if row["answer"]["value"] == "ok" else "n/a"
                if values[name] == "n/a":
                    notes[name] = row["question"].get("na") or row["reason"] or "対象外と本人が答えた"
            else:
                values[name] = "fail" if row["status"] == "problem" else "todo"
    try:
        before = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except ValueError:
        return  # A file nobody can read stays as it is: the audit stops on it and says so.
    build = f"{release['version']} ({release['build']})"
    if (before.get("checks"), before.get("build")) == (values, build) and before.get("checked_on") == now()[:10]:
        return
    path.write_text(json.dumps({**before, "build": build, "checked_on": now()[:10], "enforce": before.get("enforce", False),
                                "checks": values, "notes": notes}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# ---- going on

def go_on(folder, db, identifier, *, to_store=False, wait=None):
    """Run everything that can run, as often as it still moves something, and keep what stopped."""
    tower = _tower()
    profile, release, _ = current(db, identifier)
    if release is None:
        raise ValueError("先に、次のバージョンの質問に答えて登録してください。")
    state, _ = tower.snapshot(db, profile, release)
    if already_out(release, state):
        return confirm_out(folder, db, profile, release, to_store)
    target, problems, before = profile["targets"][release["platform"]], [], None
    for _ in range(PASSES):
        problems = settle(folder, db, release["id"])
        allowed = to_store and (saved(db, release, SEND) or {}).get("value") == "ok"
        everyone = [row["id"] for row in db.execute(
            "SELECT id FROM releases WHERE json_extract(data,'$.app')=? AND COALESCE(json_extract(data,'$.archived'),0)=0", (profile["id"],))]
        ran = tower.go(folder, db, argparse.Namespace(
            command="go", target=profile["id"], accept=None, answers_json=None, app_id=None, no_build=False, wait=wait, to_store=allowed,
            draft_only=allowed, only_release=release["id"], expected_release=everyone))["go"]
        if allowed:
            # While a device test is open, `go` works on that phase only. The upload and the store draft belong to the other one.
            ran["releases"].append({"progress": tower.execute(folder, db, argparse.Namespace(
                command="resume", id=release["id"], phase="production", prepare=True, run=True, store=True, build_missing=False,
                apply_drafts=True, upload_build=True, submit=False, device=None, device_id=None))["resume"].get("progress", [])})
        release = fetch(db, "releases", release["id"])
        state, _ = tower.snapshot(db, profile, release)
        problems += judged_build(folder, db, profile, release, state)
        artifact = next((item for item in state["checks"] if item["name"] == "artifact"), {})
        if artifact.get("state") == "pass" and (saved(db, release, "built") or {}).get("value") != artifact["sha256"]:
            keep(db, release, "built", fingerprint([release["id"], artifact["sha256"]]), artifact["sha256"], checked_by="automatic",
                 code=code_digest(profile["repo"]))
        if to_store:
            problems += look_at_store(folder, db, profile, release, state)
            release = fetch(db, "releases", release["id"])
            state, _ = tower.snapshot(db, profile, release)
        problems += stops(ran, release, state)
        if state["workflow"]["phases"]["production"][0]["code"] == "apple_processing":
            problems = [row for row in problems if row["code"] != "apple_draft"]  # It can only be saved once Apple is done.
        mark = fingerprint([[item["name"], item["state"]] for item in state["checks"]]
                           + [[step["code"], step["category"]] for step in state["workflow"]["phases"]["production"]])
        if mark == before or state["workflow"]["phases"]["production"][0]["code"] in ("approval", "complete", "review"):
            break
        before = mark
    unique = list({(row["code"], row["why"]): row for row in problems}.values())
    keep(db, release, "last-run", fingerprint([release["id"]]), "ran", checked_by="automatic", problems=unique)
    return sheet(folder, db, release["id"])


def judged_build(folder, db, profile, release, state):
    """A finding is judged against the signed file, so once the person has answered every open finding the build is made,
    although the audit itself still says "stopped"."""
    checks = {item["name"]: item for item in state["checks"]}
    source = checks.get("source", {})
    if source.get("state") != "blocked" or checks["artifact"]["state"] == "pass" or not source.get("audit_complete") or \
            checks.get("build_preflight", {}).get("state") == "blocked":
        return []
    code = code_digest(profile["repo"])
    for item in source.get("findings", []):
        if item["severity"] in ("critical", "high") and "resolution" not in item and not item["id"].startswith("MANUAL-"):
            given = saved(db, release, "finding:" + item["finding_key"])
            if not given or given["digest"] != fingerprint([item["finding_key"], code]):
                return []
    try:
        _tower().execute(folder, db, argparse.Namespace(command="build", id=release["id"], wait=None))
    except BROKE as exc:
        return [{"code": "artifact", "title": "ビルド", "why": words_of(exc), "do": route("artifact")}]
    return []


def words_of(exc):
    return str(exc) if isinstance(exc, ValueError) else "処理を終えられませんでした。通信とフォルダを確かめてください。"


def look_at_store(folder, db, profile, release, state):
    """Read the store once the draft is there, and record what it shows. A failed reading records nothing."""
    settings = state.get("draft_settings") or {}
    receipt = state.get("readbacks", {}).get("production_store", {})
    if not settings.get("api_ready") or receipt.get("state") not in ("PREPARE_FOR_SUBMISSION", "READY_FOR_REVIEW", "REJECTED", "METADATA_REJECTED",
                                                                    "DEVELOPER_REJECTED", "INVALID_BINARY") or receipt.get("build") != release["build"]:
        return []
    target = profile["targets"][release["platform"]]
    try:
        reading = read_store(release, target, state.get("images") or [])
        keep_reading(db, release, target, reading)
        return settle(folder, db, release["id"], reading)
    except BROKE as exc:
        return [{"code": "store_connection", "title": "ストアの値を読めない", "why": words_of(exc), "do": route("store_connection")}]


QUESTIONED = {"account", "device", "declarations", "checklist", "update_readiness", "storefront", "intake_production", "approval", "review",
              "review_feedback", "source", "upload_build", "store_build", "review_draft", "apple_draft", "publication", "store_readback",
              "conditions_draft", "apple_processing", "listing_strength", "connected_devices", "complete"}


def confirm_out(folder, db, profile, release, to_store):
    if not to_store:
        raise ValueError("公開を確かめるには、ストアを読みます。--to-store を付けてください。")
    try:
        seen = _tower().execute(folder, db, argparse.Namespace(command="verify-publication", id=release["id"]))
        why = "" if seen["state"] == "verified" else seen.get("message") or "まだ公開を確かめられない国があります。"
    except BROKE as exc:
        why = words_of(exc)
    keep(db, release, "last-run", fingerprint([release["id"]]), "ran", checked_by="automatic",
         problems=[{"code": "publication", "title": "公開の確認", "why": why, "do": route("publication")}] if why else [])
    return sheet(folder, db, release["id"] if why else profile["id"])


def stops(ran, release, state):
    """What `go` could not do, said for a person. What a question or the next run settles is left to the sheet."""
    rows, phases = [], state["workflow"]["phases"]
    # The steps of a test with several testers. Here the person's own answers about the device stand for them.
    testing = {step["code"] for step in phases.get("test", [])} - {step["code"] for step in phases["production"]}
    testing |= {"distribution", "test_approval", "participation", "availability", "installation"}
    for entry in ran.get("releases", []):
        for item in entry.get("progress", []):
            if item.get("outcome") in ("unconfirmed", "failed") and item.get("message"):
                code = {"submit": "approval", "store": "store_connection", "build": "artifact", "resume": "recheck",
                        "apple_results": "store_connection"}.get(item["check"], item["check"])
                rows.append({"code": code, "title": CHECK_LABELS.get(code, "途中で止まった作業"), "why": item["message"], "do": item.get("next") or route(code)})
            elif item.get("left_out"):
                rows += [{"code": "apple_draft", "title": row["title"], "why": "ストアの下書きに、まだ入っていません。", "do": row["how"]} for row in item["left_out"]]
    for item in [*ran.get("left", {}).get("agent", []), *ran.get("left", {}).get("person", [])]:
        if item.get("optional") or item["code"] in QUESTIONED | testing or release["id"] not in item.get("releases", [release["id"]]):
            continue
        rows.append({"code": item["code"], "title": item["title"], "why": item["why"], "do": route(item["code"])})
    return rows


# ---- the next version

def project_files(repo):
    return [path for path in source_version._files(Path(repo), {"pubspec.yaml", "Info.plist", "project.yml", *xcproj.PROJECT_FILES})]


PATTERNS = ((re.compile(r"(MARKETING_VERSION\s*[=:]\s*\"?)([^;\s\"]+)"), "version"), (re.compile(r"(CURRENT_PROJECT_VERSION\s*[=:]\s*\"?)([^;\s\"]+)"), "build"))
PUBSPEC = re.compile(r"(?m)^(version:\s*)([^\s+#]+)(?:\+([0-9]+))?")
PLIST = ((re.compile(r"(<key>CFBundleShortVersionString</key>\s*<string>)([^<$]+)"), "version"), (re.compile(r"(<key>CFBundleVersion</key>\s*<string>)([^<$]+)"), "build"))


def numbers(name, text):
    """{"version": set, "build": set} written in one project file."""
    found = {"version": set(), "build": set()}
    if name == "pubspec.yaml":
        if match := PUBSPEC.search(text):
            found["version"].add(match[2])
            if match[3]:
                found["build"].add(match[3])
        return found
    for pattern, kind in PLIST if name == "Info.plist" else PATTERNS:
        found[kind] |= {match[2] for match in pattern.finditer(text)}
    return found


def source_numbers(repo):
    total = {"version": set(), "build": set()}
    for path in project_files(repo):
        for kind, values in numbers(path.name, path.read_text(encoding="utf-8", errors="replace")).items():
            total[kind] |= values
    return total


def published_commits(repo, version, build, artifact=""):
    """Commits that can be the published one: a tag with the version's name, the last commit whose project files say
    this version and build, and what the branch held when the published file was made (for a project whose numbers are
    given to the build and stand in no file). The person picks; nothing is assumed."""
    def git(*argv):
        result = run([*GIT_READ, *argv], repo)
        return os.fsdecode(result.stdout) if not result.returncode else ""

    found = {}
    for tag in git("tag", "--list").split():
        if re.search(rf"(?<![0-9.]){re.escape(version)}(?![0-9.])", tag):
            found.setdefault(git("rev-parse", "--verify", tag + "^{commit}").strip(), f"タグ {tag}")
    names = [str(path.relative_to(repo)) for path in project_files(repo)]
    # `log` lists where the files changed, newest first: a commit holds its numbers until the next one in this list.
    newer = git("rev-parse", "HEAD").strip()
    changed = git("log", "--format=%H", "-n", "80", "--", *names).split() if names else []
    for index, commit in enumerate(changed):
        said = {"version": set(), "build": set()}
        for name in names:
            for kind, values in numbers(Path(name).name, git("show", f"{commit}:./{name}")).items():
                said[kind] |= values
        if said["version"] == {version} and (not said["build"] or build in said["build"]):
            last = newer if index == 0 else git("rev-parse", "--verify", changed[index - 1] + "^").strip()
            found.setdefault(last or commit, f"バージョン {version}（{build}）の最後のコミット")
            break
    if artifact and Path(artifact).exists():
        made = int(Path(artifact).stat().st_mtime)
        found.setdefault(git("rev-list", "-1", f"--before={made}", "HEAD").strip(), "公開したファイルを作った時の最新のコミット")
    return [{"value": commit, "label": f"{label} ・ {git('show', '-s', '--format=%cs %s', commit).strip()[:80]}"}
            for commit, label in found.items() if commit]


def next_number(value):
    parts = str(value).split(".")
    return ".".join([*parts[:-1], str(int(parts[-1]) + 1)]) if parts[-1].isdigit() else str(value)


# Release notes that name no feature. The person picks the ones that are true of this version, and can change them.
STARTERS = {"ja": ["・不具合を直しました。", "・動きを速くしました。", "・画面を見やすくしました。", "・文章を直しました。"],
            "en": ["• Fixed bugs.", "• Made the app faster.", "• Made screens easier to read.", "• Corrected some text."]}


def begin_sheet(folder, db, profile, parent):
    target, said = profile["targets"]["ios"], source_numbers(profile["repo"])
    version = next(iter(said["version"])) if len(said["version"]) == 1 else ""
    build = next(iter(said["build"])) if len(said["build"]) == 1 else ""
    newer = version and version_key(version) > version_key(parent["version"])
    commits = published_commits(profile["repo"], parent["version"], parent["build"], parent.get("artifact") or "")
    mark = fingerprint([parent["id"], sorted(said["version"]), sorted(said["build"]), commits])
    lands = parent.get("regions") or []
    terms = [f"価格: {'無料' if parent.get('price') == 'free' else parent.get('price') or '未定'}", f"公開の方法: {({'manual': '承認のあと自分で公開', 'automatic': '承認のあと自動で公開'}).get(parent.get('publication'), '未定')}",
             "配信する国: " + ("全世界" + (f"（除く {'、'.join(parent['region_excludes'])}）" if parent.get("region_excludes") else "")
                        if parent.get("region_scope") == WORLDWIDE else
                        f"{len(lands)}の国と地域" if len(lands) > 10 else "、".join(lands) or "未定")]
    questions = [
        simple("version", "次のバージョン", "次のバージョンの番号は何にしますか。", mark, value=version if newer else next_number(parent["version"]),
               how=f"公開中は {parent['version']} です。それより大きい番号にします。アプリの設定ファイルの番号が違うときは、ここで書き換えます（コミットはしません）。"),
        simple("build", "ビルド番号", "ビルド番号は何にしますか。", mark,
               value=build if build and version_key(build) > version_key(parent["build"]) else next_number(parent["build"]),
               how=f"公開中のバージョンは {parent['build']} です。それより大きい番号にします。"),
        simple("published_ref", "公開中のバージョンのコミット", f"公開中の {parent['version']}（{parent['build']}）を作ったコミットはどれですか。", mark,
               choices=[*commits, {"value": "unknown", "label": "分からない（権限と保存データの違いを、自分で1つずつ確かめる）"}],
               how="公開中のバージョンとの違いを機械で比べるために使います。"),
        simple("terms", "価格と配信", "価格・公開の方法・配信する国は、公開中のバージョンと同じにしますか。", mark, evidence=terms,
               choices=[{"value": "same", "label": "同じにする"}, {"value": "change", "label": "変える（次の画面で答える）"}]),
        simple("images", "掲載画像", "掲載画像は、公開中のバージョンのものをそのまま使いますか。", mark,
               evidence=[f"いまの画像: {parent.get('pack') or 'なし'}"],
               choices=[{"value": "same", "label": "そのまま使う"}, {"value": "change", "label": "撮り直す"}]),
        *({**simple("notes:" + locale, "このバージョンの最新情報", f"「最新情報」に載せる文を書いてください（{locale}）。", mark, long=True,
                    how="利用者に見える変化だけを書きます。下の文は、押すと入ります。今回に当てはまるものだけを選びます。"),
           "starters": STARTERS.get(locale.split("-")[0], [])} for locale in target["locales"])]
    return {"app": profile["id"], "name": profile["name"], "release": None, "version": parent["version"], "build": parent["build"], "phase": "begin",
            "headline": f"{profile['name']} の次のバージョンを始めます。公開中は {parent['version']} です。", "questions": questions, "problems": [], "waiting": [],
            "approval": None, "later": 0, "answered": 0, "can_run": False}


def earlier_answers(db, parent, target):
    """What was decided about the app for the published version, or for the last version before it that was asked. They are
    only offered: the person says whether each still holds."""
    older = [json.loads(row["data"]) for row in db.execute(
        "SELECT data FROM releases WHERE json_extract(data,'$.app')=? AND json_extract(data,'$.platform')='ios' "
        "AND json_extract(data,'$.track')='production'", (parent["app"],))]
    older = sorted((item for item in older if item["id"] != parent["id"]
                    and version_key(item["version"]) + version_key(item["build"]) < version_key(parent["version"]) + version_key(parent["build"])),
                   key=lambda item: version_key(item["version"]) + version_key(item["build"]), reverse=True)
    found = {}
    for release in (parent, *older):
        for item in intake.checklist(release, target)["fields"]:
            if item["value"] and item["value"] != intake.PENDING and (release is parent or item["key"] not in ("first", "price", "regions", "publication")):
                found.setdefault(item["key"], item["value"])
    return found


def begin(folder, db, profile, parent, answers):
    """Register the next version from the person's answers: the numbers in the project, a copy of the published version's
    listing with the new release notes, and what stays the same."""
    tower, page = _tower(), begin_sheet(folder, db, profile, parent)
    asked = {item["id"]: item for item in page["questions"]}
    if set(answers) != set(asked):
        raise ValueError("次のバージョンの質問に、全部答えてください: " + "、".join(asked[name]["title"] for name in asked if name not in answers))
    given = {}
    for name, item in answers.items():
        if not isinstance(item, dict) or item.get("stamp") != asked[name]["stamp"]:
            raise ValueError("アプリの番号かコミットが、画面を出したあとに変わりました。開き直してください。")
        value = item.get("value")
        if not isinstance(value, str) or not value.strip() or asked[name]["options"] and value not in {o["value"] for o in asked[name]["options"]}:
            raise ValueError(f"「{asked[name]['title']}」に答えてください。")
        given[name] = value.strip()
    version, build = given["version"], given["build"]
    if not re.fullmatch(r"[0-9]+(\.[0-9]+){0,2}", version) or not re.fullmatch(r"[0-9]+(\.[0-9]+){0,2}", build):
        raise ValueError("バージョンとビルドは、1.2.0 や 114 のような数字で書いてください。")
    if version_key(version) <= version_key(parent["version"]) or version_key(build) <= version_key(parent["build"]):
        raise ValueError(f"公開中の {parent['version']}（{parent['build']}）より大きい番号にしてください。")
    target = profile["targets"]["ios"]
    notes = {locale: given["notes:" + locale] for locale in target["locales"]}
    for locale, text in notes.items():
        privacy_text.refuse(text, f"{locale} の最新情報")
        if len(text) > 4000:
            raise ValueError(f"{locale} の最新情報は4000字以内にしてください。")
    if not parent.get("metadata") or not Path(parent["metadata"]).is_dir():
        raise ValueError("公開中のバージョンの掲載原稿フォルダが見つかりません。公開中のバージョンの設定で、いまの場所を選び直してください。")
    place = Path(folder) / "updates" / profile["id"] / f"{version}-{build}"
    if place.exists():
        raise ValueError(f"このバージョンのフォルダがもうあります: {place}。中身を確かめ、別のビルド番号で始めてください。")
    identifier = f"{profile['id']}/ios/{version}/{build}/production"
    before = earlier_answers(db, parent, target)
    if given["terms"] != "same":
        before = {key: value for key, value in before.items() if key not in ("price", "regions", "publication")}
    untouched = set_numbers(profile["repo"], version, build)
    try:
        listing = place / "listing"
        copy_folder(Path(parent["metadata"]), listing)
        for locale, text in notes.items():
            (listing / locale).mkdir(exist_ok=True)
            (listing / locale / "release_notes.txt").write_text(text + "\n", encoding="utf-8")
        pack = None
        if given["images"] == "same" and parent.get("pack") and Path(parent["pack"]).is_dir():
            pack = place / "images"
            copy_folder(Path(parent["pack"]), pack)
        tower.execute(folder, db, argparse.Namespace(
            command="update", platform="ios", app=profile["id"], version=version, build=build, published_version=parent["version"],
            published_ref=None if given["published_ref"] == "unknown" else given["published_ref"], from_release=parent["id"],
            reuse=["regions", "price", "publication"] if given["terms"] == "same" else [], metadata=listing, pack=pack,
            name=None, repo=None, bundle=None, method=None, store_id=None))
    except BaseException:
        if not db.execute("SELECT 1 FROM releases WHERE id=?", (identifier,)).fetchone():
            shutil.rmtree(place, ignore_errors=True)
            put_back(untouched)
        raise
    release = fetch(db, "releases", identifier)
    # Offered on the next sheet, not taken over: the person says whether they still hold.
    keep(db, release, "carried", fingerprint([release["id"]]), "offered", checked_by="automatic", answers=before, parent=parent["id"])
    return sheet(folder, db, release["id"])


def rebuild(folder, db, profile, release):
    """The same version with the next build number. The listing and the pictures are copied, the earlier build leaves the
    lists (it can be brought back), and its answers are offered again or kept only where nothing they were about changed."""
    tower, update, target = _tower(), release["update"], profile["targets"][release["platform"]]
    rows = [json.loads(row["data"]) for row in db.execute("SELECT data FROM releases WHERE json_extract(data,'$.app')=?", (profile["id"],))]
    parent = next((row for row in rows if row["platform"] == "ios" and row["track"] == "production" and row["version"] == update["published_version"]
                   and tower.confirmed_published(db, profile, row)), None)
    if not parent:
        raise ValueError("公開中のバージョンの記録を確かめられません。公開中のバージョンを開いて、公開の確認をやり直してください。")
    version = release["version"]
    build = next_number(max((row["build"] for row in rows if row["platform"] == "ios" and row["version"] == version), key=version_key))
    place = Path(folder) / "updates" / profile["id"] / f"{version}-{build}"
    if place.exists():
        raise ValueError(f"このバージョンのフォルダがもうあります: {place}。中身を確かめてください。")
    identifier, untouched = f"{profile['id']}/ios/{version}/{build}/production", set_numbers(profile["repo"], version, build)
    try:
        copies = {}
        for key, name in (("metadata", "listing"), ("pack", "images")):
            if release.get(key) and Path(release[key]).is_dir():
                copies[key] = place / name
                copy_folder(Path(release[key]), copies[key], leave=(".DS_Store",))
        tower.execute(folder, db, argparse.Namespace(
            command="update", platform="ios", app=profile["id"], version=version, build=build, published_version=update["published_version"],
            published_ref=update.get("published_ref"), from_release=parent["id"], reuse=[], metadata=copies.get("metadata"), pack=copies.get("pack"),
            name=None, repo=None, bundle=None, method=None, store_id=None))
    except BaseException:
        if not db.execute("SELECT 1 FROM releases WHERE id=?", (identifier,)).fetchone():
            shutil.rmtree(place, ignore_errors=True)
            put_back(untouched)
        raise
    made = fetch(db, "releases", identifier)
    before = {item["key"]: item["value"] for item in intake.checklist(release, target)["fields"] if item["value"] and item["value"] != intake.PENDING}
    keep(db, made, "carried", fingerprint([made["id"]]), "offered", checked_by="automatic", answers=before, parent=release["id"], rebuild=True)
    tower.execute(folder, db, argparse.Namespace(command="archive", id=release["id"], app=False, restore=False, delete=False, confirm_delete=None))
    return sheet(folder, db, made["id"])


def carry(db, profile, release, rows):
    """The answers of the build before this one that still hold: the question, the app, the listing and the settings that
    the answer was about are the same. Anything about the signed file or the source is asked again when that changed."""
    before = saved(db, release, "carried") or {}
    if not before.get("rebuild"):
        return False
    moved = False
    for row in rows:
        if row["status"] not in ("open", "later") or row["previous"]:
            continue
        old = saved(db, {"id": before["parent"]}, row["question"]["id"])
        if old and old["digest"] == row["stamp"] and old["value"] in ANSWERED:
            keep(db, release, row["question"]["id"], old["digest"], old["value"],
                 **{key: old[key] for key in ("note", "points", "checked_by", "checked_at") if key in old})
            moved = True
    return moved


def copy_folder(source, place, leave=("release_notes.txt", ".DS_Store")):
    """A copy without links, so nothing outside the folder is read and the published version's own files stay untouched."""
    for path in source.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"リンクの入ったフォルダは写せません: {path}")
    shutil.copytree(source, place, ignore=lambda _, names: {name for name in names if name in leave})


def set_numbers(repo, version, build):
    """Write the version and build into the project files. All of them, or none."""
    before, wanted = {}, {"version": version, "build": build}
    for path in project_files(repo):
        raw = path.read_bytes()
        text = raw.decode("utf-8", errors="surrogateescape")
        if path.name == "pubspec.yaml":
            changed = PUBSPEC.sub(lambda m: f"{m[1]}{version}+{build}", text, count=1)
        else:
            changed = text
            for pattern, kind in PLIST if path.name == "Info.plist" else PATTERNS:
                changed = pattern.sub(lambda m, kind=kind: m[0] if "$" in m[2] else m[1] + wanted[kind], changed)
        if changed != text:
            before[path] = raw
            path.write_bytes(changed.encode("utf-8", errors="surrogateescape"))
    after = source_numbers(repo)
    plain = {kind: {value for value in values if "$" not in value} for kind, values in after.items()}
    if plain["version"] - {version} or plain["build"] - {build} or not plain["version"]:
        put_back(before)
        raise ValueError(f"アプリの設定ファイルの番号を {version}（{build}）にそろえられません。Xcodeのターゲットの General で番号を直してから、もう一度始めてください。")
    return before


def put_back(files):
    for path, raw in files.items():
        path.write_bytes(raw)


# ---- the command

def command(folder, db, args):
    if args.answers_json is not None:
        try:
            answers = json.loads(args.answers_json)
        except ValueError:
            raise ValueError("答えをJSONオブジェクトで指定してください。") from None
        result = answer(folder, db, args.id, answers)
        if not args.run or result["release"] is None:
            return {"solo": result}
        args.id = result["release"]
    if args.run:
        return {"solo": go_on(folder, db, args.id, to_store=args.to_store, wait=args.wait)}
    return {"solo": sheet(folder, db, args.id)}
