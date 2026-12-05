"""문자 단계 (#23): 로컬 메시지 리스트·선택 상태·신호 추가.

docs/COMMUNICATIONS_ENTRY.md §2의 데이터 모델. 모두 로컬(비클라우드·비실시간)이다.
초기 메시지는 가상 연락처(#28 `sim-info`)가 보낸 가상 시스템 안내 1개뿐이다. 사용자 데이터는 없다.
UI(310)·스레드(320)는 이 이름을 쓴다. 상태 계약은 Codex PR #25.
"""

ID = "messages-state"
ISSUE = 23
TITLE = "문자 앱 로컬 메시지·선택 상태·신호"

WELCOME = "HigraOS 메시지에 오신 것을 환영합니다. 이 대화는 기기 안에서만 동작하는 가상 메시지입니다."
VARIABLES = [
    ("문자 선택 상대", ""),   # 연락처 키. close() 때 ""
    ("문자 다음 ID", 2),
    ("문자 입력 열림", ""),   # ask_and_wait 중복 방지 (#29 패턴)
]
LISTS = {                     # 평행 리스트, 상한 100개·본문 100자 (320에서)
    "문자 ID": [1],
    "문자 상대": ["sim-info"],
    "문자 보낸 쪽": ["system"],
    "문자 본문": [WELCOME],
    "문자 시각": [0],
    "문자 읽음": [0],
}
SIGNALS = ["문자 도착", "문자 대화 열기", "문자 대화 닫기"]
VAR_TEMPLATE = "디버그 모드"
LIST_TEMPLATE = "입력 버퍼"


def apply(ctx):
    ctx.expect(len(WELCOME) <= 100, "초기 메시지가 100자를 넘음")
    for name, value in VARIABLES:
        ctx.add_variable(VAR_TEMPLATE, name, value)
    for name, items in LISTS.items():
        ctx.add_list(LIST_TEMPLATE, name, items)
    ctx.expect(len({len(v) for v in LISTS.values()}) == 1, "평행 리스트 길이가 다름")
    for name in SIGNALS:
        ctx.add_message(name)
