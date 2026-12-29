"""창 UI: 앱 부품을 둥근 창 안에 맞추기 (사용자 요청 2026-12-28, WINDOW_SPEC §22).

window-demo 창 경계 검사(그림의 불투명한 부분 기준)에서 창 밖으로 나가거나 둥근 모서리를 덮은 부품 4개를 고친다.
원래 앱은 전체 화면용이라 배경이 무대보다 컸다(밖은 안 보이니 문제없었음). 창 안에서는 그대로 보인다.

- 배경 3개(설정 bg3, 전원 bg2, HGAI Background): 본문에서 사방 content_inset(3)만큼 안쪽에 맞는 크기로.
  3 이상이면 반지름 8의 둥근 모서리 바깥을 덮지 않는다(8·(1−1/√2) ≈ 2.34).
  bg2·HGAI Background는 크기가 고정(창 배율 비율로만 바뀜)이라 엔티티 크기를 바꾼다. bg3은 열 때 크기가 목표값
  (400 × 창 배율)으로 커지므로 그 400을 바꾼다. 엔트리 크기 = (너비 + 높이) / 2.
- 설정 longDock(아래에서 올라오는 판, 둥근 사각형 한 장): 창 아래로 84 넘쳤다. 같은 색·모서리의 짧은 그림
  (assets/window-round settings_sheet, build.py가 theme 값으로 그림)으로 바꾸고, 위 끝은 그대로 둔 채 멈추는
  y(−70)와 시작·닫힐 때 y(−230)를 새 높이에 맞춘다. 판 위의 아이콘 위치는 그대로.
2026-12-28: 설정 bg3·longDock은 예전 런처 화면이라 619가 지웠다 → 지금은 전원 bg2·HGAI Background만 맞춘다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import FLOAT, THEME  # noqa: E402

ID = "v047-window-round-fit"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 부품을 둥근 창 안에"

RND = THEME["window"]["rounded"]
INSET = RND["content_inset"]


def fit_scale(app: int, width: float, height: float) -> float:
    """본문(테두리 포함, _window.Frame 크기)에서 사방 INSET 안쪽에 들어가는 배율."""
    k = FLOAT[app][2]
    w, h = 2 * (240 * k + 2) - 2 * INSET, 2 * (135 * k + 2) - 2 * INSET
    return min(w / width, h / height)


def apply(ctx):
    # 고정 크기 배경: 크기만 바꾼다 (열 때 set_scale_size가 창 배율 비율로 유지)
    for app, name, size in ((7, "전원 bg2", (640, 360)), (5, "HGAI Background", (960, 540))):
        s = ctx.object("home", name)
        e = s.owner["entity"]
        ctx.expect((e["width"], e["height"]) == size, f"{name}: 그림 크기가 예상과 다름")
        k = fit_scale(app, *size)
        e.update(scaleX=k, scaleY=k)
        ctx.touch(s, "entity", s.owner["id"], f"배율 {k:.4f} (창 안 {INSET})")

    # 설정 bg3·longDock(예전 런처 화면)은 619가 지웠다 (2026-12-28). 그 맞춤은 뺐다.
