# HigraOSe Roadmap

> 원칙: **현재 HigraOSe의 완성이 최우선.** 미래의 Linux 기반 버전이나 자체 커널을 이유로
> 지금의 엔트리 프로젝트를 과도하게 복잡하게 만들지 않는다.

## 전체 마일스톤 (PR #3, ChatGPT)

- [x] Publish six historical Release assets; Codex and Claude report checksum verification 6/6.
- [ ] Evaluate Tess as an optional source representation (without changing the baseline).
- [ ] Develop safe extraction, reference validation and lossless repackaging; test on Entry.
- [ ] Audit current behavior, document interfaces and fix reproducible issues.
- [ ] Complete HigraOSe v1.0.0.
- [ ] Port to Scratch.
- [ ] Standalone Godot or Unity simulator.
- [ ] Explore Ubuntu (HigraOSu) and Arch (HigraOSa) editions.
- [ ] Research customized Linux and independent Higra kernel (long term).

## Phase 0 — 저장소 기반

- [x] `develop` 브랜치, README (DoubDu)
- [x] 원본 6개 Release 업로드, SHA-256 확인
- [ ] `AGENTS.md`와 레이아웃 제안 통합 (#2/#3, KI-003)
- [ ] 라이선스, 서드파티 리소스(음악 4곡, 폰트) 공개 범위 결정 (DoubDu)

## Phase 1 — 분석 (정적 분석 완료, 런타임 대기)

- [x] `ent_inspect` 실제 원본 기준 보정, `ent_dump` 의사코드 덤프 (Claude, #4)
- [x] 6개 버전 규모·기능 비교 → `docs/HISTORY.md`
- [x] v0.4.3e 구조·흐름·셸·VFS·음악·HGAI → `ARCHITECTURE.md`, `docs/HGAI.md`
- [x] 디자인 토큰 실측 → `DESIGN.md`
- [x] 정적 버그 목록 → `KNOWN_ISSUES.md` (KI-004–018), Issue #8–#20
- [ ] 안전 추출·왕복 재패키징·하드링크 처리 (Codex, #7, KI-016)
- [ ] 엔트리 런타임 검증 → `docs/RUNTIME_MATRIX.md` (원본 vs 재패키징본)
- [x] 개인정보 정리 도구와 정책 제안 (`tools/ent_privacy.py`, `privacy/`, #19)
- [ ] 정책 승인, Release 원본 비공개 전환, 정리본 공개 (DoubDu)

## Phase 2 — 안정화 (각 항목 별도 브랜치 + PR, 런타임 재현 후)

우선순위: 데이터·개인정보 > 입력 불가 > 오동작 > 표시 > 정리.

1. KI-017 사용자 데이터 제거 방침 적용 (추출본 기준)
2. KI-004 모바일 셸 입력
3. KI-009 디버그 오버레이 기본 끄기, 부적절 문구 제거
4. KI-005 capsLock 키 코드, KI-008 lock/logout 동작
5. KI-006 중복 분기 제거, 버전 상수화
6. KI-007 경로 정규화, KI-018 셸 출력 성능
7. KI-010–012 죽은 상태·신호·스레드 정리 (동작 영향 확인 후)
8. KI-014 HGAI 문자열 결합 검증과 보강

## Phase 3 — HigraOSe v1.0.0

- [ ] DoubDu가 1.0 기능 범위 확정. 결정할 것: 전화·메시지 앱(KI-015) 구현/제거/숨김, 잠금 암호, 파일 영속성(클라우드 저장 여부)
- [ ] MusicService 복제 유지 전략 (KI-013): 도구로 동기화 vs 구조 변경 (아키텍처 결정, DoubDu 승인)
- [ ] 버전 문자열·정보 화면 정리, 릴리스 노트
- [ ] 런타임 매트릭스 전 항목 통과 후 릴리스 (develop → main, DoubDu 승인)

## Phase 4 — 이식 준비

- [ ] 플랫폼 독립 사양: 장면 흐름, 신호, 셸 명령, VFS 형식, HGAI 데이터·가중치 내보내기
- [ ] Scratch: 장면 → 상태 변수, 글상자 → 문자 렌더러, 리스트 길이 확인
- [ ] Godot/Unity: 상주 음악 서비스 하나로 통합, HGAI 데이터 파일화
