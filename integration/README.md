# Entry 통합 후보 생성

기능 기준은 한국어 경량 v0.4.3e다. 아래 해시는 리더 공개 승인 전의 **비공개 검증 후보**를 식별한다. 원본 바이트는 비공개 저장소에 보존한다.

1. Claude의 #4 해시별 v2 정책을 사용하고, 본 후보에서는 `nickname: keep`, `top_level.user: keep`을 사용한다. 원작 계보도 유지한다. 공식 Entry에서 소유자 필드 필요성을 검증한 뒤 별도로 확정한다.
2. `ent_sanitize.py`로 데이터 전용 복사본을 만든다. Claude의 `ent_privacy.py verify`를 같은 정책으로 실행한다. 비어 있고 로컬화된 데이터 리스트와 리소스·비대상 필드 보존을 먼저 확인한다.
3. 신뢰된 작업 디렉터리에 #27 `7d0c8cd`의 tools/patches를 준비한 뒤, #29의 `015`, 이 디렉터리의 `065`, #28 `f655df3`의 `070` 및 공통 연락처 JSON, #24 `814e487`의 `080`, #25 `345f6dd`의 `090`을 추가한다. 검토한 커밋에서만 코드를 가져온다.
4. 아래 명령을 비공개 경로에서 실행한다. `--through privacy` 또는 `--through shell`은 앞 단계를 따로 확인하고, `--apps phone`/ `--apps messages`는 공통 연락처 위에 한 앱만 올린다. 각 단계는 패치와 오프라인 정적 분석, 번들 리소스 검사를 실행한 뒤 산출물 해시를 기록한다.

```sh
umask 077
python3 tools/entry_candidate.py /private/data-only.ent \
  ea9c25f07bbf13d67c3c3624656291e18adaa3443dbd5cadbe4d102fe94dae59 \
  /private/reviewed-patch-checkout /private/new-candidate-dir
```

| 검증 단계 | SHA-256 |
| --- | --- |
| 데이터 정리만 | `ea9c25f07bbf13d67c3c3624656291e18adaa3443dbd5cadbe4d102fe94dae59` |
| #27 자동 수집 삭제 및 Guest 표시 | `daac741794abda56b4e2353d1035229f29256ca0e1e72636d6c6e6d6e08d72a1` |
| 셸 수정 및 모달 가드 | `91a4979348c6bec47548f6f9d097c44d5d134897a80d757ddd6eca551c46b7c7` |
| 공통 가상 연락처 | `a9dcd0bbe87220e7013d170be887cf104f57cb48faf51830c2f825693b1b2a36` |
| 전화 장면 상태 | `b92caa65fa16f3e676b2af88aa8333c0977ed2595bc198b0cb1b74fea4ba1926` |
| 전화·문자 장면 상태 | `169a471b67e4595877d152317af5bf923a1847390d083100668461adb0a662b9` |

표시용 닉네임은 기존 인사 스크립트에 남아 있다. 빈 문자열은 기존 Guest 분기에 들어간다. 오프라인 검증에서 값 조회·외부 송신·클라우드 재연결이 없어야 한다. 실패 시 표시용 리포터 대신 고정 Guest를 검토한다.

공식 Entry에서는 계보·가져오기·재저장과 실제 런타임을 [#18](https://github.com/doubleduoYT/HigraOSe/issues/18)의 매트릭스로 확인한다. OS 버전은 0.4.3e를 유지한다. 구버전 숫자형 암호 후보는 인증 경로가 검증되기 전까지 자료형 변경을 거부한다. HG OS 2의 곡 목록은 실제 소리 리소스와 별도 검토한 행을 명시할 때만 반영한다. 출고 검증은 앱의 로컬 기록을 따로 점검한다. 모든 해시는 검증 후보용이며 Release 등록과 병합은 승인 후 수행한다.
