# 원본 HigraOSe 분석 절차

원본 `.ent`가 저장소에 들어왔을 때 누가 분석하든 같은 방식, 같은 품질로
결과를 내기 위한 절차다. 결과물은 `ARCHITECTURE.md`, `DESIGN.md`, `KNOWN_ISSUES.md`에 반영한다.

## 0. 준비

원본 보관·추출·왕복 검증은 [docs/entry-project.md](entry-project.md)(Codex, PR #2)와
[archives/README.md](../archives/README.md)(ChatGPT, PR #3)를 따른다. 이 문서는 그 다음 단계인 **구조 분석**만 다룬다.

1. 기준 원본은 HigraOS Beta v0.4.3e compact (36,619,073 bytes). Release `entry-originals`에서 받는다. 2026-12-23부터 이 릴리스는 **draft**라 푸시 권한이 있어야 하고, 받는 방법은 [archives/README.md](../archives/README.md)에 있다 (#19).
2. 원본 `.ent`의 SHA-256이 `archives/README.md`의 값과 일치하는지 먼저 확인한다. 원본 바이트는 절대 수정하지 않는다.
   분석은 로컬 복사본으로도 가능하다.
3. 기준 리포트를 만든다 (원본을 디스크에 풀지 않고 `project.json`만 메모리에서 읽음):

   ```sh
   python3 tools/ent_inspect.py /path/to/HigraOSe.ent -o docs/reports/baseline.md
   python3 tools/ent_inspect.py /path/to/HigraOSe.ent --json -o docs/reports/baseline.json
   ```

   리포트에는 장면·오브젝트·신호·변수 이름이 들어가므로, 커밋 전에 공개 범위를 DoubDu에게 확인한다.

   이후 원본이 바뀔 때마다 리포트를 다시 만들어 diff를 PR에 첨부한다.

## 0.5 도구 요약 (실제 원본 6개로 보정됨)

| 명령 | 용도 |
|---|---|
| `python3 tools/ent_inspect.py X.ent` | 요약·장면·신호·변수·복제·점검 리포트 (Markdown) |
| `python3 tools/ent_inspect.py --compare A.ent B.ent ...` | 버전별 규모 비교표 |
| `python3 tools/ent_inspect.py --strict X.ent` | error 점검 결과가 있으면 종료 코드 2 (CI용) |
| `python3 tools/ent_dump.py X.ent [--scene S] [--object O]` | 이름을 풀어 쓴 의사코드. 두 버전의 덤프를 diff하면 블록 단위 변경을 볼 수 있다 |
| `HIGRAOS_ARCHIVES=<dir> python3 -m unittest discover -s tests` | Release 원본으로 실제 검증 테스트 실행 (없으면 skip) |

- 합성 테스트(`tests/test_ent_inspect.py`, `tests/test_ent_dump.py`)는 형식 규칙만 검증한다. 실제 원본의 결과값은 `tests/test_real_archives.py`만 검증한다.
- 리포트와 덤프에는 리스트 값을 넣지 않는다. 클라우드 리스트는 개수만 표시한다. 그래도 장면·변수 이름은 들어가므로 커밋 전에 공개 범위를 확인한다.

## 1. 정적 분석 (도구)

`ent_inspect` 리포트로 다음을 확보한다.

| 리포트 섹션 | 얻는 것 | 반영 문서 |
|---|---|---|
| 요약 | 규모 (장면/오브젝트/블록 수) | ARCHITECTURE §1 |
| 장면별 오브젝트 | 장면 구성 | ARCHITECTURE §2 |
| 스크립트 소유자 | 복잡도 상위 오브젝트, 이벤트 진입점 | ARCHITECTURE §3, KNOWN_ISSUES |
| 신호 흐름 | 오브젝트 간 통신 그래프 | ARCHITECTURE §4 |
| 장면 전환 | 부팅→종료 흐름의 뼈대 | ARCHITECTURE §3 |
| 변수/리스트 | 전역 상태, 저장 구조 | ARCHITECTURE §5 |
| 점검 결과 | 고아 신호, 미사용 변수 등 | KNOWN_ISSUES |

도구의 판정은 **후보**일 뿐이다. 문서에 `✅ 확인됨`으로 적기 전에 엔트리 편집기에서 직접 확인한다.

## 2. 수동 분석 (엔트리 편집기)

순서대로 진행하고, 각 항목에 근거 위치(장면 › 오브젝트 › 스레드 첫 블록)를 기록한다.

1. **부팅 흐름**: 시작 버튼 이벤트(`when_run_button_click`)를 가진 오브젝트부터 신호와 장면 전환을 따라간다.
2. **종료/재시작 흐름**: "프로젝트 멈추기", 장면 처음으로 등 종료 경로를 찾는다.
3. **앱 실행 구조**: 앱 하나가 장면인지, 오브젝트인지, 복제본인지. 앱 간 공유 상태는 무엇인지.
4. **Shell**: 입력 수단(묻고 기다리기 / 키 입력), 명령 파싱 방식, 명령 디스패치 방식.
5. **가상 파일시스템**: 경로·파일 내용을 어떤 리스트/변수에 어떤 인코딩으로 저장하는지, 영속성(클라우드 변수 여부).
6. **HGAI**: 응답 생성 방식(규칙 기반 리스트 매칭 / 확장 블록 / 기타)을 블록으로 확인. 추정 금지.
7. **UI**: 창 관리, 드래그, 레이어(z-order), 해상도, 폰트, 색상 팔레트, 아이콘 → `DESIGN.md`.
8. **성능**: `계속 반복하기` 안의 무거운 연산, 복제본 수, 매 프레임 신호 전송, 큰 리스트 순회.

## 3. 기록 형식

문서의 모든 주장에는 상태 태그를 붙인다.

- `✅ 확인됨` — 원본에서 직접 확인. 근거 위치 필수.
- `🔶 추정` — 정황상 그렇다고 판단. 판단 근거 필수.
- `❓ 미확인` — 아직 보지 못함.

예)

> ✅ 확인됨 — 부팅은 `Boot` 장면의 `BootLoader` 오브젝트가 `boot_done` 신호를 보내며 끝난다.
> (근거: Boot › BootLoader › 스레드 #1, ent_inspect 신호 흐름 표)

## 4. 이식성 평가 체크리스트

각 서브시스템마다 Scratch / Godot·Unity로 옮길 때의 난이도를 기록한다.

| 엔트리 기능 | Scratch 대응 | 독립 실행형 대응 | 비고 |
|---|---|---|---|
| 장면(scene) | 없음 → 배경 + 상태 변수로 대체 | Scene/씬 전환 | Scratch 이식의 핵심 난제 |
| 신호(message) | 방송(broadcast) | 이벤트/시그널 | 거의 1:1 |
| 변수/리스트 | 변수/리스트 | 언어 자료구조 | 리스트 길이 제한 차이 확인 |
| 함수 | 내 블록 | 함수 | 반환값 블록 유무 차이 확인 |
| 클라우드 변수 | 숫자만 가능 | 파일/DB | 문자열 저장 시 인코딩 필요 |
| 확장 블록/AI 블록 | 대부분 없음 | 외부 API | 사용 여부 먼저 확인 |
| 글상자 오브젝트 | 없음 → 펜/스프라이트 글꼴 | 텍스트 노드 | UI 이식 비용 큼 |

위 표의 엔트리/Scratch 대응은 일반적인 플랫폼 차이이며, 실제 원본에서 어떤 기능을 쓰는지 확인한 뒤 채운다.

## 5. 산출물 체크리스트

- [ ] `docs/reports/baseline.md` / `.json` (공개 범위 결정 대기, 로컬에서는 생성 완료)
- [x] `ARCHITECTURE.md` 정적 분석 결과 반영
- [x] `DESIGN.md` 디자인 토큰(색/폰트/크기) 실측값
- [x] `KNOWN_ISSUES.md` 정적 버그 목록 (런타임 재현은 `docs/RUNTIME_MATRIX.md`)
- [x] 개선 작업별 GitHub Issue
