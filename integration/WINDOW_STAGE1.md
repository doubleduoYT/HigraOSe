# Stage 1 window runtime checks

Run both desktop and mobile cases against the unpacked private stage 1 build
with the same pinned local EntryJS player used by the existing smoke suite.
The test enters lock through the harness and uses a real pointer to follow
the unlock route into desktop. It expects a disposable second window fixture
in the desktop build to exercise two-window ordering and keyboard focus.

```sh
HIGRA_WINDOW_STAGE1=1 HIGRA_TOUCH=0 \
  HIGRA_WINDOW_UNLOCK="$UNLOCK_OBJECT" HIGRA_WINDOW_SHELL_ICON="$SHELL_DOCK_OBJECT" \
  HIGRA_WINDOW_PROBE_ICON="$PROBE_DOCK_OBJECT" HIGRA_WINDOW_PROBE_APP="$PROBE_APP_INDEX" \
  node integration/entryjs-smoke.mjs TESS_DIR PLAYWRIGHT_ENTRY CHROMIUM EXTRACTED_TREE
```

Set `HIGRA_TOUCH=1` for the iPhone viewport case. It tests fullscreen
coordinates and scale, ignored touch dragging, and the mobile shell prompt.
The desktop case tests the title drag, movement of the visible shell parts,
stacking in both directions, keyboard routing and the native shell history.
Both modes check the minimized, reopened and closed state and check for
Entry runtime errors. The runner expects local synthetic commands only.

Record the input and generated candidate SHA-256 values, result and EntryJS
version in the stage 1 PR. Run the agreed UT3 regressions on the stage 1 build
and record official Offline checks separately.

Set `HIGRA_WINDOW_STAGE1_DIAGNOSTIC=1` for the initial PR #62 build. It runs
against home and permits a single-window desktop and hidden mobile window
controls. A diagnostic pass does not satisfy the stage 1 release gate.

The full gate also sends the native shell close and open signals in the same
turn. It checks that the shell restarts exactly once and waits for every shell
executor captured before close to finish. The single-window diagnostic mode
omits this check.

The mobile rapid-reopen case closes the shell with its native input prompt
pending. It checks that the old prompt disappears and that a fresh prompt
can execute a command after reopening.
