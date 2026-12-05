# Phase 3 independent edge cases (Claude)

`entryjs-edge.mjs` is an independent check of the Phase 3 candidate in the same pinned
local EntryJS player as `entryjs-system.mjs` / `entryjs-smoke.mjs`. It fires native scene,
click and signal events and synthetic modal answers. It is **not** evidence of pointer
geometry, audible sound, official Entry Offline import/re-save or real-device timing.

```sh
node integration/entryjs-edge.mjs /path/to/pinned-tess /path/to/playwright/index.mjs \
  /path/to/chromium /private/unpacked-candidate
# EDGE_ONLY=PMVB selects phone / messages / VFS / boot groups.
```

Each case prints `PASS`/`FAIL` with the measured values; the process exits non-zero on any
`FAIL`. Cases marked *informational* always pass and only report behaviour.

| ID | What | e27d452 + #36 (`647593a0…6977`) | with 230/330 (`a84cdd35…de03`) |
| --- | --- | --- | --- |
| P1 | Back during a connected call: one row, music resumed, ring stopped | PASS | PASS |
| P2 | Music paused by the user stays paused after a call | PASS | PASS |
| P3 | User resumes then pauses music during a call (informational) | music resumes | same |
| P4 | Two 종료 clicks + backdated timeout in one frame: one row | PASS | PASS |
| P5/P5b | 종료 and Back in the same frame | **FAIL**: state stuck `finishing`, music stays paused | PASS |
| P5c | 종료 then Back 17/50/120 ms later | PASS | PASS |
| P6 | Repeated incoming signal / dialing while ringing | PASS | PASS |
| M1 | Five arrivals in separate frames | PASS | PASS |
| M2 | 105 arrivals while the lock is held | PASS: 100 kept, 5 dropped silently | same |
| M3 | Arrivals while the compose modal is open | PASS | PASS |
| M3b/M3d | Submit while a scan holds `문자 갱신 중` (e.g. tap 이전 while composing) | **FAIL**: message lost, no feedback | PASS |
| M3c | Lock time of one 이전 scan over 100 rows (informational) | ~1.6–2.0 s | same |
| M4 | Queued arrivals survive leaving/re-entering mesg | PASS | PASS |
| M5 | Delete + arrivals + 이전 in one frame keep columns aligned | PASS | PASS |
| V1–V6 | File not entered as dir, no child under file, repeated mkdir, spaces, invalid operands, in-place write/append via `./`, absolute, `../` | PASS | PASS |
| B1 | Total list rows identical after 3 completed boots (boot → welcome) | PASS | PASS |
| B2 | Fresh boot resets call/message histories | PASS | PASS |
| R1 | No Entry runtime errors | PASS | PASS |

Fixes (additive patches, no change to 220/320):

- `230_phone_back_after_finish.py`: Back waits (`wait_until_true`) until `전화 상태 ≠ finishing`
  before its existing `end()`, so the single owner of `finish()` completes before the scene changes.
- `330_messages_submit_waits_for_lock.py`: after the answer is captured, compose waits for
  `문자 갱신 중 = ""` and then runs the existing generation guard and transaction.

Harness note: injecting a shell line before the shell scene's own start threads finish can
resolve against stale shared state. `entryjs-system.mjs` failed 3/6 runs that way (on both
candidates); with a 1.5 s settle after `셸 활성화` it passed 6/6. A real user cannot submit
that fast in normal use, but the race is not proven impossible on devices.

Not covered here: overflow policy for more than 100 pending arrivals (currently dropped
silently), arrivals raised outside `mesg` (Entry delivers signals only to the current scene),
and music ownership when the user changes music during a call (P3).
