"""전화 단계 (#22): 로컬 상태 변수·통화 기록 리스트·신호 추가.

docs/COMMUNICATIONS_ENTRY.md §2의 데이터 모델. 모두 로컬(비클라우드·비실시간)이고 사용자 데이터가 없다.
UI 오브젝트(210)와 스레드(220)는 이 단계의 이름을 쓴다. 상태 계약은 Codex PR #24.
"""

ID = "phone-state"
ISSUE = 22
TITLE = "전화 앱 로컬 상태·기록·신호"

VARIABLES = [            # (이름, 초기값)
    ("전화 상태", "idle"),   # idle / outgoing / incoming / connected
    ("전화 상대", ""),       # 연락처 키 (#28)
    ("전화 방향", ""),       # outgoing / incoming
    ("전화 시작 시각", 0),   # get_project_timer_value() 기준
    ("전화 키패드", ""),     # 최대 12자
    ("전화 음악 재개", 0),   # 울림·통화 전에 음악이 재생 중이었으면 1
]
LISTS = ["전화 기록 상대", "전화 기록 방향", "전화 기록 결과", "전화 기록 시간"]   # 상한 20 (220에서)
SIGNALS = ["전화 수신", "전화 상대 수락", "전화 종료"]
VAR_TEMPLATE = "디버그 모드"   # 로컬 전역 숫자 변수, 숨김
LIST_TEMPLATE = "입력 버퍼"    # 로컬 전역 리스트


def apply(ctx):
    for name, value in VARIABLES:
        ctx.add_variable(VAR_TEMPLATE, name, value)
    for name in LISTS:
        ctx.add_list(LIST_TEMPLATE, name, [])
    for name in SIGNALS:
        ctx.add_message(name)
