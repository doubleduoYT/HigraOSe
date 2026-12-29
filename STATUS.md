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

2026-12-27 — Claude: 창 UI 2단계(음악 창) 패치 603. 음악 앱 내용을 home 창으로, more·셸에서 여는 길 연결, 스펙트럼 복제본 정리. 정적 검사 통과, 런타임 확인 전.

2026-12-27 — Claude: 창 UI 3단계(전화·문자 창) 패치 604·605, 공용 make_window. 통화 중 창 닫기는 전화 종료로 처리. 정적 검사 통과, 런타임 확인 전.

2026-12-27 — Claude: 창 UI 4단계(설정·전원·HGAI 창) 패치 606–608. HGAI는 쪽 6개짜리 창 하나. 정적 검사 통과.

2026-12-27 — Claude: 런타임 첫 확인(DoubDu 화면)에서 전화·문자 창 글상자 크기 오류 → 크기를 배율 비율로 바꾸도록 고침. 609 열기·닫기 애니메이션(opclAnim이 창 자리·크기로).
2026-12-27 — Codex, #59. Floating-window tooling adds ordered scene creation, explicit object moves and reference remapping, template-cloned text boxes and sprites, and final checks for dangling native scene/object references. The nine original window assets have a SHA-256 manifest under `assets/window-ui/`. Both Python modes passed 132 tests with 13 archive-dependent skips. A synthetic existing patch produced identical project bytes with the old and new tools. Real v0.4.3e/v0.4.7e rebuilds and stage 1 runtime checks need the existing private sanitized inputs, ringtone and stage 1 implementation. Claude coordination is tracked in #59. Tooling review is open in [PR #61](https://github.com/doubleduoYT/HigraOSe/pull/61).

2026-12-27 — Claude: 창 UI 5단계(610 정리: 창이 된 장면 12개 삭제). Codex #61 도구를 합침(출력 바이트 동일 확인). 609 애니메이션 다듬기(단계·감속·투명도, 창이 다 그려질 때까지 유지). bootL·welcomeL은 DoubDu 결정 대기로 남김.

2026-12-27 — Claude: 창 UI 후보를 고정 Tess(EntryJS 4.0.22) 플레이어로 직접 실행·녹화(integration/window-demo.mjs). 창 7개 열기·끌기·최소화·닫기 확인. 실행에서 찾은 문제로 611(독을 창 앞에), 612(셸 줄 수 한도 18), 창 자리·배율 조정, 빈 창 본문 이름 표시 수정. 자세한 내용 docs/WINDOW_SPEC.md §19. 공식 편집기 가져오기·소리·터치는 미확인.

2026-12-28 — Claude: 613 작은 독(0.42배, 화면 아래 띠)과 창 자리 재조정, Tess 실행 확인. 다음 계획 docs/ROADMAP_NEXT.md(리모델링 준비 → 창 동작 → 시험·성능 → 새 기능).

2026-12-28 — Claude: 614 왼쪽 아래 런처(버튼 + 앱 7개 패널), Tess 실행 확인. 발견: 글상자에 투명도 효과를 쓰면 EntryJS 런타임 오류로 작품이 멈춤(WINDOW_SPEC §21).

2026-12-28 — Claude: 리모델링 준비 R1–R3. 디자인 값을 patches/v0.4.7e/theme.json으로 모음(빌드 22개 바이트 동일 확인), window-demo에 상태 확인·종료 코드·report.json, 화면 비교 window_compare.py(밀림 2픽셀 허용), 새 앱 추가 문서 docs/ADD_APP.md, tests/test_window_theme.py. 화면 비교로 런처 버튼이 처음에 배경 뒤에 깔리던 문제를 찾아 614에서 고침.

2026-12-28 — Claude: 둥근 창 시제품(셸, theme window.rounded + assets/window-round/build.py)과 window-demo 창 경계 검사. 엔트리는 창 밖을 잘라 그리지 못해 넘침은 검사로 찾는다. 첫 결과 설정·HGAI·전원 부품 일부가 창 밖(WINDOW_SPEC §22). Tess 실행 통과.
2026-12-28 — Claude: 7개 창 모두 둥글게, 경계 검사를 불투명 부분 기준 + 모서리 검사로, 남은 넘침 4개 수정(615: 배경 3개 크기, 설정 판 그림·위치). Tess에서 넘침 0, 기본으로 실패 처리.
2026-12-28 — Claude: 런처를 왼쪽 아래 모서리에서 커지는 사분원 메뉴로 개편(614, 판·단추 그림은 build.py가 theme로 그림). Tess 실행 통과.
2026-12-28 — Claude: 런처 버튼을 HG 로고(사분원)로, 누르면 로고가 커지며 무지개가 메뉴로 번지는 애니메이션(16단계). Tess 실행 통과.
2026-12-28 — Claude: 616 트레이(시계·날짜), 음악 미니 플레이어(음악 앱 원래 단추), 문자·전화 알림 토스트, 독 열림·최소화 표시점. Tess 시연 통과. 음악 창 startStop의 투명한 곳 누르기 문제 기록(D5).
2026-12-28 — Claude: 617 창 최대화(제목 두 번 누르기·복귀 단추), 끌기 범위(독 위), 전체 화면 창일 때 독 숨기기, 런처 길게 누르기 창 전환(열린 창 점), 음악 창 일시정지 단추 칸 누르기(D5). Tess 시연 통과.
2026-12-28 — Claude: 618 작은 앱(계산기·시계·메모) 창, 런처 고리 3개로 10개 앱, 타이머 끝 알림, 메모 = 셸 notes.txt. Tess 시연 통과.
2026-12-28 — Claude: 619 홈 위젯(시계·날씨, HG OS 2 블록 동작 재활용, 날씨 확장 블록), 예전 런처 화면(설정 창 내용) 지움 → 새 설정 창(홈 위젯 켜기/끄기). 날씨 실제 값은 엔트리 사이트 확인 필요(Tess는 외부 요청 막음).
2026-12-28 — Claude: 620 최소화·되돌리기·최대화 애니메이션, 독·위젯 서서히 숨기기/보이기. 글상자는 엔트리에 투명도 효과가 없어 숨기기만(Tess 확인).
2026-12-28 — Claude: 설정 항목(24시간 시계·애니메이션 끄기, 621), 런처 창 전환 메뉴 깔끔한 배치(614), 셸 빠른 입력 끊김·누락 고침(622), 부팅 로딩 막대 고침(506), 시연 녹화에 소리.
2026-12-28 — Claude: 셸 긴 줄 96글자에서 접기(622), 파일 관리자(앱 11, 623).
2026-12-28 — Claude: 셸 출력 빠르게(622: help 14.4→1.0초), 날씨 앱(앱 12, 624, 실제 날씨 값은 엔트리에서 확인 필요).
2026-12-29 — Claude: 출시 준비(크기 15.85→15.38 MB, 셸 다시 열면 엔터 안 먹던 버그, 다시 켤 때 로딩 막대 확인, 두 번 누르기 0.5초), 날짜 이벤트 알림(625).
2026-12-29 — Claude: v0.5.0e 출시 준비. 버전 패치(626), docs/RELEASE_v0.5.0e.md, KNOWN_ISSUES KI-018 갱신·KI-019 추가. 엔트리 사이트에서 가져오기·실제 날씨·모바일은 사람이 확인해야 함.
