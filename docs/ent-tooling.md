# 엔트리 원본 패키징 검증

개발 기준은 [entry-originals 릴리스](https://github.com/doubleduoYT/HigraOSe/releases/tag/entry-originals)의 한국어 경량본 `HigraOS-Beta-v0.4.3e.ent`이다. 크기는 36,619,073바이트이며 SHA-256은 `ca23cd1740eb48ccc877cd3b230aeb4144fbf34cc0a697253ae29036d32845df`다. 같은 버전명의 359,689,257바이트 파일과 별개다. 실제 추출본을 Git에 추가하는 경로로는 `src/entry/`를 제안한다. 리소스 공개 범위와 라이선스를 확인하기 전에는 추출본을 로컬 작업 디렉터리에 둔다.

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

- 추출은 `temp/` 아래의 일반 파일과 디렉터리, 앞서 읽은 일반 파일을 가리키는 내부 하드링크만 허용한다. 크기 상한은 전체 압축 해제 스트림 256 MiB, 개별 파일 64 MiB, 프로젝트 JSON 16 MiB, 엔트리 20,000개다. 생성할 경로가 이미 있으면 중단한다.
- 비교는 파일과 디렉터리 경로 전체, 파일별 SHA-256을 확인한다. 재패키징 시 tar 메타데이터를 정규화하므로 압축 파일 전체의 SHA-256은 원본과 다를 수 있다.
- `validate`는 프로젝트 JSON과 동일 스프라이트 내 리소스 ID, 선택 이미지, 패키지 내부 경로를 확인한다. 엔트리 내장 경로 37개는 런타임 확인 대상으로 기록한다. 장면·변수·신호·함수 및 블록 분석은 [Claude의 ent_inspect.py](https://github.com/doubleduoYT/HigraOSe/pull/4)가 담당한다. Actions는 도구가 함께 있는 브랜치에서 원본과 재패키징본에 `--strict`로 실행한다.

## 엔트리 재가져오기

[PR #4의 분석](https://github.com/doubleduoYT/HigraOSe/pull/4)과 Issue #5에서 협의한 상세 검증표를 사용한다. 동일한 엔트리 버전과 새 작업 공간에서 원본 및 재패키징본을 각각 가져와 저장한다. 검증표의 항목마다 원본 결과, 재패키징본 결과, 차이와 재현 조건을 기록한다. 원본에서 제공하지 않는 기능은 확인 근거를 남기고 해당 없음으로 기록한다. 가져오기 및 프로젝트 실행은 이번 작업에서 수행하지 않았다.
