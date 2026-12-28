# 창 UI 디자인 값과 회귀 확인 (리모델링 준비, ROADMAP_NEXT R1·R2)

## R1. 디자인 값: `patches/v0.4.7e/theme.json`

창 UI 패치가 쓰는 크기·자리·색·애니메이션 값을 이 파일 하나에 모았다. **리모델링은 이 파일을 고치고 다시 빌드**하면 된다.
`patches/_window.py`의 `load_theme()`이 읽고, 빠진 값이 있으면 빌드를 멈춘다. 값을 옮기기 전과 뒤의 빌드 결과(22개)는
바이트 단위로 같다(2026-12-28 확인).

| 묶음 | 값 | 쓰는 곳 |
|---|---|---|
| `font` | 창 틀·런처 글꼴 | 602–608 창 틀, 614 |
| `window.float` | 앱별 떠 있는 창 `[원점 x, 원점 y, 배율]` (1 셸 … 7 전원) | 602–609 |
| `window.title_h`, `title_font_size`, `button_w`, `min_offset`, `close_offset` | 제목 표시줄 높이·글자, 최소화·닫기 버튼 너비와 오른쪽 끝에서의 거리 | 창 틀(Frame) |
| `window.fullscreen_close` | 모바일(창 모드 1) 전체 화면일 때 닫기 버튼 자리 | 창 틀 |
| `window.colors` | 본문·제목·글자·닫기·최소화 색 | 창 틀 |
| `window.rounded` | 둥근 창 앱 목록, 반지름, 테두리 색, 단추 안쪽 거리, 내용 안쪽 거리, 설정 판 그림. 바꾸면 `python3 assets/window-round/build.py` | 창 틀, 615 |
| `animation` | 열기·닫기 단계 수, 감속(`ease`), 열 때 투명도 | 609 |
| `dock` | 독·아이콘 배율(613 이전 크기 기준)과 y | 613 |
| `tray`, `toast`, `dock_dot` | 트레이(자리·크기·색·시계·음악 단추 자리·알림 점), 알림(자리·크기·색·글자·보이는 시간·단계), 독 표시점. 바꾸면 build.py | 616 (WINDOW_SPEC §24) |
| `widgets` | 홈 위젯 카드 자리·크기(x, y, 너비, 높이)·모서리·색·글자 크기, 날씨 도시·새로 받는 간격(초), 설정 스위치 자리·색 | 619 (WINDOW_SPEC §27) |
| `apps` | 작은 앱(618) 단추·화면 색, 아이콘 글자·강조 색. `window.float` 8–10, `window.rounded.apps` 8–10 | 618 (WINDOW_SPEC §26) |
| `launcher.long_press` | 런처 로고를 이만큼(초) 누르고 있으면 창 전환 메뉴 | 617 (WINDOW_SPEC §25) |
| `launcher` | HG 로고 버튼 크기·누를 때 크기, 사분원 모서리·반지름, 호(반지름, 앱 순서), 단추·아이콘 크기, 열고 닫는 단계·감속, 색(8자리 = 알파). 바꾸면 `python3 assets/window-round/build.py` | 614 (WINDOW_SPEC §23) |
| `shell.max_lines` | 셸 화면에 남기는 줄 수 | 612 |

주의
- 무대 좌표: 가운데 (0, 0), 오른쪽 위 (240, 135). 창은 제목 표시줄까지 무대 안, 아래 끝은 독 위에 와야 한다
  (`tests/test_window_theme.py`가 확인).
- **글상자에는 투명도 효과를 쓰지 않는다.** EntryJS 4.0.22에서 글상자에 효과 블록을 쓰면 런타임 오류로 작품이 멈춘다
  (WINDOW_SPEC §21). 페이드가 필요하면 스프라이트로 만든다.
- 빈 글상자는 오브젝트 이름이 보인다. 글이 없어도 공백 한 칸을 넣는다.
- 아직 theme에 없는 것: 각 앱 안의 화면(원래 장면 디자인 그대로), 독·아이콘 그림 자체, 셸 글자색. 앱 화면 리모델링은
  엔트리에서 원래 장면을 고치는 대신 이제 home의 `셸 …`, `음악 …` 같은 오브젝트를 고치거나 패치로 바꾼다.

## R2. 회귀 확인: 실행 + 상태 확인 + 화면 비교

1. `integration/window-demo.mjs`(준비: integration/WINDOW_DEMO.md)로 후보를 실행한다. 단계마다 화면과
   `report.json`(장면, `창 열림` 7개, 활성 창, 런처 열림)을 남기고, 기대 상태와 다르거나 작품 오류(Runtime Error,
   pageerror)가 나면 **종료 코드 1**. 막은 외부 요청의 "Failed to load resource"는 세기만 하고 실패로 보지 않는다.
2. `integration/window_compare.py 기준폴더 새폴더`로 같은 이름 화면끼리 무대 영역을 비교한다. 바뀐 픽셀 비율이
   `--threshold`(기본 3%)를 넘으면 종료 코드 1, `--diff 폴더`로 바뀐 곳을 빨갛게 표시한 이미지를 쓴다.

```sh
node integration/window-demo.mjs /path/to/pinned-tess /path/to/vendor /private/unpacked-base /private/run-base
node integration/window-demo.mjs /path/to/pinned-tess /path/to/vendor /private/unpacked-new /private/run-new
python3 integration/window_compare.py /private/run-base /private/run-new --diff /private/run-diff \
  --allow 19-hgai-menu.png=20 --allow 20-power-open.png=20
```

- 리모델링처럼 **일부러 겉모습을 바꾼 뒤**에는 화면 비교가 실패하는 게 정상이다. diff 이미지로 의도한 곳만 바뀌었는지 보고,
  상태 확인(1)이 통과하면 새 실행을 기준으로 삼는다.
- 같은 빌드끼리도 조금 다르다. 끌기가 끝나는 자리가 1–2픽셀 달라지는 것은 `--shift 2`(기본)로 같게 보고,
  음악 스펙트럼·커서는 문턱 안이다. HGAI 메뉴 배경 줄무늬는 계속 움직여 그 배경이 보이는 화면은 16%까지 바뀐다:
  `--allow 19-hgai-menu.png=20 --allow 20-power-open.png=20`.
- 기준 화면은 작품 화면이라 저장소에 넣지 않는다.

측정 (2026-12-28, 같은 빌드 세 번 실행): `--shift 2`에서 26개 화면 중 25개가 1.9% 이하, power-open 7.9%. 다른 실행에서 hgai-menu 15.9%(줄무늬 위치).
`--shift 0`이면 끌기 뒤 화면이 9%까지 바뀌어 쓸 수 없다. 이 도구로 런처 버튼이 처음에 배경 뒤에 깔려 안 보이던
문제(614)를 찾아 고쳤다: 고친 뒤 home 화면에서 버튼 자리(0.44%)만 바뀜.

## 창 경계 검사
window-demo는 창마다 앱 부품이 창 틀 밖으로 나갔는지 `report.json`의 `overflow`에 적는다(엔트리는 잘라 그리지 못함).
넘침은 실패로 센다(`HIGRA_STRICT_BOUNDS=0`이면 기록만). 둥근 창은 모서리 덮음도 센다. WINDOW_SPEC §22.
