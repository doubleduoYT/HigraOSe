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
