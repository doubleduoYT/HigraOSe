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
- 레거시 `PW`(클라우드)는 어떤 블록도 읽지 않는다(정적). 그래서 비워도 동작에 영향이 없다. 실제 쓰던 암호라면 교체를 권한다.
- 정리 대상 문자 변수의 쓰임(정적): `음성` → `read_text`(TTS), `발신자`/`수신자`/`ㄹㄹㄹ` → 비교, `메시지 내용`/`?` → 글쓰기. 모두 실행 중에 다시 채워지는 구조라 `""`에서 시작해도 되는 것으로 보인다 🧪.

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
| HG-OS-v1.5.7.ent | `3ffca22c394bf40d9e73ac9a439b1712f188de5445e4f20e3467e0aabb7e2ff4` | OK |
| HG-OS-Plus-v1.7.3.ent | `8959b5047d4e88fb507f5788229b14290c63f07cc54b4534c043fddca746c404` | OK |
| HG-OS-Advanced-v1.9.6.ent | `ba911a9d8873663763ad30bc87ecdbd3e7360774a49d8ded39b023f8019b659a` | OK |
| HG-OS-2-Beta-v2.0.6.ent | `397a126ad8db9fd395f5642b3fadbf597484deeb17ceb5f364d97ff1ef2a62fc` | OK |
| HigraOS-Beta-v0.4.1e.ent | `038391f5cd332a9e530a713b5340aee60adc4372fea69f01f2d8f1eca5a47277` | OK |
| HigraOS-Beta-v0.4.3e.ent | `6a5ed9e4278ec1599775bc119ec5291adb0d4d156b136d3193eec249b0097da3` | OK |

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

## 7. 하지 않는 것

- 원본 삭제·수정, Release 자산 변경, 정리본 공개, 추출 소스·덤프 커밋.
- HGAI 학습 데이터, 모델 가중치, 시스템 동작에 필요한 리스트 삭제.
- 값·값의 해시를 로그, CI 출력, 이슈, 문서에 남기는 일.
