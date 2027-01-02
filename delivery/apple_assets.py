"""Populate and read back App Store version screenshot placements."""
from collections import defaultdict
import hashlib
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request

from stores import StoreError, get_one, object_data, ref

# App Store Connect の Asset Library に残る予約名。旧名で予約した画像は、新旧どちらの名前でも見つけて使い回す。
REFERENCE_PREFIX = "LaunchTower "
LEGACY_REFERENCE_PREFIX = "StoreGate "


def placements(client, localization, group):
    return list(client.elements(f"/v1/appStoreVersionLocalizations/{localization}/placements",
                                {"filter[placementType]": "APP_SCREENSHOT", "filter[placementGroup]": group,
                                 "sort": "placementGroupPosition", "include": "image"}))


def named(item, *names):
    """The value under the first of these names the item has: Apple has used more than one for the same field."""
    return next((item[name] for name in names if name in item), None)


def image_id(placement):
    return placement.get("relationships", {}).get("image", {}).get("data", {}).get("id")


def confirmed_bytes(image):
    data = Path(image["path"]).read_bytes()
    if hashlib.sha256(data).hexdigest() != image["sha256"]:
        raise StoreError("掲載画像が確認後に変更されました。")
    return data


def processed_spec(attributes, image):
    if attributes["state"] not in {"PREPARE_FOR_SUBMISSION", "APPROVED"}:
        raise StoreError(f"Appleの画像処理状態は {attributes['state']} です。処理後に準備を再開してください。")
    actual = attributes.get("imageAsset") or {}
    if (actual.get("width"), actual.get("height")) != (image["width"], image["height"]):
        raise StoreError("Appleが処理した画像のサイズが一致しません。")
    return attributes["specId"]


def store_checksums(client, localization):
    """{(file name, size): MD5s} of the version's screenshots. The Asset Library has no checksum of its own."""
    result = defaultdict(set)
    for group in client.elements(f"/v1/appStoreVersionLocalizations/{localization}/appScreenshotSets"):
        for row in client.elements(f"/v1/appScreenshotSets/{group['id']}/appScreenshots"):
            attributes = row["attributes"]
            result[attributes.get("fileName"), attributes.get("fileSize")].add(attributes.get("sourceFileChecksum"))
    return result


def placed_pictures(client, localization, group, images):
    """{sha256: (image ID, spec)} of our pictures that someone else put in the slot, such as the ones a new version takes
    over from the last. A picture counts as ours only by Apple's checksum of its bytes, never by its name. Any other
    picture stops the sync here, before anything is sent."""
    result, checksums = {}, None
    own = {prefix + image["sha256"] for image in images for prefix in (REFERENCE_PREFIX, LEGACY_REFERENCE_PREFIX)}
    for identifier in map(image_id, placements(client, localization, group)):
        attributes = client.request(f"/v1/appAssetLibraryImages/{identifier}")["data"]["attributes"]
        if attributes.get("referenceName") in own:
            continue
        if checksums is None:
            checksums = store_checksums(client, localization)
        found = checksums.get((attributes.get("fileName"), attributes.get("fileSize")), set())
        match = [image for image in images
                 if found == {hashlib.md5(confirmed_bytes(image), usedforsecurity=False).hexdigest()}]
        if not match:
            raise StoreError("同じ掲載枠に別の画像があります。App Store Connectで差分を確認してください。")
        result[match[0]["sha256"]] = identifier, processed_spec(attributes, match[0])
    return result


def upload(client, library, image):
    data = confirmed_bytes(image)
    reference = REFERENCE_PREFIX + image["sha256"]
    # 旧名で予約済みの画像も同じ画像として扱う。新旧どちらかに1件だけあればそれを使い、2件以上なら止める。
    matches = []
    for name in (reference, LEGACY_REFERENCE_PREFIX + image["sha256"]):
        matches += client.elements(f"/v1/appAssetLibraries/{library}/images", {"filter[referenceName]": name})
    if len(matches) > 1:
        raise StoreError("同一画像の予約が複数あります。Asset Libraryで確認してください。")
    if matches:
        entry = matches[0]
    else:
        entry = client.request("/v1/appAssetLibraryImages", "POST", object_data(
            "appAssetLibraryImages",
            attributes={"fileName": Path(image["path"]).name, "fileSize": len(data),
                        "category": "APP_SCREENSHOTS_AND_PREVIEWS", "referenceName": reference},
            relationships={"assetLibrary": ref("appAssetLibraries", library)}))["data"]
    identifier, attributes = entry["id"], entry["attributes"]
    path = f"/v1/appAssetLibraryImages/{identifier}"
    if attributes["state"] == "AWAITING_UPLOAD":
        attributes = client.request(path)["data"]["attributes"]
        if attributes["state"] == "AWAITING_UPLOAD":
            operations = attributes.get("uploadOperations", [])
            offset = 0
            for part in sorted(operations, key=lambda item: item["offset"]):
                start, count = part["offset"], part["length"]
                url = urlparse(part["url"])
                if (start != offset or count <= 0 or start + count > len(data) or part["method"] != "PUT"
                        or url.scheme != "https" or not url.hostname or not url.hostname.endswith(".blobstore.apple.com")
                        or url.username or url.password or url.port not in (443, None)):
                    raise StoreError("Appleの画像転送指示を照合できません。")
                request = Request(part["url"], data[start:start + count], method="PUT",
                                  headers={item["name"]: item["value"] for item in part["requestHeaders"]})
                try:
                    with client.opener.open(request, timeout=60):
                        pass
                except OSError:
                    raise StoreError("Appleへの画像転送結果を再確認してください。", uncertain=True) from None
                offset += count
            if offset != len(data):
                raise StoreError("Appleの画像転送サイズが一致しません。")
            client.request(path, "PATCH", object_data("appAssetLibraryImages", id=identifier, attributes={"uploaded": True}))
    return identifier, processed_spec(client.request(path)["data"]["attributes"], image)


def fitting(image, specs, image_specs):
    """The specs of one placement group that this picture meets exactly."""
    found = set()
    for key in specs:
        row = image_specs[key]
        dim = row["dimensions"]
        if ((dim["minWidth"], dim["minHeight"]) == (image["width"], image["height"])
                and ".png" in row["fileExtensions"] and Path(image["path"]).stat().st_size <= row["maxFileSize"]):
            found.add(key)
    return found


def chosen_groups(images, mappings, image_specs):
    """The placement group of each slot, from the sizes of its pictures and Apple's current specs. Only a single fit is
    taken: with none or several, the person's `placement_groups` in the profile decides."""
    result = {}
    for slot in dict.fromkeys(image["slot"] for image in images):
        fits = sorted(group for group, specs in mappings.items()
                      if all(fitting(image, specs, image_specs) for image in images if image["slot"] == slot))
        if len(fits) != 1:
            raise StoreError(f"掲載枠 {slot} に合うAppleの配置グループが複数あります（{'、'.join(fits)}）。プロファイルの placement_groups で指定してください。"
                             if fits else f"掲載枠 {slot} の画像に合うAppleの配置グループがありません。画像のサイズを確認してください。")
        result[slot] = fits[0]
    if len(set(result.values())) != len(result):
        raise StoreError("別の掲載枠が同じAppleの配置グループに当たります。プロファイルの placement_groups で指定してください。")
    return result


def slot_groups(client, target, images):
    """({slot: placement group}, {group: specs}, {spec ID: spec}) by Apple's current specs."""
    groups = target.get("placement_groups", {})
    if not images or groups and (set(groups) != {image["slot"] for image in images} or len(set(groups.values())) != len(groups)):
        raise StoreError("Appleの掲載枠とAsset Libraryの配置グループを照合してください。")
    catalog = get_one(client.elements("/v1/appAssetLibraryRefData", {"filter[features]": "APP_STORE_VERSIONS"}),
                      "Appleの掲載仕様を取得できません。")["attributes"]
    available = {named(item, "placementProfileGroupId", "groupId") for item in catalog["placementProfileGroups"]} - {None}
    placement = get_one((item for item in catalog["placementTypes"]
                         if named(item, "placementTypeId", "placementType", "type") == "APP_SCREENSHOT"),
                        "Appleのスクリーンショット枠の仕様を一意に取得できません。")
    mappings = {named(item, "placementGroupId", "placementGroup", "groupId"): set(item["specs"])
                for item in placement["specMappings"]}
    image_specs = {item["specId"]: item for item in catalog["imageSpecs"]}
    if not groups:
        groups = chosen_groups(images, {group: specs for group, specs in mappings.items() if not available or group in available},
                               image_specs)
    if any(group not in mappings or (available and group not in available) for group in groups.values()):
        raise StoreError("Appleの現行仕様に存在しない掲載枠が含まれています。")
    return groups, mappings, image_specs


def picture_gaps(client, localizations, target, images):
    """What is not the same between our pictures and the version's slots, by content and order. Reads only."""
    groups, _, _ = slot_groups(client, target, images)
    found, slots = [], defaultdict(list)
    for image in images:
        slots[image["locale"], groups[image["slot"]]].append(image)
    for (locale, group), pictures in slots.items():
        if locale not in localizations:
            found.append(f"{locale} の掲載言語がストアにありません")
            continue
        ours = {prefix + image["sha256"]: image["sha256"] for image in pictures for prefix in (REFERENCE_PREFIX, LEGACY_REFERENCE_PREFIX)}
        try:
            taken = {identifier: key for key, (identifier, _) in placed_pictures(client, localizations[locale], group, pictures).items()}
        except StoreError as exc:
            if exc.status:
                raise
            found.append(f"{locale}: {exc}")
            continue
        order = [taken.get(identifier) or ours.get(client.request(f"/v1/appAssetLibraryImages/{identifier}")["data"]["attributes"].get("referenceName"))
                 for identifier in map(image_id, placements(client, localizations[locale], group))]
        if order != [image["sha256"] for image in pictures]:
            found.append(f"{locale} の画像の中身か順番が原稿と違います")
    return found


def sync(client, app, localizations, target, images):
    groups, mappings, image_specs = slot_groups(client, target, images)
    expected = defaultdict(list)
    plans = []
    for image in images:
        locale, group = image["locale"], groups[image["slot"]]
        specs = fitting(image, mappings[group], image_specs)
        if not specs:
            raise StoreError(f"Appleの掲載枠 {group} の画像仕様と一致しません。")
        plans.append((locale, group, image, specs))
    slots = defaultdict(list)
    for locale, group, image, _ in plans:
        slots[locale, group].append(image)
    placed = {(locale, group): placed_pictures(client, localizations[locale], group, pictures)
              for (locale, group), pictures in slots.items()}
    library = client.request(f"/v1/apps/{app}/assetLibrary")["data"]["id"]
    for locale, group, image, specs in plans:
        identifier, spec = placed[locale, group].get(image["sha256"]) or upload(client, library, image)
        if spec not in specs:
            raise StoreError("Appleの画像処理結果と掲載枠の仕様が一致しません。")
        expected[locale, group].append(identifier)
    for (locale, group), ids in expected.items():
        localization = localizations[locale]
        relation = ref("appStoreVersionLocalizations", localization)
        current = placements(client, localization, group)
        present = {image_id(row): row["id"] for row in current}
        if set(present) - set(ids) or len(present) != len(current) or len(set(ids)) != len(ids):
            raise StoreError("同じ掲載枠に別の画像があります。App Store Connectで差分を確認してください。")
        for identifier in ids:
            if identifier not in present:
                row = client.request("/v1/appAssetLibraryPlacements", "POST", object_data(
                    "appAssetLibraryPlacements", attributes={"placementType": "APP_SCREENSHOT", "placementGroup": group},
                    relationships={"image": ref("appAssetLibraryImages", identifier),
                                   "appStoreVersionLocalization": relation}))["data"]
                present[identifier] = row["id"]
        if [image_id(row) for row in placements(client, localization, group)] != ids:
            client.request("/v1/appAssetLibraryPlacementOrderingRequests", "POST", object_data(
                "appAssetLibraryPlacementOrderingRequests", attributes={"placementGroup": group},
                relationships={"orderedPlacements": {"data": [
                    {"type": "appAssetLibraryPlacements", "id": present[identifier]} for identifier in ids
                ]}, "appStoreVersionLocalization": relation}))
        if [image_id(row) for row in placements(client, localization, group)] != ids:
            raise StoreError("Appleから読み戻した掲載順が一致しません。")
