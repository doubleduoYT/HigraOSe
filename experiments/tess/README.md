# HigraOSe Tess 왕복 실험

[Issue #6](https://github.com/doubleduoYT/HigraOSe/issues/6)의 독립 실험이다. 한국어 v0.4.3e 경량본 36,619,073바이트를 릴리스 SHA-256으로 검사했다. 원본, 내보낸 코드, 리소스와 실행 로그는 로컬에 뒀다.

## 버전과 재현 방법

- [Tess f38c150](https://github.com/ddtt786/tess/tree/f38c1509e164c5cc836770297989983eaeb4aa90) v0.4.17, Node.js 24.22.3, pnpm 11.25.0. 고정 pnpm lockfile로 설치했고 의존성 lifecycle 스크립트는 실행하지 않았다.
- 루트·CLI·디컴파일러는 패키지 메타데이터에 MIT, 컴파일러는 ISC로 표시된다. 루트 LICENSE는 확인되지 않았다. 포함된 Blockly와 EntryJS 4.0.22는 Apache-2.0이다. 배포나 포크 전에 패키지별 라이선스·고지와 원본 리소스 별도 권리를 확인해야 한다.
- CLI에서 파서로 구문·의미를 검사하고, 컴파일러가 Entry 프로젝트 JSON과 에셋을 조립한다. 디컴파일러는 tar에서 프로젝트와 에셋을 읽어 Tess 소스를 만든다. 브라우저용 EntryJS 실행기와 PixiJS를 쓰는 TessVM이 있다. [상위 저장소 소스](https://github.com/ddtt786/tess/tree/f38c1509e164c5cc836770297989983eaeb4aa90/packages)

```sh
git clone https://github.com/ddtt786/tess.git /path/to/tess
git -C /path/to/tess checkout --detach f38c1509e164c5cc836770297989983eaeb4aa90
(cd /path/to/tess && pnpm install --frozen-lockfile --ignore-scripts)
bash experiments/tess/roundtrip.sh /path/to/tess /path/to/original.ent /path/to/new-output
```

디컴파일은 `--warnings --keep-svg`, 재빌드는 `--strict`로 실행했다. 세 명령 모두 종료 코드 0이었다. 118개 오브젝트 소스를 포함한 Tess 파일 119개가 생성됐다. 로컬 1회 측정에서 디컴파일 약 3.85초, 검사 1.99초, 빌드 5.24초였고 자식 프로세스 최대 RSS는 전체 단계에서 약 1.04 GiB였다. 별도로 업스트림 파서·컴파일러/디컴파일러 테스트 222개를 통과했다.

## 구조 및 호환성

| 항목 | 원본 | 재빌드 |
| --- | ---: | ---: |
| 장면 | 17 | 17 |
| 오브젝트 | 118 | 118 |
| 변수 레코드 | 197 | 197 |
| 그중 리스트 | 69 | 69 |
| 함수 | 6 | 6 |
| 신호 | 22 | 21 |
| 객체·함수 스크립트의 블록 및 중첩 파라미터 | 17,691 | 17,688 |
| 패키지에 실제 있는 이미지·사운드 참조 | 695 | 671 |
| Entry 내장 이미지·사운드 참조 | 37 | 0 |
| 패키지에서 파일이 없는 리소스 참조 | 0 | 60 |
| tar 일반 파일 / 하드링크 / 디렉터리 | 1,258 / 60 / 2,243 | 1,207 / 0 / 0 |

장면·오브젝트·변수·함수·신호에서 같은 ID는 0개였다. 신호 `14`가 빠졌고, 원본에서 해당 ID를 직접 전달하는 블록 파라미터는 발견되지 않았다. 함수 이름에 포함되는 프로젝트 고유 ID도 재생성된다. 원본은 gzip tar였고 재빌드는 압축 없는 47,307,776바이트 tar였다.

- `sound_from_to` 320개, `get_nickname` 4개, 기기 유형 4개, 타이머 읽기 300개·동작 32개, 함수 정의 6개의 수는 유지됐다. 이는 정적 블록 수 비교 결과다.
- 연결되지 않은 `opclAnim` 이동 두 블록과 `HGAI3/Background` BGM 블록은 Tess 소스 주석으로 남고 빌드에서 빠졌다. BGM의 소리 파라미터도 함께 빠졌다. Shell의 한 `char_at`은 `substring`으로 바뀌면서 인덱스 계산을 두 번 실행한다. 이 변환이 원본 Shell 입력 결과를 바꾸는지는 실행 확인이 남았다. 텍스트/숫자 리터럴 블록 수도 달라졌다.
- 장면, 오브젝트, 종류, 리소스 이름과 같은 이름의 출현 순서로 대응시켰다. 같은 파일 해시 633개, 내용이 바뀐 이미지 1개, 짝을 찾지 못한 원본 이미지 1개가 있었다. 내장 리소스 37개는 패키지 경로로 바뀌었다. 파일 해시만으로 이미지의 시각적 동등성을 판단할 수 없다.
- Tess의 tar 리더가 일반 파일 외 타입을 건너뛰어 원본 하드링크 소리 60개가 빠졌다. 추출한 원본 복사본의 하드링크를 독립 일반 파일로 풀어 다시 디컴파일·검사·엄격 빌드했더니 누락 60개가 모두 사라졌다. 이 우회 결과는 약 353 MiB의 tar였고 신호·블록·이미지 차이는 남았다. 수정한다면 업스트림의 [tar 리더](https://github.com/ddtt786/tess/blob/f38c1509e164c5cc836770297989983eaeb4aa90/packages/decompiler/src/tar.ts)가 검증된 내부 하드링크를 풀어 같은 에셋으로 처리하는 방향을 먼저 제안한다.

## 브라우저 초기 실행 측정

`smoke.mjs`는 추출한 두 트리를 읽고 Tess의 EntryJS 4.0.22 서버와 TessVM에서 각각 구동한다. Chromium 156 헤드리스와 소프트웨어 WebGL에서 조합당 2회 실행했다. Chromium 경로, Playwright 모듈 진입점, 두 추출 경로를 인수로 넘긴다.

```sh
TESS_TRIALS=2 node experiments/tess/smoke.mjs /path/to/tess \
  /path/to/playwright/index.mjs /usr/bin/chromium /path/to/original-tree /path/to/rebuilt-tree
```

| 실행기와 입력 | 실행 준비 시간 | 클릭 후 시작 화면 해제 | 브라우저 rAF | JS 힙 |
| --- | ---: | ---: | ---: | ---: |
| EntryJS 원본 | 6.54–7.40초 | 2.71–2.99초 | 37–41 FPS | 128–149 MiB |
| EntryJS 재빌드 | 7.39–7.85초 | 2.64–2.91초 | 27–56 FPS | 122–130 MiB |
| TessVM 원본 | 1.37–2.09초 | 1.72–2.72초 | 1–4 FPS | 28–35 MiB |
| TessVM 재빌드 | 1.00–1.13초 | 0.62–0.64초 | 8–9 FPS | 약 28 MiB |

8회 모두 실행 버튼 뒤 캔버스가 표시됐다. EntryJS의 고정 정적 라이브러리는 미리 받아 제공했고 외부 폰트·서비스는 차단했다. 원본 실행에서 내장 리소스 요청 일부가 404였고 재빌드는 빠진 소리 요청이 404였다. TessVM의 `/kernel.wasm` 요청도 404였다. 측정값은 2초간 브라우저 프레임 콜백과 CDP의 JS 힙 관측치다. 전용 장치에서 측정한 런타임 틱, 전체 프로세스 메모리 또는 동등한 기능을 실행한 성능 비교는 아직 없다. 공식 엔트리 편집기의 파일 가져오기·재저장과 부팅 이후 화면·앱·Shell·VFS·HGAI·음악 동작은 미검증이다.

## 도입 판단

v1.0.0의 편집·릴리스 기준은 엔트리 프로젝트로 유지한다. Tess 소스는 실험과 코드 읽기에 활용할 수 있다. 실제 빌드 경로에 넣기 전에는 하드링크와 이미지 동등성, ID·신호·리터럴과 Shell 표현을 보존하는 회귀 케이스, 그리고 공식 엔트리에서 가져오기와 주요 동작 비교가 필요하다. #19의 데이터 공개 범위가 결정되기 전에는 생성 소스와 리소스를 공개 저장소에 올리지 않는다. [공개 범위 이슈](https://github.com/doubleduoYT/HigraOSe/issues/19)
