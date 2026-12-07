# Phase 3 independent edge cases (Claude)

`entryjs-edge.mjs` is an independent check of the Phase 3 candidate in the same pinned
local EntryJS player as `entryjs-system.mjs` / `entryjs-smoke.mjs`. It fires native scene,
click and signal events and synthetic modal answers. It is **not** evidence of pointer
geometry, audible sound, official Entry Offline import/re-save or real-device timing.

```sh
node integration/entryjs-edge.mjs /path/to/pinned-tess /path/to/playwright/index.mjs \
  /path/to/chromium /private/unpacked-candidate
# EDGE_ONLY=PMVBAK selects phone / messages / VFS / boot / music-app+scene-sweep / shell-keyboard groups.
# EDGE_K_LATE_ONLY=1 skips K1 (useful on candidates where K1 stops the engine).
# EDGE_DEBUG=1 prints page console errors and the reported runtime error.
```

The K group uses Playwright keyboard events sent to the page (real DOM key events, still not a
physical device or IME). It runs last because an Entry runtime error stops the whole engine; a
case that cannot run for that reason is a `FAIL` ("not run"), never a pass.

Each case is one of three kinds and the summary counts them separately:

- **normative**: required product behaviour (`PASS`/`FAIL`).
- **invariant**: must never break, e.g. aligned parallel columns, no list growth, no runtime error (`PASS`/`FAIL`).
- **info**: an observation printed as `INFO`; never counted as a pass.

Required waits throw on timeout and fail the case; nothing ignores a timed-out wait.
The process exits non-zero on any `FAIL`.

## Results (Claude-run, injected events)

| ID | Kind | What | #36 `647593a0…6977` | UT2 `a84cdd35…de03` |
| --- | --- | --- | --- | --- |
| P1 | normative | Back during a connected call: one row, music resumed, ring stopped | PASS | PASS |
| P2 | normative | Music paused by the user stays paused after a call | PASS | PASS |
| P3 | info | User resumes then pauses music during a call | music resumes | same |
| P4 | invariant | Two 종료 clicks + backdated timeout in one frame: one row | PASS | PASS |
| P5, P5b | normative | 종료 and Back in the same frame | **FAIL** (stuck `finishing`, music paused) | PASS |
| P5c | normative | 종료 then Back 17/50/120 ms later | PASS | PASS |
| P6 | invariant | Repeated incoming signal / dialing while ringing | PASS | PASS |
| P7 | normative | 종료 + Back + Back in one frame | **FAIL** | PASS |
| P8 | info | Forced stale `finishing`: Back blocks under 230; call scene start resets to idle | n/a | Back blocked |
| M1 | invariant | Five arrivals in separate frames | PASS | PASS |
| M1b | info | Five same-frame arrival signals | 5/5 stored | same |
| M2 | invariant | 105 arrivals while the lock is held: columns aligned | PASS (5 dropped silently) | same |
| M3 | normative | Arrivals while the compose modal is open | PASS | PASS |
| M3b | normative | Submit while the lock is held: compose keeps ownership and writes nothing until release (bounded 0.8 s), then exactly one row/ID | **FAIL** (lost) | PASS |
| M3d | normative | Tap 이전 while composing; lock asserted held at submit; exactly one row/ID | **FAIL** (lost) | PASS |
| M6 | normative | Compose waiting on a stuck lock is discarded by scene exit; compose works after re-entry | **FAIL** | PASS |
| M3c | info | Lock time of one 이전 scan over 100 rows | ~1.6–2.0 s | same |
| M4 | normative | Queued arrivals survive leaving/re-entering mesg | PASS | PASS |
| M5 | invariant | Delete + arrivals + 이전 in one frame keep columns aligned | PASS | PASS |
| V1 | normative | A file is never entered as a directory (`note`, `note/`, `note/.`, `note/..`) | PASS | PASS |
| V2, V3, V5 | invariant | No child under a file, no duplicate mkdir, invalid operands change nothing | PASS | PASS |
| V4 | info | `touch a b` creates `a b` | same | same |
| V6 | normative | write/append via `./`, absolute and `../` keep the row in place | PASS | PASS |
| B1 | invariant | Total list rows identical after 3 completed boots (boot → welcome) | PASS | PASS |
| B2 | normative | Fresh boot resets call/message histories | PASS | PASS |
| A1 | normative | Music app: startStop pause/play, next/prev keep playing | PASS | PASS |
| S1 | invariant | Every one of the 17 scenes starts without an Entry runtime error | PASS | PASS |
| K0 | info | Shell scene start: `셸 활성화` = 1 after ~0.1 s, banner and prompt finish ~1.5–1.8 s | – | same |
| K1 | normative | Command + Enter typed while the start banner prints: engine keeps running, prompt returns | – | **FAIL** (runtime error in `func_fcgm`, engine stopped; #42) |
| K2 | normative | Command typed after the prompt is created exactly once | – | not run after K1; PASS alone (`EDGE_K_LATE_ONLY=1`) |
| K3 | normative | Enter typed while a previous command's output prints: engine keeps running, prompt returns | – | **FAIL** alone (same error; #42) |
| R1 | invariant | No Entry runtime error during the whole run | PASS | PASS without K; **FAIL** with K (#42) |

Totals without K (`EDGE_ONLY=PMVBA`): UT2 candidate normative 17/17, invariant 11/11, info 5.
#36 candidate normative 11/17. With K: UT2 normative 17/20, invariant 10/11.

K1/K3 reproduce a pre-existing shell bug (#42): `func_fcgm` prints one character per frame
with the global index `셸 출력 i`, so a second concurrent call (the keyboard handler) resets it
and the first call's `char_at` reads past its string; Entry then stops the project. The same
failure was reproduced on User Test 1, and `func_fcgm` is byte-identical to the baseline. The fix
is a separate candidate (branch `claude/shell-print-lock`, [SHELL_LOCK.md](SHELL_LOCK.md)); UT1/UT2 stay frozen.

## Fixes in this candidate (additive; 220/320 unchanged)

- `230_phone_back_after_finish.py`: Back waits (`wait_until_true`) until `전화 상태 ≠ finishing`
  before its existing `end()`, so the single owner of `finish()` completes before the scene changes.
- `330_messages_submit_waits_for_lock.py`: after the answer is captured, compose waits for
  `문자 갱신 중 = ""` and then runs the existing generation guard and transaction.

Both waits are unbounded. P8 and M6 show the consequence: a lock or `finishing` that never
clears blocks that thread until the scene is left, and scene start resets both. Neither is
forcibly unlocked, so a partial write is never committed.

## Limits

- The harnesses now wait for a readiness condition instead of a fixed 1.5 s: `셸 활성화` = 1,
  the screen ends with the `$ ` prompt, and it is unchanged for 150 ms. Injected shell lines
  still only start after that; K1/K3 cover real key events that arrive earlier.
- Not covered: overflow notice for more than 100 pending arrivals (follow-up), music ownership
  when the user changes music during a call (P3, follow-up), arrivals raised outside `mesg`
  (Entry delivers signals only to the current scene), functional HGAI output, IME.

Post-User-Test-2 follow-up cases (P9a–d, M7) run only when the candidate contains 240/340; see [FOLLOWUP.md](FOLLOWUP.md).

## M7 intermittent failure — root cause (harness) ✅

- Symptom: in 2 of 5 full runs M7 counted 7 dropped arrivals instead of 5 (`문자 누락 수` 12, not 10).
- Instrumented M7 (per-arrival trace: lock value before raising, pending, dropped). Over four
  P+M runs the harness lock was never released between arrivals and the first drop was always
  arrival 101, but `pendingAtStart` was 2 in three of four runs: M7 started with two arrivals
  from the previous case still queued. Without M7's drain precondition they occupy two of the
  100 slots, so two more arrivals are dropped (12 = 5 + 7).
- Cause: M5 raised two arrivals and immediately waited for `문자 도착 대기 = 0`. A raised signal
  only creates executors; the handlers that increment the counter run on a later engine tick,
  so the wait passed at once and M5 ended before its arrivals were counted. M7r reproduces
  this deterministically: pending is 0 in the raising JavaScript task and 2 two ticks later.
- Fix (harness only, app unchanged): `ticks(n)` waits for real engine ticks
  (`createjs.Ticker.getTicks()`); M5 waits two ticks before its drain wait. After the fix
  `pendingAtStart` was 0 in all runs (three on the key-queue candidate, one on #43), and M7
  passes. M7 keeps its drain precondition.
- Rule for new cases: after raising signals, wait for ticks before using a counter as a barrier.

## U1 / U2 — message paging, taps and arrivals at the cap (#23, UI stage)

Synthetic rows only. U1 is the regression for Codex's pointer observation; U2 for the follow-up review
(an arrival at the 100-row cap deletes row 1 and shifts every row).

| Case | Checks |
|---|---|
| U1 | 60 rows: slots stay settled while idle (sampled every tick), follow 이전 within 6 ticks, and a bubble tapped in the first tick the update lock is free selects the row whose text it shows |
| U2a | 100 rows: select an older message, a message arrives, the selection stays on it and 삭제 removes it (not the newest) |
| U2b | 100 rows, not selecting: a bubble tapped in the first tick after the arrival is stored selects the row whose text it shows |

Fix (`350`, `360`): 이전/다음 stop at the nearest row; open/delete set 표시 행 once; the slot fill no longer
resets and settles in one tick; each bubble records the row it drew (`문자 받은/보낸 말풍선 k 행`) and a tap
selects it; drawn rows follow the trim; 표시 행 no longer jumps to the newest row while a message is
selected. U2 needs the drawn-row variables, so it is skipped on earlier candidates.

## G — public room (500, Issue #5; `09-room` only)

The room list is an Entry real-time list. Its server is not reachable locally, so G1–G8 replace the
list's `cloudVariable` get/append/delete with an in-memory store. They check the project's blocks,
**not** Entry's server, sync, login or latency. `EDGE_ROOM_NOSTUB=1` runs G0 instead (info): a post with
no server and no stub.

| Case | Checks |
|---|---|
| G0 (info) | no server: the post lands in the local list, no runtime error |
| G1 | the room opens on the warning; 취소 returns; nothing written |
| G2 | nickname 2–10 characters; "a", "/취소", 11 characters refused; agreement only after a valid nickname |
| G3 | one row `HH:MM 닉네임: 본문`; no `get_nickname` block in mesg |
| G4 | 7+ digits, `@`, `http`, `www` and over 40 characters refused with a reason; `0` and `/취소` cancel |
| G5 | a second post inside 3 seconds does not open the input |
| G6 | 51st row trims the oldest; 50 kept |
| G7 | lines follow new rows; ▲▲ shows full pages; ▼▼ returns to the newest |
| G8 | 목록 preview; scene re-entry starts on the list; agreement and nickname last the run |
