"""창 UI: 독을 작게, 화면 아래쪽 띠로 (사용자 요청 2026-12-28).

Tess 실행(WINDOW_SPEC §19)에서 독(414×86, 무대 높이의 32%)이 창 아래쪽을 가렸다. 참고 프로젝트들의 독·작업
표시줄은 무대 맨 아래 y −115…−130에 높이 22–25(무대의 8–9%), 아이콘 15–18, 간격 22 정도였다(수치만 참고,
코드·그림은 가져오지 않음). 독 그림과 아이콘 그림은 그대로 두고 비율만 K배로 줄인다.

- 독·아이콘 5개: 크기 ×K, 아이콘 x ×K(독 가운데 기준), y는 DOCK_Y.
- 아이콘 스크립트의 숫자: 누르는 동안 크기 40 → 40K, 평소 크기 60 → 60K, 들어오기·박자 흔들림의 기준 y
  (−80, −80.0, −80.45) → DOCK_Y(+ 원래 차이×K), 박자 흔들림 폭(음악 박자 세기에 곱하는 수) ×K.
  아래에서 올라오는 시작 y −170은 그대로(무대 밖).
- 열기·닫기 애니메이션(609)은 아이콘의 지금 좌표·크기를 읽으므로 바꿀 것 없음.
UI 리모델링 때 바꾸기 쉽게 수치는 위 상수 두 개로만 정한다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import THEME  # noqa: E402

ID = "v047-window-dock-compact"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 작은 독"

K = THEME["dock"]["scale"]     # theme.json. 0.42: 독 414×86 → 약 174×36, 아이콘 60 → 25
DOCK_Y = THEME["dock"]["y"]    # −113: 독 아래 끝 ≈ −131 (무대 아래 끝 −135)
OLD_Y = -80.0
ICONS = ["callIcon", "mesgIcon", "shellIcon", "moreIcon", "powerIcon"]
BEAT_VAR = "음악 박자 세기"


def _fmt(v: float) -> str:
    return f"{round(v, 3):g}"


def apply(ctx):
    from ent_patch import iter_blocks

    dock = ctx.object("home", "dock").owner["entity"]
    ctx.expect(abs(dock["y"] - OLD_Y) < 0.01 and abs(dock["x"]) < 0.01, "독 위치가 예상과 다름")
    dock.update(y=DOCK_Y, scaleX=dock["scaleX"] * K, scaleY=dock["scaleY"] * K)
    ctx.touch(ctx.object("home", "dock"), "entity", ctx.object("home", "dock").owner["id"], f"scale ×{K}, y {DOCK_Y}")

    beat = ctx.variable(BEAT_VAR)["id"]
    new_y = lambda y: DOCK_Y + (y - OLD_Y) * K  # noqa: E731
    for name in ICONS:
        s = ctx.object("home", name)
        e = s.owner["entity"]
        ctx.expect(abs(e["y"] - OLD_Y) < 0.5, f"{name}: y가 예상과 다름")
        e.update(x=round(e["x"] * K, 2), y=round(new_y(e["y"]), 2), scaleX=e["scaleX"] * K, scaleY=e["scaleY"] * K)
        counts = {"size": 0, "press": 0, "y": 0, "beat": 0}
        for th in s.threads:
            for blk, _, _ in iter_blocks(th):
                params = blk.get("params") or []
                # 박자 흔들림 폭: calc(get(음악 박자 세기) × 수)
                if blk["type"] == "calc_basic" and len(params) >= 3 and params[1] == "MULTI":
                    a, c = params[0], params[2]
                    if isinstance(a, dict) and a.get("type") == "get_variable" and a["params"][0] == beat \
                            and isinstance(c, dict) and c.get("type") == "number":
                        c["params"][0] = _fmt(float(c["params"][0]) * K)
                        counts["beat"] += 1
                for prm in params:
                    if not isinstance(prm, dict) or prm.get("type") != "number":
                        continue
                    v = str(prm["params"][0])
                    if v == "60":
                        prm["params"][0] = _fmt(60 * K); counts["size"] += 1  # noqa: E702
                    elif v == "40":
                        prm["params"][0] = _fmt(40 * K); counts["press"] += 1  # noqa: E702
                    elif v in ("-80", "-80.0", "-80.45"):
                        prm["params"][0] = _fmt(new_y(float(v))); counts["y"] += 1  # noqa: E702
        ctx.expect(counts == {"size": 1, "press": 1, "y": 3, "beat": 1}, f"{name}: 바꾼 수 {counts}")
        ctx.touch(s, "set_param", s.owner["id"], f"dock ×{K}: {counts}")
