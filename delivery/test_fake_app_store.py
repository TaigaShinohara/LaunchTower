"""A small App Store Connect kept in memory, for tests only. It answers the requests the real client sends and keeps state
between them, so a whole update can be carried from its registration to its publication without the network."""
import re

from stores import StoreError


class FakeAppStore:
    def __init__(self, app, bundle, *, locale="ja", territories=("JPN",), price="0.0", currency="JPY"):
        self.app, self.bundle = app, bundle
        self.calls, self.next_id = [], 100
        self.rights, self.territories = "DOES_NOT_USE_THIRD_PARTY_CONTENT", {code: True for code in territories}
        self.price, self.currency = price, currency
        self.versions, self.builds, self.images, self.placements, self.submissions, self.items = {}, {}, {}, {}, {}, {}
        self.info = {"id": "info1", "state": "READY_FOR_DISTRIBUTION"}
        self.info_rows = {"il1": {"locale": locale, "name": "本棚", "subtitle": "本を並べる", "privacyPolicyUrl": "https://example.com/privacy"}}
        self.category = {"primaryCategory": "PRODUCTIVITY", "secondaryCategory": None}
        self.rating = {"alcoholTobaccoOrDrugUseOrReferences": "NONE", "medicalOrTreatmentInformation": "NONE", "unrestrictedWebAccess": False,
                       "kidsAgeBand": None}
        self.published_as = {}
        self.broken = None  # A path that answers with an error, for the tests of a failed reading.

    # ---- what happens outside the program

    def new(self, prefix):
        self.next_id += 1
        return f"{prefix}{self.next_id}"

    def publish_first(self, version, build, texts):
        identifier = self.add_version(version, "MANUAL")
        row = self.versions[identifier]
        row.update(state="READY_FOR_DISTRIBUTION", build=self.add_build(version, build))
        row["localizations"][next(iter(row["localizations"]))]["attributes"].update(texts)
        self.published_as = {"version": version, "build": build}
        return identifier

    def add_build(self, version, build, state="VALID"):
        identifier = self.new("b")
        self.builds[identifier] = {"version": version, "build": build, "state": state, "usesNonExemptEncryption": None}
        return identifier

    def uploaded(self, version, build, state="PROCESSING"):
        return self.add_build(version, build, state)

    def processed(self):
        for row in self.builds.values():
            row["state"] = "VALID" if row["state"] == "PROCESSING" else row["state"]

    def version(self, text):
        return next(row for row in self.versions.values() if row["versionString"] == text)

    def review(self, version, outcome):
        row = self.version(version)
        row["state"] = {"approved": "PENDING_DEVELOPER_RELEASE", "rejected": "REJECTED"}[outcome]
        self.info["state"] = row["state"]
        for identifier, item in self.items.items():
            if item["version"] == row["id"]:
                item["state"] = {"approved": "APPROVED", "rejected": "REJECTED"}[outcome]
                self.submissions[item["submission"]]["state"] = {"approved": "COMPLETE", "rejected": "UNRESOLVED_ISSUES"}[outcome]

    def storefront(self, region):
        return {"region": region, "state": "observed", "version": self.published_as["version"],
                "url": f"https://apps.apple.com/{region.lower()}/app/id{self.app}"}

    def add_version(self, version, release_type):
        identifier = self.new("v")
        before = next((row for row in self.versions.values() if row["state"] == "READY_FOR_DISTRIBUTION"), None)
        localizations = {}
        for row in (before["localizations"].values() if before else [None]):
            # Apple copies the last version's texts and pictures, and leaves "what's new" empty.
            attributes = {**(row["attributes"] if row else {"locale": next(iter(self.info_rows.values()))["locale"]}), "whatsNew": None}
            localization = self.new("l")
            localizations[localization] = {"id": localization, "type": "appStoreVersionLocalizations", "attributes": attributes}
            if row:
                for item in [p for p in self.placements.values() if p["localization"] == row["id"]]:
                    copy = self.new("p")
                    self.placements[copy] = {**item, "id": copy, "localization": localization}
        self.versions[identifier] = {"id": identifier, "versionString": version, "state": "PREPARE_FOR_SUBMISSION", "releaseType": release_type,
                                     "copyright": None, "build": None, "localizations": localizations,
                                     "detail": {"id": "d" + identifier, "attributes": {
                                         "contactFirstName": "A", "contactLastName": "B", "contactPhone": "0", "contactEmail": "review@example.com",
                                         "demoAccountRequired": False, "notes": None}}}
        if before:
            self.info["state"] = "PREPARE_FOR_SUBMISSION"
        return identifier

    # ---- the API

    def request(self, path, method="GET", data=None, params=None, *, media=None):
        path = path.removeprefix("https://api.appstoreconnect.apple.com")
        self.calls.append((method, path))
        if self.broken and re.search(self.broken, path):
            raise StoreError("ストアAPIのHTTP 500。管理画面で登録・権限・状態を確認してください。", status=500)
        body = (data or {}).get("data", {})
        body = body if isinstance(body, dict) else {}
        for pattern, name in ROUTES:
            if match := re.fullmatch(pattern, path):
                answer = getattr(self, name)(method, body, params or {}, *match.groups())
                if answer is not None:
                    return answer
        raise StoreError(f"模擬のストアにない要求: {method} {path}", status=404)

    def app_row(self, method, body, params, _):
        if method == "PATCH":
            self.rights = body["attributes"]["contentRightsDeclaration"]
        return {"data": {"id": self.app, "type": "apps", "attributes": {"bundleId": self.bundle, "contentRightsDeclaration": self.rights}}}

    def version_row(self, row):
        return {"id": row["id"], "type": "appStoreVersions", "attributes": {
            "versionString": row["versionString"], "platform": "IOS", "appVersionState": row["state"], "releaseType": row["releaseType"],
            "copyright": row["copyright"]}}

    def app_versions(self, method, body, params, _):
        return {"data": [self.version_row(row) for row in self.versions.values()
                         if params.get("filter[versionString]") in (None, row["versionString"])]}

    def versions_root(self, method, body, params):
        attributes = body["attributes"]
        return {"data": self.version_row(self.versions[self.add_version(attributes["versionString"], attributes["releaseType"])])}

    def one_version(self, method, body, params, identifier):
        if method == "PATCH":
            self.versions[identifier].update(body["attributes"])
        return {"data": self.version_row(self.versions[identifier])}

    def version_build(self, method, body, params, identifier):
        build = self.versions[identifier]["build"]
        return {"data": self.build_row(build) if build else None}

    def bind(self, method, body, params, identifier):
        self.versions[identifier]["build"] = body["id"]
        return {}

    def build_row(self, identifier):
        row = self.builds[identifier]
        return {"id": identifier, "type": "builds", "attributes": {"version": row["build"], "processingState": row["state"],
                                                                "usesNonExemptEncryption": row["usesNonExemptEncryption"]}}

    def builds_root(self, method, body, params):
        return {"data": [self.build_row(key) for key, row in self.builds.items() if row["build"] == params.get("filter[version]")]}

    def one_build(self, method, body, params, identifier):
        if method == "PATCH":
            self.builds[identifier].update(body["attributes"])
        return {"data": self.build_row(identifier)}

    def train(self, method, body, params, identifier):
        return {"data": {"attributes": {"version": self.builds[identifier]["version"], "platform": "IOS"}}}

    def beta_detail(self, method, body, params, identifier):
        state = "IN_BETA_TESTING" if self.builds[identifier]["state"] == "VALID" else "PROCESSING"
        return {"data": {"attributes": {"internalBuildState": state, "externalBuildState": "READY_FOR_BETA_SUBMISSION"}}}

    def uploads(self, method, body, params, _):
        return {"data": []}

    def localizations(self, method, body, params, identifier):
        return {"data": list(self.versions[identifier]["localizations"].values())}

    def one_localization(self, method, body, params, identifier):
        for row in self.versions.values():
            if identifier in row["localizations"]:
                row["localizations"][identifier]["attributes"].update(body.get("attributes", {}))
                return {"data": row["localizations"][identifier]}

    def review_detail(self, method, body, params, identifier):
        return {"data": self.versions[identifier]["detail"]}

    def one_detail(self, method, body, params, identifier):
        for row in self.versions.values():
            if row["detail"]["id"] == identifier:
                row["detail"]["attributes"].update(body["attributes"])
                return {"data": row["detail"]}

    def infos(self, method, body, params, _):
        return {"data": [{"id": self.info["id"], "attributes": {"state": self.info["state"]}}]}

    def one_info(self, method, body, params, _):
        for name, value in body.get("relationships", {}).items():
            self.category[name] = value["data"]["id"]
        return {"data": {"id": self.info["id"]}}

    def info_localizations(self, method, body, params, _):
        return {"data": [{"id": key, "attributes": dict(value)} for key, value in self.info_rows.items()]}

    def one_info_localization(self, method, body, params, identifier):
        self.info_rows[identifier].update(body["attributes"])
        return {"data": {"id": identifier}}

    def info_category(self, method, body, params, _, name):
        value = self.category[name]
        return {"data": {"id": value} if value else None}

    def categories(self, method, body, params):
        return {"data": [{"id": "PRODUCTIVITY"}, {"id": "UTILITIES"}]}

    def age_rating(self, method, body, params, _):
        return {"data": {"id": "age1", "attributes": dict(self.rating)}}

    def one_age_rating(self, method, body, params, _):
        self.rating.update(body["attributes"])
        return {"data": {"id": "age1"}}

    def availability(self, method, body, params, _):
        return {"data": {"id": "av1", "type": "appAvailabilities"}}

    def territory_rows(self, method, body, params, _):
        return {"data": [{"type": "territoryAvailabilities", "attributes": {"available": value},
                          "relationships": {"territory": {"data": {"type": "territories", "id": code}}}} for code, value in self.territories.items()]}

    def schedule(self, method, body, params, _):
        return {"data": {"id": "ps1", "type": "appPriceSchedules",
                         "relationships": {"baseTerritory": {"data": {"type": "territories", "id": "JPN"}}}}}

    def prices(self, method, body, params, _, kind):
        if kind == "automaticPrices":
            return {"data": [], "included": []}
        return {"data": [{"type": "appPrices", "attributes": {"startDate": None, "endDate": None}, "relationships": {
                    "territory": {"data": {"type": "territories", "id": code}},
                    "appPricePoint": {"data": {"type": "appPricePoints", "id": "pp1"}}}} for code in self.territories],
                "included": [{"type": "appPricePoints", "id": "pp1", "attributes": {"customerPrice": self.price}},
                             *({"type": "territories", "id": code, "attributes": {"currency": self.currency}} for code in self.territories)]}

    def asset_specs(self, method, body, params):
        return {"data": [{"attributes": {
            "placementProfileGroups": [{"groupId": "APP_IPHONE_61"}],
            "placementTypes": [{"placementType": "APP_SCREENSHOT", "specMappings": [{"placementGroup": "APP_IPHONE_61", "specs": ["s61"]}]}],
            "imageSpecs": [{"specId": "s61", "dimensions": {"minWidth": 1206, "minHeight": 2622}, "fileExtensions": [".png"],
                            "maxFileSize": 8 * 1024 * 1024}]}}]}

    def library(self, method, body, params, _):
        return {"data": {"id": "lib1"}}

    def library_images(self, method, body, params, _):
        return {"data": [row for row in self.images.values() if row["attributes"]["referenceName"] == params.get("filter[referenceName]")]}

    def images_root(self, method, body, params):
        identifier = self.new("i")
        self.images[identifier] = {"id": identifier, "attributes": {**body["attributes"], "state": "PREPARE_FOR_SUBMISSION", "specId": "s61",
                                                                    "imageAsset": {"width": 1206, "height": 2622}}}
        return {"data": self.images[identifier]}

    def one_image(self, method, body, params, identifier):
        return {"data": self.images[identifier]}

    def placement_rows(self, method, body, params, localization):
        rows = [row for row in self.placements.values() if row["localization"] == localization
                and params.get("filter[placementGroup]") in (None, row["group"])]
        return {"data": [{"id": row["id"], "attributes": {"placementGroup": row["group"]},
                          "relationships": {"image": {"data": {"type": "appAssetLibraryImages", "id": row["image"]}}}} for row in rows]}

    def placements_root(self, method, body, params):
        identifier, relations = self.new("p"), body["relationships"]
        self.placements[identifier] = {"id": identifier, "group": body["attributes"]["placementGroup"], "image": relations["image"]["data"]["id"],
                                       "localization": relations["appStoreVersionLocalization"]["data"]["id"]}
        return {"data": {"id": identifier}}

    def ordering(self, method, body, params):
        wanted = [row["id"] for row in body["relationships"]["orderedPlacements"]["data"]]
        self.placements = {**{key: self.placements[key] for key in wanted}, **{k: v for k, v in self.placements.items() if k not in wanted}}
        return {}

    def screenshot_sets(self, method, body, params, _):
        return {"data": []}

    def submission_row(self, identifier):
        row = self.submissions[identifier]
        return {"id": identifier, "type": "reviewSubmissions", "attributes": {"state": row["state"], "platform": "IOS", "submittedDate": row["at"]}}

    def submissions_root(self, method, body, params):
        if method == "POST":
            identifier = self.new("s")
            self.submissions[identifier] = {"state": "READY_FOR_REVIEW", "at": None}
            return {"data": self.submission_row(identifier)}
        return {"data": [self.submission_row(key) for key in self.submissions]}

    def one_submission(self, method, body, params, identifier):
        if method == "PATCH" and body["attributes"].get("submitted"):
            self.submissions[identifier].update(state="WAITING_FOR_REVIEW", at="2027-01-03T00:00:00Z")
            for item in self.items.values():
                if item["submission"] == identifier:
                    self.versions[item["version"]]["state"] = self.info["state"] = "WAITING_FOR_REVIEW"
                    item["state"] = "READY_FOR_REVIEW"
        return {"data": self.submission_row(identifier)}

    def item_rows(self, method, body, params, identifier):
        return {"data": [{"id": key, "attributes": {"state": row["state"]}, "relationships": {
            "appStoreVersion": {"data": {"type": "appStoreVersions", "id": row["version"]}}}}
            for key, row in self.items.items() if row["submission"] == identifier]}

    def items_root(self, method, body, params):
        identifier, relations = self.new("t"), body["relationships"]
        version = relations["appStoreVersion"]["data"]["id"]
        self.items[identifier] = {"submission": relations["reviewSubmission"]["data"]["id"], "version": version, "state": "READY_FOR_REVIEW"}
        self.versions[version]["state"] = "READY_FOR_REVIEW"
        return {"data": {"id": identifier}}

    def one_item(self, method, body, params, identifier):
        if body["attributes"].get("resolved"):
            self.items[identifier]["state"] = "READY_FOR_REVIEW"
        return {"data": {"id": identifier}}

    def release_requests(self, method, body, params):
        row = self.versions[body["relationships"]["appStoreVersion"]["data"]["id"]]
        row["state"] = self.info["state"] = "READY_FOR_DISTRIBUTION"
        self.published_as = {"version": row["versionString"], "build": self.builds[row["build"]]["build"]}
        return {"data": {"id": "rr1"}}


ID = r"([A-Za-z0-9_-]+)"
ROUTES = [(rf"/v1/apps/{ID}", "app_row"), (rf"/v1/apps/{ID}/appStoreVersions", "app_versions"), ("/v1/appStoreVersions", "versions_root"),
          (rf"/v1/appStoreVersions/{ID}", "one_version"), (rf"/v1/appStoreVersions/{ID}/build", "version_build"),
          (rf"/v1/appStoreVersions/{ID}/relationships/build", "bind"),
          (rf"/v1/appStoreVersions/{ID}/appStoreVersionLocalizations", "localizations"),
          (rf"/v1/appStoreVersionLocalizations/{ID}", "one_localization"), (rf"/v1/appStoreVersions/{ID}/appStoreReviewDetail", "review_detail"),
          (rf"/v1/appStoreReviewDetails/{ID}", "one_detail"), ("/v1/builds", "builds_root"), (rf"/v1/builds/{ID}", "one_build"),
          (rf"/v1/builds/{ID}/preReleaseVersion", "train"),
          (rf"/v1/builds/{ID}/buildBetaDetail", "beta_detail"), (rf"/v1/apps/{ID}/buildUploads", "uploads"), (rf"/v1/apps/{ID}/appInfos", "infos"),
          (rf"/v1/appInfos/{ID}", "one_info"), (rf"/v1/appInfos/{ID}/appInfoLocalizations", "info_localizations"),
          (rf"/v1/appInfoLocalizations/{ID}", "one_info_localization"), (rf"/v1/appInfos/{ID}/(primaryCategory|secondaryCategory)", "info_category"),
          ("/v1/appCategories", "categories"), (rf"/v1/appInfos/{ID}/ageRatingDeclaration", "age_rating"),
          (rf"/v1/ageRatingDeclarations/{ID}", "one_age_rating"), (rf"/v1/apps/{ID}/appAvailabilityV2", "availability"),
          (rf"/v2/appAvailabilities/{ID}/territoryAvailabilities", "territory_rows"), (rf"/v1/apps/{ID}/appPriceSchedule", "schedule"),
          (rf"/v1/appPriceSchedules/{ID}/(manualPrices|automaticPrices)", "prices"), ("/v1/appAssetLibraryRefData", "asset_specs"),
          (rf"/v1/apps/{ID}/assetLibrary", "library"), (rf"/v1/appAssetLibraries/{ID}/images", "library_images"),
          ("/v1/appAssetLibraryImages", "images_root"), (rf"/v1/appAssetLibraryImages/{ID}", "one_image"),
          (rf"/v1/appStoreVersionLocalizations/{ID}/placements", "placement_rows"), ("/v1/appAssetLibraryPlacements", "placements_root"),
          ("/v1/appAssetLibraryPlacementOrderingRequests", "ordering"), (rf"/v1/appStoreVersionLocalizations/{ID}/appScreenshotSets", "screenshot_sets"),
          ("/v1/reviewSubmissions", "submissions_root"), (rf"/v1/reviewSubmissions/{ID}", "one_submission"),
          (rf"/v1/reviewSubmissions/{ID}/items", "item_rows"), ("/v1/reviewSubmissionItems", "items_root"),
          (rf"/v1/reviewSubmissionItems/{ID}", "one_item"), ("/v1/appStoreVersionReleaseRequests", "release_requests")]
