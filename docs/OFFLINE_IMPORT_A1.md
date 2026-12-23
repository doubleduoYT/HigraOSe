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
| 대상 `.ent` | **없음.** 릴리스가 draft라 인증 다운로드가 필요하다 (#19, `archives/README.md`) |

즉 막히는 건 편집기가 아니라 **입력 파일**이다. 정리본을 만들려면 원본 baseline을 먼저 받아야 한다.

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

## 4. 결과 반영

- `docs/RUNTIME_MATRIX.md`의 "실행 기록" 표에 날짜·실행자·대상 해시 앞 12자·환경(엔트리 오프라인 버전,
  Windows 버전)을 한 줄 추가하고, A1·A1a·A2·A3 칸을 `PASS`/`FAIL(KI-번호)`/`N/A`로 채운다.
- 하드링크 결과는 KNOWN_ISSUES.md의 **KI-016** 상태를 바꾸는 근거다. 세 갈래로 갈린다.
  - 60 유지 → 재패키징도 하드링크를 유지하면 된다. KI-016 해소.
  - 0으로 펼쳐짐 → `.ent` 형식상 하드링크는 선택적이라는 뜻. Codex의 pack 규칙을 "펼침 허용"으로 확정하고,
    기준 원본 바이트는 Release 보존본으로만 유지한다.
  - 가져오기 실패 → 기준 원본을 공식 편집기로 열 수 없다는 뜻. v1.0.0 전략(네이티브 엔트리 유지 여부)을
    다시 검토해야 하므로 리드 판단이 필요하다.
- 실패하거나 예상과 다르면 **값을 뺀** 오류 메시지와 구조 수치만 Issue #18에 남긴다.

## 5. 이 절차로 확인되지 않는 것

가져오기·저장만 본다. 셸 입력, 키보드, 음악 연속성, HGAI, 전화·문자 같은 동작 항목은
`docs/RUNTIME_MATRIX.md`의 B–I 구간이고 별도 실행이 필요하다. A1이 통과해야 그 항목들을
공식 편집기에서 실행할 수 있다.
