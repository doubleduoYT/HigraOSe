#!/usr/bin/env python3
"""Check a freshly built communication candidate before private delivery."""
import argparse
import json
from pathlib import Path

import ent_privacy


def verify(baseline, candidate):
    before = json.loads(ent_privacy.read_project_bytes(baseline))
    after = json.loads(ent_privacy.read_project_bytes(candidate))
    base_objects = {o["id"]: o for o in before["objects"]}
    final_objects = {o["id"]: o for o in after["objects"]}
    assert before["scenes"] == after["scenes"], "scene records changed"
    changed_objects = set()
    for key, old in base_objects.items():
        new = final_objects[key]
        assert {k: v for k, v in old.items() if k != "script"} == {
            k: v for k, v in new.items() if k != "script"
        }, f"existing object attributes changed: {old['name']}"
        if old["script"] != new["script"]:
            changed_objects.add(old["name"])
    assert changed_objects <= {
        "startButton", "{사용자}님, 반가워요!", "bg", "screen", "bg1", "ovlay",
        "keyb", "backButton1", "backButton2",
    }, "unexpected modification of existing scripts"
    existing_functions = {f["id"]: f for f in before["functions"]}
    updated_functions = {f["id"]: f for f in after["functions"]}
    assert set(existing_functions) == set(updated_functions)
    assert all(func == updated_functions[key] for key, func in existing_functions.items()
               if key != "5o8w"), "non-shell function changed"

    prior = ent_privacy.member_digest(baseline)
    built = ent_privacy.member_digest(candidate)
    assert prior["link_groups"] == built["link_groups"]
    assert prior["dirs"] <= built["dirs"]
    assert all(built["content"].get(name) == digest for name, digest in prior["content"].items())
    pipeline = json.loads((Path(__file__).parents[1] / "patches/pipeline.json").read_text())
    ringtone = pipeline["ringtone"]
    assert built["content"].keys() - prior["content"].keys() == {ringtone["file"]}
    assert built["content"][ringtone["file"]] == ringtone["sha256"]

    variables = {v["name"]: v for v in after["variables"]}
    for item in after["variables"]:
        if item["name"].startswith(("전화 ", "문자 ", "통신 ")):
            assert not item.get("isCloud") and not item.get("isRealTime")
    for label in ("상대", "방향", "결과", "시간"):
        assert variables[f"전화 기록 {label}"]["array"] == []
    expected = {
        "문자 ID": 1, "문자 상대": "sim-info", "문자 보낸 쪽": "system",
        "문자 본문": "HigraOS 메시지에 오신 것을 환영합니다. 이 대화는 기기 안에서만 동작하는 가상 메시지입니다.",
        "문자 시각": 0, "문자 읽음": 0,
    }
    for key, value in expected.items():
        assert variables[key]["array"] == [{"data": value}], "fresh export contains non-seed messages"
    assert variables["문자 다음 ID"]["value"] == 2
    assert variables["전화 상태"]["value"] == "idle"
    for key in ("문자 선택 상대", "문자 임시 입력", "문자 입력 상대", "전화 키패드"):
        assert variables[key]["value"] == "", "fresh export contains interactive state"
    print("Original scenes, assets, unrelated scripts and clean session state verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    verify(args.baseline, args.candidate)
