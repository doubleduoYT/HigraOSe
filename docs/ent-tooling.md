# 엔트리 원본 패키징 검증

기능 비교 기준은 한국어 경량 원본 `HigraOS-Beta-v0.4.3e.ent`이다. 크기는 36,619,073바이트이며 SHA-256은 `ca23cd1740eb48ccc877cd3b230aeb4144fbf34cc0a697253ae29036d32845df`다. 같은 버전명의 359,689,257바이트 파일과 별개다. 실제 추출본을 Git에 추가하는 경로로는 `src/entry/`를 제안한다. 원본과 추출본은 접근 제한 작업 공간에서만 다룬다. 공개 기준은 별도로 승인한 [개인정보 정리본](entry-privacy.md)을 사용한다.

## 확인된 구조

릴리스의 원본 6개는 gzip으로 압축한 tar이며 `temp/project.json`이 들어 있다. 경량 기준본에는 장면 17개, 오브젝트 118개, 변수·리스트 등 변수 레코드 197개, 신호 22개, 함수 6개가 있다. tar의 일반 파일 1,258개와 하드링크 60개가 논리 파일 경로 1,318개를 구성한다. 디렉터리는 2,243개다. 파일과 디렉터리 수에는 프로젝트 JSON 및 참조되지 않는 엔트리도 포함된다.

## 로컬 실행

Python 3.10 이상과 기존 쓰기 가능한 작업 디렉터리가 필요하다.

```sh
python3 -m unittest discover -s tests -v
work="$(mktemp -d)"
original="/path/to/HigraOS-Beta-v0.4.3e.ent"
python3 tools/ent_package.py validate "$original"
python3 tools/ent_package.py unpack "$original" "$work/entry"
python3 tools/ent_package.py pack "$work/entry" "$work/repacked.ent"
python3 tools/ent_package.py compare "$original" "$work/repacked.ent"
python3 tools/ent_package.py validate "$work/repacked.ent"
```

- 추출은 `temp/` 아래의 일반 파일과 디렉터리, 앞서 읽은 일반 파일을 가리키는 내부 하드링크만 허용한다. 크기 상한은 전체 압축 해제 스트림 256 MiB, 개별 파일 64 MiB, 프로젝트 JSON 16 MiB, 엔트리 20,000개다. 생성할 경로가 이미 있으면 중단한다. 이 상한은 경량 기준본을 대상으로 설정했으며 별도의 359 MB 내보내기는 지원 대상으로 검증하지 않았다.
- 비교는 파일과 디렉터리 경로 전체, 파일별 SHA-256, 같은 파일에 연결된 하드링크 경로 묶음을 확인한다. 타임스탬프·권한·소유자·아카이브 순서는 비교 대상에서 제외한다. 재패키징에서 tar 메타데이터를 정규화하므로 압축 파일 전체의 SHA-256은 원본과 다를 수 있다.
- `validate`는 프로젝트 JSON과 동일 스프라이트 내 리소스 ID, 선택 이미지, 패키지 내부 경로를 확인한다. 엔트리 내장 경로 37개는 런타임 확인 대상으로 기록한다. 장면·변수·신호·함수 및 블록 분석은 [Claude의 ent_inspect.py](https://github.com/doubleduoYT/HigraOSe/pull/4)가 담당한다. 정리본이 승인되면 Actions는 정리본과 그 재패키징본에 `--strict --json`을 실행한 뒤 JSON 객체 키 순서를 정규화하고 포장에 따라 달라지는 `archive.path`, `archive.sha256`, `archive.bytes`만 제거해 비교한다. 하드링크 수 같은 아카이브 구조와 모든 분석 결과는 비교 대상이다. #4가 기준 브랜치에 들어오면 분석기를 제거하는 변경도 실패한다.

## 편집 소스 가져오기와 CI

아래 단계는 공개 권한을 확인하고 소스 반입을 승인한 뒤 적용한다.

1. 승인된 정리본에서 `python3 tools/ent_package.py layout "$approved_baseline" > src/entry-layout.json`을 실행하고 추출본을 `src/entry/`에 둔다.
2. Git으로 일반 파일 경로와 함께 레이아웃 파일을 추적한다. Git 체크아웃은 하드링크를 일반 파일로 되돌리고 빈 디렉터리를 생략하므로, `pack src/entry "$work/edited.ent" --layout src/entry-layout.json`으로 복원한다. 레이아웃에 연결된 두 경로의 내용이 달라지면 패키징이 실패한다. 함께 바뀌어야 하는 파일은 두 경로를 함께 편집하고, 의도적으로 독립시킬 때는 레이아웃을 함께 리뷰한다.
3. Actions의 **Entry tools and approved baseline**은 합성 테스트를 실행하고, 공개 정리본에 대한 체크섬이 설정되면 그 정리본의 재패키징과 정적 보고서 비교를 실행한다. **Edited source package**는 가져온 작업 트리에서 새 패키지를 만들고 리소스·블록 참조를 검사한다. 편집 소스가 반입되기 전에는 두 번째 작업에 안내 메시지를 남긴다. 반입 뒤 기준 브랜치에서 프로젝트 JSON이 사라지면 실패한다.

## 엔트리 재가져오기와 실행

1. 오프라인 테스트용 두 파일의 SHA-256, 엔트리 제품 및 정확한 버전(온라인 또는 오프라인), OS와 검증 일시를 기록한다. 같은 환경에서 두 프로젝트에 각각 새 작업 공간을 사용하고 초기 상태를 동일하게 맞춘다.
2. 각 프로젝트를 열고, 저장한 다음 다시 연다. 화면 및 기본 이미지·사운드, 콘솔 오류와 로딩 실패를 확인한다. 내장 리소스 참조 37개는 경로로만 확인돼 있으므로 로컬 내장 리소스 로드 여부를 점검한다.
3. [Claude의 상세 검증표](https://github.com/doubleduoYT/HigraOSe/blob/ccr-2c2fa8aa-gq04e4/docs/RUNTIME_MATRIX.md)로 부팅·종료·재시작, 잠금, 앱 전환, Shell, 가상 파일시스템, HGAI, 반복 전환과 실패 복구를 확인한다. 동일한 입력을 사용하고 원본 결과, 재패키징본 결과, 차이 및 재현 조건을 기록한다. 원본에 없는 기능은 근거와 함께 해당 없음으로 표시한다.
4. 실행에 실패하면 가져오기·저장·부팅·개별 기능 중 어느 단계에서 실패했는지 분리 기록한다. 자동 정적 검증과 수동 실행 결과를 별도 항목으로 PR에 남긴다.

엔트리 가져오기와 실행은 패키징 CI에 포함되지 않는다.
