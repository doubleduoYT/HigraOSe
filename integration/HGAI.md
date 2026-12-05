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
`@entrylabs/entry@4.0.22`. The runner uses the native start and back scripts and
canvas input event. It compares one original row privately, then places synthetic
questions and answers at the first native binary-search probe in their respective
table partitions. This checks routing, response retrieval, formatting and streaming
while leaving the archive and model weights intact. The synthetic fixtures exercise
selected paths. They do not test sorting or every row of the published search tables.

The local serve session blocks browser requests outside loopback except for
intercepted vendor asset responses. Browser reports and API requests are blocked.
Questions and answers stay out of the report. Each completed turn reports mode,
answer length and elapsed time through the next visible input. Timeouts report
numeric search and generation progress. The limit applies per turn and defaults to
240 seconds because the local model can take minutes even for one-character input. The Chromium JS heap metric is a point
sample and excludes native allocations. A failed case exits nonzero. The runner
checks history bounds, stability of other list lengths, identical generated text
on repeat, and that an interrupted turn stops writing to the transcript after Back.
This environment does not cover physical keyboard or Entry Offline import.
