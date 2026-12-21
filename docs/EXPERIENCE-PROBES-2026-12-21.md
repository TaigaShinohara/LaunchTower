# 配信体験レビューの再現ノート

[本編](EXPERIENCE-REVIEW-2026-12-21.md) の観測を再現する。対象は 1922884。製品コードを変更せず、リポジトリの delivery ディレクトリで各ブロックを別々に Python 3 で実行する。既存のテストが一時ディレクトリに作る架空のアプリと台帳だけを使う。Git が必要。アプリの登録とは一時台帳への書き込みを指す。ストア認証・送信・実機・アプリビルドは不要。テスト用回答を実案件へ転用しない。端末環境や同時作業により残件の個数は変わり得る。

## A　短縮登録・未定・再開・採用値

空フォルダでは既存テストの回答を辞書として用意し、別の空の台帳で各回の表示キーだけに回答する。画面側の入力速度やクリック数を測るものではない。後半は架空のGradle設定を変える。フォルダ変更の試験では共通エンジンに直接回答しており、Macからその順番で操作できるという主張ではない。

```python
import json
from test_start import StartTests
from test_autopilot import GoTests
import launchtower as lt

for platforms in ("android", "ios", "android,ios", "macos"):
    t = StartTests()
    t.setUp()
    try:
        values = t.answer_all(platforms=platforms)["answers"]
        t.folder = t.repo.parent / "blank"
        report = t.start(quick=True, screen=True)
        rounds = []
        while report.get("round"):
            keys = [q["key"] for q in report["round"]["questions"]]
            rounds.append(keys)
            report = t.start({k: values[k] for k in keys}, screen=True)
        print(platforms, [len(r) for r in rounds], sum(map(len, rounds)), report["state"])
        report = t.start({"price_type":"pending"}, screen=True)
        print("pending", report["state"], report.get("round"), report["blockers"])
        print("reopen", t.start(quick=True, screen=True)["state"])
        t.start({"price_type":"free"}, screen=True)
        print("finish/reopen", t.start(finish=True, screen=True)["state"],
              t.start(quick=True, screen=True)["state"])
        reg = t.start(register=True, screen=True)
        _, result = lt.run_parsed(lt.parse(["--workspace", str(t.folder), "start", "--app", reg["app"], "--missing"]))
        missing = result["start_missing"]["missing"]
        print("releases", len(reg["releases"]), "missing", len(missing))
    finally:
        t.doCleanups()

t = GoTests()
t.setUp()
try:
    def start(*args):
        _, result = lt.run_parsed(lt.parse(["--workspace", str(t.workspace), "start", "--screen", *args]))
        return result["start"]
    def give(**answers):
        return start("--answers-json", json.dumps(answers))
    report = give(repo=str(t.repo))
    print("shown", [(i["key"],i["value"]) for i in report["proposal"] if i["key"] in ("bundle","build")])
    path = t.repo / "app/build.gradle"
    path.write_text(path.read_text().replace("com.example.timer", "com.example.changed").replace("versionCode 3","versionCode 4"))
    accepted = start("--adopt-proposal")["answers"]
    print("saved", accepted.get("bundle"), accepted.get("build"))
    give(age="general", data="local", price_type="free")
    other = t.app("other","com.example.other","Other")
    moved = give(repo=str(other))["answers"]
    print("carried", {k:moved.get(k) for k in ("age","data","price_type")})
finally:
    t.doCleanups()
```

## B　設定が見つかったとき

Macと同じ start --screen --quick の後、go --no-build で、本物のビルドを除いた引き継ぎを観察する。go の初回質問数は比較用に登録前に別に読む。--full の直後に画面再表示と同じ --quick を与える。

```python
from test_autopilot import GoTests
from unittest.mock import patch
import json, launchtower as lt
t = GoTests()
t.setUp()
try:
    def start(*args):
        code, result = lt.run_parsed(lt.parse(["--workspace", str(t.workspace), "start", "--screen", *args]))
        if code: raise ValueError(result["error"])
        return result["start"]
    def give(**answers):
        return start("--answers-json", json.dumps(answers))
    print("questions", t.keys(t.go(t.repo)))
    start("--quick")
    r = give(repo=str(t.repo))
    print("proposal", [i["key"] for i in r["proposal"]])
    r = start("--adopt-proposal")
    values = dict(app_source="new",platforms="android",bundle_confirm="yes",price_type="free",app_type="app",purchases="no",default_language="ja",locales="ja",play_account="personal",android_devices="phone",mac="no",framework="gradle")
    while r.get("round"):
        keys = [q["key"] for q in r["round"]["questions"]]
        print("round",keys)
        r = give(**{k:values[k] for k in keys})
    print(r["state"],r["blockers"])
    start("--full")
    print("pace on reopen", start("--quick")["quick"])
    start("--finish")
    reg = start("--register")
    print(reg["releases"])
    with patch.object(lt, "device_inventory", return_value=None):
        result=t.go(reg["app"],"--no-build")
    print(result.get("state"),len(result.get("unanswered",[])),{k:[i["code"] for i in v] for k,v in result.get("left",{}).items()})
    print([i["key"] for i in result.get("unanswered",[])])
    print([(i["id"],i.get("state")) for i in result.get("releases",[])])
finally:
    t.doCleanups()
```

## C　ストア状態と本人への依頼

production_steps にビルド一致の合成状態を渡す。APIからその状態を常に取得できることや、承認・実行まで進むことは検証しない。提出と公開の混在は関数の入力として合成した例。実際の版IDの代わりに操作名を使う。

```python
import workflow as w, autopilot as a, regions
release = dict(id="demo/android/2/production", platform="android", app="demo", track="production", build="2")
state = dict(checks=[], regions=[])
for value in ("RELEASE_LIFECYCLE_STATE_NOT_APPROVED",
              "RELEASE_LIFECYCLE_STATE_APPROVED_NOT_PUBLISHED", w.PLAY_TRACK_PUBLISHED):
    step = w.production_steps(release, state, dict(outcome="observed", state=value, versionCode="2"))[0]
    print(value, step["code"], step.get("command"), step["resume_when"][:85])
rows = [(dict(release, id=key), {}, [w.publish_approval(key, key)]) for key in ("submit","publish")]
print(a.handoff(rows)["person"])
print(regions.release_fields(dict(distribution="worldwide"), "android", "production"))
for platform in ("ios", "android"):
    current = dict(release, platform=platform, id=f"demo/{platform}/2/production")
    remote = dict(outcome="observed", state="READY_FOR_SALE" if platform=="ios" else w.PLAY_TRACK_PUBLISHED, build="2")
    for places in ([], ["JP"]):
        step = w.production_steps(current, dict(state, regions=places), remote)[0]
        print(platform, places, step["code"], step.get("command"))
```

## D　関連する既存テスト

```sh
python3 -m unittest test_autopilot test_flight test_intake test_journey test_play_account test_play_screen test_play_submit test_readback test_regions test_standing test_start test_update
```

この版で228件成功。実ストアの成功やユーザーの理解度を示す数字ではない。修正時は A〜C の現象が残ることを期待値にせず、本編の合格条件に置き換えてテストする。
