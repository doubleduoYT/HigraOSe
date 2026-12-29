"""창 UI: 날짜 이벤트 알림 (사용자 요청 2026-12-29 "남은 재활용 기능", HG OS 2 재활용).

HG OS 2는 home에서 날짜를 보고 특정한 날에 글을 보였다(`오늘은 개발자의 생일입니다!`). 그 생각(날짜 → 알림)만 가져온다.
- 리스트 세 개: `날짜 이벤트 날`("월-일", 예 "12-25")·`날짜 이벤트 제목`·`날짜 이벤트 본문`. 같은 줄 번호끼리 한 이벤트.
- 새해(1-1)·개발자 생일(6-25)·크리스마스(12-25). 생일 날짜와 글은 HG OS 2 v2.0.6 home `오늘은 개발자의 생일입니다!`
  오브젝트의 조건(월 6, 일 25)과 이름 그대로. 공개 저장소에 넣는 것은 사용자가 2026-12-29에 정했다.
- home 시작 2초 뒤와 그 뒤 1분마다 `날짜 이벤트 확인`: 오늘 "월-일"이 리스트에 있고 오늘 아직 안 보였으면 616 알림으로
  보인다(`알림 앱` 0이라 눌러도 창을 열지 않음). 하루 한 번: `날짜 이벤트 본 날`("연-월-일")에 적어 둔다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _window import LIST_TEMPLATE, VAR_TEMPLATE, Window  # noqa: E402

ID = "v047-window-date-events"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "창 UI: 날짜 이벤트 알림"

EVENTS = [("1-1", "새해", "새해 복 많이 받으세요!"), ("6-25", "생일", "오늘은 개발자의 생일입니다!"),
          ("12-25", "크리스마스", "메리 크리스마스!")]
DAY, HEAD, BODY = "날짜 이벤트 날", "날짜 이벤트 제목", "날짜 이벤트 본문"


def apply(ctx):
    for name, values in ((DAY, [e[0] for e in EVENTS]), (HEAD, [e[1] for e in EVENTS]), (BODY, [e[2] for e in EVENTS])):
        ctx.add_list(LIST_TEMPLATE, name, values)
    for name, value in (("날짜 이벤트 본 날", ""), ("날짜 이벤트 i", 0), ("날짜 오늘", "")):
        ctx.add_variable(VAR_TEMPLATE, name, value)
    ctx.add_message("날짜 이벤트 확인")
    w = Window(ctx)
    b = w.b
    num, text, join = b.number, b.text, b.join
    date = lambda part: b.block("get_date", None, part, None)  # noqa: E731
    on = lambda name: b.block("when_message_cast", None, ctx.message_id(name))  # noqa: E731
    cast = lambda name: b.block("message_cast", ctx.message_id(name), None)  # noqa: E731
    wait = lambda s: b.block("wait_second", num(s), None)  # noqa: E731
    host = ctx.object("home", "알림")  # 616의 알림 그림 (home)
    today = lambda: join(join(date("MONTH"), text("-")), date("DAY"))  # noqa: E731
    stamp = lambda: join(join(date("YEAR"), text("-")), today())  # noqa: E731
    i = lambda: b.get("날짜 이벤트 i")  # noqa: E731
    ctx.add_thread(host, [on("날짜 이벤트 확인"),
        b.guard(b.compare(b.get("날짜 이벤트 본 날"), "NOT_EQUAL", stamp()),
                b.set("날짜 오늘", today()), b.set("날짜 이벤트 i", 0),
                b.block("repeat_basic", b.size(DAY), None, bodies=([
                    b.change("날짜 이벤트 i", 1),
                    b.guard(b.compare(b.item(DAY, i()), "EQUAL", b.get("날짜 오늘")),
                            b.set("날짜 이벤트 본 날", stamp()), b.set("알림 앱", 0),
                            b.set("알림 제목", b.item(HEAD, i())), b.set("알림 본문", b.item(BODY, i())),
                            cast("알림 보이기"))],)))])
    ctx.add_thread(host, [b.block("when_scene_start", None), wait(2),
                          b.block("repeat_inf", None, None, bodies=([cast("날짜 이벤트 확인"), wait(60)],))])
