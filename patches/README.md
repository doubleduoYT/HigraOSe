# patches/ — 블록 패치

`tools/ent_patch.py`가 이 폴더의 패치를 적용한다. 입력 파일은 바꾸지 않고 새 파일을 만든다. 적용 순서와 단계는 [PIPELINE.md](PIPELINE.md), `pipeline.json`에 있다.

```sh
python3 tools/ent_patch.py list
python3 tools/ent_patch.py pipeline out/HigraOS-Beta-v0.4.3e-public.ent out/candidates   # 단계별 누적·단독 후보 + manifest.json
python3 tools/ent_patch.py apply IN.ent OUT.ent --patch <ID> [--report r.json]            # 패치 하나만
```

- 단계와 순서는 `pipeline.json`의 패치 ID 목록이 정한다 (privacy → shell → communications → phone → messages). `apply`만 쓸 때는 파일 이름 순서다.
- 기준 입력: 공통 정책(`privacy/policy.json`, `nickname: keep`)으로 만든 **v0.4.3e 정리본**. 블록 ID로 위치를 확인하므로 다른 파일에는 전제 조건 오류로 멈춘다.
- 모든 패치는 **정적 확인만** 했다. 엔트리 실행 전까지 🧪 (docs/RUNTIME_MATRIX.md).

| 파일 | Issue | 내용 | 런타임 확인 |
|---|---|---|---|
| `001_privacy_no_nickname_collection.py` | #19 | 시작 버튼이 닉네임을 `accList`에 추가하는 `_if` 삭제. 패치 뒤 원본 기준 클라우드·실시간 변수 쓰기 0개 | B3 |
| `002_privacy_guest_fallback.py` | #19 | 인사 손님 판정을 `공백을 지운 닉네임 == ""`로: 빈·공백 닉네임은 Guest | B3 |
| `300_messages_state.py` | #23 | 문자 로컬 변수 3개, 평행 리스트 6개(가상 안내 1건), 신호 3개 추가. 스크립트 변경 없음 | (UI·로직 뒤) |

## 패치 작성 규칙

- 모듈에 `ID`, `ISSUE`, `TITLE`, `apply(ctx)`를 둔다.
- 바꾸기 전에 `ctx.expect`/`ctx.find(id, type)`로 블록 ID·타입·파라미터를 확인한다. 하나라도 다르면 아무것도 쓰지 않는다.
- 새 블록은 `ctx.clone(기존 블록)`으로 만든다. 블록 형식을 직접 지어내지 않는다.
- 클라우드·실시간 변수 값은 바꾸지 않는다 (`set_variable_value`가 거부한다). 값은 로그에 남기지 않는다.
- 단계끼리 같은 블록을 건드리지 않게 한다. `pipeline`은 단계마다 단독 적용 결과도 만든다.
