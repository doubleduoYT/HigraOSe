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
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import FLOAT, ROUND_MANIFEST, THEME  # noqa: E402

ID = "v047-window-round-fit"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 부품을 둥근 창 안에"

RND = THEME["window"]["rounded"]
INSET = RND["content_inset"]
SHEET = RND["settings_sheet"]
SHEET_STOP, SHEET_START = -70, -230   # longDock 원래 멈춤·시작 y (창 배율 단위)
SHEET_BOTTOM_GAP = 3                  # 판 아래 끝과 본문 아래 끝 사이


def fit_scale(app: int, width: float, height: float) -> float:
    """본문(테두리 포함, _window.Frame 크기)에서 사방 INSET 안쪽에 들어가는 배율."""
    k = FLOAT[app][2]
    w, h = 2 * (240 * k + 2) - 2 * INSET, 2 * (135 * k + 2) - 2 * INSET
    return min(w / width, h / height)


def _num(block) -> float | None:
    if isinstance(block, dict) and block.get("type") in ("number", "text"):
        try:
            return float(block["params"][0])
        except (TypeError, ValueError):
            return None
    return None


def _set_num(block, value: float) -> None:
    block["params"][0] = f"{round(value, 3):g}"


def _numbers(ctx, script, old: float) -> list[dict]:
    from ent_patch import iter_blocks
    return [blk for th in script.threads for blk, _, _ in iter_blocks(th) if _num(blk) == old]


def apply(ctx):
    # 고정 크기 배경: 크기만 바꾼다 (열 때 set_scale_size가 창 배율 비율로 유지)
    for app, name, size in ((7, "전원 bg2", (640, 360)), (5, "HGAI Background", (960, 540))):
        s = ctx.object("home", name)
        e = s.owner["entity"]
        ctx.expect((e["width"], e["height"]) == size, f"{name}: 그림 크기가 예상과 다름")
        k = fit_scale(app, *size)
        e.update(scaleX=k, scaleY=k)
        ctx.touch(s, "entity", s.owner["id"], f"배율 {k:.4f} (창 안 {INSET})")

    # 설정 bg3: 열 때 커지는 목표 크기 400 → 창 안에 맞는 값
    s = ctx.object("home", "설정 bg3")
    e = s.owner["entity"]
    ctx.expect((e["width"], e["height"]) == (640, 360), "설정 bg3: 그림 크기가 예상과 다름")
    k6 = FLOAT[6][2]
    target = fit_scale(6, 640, 360) * (640 + 360) / 2 / k6
    found = _numbers(ctx, s, 400)
    ctx.expect(len(found) == 1, f"설정 bg3: 목표 크기 400이 {len(found)}개")
    _set_num(found[0], int(target))  # 내림: 넘치지 않게
    e.update(scaleX=int(target) * k6 * 2 / 1000, scaleY=int(target) * k6 * 2 / 1000)
    ctx.touch(s, "script", s.owner["id"], f"목표 크기 400 → {int(target)}")

    # 설정 longDock: 짧은 그림으로 바꾸고 멈춤·시작 y를 맞춘다
    s = ctx.object("home", "설정 longDock")
    obj, e = s.owner, s.owner["entity"]
    ctx.expect((e["width"], e["height"]) == (960, 920), "설정 longDock: 그림 크기가 예상과 다름")
    unit = e["scaleY"] / k6                      # 창 배율 1일 때 그림 1픽셀의 무대 크기
    top = SHEET_STOP + e["height"] / 2 * unit    # 판 위 끝 (창 가운데 기준, 창 배율 단위)
    half = SHEET["height"] / 2 * unit
    stop = top - half
    bottom_limit = -(135 + 2 / k6) + SHEET_BOTTOM_GAP
    ctx.expect(stop - half >= bottom_limit - 0.01, f"settings_sheet 높이 {SHEET['height']}가 창보다 김")
    ctx.expect(SHEET["width"] == e["width"], "settings_sheet 너비는 원래 그림과 같아야 함")
    stop_n, start_n = round(stop, 1), round(stop + SHEET_START - SHEET_STOP, 1)
    stops, starts = _numbers(ctx, s, SHEET_STOP), _numbers(ctx, s, SHEET_START)
    ctx.expect(len(stops) == 2 and len(starts) == 2, f"longDock 숫자 개수 다름: {len(stops)}, {len(starts)}")
    for blk in stops:
        _set_num(blk, stop_n)
    for blk in starts:
        _set_num(blk, start_n)
    spec = json.loads(ROUND_MANIFEST.read_text(encoding="utf-8"))["pictures"]["settings_sheet"]
    import copy
    from ent_patch import picture_paths
    source = next(p for p in obj["sprite"]["pictures"] if p["id"] == obj.get("selectedPictureId"))
    pic = copy.deepcopy(source)
    pic.update(id=ctx.new_id(), name="settings_sheet", filename=spec["filename"],
               fileurl=picture_paths(spec["filename"])[0], imageType="png")
    pic["dimension"].update(width=spec["width"], height=spec["height"])
    obj["sprite"]["pictures"] = [pic]
    obj["selectedPictureId"] = pic["id"]
    e.update(width=spec["width"], height=spec["height"], regX=spec["width"] / 2, regY=spec["height"] / 2,
             y=FLOAT[6][1] + stop_n * k6)
    ctx.touch(s, "script", obj["id"], f"그림 settings_sheet {spec['width']}×{spec['height']}, 멈춤 y {stop_n}, 시작 {start_n}")
