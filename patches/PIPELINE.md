# 공개 후보 생성 순서 (Phase 2 Integration)

```
원본 (비공개 보관, 수정 안 함)
  └─ Codex tools/ent_sanitize.py + privacy/policy.json         ← 생성: Codex
       └─ baseline  HigraOS-Beta-v0.4.3e-public.ent             ← 검증: Claude ent_privacy verify
            ├─ privacy         001, 002                 (#19)
            ├─ shell           010, 015, 020–050        (#8 #13 #9 #12 #10, PR #26, #29)
            ├─ communications  070 공유 가상 연락처      (#17, PR #28)
            ├─ phone           200 상태 (UI 210·로직 220 예정)  (#22)
            └─ messages        300 상태 (UI 310·로직 320 예정)  (#23)
```

| 항목 | 값 |
|---|---|
| 원본 SHA-256 | `ca23cd1740eb48ccc877cd3b230aeb4144fbf34cc0a697253ae29036d32845df` |
| baseline (Codex `571e881` 출력, 후보) | `ea9c25f07bbf13d67c3c3624656291e18adaa3443dbd5cadbe4d102fe94dae59` |
| baseline `ent_privacy verify` | OK (남은 값 0, 멤버 동일). `ent_privacy` 참조 출력과 `project.json` 바이트 동일 |

`ent_patch.py pipeline`은 입력 해시가 `pipeline.json`의 baseline과 다르면 멈춘다.

## 단계별로 따로 검증하기

`pipeline`은 `OUTDIR`에 다음을 만든다:

- `NN-<단계>.ent`: 앞 단계까지 누적한 결과. 마지막 파일이 통합 후보다.
- `only-<단계>.ent`: baseline에 그 단계만 적용한 결과. 단계 하나만 떼어 엔트리에서 확인할 때 쓴다.
- `manifest.json`: 단계별 패치 ID, 입력·출력 SHA-256, 변경 수. 값은 없다.

| 단계 | 정적 확인 | 런타임 확인 (RUNTIME_MATRIX) |
|---|---|---|
| privacy | 원본 기준 클라우드·실시간 쓰기 0, 바뀐 오브젝트 2개 | B3 |
| shell | 바뀐 곳은 shell 오브젝트 4개 + `셸 명령 실행` | C4, E1, E2, E6, E11–E15 |
| phone | 상태 패치(200): 스크립트 변경 0, 새 변수·리스트 모두 로컬 | (UI·로직 패치 뒤 추가) |
| messages | 상태 패치(300): 같음 | (UI·로직 패치 뒤 추가) |

## 엔트리 재가져오기·실행용 후보 만들기 (#18)

1. 비공개 폴더에서 `umask 077`. 원본은 Release `entry-originals`에서 받고 SHA-256을 확인한다.
2. Codex: `python3 tools/ent_sanitize.py ORIGINAL.ent privacy/policy.json baseline.ent`, `sha256sum baseline.ent`가 위 baseline 값과 같은지 확인한다.
3. Claude 또는 누구나: `python3 tools/ent_privacy.py verify ORIGINAL.ent baseline.ent --policy privacy/policy.json`이 `"ok": true`인지 확인한다.
4. `python3 tools/ent_patch.py pipeline baseline.ent candidates/`, 그다음 `python3 tools/ent_inspect.py --strict candidates/*.ent`.
5. 엔트리 오프라인 편집기에서 `only-*.ent`와 마지막 누적 파일을 각각 불러오고, RUNTIME_MATRIX 해당 행을 채운다.
   - 결과에 파일 이름과 SHA-256(manifest 값)을 같이 적는다.
   - 실제 클라우드 쓰기와 로그인 계정은 쓰지 않는다.
6. 후보 파일, 덤프, 원본은 커밋·공개하지 않는다. 공개는 DoubDu 승인 뒤 Codex가 한다.
