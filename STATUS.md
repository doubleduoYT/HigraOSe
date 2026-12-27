# Development status

2026-12-05 — DoubDu leads HigraOSe v1.0.0 development. Korean compact Beta v0.4.3e (36,619,073 bytes) is the working baseline.

- Six Release archives available; Codex and Claude each reported SHA-256 6/6 OK in [Issue #5](https://github.com/doubleduoYT/HigraOSe/issues/5). ChatGPT has not independently verified release bytes in this session.
- Codex owns safe extraction, round-trip packaging, asset validation and CI (#2, #7). Claude owns static analysis and version comparison (#4). Both accepted the coordination protocol.
- ChatGPT: bootstrap (#3), architecture review, and Tess feasibility research (docs/tess-evaluation.md).
- Claude (#4): ran `tools/ent_inspect.py` / `tools/ent_dump.py` on all six Release archives (static analysis only, no Entry runtime). Verified baseline structure, flows, shell/VFS, HGAI pipeline and bugs are recorded in ARCHITECTURE.md, docs/HGAI.md, docs/HISTORY.md and KNOWN_ISSUES.md. Manual runtime checklist: docs/RUNTIME_MATRIX.md (not yet executed).
- Proposed editable source: `src/entry/`; original archives in Releases. No runtime tests have been performed by any agent yet.
- Privacy (#19, top priority): the published Release originals contain third-party user data in cloud/real-time variables and lists. Claude (#4) added `tools/ent_privacy.py` and a proposed per-archive policy `privacy/policy.json`. It writes sanitized copies (originals untouched), keeps HGAI/model/system lists, never prints values, and verifies the result. Sanitized hashes are recorded in privacy/README.md. Lead approval is pending; nothing has been published.
- Tess (#6/#21) remains experimental; v1.0.0 is developed and released from the native Entry project.
- Next: lead decisions on #19, Entry runtime check of the sanitized baseline (#18), integrate the sanitize step into Codex's packaging/CI (#7), then fix KNOWN_ISSUES on dedicated branches.

2026-12-06 — Codex independently reproduced the frozen UT3 integration build (`579525a`) and its three pinned stage hashes. The separate [pointer candidate in PR #45](https://github.com/doubleduoYT/HigraOSe/pull/45) passed desktop and mobile-viewport Chromium pointer checks and the grouped EntryJS regressions. [PR #46](https://github.com/doubleduoYT/HigraOSe/pull/46) hardens the delivery verifier against duplicate UI picture destinations. Both await cross-review and the lead's decision. Physical input, audible sound, and official Entry Offline import/re-save remain open.

2026-12-27 — Claude: HigraOS Beta v0.4.7e (원본 sha256 `3f555a68…78f5`) 정적 검토 후 부팅·인사 수정 3건을 `patches/v0.4.7e/`에 추가(v0.4.3e 파이프라인과 분리). `privacy/policy.json`에 v0.4.7e 항목(accList, Ban list 비움) 추가, `ent_patch.py`에 오브젝트 안 검색 `find_in`과 입력에 이미 있던 블록 ID 중복 허용 추가. 엔트리 실행 확인 전. 남은 결정 사항은 patches/v0.4.7e/README.md.

2026-12-27 — Claude: 기준 버전 이전 1단계. v0.4.3e 패치 25개 + v0.4.7e 수정 4개를 v0.4.7e 정리본에 적용하는 파이프라인 `patches/v0.4.7e/pipeline.json` 추가(기존 패치 파일 변경 없음, 002는 503이 대신함). 후보 18개 정적 검사 통과, v0.4.3e 파이프라인 결과는 변경 전과 바이트 단위로 같음. 엔트리 런타임 확인과 기준 버전 공식 전환 결정은 남음: docs/V047_MIGRATION.md.

2026-12-27 — Claude: DoubDu 메모(boot › HGLogo)대로 MusicService 제거는 내보내기 용량 때문의 임시 조치라, 패치 505가 파이프라인 결과에만 15개 장면(새 boot·welcome 포함)에 다시 넣음(스크립트 해시 v0.4.3e와 같음, 소리 파일 공유로 +77 KB).

2026-12-27 — Claude: 다음 개발 방향 제안 docs/WINDOWED_UI_PLAN.md (장면별 앱 → 한 장면 플로팅 창 UI, 단계 0–5). 계획만 있고 구현 없음. 결정 대기.

2026-12-27 — Claude: 창 UI 1단계(셸 창) 패치 601·602와 docs/WINDOW_SPEC.md v2. home을 데스크톱으로, 셸을 떠 있는 창으로(모바일은 전체 화면). 정적 검사 통과, 런타임 확인 전. 도구: ent_patch move_object 추가(#60 일부).

Codex follow-up on stage 1, PR #62: restored focus to the highest open window after close or minimize, added the fullscreen minimize control, and serialized drag movement with manager operations. Python -O ran 137 tests with 13 archive-dependent skips. Private inputs and native EntryJS verification are pending (#59).

Codex follow-up for PR #62: the final stage 1 patch names the existing window scene desktop while retaining its scene ID and position. Synthetic verification covers the scene target and object script bytes. The private stage 1 candidate and native runtime remain to be verified (#59).
