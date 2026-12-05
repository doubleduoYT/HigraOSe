# HigraOSe Roadmap

> 원칙: **현재 HigraOSe의 완성이 최우선.** 미래의 Linux 기반 버전이나 자체 커널을 이유로
> 지금의 엔트리 프로젝트를 과도하게 복잡하게 만들지 않는다.

## 전체 마일스톤 (PR #3, ChatGPT)

- [ ] Import original HG OS history and HigraOS Beta v0.4.3e; verify checksums.
- [ ] Develop safe extraction, reference validation and lossless repackaging; test on Entry.
- [ ] Audit current behavior, document interfaces and fix reproducible issues.
- [ ] Complete HigraOSe v1.0.0.
- [ ] Port to Scratch.
- [ ] Standalone Godot or Unity simulator.
- [ ] Explore Ubuntu (HigraOSu) and Arch (HigraOSa) editions.
- [ ] Research customized Linux and independent Higra kernel (long term).

아래는 HigraOSe v1.0.0까지의 세부 단계다.

## Phase 0 — 저장소 기반 (진행 중)

- [x] `develop` 브랜치, README (DoubDu)
- [ ] 협업 규칙·원본 관리 설계 — `AGENTS.md`, `docs/entry-project.md` (Codex, PR #2) / `AGENTS.md`, `STATUS.md`, `archives/` (ChatGPT, PR #3) → **두 PR의 `AGENTS.md`와 레이아웃 제안 통합 필요**
- [ ] 분석 문서 뼈대, 분석 절차, `.ent` 정적 분석 도구 `tools/ent_inspect.py` (Claude, PR #4)
- [ ] 라이선스, 서드파티 리소스 공개 범위 결정 (DoubDu)

## Phase 1 — 원본 가져오기와 분석

- [ ] 과거 아카이브 4개 + 기준 원본 v0.4.3e 업로드, SHA-256 대조 (DoubDu, Issue #1)
- [ ] 안전한 추출 → 무수정 재패키징 → 엔트리 재가져오기 왕복 확인 (Codex 주도)
- [ ] `ent_inspect` 기준 리포트, 원본 형식에 맞춘 판정 규칙 보정 (Claude)
- [ ] 부팅→종료 흐름, 장면/신호/변수 구조 → `ARCHITECTURE.md` (Claude)
- [ ] Shell, 가상 파일시스템, HGAI 구현 방식 확인
- [ ] UI 실측 → `DESIGN.md`
- [ ] 버그·성능 병목 → `KNOWN_ISSUES.md`, 항목별 Issue
- [ ] 과거 버전과 비교해 기능 변천 기록 (선택)

## Phase 2 — HigraOSe 안정화

- [ ] 재현 가능한 버그 수정 (우선순위: 데이터 손실 > 멈춤 > 오동작 > 표시)
- [ ] 성능 병목 개선
- [ ] 미사용 신호/변수 정리 (동작 영향 확인 후)

## Phase 3 — HigraOSe v1.0.0

- [ ] DoubDu가 1.0 기능 범위 확정
- [ ] 기능 구현, UX 개선
- [ ] 릴리스 (develop → main, DoubDu 승인)

## Phase 4 — 이식 준비

- [ ] 서브시스템별 이식성 평가 (Scratch / Standalone)
- [ ] 플랫폼 독립 사양 문서 (상태, 신호, 파일시스템 포맷)
