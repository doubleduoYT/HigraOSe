# Shell print lock (#42) — separate candidate, not a test candidate yet

User Test 1 `fc96b183…3cfc`, User Test 2 `a84cdd35…de03` and the follow-up candidate
`f47390ab…ccb7` stay frozen. This branch adds one patch on top of the follow-up and builds a
**separate** candidate:

`06-system.ent` = `2d6e3ca86626681d302028cc873e97cb37790ccc6c2ade80c4308446386d8892`
(`01`–`05` identical to the follow-up build, `05-messages` `1f6abb0f…8639`; same baseline, policy
and ringtone).

## Bug (#42)

`func_fcgm` prints one character per frame using the **global** index `셸 출력 i` (and `셸 문자`).
The keyboard handler calls it too. When Enter arrives while an earlier call is still printing
(the start banner, or a command's output), the second call resets the index, the first call's
`char_at` reads past its own string, Entry 4.0.22 throws, and the whole project stops
(`Entry.engine.state = "stop"`). `func_fcgm` is byte-identical to the baseline, so this is in
the original.

## Fix: `420_shell_print_lock` (system stage)

| Where | Added |
| --- | --- |
| new variable | `셸 출력 잠금` = 0 |
| start of `func_fcgm` | `wait until 셸 출력 잠금 = 0`, `셸 출력 잠금 = 1` (same frame: Entry runs blocks until one yields) |
| end of `func_fcgm` | `셸 출력 잠금 = 0` after its existing final signal |
| `shell` object scene start | `셸 출력 잠금 = 0` first (a scene change stops a printing thread without releasing the lock) |

No existing block is removed or reordered. The patch refuses to apply if `func_fcgm` is called
outside the shell scene or its first/last blocks changed.

```sh
python3 tools/verify_usertest.py BASELINE.ent 06-system.ent --shell-lock \
  --expected-sha256 2d6e3ca86626681d302028cc873e97cb37790ccc6c2ade80c4308446386d8892
```

`--shell-lock` implies `--followup` and `--phase3`; it additionally allows the `shell` object and
function `fcgm` to change and requires `셸 출력 잠금` = 0. `--followup` alone rejects this candidate.

## Results (Claude-run, local EntryJS 4.0.22)

| Check | UT2 `a84cdd35…` | This candidate |
| --- | --- | --- |
| K1 Enter during the start banner (Playwright key events) | **FAIL**, engine stopped | PASS 8/8 |
| K2 command after the prompt | PASS alone | PASS 7/8 (the FAIL was the one run while the machine ran out of memory with three browsers in parallel; none in the sequential runs) |
| K3 Enter while a command's output prints | **FAIL**, engine stopped | PASS 8/8 |
| `entryjs-edge.mjs` all groups (injected events + K) | normative 17/20, invariant 10/11 | normative 25/25, invariant 11/11 |
| `entryjs-system.mjs` | pass ×3 | pass |
| `entryjs-smoke.mjs` | — | pass |
| Python suites (normal and `-O`) | — | 91 OK |

## Limits

- Keys are handled by one `keyboard` signal thread. A key that arrives while that thread is
  still busy (now including waiting for the lock) may be dropped: in K1/K3 the command typed
  during printing was sometimes not run (K1 created the directory in 2 of 8 runs; K3 never).
  The project keeps running and the prompt returns. This is an estimate of the mechanism, not
  traced inside Entry.
- Playwright key events are real DOM events in a pinned local player, not a physical keyboard,
  IME or official Entry Offline.

## Concurrency and scene-transition verification (review follow-up)

### Static call graph ✅ (candidate project, all objects and functions)

- Functions that reach `func_fcgm`, transitively: `4r2h` (prompt), `5o8w` (command), `fcgm`.
- Entry points that reach them: exactly four threads, all in the shell scene: the shell scene
  start, the `keyboard` handler, and the two mobile input handlers (`screen` and `bg1` click).
  No other scene and no other function calls them, so "only the shell scene prints" holds for
  transitive callers too.
- Re-entry: `fcgm` casts `shellRefr` before releasing the lock; its receiver does not reach
  `fcgm`. `5o8w` casts only music signals (MusicService does not reach `fcgm`).
- `5o8w` changes scene in 15 places (boot, powerOff, home, lock, welcome, music, call, mesg),
  never to `shell`. The only `start_scene(shell)` inside the shell scene is `opclAnim3`'s
  run-button thread; `Entry.engine.fireEvent` raises events on the current scene only and the
  project starts in `boot`, so it can run only when the editor starts the project on the shell
  scene, before any printer exists.
- Hence the scene-start reset never clears a live lock: every holder is a shell-scene thread,
  and entering the shell scene means the previous visit's threads were stopped by the scene
  change.

### Runtime ✅ (local EntryJS 4.0.22, harness probe on the lock's setValue)

| Case | #43 candidate | key queue candidate |
|---|---|---|
| K5 banner + no-delay keys + Enter (≥3 printers at once) | 4/4: 0 double acquires (16 acquires), engine run, lock 0 after; command lost (#42) | 4/4: 0 double acquires (14 acquires), command delivered |
| K6 leave while printing ×5, re-enter, run a command | 4/4: lock was 1 at every exit, 0 after re-entry, command delivered | 4/4: same |

Acquire is atomic in Entry because `wait_until_true` returns synchronously when the condition
holds and the executor runs `set 셸 출력 잠금 1` in the same step (verified: no double acquire).

### Mobile input as a third caller (K7, #44) ✅ local EntryJS 4.0.22

The harness swaps `Entry.Utils.getDeviceType` (Entry reads the device from the UA parser) for
`"mobile"`, drives the `screen` / `bg1` click handlers and answers the input box, then restores it.

| K7 step | without 440 (`08-ui` `404c2995…`) | with 440 |
|---|---|---|
| (a) screen + bg1 tapped in one tick while the banner prints | one box, command runs | same |
| (b) empty answer | box shown again, nothing runs (Entry sets `complete` only for a value) | same |
| (c) mobile command tapped and answered while a keyboard `help` holds the print lock | **echoed but not run** | both run |
| double acquires of the print lock | 0 | 0 |

Cause of (c): the print lock serialises prints, not commands. The mobile handler sets
`셸 입력줄`, waits for the print lock in its echo, and meanwhile the keyboard handler finishes
its own command and clears `셸 입력줄`; `셸 명령 실행` then parses an empty line. Its globals
(`셸 명령`, `셸 인수`, …) are also shared across prints. 440 adds `셸 명령 잠금`: the keyboard
handler waits for it before handling any key and holds it for Enter; the mobile handlers hold
it from the answer to the prompt and release the input-box gate last, so a second box cannot
overwrite `셸 모바일 대답`. Scene start and boot reset it. The overlap in (c) is made
deterministic by tapping in the same JavaScript task in which `셸 명령` becomes `help` while
the print lock is 1.

### 420 + 430 + 440 together (K8–K11) ✅ local EntryJS 4.0.22

Lock order is always command lock (440) → print lock (420): the keyboard handler and the mobile
handlers take the command lock first and print while holding it; the banner and every other
printer take only the print lock; nothing that holds the print lock waits for the command lock
or for a key. The key queue consumer (430) waits only for the keyboard handler, which holds
nothing while it waits for the command lock. So the wait-for graph has no cycle. The harness
also counts double acquires of both locks (setValue probe) and treats a missing prompt or a
lock still taken after 25 s as a deadlock.

| Case | Result |
|---|---|
| K8 keys typed while a mobile `help` holds the command lock | queued while held; history `help` then `mkdir …`; all locks free, queue empty, 0 dropped |
| K9 leave the shell while a mobile command holds the command lock (×3, at 60/260/460 ms) | both locks were 1 at exit, 0 after re-entry, gate free, queue empty; a keyboard and a mobile command both run afterwards |
| K10 four mobile commands in a row, with two extra taps during each | one box at a time (0 extra boxes); history in submission order |
| K11 keyboard Enter and mobile submit in the same JS task, five offsets | no deadlock; the mobile command and keys typed after Enter always run; a keyboard line typed *before* the tap is replaced by the mobile answer (0/5 kept, known limitation) |

Double acquires: 0 for both locks in all cases. Native key events are raised with
`Entry.engine.raiseKeyEvent` in the same JavaScript task as the input-box completion.

### Still open 🧪

- Real touch input, a hardware keyboard on a tablet and official Entry Offline.
- A mobile answer replaces a partly typed keyboard line (keys typed before the tap); the
  typed characters stay on screen. Mixed keyboard and touch input on one line is not merged.
- Busy feedback (typing while output prints shows nothing until the output ends) is a UX
  proposal, not done. With the key queue (430) such keys are kept and processed in order.
