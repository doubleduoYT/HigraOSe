# HigraOSe Roadmap

> 원칙: **현재 HigraOSe의 완성이 최우선.** 미래의 Linux 기반 버전이나 자체 커널을 이유로
> 지금의 엔트리 프로젝트를 과도하게 복잡하게 만들지 않는다.

## Phase 0 — 저장소 기반 (진행 중)

- [x] `develop` 브랜치, README (DoubDu)
- [ ] 협업 규칙 `AGENTS.md`, 원본 관리·검증 설계 `docs/entry-project.md` (Codex, PR #2)
- [x] 문서 뼈대 (`ARCHITECTURE`, `DESIGN`, `ROADMAP`, `KNOWN_ISSUES`)
- [x] 원본 분석 절차 `docs/ANALYSIS_GUIDE.md`
- [x] `.ent` 정적 분석 도구 `tools/ent_inspect.py` + 테스트
- [ ] 기준 원본(HigraOS Beta v0.4.3e) 확보, 공개 범위 확정 (DoubDu, Issue #1)
- [ ] 원본 무수정 추출 → 재패키징 → 엔트리 재가져오기 왕복 확인 (Issue #1)

## Phase 1 — 원본 분석

- [ ] 기준 리포트 `docs/reports/baseline.md`
- [ ] 부팅→종료 흐름, 장면/신호/변수 구조 확인 → `ARCHITECTURE.md`
- [ ] Shell, 가상 파일시스템, HGAI 구현 방식 확인
- [ ] UI 실측 → `DESIGN.md`
- [ ] 버그·성능 병목 목록 → `KNOWN_ISSUES.md`, 항목별 Issue

## Phase 2 — HigraOSe 안정화

- [ ] 재현 가능한 버그 수정 (우선순위: 데이터 손실 > 멈춤 > 오동작 > 표시)
- [ ] 성능 병목 개선
- [ ] 미사용 신호/변수 정리 (동작 영향 확인 후)

구체 항목은 Phase 1 결과에 따라 정한다.

## Phase 3 — HigraOSe 기능 완성

- [ ] DoubDu가 정한 1.0 기능 범위 확정
- [ ] 기능 구현, UX 개선
- [ ] 1.0 릴리스

## Phase 4 — 이식 준비

- [ ] 서브시스템별 이식성 평가 (Scratch / Standalone)
- [ ] 플랫폼 독립 사양 문서 (상태, 신호, 파일시스템 포맷)
- [ ] Scratch Edition 착수 여부 결정

## 이후 (장기)

Standalone Edition → HigraOSu / HigraOSa → 자체 Higra 커널 기반 HigraOS.
각 단계는 앞 단계 완료 후 별도 저장소에서 계획한다.
