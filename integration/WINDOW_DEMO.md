# 창 UI 실행 시연 (Tess 로컬 플레이어)

`window-demo.mjs`는 풀어 둔 후보를 고정한 Tess(`f38c1509e164c5cc836770297989983eaeb4aa90`, EntryJS 4.0.22)
플레이어로 헤드리스 Chromium에서 실행하고, 실제 마우스·키보드로 창 UI를 조작하며 화면을 녹화한다.
공식 엔트리 편집기 가져오기·다시 저장, 실제 소리 출력, 터치 기기는 확인하지 않는다.

## 준비
1. Tess를 고정 커밋으로 받아 `pnpm install --frozen-lockfile` (잠금 파일이 pnpm 11 형식이라 pnpm 11 필요).
   `node_modules/@entrylabs/entry/dist/entry.min.js`가 생긴다.
2. 플레이어 템플릿이 jsDelivr에서 받는 라이브러리 9개를 npm에서 같은 버전으로 받아 `VENDOR/pkgs/<이름@버전>/package/`에 푼다
   (`npm pack <이름@버전>`). 스크립트는 jsDelivr 요청을 이 파일로 돌려주고 그 밖의 외부 요청과 `/api/`는 막는다.
3. 후보를 `tools/ent_package.py unpack`으로 푼다.

```sh
node integration/window-demo.mjs /path/to/pinned-tess /path/to/vendor /private/unpacked-candidate /private/out
```

## 하는 일
부팅·환영(시작 버튼이 안 눌리면 home으로 바로 이동) → home → 셸 창(`help`, `neofetch` 입력, 제목 표시줄 끌기)
→ 전화 창(키패드) → 셸 본문 눌러 앞으로 → 문자 창 → 문자 최소화 → 전화 닫기 → 설정 → 음악 → 음악 닫기
→ HGAI(주의 화면 → NekoLabs → 메뉴) → 전원 → 모두 닫기. 단계마다 화면을 저장하고 `demo.webm`을 남긴다.
`창 열림` 리스트로 열림·최소화·닫힘을 기다리고, 기다림이 끝나지 않으면 기록만 하고 계속한다.

결과(화면, 영상)에는 개인정보 정리본만 쓴다. 클라우드 값이 보이는 화면은 공유하지 않는다.

## 결과와 종료 코드 (2026-12-28)
- `report.json`: 화면마다 장면·`창 열림` 7개·활성 창·런처 열림, 실패 목록, 작품 오류, 막은 외부 요청 수.
- 기대 상태와 다르거나 작품 오류(Runtime Error, pageerror)가 있으면 종료 코드 1. 막은 외부 요청은 실패로 보지 않는다.
- 엔트리 기본 소리(`bower_components/entry-js/images/media/…`, 예: HGAI2의 bark.mp3)는 Tess가 주지 않아 오류가 났다.
  설치된 `@entrylabs/entry` 패키지의 같은 파일로 돌려준다(작품 문제 아님).
- 막은 외부 글꼴 CSS는 빈 CSS로 답한다. 실패로 두면 플레이어가 가끔 디버그 창을 열어 무대가 작아진다. home에서 무대 너비가
  960이 아니면 실패로 센다.
- 화면 비교: `integration/window_compare.py` (docs/THEME.md).
