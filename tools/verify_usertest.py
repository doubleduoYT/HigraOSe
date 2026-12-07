#!/usr/bin/env python3
"""Check a fresh communication candidate before private delivery.

This is an offline structural/clean-state check, not a substitute for Entry
runtime tests or a comprehensive privacy/asset-rights audit.
"""
import argparse
import json
import re
from pathlib import Path

import ent_privacy


ROOT = Path(__file__).resolve().parents[1]


class VerificationError(ValueError):
    """A value-free candidate verification diagnostic."""


def require(condition, message):
    if not condition:
        raise VerificationError(message)


# Match the initial state of patches 015, 200/220 and 300/320.
# Deliberately reject unreviewed new communication variables until their
# initial states have been added to this contract.
INITIAL_SCALARS = {
    "전화 상태": "idle",
    "전화 상대": "",
    "전화 방향": "",
    "전화 시작 시각": 0,
    "전화 키패드": "",
    "전화 음악 재개": 0,
    "전화 안내": "",
    "전화 상대 표시 이름": "",
    "전화 다음 벨소리 시각": 0,
    "문자 선택 상대": "",
    "문자 다음 ID": 2,
    "문자 입력 열림": "",
    "문자 표시 행": 0,
    "문자 탐색 행": 0,
    "문자 임시 입력": "",
    "문자 안내": "",
    "문자 입력 상대": "",
    "문자 탐색 기준": 0,
    "문자 대화 세대": 0,
    "문자 모달 세대": 0,
    "문자 갱신 중": "",
    "문자 상대 1 탐색": 0,
    "문자 상대 1 미확인": 0,
    "문자 상대 2 탐색": 0,
    "문자 상대 2 미확인": 0,
    "셸 모바일 입력 열림": "",
    "셸 모바일 대답": "",
}


def initial_lists(catalog):
    require(isinstance(catalog, dict) and len(catalog) == 2,
            "reviewed contact catalog changed")
    return {
        "accList": [],
        "통신 연락처 ID": list(catalog),
        "통신 연락처 번호": [item["dial"] for item in catalog.values()],
        "통신 연락처 이름": [item["label"] for item in catalog.values()],
        **{f"전화 기록 {label}": [] for label in ("상대", "방향", "결과", "시간")},
        "문자 ID": [1],
        "문자 상대": ["sim-info"],
        "문자 보낸 쪽": ["system"],
        "문자 본문": ["HigraOS 메시지에 오신 것을 환영합니다. 이 대화는 기기 안에서만 동작하는 가상 메시지입니다."],
        "문자 시각": [0],
        "문자 읽음": [0],
    }


# Follow-up scope (240/340, after User Test 2): two more local session scalars.
FOLLOWUP_SCALARS = {
    "전화 음악 자체 조작": 0,
    "문자 누락 수": 0,
}

# Shell print lock scope (420, #42): one more shell scalar.
SHELL_LOCK_SCALARS = {
    "셸 출력 잠금": 0,
}


# Input stage scope (430 key queue #42, 440 command lock #44): an empty queue, a zero drop
# counter and a free command lock.
KEY_QUEUE_SCALARS = {
    "셸 키 누락 수": 0,
    "셸 명령 잠금": 0,
}
KEY_QUEUE_LISTS = {
    "셸 키 대기열": [],
}



# Communication UI redesign scope (250 #22, 350 #23): screen and slot state of both apps.
COMM_UI_SCALARS = {
    "전화 탭": "연락처",
    "전화 화면": "",
    "문자 화면": "",
    "문자 선택 모드": 0,
    "문자 칸 1": 0,
    "문자 칸 2": 0,
    "문자 칸 3": 0,
    "문자 칸 4": 0,
    "문자 받은 말풍선 1 행": 0,
    "문자 보낸 말풍선 1 행": 0,
    "문자 받은 말풍선 2 행": 0,
    "문자 보낸 말풍선 2 행": 0,
    "문자 받은 말풍선 3 행": 0,
    "문자 보낸 말풍선 3 행": 0,
    "문자 받은 말풍선 4 행": 0,
    "문자 보낸 말풍선 4 행": 0,
    "문자 칸 탐색": 0,
    "문자 칸 남은 수": 0,
    "문자 미리보기 1 탐색": 0,
    "문자 미리보기 2 탐색": 0,
}
COMM_UI_MANIFEST = "assets/comm-ui/manifest.json"

# Opt-in public room (500, Issue #5): the only shared storage a candidate may hold, empty.
PUBLIC_ROOM_LIST = "광장 글"
PUBLIC_ROOM_SCALARS = {
    "광장 열림": 0,
    "광장 동의": 0,
    "광장 닉네임": "",
    "광장 페이지": 0,
    "광장 끝 행": 0,
    "광장 입력": "",
    "광장 상태": "",
    "광장 입력 열림": "",
    "광장 분": 0,
    **{f"광장 줄 {k} 행": 0 for k in range(1, 6)},
}


def comm_ui_members():
    """Archive members the UI stage adds: each picture's image and thumbnail, with SHA-256."""
    manifest = json.loads((ROOT / COMM_UI_MANIFEST).read_text(encoding="utf-8"))
    members = {}
    for spec in manifest["pictures"].values():
        name = spec["filename"]
        require(re.fullmatch(r"[0-9a-f]{32}", name) is not None, "UI picture manifest is malformed")
        for kind in ("image", "thumb"):
            path = f"temp/{name[:2]}/{name[2:4]}/{kind}/{name}.png"
            require(path not in members, "duplicate UI picture filename")
            members[path] = spec["sha256"]
    return members



def check_session_state(project, catalog, *, phase3=False, followup=False, shell_lock=False,
                        key_queue=False, comm_ui=False, public_room=False):
    """Reject dirty exports, shared storage and unreviewed app state.

    With public_room, exactly one empty real-time list (광장 글) is the accepted exception.

    Each later scope implies the earlier ones (shell_lock -> followup -> phase3).
    Diagnostics contain only fixed schema descriptions, not stored values.
    """
    comm_ui = comm_ui or public_room
    shell_lock = shell_lock or key_queue or comm_ui
    followup = followup or shell_lock
    phase3 = phase3 or followup
    lists = initial_lists(catalog)
    if public_room:
        lists[PUBLIC_ROOM_LIST] = []
    if key_queue:
        lists.update(KEY_QUEUE_LISTS)
    scalars = dict(INITIAL_SCALARS)
    if phase3:
        scalars.update({
            "문자 도착 대기": 0,
            "셸 경로 원문": "",
            "셸 경로 위치": 0,
            "셸 경로 조각": "",
            "셸 경로 무효": 0,
        })
    if followup:
        scalars.update(FOLLOWUP_SCALARS)
    if shell_lock:
        scalars.update(SHELL_LOCK_SCALARS)
    if key_queue:
        scalars.update(KEY_QUEUE_SCALARS)
    if comm_ui:
        scalars.update(COMM_UI_SCALARS)
    if public_room:
        scalars.update(PUBLIC_ROOM_SCALARS)
    known = set(scalars) | set(lists)
    records = {}
    for item in project["variables"]:
        name = item.get("name", "")
        shared = bool(item.get("isCloud") or item.get("isRealTime"))
        require(not shared or (public_room and name == PUBLIC_ROOM_LIST and not item.get("isCloud")
                               and item.get("isRealTime") is True and item.get("variableType") == "list"
                               and item.get("array") == [] and not item.get("object")),
                "candidate contains shared storage")
        require(not (public_room and name == PUBLIC_ROOM_LIST) or shared,
                "public room list is not a real-time list")
        if name.startswith("광장 "):
            require(name in known, "unreviewed public room state")
        if name.startswith(("전화 ", "문자 ", "통신 ")):
            require(name in known, "unreviewed communication state")
        if name.startswith(("셸 키", "셸 명령 잠금")):
            require(name in known, "unreviewed shell key state")
        if phase3 and name.startswith("셸 경로"):
            require(name in known, "unreviewed shell path scratch state")
        if name in known:
            require(name not in records, "duplicate session-state record")
            records[name] = item
    require(set(records) == known, "required session-state record missing")
    for name, expected in scalars.items():
        item = records[name]
        value = item.get("value")
        require(item.get("variableType") == "variable"
                and type(value) is type(expected) and value == expected,
                "scalar does not match clean initial state")
    for name, values in lists.items():
        item = records[name]
        array = item.get("array")
        require(item.get("variableType") == "list" and isinstance(array, list)
                and len(array) == len(values),
                "list does not match clean initial state")
        for row, expected in zip(array, values, strict=True):
            require(isinstance(row, dict) and set(row) == {"data"}
                    and type(row["data"]) is type(expected) and row["data"] == expected,
                    "list contains non-seed content")


VFS_FIELDS = ("셸 FS 경로", "셸 FS 종류", "셸 FS 내용")


def vfs_columns(project):
    """Exactly one list record per VFS field, or VerificationError."""
    columns = {}
    for item in project["variables"]:
        name = item.get("name")
        if name in VFS_FIELDS:
            require(name not in columns, "duplicate VFS record")
            require(item.get("variableType") == "list" and isinstance(item.get("array"), list),
                    "VFS record is not a list")
            columns[name] = item["array"]
    require(set(columns) == set(VFS_FIELDS), "VFS record missing")
    return columns


def check_fresh_vfs(before, after):
    original, built = vfs_columns(before), vfs_columns(after)
    require(built == original and len({len(column) for column in built.values()}) == 1,
            "fresh VFS columns are changed or misaligned")


def verify(baseline, candidate, *, expected_sha256=None, phase3=False, followup=False,
           shell_lock=False, key_queue=False, comm_ui=False, public_room=False):
    comm_ui = comm_ui or public_room
    shell_lock = shell_lock or key_queue or comm_ui
    followup = followup or shell_lock
    phase3 = phase3 or followup
    pipeline = json.loads((ROOT / "patches/pipeline.json").read_text(encoding="utf-8"))
    require(ent_privacy.sha256_file(baseline) == pipeline["baseline"]["sha256"],
            "baseline SHA-256 mismatch")
    if phase3:
        require(expected_sha256 is not None, "Phase 3 requires an exact candidate SHA-256")
    if expected_sha256 is not None:
        require(re.fullmatch(r"[0-9a-f]{64}", expected_sha256) is not None,
                "expected SHA-256 must be lowercase hex")
        require(ent_privacy.sha256_file(candidate) == expected_sha256,
                "candidate SHA-256 mismatch")

    before = json.loads(ent_privacy.read_project_bytes(baseline))
    after = json.loads(ent_privacy.read_project_bytes(candidate))
    base_objects = {o["id"]: o for o in before["objects"]}
    final_objects = {o["id"]: o for o in after["objects"]}
    require(len(base_objects) == len(before["objects"]) and
            len(final_objects) == len(after["objects"]), "duplicate object ID")
    require(base_objects.keys() <= final_objects.keys(), "original object removed")
    require(before["scenes"] == after["scenes"], "scene records changed")
    changed_objects = set()
    for key, old in base_objects.items():
        new = final_objects[key]
        require({k: v for k, v in old.items() if k != "script"} == {
            k: v for k, v in new.items() if k != "script"
        }, "existing object attributes changed")
        if old["script"] != new["script"]:
            changed_objects.add(old["name"])
    require(changed_objects <= {
        "startButton", "{사용자}님, 반가워요!", "bg", "screen", "bg1", "ovlay",
        "keyb", "backButton1", "backButton2",
    } | ({"(1)엔트리봇"} if phase3 else set()) | ({"shell"} if shell_lock else set()) | ({"keyb"} if key_queue else set()), "unexpected modification of existing scripts")
    existing_functions = {f["id"]: f for f in before["functions"]}
    updated_functions = {f["id"]: f for f in after["functions"]}
    require(len(existing_functions) == len(before["functions"]) and
            len(updated_functions) == len(after["functions"]), "duplicate function ID")
    require(set(existing_functions) == set(updated_functions), "function set changed")
    allowed_functions = {"5o8w", "jdsg", "ytu9"} if phase3 else {"5o8w"}
    if shell_lock:
        allowed_functions = allowed_functions | {"fcgm"}
    require(all(func == updated_functions[key] for key, func in existing_functions.items()
                if key not in allowed_functions), "non-shell function changed")

    prior = ent_privacy.member_digest(baseline)
    built = ent_privacy.member_digest(candidate)
    require(prior["link_groups"] == built["link_groups"], "hardlink groups changed")
    require(prior["dirs"] <= built["dirs"], "original directory removed")
    require(all(built["content"].get(name) == digest
                for name, digest in prior["content"].items()), "original asset changed")
    ringtone = pipeline["ringtone"]
    added = {ringtone["file"]: ringtone["sha256"]} | (comm_ui_members() if comm_ui else {})
    require(built["content"].keys() - prior["content"].keys() == added.keys(),
            "unexpected added archive member")
    require(all(built["content"][name] == digest for name, digest in added.items()),
            "added archive member SHA-256 mismatch")
    if comm_ui:
        known_urls = {pic.get("fileurl") for o in before["objects"]
                      for pic in (o.get("sprite") or {}).get("pictures", [])} | set(added)
        require(all(pic.get("fileurl") in known_urls for o in after["objects"]
                    for pic in (o.get("sprite") or {}).get("pictures", [])),
                "picture refers to an unreviewed file")
    require(built["content"][ringtone["file"]] == ringtone["sha256"],
            "ringtone SHA-256 mismatch")
    catalog = json.loads((ROOT / "patches/_contacts.json").read_text(encoding="utf-8"))
    check_session_state(after, catalog, phase3=phase3, followup=followup, shell_lock=shell_lock,
                        key_queue=key_queue, comm_ui=comm_ui, public_room=public_room)
    if phase3:
        check_fresh_vfs(before, after)
        # Boot scratch list is retained for compatibility, but no session growth
        # should be carried into a newly generated candidate.
        original_scratch = [v for v in before["variables"] if v["id"] == "0scv"]
        built_scratch = [v for v in after["variables"] if v["id"] == "0scv"]
        require(len(original_scratch) == 1 and built_scratch == original_scratch,
                "boot scratch list differs from baseline")
    print("Original scenes, assets, unrelated scripts and clean session state verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--expected-sha256", help="Pin the exact reviewed candidate for delivery")
    parser.add_argument("--phase3", action="store_true", help="Accept the reviewed Phase 3 scope")
    parser.add_argument("--followup", action="store_true",
                        help="Accept the post-User-Test-2 follow-up scope (implies --phase3)")
    parser.add_argument("--shell-lock", action="store_true",
                        help="Accept the shell print lock scope, #42 (implies --followup)")
    parser.add_argument("--key-queue", action="store_true",
                        help="Accept the shell key queue scope, #42 (implies --shell-lock)")
    parser.add_argument("--comm-ui", action="store_true",
                        help="Accept the communication UI redesign scope (implies --shell-lock)")
    parser.add_argument("--public-room", action="store_true",
                        help="Accept the opt-in public room, one empty real-time list (implies --comm-ui)")
    args = parser.parse_args()
    try:
        verify(args.baseline, args.candidate, expected_sha256=args.expected_sha256, phase3=args.phase3,
               followup=args.followup, shell_lock=args.shell_lock, key_queue=args.key_queue,
               comm_ui=args.comm_ui, public_room=args.public_room)
    except VerificationError as error:
        parser.exit(1, f"error: {error}\n")
    except (OSError, ValueError, KeyError, TypeError, IndexError, ent_privacy.PrivacyError):
        parser.exit(1, "error: candidate verification failed; no input values displayed\n")
