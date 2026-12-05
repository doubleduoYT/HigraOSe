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
| `060_ki017_no_nickname_collection.py` | #19 | 동작 패치: 시작 버튼이 닉네임을 클라우드 `accList`에 추가하는 블록 삭제 (패치 뒤 클라우드·실시간 쓰기 블록 0개, 정적). 닉네임 인사 표시는 유지 | B3 |

## 패치 작성 규칙

- 모듈에 `ID`, `ISSUE`, `TITLE`, `apply(ctx)`를 둔다.
- 바꾸기 전에 `ctx.expect`/`ctx.find(id, type)`로 블록 ID·타입·파라미터를 확인한다. 하나라도 다르면 아무것도 쓰지 않는다.
- 새 블록은 `ctx.clone(기존 블록)`으로 만든다. 블록 형식을 직접 지어내지 않는다.
- 클라우드·실시간 변수 값은 바꾸지 않는다 (`set_variable_value`가 거부한다). 값은 로그에 남기지 않는다.
- 결정 대기: 릴리스 버전 문자열(`OS 버전` 값, 지금은 기준 버전 `0.4.3e`), 중복 분기 중 어느 출력을 남길지(지금은 실제로 보이던 앞쪽 출력 유지)는 DoubDu가 정한다.
