# 사용자 데이터 정리 (Issue #19)

> 상태: **제안**. DoubDu가 승인하기 전에는 정리본을 공개하지 않고, Release 자산도 바꾸지 않는다.
> 이 폴더와 도구는 **값을 저장하거나 출력하지 않는다.** ID, 이름, 종류, 항목 수, 모양만 다룬다.

## 1. 무엇이 문제인가 ✅

엔트리 `.ent`의 `project.json`에는 변수·리스트의 **현재 값**이 저장된다. 클라우드(`isCloud`) 변수와 실시간(`isRealTime`) 변수는 작품을 실행한 다른 사용자가 값을 쓴다. 그래서 내보낸 파일에 그 사용자들의 닉네임·계정·메시지가 함께 들어간다. 이 파일들은 지금 Release에 공개돼 있다.

정적 점검 결과 (`tools/ent_privacy.py audit`, 값 없음):

| 원본 | 정리 대상 (clear) | 유지 (keep) | 결정 대기 (review) |
|---|---|---|---|
| HG-OS v1.5.7 | 5 (PW, 음성, 메시지3, 계정, 봐주셔서감사) | 4 | 0 |
| HG-OS+ v1.7.3 | 6 (+ ㄹㄹㄹ) | 4 | 0 |
| HG-OS Advanced v1.9.6 | 7 (+ 메시지 내용, ㄷㄷ) | 6 | 0 |
| HG-OS 2 Beta v2.0.6 | 13 | 13 | **1 (곡 리스트)** |
| HigraOS Beta v0.4.1e | 1 (accList) | 0 | 0 |
| HigraOS Beta v0.4.3e | 1 (accList) | 0 | 0 |

- 정리 대상 값이 다른 곳(스크립트, 글상자, 다른 변수)에 복사돼 있는지 검사했다. 발견된 경우는 없었다. 2.0.6 `곡 리스트`가 소리 이름과 겹친 것만 확인했다.
- HGAI 학습 리스트(질문·답변·키 약 10만 항목), V7 가중치, 음악 스펙트럼, VFS 리스트에서는 이메일·전화번호·URL 형태의 값이 0개였다. 이 리스트들은 **유지**한다.
- tar 헤더의 uname·gname은 비어 있고 uid·gid는 0이다. 0.4.x의 gzip 헤더에는 경로가 없는 원본 파일명이 있다. 정리본에서는 이 파일명을 비운다.
- 최상위 `user`(소유자 엔트리 계정 ID)와 `parent`/`origin`(작품 계보 ID)은 공개 식별자로 보고 기본 **keep**로 뒀다. 지울지는 DoubDu가 정한다.
- 이 저장소의 모든 브랜치, 이슈와 PR 본문에서 정리 대상 문자열(4자 이상)이 나온 곳은 0건이었다 (2026-12-05 검사).

## 2. 분류 규칙

| 분류 | 판단 | 기본 처리 |
|---|---|---|
| user-data | 클라우드·실시간 **문자** 값, 계정·메시지·요청·방문자 리스트 | `clear` (리스트 → `[]`, 변수 → `0`) |
| credential | 암호로 보이는 클라우드 값 (`PW`) | `clear`. 실제 쓰는 암호면 **교체** |
| shared-state | 실시간 **숫자** 플래그·카운터·좌표, 로컬 숫자 변수 | `keep` (초기값이 동작에 영향) |
| system-data | 프로젝트가 동작하려고 쓰는 값 (HGAI, 스펙트럼, VFS, 곡 목록) | `keep` |
| review | 판단할 근거가 부족 | 정리 **거부**, DoubDu 결정 필요 |

- 클라우드·실시간 변수는 **모두** 정책에 적어야 한다. 정책에 없는 것이 하나라도 있으면 도구가 정리를 거부한다.
- 이름이 민감해 보이지만 로컬 숫자 변수인 것(`계정설정1–4` 등)은 keep 한다.
- 정책은 원본 SHA-256별로 따로 둔다. 다른 파일에는 적용하지 않는다.

## 3. 절차

```sh
# 원본은 읽기만 한다. 정리본은 새 파일로 만든다.
python3 tools/ent_privacy.py audit    originals/HigraOS-Beta-v0.4.3e.ent --policy privacy/policy.json
python3 tools/ent_privacy.py sanitize originals/HigraOS-Beta-v0.4.3e.ent out/HigraOS-Beta-v0.4.3e-public.ent \
        --policy privacy/policy.json --report out/HigraOS-Beta-v0.4.3e-public.redaction.json
python3 tools/ent_privacy.py verify   originals/HigraOS-Beta-v0.4.3e.ent out/HigraOS-Beta-v0.4.3e-public.ent \
        --policy privacy/policy.json
```

`verify`는 다음을 확인한다.
- project.json을 뺀 tar 멤버(이름·종류·내용·하드링크 60개)가 원본과 같은지
- 정리 대상이 아닌 변수, 오브젝트, 장면, 스크립트가 한 글자도 바뀌지 않았는지
- 정리한 값이 정리본 어디에도 남아 있지 않은지

정리 보고서(`*.redaction.json`)에는 ID, 이름, 항목 수 전후, 해시만 들어간다. 값이나 값의 해시는 넣지 않는다.

## 4. 현재 결과 (제안 정책 기준, 로컬에서만 생성, 공개 안 함)

| 원본 | 정리본 SHA-256 | verify |
|---|---|---|
| HG-OS-v1.5.7.ent | `a931feaad69a0f3e2828e927097a73a89ef6345fb9d502cf21a467ac1047c4d9` | OK |
| HG-OS-Plus-v1.7.3.ent | `b272dbd0d3b2a9cec59f1a3522def9d14efe6b58b03f270bbcd1134e0d93fa9d` | OK |
| HG-OS-Advanced-v1.9.6.ent | `fbae797980ec7852e68028c5c961a3f2c9879438cfed97db93ba9a556037fe81` | OK |
| HG-OS-2-Beta-v2.0.6.ent | — (곡 리스트 결정 대기, 정리 거부) | — |
| HigraOS-Beta-v0.4.1e.ent | `dc4b70b86cbbe3e684f69b908e4adcd3ceafa362b0e660bc134a0f17207c0302` | OK |
| HigraOS-Beta-v0.4.3e.ent | `131739ba187192444042ccfac26288679271e251e431ace48f9d03ffd328ce21` | OK |

- 결정적 출력이다. 같은 원본과 같은 정책으로 만들면 언제나 같은 SHA-256이 나온다. 정책이 바뀌면 이 값과 `tests/test_real_archives.py`의 고정값을 함께 바꾼다.
- 0.4.3e 정리본은 원본과 `accList` 33바이트만 다르다. 확인한 검사: `ent_inspect --strict` 오류 0, 블록 17,691개, PR #7 `ent_package validate` 통과(리소스 695개), unpack→pack→compare 동일.
- 🧪 엔트리 가져오기와 실행은 아직 확인하지 않았다 (#18).
- **교차 검증**: Codex의 `tools/ent_sanitize.py`(PR #7 `20571f7`)를 같은 대상 ID로 돌리면 0.4.3e 정리본의 `project.json`이 이 도구의 결과와 **바이트 단위로 같다**. 아카이브 SHA-256은 다르다(`70bf2215…`). `ent_package`가 tar 메타데이터와 순서를 정규화하기 때문이다. 이 도구의 `verify`는 그 결과도 통과시킨다(순서·하드링크 방향 무관 비교). 공개 파일은 **한 도구로 만든 하나의 해시**만 승인해야 하므로, 실행 도구를 하나로 정해야 한다 (Issue #5 협의).
- Codex 도구는 현재 리스트만 비운다. 과거 버전은 변수(`PW`, 실시간 문자 변수)도 비워야 해서 그 도구로는 처리할 수 없다.

## 5. DoubDu 결정 필요

1. 정책 승인 (특히 실시간 숫자 변수 keep, `PW` clear).
2. 2.0.6 `곡 리스트`: keep 또는 clear. 7개 중 5개가 소리 이름이고, 나머지 2개는 값을 보지 않고는 판단할 수 없다.
3. 최상위 `user`/`parent`/`origin` 유지 여부.
4. 공개 Release의 원본 6개: 비공개 보관으로 옮길지, 내릴지 (ChatGPT 권고). 정리본은 **새 파일명**(예: `*-public.ent`)과 새 SHA256SUMS로 올린다.
5. 공개판에서 닉네임 수집을 끌지 여부. welcome › startButton이 `get_nickname()`을 클라우드 `accList`에 추가한다. 정리본도 실행하면 다시 쌓인다. 블록 1개를 끄는 수정이지만 동작이 바뀌므로 승인이 필요하다.

## 6. 하지 않는 것

- 원본 삭제·수정, Release 자산 변경, 정리본 공개, 추출 소스·덤프 커밋.
- HGAI 학습 데이터, 모델 가중치, 시스템 동작에 필요한 리스트 삭제.
- 값·값의 해시를 로그, CI 출력, 이슈, 문서에 남기는 일.
