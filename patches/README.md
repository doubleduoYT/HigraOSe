# patches/ — 블록 패치

`tools/ent_patch.py`가 이 폴더의 패치를 적용한다. 입력 파일은 바꾸지 않고 새 파일을 만든다. 적용 순서와 단계는 [PIPELINE.md](PIPELINE.md), `pipeline.json`에 있다.

```sh
python3 tools/ent_patch.py list
python3 tools/ent_patch.py pipeline out/HigraOS-Beta-v0.4.3e-public.ent out/candidates   # 단계별 누적·단독 후보 + manifest.json
python3 tools/ent_patch.py apply IN.ent OUT.ent --patch <ID> [--report r.json]            # 패치 하나만
```

- 단계와 순서는 `pipeline.json`의 패치 ID 목록이 정한다 (privacy → shell → communications → phone → messages → system → input → ui). `apply`만 쓸 때는 파일 이름 순서다.
- 기준 입력: 공통 정책(`privacy/policy.json`, `nickname: keep`)으로 만든 **v0.4.3e 정리본**. 블록 ID로 위치를 확인하므로 다른 파일에는 전제 조건 오류로 멈춘다.
- 모든 패치는 **정적 확인만** 했다. 엔트리 실행 전까지 🧪 (docs/RUNTIME_MATRIX.md).
- 아래 표의 "런타임 확인" 칸은 [docs/RUNTIME_MATRIX.md](../docs/RUNTIME_MATRIX.md)의 항목 ID다. `EDGE`는 `integration/entryjs-edge.mjs`의 사례 번호를 가리킨다.

### privacy (#19)

| 파일 | Issue | 내용 | 런타임 확인 |
|---|---|---|---|
| `001_privacy_no_nickname_collection.py` | #19 | 시작 버튼이 닉네임을 `accList`에 추가하는 `_if` 삭제. 패치 뒤 원본 기준 클라우드·실시간 변수 쓰기 0개 | B3, B3a |
| `002_privacy_guest_fallback.py` | #19 | 인사 손님 판정을 `공백을 지운 닉네임 == ""`로: 빈·공백 닉네임은 Guest | B3, B3a |

### shell (#8 #13 #9 #12 #10)

| 파일 | Issue | 내용 | 런타임 확인 |
|---|---|---|---|
| `010_ki004_mobile_shell_input.py` | #8 | 모바일·태블릿 입력을 `셸 입력줄`에 넣고 키보드 Enter 경로와 같은 순서로 실행. 키보드와 같은 가드(셸 활성화·타자기 모드) 추가 | E11 |
| `015_mobile_shell_modal_guard.py` | #8 | 모바일 입력창을 한 번에 하나만 연다(`셸 모바일 입력 열림`). 대답을 `셸 모바일 대답`에 담고, 입력창이 돌아온 뒤 셸 상태를 다시 확인한 다음에만 실행 | E11a, E11b, E11c |
| `020_ki009_debug_overlay.py` | #13 | `디버그 모드` 저장값 1 → 0 (오버레이 기본 숨김, Shift 5번 토글은 유지). 부적절한 문구 분기 삭제 | E1 |
| `030_ki005_keyboard_modifiers.py` | #9 | Caps Lock 토글 키 38 → 20. 숫자·기호 키는 `shifted` 대신 `Shift`를 읽어서 Caps Lock이 글자에만 적용 | E6, E12, E13 |
| `040_ki008_lock_command.py` | #12 | 셸 `lock` → #lock (잠금 해제 → home), `logout` → #welcome 유지. help 문구 분리 | C4 |
| `050_ki006_dedupe_and_version.py` | #10 | 도달할 수 없는 중복 `help`/`whoami`/`id`/`hostname`/`uname` 분기 제거(출력 변화 없음). 새 로컬 변수 `OS 버전` 하나로 reboot·neofetch·uname 버전 표기 | E2, B7 |

### communications (#17)

| 파일 | Issue | 내용 | 런타임 확인 |
|---|---|---|---|
| `070_local_contacts.py` | #17 | `_contacts.json`(#28 공용 목록)을 로컬 연락처 병렬 리스트(ID·번호·이름)로 넣는다. 가상 연락처뿐이고 사용자 데이터는 없다 | D5 |

### phone (#22)

| 파일 | Issue | 내용 | 런타임 확인 |
|---|---|---|---|
| `200_phone_state.py` | #22 | 전화 앱 로컬 상태 변수·통화 기록(최대 20건)·신호 추가. 모두 비클라우드·비실시간 | D5 |
| `210_phone_ui.py` | #22 | 기존 글상자 디자인을 그대로 쓴 전화 조작부 오브젝트 | D1, D5 |
| `220_phone_logic.py` | #22 | 발신·수신·연결·종료 전환, 타임아웃, 키패드, 기록 상한 | D5, I2 |
| `230_phone_back_after_finish.py` | #22 | 종료와 뒤로 가기가 같은 프레임에 겹칠 때 뒤로 가기가 `finish()` 완료를 기다린다. 안 그러면 `전화 상태`가 "finishing"에 멈추고 음악이 복구되지 않음 | I1, I2 (EDGE P5/P5b) |
| `240_phone_music_last_action.py` | #22 | 통화 중 사용자가 직접 음악을 조작하면 통화 종료 시 자동 복구보다 그 조작이 우선 | H1 (EDGE P3) |

### messages (#23)

| 파일 | Issue | 내용 | 런타임 확인 |
|---|---|---|---|
| `300_messages_state.py` | #23 | 문자 앱 로컬 메시지 리스트·선택 상태·신호 추가. 초기 메시지는 가상 안내 1건뿐 | D5 |
| `310_messages_ui.py` | #23 | 대화 조작부와 메시지 말풍선 오브젝트 | D1, D5 |
| `320_messages_logic.py` | #23 | 대화 이동, 입력, 읽음 상태, 보관 상한(100건) | D5, I2 |
| `330_messages_submit_waits_for_lock.py` | #23 | 다른 리스트 작업(`문자 갱신 중`) 도중 작성한 메시지가 조용히 사라지지 않도록 잠금을 기다린 뒤 세대 가드를 다시 확인 | I2 (EDGE M3b/M3d) |
| `340_messages_overflow_notice.py` | #23 | 100건 상한에 걸려 버려진 도착 수를 세어 제목에 "문자 · 놓친 메시지 N건" 표시. 제목을 누르면 해제 | D5 (EDGE M2) |

### system (#11 #14 #42)

| 파일 | Issue | 내용 | 런타임 확인 |
|---|---|---|---|
| `400_vfs_paths.py` | #11 | VFS 경로 정규화(`./x`, 중간 `..`)와 write/append의 제자리 갱신. 파일시스템 병렬 리스트 3개의 정렬 유지 | F2, F3, F4 |
| `410_boot_scratch.py` | #14 | 부팅마다 리스트 `1`에 100개씩 쌓이던 읽히지 않는 추가 블록만 제거 | B6 |
| `420_shell_print_lock.py` | #42 | `func_fcgm`(문자 출력기) 직렬화. 출력 도중 Enter가 공유 인덱스를 초기화해 런타임 오류로 프로젝트 전체가 멈추던 문제 | E7, E8 (EDGE K1/K3) |

### input (#42 #44) — `shell` 단계가 먼저 적용돼야 함

| 파일 | Issue | 내용 | 런타임 확인 |
|---|---|---|---|
| `430_shell_key_queue.py` | #42 | 키 입력을 공유 변수 대신 상한 64의 순서 대기열로 전달. 같은 틱에 들어온 키가 서로를 덮어써 "abcdefgh" → "adddhhhh"가 되던 문제 | E5, E12 (EDGE), `integration/KEY_QUEUE.md` |
| `440_shell_command_lock.py` | #44 | `셸 명령 잠금`으로 키보드 Enter와 모바일 입력창 명령을 한 번에 하나씩 실행. 겹치면 모바일 명령이 빈 입력줄로 실행되던 문제 | E11a, E11d (EDGE K7), `integration/SHELL_LOCK.md` |

### ui (#22 #23) — `communications`·`phone`·`messages` 뒤

| 파일 | Issue | 내용 | 런타임 확인 |
|---|---|---|---|
| `250_phone_ui_redesign.py` | #22 | 탭(연락처·키패드·최근)과 상태별 화면. 표시·진입점만 바꾸고 220/230/240의 통화 로직은 그대로 | D1, D5 |
| `350_messages_ui_redesign.py` | #23 | 대화 목록·말풍선 4칸·입력 바·선택·삭제. 표시·진입점만 바꾸고 320/330/340의 데이터·트랜잭션은 그대로 | D1, D5 |

UI 그림은 `assets/comm-ui/manifest.json`에 적힌 SHA-256·크기를 확인한 뒤에만 기록한다. 모두 `assets/comm-ui/build.py`로 직접 그린 자체 제작물이다 (제3자 아트워크 없음).

## 패치 작성 규칙

- 모듈에 `ID`, `ISSUE`, `TITLE`, `apply(ctx)`를 둔다.
- 바꾸기 전에 `ctx.expect`/`ctx.find(id, type)`로 블록 ID·타입·파라미터를 확인한다. 하나라도 다르면 아무것도 쓰지 않는다.
- 새 블록은 `ctx.clone(기존 블록)`으로 만든다. 블록 형식을 직접 지어내지 않는다.
- 클라우드·실시간 변수 값은 바꾸지 않는다 (`set_variable_value`가 거부한다). 값은 로그에 남기지 않는다.
- 단계끼리 같은 블록을 건드리지 않게 한다. `pipeline`은 단계마다 단독 적용 결과도 만든다.
- 패치를 추가하면 `pipeline.json`과 위 표에도 같이 넣는다. `tests/test_patch_docs.py`가 둘 중 하나라도 빠지면 실패한다 (아카이브 없이 돈다).

## 결정 대기

- 릴리스 버전 문자열: `OS 버전` 값은 기준 버전 `0.4.3e`로 유지하고, 실제 릴리스 때 DoubDu가 정한다.
- 중복 분기 중 어느 출력을 남길지: 지금은 실제로 보이던 앞쪽 출력을 유지한다.
