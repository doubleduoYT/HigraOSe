# HigraOSe Architecture

> 기준: **HigraOS Beta v0.4.3e (한국어 compact, 36,619,073 bytes,
> SHA-256 `ca23cd1740eb48ccc877cd3b230aeb4144fbf34cc0a697253ae29036d32845df`)**.
> 359,689,257-byte 아카이브는 기준이 아니다.
>
> 상태 태그: `✅ 정적 확인` (project.json 블록 코드에서 직접 확인, 근거 위치 표기) ·
> `🔶 추정` (근거 표기) · `❓ 미확인` · `🧪 런타임 미검증`.
> **이 문서의 모든 항목은 정적 분석 결과다. 엔트리에서 실행해 본 항목은 아직 없다.**
> 블록이 "있다"는 것(✅)과 그 블록이 "실행된다/효과가 난다"는 것(🧪)은 다르다. 장면 전환 뒤 전역 값 유지,
> 편집기 저장·다시 열기 동작, 죽은 분기·이벤트 없는 스레드, 음악 연속성은 모두 엔트리 동작에 기댄 **예상**이다.
> 런타임 검증 절차는 [docs/RUNTIME_MATRIX.md](docs/RUNTIME_MATRIX.md).
>
> 도구: `tools/ent_inspect.py`(구조·참조·점검), `tools/ent_dump.py`(이름을 풀어 쓴 의사코드).
> 재현: `python3 tools/ent_inspect.py HigraOS-Beta-v0.4.3e.ent`,
> `python3 tools/ent_dump.py HigraOS-Beta-v0.4.3e.ent --scene shell`.
> 관련 문서: [docs/HGAI.md](docs/HGAI.md), [docs/HISTORY.md](docs/HISTORY.md),
> [KNOWN_ISSUES.md](KNOWN_ISSUES.md), [DESIGN.md](DESIGN.md).

## 0. 저장소 레이아웃 (DoubDu 결정 대기 — #53)

원안은 PR #3이었다. 그 커밋은 `claude/ut3-integration`에 흡수돼 PR #3은 닫혔고, `develop` 반영은 PR #51이다.

| 경로 | 용도 |
|---|---|
| Releases `entry-originals` | 원본 `.ent` 6개 + `SHA256SUMS.txt` (바이트 보존) |
| `archives/` | 체크섬·릴리스 색인 |
| `src/entry/` | 형식 검증 후 편집 가능한 추출본 (Codex #2/#7) |
| `tools/`, `tests/` | 검증·분석 도구와 테스트 |

재패키징본은 의미적 왕복 검증과 엔트리 수동 가져오기를 통과해야 승격한다. Tess는 실험적 표현이며 기준을 대체하지 않는다([docs/tess-evaluation.md](docs/tess-evaluation.md)).

## 1. 아카이브와 프로젝트 형식 ✅

- `.ent` = gzip 압축 tar. `temp/project.json` 1개 + `temp/xx/yy/{image,thumb,sound}/` 리소스.
- 0.4.3e: 멤버 3,561 (파일 1,258 · 디렉터리 2,243 · **하드링크 60** · 심볼릭 링크 0), 압축 해제 46,805,640 bytes.
  확장자 png 1,246 · mp3 11 · json 1. 하드링크는 MusicService 사본들이 공유하는 mp3를 가리킨다.
  엔트리가 하드링크가 든 tar를 가져오는지는 🧪 (KI-016).
- `project.json` 최상위: `objects, scenes, variables, messages, functions, tables, speed(=60), interface, …`.
- `object.script`는 **JSON 문자열**이고, 풀면 스레드 배열 → 블록 `{id, x, y, type, params, statements}`.
- 참조 슬롯 위치는 6개 아카이브 전체에서 확인했다 (`ent_inspect.REF_SLOTS`):

| 블록 | 참조 | 위치 |
|---|---|---|
| `message_cast`, `message_cast_wait` | 신호 | params[0] |
| `when_message_cast` | 신호 | params[1] |
| `start_scene` | 장면 | params[0] |
| `get_variable`, `set_variable`, `change_variable` | 변수 | params[0] |
| `add_value_to_list`, `remove_value_from_list`, `value_of_index_from_list`, `length_of_list`, `is_included_in_list` | 리스트 | params[1] |
| `change_value_list_index`, `show_list`, `hide_list` | 리스트 | params[0] |
| `get_sounds` | 소리 | params[0] |
| 함수 호출 | 함수 | 블록 타입 `func_<id>`, 인자 `stringParam_<id>` |

## 2. 규모 ✅

| 장면 | 오브젝트 | 함수 | 변수 | 리스트 | 신호 | 스레드 | 블록 | 모양 | 소리 | 복제 블록 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 17 | 118 | 6 | 126 | 69 | 22 | 336 | 17,691 | 660 | 72 | 8,180 (46%) |

블록 타입은 99종. 정적 오류(정의 안 된 참조, 깨진 스크립트, 중복 ID)는 **0건**.

## 3. 장면 구성 ✅

| 장면 | 역할 | 주요 오브젝트 |
|---|---|---|
| boot | 부팅 로고·로딩바 | logo, ldBar, ptc, (1)엔트리봇 |
| welcome | 시작 화면 | startButton, fade, `{사용자}님, 반가워요!` |
| home | 홈 화면·독 | callIcon, mesgIcon, shellIcon, moreIcon, powerIcon, chargeIcon, dock, opclAnim |
| call / mesg | 전화·메시지 앱 (**자리표시자**, §9) | opclAnim1/2, backButton1/2 |
| shell | 터미널 | shell, keyb, screen, ovlay |
| more | 추가 앱 런처 | musicIcon, HGAIIcon, longDock |
| music | 음악 플레이어 | startStop, nextButton, prevButton, SpectrumBar, songName, artistName |
| powerMenu | 전원 메뉴 | lock, reboot, powerOff |
| powerOff | 종료 화면 | powerOffBg, powerOffText |
| lock | 잠금 화면 | ul1, ul2, time, date, swipeToUnlock |
| HGAI1–6 | HGAI 경고 → 소개 → 메뉴 → 채팅 / 캐릭터 선택 / 개발자 목록 | Warning, Intro, ButtonStart/SetChar/DevList, HGAI2, Char1 |

모든 장면(powerOff 제외)에 `MusicService`와 `MusicSpectrumDriver`가 들어 있다 (§6).

## 4. 실행 흐름

### 4.1 부팅·종료·재부팅 ✅ (🧪)

```
boot  : logo 애니메이션 → !boot → ldBar 진행 → #welcome
welcome: startButton → accList(클라우드 리스트)에 get_nickname() 추가 → !start → fade → #home
home  : callIcon/mesgIcon/shellIcon → lastApp 설정 → !openCall/!openMesg/!openShell
        → opclAnim 확대 애니메이션 → #call / #mesg / #shell
        moreIcon → #more,  powerIcon → #powerMenu
more  : HGAIIcon → !openHGAI → opclAnim4 → #HGAI1 → #HGAI2 → #HGAI3(메뉴)
        musicIcon → !openMusic → opclAnim4 → #music
powerMenu: lock → #lock · reboot → #boot · powerOff → #powerOff → stop_run
lock  : ul2를 ul1 위로 끌어 놓기 → !잠금 해제 → #home   (암호 없음)
```

- logo 스크립트가 `OS 부팅 횟수`를 1씩 올리는 블록이 있다 ✅. 실제 누적은 🧪.
- 대부분 장면에 `when_run_button_click → start_scene(자기 장면)`이 있다. 편집기에서 어느 장면에서든 시작할 수 있게 한 개발용 진입점으로 보인다 🔶. 이 경로가 있다는 것만 정적으로 확인했고, 실행 여부와 장면 중복 시작은 🧪 (KI-012).
- 셸의 `reboot`/`poweroff`는 `OS 전원 상태`·`OS 마지막 전원 명령`을 기록하지만, powerMenu 버튼은 기록하지 않는다. 두 변수 모두 읽는 곳이 없다 (KI-010).
- 셸의 `lock`/`logout`은 #lock이 아니라 **#welcome**으로 간다 (KI-008).

### 4.2 신호 ✅

| 신호 | 보내는 곳 | 받는 곳 |
|---|---|---|
| boot | logo | (1)엔트리봇, ldBar, ptc |
| start | startButton | fade, fade1 |
| openCall / openMesg / openShell | 각 아이콘 | opclAnim |
| openHGAI / openMusic | HGAIIcon / musicIcon | opclAnim4 |
| close | backButton4 | HGAIIcon, bg3, longDock, musicIcon |
| charge | chargeIcon | 0001_0.png9 |
| start1 / start_kbd | shell | ovlay / keyb |
| keyboard | keyb | shell (`message_cast_wait`) |
| shellRefr | 함수 `셸 출력` | screen |
| 잠금 해제 | ul2 | bg1, date, swipeToUnlock, time |
| Prev / Next | HGAI5 버튼 | Char1 |
| 음악 재생 / 일시정지 / 다음 / 이전 | 함수 `셸 명령 실행`, music 버튼 | MusicService |
| config_san | **없음** | ovlay (KI-011) |
| 14 | 없음 | 없음 |

### 4.3 공유 상태 ✅

전역 변수 126개, 리스트 69개 (모두 global 범위). 주요 그룹:

- 앱 전환 애니메이션: `lastApp`, `aniLastX/Y/Siz`, 숫자 이름 변수 `1`–`6`(애니메이션·장면별 임시값).
- 셸: `셸 입력줄`, `셸 현재 경로`, `셸 홈`(/home/guest), `셸 화면 문자열`, `셸 화면 줄 수`, `셸 명령`, `셸 인수`, `셸 대상 경로` 등 약 35개.
- 키보드: `키보드 입력`, `shifted`, `capsLock`, `Shift`.
- 전원: `OS 전원 상태`, `OS 마지막 전원 명령`, `OS 부팅 횟수`.
- HGAI: `사용자 입력`, `Char`, `idk`, `idk2` + 검색·모델 리스트 (docs/HGAI.md).
- 클라우드: 리스트 `accList` 1개 (사용자 닉네임 누적). 값은 문서에 옮기지 않는다.

## 5. 셸 ✅

### 5.1 입력

- 데스크톱: keyb 오브젝트에 키별 `when_some_key_pressed` 스레드 53개 → `키보드 입력`에 문자 기록 → `message_cast_wait(!keyboard)` → shell이 처리.
- 제어 문자는 키릴 문자로 인코딩: `д`=LF, `р`=CR, `л`=Backspace, `я`=Delete, `т`=Tab, `г`=BEL.
- 모바일/태블릿 입력(0.4.3e에서 추가): 묻고 기다리기 답을 화면에 출력만 하고 `셸 입력줄`을 설정하지 않는다 ✅. 그래서 **명령이 실행되지 않을 것으로 예상**한다 🧪 (KI-004).
- 키 코드 38(위쪽 화살표)이 capsLock을 토글한다 (KI-005).

### 5.2 함수

| 함수 | 역할 | 호출 수 |
|---|---|---|
| `셸 출력` | 문자 단위로 `셸 화면 문자열`에 덧붙이고 23줄 넘으면 앞줄 삭제, `!shellRefr` | 74 |
| `셸 프롬프트` | `user@host:path$ ` 출력 | 2 |
| `셸 명령 실행` | 첫 공백 기준으로 명령/인수 분리 후 if-else 사슬(약 40단계 중첩)로 분기 | 3 |
| `셸 경로 해석` | 상대/절대 경로, `~`, `..` 처리 | 9 |
| `셸 부모 경로` | 마지막 `/` 앞까지 | 7 |
| `셸 파일 찾기` | 경로 리스트 선형 검색 (찾아도 끝까지 돎) | 13 |

### 5.3 명령

`help, apps, open, exit, music, lock, logout, reboot, restart, poweroff, halt, shutdown, systemctl, uptime, neofetch, status, whoami, id, hostname, uname, clear, pwd, echo, ls, cd, cat, mkdir, touch, write, append, rm, tree, history`

- 두 명령 집합이 합쳐진 흔적이 있다. `help/whoami/id/hostname/uname`의 두 번째 분기는 도달할 수 없다 (KI-006).
- 버전 문자열은 `0.3.5e`로 남아 있다 (KI-006).

### 5.4 가상 파일시스템

- 병렬 리스트 3개: `셸 FS 경로`, `셸 FS 종류`(d/f), `셸 FS 내용`. 초기 항목 22개.
- `rm`은 보호 경로를 거부한다.
- **영속성 없음**: 22개 초기 항목은 project.json에 저장된 리스트 값이다. 실행 중 변경은 메모리에만 남고, 클라우드 저장이나 초기화 블록은 없다. 리스트를 초기화하는 블록이 없으므로 편집기에서 실행한 뒤 저장하면 변경된 VFS가 저장본에 남을 수 있다 🔶.
- 경로 정규화는 `./`와 중간 `..`를 처리하지 않는다. `write`/`append`는 항목 순서를 바꾼다 (KI-007).

### 5.5 오버레이 (ovlay)

FPS와 버퍼 통계를 매 프레임 그린다. `디버그 모드`가 기본 1이라 항상 보인다. 부적절한 문구가 있는 분기가 있지만, `입력 버퍼`가 비어 있어 도달하지 않는다 (KI-009).

## 6. 음악 서비스 ✅

- 엔트리는 장면을 바꾸면 이전 장면의 스크립트를 멈춘다. 그래서 음악을 이어 재생하려고 **MusicService(440블록)를 15개 장면에, MusicSpectrumDriver(128블록)를 16개 장면에 복제**했다. 이 두 오브젝트만으로 8,128블록이다.
- 재생 위치를 프로젝트 타이머로 계산하고, 장면이 시작될 때마다 `sound_from_to`로 그 위치부터 재생하는 블록이 있다 ✅. 실제로 끊김 없이 이어지는지는 🧪 (RUNTIME_MATRIX H1/H3). music 장면의 사본은 자동 재생이 들어간 변형이다.
- 곡 4개: Luminous (Roa), Uncanny (Paul Garzon), Caelum (Tobu), Universal (Vibe Tracks). 라이선스 확인 필요.
- 스펙트럼은 실시간 분석이 아니다. 미리 계산된 리스트 `음악 직접 스펙트럼 1–4`를 15fps로 읽는다. SpectrumBar는 복제본 24개를 쓰고, 아이콘은 비트에 맞춰 튄다.

## 7. HGAI ✅

규칙 기반 검색 파이프라인 위에 블록으로 직접 구현한 소형 생성 모델(V7)을 얹었다. 외부 API나 AI 확장 블록은 쓰지 않는다. 자세한 내용은 [docs/HGAI.md](docs/HGAI.md).

## 8. 중복·성능 ✅ / 🔶

| 항목 | 근거 | 영향 |
|---|---|---|
| MusicService/Driver 복제 8,128블록 | ent_inspect 복제 표 | 수정 시 15–16곳 동기화 필요 (KI-013) |
| backButton 스크립트 3중 복제 ×2 | 동일 | 경미 |
| `셸 출력`의 문자 단위 문자열 결합 | 함수 코드 | 블록 수준에서는 문자마다 전체 문자열을 다시 만든다. 실제 비용은 엔트리 문자열 구현에 따라 다르다 🔶/🧪 |
| `셸 파일 찾기` 선형 검색, 조기 종료 없음 | 함수 코드 | VFS가 작아(22개) 현재는 경미 🔶 |
| 오버레이 매 프레임 갱신 | ovlay | 🧪 프레임 측정 필요 |
| 리스트 `1`이 부팅마다 100개씩 늘어나고 읽히지 않음 | boot › (1)엔트리봇 T1 | 장시간 실행 시 메모리 증가 (KI-010) |

## 9. 기능 분류

| 기능 | 상태 | 근거 |
|---|---|---|
| 부팅/welcome/홈/독 | 구현 ✅ | §4.1 |
| 전원 메뉴 (잠금·재부팅·종료) | 구현 ✅ | powerMenu |
| 잠금 화면 (스와이프, 12시간제 시계) | 구현, 암호 없음 ✅ | lock |
| 셸 + VFS | 구현, 버그 있음 ✅ | §5, KI-004–009 |
| 음악 플레이어 | 구현 ✅ | §6 |
| HGAI 채팅·캐릭터 선택·개발자 목록 | 구현 ✅ | docs/HGAI.md |
| 전화 (call) | **자리표시자**: 열기 애니메이션 + 뒤로 버튼만 | call 장면 |
| 메시지 (mesg) | **자리표시자**: 동일 | mesg 장면 |
| 충전 아이콘 | 신호 `charge`로 애니메이션만 ✅ | home |
| 계정/로그인 | 없음. 클라우드 accList에 닉네임만 추가 ✅ | welcome |
| 파일 영속 저장 | 없음 ✅ | §5.4 |

## 10. 이식성 메모 🔶

| 엔트리 요소 | Scratch | Godot/Unity |
|---|---|---|
| 장면 17개 | 장면이 없음 → 배경 + 상태 변수. 대신 음악 서비스 복제가 필요 없어짐 | Scene + 상주 Autoload/싱글턴 음악 서비스 |
| 글상자 (셸 화면, 시계 등) | 글상자 없음 → 펜/문자 스프라이트 렌더러 필요 (최대 비용) | Label/RichText |
| 클라우드 리스트 accList | 클라우드 변수는 숫자만 → 인코딩 필요 또는 제거 | 서버/로컬 저장 |
| HGAI 리스트 (수만 항목) | 리스트 길이 제한 200,000 안쪽인지 확인 필요 | 데이터 파일 |
| `get_nickname`, `sound_from_to` | 대응 블록 없음 | API로 대체 |
| 키릴 제어 문자 인코딩 | 그대로 가능 | 실제 키 이벤트로 교체 권장 |
