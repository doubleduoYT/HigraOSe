# 새 앱을 창으로 추가하기 (ROADMAP_NEXT R3)

창 UI의 앱은 모두 **엔트리 장면 하나로 만든 앱을 패치가 home의 창으로 옮기는** 방식이다(602–608과 같음).
그래서 새 앱도 예전처럼 엔트리에서 장면으로 만들면 된다. 화면 전체(480×270) 기준으로 디자인한다.

## 1. 엔트리에서 (DoubDu)
- 새 장면(예: `notes`)에 앱 내용을 만든다. 장면 이름은 영어 소문자로.
- 시작은 `장면이 시작되었을 때`, 반복은 `계속 반복하기`로 그대로 써도 된다. 패치가 바꾼다:
  장면 시작 → `앱 열기 N`, 계속 반복 → 창이 열린 동안만, 좌표·크기 → 창 좌표, 키 입력 → 이 창이 활성일 때만.
- 닫기(뒤로) 버튼은 `home 장면 시작하기`로 둔다 → `창 닫기 N`으로 바뀐다.
- 다른 앱 장면으로 가는 블록은 그 앱 창 열기로 바뀐다. boot·welcome·lock·poweroff로 가는 블록은 그대로.
- **글상자에 효과(투명도 등) 블록을 쓰지 않는다**(런타임 오류, THEME.md). 빈 글상자는 공백 한 칸.
- 저장한 `.ent`를 기준 입력으로 쓰려면 개인정보 정리(privacy) 단계를 다시 거친다.

## 2. 패치 (Claude/Codex)
1. `patches/_window.py`: `APPS`에 `8: "메모"`, `APP_SCENES`에 `"notes": 8`.
   (창 상태 리스트는 `len(APPS)`칸으로 만들어지므로 따로 늘릴 필요 없음)
2. `patches/v0.4.7e/theme.json`: `window.float`에 `"8": [x, y, 배율]`. `tests/test_window_theme.py`가 무대 안·독 위인지 본다.
3. 새 패치 `patches/v0.4.7e/615_window_notes.py`:
   ```python
   from _window import make_window
   APP = 8
   WINDOWED = {1, 2, 3, 4, 5, 6, 7, 8}
   def apply(ctx):
       make_window(ctx, APP, "notes", rename=lambda n: f"메모 {n}", windowed=WINDOWED,
                   before="셸 opclAnim3", expect_count=…)  # 장면의 내용 오브젝트 수
   ```
   이미 창이 된 앱의 장면으로 가는 블록이 있으면 `replace_block`으로 `창 열기 N`으로 바꾼다(606–608 참고).
4. 런처(614) `APPS` 목록에 `(8, "메모", 아이콘으로 쓸 정사각 스프라이트, None)` 한 줄. 패널은 줄 수를 알아서 늘린다
   (`launcher.panel_bottom` + 높이가 무대 안인지 시험이 확인). 독에도 두려면 아이콘 오브젝트를 만들고 609 `ICONS`에 추가.
5. 정리(610) `SCENES`에 `"notes"` 추가: 장면을 지우기 전에 그 장면을 가리키는 블록이 남았는지 검사한다.
6. `pipeline.json`의 `window` 단계에 새 패치 ID를 넣고 빌드 → `tests` → `integration/window-demo.mjs`(새 앱 열기 단계 추가)
   → `window_compare.py`로 다른 창이 그대로인지 확인.

## 참고
- 창 크기·자리·색은 theme.json, 창 틀은 자동(제목 = `APPS` 이름).
- 앱 오브젝트 이름은 `rename`으로 앱 이름을 앞에 붙여 home에서 겹치지 않게 한다.
- 모바일(창 모드 1)에서는 모든 창이 전체 화면이 된다. 앱 디자인을 480×270 전체 화면 기준으로 하는 이유.

## 예: 618 계산기·시계·메모
엔트리 장면 대신 패치가 장면을 만들어 같은 길(make_window)로 옮긴 예. 앱 번호 8–10, 런처 고리 3, 아이콘은 build.py.
