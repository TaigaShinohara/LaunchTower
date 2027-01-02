"""Updating an app that is already published: what carries over, what to check, and what only the person can do."""
import functools
import hashlib
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

from approval import LISTING_FIELDS, public_listing
from builds import GIT_READ
from intake import identity, prefill
from screenshot_sizes import required_gaps
import privacy_text

CHECKS_FILE = Path(__file__).resolve().parents[1] / "data" / "update-checks.json"
OUTCOMES = ("ok", "needs_change", "not_applicable", "waiting_person")
RESOLVED = {"ok", "not_applicable"}
COMPARED = ("subtitle", "short_description", "description", "keywords", "promotional_text", "release_notes")
SKIPPED_DIRS = {"Pods", "build", "node_modules", ".dart_tool", ".gradle", ".toolchains", ".fvm", ".symlinks", "DerivedData", "Carthage", "vendor"}
SCHEMA = re.compile(r"schemaVersion\b[^\n0-9]{0,20}?([0-9]+)")
SCHEMA_SUFFIXES = {".dart", ".swift", ".kt", ".java", ".ts", ".js", ".m", ".mm"}


def catalog():
    return json.loads(CHECKS_FILE.read_text(encoding="utf-8"))


def checks_for(platform):
    return [item for item in catalog()["checks"] if platform in item["platforms"]]


def settings(value):
    """The `update` record of a release file."""
    if not isinstance(value, dict) or value.keys() - {"published_version", "published_ref"}:
        raise ValueError("update には published_version と published_ref を指定してください。")
    version, ref = value.get("published_version"), value.get("published_ref")
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+){0,3}", version):
        raise ValueError("公開中の版は 1.0 のような数字とドットで指定してください。")
    if ref is not None and (not isinstance(ref, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,127}", ref)):
        raise ValueError("公開版のコミット・タグの名前を確認してください。")
    return {"published_version": version, **({"published_ref": ref} if ref else {})}


def git(repo, *argv):
    result = subprocess.run([*GIT_READ, "-C", str(repo), *argv], capture_output=True, timeout=60, check=False)
    if result.returncode:
        raise ValueError(UNREADABLE)
    return result.stdout.decode("utf-8", errors="replace")


UNREADABLE = "公開版との差分を読めません。リポジトリとコミット・タグの指定を確認してください。"
BLOB_HEADER = re.compile(rb"[0-9a-f]{40,64} blob ([0-9]+)")


def blobs(repo, names):
    """The text of many `<commit>:<path>` objects, read by one `git cat-file --batch` instead of one `git show` per file.
    Any object that is missing or not a file fails the whole reading, as `git show` would."""
    names = list(names)
    if not names:
        return {}
    if any("\n" in name or "\r" in name for name in names):  # one name per line cannot carry a line break
        return {name: git(repo, "show", name) for name in names}
    result = subprocess.run(["git", "-C", str(repo), "cat-file", "--batch"], input="".join(name + "\n" for name in names).encode(),
                            capture_output=True, timeout=60, check=False)
    if result.returncode:
        raise ValueError(UNREADABLE)
    output, position, found = result.stdout, 0, {}
    for name in names:
        end = output.find(b"\n", position)
        header = BLOB_HEADER.fullmatch(output[position:end]) if end >= 0 else None
        if header is None:
            raise ValueError(UNREADABLE)
        size, position = int(header.group(1)), end + 1
        if len(output) < position + size + 1:
            raise ValueError(UNREADABLE)
        found[name] = output[position:position + size].decode("utf-8", errors="replace")
        position += size + 1
    return found


def relevant(path):
    parts = Path(path).parts
    if SKIPPED_DIRS & set(parts) or any(part.lower() in ("test", "tests", "androidtest", "debug", "profile") for part in parts[:-1]):
        return None
    name, suffix = parts[-1], Path(path).suffix
    if suffix in (".plist", ".pbxproj", ".xcproj", ".entitlements") or name == "AndroidManifest.xml" or suffix in SCHEMA_SUFFIXES:
        return suffix or name
    return "model" if ".xcdatamodel" in path and name == "contents" else None


def isar_fields(text):
    """Read declarations, not formatting, comments, constructors or generated query helpers."""
    text = re.sub(r"//[^\n]*|/\*[\s\S]*?\*/", "", text)
    for model in re.finditer(r"""(?:Collection|Embedded)Schema\(\s*name:\s*r?['"](\w+)['"][^{]*properties:\s*\{([^}]*)""", text):
        yield "Isar " + model[1]
        for name, kind in re.findall(r"""PropertySchema\([^)]*?\bname:\s*r?['"](\w+)['"][^)]*?type:\s*IsarType\.(\w+)""", model[2]):
            yield f"Isar {model[1]}.{name}: {kind}"
    for model in re.finditer(r"@(?:[Cc]ollection|[Ee]mbedded)\b(?:\s*\([^)]*\))?\s+class\s+(\w+)[^{]*\{", text):
        yield "Isar " + model[1]
        body = text[model.end():]
        # Keep top-level declarations and avoid fields inside method bodies.
        body = re.split(r"(?m)^}", body, 1)[0]
        body = re.sub(r"\{[^{}]*\}", ";", body)
        for declaration in body.split(";"):
            if re.search(r"@ignore\b|\bstatic\b|=>", declaration):
                continue
            named = re.search(r"""@Name\(['"](\w+)['"]\)""", declaration)
            declaration = re.sub(r"@\w+(?:\([^)]*\))?", "", declaration).strip()
            field = re.fullmatch(r"(?:(?:late|final)\s+)*(\w+(?:<[\w?, ]+>)?\??)\s+(\w+)\s*(?:=[\s\S]*)?", declaration)
            if field and field[1] not in ("var", "final", "return") and not field[2].startswith("_"):
                yield f"Isar {model[1]}.{named[1] if named else field[2]}: {field[1]}"


def facts(files):
    """What an installed user or the store can notice, from {path: text}."""
    found = {"purpose_strings": set(), "entitlements": set(), "android_permissions": set(), "schema": set(), "unsupported": set()}
    for path, text in files.items():
        suffix = Path(path).suffix
        if suffix in (".plist", ".pbxproj", ".xcproj"):
            found["purpose_strings"].update(re.findall(r"\b(?:INFOPLIST_KEY_)?(NS[A-Za-z]+UsageDescription)\b", text))
        elif suffix == ".entitlements":
            found["entitlements"].update(re.findall(r"<key>([^<]+)</key>", text))
        elif Path(path).name == "AndroidManifest.xml":
            found["android_permissions"].update(re.findall(
                r"<uses-permission(?:-sdk-23)?\s[^>]*?android:name=\"([^\"]+)\"(?![^>]*tools:node=\"remove\")", text))
        elif suffix in SCHEMA_SUFFIXES:
            if suffix == ".dart" and ("@collection" in text.lower() or "@embedded" in text.lower() or "Schema(" in text):
                fields = set(isar_fields(text))
                found["schema"].update(fields)
                if not fields and re.search(r"(?m)^\s*@(?:collection|embedded)\b|=\s*(?:Collection|Embedded)Schema\(", text, re.I):
                    found["unsupported"].add("Isar")
            for system, marker in (("Room", "androidx.room"), ("Drift", "package:drift/"), ("SwiftData", "import SwiftData")):
                if marker in text:
                    found["unsupported"].add(system)
            found["schema"].update(f"{path}: schemaVersion {number}" for number in SCHEMA.findall(text))
        else:
            found["schema"].add(f"{path}: {hashlib.sha256(text.encode()).hexdigest()[:12]}")
    return found


@functools.lru_cache(maxsize=16)
def commit_facts(repo, commit, prefix):
    """The facts of one commit. A commit never changes, so it is read once for each process."""
    paths = list(filter(relevant, filter(None, git(repo, "ls-tree", "-r", "-z", "--name-only", commit).split("\0"))))
    texts = blobs(repo, [f"{commit}:{prefix}{path}" for path in paths])
    return facts({path: texts[f"{commit}:{prefix}{path}"] for path in paths})


def source_diff(repo, platform, ref):
    """Compare the published commit with the working tree. Read-only and offline."""
    commit = git(repo, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").strip()
    top, prefix = (git(repo, "rev-parse", "--show-toplevel", "--show-prefix").split("\n") + [""])[:2]
    top, after = Path(top), {}
    new = filter(None, git(repo, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0"))
    for path in filter(relevant, new):
        file = top / prefix / path
        if file.is_file() and not file.is_symlink() and file.stat().st_size <= 4 * 1024 * 1024:
            after[path] = file.read_text(encoding="utf-8", errors="replace")
    then, now = commit_facts(str(repo), commit, prefix), facts(after)
    names = ("android_permissions",) if platform == "android" else ("purpose_strings", "entitlements")
    return {
        "published_ref": ref, "commit": commit[:12],
        "removed": {key: sorted(then[key] - now[key]) for key in names if then[key] - now[key]},
        "added": {key: sorted(now[key] - then[key]) for key in names if now[key] - then[key]},
        "unsupported": sorted(then["unsupported"] | now["unsupported"]),
        "schema_before": sorted(then["schema"] - now["schema"]), "schema_after": sorted(now["schema"] - then["schema"]),
    }


def diff_summary(rows):
    return "、".join(value for values in rows.values() for value in values)


def basis_digest(release, target, item, basis):
    dependency = basis.get(item.get("depends"))
    if item["id"] == "store.public_pages":
        dependency = [dependency, sorted(registered_pages(release, target))]
    value = [identity(target), release["id"], release["update"], item["id"], dependency]
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def saved(db, release, item, digest):
    row = db.execute("SELECT state,data,digest FROM evidence WHERE release=? AND name=? ORDER BY digest=? DESC, rowid DESC LIMIT 1",
                     (release["id"], "update:" + item["id"], digest)).fetchone()
    if not row:
        return "open", "", {}
    data = json.loads(row["data"])
    details = {"checked_by": data.get("checked_by", "unknown"),
               **{key: data[key] for key in ("evidence", "checked_at", "source", "pages", "points") if key in data}}
    if row["digest"] != digest:
        return "stale", "記録者不明の旧記録です。" if details["checked_by"] == "unknown" else "", {
            "previous": details, "checked_by": details["checked_by"]}
    if row["state"] in RESOLVED and "checked_by" not in data:
        return "stale", "記録者不明の旧記録です。根拠を確認し直してください。", details
    return row["state"], data["message"], details


def evaluate(db, repo, target, release, basis, images=()):
    platform = release["platform"]
    ref = release["update"].get("published_ref")
    diff, diff_error = None, ""
    if ref:
        try:
            diff = source_diff(Path(repo), platform, ref)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            diff_error = str(exc) if type(exc) is ValueError else "公開版との差分を読めません。"
    rows = []
    for item in checks_for(platform):
        state, note, details = saved(db, release, item, basis_digest(release, target, item, basis))
        auto = item.get("auto")
        if auto == "permission_diff" and state in ("open", "stale"):
            if diff is None:
                note = note or diff_error or "公開版のコミット・タグが未指定のため、差分は未照合です。"
            elif not diff["removed"] and not diff["added"]:
                details = {"checked_by": "automatic", "evidence": diff["commit"]}
                state, note = "ok", f"{diff['published_ref']}（{diff['commit']}）から権限・説明文・entitlementの増減はありません。"
            else:
                state = "needs_change"
                note = "".join(f"{label}: {diff_summary(diff[key])}。" for key, label in (("removed", "消えた項目"), ("added", "増えた項目"))
                               if diff[key])
        elif auto == "schema_diff" and diff and state not in RESOLVED and (diff["schema_before"] or diff["schema_after"]):
            note = note or ("保存形式の変更を検出しました。変更前: " + ("、".join(diff["schema_before"]) or "なし")
                            + "／変更後: " + ("、".join(diff["schema_after"]) or "なし"))
        if auto == "schema_diff" and diff and diff.get("unsupported") and state not in RESOLVED:
            note += " " + "、".join(diff["unsupported"]) + " は保存形式を完全には自動で比べられません。移行処理を確認してください。"
        # The required sizes are judged from each image's pixel size, in one place (screenshot_sizes.required_gaps).
        if item["id"] == "store.screenshot_sizes" and images:
            required = required_gaps(images, default_locale=target["locales"][0],
                                     supported_devices=prefill(release, target)[0].get("supported_devices"),
                                     platform=platform)
            if required["gaps"]:
                state, note = "needs_change", "".join(required["gaps"])
        rows.append({**{key: item[key] for key in ("id", "who", "title", "how")},
                     **({"person": item["person"]} if item.get("person") else {}),
                     **({"source_url": item["source_url"]} if item.get("source_url") else {}),
                     "state": state, "note": note, **details})
    return rows, diff


def readiness(db, repo, target, release, basis, images=(), *, evaluation=None):
    rows, _ = evaluation or evaluate(db, repo, target, release, basis, images)
    remaining = [row for row in rows if row["state"] not in RESOLVED]
    evidence = rows
    if not remaining:
        return {"name": "update_readiness", "records": evidence, "state": "pass", "message": f"更新固有の点検{len(rows)}件を確認しました。"}
    blocked = any(row["state"] == "needs_change" for row in remaining)
    return {"name": "update_readiness", "records": evidence, "state": "blocked" if blocked else "pending",
            "message": f"更新固有の点検が{len(remaining)}件残っています。`update-status {release['id']}` で一覧と本人への依頼を確認してください。"}


def report(db, repo, target, release, basis, images=(), open_titles=(), audits=(), *, evaluation=None):
    rows, diff = evaluation or evaluate(db, repo, target, release, basis, images)
    remaining = [row for row in rows if row["state"] not in RESOLVED]
    requests = [f"{row['title']}：{row['person']}" for row in remaining if row.get("person")]
    if open_titles:
        requests.insert(0, "開始時の確認：" + "、".join(open_titles))
    return {
        "id": release["id"], "published_version": release["update"]["published_version"],
        "version": release["version"], "ready": not remaining,
        "remaining": {who: [row for row in remaining if row["who"] == who] for who in ("browser", "source", "device", "person")},
        "done": [row for row in rows if row["state"] in RESOLVED],
        # Everything that needs the person, to be asked once at the start instead of stopping step by step.
        "person_requests": requests + catalog()["always_person"],
        "source_diff": diff, "audits": list(audits),
        "next": ("browser の項目を1回の画面巡回でまとめて読み、source を確認し、person_requests を本人へ一度で依頼します。"
                 "結果は `update-record <ID> <項目> --outcome ... --note ...` で記録します。"
                 if remaining else "更新固有の点検は完了です。`resume <ID>` で続けます。"),
    }


def normalized(text):
    return "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").strip().split("\n"))


def compare_listing(metadata, locales, platform, values):
    """Compare what the store screen shows with the local listing. The screen's text is not kept."""
    local = public_listing(metadata, locales, platform)
    if metadata and not Path(metadata).is_dir():
        raise ValueError(f"掲載原稿のフォルダが見つかりません: {metadata}。フォルダを元の場所へ戻すか、"
                         "いまの場所を版の設定に書いて登録し直してから照合してください。")
    if not local:
        raise ValueError("掲載原稿のフォルダを案件に登録してから照合してください。")
    if not isinstance(values, dict) or not values or values.keys() - set(locales):
        raise ValueError(f"掲載言語（{', '.join(locales)}）ごとに画面の文を指定してください。")
    differences = []
    for locale in locales:
        expected = {field: text for field, text in local.get(locale, {}).items() if field in COMPARED}
        shown = values.get(locale, {})
        if not isinstance(shown, dict) or shown.keys() - set(COMPARED) or any(not isinstance(v, str) for v in shown.values()):
            raise ValueError(f"照合できる項目は {', '.join(COMPARED)} です。")
        for field, text in expected.items():
            if field not in shown:
                differences.append(f"{locale} {LISTING_FIELDS[field]}（画面の文が未入力）")
            elif normalized(shown[field]) != normalized(text):
                differences.append(f"{locale} {LISTING_FIELDS[field]}（原稿と不一致）")
        differences.extend(f"{locale} {LISTING_FIELDS[field]}（画面にあるが原稿にない）"
                           for field, text in shown.items() if field not in expected and text.strip())
    if differences:
        return "needs_change", "、".join(differences)
    return "ok", "画面の掲載文は原稿と一致しました。"


def registered_pages(release, target):
    listing = public_listing(release.get("metadata"), target["locales"], release["platform"])
    return {row[key] for row in listing.values() for key in ("support_url", "privacy_url") if row.get(key)}


def page_evidence(release, target, args, outcome):
    pages = list(dict.fromkeys(([args.source] if args.source else []) + (getattr(args, "page", None) or [])))
    registered = registered_pages(release, target)
    for page in pages:
        url = urlsplit(page)
        if (page not in registered or url.scheme != "https" or not url.hostname or url.username is not None
                or "?" in page or "#" in page or "\\" in page or "%" in page or re.search(r"[\s\x00-\x1f]", page)
                or privacy_text.kinds(url.path)):
            raise ValueError("登録済みのサポートまたはプライバシーポリシーのHTTPS URLを指定してください。認証情報・問い合わせ文字列は使えません。")
    points = sorted(set(getattr(args, "point", []) or []))
    if outcome == "ok":
        listing = public_listing(release.get("metadata"), target["locales"], release["platform"])
        if (set(pages) != registered or not pages or
                any(not listing.get(lang, {}).get(key) for lang in target["locales"] for key in ("support_url", "privacy_url"))):
            raise ValueError("公開ページは、掲載原稿の全言語のサポートとプライバシーポリシーを登録し、読んだURLを --source と --page で指定してください。")
        if set(points) != {"date", "communication", "contact", "privacy"}:
            raise ValueError("日付・通信の説明・問い合わせ先・個人情報の有無を読み、--point で4点を記録してください。")
    return {"pages": pages, "points": points}


def proof(args, outcome, message, timestamp):
    by = getattr(args, "checked_by", None)
    if getattr(args, "values_json", None) is not None and getattr(args, "item", None) == "store.listing_text":
        return {"checked_by": "automatic", "checked_at": timestamp, "evidence": "画面の掲載文と原稿を比較"}
    reference = (getattr(args, "evidence", "") or "").strip()
    if by not in ("ai", "person", "automatic") or not reference:
        raise ValueError("確認者（--checked-by）と、照合した画面・資料・操作名（--evidence）が必要です。")
    if outcome in ("ok", "pass", "not_applicable"):
        if re.search(r"見ていな|見ずに|読んでいな|未確認|未検証|確認せず|未実施|見てない|確認していな|未読|"
                     r"(?:HTTP\s*)?200(?:\s*OK)?(?:だけ|のみ)|not (?:checked|verified|seen)", message, re.I) or re.fullmatch(
                r"(?:HTTP\s*)?200(?:\s*OK)?|確認した|確認済み|合格|OK|pass", message.strip("。 "), re.I):
            raise ValueError("応答や結論だけでは確認できません。実際に照合した内容と結果を記録してください。")
    return {"checked_by": by, "checked_at": timestamp, "evidence": checked_note(reference)}


def save(db, target, release, basis, item_id, outcome, message, timestamp, source=None, *, details=None):
    item = next((row for row in checks_for(release["platform"]) if row["id"] == item_id), None)
    if item is None:
        raise ValueError("点検項目は " + "、".join(row["id"] for row in checks_for(release["platform"])) + " です。")
    data = {"message": message, **(details or {}), **({"source": source} if source else {})}
    with db:
        db.execute("INSERT OR REPLACE INTO evidence VALUES (?, ?, ?, ?, ?, ?)",
                   (release["id"], "update:" + item_id, basis_digest(release, target, item, basis), outcome,
                    json.dumps(data, ensure_ascii=False), timestamp))


def checked_note(note):
    note = (note or "").strip()
    if not note or len(note) > 500:
        raise ValueError("確認した内容を500字以内で --note に記録してください。")
    if privacy_text.kinds(note):
        raise ValueError("記録にはメールアドレス、電話番号、URL、認証情報を入れないでください。")
    return note
