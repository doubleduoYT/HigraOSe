"""Add conversation controls and a native message bubble."""
from _communications import label

ID = "messages-ui"
ISSUE = 23
TITLE = "Native local message panel"


def apply(ctx):
    def draw(name, text, x, y, width, button=False, multiline=False):
        label(ctx, "mesg", name, text, x, y, width=width, button=button,
              multiline=multiline, overlay="opclAnim2")

    draw("문자 제목", "문자", 0, 113, 200)
    draw("문자 상대 1", "", -95, 81, 150, True)
    draw("문자 상대 2", "", 95, 81, 150, True)
    draw("문자 상태 표시", "대화를 선택하세요", 0, 51, 340)
    draw("문자 말풍선", "", 0, 5, 325, False, True)
    for name, text, x, y in (
        ("이전", "이전", -153, -58), ("다음", "다음", -52, -58),
        ("작성", "작성", 50, -58), ("삭제", "삭제", 150, -58),
        ("닫기", "목록", -80, -96), ("수신", "가상 도착", 80, -96),
    ):
        draw(f"문자 {name} 버튼", text, x, y, 90, True)
