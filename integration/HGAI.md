# HGAI native EntryJS checks

Use a private, sanitized archive extracted with `python tools/ent_package.py unpack`.
PR #38's reproduced input has SHA-256
`f47390ab666a960672d1beb8c85dfee7663043144d83fdd1167d9a43b8ddccb7`.

```sh
node integration/entryjs-hgai.mjs /path/to/pinned-tess /path/to/playwright/index.mjs \
  /path/to/chromium /private/unpacked-candidate
# Optional: HGAI_ONLY='unknown question' HGAI_TIMEOUT_MS=240000
```

The player checkout used here is `f38c1509e164c5cc836770297989983eaeb4aa90` with
`@entrylabs/entry@4.0.22`. The runner fires the native Start, canvas input and
Back events. A successful turn requires the old input to close, a complete
answer for the submitted question, and the next input to open.

One private stored row is checked in place. Midpoint fixtures cover Korean,
English and normalized lookup. A separate sorted synthetic fixture traverses
both sides of each binary search and checks global rows 4,800/4,801 and
9,600/9,601. Fixtures are restored in the browser after each case. The archive
and model weights are read-only. Back is tested after the generator advances,
then a known synthetic question checks that re-entry can answer again.

The local server blocks API and browser-report requests. External requests
are blocked except for intercepted vendor asset responses. Logs contain
counts, modes and measurements. Full-answer parity is checked on the row
captured when the next input is ready. The fallback benchmark starts when the input
is submitted and samples these events in the renderer:

| Metric | Event observed |
| --- | --- |
| `generationStartMs` | The search misses and the V7 loading row appears |
| `firstPieceMs` | The first nonempty text appears in the V7 row |
| `nonCursorObservedMs` | First sampled nonempty V7 row without the cursor |
| `inputReadyMs` | The next input opens |
| `scriptTicks`, `scriptMs` | HGAI2 object updates and the synchronous time spent in them |
| `searchTicks`, `searchScriptMs` | The same script measurements at the generation-start sample |

All timestamps are relative to submission. Animation-frame polling adds up
to one sample interval under steady rendering and can lag longer if rendering
stalls. Script time excludes work outside the HGAI2 object update and is not
whole-browser CPU time. Chromium JS heap excludes native allocations.
The 240-second default is per turn. Anything incomplete at the configured
limit fails the check. Run the profiling session on its own. A concurrent
Chromium run exhausted this Cloud session's memory during validation.

## Retrieval and arithmetic branches

Set `HGAI_ONLY='route '` to run the four branch checks without the longer
generation benchmark. These checks assert the entire response, the branch
mode and the source answer index where applicable. The exact-match priority
probe temporarily inserts the same expression that the next turn calculates
after the fixture is restored. The remaining arithmetic turns cover negative
and fractional results, Korean operator words and division by zero.
Canonical lookup, deletion-based typo lookup and RAG keyword lookup each use
a temporary synthetic key and answer. The original rows are restored after
each probe.

## Scheduler comparison experiment

Set `HGAI_COMPARE_SCHEDULERS=1` when running the same command. This runs
three synthetic misses twice each, using both scheduler orders. The symbol and
one Korean input are outside the V7 character vocabulary. The other Korean
input is in that vocabulary. It also checks native Back after accelerated generation has
advanced, then checks a normal lookup after re-entry. To run one pair, also set `HGAI_ONLY` to `scheduler comparison symbol`,
`scheduler comparison Korean unknown-token`, or
`scheduler comparison Korean vocabulary`.

The experiment enables EntryJS turbo only inside each accelerated HGAI2
compute callback and restores the original flag in `finally`. Both turns
must reach local generation and finish with nonempty, identical answers.
The comparison happens in the browser. Use `HGAI_ONLY='scheduler reverse-order'` with the experiment flag to
reverse every pair. Individual labels also work, such as
`scheduler reverse-order symbol`. Each pair checks non-dialog list lengths.
The Back case measures the observed scene-exit latency and counts HGAI2 and
other object updates off-scene. The callback probe checks the turbo flag
at observed boundaries. It cannot observe asynchronous work outside the callback.
The report includes the schedule and phase timings. The experiment does not change the project archive,
player installation or normal suite.

## Official Entry Offline comparison

1. On a supported Windows or macOS machine, open a private copy of the same
   checksum in [Entry Offline](https://playentry.org/download/offline) while
   disconnected. Record the app version, OS and device.
2. Try short `§` and long `zqxvjjqzx` synthetic inputs from a fresh HGAI
   session. Repeat each three times. From input submission, record elapsed
   time when the generation indicator appears, the first text appears, the
   cursor disappears and the input reopens.
3. Repeat a long input and use Back after the first text. Confirm that the
   screen exits promptly and that re-entry accepts a new question. Record
   timings and pass/fail without recording the transcript or the archive.
