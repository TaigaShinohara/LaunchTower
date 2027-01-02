#!/usr/bin/env python3
"""UIチェック専用。模擬のストアと架空のアプリ（delivery/test_solo.py の World）を動かし続け、画面からの `solo` に本物の配信エンジンで答える。

使い方: solo_world.py <deliveryフォルダ> <保存先>。保存先に solo-world.json（番号と合言葉）を書いてから待つ。
画面の外の出来事は、検査から `solo world <名前>` で起こす。
  approve  本人が確認票を読んで承認した（Touch ID は模擬）
  reviewed Appleの審査を通過した
  state    模擬のストアの今の状態
外へは通信せず、本物のアカウントにもビルドにも触れない。
"""
import json
from multiprocessing.connection import Listener
import os
from pathlib import Path
import sys

sys.path.insert(0, sys.argv[1])
import test_solo  # noqa: E402

world = test_solo.World()
world.setUp()
last = {}


def event(name):
    if name == "approve":
        world.approve(last["page"])
    elif name == "reviewed":
        world.store.review(test_solo.NEW[0], "approved")
    version = next((row["state"] for row in world.store.versions.values() if row["versionString"] == test_solo.NEW[0]), "")
    return {"world": {"published": world.store.published_as, "version": version}}


def answer(arguments):
    if arguments[:1] == ["world"]:
        return event(arguments[1])
    fields = {"run": "--run" in arguments, "to_store": "--to-store" in arguments}
    if "--answers-json" in arguments:
        fields["answers_json"] = arguments[arguments.index("--answers-json") + 1]
    if fields["run"]:
        world.store.processed()
    last["page"] = world.solo(arguments[0], **fields)
    return {"solo": last["page"]}


key = os.urandom(16)
try:
    with Listener(("127.0.0.1", 0), authkey=key) as listener:
        place = Path(sys.argv[2]) / "solo-world.json"
        place.with_suffix(".part").write_text(json.dumps({"port": listener.address[1], "key": key.hex()}))
        place.with_suffix(".part").rename(place)
        while True:
            with listener.accept() as caller:
                try:
                    reply = answer(caller.recv())
                except Exception as error:  # the screen shows what the engine would have said
                    reply = {"error": str(error)}
                world.db.commit()
                caller.send(reply)
finally:
    world.doCleanups()
