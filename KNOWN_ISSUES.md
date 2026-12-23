# Known Issues

> 기준: HigraOS Beta v0.4.3e (36,619,073 bytes). 아래 원본 이슈는 모두 **정적 분석**(블록 코드)으로 찾았다.
> 엔트리에서 재현해 본 것은 KI-016(가져오기·하드링크)뿐이다. 나머지 재현 절차는 런타임 검증용이다 ([docs/RUNTIME_MATRIX.md](docs/RUNTIME_MATRIX.md)).
> 근거 위치 표기: `장면 › 오브젝트 Tn`(ent_dump 스레드 번호) 또는 `함수 이름`.
> 재현 도구: `python3 tools/ent_dump.py <ent> --scene <장면>`.

## 기록 형식

```
### KI-<번호>: <제목>
- 상태: open / in-progress / fixed (PR 링크) · 분류 · 심각도
- 위치:
- 내용 / 재현 / 기대 동작:
- 근거: ✅ 정적 확인 / 🔶 추정 / 🧪 런타임 미검증
- Issue: #
```

## 저장소·프로세스

### KI-001: 원본 프로젝트 미제공
- 상태: **resolved** — Release `entry-originals`에 6개 업로드, SHA-256 6/6 일치 (Codex, Claude 각자 확인, Issue #5).

### KI-002: README의 깨진 링크
- 상태: fixed by PR #3.

### KI-003: `AGENTS.md`와 저장소 레이아웃 제안 중복
- 상태: open · process · major
- 내용: PR #2와 #3이 서로 다른 `AGENTS.md`를 추가한다. 추출본 위치도 `project/`와 `src/entry/`로 갈린다 (현재 #3의 `src/entry/` 쪽으로 수렴하는 중).
- 해결: 하나로 통합하고 DoubDu가 최종 결정.

## 원본 (v0.4.3e)

### KI-004: 모바일/태블릿 셸 입력이 명령을 실행하지 못함
- 상태: **in-progress** (PR #26, 정적 확인, 런타임 🧪) · bug · **major**
- 위치: shell › screen T3, shell › bg1 T1 (0.4.3e에서 추가)
- 내용: `ask_and_wait` 답을 `셸 출력`으로 화면에 찍은 뒤 `셸 명령 실행`을 부른다. 그런데 `셸 입력줄`에 답을 넣지 않는다. 그래서 이전 입력줄(보통 빈 문자열)이 실행된다.
- 기대: 답이 `셸 입력줄`로 들어가 실행되고, 프롬프트가 다시 출력돼야 한다.
- 근거: ✅ / 🧪
- Issue: #8

### KI-005: 위쪽 화살표(키 38)가 capsLock을 토글함
- 상태: **in-progress** (PR #26, 정적 확인, 런타임 🧪) · bug · minor
- 위치: shell › keyb (`when_some_key_pressed("38")`)
- 내용: Caps Lock 키 코드는 20이다. 38은 ArrowUp이라 방향키를 누르면 대소문자가 바뀐다. 이 키를 history 탐색에 쓰려 했던 것인지는 🔶.
- 근거: ✅
- Issue: #9

### KI-006: 도달할 수 없는 중복 셸 명령 분기와 버전 문자열 불일치
- 상태: **in-progress** (PR #26, 정적 확인, 런타임 🧪) · structure · minor
- 위치: 함수 `셸 명령 실행`
- 내용: `help`, `whoami`, `id`, `hostname`, `uname`은 if-else 사슬에 두 번 나온다. 뒤쪽 분기는 앞에서 먼저 걸려 실행되지 않는다. 두 명령 세트("EntryLinux" 계열)가 합쳐진 흔적이다. reboot 메시지, `neofetch`, `uname` 출력의 버전 문자열은 `0.3.5e`다 (프로젝트는 0.4.3e).
- 기대: 하나만 남기고, 버전은 상수 변수 한 곳에서 관리.
- 근거: ✅
- Issue: #10

### KI-007: VFS 경로 정규화 누락과 항목 순서 변경
- 상태: open · bug · minor
- 위치: 함수 `셸 경로 해석`, `셸 부모 경로`, `셸 명령 실행`(write/append)
- 내용: `./x`, `a/../b` 같은 중간 `.`/`..`를 정규화하지 않는다. 그래서 같은 파일이 다른 경로 문자열로 만들어질 수 있다. `write`/`append`는 항목을 지우고 끝에 다시 추가하기 때문에 `ls`/`tree`의 순서가 바뀐다.
- 근거: ✅ (코드) / 🧪 (동작)
- Issue: #11

### KI-008: 셸 `lock`이 잠금 화면이 아니라 welcome으로 이동
- 상태: **in-progress** (PR #26, 정적 확인, 런타임 🧪) · ux · minor
- 위치: 함수 `셸 명령 실행` (`lock`, `logout` 분기 모두 `start_scene(#welcome)`)
- 내용: 전원 메뉴의 잠금은 #lock으로 간다. 그런데 셸 `lock`은 `logout`과 똑같이 동작한다.
- 기대: `lock` → #lock, `logout` → #welcome (DoubDu 확인 필요).
- 근거: ✅
- Issue: #12

### KI-009: 셸 디버그 오버레이 기본 활성화와 부적절한 문구
- 상태: **in-progress** (PR #26, 정적 확인, 런타임 🧪) · ux · major (공개 프로젝트 기준)
- 위치: shell › ovlay
- 내용: `디버그 모드` 초기값이 1이라 FPS/버퍼 오버레이가 매 프레임 그려진다. 한 분기에 부적절한 문구가 들어 있다. 이 분기는 `입력 버퍼`가 항상 비어 있어 현재는 도달하지 않는다. FPS 측정 스레드는 `when_run_button_click`으로 시작하므로 장면 전환 뒤에는 다시 시작되지 않을 수 있다 🔶.
- 기대: 기본은 끄고, 문구는 제거한다.
- 근거: ✅ / 🧪(성능 영향)
- Issue: #13

### KI-010: 쓰기만 하는 상태 변수, 계속 늘어나는 리스트, 전원 상태 불일치
- 상태: open · structure · minor
- 내용:
  - 리스트 `1`: boot › (1)엔트리봇 T1이 부팅마다 100개씩 추가하고, 읽는 곳이 없다. 재부팅할수록 커진다.
  - `출력 버퍼`, `셸 커서 표시`, `셸 CR 무시`, `OS 전원 상태`, `OS 마지막 전원 명령`: 쓰기만 하고 읽지 않는다.
  - `시간`, `.`, `/`: 참조가 없다.
  - `idk`(HGAI5): 1로 설정되는 곳이 없어 종료 조건이 죽은 코드다.
  - `입력 버퍼`: 읽기만 하고 채우는 곳이 없다.
  - powerMenu의 reboot/powerOff는 셸과 달리 `OS 전원 상태`를 기록하지 않는다.
- 근거: ✅ (ent_inspect 점검 결과)
- Issue: #14

### KI-011: 보내는 곳 없는 신호와 쓰이지 않는 리소스
- 상태: open · structure · minor
- 내용: 신호 `config_san`은 ovlay가 받지만 보내는 곳이 없다. 신호 `14`는 사용되지 않는다. HGAI2의 소리 `강아지 짖는 소리`는 참조되지 않는다. 오브젝트 HGAI, HGAI1, 개발자 목록, musicBackground에는 스크립트가 없다(정적 표시용이면 정상 🔶).
- 근거: ✅
- Issue: #14

### KI-012: 실행되지 않는 스레드와 시작 이벤트 중복 가능성
- 상태: open · bug · minor
- 내용: home › opclAnim의 스레드 1개와 HGAI3 › Background의 `play_bgm` 스레드는 이벤트 블록 없이 시작한다 ✅. 엔트리 규칙상 실행되지 않을 것으로 예상한다 🧪. 또 대부분 장면에 `when_run_button_click → start_scene(자기 장면)`이 있어서, 시작 장면에서 `when_scene_start` 스크립트가 두 번 돌 수 있다 (가능성만 정적으로 확인, 🧪).
- 근거: ✅ (헤드리스) / 🧪 (중복 시작)
- Issue: #14

### KI-013: 음악 서비스 15–16중 복제
- 상태: open · structure · major (유지보수)
- 위치: 모든 장면 › MusicService(440블록 ×15), MusicSpectrumDriver(128블록 ×16)
- 내용: 장면 전환 때 스크립트가 멈추는 엔트리 특성 때문에 넣은 복제다. 전체 블록의 46%를 차지한다. 수정하려면 15–16곳을 똑같이 고쳐야 하고, 사본마다 소리도 따로 들고 있다.
- 방향: 엔트리 안에서는 "한 곳에서 고치고 도구로 복제를 동기화"하는 방식이 현실적이다 (`ent_inspect` 복제 검출 활용). 장면이 없는 Scratch나 상주 노드가 있는 Godot/Unity에서는 하나로 합칠 수 있다. 구조 변경이므로 DoubDu 승인 필요.
- 근거: ✅
- Issue: #15

### KI-014: HGAI 문자열 결합과 문자열 비교 가정
- 상태: open · bug 위험 · minor
- 위치: HGAI4 › HGAI2
- 내용: 응답 조각을 `calc_basic(…, "PLUS", …)`로 이어 붙인다. 숫자처럼 보이는 조각끼리는 덧셈이 될 수 있다. 이진 탐색은 엔트리의 `LESS` 문자열 비교가 코드포인트 순이라고 가정한다.
- 근거: 🔶 / 🧪 — 엔트리에서 숫자형 질문과 정렬 경계 질문으로 확인 필요.
- Issue: #16

### KI-015: 전화·메시지 앱은 자리표시자
- 상태: open · feature gap
- 내용: call과 mesg 장면에는 열기 애니메이션과 뒤로 버튼만 있다. 이것을 기능 버그로 보지 않고 v1.0.0 범위 결정 항목으로 둔다.
- 근거: ✅
- Issue: #17

### KI-016: 하드링크가 든 아카이브의 가져오기 호환성
- 상태: **resolved** · process · major (2026-12-23 런타임 확인)
- 내용: 0.4.3e tar에는 하드링크가 60개 있다. 엔트리가 이 파일을 정상적으로 가져오는지, 재패키징할 때 하드링크를 유지할지 실파일로 펼칠지 정해야 한다. 안전 추출 규칙이 "링크 거부"라면 기준 원본이 거부된다 (PR #7 참고).
- 결과: 엔트리 오프라인 2.1.28은 **하드링크를 거부하지 않고 그대로 유지한다.** 편집기의 unpack 필터는 `SymbolicLink`만 거른다. 정리본 `aba9fd4eddba`를 가져온 뒤 `%APPDATA%\Entry\temp`는 경로 1,318 · 고유 inode 1,258 · `nlink>1` 경로 64(그룹 4) = 추가 링크 항목 **60**. 편집기 번들 `node-tar`로 같은 설정으로 다시 포장하면 바이트는 달라지지만 `ent_package.py compare`가 "identical: 1318 file SHA-256 hashes and 2243 directory paths and 60 hard links"를 보고한다. → 세 갈래 중 **"60 유지"**. 재패키징 규칙은 하드링크 유지로 확정해도 된다.
- 남은 부분: 편집기 **UI의 "작품 저장하기"**를 거친 저장은 검증되지 않았다 (pack 경로를 외부에서 동일 설정으로 재현). `project.json` 재작성(`changeObjectsPath(toExternal)` + `JSON.stringify`) 차이는 미확정. A2·A3은 화면 확인이 남아 있다.
- 근거: ✅ (tar 구조) / ✅ (가져오기·재포장 실측, 2026-12-23) / 🧪 (UI 저장 경로)
- 절차·전문: [docs/OFFLINE_IMPORT_A1.md](docs/OFFLINE_IMPORT_A1.md) §4
- Issue: #18

### KI-017: 원본 리스트의 사용자 데이터 (개인정보)
- 상태: **in-progress** · privacy · **critical** (공개 Release 자산에 이미 포함)
- 내용: 클라우드·실시간 변수와 리스트(0.4.x `accList`, 과거 버전의 계정·메시지·요청·방문자 리스트, `PW`)에 다른 사용자가 쓴 값이 저장돼 있다. 이 원본들은 이미 공개 Release에 올라가 있다. 값은 어떤 문서·이슈에도 옮기지 않는다.
- 진행: 공통 정책 `privacy/policy.json`을 Codex 생성기(`ent_sanitize`)와 Claude 검증기(`ent_privacy`)가 함께 읽는다. **원본은 그대로 두고 정리된 복사본**을 만든다. HGAI·가중치·시스템 리스트는 유지하고, 정리 대상은 `cloud: local`. 동작 패치: 닉네임 수집 삭제, 빈 닉네임 Guest (`patches/001`, `002`). 자세한 내용은 [privacy/README.md](privacy/README.md), [patches/PIPELINE.md](patches/PIPELINE.md).
- 남은 결정 (DoubDu): 정책·baseline 해시 승인, Release 원본 비공개 전환, 정리본 공개, 레거시 3개 `PW` 처리, `user` 제거 여부(**여전히 미결** — A1은 끝났지만 `user` 제거본 가져오기는 도달하지 못했다, [docs/OFFLINE_IMPORT_A1.md](docs/OFFLINE_IMPORT_A1.md) §4). 최상위 `nickname` 키는 **존재하지 않음**이 확인돼 정리 대상에서 제외한다.
- 근거: ✅ (개수·종류만 확인)
- Issue: #19

### KI-018: 셸 출력 성능
- 상태: open · performance · minor
- 위치: 함수 `셸 출력`, `셸 파일 찾기`
- 내용: 블록 수준에서 문자 하나마다 화면 문자열 전체를 다시 만든다. 실제 비용(O(n²) 여부)은 엔트리 문자열 구현에 따라 다르다 🔶. 파일 찾기는 찾은 뒤에도 끝까지 돈다. `tree`/`cat`처럼 출력이 큰 명령에서 지연이 생길 것으로 보인다 🔶.
- 근거: ✅ (코드) / 🧪 (체감 지연)
- Issue: #20

### KI-019: 엔트리 오프라인 2.1.28 가져오기 결함 (상용 제품, 아카이브와 무관)
- 상태: open · upstream · minor (우회 가능)
- 내용: (1) `loadProject`는 `removeDirectoryRecursive(userData/temp)` 직후 `fs-extra.moveSync(uploads/<id>/temp → userData/temp, {overwrite:true})`를 호출하는데, 이 단계에서 가져오기가 실패할 수 있다. 같은 인자로 외부에서 재현하면 성공하므로 **비결정적 실패**다. (2) `ipcMainHelper`가 `m.error("loadProject failed, ${e.message}")` 식으로 템플릿 리터럴이 아닌 **쌍따옴표 리터럴**을 쓴다. `${e.message}`가 그대로 로그에 남아 실제 원인을 알 수 없다. (1)의 진단이 막히는 이유가 (2)다.
- 영향: 이 저장소의 아카이브·도구 문제가 아니다. 실패해도 같은 파일을 다시 열면 성공한다. 다만 A1 이후의 런타임 검증(B–I)에서 가져오기 재시도가 필요할 수 있다.
- 별건(환경): 좀비 `Entry.exe` 프로세스가 Electron single-instance lock을 쥐면 새 인스턴스가 조용히 종료된다. `--user-data-dir`로 프로필을 분리해 우회한다.
- 심볼릭 링크 권한 오류는 이번 실행에서 **발생하지 않았다** — 아카이브에 심볼릭 링크가 0개이고 편집기도 심볼릭 링크만 거른다. Windows 심볼릭 링크 권한 문제는 추출 도구(개발자 모드 미설정) 쪽 환경 문제이지 제품 결함이 아니다.
- 근거: ✅ (`main.bundle.js` 정적) / ✅ (실행 로그 1건)
- Issue: #18
