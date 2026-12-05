# patches/ — 블록 패치

`tools/ent_patch.py`가 이 폴더의 패치를 **파일 이름 순서**로 적용한다. 입력 파일은 바꾸지 않고 새 파일을 만든다.

```sh
python3 tools/ent_patch.py list
python3 tools/ent_patch.py apply out/HigraOS-Beta-v0.4.3e-public.ent out/HigraOS-patched.ent --report out/patch-report.json
python3 tools/ent_inspect.py --strict out/HigraOS-patched.ent
python3 tools/ent_dump.py out/HigraOS-patched.ent --scene shell      # 기본으로 문자 리터럴을 가림
```

- 기준 입력: `privacy/policy.json`으로 만든 **v0.4.3e 정리본**. 블록 ID로 위치를 확인하기 때문에 다른 버전에는 적용되지 않고 전제 조건 오류로 멈춘다.
- 모든 패치는 **정적 확인만** 했다. 엔트리에서 실행해 보기 전까지 🧪 (docs/RUNTIME_MATRIX.md의 해당 행).

| 파일 | Issue | 내용 | 런타임 확인 |
|---|---|---|---|
| `010_ki004_mobile_shell_input.py` | #8 | 모바일·태블릿 입력을 `셸 입력줄`에 넣고 키보드 Enter 경로와 같은 순서로 실행. 키보드와 같은 가드(셸 활성화·타자기 모드) 추가 | E11 |
| `020_ki009_debug_overlay.py` | #13 | `디버그 모드` 저장값 1 → 0 (오버레이 기본 숨김, Shift 5번 토글은 유지). 부적절한 문구 분기 삭제 | E1 |
| `030_ki005_keyboard_modifiers.py` | #9 | Caps Lock 토글 키 38 → 20. 숫자·기호 키는 `shifted` 대신 `Shift`를 읽어서 Caps Lock이 글자에만 적용 | E6, E12, E13 |
| `040_ki008_lock_command.py` | #12 | 셸 `lock` → #lock (잠금 해제 → home), `logout` → #welcome 유지. help 문구 분리 | C4 |
| `050_ki006_dedupe_and_version.py` | #10 | 도달할 수 없는 중복 `help`/`whoami`/`id`/`hostname`/`uname` 분기 제거(출력 변화 없음). 새 로컬 변수 `OS 버전` 하나로 reboot·neofetch·uname 버전 표기 | E2, B7 |

## 패치 작성 규칙

- 모듈에 `ID`, `ISSUE`, `TITLE`, `apply(ctx)`를 둔다.
- 바꾸기 전에 `ctx.expect`/`ctx.find(id, type)`로 블록 ID·타입·파라미터를 확인한다. 하나라도 다르면 아무것도 쓰지 않는다.
- 새 블록은 `ctx.clone(기존 블록)`으로 만든다. 블록 형식을 직접 지어내지 않는다.
- 클라우드·실시간 변수 값은 바꾸지 않는다 (`set_variable_value`가 거부한다). 값은 로그에 남기지 않는다.
- 결정 대기: 릴리스 버전 문자열(`OS 버전` 값, 지금은 기준 버전 `0.4.3e`), 중복 분기 중 어느 출력을 남길지(지금은 실제로 보이던 앞쪽 출력 유지)는 DoubDu가 정한다.

## 모바일 모달·키보드 교차 검증

- E11-A: Android와 태블릿에서 화면과 배경을 빠르게 번갈아 눌러 모달이 한 번만 열리고 한 명령만 실행되는지 확인한다.
- E11-B: 입력창에서 빈 답을 제출하거나 기기의 뒤로 가기를 누른다. 이전 답이 재생되지 않고 에코·실행·프롬프트가 추가되지 않는지 확인한다. 뒤로 가기에서 모달이 스레드로 복귀하는지는 실행기별로 기록한다.
- E11-C: 모달 대기 중 장면을 떠나거나 셸을 비활성화한다. 나중에 답을 제출해도 명령이 실행되지 않아야 한다. 셸 재진입 뒤에는 모달 한 개가 정상적으로 열린다.
- E11-D: `lock`, `logout`과 CR/LF가 들어간 붙여넣기를 확인한다. 한 번만 실행되고 목적 화면에 프롬프트가 덧붙지 않아야 한다. 문자 `0`과 빈 입력을 개별로 테스트한다.
- E6/E12/E13: 실제 키 20의 이벤트 전달, ArrowUp, 키 반복, Shift와 Caps 조합, 숫자·기호의 Shift 전용 동작을 기록한다. 한글 IME는 모바일 입력창에서 조합 완료 후에만 실행되는지 확인한다. 키 20을 지원하지 않는 실행기는 Shift만으로 입력 가능한지 기록한다.
- 버전 키워드는 셸 출력에서 `0.4.3e`를 확인한다. 정적 검사는 Entry 런타임의 모달 취소·키보드 이벤트 지원을 증명하지 않는다.
