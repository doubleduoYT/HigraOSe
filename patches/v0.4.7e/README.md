# patches/v0.4.7e — HigraOS Beta v0.4.7e 수정과 파이프라인

이 폴더의 `pipeline.json`은 v0.4.7e 수정(fixes 단계) 뒤에 v0.4.3e 패치(`patches/*.py`)를 같은 순서로 적용한다. `baseline.json`이 예전 장면(bootL·welcomeL)과 바뀐 오브젝트 이름을 알려 준다. 전체 설명과 결과 해시: [docs/V047_MIGRATION.md](../../docs/V047_MIGRATION.md).

```sh
python3 tools/ent_patch.py --patch-dir patches/v0.4.7e pipeline /private/v047-public.ent /private/v047-cand --ringtone /private/HG-Incoming-Call.mp3
```

아래는 수정 패치만 적용하는 방법이다.

입력: `privacy/policy.json`의 v0.4.7e 항목(원본 sha256 `3f555a68…78f5`)으로 만든 정리본 (sha256 `8a2b8d93…f314`).

```sh
umask 077
python3 tools/ent_sanitize.py ORIGINAL.ent privacy/policy.json /private/v047-data-only.ent
python3 tools/ent_privacy.py verify --policy privacy/policy.json ORIGINAL.ent /private/v047-data-only.ent
python3 tools/ent_patch.py --patch-dir patches/v0.4.7e apply --baseline patches/v0.4.7e/baseline.json /private/v047-data-only.ent /private/v047-fix1.ent --report /private/r.json
```

501–503만 적용한 결과 sha256 `ebea25f05b3f33591afca2ed390ac29a9316a5f93fbc472735052d9c60859642` (504 추가 전). 504까지는 파이프라인의 `01-fixes.ent`. `ent_inspect --strict`, `ent_package validate` 통과. 바뀐 스크립트는 아래 3개 오브젝트뿐이고 나머지 project.json은 같다.

v0.4.7e는 boot/bootL, welcome/welcomeL 오브젝트를 장면 복사로 만들어 블록 ID가 겹친다. 그래서 이 패치들은 `ctx.find_in(오브젝트, ID)`로 오브젝트 안에서만 찾고, `check_integrity`는 입력에 원래 있던 중복만 허용한다.

| 파일 | 내용 | 확인 |
|---|---|---|
| `501_boot_logo_spin_ends.py` | boot › logo1 `회전 ≤ 0 까지` 반복이 `mod 360` 때문에 끝나지 않음(≈6.8e-13에서 멈춤) → 기준 0.5, 끝나면 0도로 맞춤. 약 145프레임 | 정적 + Node로 같은 식 계산 |
| `502_boot_entrybot_bad_repeat.py` | boot › (1)엔트리봇1 반복 횟수가 `9orn`(powerOn2 신호 ID) → NaN이면 무한 반복. 해당 반복 블록 삭제(숨겨진 오브젝트의 모양 바꾸기) | 정적 + entryjs `repeat_basic` 소스 |
| `504_shell_scene_targets.py` | 셸 `lock`·`logout`·`reboot`·`restart`·`shutdown -r`이 예전 welcomeL·bootL로 감 → 새 welcome·boot | 정적 |
| `505_restore_music_service.py` | 임시로 뺀 MusicService를 15개 장면(13개 + 새 boot·welcome)에 다시 넣음 (bootL 복제, v0.4.3e와 같은 스크립트) | 정적 + ent_clone_diff |
| `503_welcome_guest_greeting.py` | 새 welcome 인사가 `닉네임 == " "`만 Guest 처리 → 002와 같이 `공백 제거 닉네임 == ""` (#19) | 정적 |

모두 엔트리 실행 확인 전(🧪).

## 고치지 않고 남긴 것 (결정 필요)

- `powerOn2` 신호를 보내는 블록이 없어 logo1의 `powerOn2` 스크립트가 실행되지 않음. 장면 전환은 ldBar1이 하므로 지금 부팅은 동작한다. **2026-12-27 결정: 그대로 둠(나중에 쓸 수 있음).**
- 새 welcome의 fade2가 기다리는 `start` 신호는 welcomeL에서만 보냄 → 실행되지 않음. **2026-12-27 결정: 그대로 둠.**
- `welcomeunl` 변수를 바꾸는 블록 없음.
- `MusicService`가 music·bootL 외 장면에서 빠짐 → 음악 앱 밖에서 재생 위치·자동 다음 곡이 갱신되지 않음. **DoubDu 메모(boot › HGLogo): 내보내기 용량을 줄이려고 임시로 제거.** → 505가 파이프라인 결과에만 다시 넣음 (새 boot·welcome 포함).
- 엔트리봇이 부팅마다 리스트 `1`에 300개를 추가함 → 파이프라인의 기존 `boot-scratch` 패치가 이 추가 블록을 지운다.
