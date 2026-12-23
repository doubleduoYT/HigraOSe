# A1 — 엔트리 오프라인 가져오기 검증 절차 (Windows)

Issue [#18](https://github.com/doubleduoYT/HigraOSe/issues/18) · 매트릭스 항목 [A1·A1a](RUNTIME_MATRIX.md) · 관련 KI-016

이 저장소의 모든 기록은 정적 분석이고, 공식 엔트리에서 `.ent`를 **실제로 열어본 사람은 아직 없다**.
엔트리 오프라인에는 Linux 빌드가 없어서 CI나 컨테이너로 대신할 수 없다. 그래서 Windows 호스트 1대에서
사람이 한 번 실행하는 이 절차가 #18, KI-016, 그리고 `docs/RUNTIME_MATRIX.md` 전체의 선행 조건이다.

확인하려는 것은 두 가지다.

1. **열리는가** — 하드링크 60개가 든 tar를 엔트리 가져오기가 받아들이는가 (KI-016).
2. **다시 저장하면 무엇이 되는가** — 엔트리가 하드링크를 유지하는지, 실파일로 펼치는지. 이 답이 Codex의
   재패키징 규칙(`tools/ent_package.py`의 링크 처리)과 릴리스 산출물 형식을 정한다.

## 0. 시작 전 (개인정보)

- **정리본으로 먼저 한다.** 원본 6개에는 다른 사용자가 쓴 값이 들어 있다 (KI-017). 원본은 정리본과
  대조가 꼭 필요할 때만, 비공개 환경에서 연다.
- 엔트리 계정으로 **로그인하지 않는다.** 오프라인 편집기는 로그인 없이 동작한다. 클라우드 변수·리스트가
  있는 작품이므로, 로그인 상태에서 실행하면 클라우드 쓰기가 일어날 수 있다.
- 리스트 내용이 화면에 보이면 **캡처하지 않는다.** 이 절차의 기록물(아래 표, 이슈 댓글)에 리스트 값이나
  값의 일부를 옮기지 않는다. 필요한 건 개수·구조·오류 메시지뿐이다.
- 가져오기 전에 네트워크를 끊어두면 위 두 가지를 확실히 피할 수 있다.

## 1. 준비

### 실행 호스트 (2026-12-23 확인)

| 항목 | 확인 결과 |
|---|---|
| 엔트리 오프라인 | **설치돼 있음** — `C:\Entry\Entry.exe`, ProductVersion **2.1.28.0** (Electron 패키징) |
| 사용자 프로필 | `%APPDATA%\Entry` (마지막 사용 2026-10-06) |
| Python | 3.14.2 |
| OS | Windows 11 Education 10.0.26100 |
| 디스크 여유 | 약 14.9 GB (`C:` 단일 볼륨) |
| 대상 `.ent` | **확보됨** (2026-12-23) — 리드 승인 아래 draft 릴리스에서 인증 다운로드, 저장소·클라우드 동기화 경로 밖의 접근 제한 디렉터리에 읽기 전용 보관. `SHA256SUMS.txt` 대조 6/6 일치. 작업용 사본은 별도 |

원본 백업 경로와 작업용 사본 경로는 이 저장소에 적지 않는다 (로컬 전용).

### 프로필 잔여물 (왕복 비교 오염 방지)

엔트리 오프라인은 `%APPDATA%\Entry` 아래에 가져온 작품의 리소스를 남긴다. 2026-12-23 기준 상태:

| 폴더 | 파일 | bytes |
|---|---:|---:|
| `import` | 1 | 74,722 |
| `temp` | 23 | 56,931 |
| `uploads` | 1,498 | 69,481,033 |

이전 작업의 산물이므로 **지우지 않는다.** 대신 가져오기 직전과 직후에 위 3개 폴더의 파일 수·합계 크기를
적어 두면, 이번 가져오기가 남긴 footprint만 떼어 볼 수 있다. 1,246개 png와 11개 mp3가 `uploads`에
추가되는지가 리소스 전개 방식을 보여주는 신호다.

```powershell
foreach ($d in 'import','temp','uploads') {
  $f = Get-ChildItem "$env:APPDATA\Entry\$d" -Recurse -File -ErrorAction SilentlyContinue
  "{0}: {1} files, {2} bytes" -f $d, $f.Count, ($f | Measure-Object Length -Sum).Sum
}
```

### 대상 파일과 기대 해시

| 대상 | 파일 | SHA-256 | 용도 |
|---|---|---|---|
| 원본 baseline | `HigraOS-Beta-v0.4.3e.ent` | `ca23cd1740eb48ccc877cd3b230aeb4144fbf34cc0a697253ae29036d32845df` | 정리본 생성 입력 + 대조용 (비공개 환경에서만) |
| 정리본 후보 | `HigraOS-Beta-v0.4.3e-public.ent` | `privacy/README.md`·`patches/pipeline.json`의 고정값 | **A1a 기본 대상** |
| 패치 후보 | `out/candidates/…` | `manifest.json` | 단계별 후보 (선택) |

```powershell
Get-FileHash -Algorithm SHA256 .\HigraOS-Beta-v0.4.3e-public.ent | Format-List
```

가져오기 전 구조를 먼저 찍어둔다 (원본을 디스크에 풀지 않고 메모리에서 읽는다).

```powershell
python tools\ent_inspect.py .\HigraOS-Beta-v0.4.3e-public.ent --json -o before.json
```

기대값 (원본 0.4.3e 기준, 정리본도 구조는 같다):
멤버 3,561 = 파일 1,258 + 디렉터리 2,243, 하드링크 60, 심볼릭 링크 0, 압축 해제 46,805,640 bytes,
png 1,246 · mp3 11 · json 1. 장면 17 · 오브젝트 118 · 변수 126 · 리스트 69.

실행 때 편집기가 보고하는 버전도 적어둔다 (도움말 → 정보). 바이너리 메타데이터상으로는 2.1.28.0이다.

정리본은 원본에서 로컬로 만든다 (공개하지 않는다, #19).

```powershell
python tools\ent_privacy.py audit    .\HigraOS-Beta-v0.4.3e.ent --policy privacy\policy.json
python tools\ent_privacy.py sanitize .\HigraOS-Beta-v0.4.3e.ent .\HigraOS-Beta-v0.4.3e-public.ent --policy privacy\policy.json
python tools\ent_privacy.py verify   .\HigraOS-Beta-v0.4.3e.ent .\HigraOS-Beta-v0.4.3e-public.ent --policy privacy\policy.json
```

## 2. 가져오기 (A1 / A1a)

1. 엔트리 오프라인 실행 → **로그인하지 않음** 확인.
2. 파일 → 작품 불러오기 → 대상 `.ent` 선택.
3. 아래를 기록한다.
   - 열렸는가 / 오류가 났는가. 오류면 **메시지 전문**과 발생 시점(불러오기 중 / 열린 뒤).
   - 불러오기에 걸린 대략의 시간, 편집기가 멈추는 구간이 있었는지.
   - 열린 뒤 장면 탭 수, 오브젝트 목록 수 (A2: 17 / 118 기대).
   - 위 PowerShell 한 줄을 다시 돌려 `import`/`temp`/`uploads`의 파일 수·크기 증가분.
4. 소리 확인 (A3, KI-016 핵심): `music` 장면과 다른 장면 2곳(`home`, `shell`)의 `MusicService`
   오브젝트를 열어 **소리 탭에 mp3가 있는지, 재생되는지** 확인한다. 하드링크 60개는 장면별
   `MusicService` 사본들이 공유하는 mp3를 가리킨다. 가져오기가 링크를 잘못 처리하면 **일부 장면에서만
   소리가 없거나 0바이트**로 나타난다 — 그게 KI-016이 확인하려는 증상이다.

여기서 멈춰도 A1은 끝난다. 아래 3단계는 #18의 나머지 절반이다.

## 3. 다시 저장 왕복 (#18의 결정 근거)

1. 작품을 그대로(아무것도 고치지 않고) 파일 → 작품 저장하기 → 새 이름 `reexport.ent`.
2. 구조를 다시 찍어 비교한다.

```powershell
Get-FileHash -Algorithm SHA256 .\reexport.ent | Format-List
python tools\ent_inspect.py .\reexport.ent --json -o after.json
python tools\ent_package.py validate .\reexport.ent
python tools\ent_package.py compare .\HigraOS-Beta-v0.4.3e-public.ent .\reexport.ent
```

3. 기록할 것:
   - `reexport.ent`의 바이트 크기와 SHA-256 (입력과 같은지, 거의 확실히 다를 것이다).
   - **하드링크 수**: 60 유지인가, 0인가(실파일로 펼침). 0이면 압축 해제 크기가 늘어난다.
   - 멤버 수·종류 변화, `temp/project.json`이 1개인지.
   - `compare`가 보고한 차이의 종류 (바이트 차이 / 구조 차이 / 리소스 차이).
   - 클라우드·실시간 표시가 바뀌었는지 (정리본은 `cloud: local`이어야 한다). **값은 적지 않는다.**

## 4. 실행 결과 (2026-12-23/24, DoubDu 호스트)

환경: 엔트리 오프라인 2.1.28 (`C:\Entry\Entry.exe`, ProductVersion 2.1.28.0) · Windows 11 Education 10.0.26100 · 비로그인 · 네트워크 연결 상태에서 실행(업데이트 확인만 발생, 클라우드 쓰기 없음).
대상: 정리본 `aba9fd4eddba` (`ent_privacy sanitize` 출력, 36,443,259 bytes). 원본은 열지 않았다.

### A1 — 가져오기

| 항목 | 결과 |
|---|---|
| 가져오기 성공 | **예** (실행 4회차, 23:30:51) |
| 하드링크 거부 | **없음.** 편집기의 unpack 필터는 `SymbolicLink`만 거른다 (정적 확인), 하드링크는 통과 |
| 전개 결과 (`%APPDATA%\Entry\temp`) | 경로 1,318 · 디렉터리 2,242 · 고유 inode 1,258 · 실 사용 46,805,608 bytes · `nlink>1` 경로 64 (inode 그룹 4) = **추가 링크 항목 60** |
| 확장자 | png 1,246 · mp3 71 · json 1 |
| 프로필 잔여물 | 가져오기는 `uploads\<id>\temp`로 풀고 → `%APPDATA%\Entry\temp`로 **이동**한다. `uploads`에 영구 추가되는 리소스는 없고 빈 디렉터리만 남는다 |

**하드링크 60개는 가져오기에서 그대로 유지된다.** inode 단위로 세야 하며, `Get-ChildItem`이나 단순 walk는
하드링크를 중복 집계해 용량이 부풀어 보인다. Node `fs.Stats.ino`는 float64라서 Windows 64비트 파일 ID에서
정밀도를 잃고 inode가 충돌한다(1,258 대신 1,254로 보고) — 측정은 Python `os.stat()`로 한다.

### A1a — 재저장 왕복

편집기가 번들한 `node-tar`로 `saveProject`와 **같은 설정**(`gzip {level:6, memLevel:9}`, `portable:true`,
`cwd` = userData, 엔트리 `['temp']`, 심볼릭 링크 제외)을 적용해 `temp`를 다시 포장했다.

| 항목 | 결과 |
|---|---|
| 입력 | `aba9fd4eddba`, 36,443,259 bytes |
| 출력 | `5b5d32540269`, 36,601,143 bytes |
| `ent_package.py compare` | `identical: 1318 file SHA-256 hashes and 2243 directory paths and 60 hard links` |

즉 **바이트는 다르지만 구조·내용·하드링크 60개는 전부 같다.** → KI-016 세 갈래 중 **"60 유지"**.

제약: 이 포장은 편집기의 pack 경로를 그대로 재현한 것이지 **편집기 UI의 "작품 저장하기"를 거친 것이 아니다.**
따라서 `changeObjectsPath(toExternal)` + `JSON.stringify`로 `project.json`이 재작성되는 경로는 검증되지 않았다.
리소스와 링크 처리는 확정, `project.json` 정규화 차이는 미확정이다.

### A2 / A3

**미실행.** 장면·오브젝트 개수(A2)와 장면별 mp3 재생(A3)은 화면을 봐야 한다. 이 세션에는 GUI 조작·캡처 수단이
없었다. `temp`에 mp3가 71개 들어 있고 하드링크 그룹이 4개로 유지된 것까지는 확인됐으므로, A3의 전제인
"장면별 MusicService가 같은 mp3를 공유한다"는 구조는 깨지지 않았다.

### 가져오기 신뢰성 — 환경 제약 (숨기지 않고 기록)

실행 8회 중 **가져오기까지 도달한 것은 2회뿐**이다 (성공 1, 실패 1). 나머지 6회는 `loadProject` 자체에
도달하지 않았다. 좀비 `Entry.exe` 프로세스(`HasExited=True`인데 WMI에 남음)가 Electron의
single-instance lock을 쥐고 있어 새 인스턴스가 조용히 종료되는 경우를 확인했고, `--user-data-dir`로
프로필을 분리해 우회했다. 그래도 프로세스가 살아 있는데 로그에 아무것도 남기지 않는 실행이 있었다.
업데이트 확인이 `hasNewVersion: true (2.1.37)`를 반환하므로 모달 대화상자가 떠 있었을 가능성이 있으나,
화면을 볼 수 없어 **원인 미확정**이다. 환경 문제이지 아카이브 문제는 아니다 — 같은 파일이 실행 4회차에
문제없이 열렸다.

### 제품 결함 (엔트리 오프라인 2.1.28, 아카이브와 무관)

1. **가져오기가 `moveSync`에서 실패할 수 있다.** 실행 1회차에서
   `moveFile to …\uploads\<id>\temp to …\Entry\temp` 직후 `loadProject failed`. `loadProject`는
   `removeDirectoryRecursive(userData/temp)` 직후 `fs-extra.moveSync(..., {overwrite:true})`를 호출한다.
   같은 `moveSync`를 외부에서 동일 인자로 재현하면 성공하므로 **비결정적 실패**다 (잔여 핸들·타이밍 의심).
2. **실제 오류가 로그에 남지 않는다.** `ipcMainHelper`가 `m.error("loadProject failed, ${e.message}")`로
   작은따옴표 아닌 **쌍따옴표 리터럴**을 쓴다. 템플릿 리터럴이 아니라서 `${e.message}`가 그대로 출력되고
   원인을 알 수 없다. 1번의 진단이 불가능한 이유가 이것이다.

두 건 모두 상용 엔트리 오프라인의 문제이고 이 저장소의 아카이브·도구와는 관계없다. 심볼릭 링크 권한
오류는 이번 실행에서 **발생하지 않았다** (아카이브에 심볼릭 링크가 0개, 편집기도 심볼릭 링크만 필터).

### 최상위 `user` / `nickname`

- `nickname`은 **최상위 키로 존재하지 않는다.** `privacy/policy.json`의 `nickname: keep`은 JSON 필드가
  아니라 `get_nickname()` 블록 정책이다. 정리 대상이 없다.
- `user`는 24자 계정 식별자로 존재한다 (`parent`, `origin`도 같은 계열). 제거본
  (`user` 삭제, 36,443,198 bytes)을 만들어 두었으나 **가져오기 검증은 못 했다** — 위 신뢰성 제약으로
  해당 시도들이 전부 `loadProject`에 도달하지 못했다. 따라서 `user` 제거 가부는 **여전히 미결**이고,
  KI-017의 "`user` 제거 여부"는 열린 채로 둔다.

### 해시 고정값 재현 실패 (별도 사안)

고정된 `.ent` SHA-256이 이 호스트에서 재현되지 않는다.

| 생성기 | 고정값 | 이번 출력 |
|---|---|---|
| `ent_privacy sanitize` | `0c4950d7d08d…` | `aba9fd4eddba…` |
| `ent_sanitize.sanitize` | `ea9c25f07bbf…` | `dc8149861f4d…` |

**내용은 정상이다**: `ent_privacy verify` 통과, `ent_package compare` 동일, 내부 tar도 두 생성기가
같은 48,988,160 bytes. 차이는 gzip 컨테이너 바이트뿐이다. `privacy/policy.json`은 고정값을 정한 커밋
(`4da428c`) 이후 변경이 없고, 생성기 변경분은 reader 강화뿐이다. 이 호스트의 CPython 3.14.2는
`zlib 1.3.1.zlib-ng`를 쓰는데, 같은 내부 tar를 GNU gzip 1.14로 다시 압축하면 **세 번째 값**이 나온다.
deflate 구현 차이가 유력하지만 비교용 stock-zlib 파이썬이 없어 **증명되지 않았다.**
→ `.ent` gzip 바이트 대신 **내부 tar 다이제스트나 멤버별 해시로 고정**하는 편이 맞다.
`patches/pipeline.json`과 `tools/ent_patch.py`는 AGENTS.md상 Codex 영역이므로 이슈로 전달한다.

## 5. 결과 반영

- `docs/RUNTIME_MATRIX.md`의 "실행 기록" 표에 날짜·실행자·대상 해시 앞 12자·환경(엔트리 오프라인 버전,
  Windows 버전)을 한 줄 추가하고, A1·A1a·A2·A3 칸을 `PASS`/`FAIL(KI-번호)`/`N/A`로 채운다.
- 하드링크 결과는 KNOWN_ISSUES.md의 **KI-016** 상태를 바꾸는 근거다. 세 갈래로 갈린다.
  - 60 유지 → 재패키징도 하드링크를 유지하면 된다. KI-016 해소.
  - 0으로 펼쳐짐 → `.ent` 형식상 하드링크는 선택적이라는 뜻. Codex의 pack 규칙을 "펼침 허용"으로 확정하고,
    기준 원본 바이트는 Release 보존본으로만 유지한다.
  - 가져오기 실패 → 기준 원본을 공식 편집기로 열 수 없다는 뜻. v1.0.0 전략(네이티브 엔트리 유지 여부)을
    다시 검토해야 하므로 리드 판단이 필요하다.
- 실패하거나 예상과 다르면 **값을 뺀** 오류 메시지와 구조 수치만 Issue #18에 남긴다.

## 6. 이 절차로 확인되지 않는 것

가져오기·저장만 본다. 셸 입력, 키보드, 음악 연속성, HGAI, 전화·문자 같은 동작 항목은
`docs/RUNTIME_MATRIX.md`의 B–I 구간이고 별도 실행이 필요하다. A1이 통과해야 그 항목들을
공식 편집기에서 실행할 수 있다.
