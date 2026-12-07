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
On a memory-limited Linux host, set `HGAI_SOFTWARE_CANVAS=1` to disable GPU
and accelerated 2D canvas in the test browser. Use the same renderer mode
for both candidates when comparing timings. This setting applies to the test
browser only.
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

1. On a supported Windows or macOS machine, verify the private archive against
   the full SHA-256 above before opening it in [Entry Offline](https://playentry.org/download/offline).
   Use `Get-FileHash -Algorithm SHA256 -LiteralPath '06-system.ent'` in
   PowerShell or `shasum -a 256 '06-system.ent'` in macOS Terminal.
   Substitute the local filename. Disconnect from the network before opening it
   and record the app version, OS, device and candidate SHA-256.
2. Check that the synthetic arithmetic input `317+29` returns 346. In a
   fresh HGAI session, try the same three short inputs as the EntryJS matrix
   (`§`, `뛟`, and `졸`) and the long input `zqxvjjqzx`. Repeat each
   three times and keep each timing rather than averaging them immediately.
   From submission, time the generation indicator, first visible text,
   observed cursor-free row, and next input. Record whether the response
   reached the `[HGAI/G]` branch. Report a timeout explicitly if the prompt
   does not reopen within 240 seconds.
3. On a separate long turn, click Back after the first text. Record the click
   to scene-exit time. Wait at least 2.5 seconds, re-enter HGAI, and check that
   the arithmetic control still answers. Record pass/fail and elapsed time.
4. Compare short-input runs to the **default** local EntryJS results. The
   accelerated figures describe the local diagnostic. If testing re-save
   and reopen, save under a different local name and keep the pinned input.
   Share only metadata, timings and pass/fail. Keep transcripts, screenshots
   and both archives private.

| Input label | Trial | Generation indicator | First text | Cursor-free row | Next input | Generated | Result |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| Short symbol, short OOV Korean, short in-vocabulary Korean, or long | 1–3 | ms | ms | ms | ms | yes / no | pass / fail / timeout |

## Experimental string safety patch (#16)

The stock player coerces numeric-looking operands in comparison and addition
blocks. This can take a sorted text key to the wrong partition, and adding
two digit fragments can corrupt the answer as it is displayed.

Build an independent candidate from a private sanitized input. The recorded
experiment used the frozen UT3 3 `08-ui.ent`
(`1841de4cdf712d9eb3d6a685e6c9950119e5168dd7ee807073700dc9c71dfd1f`).
The patch is selected explicitly outside the normal pipeline:

```sh
python tools/ent_patch.py --patch-dir patches/experimental/hgai apply \
  /private/08-ui.ent /private/hgai-strings.ent
python tools/ent_package.py unpack /private/hgai-strings.ent /private/unpacked-strings
HGAI_ONLY='numeric text' node integration/entryjs-hgai.mjs /path/to/pinned-tess \
  /path/to/playwright/index.mjs /path/to/chromium /private/unpacked-strings
```

The patch prefixes both operands in the four sorted lookup paths before
comparison. It uses the native string join block for streamed characters and
the two sides of a deletion variant. It does not rewrite search tables, weights,
arithmetic expressions, the model, or the scheduler. The numeric fixture
covers exact and typo routes, including deletion between digit groups. The
generated reply and official Offline must be verified separately.

The first run on the unpatched candidate missed synthetic numeric exact and
typo keys and corrupted the synthetic answer `42`. With the patch applied
to UT3 3, the numeric probes pass, including the leading zeroes of `007`.
The built experiment has SHA-256
`631a226f233d398b93e016f5446575c6e7453d9fac5e4c62d32f0cb7d20ef3be`.

The synthetic symbol fallback completed on both the frozen and patched
UT3 3 archives with `HGAI_SOFTWARE_CANVAS=1`. The stock runs returned to
the next prompt in 149.027 s and 151.939 s, respectively. In each archive
the complete stock answer matched the scoped-scheduler answer. The two
scoped answers also matched in a separate private comparison. The timings
cover one synthetic input and one stock run per archive.
