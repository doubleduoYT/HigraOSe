# Known Issues

> 원본 `.ent`가 아직 제공되지 않아 **원본 코드의 버그는 아직 하나도 확인되지 않았다.**
> 아래에는 저장소/프로세스 수준에서 확인된 문제만 적는다.

## 기록 형식

```
### KI-<번호>: <제목>
- 상태: open / in-progress / fixed (PR 링크)
- 분류: bug / performance / ux / structure / process
- 심각도: critical / major / minor
- 위치: 장면 › 오브젝트 › 스레드 (또는 파일 경로)
- 재현 절차:
- 기대 동작 / 실제 동작:
- 근거: ✅ 확인됨 / 🔶 추정
- Issue: #
```

## 열린 항목

### KI-001: 원본 프로젝트 미제공
- 상태: open
- 분류: process · 심각도: critical
- 내용: 저장소에 원본 `.ent`가 없어 구조 분석, 버그 탐색, 기능 구현을 시작할 수 없다.
- 해결: 기준 원본(HigraOS Beta v0.4.3e) 확보 및 공개 범위 확정 (Issue #1).
- 근거: ✅ 확인됨 (2026-12-05 기준 원격 저장소가 비어 있음)

### KI-002: README의 깨진 링크
- 상태: fixed by PR #3 (머지 시 해소)
- 분류: process · 심각도: minor
- 위치: `README.md` (develop `0e2a791`)
- 내용: `STATUS.md`, `archives/README.md`, `CONTRIBUTING.md`를 링크하지만 저장소에 없다.
  `AGENTS.md`는 PR #2가 머지되면 생긴다.
- 해결: PR #3이 세 파일을 모두 추가함. `AGENTS.md`는 PR #2와 #3이 각각 추가하므로 통합 필요(KI-003).
- 근거: ✅ 확인됨 (`git ls-tree origin/develop` 결과 README.md만 존재)

### KI-003: `AGENTS.md`와 저장소 레이아웃 제안 중복
- 상태: open
- 분류: process · 심각도: major
- 내용: PR #2(Codex)와 PR #3(ChatGPT)가 서로 다른 `AGENTS.md`를 추가해서 먼저 머지되는 쪽 이후 add/add 충돌이 난다.
  추출본 위치도 `project/`(PR #2) vs `src/entry/`(PR #3)로 다르다.
- 해결: 한 파일로 통합, 레이아웃은 DoubDu가 결정.
- 근거: ✅ 확인됨 (두 PR의 파일 목록)

## 분석 시 우선 확인할 위험 유형

원본에서 **실제로 있는지 확인해야 할** 엔트리 프로젝트의 흔한 문제 유형이다. 확인 전까지는 버그로 기록하지 않는다.

- 받는 곳 없는 신호 / 보내는 곳 없는 신호 (`ent_inspect` 점검 결과로 탐지)
- `계속 반복하기` 안에서 매 프레임 신호 보내기 → 처리 지연
- 같은 신호를 여러 오브젝트가 받을 때 실행 순서 의존
- 장면 전환 시 다른 장면 오브젝트의 스크립트가 멈추면서 상태 불일치
- 큰 리스트 전체 순회로 인한 프레임 저하
- 복제본 누적(삭제 누락)
- 글상자 내용이 무대 밖으로 넘침
