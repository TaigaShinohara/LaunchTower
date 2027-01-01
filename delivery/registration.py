"""Reading an app's profile, writing its registration files, and keeping two apps from taking the same ID."""
import json
import re
from pathlib import Path

from assets import PLAY_COUNTS, SLOTS
from builds import digest
from intake import (
    APP_DECLARATIONS, CODE_LISTS, CONTROL_REFUSAL, code_list, declaration_questions, has_control, identity as intake_identity)
from lazy import LazyModule
from ledger import (
    absolute, encoded, fields_needed, fields_only, fingerprint, manifest_path, read_json, save_config, saved_setting, token)
from readings import link_filled_ids

build_settings = LazyModule("build_settings")
catalog = LazyModule("products")
contacts = LazyModule("contacts")
distribution = LazyModule("regions")
guide = LazyModule("start")
listing_copy = LazyModule("listing_copy")
pages = LazyModule("pages")
play_account = LazyModule("play_account")


def bundle_problem(*args, **kwargs):
    from idrules import bundle_problem as _fn
    return _fn(*args, **kwargs)


STORES = {"ios": ("App Store Connect", "https://appstoreconnect.apple.com/apps"),
          "macos": ("App Store Connect", "https://appstoreconnect.apple.com/apps"),
          "android": ("Play Console", "https://play.google.com/console")}


def valid_declaration(item, value):
    if item["key"] in CODE_LISTS:
        try:
            return isinstance(value, str) and code_list(item["key"], value) == value
        except ValueError:
            return False
    return value in {option["value"] for option in item["options"]} - {"pending"}


NOT_AN_OBJECT = "設定は、JSONのオブジェクト（{ から } まで）で書いてください。"


def profile_from(source, profile=None):
    if profile is None:
        profile = read_json(source)
    if not isinstance(profile, dict):
        raise ValueError(NOT_AN_OBJECT)
    fields_only(profile, "id name repo targets")
    fields_needed(profile, "id name repo targets", "アプリの設定")
    token(profile["id"])
    if not isinstance(profile["name"], str) or not profile["name"].strip():
        raise ValueError("アプリ名を入力してください。")
    profile["repo"] = absolute(source.parent, profile["repo"])
    if not profile["repo"] or not Path(profile["repo"]).is_dir():
        raise ValueError("リポジトリの場所を確認してください。")
    if not isinstance(profile["targets"], dict) or not profile["targets"] or profile["targets"].keys() - STORES.keys():
        raise ValueError("ストアの対象を登録してください。")
    for platform, target in profile["targets"].items():
        if isinstance(target, dict):
            fields_needed(target, "bundle build_method", f"アプリの設定の targets.{platform} ")
        fields_only(target, "bundle store_id provider auth_env team_id signer_sha256 build_method build_command preflight qa_command capture_command project workspace scheme archive export_options export_path gradle_task bundletool java_home required_entries slots locales placement_groups play_staging issuer_id transporter_key_id privacy_manifest_sources qa_required play_console_developer_id play_console_app_id default_language app_type price_type public_pages public_pages_status public_pages_connect tester_plan tester_count tester_emails contact_public contact_private contact_ready listing_copy listing_languages listing_tone distribution distribution_countries declarations sku categories copyright_holder base_territory products play_account")
        problem = bundle_problem(target["bundle"], [platform])
        if problem:
            raise ValueError(problem)
        if target["build_method"] not in {"flutter", "xcode", "gradle", "ci"}:
            raise ValueError("ビルド方式を確認してください。")
        for name in ("store_id", "provider", "auth_env", "team_id", "issuer_id", "transporter_key_id", "sku"):
            if target.get(name):
                token(target[name])
        for name, allowed in (("default_language", {"ja", "en-US", "other"}), ("app_type", {"app", "game"}),
                              ("price_type", {"free", "paid"})):
            if name in target and (target[name] not in allowed or name == "app_type" and platform != "android"):
                raise ValueError(f"{name} の値を確認してください。")
        if "play_account" in target and (target["play_account"] not in play_account.KIND_KEYS or platform != "android"):
            raise ValueError("play_account には personal・organization・none のどれかを、Androidの対象に指定してください。")
        if "base_territory" in target and not re.fullmatch(r"[A-Z]{3}", str(target["base_territory"])):
            raise ValueError("base_territory には JPN のような3文字の地域IDを指定してください。")
        if "products" in target:
            catalog.check(target["products"], [platform])
        if "declarations" in target:
            asked = declaration_questions()
            declared = target["declarations"]
            if (not isinstance(declared, dict) or declared.keys() - set(APP_DECLARATIONS)
                    or platform == "android" and "encryption" in declared
                    or any(not valid_declaration(asked[key], value) for key, value in declared.items())):
                raise ValueError("declarations の値を確認してください。")
        for name, allowed in (("public_pages", pages.PLACE_KEYS), ("public_pages_status", pages.STATUS_KEYS),
                              ("public_pages_connect", pages.CONNECT_KEYS)):
            if name in target and target[name] not in allowed:
                raise ValueError(f"{name} の値を確認してください。")
        for name, allowed in (("contact_public", contacts.POLICY_KEYS), ("contact_private", contacts.PRIVATE_KEYS),
                              ("contact_ready", contacts.READY_KEYS)):
            if name in target and target[name] not in allowed:
                raise ValueError(f"{name} の値を確認してください（メールアドレスは登録できません）。")
        for name, allowed in (("listing_copy", listing_copy.CHOICE_KEYS), ("listing_languages", listing_copy.LANGUAGE_KEYS),
                              ("listing_tone", listing_copy.TONE_KEYS)):
            if name in target and target[name] not in allowed:
                raise ValueError(f"{name} の値を確認してください。")
        if "distribution" in target and target["distribution"] not in distribution.CHOICE_KEYS:
            raise ValueError("distribution の値を確認してください。")
        countries = target.get("distribution_countries", [])
        if not isinstance(countries, list) or any(not isinstance(c, str) or not re.fullmatch(r"[A-Z]{2}", c) for c in countries):
            raise ValueError("distribution_countries には二文字の地域コードの配列を指定してください。")
        for name, allowed in (("tester_plan", {"self", "others", "pending"}), ("tester_emails", {"ready", "later", "pending"})):
            if name in target and target[name] not in allowed:
                raise ValueError(f"{name} の値を確認してください。")
        if "tester_count" in target and (not isinstance(target["tester_count"], str) or not re.fullmatch(r"[0-9]{1,3}|pending", target["tester_count"])):
            raise ValueError("tester_count は人数の数字で指定してください（メールアドレスは登録できません）。")
        console_ids = ("play_console_developer_id", "play_console_app_id")
        if any(key in target for key in console_ids) and (platform != "android" or any(
                not isinstance(target.get(key), str) or not re.fullmatch(r"[0-9]{1,24}", target[key]) for key in console_ids)):
            raise ValueError("Play Consoleの開発者IDとアプリIDを数字の文字列で両方登録してください。")
        for name in ("build_command", "preflight", "qa_command", "capture_command"):
            if name in target:
                argv = target[name]
                if not isinstance(argv, list) or not argv or any(not isinstance(arg, str) or not arg for arg in argv):
                    raise ValueError("実行するコマンドを引数の配列で指定してください。")
        categories = target.get("categories", [])
        if (not isinstance(categories, list) or len(categories) > 2 or len(set(categories)) != len(categories)
                or any(not isinstance(item, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{1,63}", item) for item in categories)):
            raise ValueError("カテゴリは PRODUCTIVITY のようなIDを、主・副の順に2つまで指定してください。")
        holder = target.get("copyright_holder", "")
        if not isinstance(holder, str) or len(holder) > 100:
            raise ValueError("著作権表示の権利者名は100文字以内で指定してください。")
        if has_control(holder):
            raise ValueError(f"著作権表示の権利者名に、{CONTROL_REFUSAL}")
        locales = target.get("locales", ["ja"])
        if not isinstance(locales, list) or not locales or len(set(locales)) != len(locales):
            raise ValueError("掲載言語を確認してください。")
        for locale in locales:
            token(locale)
        target["locales"] = locales
        slots = target.get("slots", {})
        limits = PLAY_COUNTS if platform == "android" else {slot: (1, 10) for slot in SLOTS[platform].values()}
        if (slots.keys() - limits.keys()
                or any(type(count) is not int or not limits[slot][0] <= count <= limits[slot][1]
                       for slot, count in slots.items())):
            raise ValueError("端末枠と画像の枚数を確認してください。")
        if "java_home" in target and (platform != "android" or not isinstance(target["java_home"], str)
                                     or not target["java_home"].strip()):
            raise ValueError("Androidのjava_homeにはJDKのホームフォルダを指定してください。")
        if "signer_sha256" in target and not isinstance(target["signer_sha256"], str):
            raise ValueError("アップロード証明書のSHA-256は文字列で指定してください。")
        for name in ("project", "workspace", "archive", "export_options", "export_path", "bundletool", "java_home"):
            if target.get(name):
                target[name] = absolute(profile["repo"], str(Path(target[name]).expanduser()) if name == "java_home" else target[name])
        for group in target.get("placement_groups", {}).values():
            token(group)
        if "play_staging" in target and type(target["play_staging"]) is not bool:
            raise ValueError("play_staging には true または false を指定してください。")
        if "qa_required" in target and type(target["qa_required"]) is not bool:
            raise ValueError("qa_required には true または false を指定してください。")
        mapping = target.get("privacy_manifest_sources", {})
        if not isinstance(mapping, dict) or (
            mapping and (platform != "ios" or any(not manifest_path(path) for path in (*mapping.keys(), *mapping.values()))
                         or len(set(mapping.values())) != len(mapping))
        ):
            raise ValueError("iOSのソースと同梱Privacy Manifestの相対パスを確認してください。")
        target["platform"] = platform
    return profile


def replace_profile(db, app, profile, updated):
    """プロファイルを差し替え、確認の対象が変わらない版には保存済みの確認を引き継ぐ。引き継いだ版のIDを返す。"""
    before = {platform: intake_identity(target) for platform, target in profile["targets"].items()}
    after = {platform: intake_identity(target) for platform, target in updated["targets"].items()}
    for platform, target in updated["targets"].items():
        if platform in profile["targets"]:
            link_filled_ids(profile["targets"][platform], target)
    save_config(db, "profiles", updated)
    carried = []
    for row in list(db.execute("SELECT data FROM releases")):
        release = json.loads(row["data"])
        platform = release["platform"]
        if release["app"] != app or before.get(platform) == after.get(platform):
            continue
        # Filling an ID that was unknown is not a different store target, so saved answers stay valid.
        if release.get("registration_identity", before[platform]) == before[platform]:
            release["registration_identity"] = after[platform]
            if release.get("intake", {}).get("identity") == before[platform]:
                release["intake"]["identity"] = after[platform]
            save_config(db, "releases", release)
            carried.append(release["id"])
    return carried


def app_purchases(db, release, target):
    """Whether the app sells anything, for a release that is not asked: the production release of the same version, else
    the newest production release of the app on that store, else products saved on the profile. None when unknown."""
    rows = [json.loads(row["data"]) for row in db.execute(
        "SELECT data FROM releases WHERE json_extract(data,'$.app')=? AND json_extract(data,'$.platform')=? "
        "AND json_extract(data,'$.track')='production' ORDER BY rowid DESC", (release["app"], release["platform"]))]
    for candidate in sorted(rows, key=lambda item: item.get("version") != release.get("version")):
        if type(candidate.get("purchases")) is bool:
            return candidate["purchases"]
    return True if target.get("products") else None


def another_app(existing, profile, *, strict=True):
    """Whether a saved profile under the same ID is another app. Strict (start): a different folder or a different
    Bundle ID on a shared platform. Not strict (register, which also edits a profile): both differ."""
    def folder_of(value):
        return Path(value["repo"]).expanduser().resolve() if isinstance(value.get("repo"), str) and value["repo"] else None
    other_folder = folder_of(existing) != folder_of(profile)
    shared = set(existing.get("targets", {})) & set(profile.get("targets", {}))
    other_bundle = any(existing["targets"][platform].get("bundle") != profile["targets"][platform].get("bundle")
                       for platform in shared) or not shared
    return (other_folder or other_bundle) if strict else (other_folder and other_bundle)


# 一緒に答える質問の組。先頭の質問を今回答えていないときだけ、組ごと保存済みの値を残す。
CARRY_GROUPS = (("tester_plan", "tester_count", "tester_emails"), ("listing_copy", "listing_languages", "listing_tone"),
                ("contact_public", "contact_private", "contact_ready"), ("distribution", "distribution_countries"),
                ("public_pages", "public_pages_status", "public_pages_connect"))
# 追加の前に必ず聞く質問から決まる項目。今回の回答に無いのは「無い」と答えたからなので、引き継がない。
NOT_CARRIED = ("platform", "ids_filled", "products", "base_territory")
# ビルドの方式ごとの設定。方式を変えた回答には、前の方式の設定を付けない。
BUILD_KEYS = ("build_command", "preflight", "project", "workspace", "scheme", "archive", "export_options", "export_path", "gradle_task")


# 追加の質問のキー → その答えが入る組の先頭。Launch Towerの既定を採用しただけの答えは、決めてあった値に勝たない。
DEFAULTED_GROUPS = {"distribution": "distribution", "pages_place": "public_pages"}


def carry_registered(saved, profile, defaulted=()):
    """The profile `start` built from its answers, with what was added to the same app after it was registered: store IDs,
    build settings, the account kind, and the answers and declarations given later. An answer given this time wins; only
    what these answers do not hold is taken from the saved profile. An answer that is only Launch Tower's own default
    (`defaulted`, the question keys) is not one given this time. Returns the profile and what was kept
    (`platform.key`). `register` itself replaces a profile as written: it is also how a profile is edited."""
    merged, kept = json.loads(json.dumps(profile)), []
    grouped = {key for group in CARRY_GROUPS for key in group}
    not_given = {DEFAULTED_GROUPS[key] for key in defaulted if key in DEFAULTED_GROUPS}
    for platform, target in merged["targets"].items():
        old = saved.get("targets", {}).get(platform)
        if not isinstance(old, dict) or old.get("bundle") != target.get("bundle"):
            continue
        if "sku" in defaulted and old.get("sku") and target.get("sku") != old["sku"]:
            # App Store Connect does not let a SKU change: the one proposed this time never replaces the registered one.
            target["sku"] = old["sku"]
            kept.append(f"{platform}.sku")
        if "play_account" in defaulted and old.get("play_account") in ("personal", "organization"):
            # The person's setting for every app is not an answer about this one.
            if target.get("play_account") != old["play_account"]:
                kept.append(f"{platform}.play_account")
            target["play_account"] = old["play_account"]
        for group in CARRY_GROUPS:
            if ((guide.is_open(group[0], target.get(group[0])) or group[0] in not_given)
                    and not guide.is_open(group[0], old.get(group[0]))):
                for key in group:
                    target.pop(key, None)
                    if key in old:
                        target[key] = old[key]
                        kept.append(f"{platform}.{key}")
        same_method = old.get("build_method") == target.get("build_method")
        for key, value in old.items():
            if (key in target or key in grouped or key in NOT_CARRIED or key == "declarations"
                    or key in BUILD_KEYS and not same_method):
                continue
            target[key] = value
            kept.append(f"{platform}.{key}")
        declared = {**old.get("declarations", {}), **target.get("declarations", {})}
        if declared.get("data") in ("local", "user_directed"):
            # 送らないと答えた今回の回答に、前の「送るデータの種類」を付けない。
            for key in ("data_types", "tracking"):
                if key not in target.get("declarations", {}):
                    declared.pop(key, None)
        kept += [f"{platform}.declarations.{key}" for key in declared if key not in target.get("declarations", {})]
        if declared:
            target["declarations"] = declared
    return merged, kept


def internal_id_taken(db, folder, app, profile):
    """Who already uses this internal ID, when it is not this app: a registered app, or the files another app's
    `start --finish` wrote and never registered (only a different folder counts there: the same folder is this
    draft, written again after an answer changed)."""
    row = db.execute("SELECT data FROM profiles WHERE id=?", (app,)).fetchone()
    if row and another_app(json.loads(row["data"]), profile):
        return "登録済みの別のアプリ（フォルダ、Bundle ID、対象ストアのどれかが違う）"
    written = folder / "starts" / app / "profile.json"
    if not row and written.exists():
        try:
            earlier = json.loads(written.read_text())
        except (OSError, ValueError):
            earlier = {}
        if not isinstance(earlier, dict) or Path(str(earlier.get("repo", ""))).expanduser().resolve() != Path(profile["repo"]).expanduser().resolve():
            return "未登録の別のアプリの登録用ファイル（別のフォルダ）"
    return None


def start_files(folder, draft):
    """Compare editable JSON against the answers. Never copy arbitrary edited values into the draft or the report."""
    app, profile, releases = guide.files(draft["answers"])
    target = folder / "starts" / app
    changes, files = [], {}
    for name, expected in {"profile.json": profile, **releases}.items():
        path = target / name
        if not path.exists() and not draft.get("written"):
            continue
        try:
            actual = read_json(path)
        except ValueError:
            changes.append(f"{name} がないか、JSONを読み取れません。")
            files[name] = digest(path, cached=False) if path.is_file() else None
            continue
        files[name] = actual
        if encoded(actual) != encoded(expected):
            fields = [key for key in expected if not isinstance(actual, dict)
                      or key not in actual or encoded(actual[key]) != encoded(expected[key])]
            if isinstance(actual, dict):
                for key in ("version", "build"):
                    if key in fields and re.fullmatch(r"[0-9.]{1,32}", str(actual.get(key))):
                        fields[fields.index(key)] = f"{key}（回答 {expected[key]}、ファイル {actual[key]}）"
                for key in ("platform", "track"):
                    choices = STORES if key == "platform" else ("internal", "closed", "production", "alpha", "beta")
                    if key in fields and isinstance(actual.get(key), str) and actual[key] in choices:
                        fields[fields.index(key)] = f"{key}（回答 {expected[key]}、ファイル {actual[key]}）"
                if actual.keys() - expected.keys():
                    fields.append("追加項目")
            changes.append(f"{name}（{'、'.join(fields)}）")
    # A changed answer alone isn't an external edit. Show the comparison before rewriting in either case.
    token = fingerprint(files)
    confirm = changes and (draft.get("written") or token != draft.get("written_token"))
    return files, {"file_changes": changes, **({"file_token": token} if confirm else {})}


def check_start_files(folder, draft, confirmation):
    files, review = start_files(folder, draft)
    if review.get("file_token") != confirmation:
        raise guide.FilesChanged("設定ファイルが変わりました。start で差分を再表示し、ファイルを確認後に "
                                 "--confirm-files <file_token> を付けてください。")
    return files


START_ARCHIVE = "start:archive"


def start_draft_row(key, draft):
    answers = draft.get("answers") or {}
    name, repo = (answers.get(field) if answers.get(field) != guide.PENDING else "" for field in ("name", "repo"))
    return {"id": key, "title": name or Path(repo or "").name or "名称未定", "repo": repo or ""}


def open_start_drafts(db):
    """The registrations that were begun and not finished, the one `start` resumes first. Read-only: `list` shows
    them so an app that was only half registered is not forgotten."""
    active = saved_setting(db, guide.DRAFT_ID) or {}
    rows = []
    if active.get("answers") and not active.get("registered"):
        rows.append({**start_draft_row("", active), "active": True, "draft_revision": fingerprint(active)})
    archive = (saved_setting(db, START_ARCHIVE) or {}).get("items", {})
    return rows + [{**start_draft_row(key, item), "active": False} for key, item in archive.items()]


def refuse_taken_id(db, folder, app, profile):
    if taken := internal_id_taken(db, folder, app, profile):
        raise ValueError(f"管理名「{app}」は、{taken}が使っています。上書きしないよう止めました。"
                         "`start --id <別の管理名>` で別の管理名を選んでから、もう一度実行してください（管理名はストアには出ません。go でも --id が使えます）。")


def save_targets(folder, db, app, profile, updated):
    """Check an edited profile the way `register` does, then save it. Returns it with the releases carried over."""
    check = folder / f".profile-{app}.json"
    check.write_text(json.dumps({**updated, "targets": {
        platform: {key: value for key, value in target.items() if key not in ("platform", "ids_filled")}
        for platform, target in updated["targets"].items()}}))
    try:
        updated = profile_from(check)
    finally:
        check.unlink(missing_ok=True)
    return updated, replace_profile(db, app, profile, updated)


def settings_by_hand(profile, values):
    """Build settings a person or an agent decided, checked. {platform: {key: value}}"""
    if not isinstance(values, dict) or not values or values.keys() - profile["targets"].keys():
        raise ValueError("プロファイルにある対象ストア（ios・android・macos）ごとに値を指定してください。")
    for platform, given in values.items():
        allowed = build_settings.BY_HAND["android" if platform == "android" else "apple"]
        if not isinstance(given, dict) or not given or given.keys() - set(allowed):
            raise ValueError(f"{platform}に指定できる項目は {', '.join(allowed)} です。IDや証明書は store-ids で登録します。")
        for key, value in given.items():
            if not isinstance(value, str) or not value.strip() or len(value) > 400:
                raise ValueError("値の形式を確認してください。")
            if has_control(value):
                raise ValueError(f"{key} に、{CONTROL_REFUSAL}")
            if key == "gradle_task" and not build_settings.TASK.match(value):
                raise ValueError("gradle_task は :app:bundleRelease のような、AABを作るタスクを指定してください。")
            if key in ("project", "workspace", "export_options") and not Path(absolute(profile["repo"], value)).exists():
                raise ValueError(f"{key} の場所が見つかりません。")
    return values


def find_registered(db, target):
    """The registered app a folder or an app ID names, or None. One folder can hold two apps: then the ID is needed."""
    profiles = [json.loads(row["data"]) for row in db.execute("SELECT data FROM profiles ORDER BY id")]
    if named := next((item for item in profiles if item["id"] == target), None):
        return named
    path = Path(target).expanduser().resolve()
    found = [item for item in profiles if Path(item["repo"]).expanduser().resolve() == path]
    if len(found) > 1:
        raise ValueError(f"このフォルダには登録済みのアプリが複数あります。フォルダの代わりにアプリIDを指定してください: {', '.join(item['id'] for item in found)}")
    return found[0] if found else None
