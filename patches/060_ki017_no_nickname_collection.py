"""KI-017 / #19 (동작 패치): 닉네임 자동 수집과 불필요한 클라우드 기록 끄기.

welcome › startButton T2가 시작 버튼을 누를 때마다 로그인 사용자 닉네임을 클라우드 리스트
`accList`에 추가한다. v0.4.3e에서 클라우드에 쓰는 블록은 이것뿐이고, `accList`를 읽어서
쓰는 곳도 없다 (정적). 이 `_if` 블록 하나를 지운다.

- welcome 화면의 "{닉네임}님, 반가워요!" 표시는 그대로 둔다 (화면에만 쓰고 저장하지 않음).
- 리스트 `accList` 자체(정의)는 남긴다. 값은 정리본에서 이미 비어 있다. 정의 삭제는 구조 변경이라 DoubDu 결정.
"""

ID = "ki017-no-nickname-collection"
ISSUE = 19
TITLE = "닉네임을 클라우드 accList에 자동 추가하지 않음"

COLLECT_IF = "rk4mfn3g"


def apply(ctx):
    from ent_patch import iter_blocks  # noqa: E402

    acc = ctx.variable("accList")
    # 원본에서는 클라우드 리스트, 정리본(cloud: local)에서는 로컬 리스트다. 어느 쪽이든 쓰기 블록을 지운다.
    ctx.expect(acc.get("variableType") == "list", "accList가 리스트가 아님")

    block, _, _, s = ctx.find(COLLECT_IF, "_if")
    ctx.expect(s.label == "welcome › startButton", "수집 블록 위치가 다름")
    body = block["statements"][0]
    ctx.expect(len(body) == 1 and body[0]["type"] == "add_value_to_list" and body[0]["params"][1] == acc["id"],
               "수집 블록 본문이 accList 추가가 아님")
    ctx.expect(body[0]["params"][0]["type"] == "get_nickname", "추가하는 값이 닉네임이 아님")

    # accList에 쓰는 블록이 이것 말고 없어야 한다 (있으면 이 패치로는 부족)
    writers = []
    for sc in ctx.scripts:
        for th in sc.threads:
            for b, _, _ in iter_blocks(th):
                if b["type"] in ("add_value_to_list", "insert_value_to_list", "change_value_list_index",
                                 "remove_value_from_list") and acc["id"] in b["params"]:
                    writers.append(b["id"])
    ctx.expect(writers == [body[0]["id"]], f"accList에 쓰는 블록이 {len(writers)}개")
    ctx.remove(COLLECT_IF, "_if")
