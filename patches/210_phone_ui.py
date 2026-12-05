"""Add phone controls using HigraOS's existing text-box design."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
from _communications import label

ID = "phone-ui"
ISSUE = 22
TITLE = "Native phone controls"


def apply(ctx):
    def draw(name, text, x, y, width=58, button=True):
        label(ctx, "call", name, text, x, y, width=width, button=button, overlay="opclAnim1")

    draw("전화 제목", "전화", 0, 113, 200, False)
    ring = ctx.object("call", "전화 제목").owner["sprite"]
    ring["sounds"] = [{
        "duration": 3.9, "ext": ".mp3", "id": ctx.new_id(),
        "filename": "b974b67cmlwc92ct0006a2c943544mdp",
        "name": "HG Incoming Call (1).mp3",
        "fileurl": "temp/b9/74/sound/b974b67cmlwc92ct0006a2c943544mdp.mp3",
    }]
    draw("전화 상태 표시", "", 0, 87, 330, False)
    draw("전화 최근 표시", "", 0, -107, 330, False)
    for i, key in enumerate("123456789⌫0×"):
        draw(f"전화 키 {key}", key, -62 + i % 3 * 62, 54 - i // 3 * 27)
    draw("전화 발신 버튼", "발신", -160, 54, 88)
    draw("전화 수신 버튼", "가상 수신", -160, 18, 88)
    draw("전화 받기 버튼", "받기", 160, 54, 88)
    draw("전화 종료 버튼", "거절 / 종료", 160, 18, 88)
    draw("전화 상대 1", "", -68, -72, 126)
    draw("전화 상대 2", "", 68, -72, 126)
