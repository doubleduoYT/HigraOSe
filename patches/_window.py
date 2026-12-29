"""창 UI 공용 코드 (docs/WINDOW_SPEC.md). 패치 모듈이 아니다(이름이 _로 시작).

- 상태·신호 만들기 (§3·§4), 창 관리자 스레드 (§5), 앱 내용 변환 (§6), 창 부품 스레드.
- 블록은 _communications.Blocks로 프로젝트의 기존 블록을 복제해 만든다. v0.4.7e에 없는 종류
  (change_object_index)는 patches/v0.4.7e/templates.json(HG OS 2 v2.0.6의 블록 형식)에서 복제한다.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _communications import Blocks  # noqa: E402

APPS = {1: "셸", 2: "음악", 3: "전화", 4: "문자", 5: "HGAI", 6: "설정", 7: "전원", 8: "계산기", 9: "시계", 10: "메모",
        11: "파일", 12: "날씨"}  # 8–10: 618, 11: 623, 12: 624
APP_SCENES = {"shell": 1, "music": 2, "call": 3, "mesg": 4, "hgai1": 5, "hgai2": 5, "hgai3": 5,
              "hgai4": 5, "hgai5": 5, "hgai6": 5, "more": 6, "powermenu": 7, "calc": 8, "clock": 9, "notes": 10, "files": 11, "weather": 12}
# 디자인 값은 v0.4.7e/theme.json 한곳에 둔다 (docs/THEME.md). 창 자리: (원점 x, 원점 y, 배율), 무대 480×270.
THEME_PATH = Path(__file__).parent / "v0.4.7e" / "theme.json"


def load_theme(path: Path = THEME_PATH) -> dict:
    theme = json.loads(path.read_text(encoding="utf-8"))
    win = theme["window"]
    missing = [k for k in ("float", "title_h", "title_font_size", "button_w", "min_offset", "close_offset",
                           "fullscreen_close", "colors") if k not in win]
    if missing or sorted(map(int, win["float"])) != sorted(APPS):
        raise ValueError(f"theme.json window 값이 모자람: {missing or 'float'}")
    return theme


THEME = load_theme()
FLOAT = {int(k): tuple(v) for k, v in THEME["window"]["float"].items()}
KEEP_SCENES = ("boot", "welcome", "lock", "poweroff")
FRAME_TEMPLATE = ("call", "전화 수신 버튼")  # 배경색 있는 글상자 (UT3 phone-ui가 만든 버튼)
TITLE_H = THEME["window"]["title_h"]
COLORS = THEME["window"]["colors"]
FONT = THEME["font"]

LISTS = ("창 열림", "창 x", "창 y", "창 배율", "창 층", "창 세대", "창 최대")  # 창 최대: 1이면 전체 화면으로 연 창(617)
VARS = ("활성 창", "창 대상", "창 층 대상", "창 층 i", "창 층 최대", "창 이동 대상", "창 이동 dx", "창 이동 dy",
        "창 모드", "드래그 dx", "드래그 dy", "드래그 x", "드래그 y", "창 관리 중", "시작 창", "제목 누른 창", "제목 누른 시각",
        "창 최대화 중", "창 애니 건너뛰기")  # 620: 최대화 중이면 닫기 애니 안 함, 아이콘 열기 애니가 이미 돌았으면 복원 애니 안 함
GLOBAL_MSGS = ("창 층 올리기", "창 보이기", "창 이동", "창 애니 사라짐")
PER_APP_MSGS = ("창 열기", "창 닫기", "창 최소화", "창 앞으로", "앱 열기", "앱 닫기", "창 최대화",
                "창 최대화 애니", "창 최소화 애니", "창 복원 애니")  # 애니: 620이 opclAnim에서 받는다 (받는 곳 없으면 바로 지나감)
VAR_TEMPLATE, LIST_TEMPLATE = "디버그 모드", "입력 버퍼"
LAYER_TOP = 9
OFFSTAGE = 1000  # 최소화: 창 원점을 무대 밖으로 옮긴다 (앱은 계속 돈다)


class WBlocks(Blocks):
    """블록 템플릿: 프로젝트에서 처음 나오는 같은 종류 블록 (바깥 블록만 복사, 자식은 새로 만든다)."""

    def block(self, kind, *params, bodies=()):
        from ent_patch import iter_blocks

        if kind not in self.templates:
            # _communications의 고정 템플릿 ID는 v0.4.3e 기준이라 v0.4.7e에 없을 수 있다. 같은 종류의 첫 블록을 쓴다.
            template = next((blk for script in self.ctx.scripts for thread in script.threads
                             for blk, _, _ in iter_blocks(thread) if blk["type"] == kind), None)
            self.ctx.expect(template is not None, f"{kind} 템플릿이 프로젝트에 없음")
            self.templates[kind] = template
        template = self.templates[kind]
        self.ctx.expect(len(template["params"]) == len(params), f"{kind} 파라미터 형태가 다름")
        blk = dict(template)
        blk.update(id=self.ctx.new_id(), params=list(params), statements=list(bodies))
        return blk


def msg_name(kind: str, app: int) -> str:
    return f"{kind} {app}"


class Window:
    def __init__(self, ctx):
        self.ctx = ctx
        self.b = WBlocks(ctx)
        self._front = None

    # ---- 상태 -------------------------------------------------------------
    def ensure_state(self) -> None:
        """§3·§4 이름을 만든다. 이미 있으면 그대로 둔다(단계마다 불러도 됨)."""
        names = {v["name"] for v in self.ctx.project["variables"]}
        for name in LISTS:
            if name not in names:
                self.ctx.add_list(LIST_TEMPLATE, name, [0] * len(APPS))
        for name in VARS:
            if name not in names:
                self.ctx.add_variable(VAR_TEMPLATE, name, 0)
        have = {m["name"] for m in self.ctx.project.get("messages") or []}
        for name in GLOBAL_MSGS + tuple(msg_name(k, a) for k in PER_APP_MSGS for a in APPS):
            if name not in have:
                self.ctx.add_message(name)

    def msg(self, kind: str, app: int | None = None) -> str:
        return self.ctx.message_id(kind if app is None else msg_name(kind, app))

    # ---- 블록 조각 ---------------------------------------------------------
    def list_id(self, name: str) -> str:
        v = self.ctx.variable(name)
        self.ctx.expect(v["variableType"] == "list", f"'{name}'이 리스트가 아님")
        return v["id"]

    def item(self, name: str, app) -> dict:
        return self.b.block("value_of_index_from_list", None, self.list_id(name), None, self.b.atom(app), None)

    def set_item(self, name: str, app, value) -> dict:
        return self.b.block("change_value_list_index", self.list_id(name), self.b.atom(app), self.b.atom(value), None)

    def full(self, app: int) -> dict:
        """이 창을 전체 화면으로 여는가: 창 모드 1(모바일·태블릿) 또는 창 최대[app] = 1 (617 최대화)."""
        return self.b.either(self.b.state("창 모드", 1), self.b.compare(self.item("창 최대", app), "EQUAL", 1))

    def is_open(self, app: int) -> dict:
        """열림 또는 최소화 (창 열림 > 0). 앱 안 반복은 이 동안 계속 돈다."""
        return self.b.compare(self.item("창 열림", app), "GREATER", 0)

    def state_is(self, app: int, value: int) -> dict:
        return self.b.compare(self.item("창 열림", app), "EQUAL", value)

    def shift(self, app: int, dx) -> list[dict]:
        """창 원점을 dx만큼 옮기고 모든 부품을 같이 옮긴다 (관리자 잠금 안에서만)."""
        b = self.b
        return [self.set_item("창 x", app, b.calc(self.item("창 x", app), "PLUS", dx)),
                b.set("창 이동 대상", app), b.set("창 이동 dx", dx), b.set("창 이동 dy", 0),
                self.cast("창 이동", wait=True)]

    def cast(self, kind: str, app: int | None = None, wait: bool = False) -> dict:
        return self.b.block("message_cast_wait" if wait else "message_cast", self.msg(kind, app), None)

    def on(self, kind: str, app: int | None = None) -> dict:
        return self.b.block("when_message_cast", None, self.msg(kind, app))

    def front(self) -> dict:
        if self._front is None:
            self._front = extra_template("change_object_index")
        blk = copy.deepcopy(self._front)
        blk.update(id=self.ctx.new_id(), params=["FRONT", None], statements=[])
        return blk

    def delete_clone(self) -> dict:
        blk = copy.deepcopy(extra_template("delete_clone"))
        blk.update(id=self.ctx.new_id(), statements=[])
        return blk

    def clone_cleanup(self, app: int) -> list[dict]:
        """복제본이 있는 부품: 앱 닫기 때 복제본을 지운다 (EntryJS delete_clone은 원본에서는 아무것도 안 함)."""
        return [self.on("앱 닫기", app), self.delete_clone()]

    def open_pending(self, app: int) -> list[dict]:
        """다른 장면에서 이 앱을 열려고 home으로 올 때: `시작 창 = app` 후 장면 시작(home)."""
        b = self.b
        return [b.guard(b.state("시작 창", app), b.set("시작 창", 0), self.cast("창 열기", app))]

    def request_open(self, app: int) -> list[dict]:
        """home 밖에서 창 열기: 시작 창을 적고 home으로."""
        return [self.b.set("시작 창", app), self.b.block("start_scene", self.ctx_scene("home"), None)]

    def ctx_scene(self, name: str) -> str:
        return next(sid for sid, n in self.ctx.scenes.items() if n == name)

    def origin(self, axis: str, app: int) -> dict:
        return self.item("창 x" if axis == "x" else "창 y", app)

    def to_stage(self, axis: str, app: int, local) -> dict:
        """창 안 좌표 → 무대 좌표: 원점 + 배율 × 값."""
        return self.b.calc(self.origin(axis, app), "PLUS", self.b.calc(self.item("창 배율", app), "MULTI", local))

    def to_local(self, axis: str, app: int, stage) -> dict:
        return self.b.calc(self.b.calc(stage, "MINUS", self.origin(axis, app)), "DIVIDE", self.item("창 배율", app))

    def scaled(self, app: int, value) -> dict:
        return self.b.calc(self.item("창 배율", app), "MULTI", value)

    def unscaled(self, app: int, value) -> dict:
        return self.b.calc(value, "DIVIDE", self.item("창 배율", app))

    def focus(self, app: int) -> list[dict]:
        return [self.cast("창 앞으로", app)]

    # ---- 부품 스레드 --------------------------------------------------------
    def part_threads(self, app: int, layer: float, *, move: bool = True, close_hides: bool = True) -> list[list[dict]]:
        """모든 창 부품에 붙는 받기 스레드: 층 올리기, 창 이동, 앱 닫기(숨김)."""
        b = self.b
        threads = [[self.on("창 층 올리기"),
                    b.guard(b.both(b.state("창 대상", app), b.compare(b.get("창 층 대상"), "EQUAL", str(layer))),
                            self.front())]]
        if move:
            threads.append([self.on("창 이동"),
                            b.guard(b.state("창 이동 대상", app),
                                    b.block("move_x", b.get("창 이동 dx"), None),
                                    b.block("move_y", b.get("창 이동 dy"), None))])
        if close_hides:
            threads.append([self.on("앱 닫기", app), b.block("hide", None)])
        return threads

    def add_first(self, script, thread: list[dict]) -> None:
        """스레드를 오브젝트의 맨 앞에 넣는다. 같은 신호를 받는 다른 스레드보다 먼저 실행된다(EntryJS: 등록 순서)."""
        self.ctx.add_thread(script, thread)
        script.threads.insert(0, script.threads.pop())

    def placement(self, app: int, entity: dict, size_now: float) -> list[dict]:
        """앱 열기 때 원래 장면의 위치·크기·보이기를 창 좌표로 다시 놓는 스레드."""
        b = self.b
        # 크기는 "지금 크기 × (새 배율 / 지난번 배율)"로 바꾼다. 파일의 너비·높이로 크기를 정하면 글을 바꾼 글상자
        # (줄바꿈 없는 글상자는 글에 맞춰 너비가 바뀜)나 모양을 바꾼 스프라이트가 엉뚱한 크기가 된다(런타임 확인).
        # size_now는 쓰지 않는다(호출 모양 유지). 지난번 배율의 처음 값은 옮길 때 곱한 떠 있는 창 배율.
        last = self.ctx.add_variable(VAR_TEMPLATE, f"_창크기 {app}-{self.ctx.new_id()}", FLOAT[app][2])["name"]
        size_self = b.block("coordinate_object", None, "self", None, "size")
        ratio = b.calc(self.item("창 배율", app), "DIVIDE", b.get(last))
        body = [b.block("locate_xy", self.to_stage("x", app, b.number(_num(entity["x"]))),
                        self.to_stage("y", app, b.number(_num(entity["y"]))), None),
                b.block("set_scale_size", b.calc(size_self, "MULTI", ratio), None),
                b.set(last, self.item("창 배율", app)),
                b.block("show" if entity.get("visible", True) else "hide", None)]
        return [self.on("앱 열기", app)] + body

    # ---- 앱 내용 변환 (§6) ----------------------------------------------------
    def transform(self, script, app: int, same_app: set[str], scene_ids: dict[str, str],
                  windowed: set[int] | None = None, *, start_head: str | None = None,
                  scene_repl: dict | None = None) -> dict:
        """start_head: 장면 시작을 바꿀 신호 이름(기본 `앱 열기 app`). scene_repl: {장면 ID: () -> 블록 목록},
        그 장면으로 가는 블록을 대신할 것(여러 쪽 앱의 쪽 이동 등). 기본 규칙보다 먼저 본다."""
        """script(옮긴 앱 오브젝트)의 모든 스레드를 §6 규칙으로 바꾼다. 바꾼 개수를 돌려준다."""
        from ent_patch import iter_blocks

        b = self.b
        stats = {"scene_start": 0, "repeat_inf": 0, "start_scene": 0, "coord_write": 0, "coord_read": 0,
                 "size": 0, "input_guard": 0, "click_focus": 0}
        home = scene_ids["home"]
        app_of_scene = {scene_ids[n]: a for n, a in APP_SCENES.items() if n in scene_ids}
        keep = {scene_ids[n] for n in KEEP_SCENES if n in scene_ids}
        new_threads = []
        for th in script.threads:
            if not th:
                new_threads.append(th)
                continue
            # 1) 읽기 감싸기: 원래 블록만 모은 뒤 바꾼다 (새로 만든 블록을 다시 감싸지 않게)
            reads = []
            for blk, _, _ in iter_blocks(th):
                for j, prm in enumerate(blk.get("params") or []):
                    if not isinstance(prm, dict):
                        continue
                    t = prm.get("type")
                    if t == "coordinate_object" and prm["params"][3] in ("x", "y", "size") and \
                            (prm["params"][1] == "self" or prm["params"][1] in same_app):
                        reads.append((blk, j, prm, prm["params"][3]))
                    elif t == "coordinate_mouse" and prm["params"][1] in ("x", "y"):
                        reads.append((blk, j, prm, "mouse_" + prm["params"][1]))
            writes = [blk for blk, _, _ in iter_blocks(th)
                      if blk["type"] in ("locate_x", "locate_y", "locate_xy", "locate_xy_time",
                                         "move_x", "move_y", "set_scale_size", "change_scale_size")]
            for blk, j, prm, kind in reads:
                if kind == "size":
                    blk["params"][j] = self.unscaled(app, prm)
                else:
                    blk["params"][j] = self.to_local(kind[-1], app, prm)
                stats["coord_read"] += 1
            # 2) 쓰기 감싸기
            for blk in writes:
                t, ps = blk["type"], blk["params"]
                if t == "locate_x":
                    ps[0] = self.to_stage("x", app, ps[0])
                elif t == "locate_y":
                    ps[0] = self.to_stage("y", app, ps[0])
                elif t == "locate_xy":
                    ps[0], ps[1] = self.to_stage("x", app, ps[0]), self.to_stage("y", app, ps[1])
                elif t == "locate_xy_time":
                    ps[1], ps[2] = self.to_stage("x", app, ps[1]), self.to_stage("y", app, ps[2])
                elif t in ("move_x", "move_y", "change_scale_size", "set_scale_size"):
                    ps[0] = self.scaled(app, ps[0])
                stats["size" if "scale" in t else "coord_write"] += 1
            # 3) 장면 이동 바꾸기
            for blk, lst, i in list(iter_blocks(th)):
                if blk["type"] != "start_scene" or lst is None:
                    continue
                target = blk["params"][0]
                k = next(n for n, x in enumerate(lst) if x is blk)
                prev = lst[k - 1] if k > 0 else None
                start_var = self.ctx.variable("시작 창")["id"] if any(
                    v["name"] == "시작 창" for v in self.ctx.project["variables"]) else None
                if scene_repl and target in scene_repl:
                    repl = scene_repl[target]()
                elif target == home and prev is not None and prev["type"] == "set_variable" and \
                        prev["params"][0] == start_var:
                    # request_open(…)으로 바꿔 둔 곳이 창 안으로 들어옴: home으로 가지 않고 바로 연다
                    value = prev["params"][1]
                    other = int(float(value["params"][0])) if isinstance(value, dict) else int(float(value))
                    lst[k - 1:k + 1] = [b.block("hide", None), self.cast("창 열기", other)]
                    stats["start_scene"] += 1
                    continue
                elif target == home:
                    repl = [self.cast("창 닫기", app)]
                elif target in app_of_scene and target not in keep and \
                        (windowed is None or app_of_scene[target] in windowed):
                    repl = [self.cast("창 열기", app_of_scene[target])]
                else:
                    continue
                lst[k:k + 1] = repl
                stats["start_scene"] += 1
            # 4) 끝나는 반복 (세대 확인)
            loops = [(blk, lst) for blk, lst, _ in iter_blocks(th) if blk["type"] == "repeat_inf" and lst is not None]
            gen_var = None
            if loops:
                gen_var = self.ctx.add_variable(VAR_TEMPLATE, f"_창세대 {app}-{self.ctx.new_id()}", 0)["name"]
                for blk, lst in loops:
                    cond = b.both(self.is_open(app), b.compare(self.item("창 세대", app), "EQUAL", b.get(gen_var)))
                    nb = b.block("repeat_while_true", cond, "while", None, bodies=(blk["statements"][0],))
                    k = next(n for n, x in enumerate(lst) if x is blk)
                    lst[k] = nb
                    stats["repeat_inf"] += 1
            # 5) 머리 블록
            head = th[0]
            ht = head["type"]
            if ht == "when_scene_start":
                nh = self.on(start_head) if start_head else self.on("앱 열기", app)
                nh["x"], nh["y"] = head.get("x", 0), head.get("y", 0)
                th = [nh] + th[1:]
                stats["scene_start"] += 1
            elif ht in ("when_some_key_pressed", "mouse_clicked", "mouse_click_cancled"):
                th = [head, b.guard(b.state("활성 창", app), *th[1:])]
                stats["input_guard"] += 1
            elif ht == "when_object_click":
                th = [head] + self.focus(app) + th[1:]
                stats["click_focus"] += 1
            if gen_var is not None:
                th = [th[0], b.set(gen_var, self.item("창 세대", app))] + th[1:]
                if ht == "when_clone_start":
                    th.append(self.delete_clone())  # 반복이 끝나면(창 닫힘·다시 열림) 복제본도 끝
                    stats["clone_end"] = stats.get("clone_end", 0) + 1
            new_threads.append(th)
        script.threads[:] = new_threads
        script.dirty = True
        self.ctx.log.append({"patch": self.ctx.patch_id, "where": script.label, "action": "window_transform",
                             "block": script.owner["id"], "detail": ",".join(f"{k}={v}" for k, v in stats.items() if v)})
        return stats

    # ---- 창 관리자 (§5) -------------------------------------------------------
    def manager_threads(self, apps: list[int], layers: list[float]) -> list[list[dict]]:
        """apps: 이 단계까지 창이 된 앱. layers: 층 올리기에 쓸 층 값(작은 것부터)."""
        b = self.b
        threads = []
        lock_on = lambda: [b.block("wait_until_true", b.state("창 관리 중", 0), None), b.set("창 관리 중", 1)]  # noqa: E731
        lock_off = lambda: [b.set("창 관리 중", 0)]  # noqa: E731
        for a in apps:
            fx, fy, fs = FLOAT[a]

            # 층 값은 앱마다 리스트 `창 층 차례 N`에 두고 반복으로 차례로 보낸다 (예전에는 층마다 블록을 풀어 써서
            # 창 열기·앞으로 스레드마다 수십 쌍이 들어가 project.json이 320 KB 커졌다, 2026-12-29 크기 줄이기).
            order = f"창 층 차례 {a}"
            if order not in {v["name"] for v in self.ctx.project["variables"]}:
                self.ctx.add_list(LIST_TEMPLATE, order, [str(layer) for layer in layers])

            def raise_(a=a, order=order):
                return ([b.change("창 층 최대", 1), self.set_item("창 층", a, b.get("창 층 최대")), b.set("활성 창", a),
                         b.set("창 대상", a), b.set("창 층 i", 0),
                         b.block("repeat_basic", b.size(order), None, bodies=([
                             b.change("창 층 i", 1), b.set("창 층 대상", b.item(order, b.get("창 층 i"))),
                             self.cast("창 층 올리기", wait=True)],))]
                        + [b.set("창 대상", 0), b.set("창 층 대상", str(LAYER_TOP)), self.cast("창 층 올리기", wait=True)])
            # 창 열기: 닫힘 → 위치 정하고 앱 시작, 최소화 → 무대 안으로 되돌림, 열림 → 앞으로만
            place = b.choose(self.full(a),
                             [self.set_item("창 x", a, 0), self.set_item("창 y", a, 0), self.set_item("창 배율", a, 1)],
                             [self.set_item("창 x", a, fx), self.set_item("창 y", a, fy), self.set_item("창 배율", a, str(fs))])
            start = [place, self.set_item("창 세대", a, b.calc(self.item("창 세대", a), "PLUS", 1)),
                     self.set_item("창 열림", a, 1), self.cast("창 보이기", wait=True), self.cast("앱 열기", a)]
            # 최소화에서 되돌리기: 아이콘·런처에서 창 자리로 커지는 애니(620)가 끝난 뒤 창을 무대로, 그다음 애니를 지운다.
            # 독 아이콘 열기 애니(609)가 이미 돌았으면(`창 애니 건너뛰기` 1) 건너뛴다.
            skip = lambda: b.state("창 애니 건너뛰기", 1)  # noqa: E731
            restore = ([b.guard(b.state("창 애니 건너뛰기", 0), self.cast("창 복원 애니", a, wait=True))]
                       + self.shift(a, -OFFSTAGE) + [self.set_item("창 열림", a, 1),
                                                     b.choose(skip(), [], [self.cast("창 애니 사라짐")])])
            open_body = [b.guard(self.state_is(a, 0), *start), b.guard(self.state_is(a, 2), *restore)]
            threads.append([self.on("창 열기", a)] + lock_on() + open_body + raise_()
                           + [b.set("창 애니 건너뛰기", 0)] + lock_off())
            # 앞으로 (열린 창만)
            threads.append([self.on("창 앞으로", a)] + lock_on() +
                           [b.guard(b.both(self.state_is(a, 1), b.compare(b.get("활성 창"), "NOT_EQUAL", a)), *raise_())]
                           + lock_off())
            # 닫기: 앱 내용 숨기고 반복 종료(창 열림 0), 틀 숨김
            threads.append([self.on("창 닫기", a)] + lock_on() +
                           [b.guard(self.is_open(a),
                                    *[b.guard(self.state_is(a, 2), *self.shift(a, -OFFSTAGE))],
                                    self.set_item("창 열림", a, 0), self.cast("앱 닫기", a, wait=True),
                                    self.cast("창 보이기", wait=True)),
                            b.guard(b.state("활성 창", a), b.set("활성 창", 0))] + lock_off())
            # 최대화·복귀 (617): 앱 부품은 열 때의 배율로 놓이고 창 틀은 정해진 크기라, 열린 창을 닫았다가 새 배율로 다시 연다.
            # 앱의 상태는 전역 변수·리스트에 있어 그대로 남는다(셸 출력·음악 위치 등, Tess 확인). 모바일(창 모드 1)에서는 안 함.
            threads.append([self.on("창 최대화", a),
                            b.guard(b.both(self.state_is(a, 1), b.state("창 모드", 0)),
                                    # 620: 지금 창 자리에서 새 자리로 커지거나 줄어드는 애니 → 닫기(닫기 애니 없이)·다시 열기
                                    b.set("창 최대화 중", 1), self.cast("창 최대화 애니", a, wait=True),
                                    self.set_item("창 최대", a, b.calc(b.number(1), "MINUS", self.item("창 최대", a))),
                                    self.cast("창 닫기", a, wait=True), self.cast("창 열기", a, wait=True),
                                    b.set("창 최대화 중", 0), self.cast("창 애니 사라짐"))])
            # 최소화: 무대 밖으로 (앱은 계속 돈다)
            threads.append([self.on("창 최소화", a)] + lock_on() +
                           [b.guard(self.state_is(a, 1), self.cast("창 최소화 애니", a),  # 620: 독 아이콘·런처로 줄어듦
                                    *(self.shift(a, OFFSTAGE) + [self.set_item("창 열림", a, 2)])),
                            b.guard(b.state("활성 창", a), b.set("활성 창", 0))] + lock_off())
        return threads

    def manager_init(self) -> list[dict]:
        b = self.b
        body = [b.set("창 관리 중", 0), b.set("활성 창", 0), b.set("창 층 최대", 0), b.set("창 모드", 0),
                b.guard(b.either(b.block("is_current_device_type", "mobile"), b.block("is_current_device_type", "tablet")),
                        b.set("창 모드", 1))]
        for a in APPS:
            body += [self.set_item("창 열림", a, 0), self.set_item("창 층", a, 0), self.set_item("창 최대", a, 0)]
        return body


class Frame:
    """앱 하나의 창 틀: 본문(층 1), 제목 표시줄(층 4), 최소화(4.1)·닫기(4.2) 버튼. 배경색 글상자로 만든다."""

    def __init__(self, win: "Window", app: int, scene: str = "home"):
        self.w, self.app, self.scene = win, app, scene
        fx, fy, k = FLOAT[app]
        self.hw, self.hh = 240 * k + 2, 135 * k + 2

    def names(self) -> dict:
        a = self.app
        return {"body": f"창 본문 {a}", "title": f"창 제목 {a}", "min": f"창 최소화 {a}", "close": f"창 닫기 {a}",
                "restore": f"창 복귀 {a}"}

    def build(self) -> dict:
        ctx, w, b, a = self.w.ctx, self.w, self.w.b, self.app
        fx, fy, _ = FLOAT[a]
        hw, hh = self.hw, self.hh
        T = THEME["window"]
        rnd = T.get("rounded") or {}
        round_ = a in rnd.get("apps", [])
        inset = rnd["button_inset"] if round_ else 0
        spec = {  # 이름: (x, y, 너비, 높이, 글, 배경, 층)
            "body": (fx, fy, 2 * hw, 2 * hh, " ", COLORS["body"], 1),  # 빈 글이면 이름이 보임(런타임 확인)
            "title": (fx, fy + hh + TITLE_H / 2, 2 * hw, TITLE_H, " " + APPS[a],
                      "transparent" if round_ else COLORS["title"], 4),
            "min": (fx + hw - T["min_offset"] - inset, fy + hh + TITLE_H / 2, T["button_w"], TITLE_H, "–",
                    COLORS["min"], 4.1),
            "close": (fx + hw - T["close_offset"] - inset, fy + hh + TITLE_H / 2, T["button_w"], TITLE_H, "×",
                      COLORS["close"], 4.2),
            # 최대화한 창에서만 보이는 복귀 단추(전체 화면의 닫기 왼쪽, 최소화 옆). 떠 있는 창에서는 숨김.
            "restore": (fx, fy + hh + TITLE_H / 2, T["button_w"], TITLE_H, "❐", COLORS["min"], 4.1),
        }
        scripts = {}
        for role, (x, y, width, height, text, bg, layer) in spec.items():
            name = self.names()[role]
            if role == "body" and round_:
                # 둥근 창(theme window.rounded): 본문 + 제목 띠를 한 장의 그림 스프라이트로 (assets/window-round)
                cy = fy + TITLE_H / 2
                sc = round_frame(ctx, a, self.scene, name, fx, cy)
                for th in w.part_threads(a, layer, close_hides=False):
                    ctx.add_thread(sc, th)
                ctx.add_thread(sc, self.visibility(role, fx, cy))
                scripts[role] = sc
                continue
            # 3단계부터 템플릿 글상자도 home으로 옮겨져 있다 (전화 창의 일부)
            src_scene = FRAME_TEMPLATE[0] if any(
                o["name"] == FRAME_TEMPLATE[1] and ctx.scenes.get(o["scene"]) == FRAME_TEMPLATE[0]
                for o in ctx.project["objects"]) else "home"
            sc = ctx.clone_object(src_scene, FRAME_TEMPLATE[1], self.scene, name)
            obj = sc.owner
            e = obj["entity"]
            ctx.expect(obj["objectType"] == "textBox", "창 틀 템플릿이 글상자가 아님")
            e.update(x=x, y=y, width=width, height=height, text=text, visible=False, bgColor=bg,
                     colour=COLORS["text"], lineBreak=True, fontSize=T["title_font_size"],
                     font=f"bold {T['title_font_size']}px {FONT}",
                     scaleX=1, scaleY=1)
            obj["text"] = text
            obj["sprite"]["sounds"] = []
            for th in w.part_threads(a, layer, close_hides=False):
                ctx.add_thread(sc, th)
            ctx.add_thread(sc, self.visibility(role, x, y))
            scripts[role] = sc
        click = lambda *rest: [b.block("when_object_click", None)] + w.focus(a) + list(rest)  # noqa: E731
        ctx.add_thread(scripts["body"], click())
        ctx.add_thread(scripts["close"], [b.block("when_object_click", None), w.cast("창 닫기", a)])
        ctx.add_thread(scripts["min"], [b.block("when_object_click", None), w.cast("창 최소화", a)])
        ctx.add_thread(scripts["title"], click(*self.drag()))
        ctx.add_thread(scripts["restore"], [b.block("when_object_click", None), w.cast("창 최대화", a)])
        # 제목 표시줄 두 번 누르기(0.5초 안, 윈도 기본값과 같음) = 최대화 (617). 엔트리에는 두 번 누르기 이벤트가 없어 시각을 잰다.
        timer = b.clock  # 프로젝트 타이머 값
        ctx.add_thread(scripts["title"], [
            b.block("when_object_click", None),
            b.choose(b.both(b.state("제목 누른 창", a),
                            b.compare(b.calc(timer(), "MINUS", b.get("제목 누른 시각")), "LESS", b.number(0.5))),
                     [b.set("제목 누른 창", 0), w.cast("창 최대화", a)],
                     [b.set("제목 누른 창", a), b.set("제목 누른 시각", timer())])])
        return scripts

    def visibility(self, role: str, x: float, y: float) -> list[dict]:
        """창 보이기: 열려 있으면 원점 기준 위치로 놓고 보이기. 전체 화면이면 닫기 버튼만 오른쪽 위."""
        w, b, a = self.w, self.w.b, self.app
        fx, fy, _ = FLOAT[a]
        rel = lambda axis, v: b.calc(w.origin(axis, a), "PLUS", v)  # noqa: E731
        floating = [b.block("locate_xy", rel("x", _num(x - fx)), rel("y", _num(y - fy)), None), b.block("show", None)]
        cx, cy = THEME["window"]["fullscreen_close"]
        step = THEME["window"]["button_w"] + 4
        if role == "close":
            full = [b.block("locate_xy", b.number(cx), b.number(cy), None), b.block("show", None)]
        elif role in ("min", "restore"):
            k = 1 if role == "min" else 2
            full = [b.choose(b.state("창 모드", 0),
                             [b.block("locate_xy", b.number(cx - k * step), b.number(cy), None), b.block("show", None)],
                             [b.block("hide", None)])]
        else:
            full = [b.block("hide", None)]
        if role == "restore":
            floating = [b.block("hide", None)]
        return [w.on("창 보이기"),
                b.choose(w.is_open(a), [b.choose(w.full(a), full, floating)], [b.block("hide", None)])]

    def drag(self) -> list[dict]:
        """제목 표시줄을 누른 동안 창을 옮긴다 (떠 있는 창만). 제목 표시줄이 무대 안에 남게 제한."""
        w, b, a = self.w, self.w.b, self.app
        mx = lambda: b.block("coordinate_mouse", None, "x", None)  # noqa: E731
        my = lambda: b.block("coordinate_mouse", None, "y", None)  # noqa: E731
        # 창 원점 y 아래 끝 = lo_y − hh: 제목 표시줄 아래 끝(원점 + hh)이 독 위 끝보다 위 (W2, 617).
        # 독 위 끝 = 독 y + 그림 높이 86 × 배율 / 2. 전에는 −125(무대 아래 끝 근처)라 제목 표시줄이 독 뒤로 들어갔다.
        lo_y = THEME["dock"]["y"] + 86 * THEME["dock"]["scale"] / 2
        lim_x, hi_y = 240, 135 - self.hh - TITLE_H
        clamp = lambda var, lo, hi: [b.guard(b.compare(b.get(var), "LESS", lo), b.set(var, lo)),  # noqa: E731
                                     b.guard(b.compare(b.get(var), "GREATER", hi), b.set(var, hi))]
        step = ([b.set("드래그 x", b.calc(mx(), "MINUS", b.get("드래그 dx"))),
                 b.set("드래그 y", b.calc(my(), "MINUS", b.get("드래그 dy")))]
                + clamp("드래그 x", -lim_x, lim_x) + clamp("드래그 y", _num(lo_y - self.hh), _num(hi_y))
                + [b.set("창 이동 dx", b.calc(b.get("드래그 x"), "MINUS", w.origin("x", a))),
                   b.set("창 이동 dy", b.calc(b.get("드래그 y"), "MINUS", w.origin("y", a))),
                   w.set_item("창 x", a, b.get("드래그 x")), w.set_item("창 y", a, b.get("드래그 y")),
                   b.set("창 이동 대상", a), w.cast("창 이동", wait=True)])
        # 떠 있는 창만: 최대화한 창은 끌지 않는다. 두 번 누르기의 두 번째 누르기도 끌기를 시작하므로, 반복 조건에서도 매번 본다
        # (안 보면 최대화된 뒤에도 마우스를 떼기 전까지 전 위치로 옮겨 전체 화면 창이 밀렸다, Tess 확인).
        floating = lambda: b.both(b.compare(w.item("창 최대", a), "EQUAL", 0), w.state_is(a, 1))  # noqa: E731
        loop = b.block("repeat_while_true", b.both(b.block("is_object_clicked", None), floating()), "while", None,
                       bodies=(step,))
        return [b.guard(b.both(b.state("창 모드", 0), floating()),
                        b.set("드래그 dx", b.calc(mx(), "MINUS", w.origin("x", a))),
                        b.set("드래그 dy", b.calc(my(), "MINUS", w.origin("y", a))),
                        loop)]


def extra_template(kind: str) -> dict:
    """v0.4.7e에 없는 블록 종류: patches/v0.4.7e/templates.json (HG OS 2 v2.0.6에서 그대로 옮긴 형식)."""
    import json
    data = json.loads((Path(__file__).parent / "v0.4.7e" / "templates.json").read_text(encoding="utf-8"))
    return data["blocks"][kind]


def _num(v) -> str:
    v = float(v)
    return str(int(v)) if v == int(v) else f"{v:.4f}".rstrip("0")


def entity_size(entity: dict) -> float:
    """엔트리 크기 값: (너비×scaleX + 높이×scaleY) / 2 (EntryJS Entity.getSize)."""
    return (entity["width"] * entity["scaleX"] + entity["height"] * entity["scaleY"]) / 2


SERVICE = ("MusicService", "MusicSpectrumDriver")  # 장면마다 있는 음악 서비스: 옮기지 않는다


ROUND_MANIFEST = Path(__file__).resolve().parents[1] / "assets" / "window-round" / "manifest.json"
SPRITE_TEMPLATE = ("home", "0001_0.png9")  # home의 숨긴 스프라이트 (601 창 관리자와 같은 틀)


def round_frame(ctx, app: int, scene: str, name: str, x: float, y: float):
    """assets/window-round의 앱 그림으로 창 틀 스프라이트를 만든다. 그림 2픽셀 = 무대 1단위."""
    pictures = json.loads(ROUND_MANIFEST.read_text(encoding="utf-8"))["pictures"]
    k = FLOAT[app][2]
    pic = f"frame_{round(2 * (2 * (240 * k + 2)))}x{round(2 * (2 * (135 * k + 2) + TITLE_H))}"  # build.py frame_name
    spec = pictures.get(pic)
    ctx.expect(spec is not None, f"둥근 창 그림 {pic} 없음: assets/window-round/build.py로 만드세요")
    sc = ctx.new_object_from(*SPRITE_TEMPLATE, scene, name, x=x, y=y, scaleX=0.5, scaleY=0.5, visible=False,
                             picture={f: spec[f] for f in ("filename", "width", "height")})
    return sc


def make_window(ctx, app: int, scene: str, *, rename=lambda n: n, windowed=None, before: str | None = None,
                expect_count: int | None = None):
    """장면 `scene`의 내용 오브젝트(SERVICE 제외)를 home으로 옮겨 앱 `app`의 창으로 만든다 (2·3단계 공용).

    그리기 순서를 지키고, §6 변환·위치 되돌리기·부품 스레드·창 틀·창 관리자 스레드를 붙인다.
    돌려주는 값: (w, {원래 이름: Script}).
    """
    w = Window(ctx)
    w.ensure_state()
    scene_ids = {name: sid for sid, name in ctx.scenes.items()}
    sid = scene_ids[scene]
    objs = [o for o in ctx.project["objects"] if o["scene"] == sid]
    content = [o["name"] for o in reversed(objs) if o["name"] not in SERVICE]  # 뒤 → 앞
    ctx.expect(len(set(content)) == len(content), f"{scene} 오브젝트 이름 중복")
    if expect_count is not None:
        ctx.expect(len(content) == expect_count, f"{scene} 내용 오브젝트 {len(content)}개 (예상 {expect_count})")
    fx, fy, k = FLOAT[app]
    moved, info = {}, {}
    for name in content:
        e = ctx.object(scene, name).owner["entity"]
        info[name] = (dict(x=e["x"], y=e["y"], visible=e.get("visible", True)), entity_size(e))

        def to_window(ent):
            ent.update(x=fx + k * ent["x"], y=fy + k * ent["y"], scaleX=ent["scaleX"] * k,
                       scaleY=ent["scaleY"] * k, visible=False)
        moved[name] = ctx.move_object(scene, name, "home", new_name=rename(name), before=before,
                                      transform=to_window)
    same_app = {s.owner["id"] for s in moved.values()}
    layers = [1]
    for i, name in enumerate(content):
        s = moved[name]
        layer = 2 if i == 0 else round(3 + i / 100, 2)
        layers.append(layer)
        w.transform(s, app, same_app, scene_ids, windowed=windowed)
        w.add_first(s, w.placement(app, *info[name]))
        for th in w.part_threads(app, layer):
            ctx.add_thread(s, th)
    layers += [4, 4.1, 4.2]
    Frame(w, app).build()
    manager = ctx.object("home", "windowManager")
    for th in w.manager_threads([app], layers):
        ctx.add_thread(manager, th)
    init = [th for th in manager.threads if th and th[0]["type"] == "when_scene_start"]
    ctx.expect(len(init) == 1, "창 관리자 시작 스레드가 하나가 아님")
    init[0].extend(w.open_pending(app))
    ctx.touch(manager, "append", init[0][0]["id"], f"시작 창 {app} 열기")
    return w, moved


def replace_block(ctx, script, block_id: str, kind: str, new: list, detail: str, *, drop_before=0, check=None):
    """script 안 block_id 블록(과 그 앞 drop_before개)을 new로 바꾼다. check(lst, i)로 전제 확인."""
    blk, lst, i = ctx.find_in(script, block_id, kind)
    ctx.expect(lst is not None and i >= drop_before, f"{block_id}: 위치가 예상과 다름")
    if check is not None:
        ctx.expect(check(blk, lst, i), f"{block_id}: 전제 조건이 맞지 않음 ({detail})")
    lst[i - drop_before:i + 1] = new
    ctx.touch(script, "replace", block_id, detail)

