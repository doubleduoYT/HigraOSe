# 기준 버전 이전: v0.4.3e → v0.4.7e

2026-12-27, Claude. 브랜치 `claude/v047-fixes` (기준: `claude/ut3-integration`). 모두 **정적 확인**만 했다. 엔트리 실행 전 🧪.

## 결론

v0.4.3e 패치 26개 중 25개를 v0.4.7e 정리본에 그대로(코드 수정 없이) 적용한다. 그 앞의 fixes 단계에서 v0.4.7e 수정 4건과 MusicService 복원(505)을 먼저 적용한다. 1개(`privacy-guest-fallback`)는 v0.4.7e 전용 패치 503이 대신한다.
기존 패치 파일은 하나도 바꾸지 않았다. v0.4.7e와의 차이는 `patches/v0.4.7e/`의 설정과 수정 패치 4개로 흡수한다.

```sh
umask 077
python3 tools/ent_sanitize.py ORIGINAL-v0.4.7e.ent privacy/policy.json /private/v047-public.ent
python3 tools/ent_privacy.py verify --policy privacy/policy.json ORIGINAL-v0.4.7e.ent /private/v047-public.ent
python3 tools/ent_patch.py --patch-dir patches/v0.4.7e pipeline /private/v047-public.ent /private/v047-cand \
  --ringtone /private/HG-Incoming-Call.mp3
```

## v0.4.7e가 v0.4.3e 패치를 막던 이유

| 원인 | 영향 | 처리 |
|---|---|---|
| 새 boot·welcome 장면을 예전 장면 복사로 만듦 → 블록 ID 149개가 두 곳에 있음 (boot/bootL, welcome/welcomeL, home/bg1–welcome/bg6) | `ctx.find`가 "2개"로 멈춤 | `baseline.json`의 `legacy_scenes: [bootL, welcomeL]`: 겹치면 예전 장면 밖을 고름. `check_integrity`는 입력에 원래 있던 중복만 허용 |
| 오브젝트 이름 변경: `boot › bg`→`bg4`, `boot › (1)엔트리봇`→`(1)엔트리봇1`; 예전 welcome은 `welcomeL` | 패치의 위치 확인(`label ==`)이 실패 | `baseline.json`의 `aliases` 3개. v0.4.7e 전용 패치는 `NATIVE_NAMES = True`로 별칭을 쓰지 않음 |
| 셸 함수의 장면 이동 6곳이 예전 bootL·welcomeL을 가리킴 | ki008(`lock`) 전제 조건 실패. 셸 `logout`이 닉네임을 accList에 넣는 예전 시작 버튼으로 감 (#19) | 패치 504가 새 boot·welcome으로 바꿈 |
| 새 welcome 인사에 v0.4.3e와 같은 Guest 판정 버그 | 002는 예전 welcome만 고침 | 패치 503 (002는 `skipped`) |

## 결과 (입력 `8a2b8d93…f314`)

| 단계 | 변경 | 누적 sha256 | 단독 sha256 |
|---|---|---|---|
| fixes | 24 | `7373fa01e483…e7de` | 같음 |
| privacy | 1 | `3d6e6732c24e…5228` | 같음 |
| shell | 62 | `ba645b7ba686…dba7` | `9bedba0418ef…07bf` |
| communications | 3 | `be907f505f1b…d987` | `7d4d82db7887…e353` |
| phone | 120 | `d315e7026792…476f` | `7160874b310c…6ff0` |
| messages | 96 | `fa1ff4dc0f78…8206` | `05542d041d0b…8c66` |
| system | 18 | `522c4ad5bbc1…caac` | `4c837ec128cc…864a` |
| input | 64 | `81da996fba99…aad4` | `654f69fd1197…72e1` |
| ui | 205 | `be62668d222a…ae5c` | `50e3d854370a…6d33` |

- 18개 파일(누적 9 + 단독 9) 모두 `ent_inspect --strict`, `ent_package validate` 통과.
- 패치가 새로 만든 블록은 전부 이벤트(`when_…`, 함수 정의)로 시작하는 스레드 안에 있다. 떨어진 블록 묶음에 들어간 것은 없다. 부팅 초기화는 v0.4.3e와 같은 `boot › bg4`의 시작 버튼 스크립트에 들어간다.
- 회귀: 같은 v0.4.3e 정리본으로 기존 코드(`origin/claude/ut3-integration`)와 이 브랜치 코드의 v0.4.3e 파이프라인 결과 17개가 바이트 단위로 같다.
- `python3 -m unittest discover -s tests`: 135개 통과(13개 건너뜀, 실제 아카이브 필요).

## 계획

1. **완료 (정적)** — v0.4.7e 수정 4건, 개인정보 정책 항목, 도구 확장, v0.4.7e 파이프라인. 이 문서.
2. **런타임 확인 (Codex 제안)** — `integration/entryjs-smoke.mjs`·`entryjs-system.mjs`·`entryjs-edge.mjs`를 `09-ui.ent`를 푼 폴더로 실행. v0.4.3e와 다른 점: 부팅이 `HGLogo` 페이드 → `boot` 신호 → 로딩 막대 → 새 welcome → 밀어서 시작이다. 스모크의 장면 대기·클릭 순서를 여기에 맞춰야 할 수 있다.
3. **런타임에서 꼭 볼 것**
   - boot: 로고 회전이 멈추고(501) 부팅이 welcome까지 감. 엔트리봇 스크립트가 끝남(502).
   - 셸 `reboot`·`restart`·`shutdown -r` → 새 boot, `logout` → 새 welcome, `lock` → lock (504 + ki008).
   - 음악: 505로 다시 넣은 MusicService로 음악 앱 밖에서 재생 위치·자동 다음 곡이 v0.4.3e처럼 갱신되는지. 전화·문자의 `phone-music-last-action`도 함께.

### MusicService (DoubDu 메모로 확인)

v0.4.7e `boot › HGLogo`의 엔트리 메모(comment 블록 `segs`): "프로젝트 파일을 내보낼 때 파일 용량이 커지는 것을 방지하기 위해 music 장면을 제외한 나머지 장면들의 MusicService 오브젝트를 임시로 제거함. -덥듀, 2026-12.27".
즉 제거는 **임시**이고 의도된 기능 변경이 아니다. **결정 (2026-12-27): 원본은 가볍게 두고 파이프라인 패치 505로 다시 넣는다.**

- 505는 MusicSpectrumDriver가 남은 13개 장면(home, call, mesg, shell, more, powermenu, lock, hgai1–6)에 bootL의 MusicService를 복제해, v0.4.3e처럼 MusicSpectrumDriver 바로 앞에 넣는다.
- `ent_clone_diff --names MusicService`: 복원한 13개와 bootL은 v0.4.3e의 15개와 같은 스크립트 해시 `4d799b449d32`(5 스레드, 440 블록)이고, music 장면은 v0.4.3e와 같은 `f8e7a4e8e733`이다.
- 복제본은 bootL MusicService와 같은 소리·모양 파일을 가리킨다. 그래서 새 파일 없이 `09-ui.ent`가 MusicService 없는 빌드보다 68,572바이트(스크립트 JSON)만 크다. v0.4.7e 원본은 music과 bootL 두 MusicService가 같은 소리 4개를 따로 저장한다(21.5 MB × 2). 엔트리에서 내보낼 때 오브젝트마다 자원을 복사하기 때문으로 보이며(정적 추정), 메모의 용량 문제와 맞는다. 이 빌드를 엔트리에서 열어 다시 저장하면 자원이 다시 복사될 수 있으니, 릴리스는 파이프라인 결과 파일 그대로 쓴다(PIPELINE.md 규칙과 같음).
- 넣지 않은 곳: 새 boot·welcome(새로 만든 장면이고 MusicSpectrumDriver도 없음), welcomeL(도달하지 않음), poweroff(v0.4.3e에도 없음). v0.4.3e는 boot·welcome에도 MusicService가 있었다. 새 boot·welcome에 넣을지는 DoubDu 결정.
참고: 이 메모는 `type: "comment"` 블록이라 Claude의 처음 정적 검토에서 빠졌다. 검토할 때는 comment 블록도 읽어야 한다.
   - 새 welcome 인사: 빈 닉네임이면 Guest (503).
4. **결정 필요 (DoubDu)**
   - v0.4.7e를 기준 버전으로 공식 전환할지 (`STATUS.md` 첫 줄, `patches/pipeline.json` 기준 SHA). 지금은 v0.4.3e 파이프라인을 그대로 두고 v0.4.7e 파이프라인을 옆에 추가했다.
   - 사용되지 않는 `powerOn2`·`start` 스크립트: **그대로 둠** (2026-12-27 결정).
   - bootL·welcomeL 장면을 남길지 지울지 (지우면 `legacy_scenes`와 일부 별칭이 필요 없어짐. 원본 편집이라 DoubDu만).
5. **그 다음** — 런타임 결과로 KNOWN_ISSUES·RUNTIME_MATRIX를 v0.4.7e 기준으로 갱신하고, 새 패치는 v0.4.7e 실제 이름(`NATIVE_NAMES = True`)으로 쓴다.
