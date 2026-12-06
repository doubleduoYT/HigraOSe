# Shell key queue (430, #42 input loss)

## Root cause ✅ (EntryJS 4.0.22 source + runtime reproduction)

- Entry does not drop signals. `Code.raiseEvent` creates a new `Executor` for every cast, so
  "the handler was busy" is **not** the cause (the earlier estimate was wrong).
- Every key thread in `shell › keyb` sets the global `키보드 입력` and then casts `keyboard`
  with `message_cast_wait`. All key events that reach Entry before one engine tick run in that
  tick, in object/thread order: each one overwrites `키보드 입력` before any `keyboard` handler
  reads it, and every handler then reads the last value.
- Deterministic reproduction: typing `abcdefgh` with no delay gives `adddhhhh` (#43 candidate).
  The count is kept; earlier keys in a tick become the last key. With 15 ms between keys
  (less than one 60 fps frame) two keys share a tick only sometimes, so the loss is
  intermittent: that is the K1/K2/K3 delivery failures.

## Fix

`patches/430_shell_key_queue.py` (stage `input`, after `system`; stages 1–6 unchanged):

- Key threads append their value(s) to the list `셸 키 대기열` (at most 64; extra keys are
  counted in `셸 키 누락 수`) instead of setting the variable and waiting.
- One consumer thread per shell visit (started by the existing `start_kbd`) takes the first
  value, sets `키보드 입력`, casts `keyboard` and waits for the handler, then takes the next.
  Enter (10, 13) and Backspace (8, 127) keep their two values in order.
- The shell scene start and boot empty the queue. The handler, its guard
  (`셸 활성화` = 1 AND `타자기 모드` = 0) and `func_fcgm` are unchanged.
- Consequence: keys typed while a command prints are processed after it, in order
  (bounded FIFO). Keys typed while the guard is closed are still ignored, as before.

## Results (local EntryJS 4.0.22 + Chromium, same harness for both)

| Case | #43 candidate `2d6e3ca8…` | key queue `09129343…` |
|---|---|---|
| no-delay `abcdefgh` | `adddhhhh` / `hhhhhhhh` | `abcdefgh` |
| K4 no-delay 14 keys | differs | matches |
| K1 command delivered (banner printing) | 3/6 | 6/6 |
| K2 command delivered (after prompt) | 6/6 this run (3/5 earlier) | 6/6 (+1 full run) |
| K3 second command delivered while printing | 0/6 | 6/6 (+1 full run) |
| Edge normative / invariant | — | 27/27, 12/12 |

Harness change: K1 now waits for this visit's `셸 활성화` 0 → 1. Before, it could read the
value 1 left from the previous visit and type before the scene start reset it; the guard
then ignores the keys by design.

## Not verified 🧪

- Physical keyboards and mobile soft keyboards (Playwright events only).
  `page.keyboard.type()` does not hold Shift, so upper case and symbols need explicit
  `Shift` down/up in tests (checked: `A!b` correct on both candidates).
- Key repeat while holding a key for a long time (queue bound 64).
- Official Entry editor re-save (#18).
