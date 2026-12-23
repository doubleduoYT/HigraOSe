# 사용자 데이터 정리 (Issue #19)

> 상태: **공통 정책 (Phase 2 Integration).** Codex 생성기 `ent_sanitize`와 Claude 검증기 `ent_privacy`가 **같은 `policy.json`을 그대로 읽는다**. 아래 해시는 **후보**다.
> 공개 Release 변경, 정리본 게시, CI 고정값 설정은 DoubDu 승인 후 Codex가 한 번만 생성해서 진행한다.
> 이 폴더와 도구는 **값을 저장하거나 출력하지 않는다.** ID, 이름, 종류, 항목 수, 모양만 다룬다.

## 역할 (DoubDu 결정)

| 역할 | 담당 |
|---|---|
| 정책 관리 (`privacy/policy.json`), 결정 완전성 검사, 독립 검증 (`ent_privacy audit/verify`) | Claude |
| 최종 정리본 생성·패키징 (단일 해시) | Codex |
| 정책·CI 리뷰 | ChatGPT |
| 승인 (정책, 공개, Release, 머지) | DoubDu |

`tools/ent_privacy.py sanitize`는 정책 검증과 교차 확인용 참조 구현이다. 공개 파일은 Codex의 생성기로 한 번만 만들고, `ent_privacy verify`를 통과해야 한다. 생성 순서와 단계별 해시는 [patches/PIPELINE.md](../patches/PIPELINE.md).

## 1. 무엇이 문제인가 ✅

엔트리 `.ent`의 `project.json`에는 변수·리스트의 **현재 값**이 저장된다. 클라우드(`isCloud`) 변수와 실시간(`isRealTime`) 변수는 작품을 실행한 다른 사용자가 값을 쓴다. 그래서 내보낸 파일에 그 사람들의 닉네임·계정·메시지가 들어간다. 이 파일들은 2026-12-23까지 Release에 공개돼 있었고, 그날 `entry-originals`를 **draft**로 돌려 공개 경로를 막았다 (자산은 7개 그대로, 비인증 접근 404). 자세한 확인 내용은 STATUS.md와 KNOWN_ISSUES KI-017. 데이터 자체를 지우는 일은 아니므로 정리본 작업은 그대로 필요하다.

## 2. 방침과 정책 반영

| DoubDu 방침 | 공통 정책 |
|---|---|
| 닉네임·계정·메시지·음성·암호 추정 데이터 제거 | 해당 클라우드·실시간 리스트는 `[]`, 변수는 `clear` |
| 종류와 초기 상태에 맞게 초기화 | 변수 `clear`에는 `reset` 필수. 정리 대상 변수는 모두 문자 데이터 또는 암호라 `""`로 초기화. 숫자 `0`을 암호 기본값으로 쓰지 않음 |
| HGAI·가중치·스펙트럼·VFS 보존 | `keep` (클라우드·실시간이 아니므로 바뀌지 않음). 공개 적합성은 §5에서 따로 검토 |
| HG OS 2 곡 리스트는 확인된 시스템 음악만 | `select_rows` + `keep_rows` + `verified_by: sound_names`. 생성기는 행 번호대로 남기고, 검증기는 그 행 번호가 규칙으로 고른 행과 같은지 다시 확인한다. 같은 프로젝트의 소리 이름과 같거나, 소리 이름의 앞부분이면서 끝 2글자 이내만 잘린 항목만 남긴다. 현재 7개 모두 해당(정확히 일치 5, 끝 `)` 누락 2) |
| parent/origin 유지 | `keep` |
| user 호환성·공개 필요성 검토 | **`keep`** (Phase 2 통합). 제거는 #18 A1 가져오기 확인 뒤 다시 결정 |
| 닉네임 자동 수집 제거, 표시용 사용 유지, 빈 닉네임은 Guest | 정책 `nickname: keep` + 동작 패치 `001`(수집 블록 삭제)·`002`(빈·공백 닉네임 Guest) (§6) |
| 사용자 데이터 리스트·불필요한 클라우드·실시간 저장 비활성화 | 정리 대상은 `cloud: local`(클라우드·실시간 표시 끔) |
| 인증 로직 확인 없이 새 기본 암호 금지 | 레거시 `PW`는 블록 쓰기 0, 실행 읽기 0을 확인했고 `empty_text`로만 초기화 (`allow_type_change`) |
| 원본은 비공개 백업 | 도구는 원본을 읽기만 함. Release 처리는 DoubDu |
| 공개본은 별도 파일명·SHA-256 | `*-public.ent` 제안, 해시는 §4 |
| 정책은 실제 데이터 없이 공개 가능 | 이 파일과 `policy.json`에는 ID·이름·종류·사유만 있음 |

정리 대상 수 (원본별 clear / keep / select_rows):

| 원본 | clear | keep | select_rows |
|---|---:|---:|---:|
| HG-OS v1.5.7 | 5 | 4 | 0 |
| HG-OS+ v1.7.3 | 6 | 4 | 0 |
| HG-OS Advanced v1.9.6 | 7 | 6 | 0 |
| HG-OS 2 Beta v2.0.6 | 13 | 13 | 1 |
| HigraOS Beta v0.4.1e | 1 | 0 | 0 |
| HigraOS Beta v0.4.3e | 1 | 0 | 0 |

- `keep`: 실시간 **숫자** 상태값(클릭, 마우스 좌표, 통화·온라인 플래그, 메시지 수)과 이름만 민감해 보이는 로컬 숫자 변수.
- 레거시 `PW`(클라우드, 저장값 숫자형): **정정** — 이전 보고의 "어떤 블록도 읽지 않는다"는 틀렸다(오브젝트만 보고 함수는 확인하지 않음). 함수 `OS Booting` 안에서 비교로 읽는 블록이 1개 있다. 다만 이 블록은 `function_create` 아래가 아니라 떨어진 조각이라 엔트리 규칙상 실행되지 않는 것으로 본다 (🔶, 런타임 🧪). 그래서 정책은 `allow_type_change`로 `""` 초기화를 명시하고, `sanitize`는 **실행되는 스레드의 읽기가 0개일 때만** 자료형 변경을 허용한다. 읽기 수(실행/조각)는 보고서에 남는다. 숫자 0은 암호 기본값으로 쓰지 않는다.
- 정리 대상 문자 변수의 쓰임(정적): `음성` → `read_text`(TTS), `발신자`/`수신자`/`ㄹㄹㄹ` → 비교, `메시지 내용`/`?` → 글쓰기. 모두 실행 중에 다시 채워지는 구조라 `""`에서 시작해도 되는 것으로 보인다 🧪.

### Codex `ent_sanitize`와 맞춘 규칙 (정책 v2 확장)

- `cloud`: 정리·선별 대상(`clear`, `keep_matching`, `select_rows`)은 기본 `local`이다. `isCloud`/`isRealTime`을 끄고, 다른 값은 거부한다. `keep`은 기본 `keep`이고, `cloud: local`을 지정할 수 있다.
- `select_rows` + `keep_rows`(0부터, 오름차순): 검토한 행 번호만 남긴다. `verify`는 결과가 원본의 그 행들과 같은지 본다.
- `reset`: `""`, `0` 리터럴과 `empty_text`, `zero`, `false` 토큰을 받는다. 저장값과 자료형이 다르면 `allow_type_change`가 있어야 한다. 이때 실행되는 스레드의 읽기가 0개여야 한다.
- 원본별 `nickname: keep | disable`. **공통 정책은 모두 `keep`이다** (ChatGPT 리뷰·DoubDu 방침). `disable`은 도구 호환을 위해서만 남긴다.
- 파일 머리는 `version: 1`, `schema: higraose-privacy-shared`. Codex 생성기는 version 1만 받고, 검증기는 1과 2를 받는다.

## 3. 절차

```sh
python3 tools/ent_privacy.py audit    originals/X.ent --policy privacy/policy.json   # 결정 누락이면 종료코드 3
python3 tools/ent_privacy.py sanitize originals/X.ent out/X-public.ent --policy privacy/policy.json --report out/X.redaction.json
python3 tools/ent_privacy.py verify   originals/X.ent out/X-public.ent --policy privacy/policy.json
```

`verify`가 확인하는 것:
- project.json을 뺀 tar 멤버(디렉터리, 경로별 내용, 하드링크 묶음)가 원본과 같은지. 순서와 링크 방향은 보지 않는다.
- 정리 대상이 아닌 변수, 오브젝트, 장면, 스크립트, 최상위 키가 바뀌지 않았는지.
- 정리한 변수가 정책의 `reset` 값·타입과 같은지, `select_rows` 결과가 `keep_rows`와 같은지(`verified_by`이면 규칙 재확인), `cloud: local` 대상의 표시가 꺼졌는지.
- 정리한 값(3자 이상 문자)이 정리본 어디에도 남아 있지 않은지.

## 4. 후보 결과 (로컬에서만 생성, 공개 안 함)

같은 `privacy/policy.json`으로 두 도구를 각각 돌렸다. 생성기 = Codex `ent_sanitize` (`#7` `571e881`), 검증기 = `ent_privacy`.

| 원본 | Codex 생성기 출력 (공개 후보) | `ent_privacy` 참조 출력 | project.json 동일 | verify(Codex 출력) |
|---|---|---|---|---|
| HigraOS-Beta-v0.4.3e.ent | `ea9c25f07bbf13d67c3c3624656291e18adaa3443dbd5cadbe4d102fe94dae59` | `0c4950d7d08d932ff72b1c8cf1b6cacf012891a4f0686c5b792869f5d2fc384e` | ✅ | OK |
| HigraOS-Beta-v0.4.1e.ent | `91b6c21297aedc56fe88f7b4a67558214f98132f886808d9a30d4c9edf099cc8` | `533570441c321b796dc0cfe48cf0a99e05919cddc383c9834ff9a8cdd587b9ae` | ✅ | OK |
| HG-OS-2-Beta-v2.0.6.ent | `253fbfc23e625358bc4671208ffdac2a1594618aa0d87535ef1e83ae582f716b` | `5b9823fffd40e12bc5acf46fbe8d782fec9d1dea839532631b564de84b90520f` | ✅ | OK |
| HG-OS-v1.5.7.ent | 생성기 거부 (PW 자료형) | `2bb6130f15010ddb94fdbaf7e0d2854e5e7895967e1cb59a19fb4ae9bfa1e4ba` | - | - |
| HG-OS-Plus-v1.7.3.ent | 생성기 거부 (PW 자료형) | `1d348e670bc8397b6209d096dbab10db43bb7d30987a004a853ff32f8300fd53` | - | - |
| HG-OS-Advanced-v1.9.6.ent | 생성기 거부 (PW 자료형) | `8d8f49bcfb485ed666263169a393ef7c25965ea6ec4f3d04c7644ea1fbc4b82a` | - | - |

- 해시가 다른 이유는 tar 정규화(순서·메타데이터)뿐이다. `project.json` 바이트와 멤버 내용은 같다.
- **v1.0 기준 공개 후보는 Codex 출력 `ea9c25f0…dae59`**이다. 이후 동작 패치는 이 파일을 입력으로 쓴다 (patches/PIPELINE.md). Codex 생성기가 바뀌면 이 해시도 다시 확인한다.
- 레거시 3개는 Codex가 `allow_type_change` 게이트를 지원하거나 DoubDu가 다른 처리를 정하기 전까지 공개 후보가 없다.
- 🧪 엔트리 가져오기·실행은 아직 하지 않았다 (#18).

## 5. 점검의 한계 (이 검사는 개인정보가 없다는 증명이 아니다)

- 대상 판정은 **알려진 필드와 규칙**에 기댄다: 클라우드·실시간 플래그, 이름 키워드, 이메일·전화·URL 형태.
- 다른 곳에 남은 값은 **정리한 값 중 3자 이상인 문자열**만 찾는다. 저장소·이슈 노출 검사는 **4자 이상**으로 했다. 짧은 값, 다른 표기(대소문자, 공백), 이미지·소리 속 정보, 스크립트에 하드코딩된 문자열은 찾지 못한다.
  - `ent_dump`는 기본으로 문자 리터럴을 가린다. `--reveal-text`는 비공개 로컬 리뷰 전용이다.
- 정적 점검이라 클라우드 재연결(공개본이 예전 클라우드 데이터를 다시 불러오는지)은 확인하지 못한다. 엔트리 오프라인에서 합성 계정으로 확인해야 한다 (RUNTIME_MATRIX B3, #18).
- **별도 검토 필요:**
  - HGAI 학습 데이터(약 10만 항목)의 출처와 공개 적합성
  - 음악 4곡·폰트·이미지의 권리
  - 개발자 목록 글상자에 있는 이름의 공개 동의

## 6. 동작 패치 (데이터 정리와 분리)

- `patches/001_privacy_no_nickname_collection.py`: welcome › startButton의 `_if(닉네임이 accList에 없음) → accList에 닉네임 추가`를 지운다. 0.4.x에서 클라우드에 쓰는 블록은 이것뿐이다(정적). 패치 뒤 원본 기준 클라우드·실시간 변수에 쓰는 블록 0개.
- `patches/002_privacy_guest_fallback.py`: welcome 인사의 손님 판정을 `닉네임 == " "`에서 `공백을 지운 닉네임 == ""`로 바꾼다. 빈 닉네임과 공백만 있는 닉네임 모두 "Guest" 인사. 닉네임은 화면 글상자에만 쓰고 저장·전송하지 않는다(정적).
- 입력 조건: 두 패치 모두 `nickname: keep` 정리본(블록 `get_nickname`이 남아 있음)만 받는다. 전체 비활성화본이 들어오면 전제 조건에서 멈춘다.
- 🧪 RUNTIME_MATRIX B3: 오프라인 엔트리에서 비로그인/로그인 상태로 시작 버튼을 눌러 클라우드 기록이 없고, 인사가 Guest/닉네임으로 나오는지 확인.

### `nickname: disable`을 기본으로 쓰지 않는 이유 (정적 검토)

- 0.4.x welcome 인사는 `get_nickname() == " "`(공백 1자)이면 "Guest" 인사를 보여준다. 닉네임 블록을 빈 문자열로 바꾸면 `"" != " "`이라서 이름 없이 "님, 반가워요!"가 나온다 🔶.
- 2.0.6에서는 닉네임으로 계정 목록을 확인하고, 통화 발신자·수신자를 비교한다(home, start, low, 날씨 장면). 1.7.3·1.9.6의 통화 화면에도 같은 용도의 블록이 있다. 빈 문자열로 바꾸면 이 흐름이 모든 사용자에게 같은 값으로 동작한다 🔶.
- 그래서 수집(클라우드 쓰기)만 막는다. 데이터 쪽은 `cloud: local`, 동작 쪽은 위 패치 001·002다. 표시 목적의 닉네임 사용은 남긴다 (Phase 2 Integration 방침으로 확정).

## 7. 하지 않는 것

- 원본 삭제·수정, Release 자산 변경, 정리본 공개, 추출 소스·덤프 커밋.
- HGAI 학습 데이터, 모델 가중치, 시스템 동작에 필요한 리스트 삭제.
- 값·값의 해시를 로그, CI 출력, 이슈, 문서에 남기는 일.
