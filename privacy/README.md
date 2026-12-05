# 사용자 데이터 정리 (Issue #19)

> 상태: **정책 v2: DoubDu 방침(2026-12-05)을 반영했다.** 아래 정리본 해시는 **후보**다.
> 공개 Release 변경, 정리본 게시, CI 고정값 설정은 DoubDu 승인 후 Codex가 한 번만 생성해서 진행한다.
> 이 폴더와 도구는 **값을 저장하거나 출력하지 않는다.** ID, 이름, 종류, 항목 수, 모양만 다룬다.

## 역할 (DoubDu 결정)

| 역할 | 담당 |
|---|---|
| 정책 관리 (`privacy/policy.json`), 결정 완전성 검사, 독립 검증 (`ent_privacy audit/verify`) | Claude |
| 최종 정리본 생성·패키징 (단일 해시) | Codex |
| 정책·CI 리뷰 | ChatGPT |
| 승인 (정책, 공개, Release, 머지) | DoubDu |

`tools/ent_privacy.py sanitize`는 정책 검증과 교차 확인용 참조 구현이다. 공개 파일은 Codex의 생성기로 한 번만 만들고, `ent_privacy verify`를 통과해야 한다.

## 1. 무엇이 문제인가 ✅

엔트리 `.ent`의 `project.json`에는 변수·리스트의 **현재 값**이 저장된다. 클라우드(`isCloud`) 변수와 실시간(`isRealTime`) 변수는 작품을 실행한 다른 사용자가 값을 쓴다. 그래서 내보낸 파일에 그 사람들의 닉네임·계정·메시지가 들어간다. 이 파일들이 Release에 공개돼 있다.

## 2. 방침과 정책 반영

| DoubDu 방침 | 정책 v2 |
|---|---|
| 닉네임·계정·메시지·음성·암호 추정 데이터 제거 | 해당 클라우드·실시간 리스트는 `[]`, 변수는 `clear` |
| 종류와 초기 상태에 맞게 초기화 | 변수 `clear`에는 `reset` 필수. 정리 대상 변수는 모두 문자 데이터 또는 암호라 `""`로 초기화. 숫자 `0`을 암호 기본값으로 쓰지 않음 |
| HGAI·가중치·스펙트럼·VFS 보존 | `keep` (클라우드·실시간이 아니므로 바뀌지 않음). 공개 적합성은 §5에서 따로 검토 |
| HG OS 2 곡 리스트는 확인된 시스템 음악만 | `keep_matching: sound_names`. 같은 프로젝트의 소리 이름과 같거나, 소리 이름의 앞부분이면서 끝 2글자 이내만 잘린 항목만 남긴다. 현재 7개 모두 해당(정확히 일치 5, 끝 `)` 누락 2) |
| parent/origin 유지 | `keep` |
| user 호환성·공개 필요성 검토 | `remove` 제안. 공개 필요성이 없고 2.0.6 원본은 이미 `user` 없이 내보내져 있다. **엔트리 가져오기 호환성은 #18 A1 실행 전까지 미검증** |
| 닉네임 자동 수집, 불필요한 클라우드 기록 끄기 | 데이터 정리와 분리한 **동작 패치**로 처리 (§6) |
| 원본은 비공개 백업 | 도구는 원본을 읽기만 함. Release 처리는 DoubDu |
| 공개본은 별도 파일명·SHA-256 | `*-public.ent` 제안, 해시는 §4 |
| 정책은 실제 데이터 없이 공개 가능 | 이 파일과 `policy.json`에는 ID·이름·종류·사유만 있음 |

정리 대상 수 (원본별 clear / keep / keep_matching):

| 원본 | clear | keep | keep_matching |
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
- 원본별 `nickname: keep | disable`. `disable`은 `get_nickname` 블록을 빈 문자 블록으로 바꾼다(Codex와 같은 결과). `verify`는 그것 말고 스크립트가 바뀌지 않았는지 본다. **현재 정책은 모두 `keep`이다.** 이유는 아래 검토 참고. 수집 차단은 동작 패치로 한다(§6).
- 정리본 해시는 `cloud: local` 반영으로 바뀌었다(§4).

## 3. 절차

```sh
python3 tools/ent_privacy.py audit    originals/X.ent --policy privacy/policy.json   # 결정 누락이면 종료코드 3
python3 tools/ent_privacy.py sanitize originals/X.ent out/X-public.ent --policy privacy/policy.json --report out/X.redaction.json
python3 tools/ent_privacy.py verify   originals/X.ent out/X-public.ent --policy privacy/policy.json
```

`verify`가 확인하는 것:
- project.json을 뺀 tar 멤버(디렉터리, 경로별 내용, 하드링크 묶음)가 원본과 같은지. 순서와 링크 방향은 보지 않는다.
- 정리 대상이 아닌 변수, 오브젝트, 장면, 스크립트, 최상위 키가 바뀌지 않았는지.
- 정리한 변수가 정책의 `reset` 값·타입과 같은지, `keep_matching` 결과가 규칙대로인지.
- 정리한 값(3자 이상 문자)이 정리본 어디에도 남아 있지 않은지.

## 4. 후보 결과 (로컬에서만 생성, 공개 안 함)

| 원본 | 후보 정리본 SHA-256 (`ent_privacy` 참조 구현) | verify |
|---|---|---|
| HG-OS-v1.5.7.ent | `de6ffe5dd2bf69bd79cf556226fef501cd826bb814ab09ec61ce187300ad2f9c` | OK |
| HG-OS-Plus-v1.7.3.ent | `3e8e8c319a8dd6049c5c949ca855264bcab0842af53a2a7ae5d824aca47ba764` | OK |
| HG-OS-Advanced-v1.9.6.ent | `48a07609e37519cc655fd089337516b850f112f2b67be682c2a7ffaf970df9e0` | OK |
| HG-OS-2-Beta-v2.0.6.ent | `5b9823fffd40e12bc5acf46fbe8d782fec9d1dea839532631b564de84b90520f` | OK |
| HigraOS-Beta-v0.4.1e.ent | `8a0fcb4e19a6dd6a54e1ae3aa0eb435d58f180a59dcc598e81a2f2545f89d870` | OK |
| HigraOS-Beta-v0.4.3e.ent | `065d46230e898ed54742e387997b4c03793023bb8117b97ba82ec64353dd8d2f` | OK |

- 이 해시는 릴리스 고정값이 아니다. 공개 파일은 Codex 생성기의 출력 해시 하나로 승인한다. 그 생성기는 tar를 정규화하므로 해시가 이것과 다를 수 있다.
- v1 정책 때 0.4.3e는 Codex `ent_sanitize`와 `project.json` 바이트가 같았다. v2는 `user` 제거와 변수 초기화가 추가돼서 Codex 생성기가 이를 지원한 뒤 다시 교차 확인한다.
- 0.4.3e 정리본 확인: `ent_inspect --strict` 오류 0, 블록 17,691개.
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

- 공개판에서 welcome › startButton의 `add_value_to_list(get_nickname(), @accList)`를 끈다. 0.4.x에서 클라우드에 쓰는 블록은 이것뿐이다(정적).
- 구현: `patches/060_ki017_no_nickname_collection.py` (`tools/ent_patch.py`). 블록 6개(`_if` 하나)를 지운다. 패치 뒤 클라우드·실시간 변수에 쓰는 블록은 0개다(정적, `tests/test_real_archives.py`).
- welcome의 "{닉네임}님, 반가워요!" 표시는 화면에만 쓰고 저장하지 않으므로 그대로 둔다.
- `accList` 리스트 정의는 남긴다(값은 정리본에서 비어 있음). 정의 삭제는 구조 변경이라 DoubDu 결정.
- 🧪 엔트리에서 로그인·비로그인 상태로 시작 버튼을 눌러 클라우드 리스트가 바뀌지 않는지 확인 (RUNTIME_MATRIX B3).

### `nickname: disable`을 기본으로 쓰지 않는 이유 (정적 검토)

- 0.4.x welcome 인사는 `get_nickname() == " "`(공백 1자)이면 "Guest" 인사를 보여준다. 닉네임 블록을 빈 문자열로 바꾸면 `"" != " "`이라서 이름 없이 "님, 반가워요!"가 나온다 🔶.
- 2.0.6에서는 닉네임으로 계정 목록을 확인하고, 통화 발신자·수신자를 비교한다(home, start, low, 날씨 장면). 1.7.3·1.9.6의 통화 화면에도 같은 용도의 블록이 있다. 빈 문자열로 바꾸면 이 흐름이 모든 사용자에게 같은 값으로 동작한다 🔶.
- 그래서 수집(클라우드 쓰기)만 막는 방식을 제안한다. 데이터 쪽은 `cloud: local`, 동작 쪽은 0.4.x 수집 블록 삭제 패치(§6)다. 표시 목적의 닉네임 사용은 남긴다. 최종 선택은 DoubDu가 한다.

## 7. 하지 않는 것

- 원본 삭제·수정, Release 자산 변경, 정리본 공개, 추출 소스·덤프 커밋.
- HGAI 학습 데이터, 모델 가중치, 시스템 동작에 필요한 리스트 삭제.
- 값·값의 해시를 로그, CI 출력, 이슈, 문서에 남기는 일.
