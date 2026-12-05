# Architecture (initial working plan)

Current baseline: HigraOS Beta v0.4.3e, awaiting source import. Four historical `.ent` files were locally confirmed to be gzip-compressed tar archives containing `temp/project.json` and resources. Runtime behavior and the latest archive have not been verified.

Proposed layout: `archives/legacy/` (immutable historical exports), `archives/baseline/` (immutable current baseline), `src/entry/` (editable extracted source after format validation), `tools/` (safe import/export and validation), `tests/` (automated tests). Do not assume project schemas or resource mapping; inspect actual JSON and archive structure before implementation.

Preserve original bytes and filenames in archives. Validate round-trip semantics and manual Entry import prior to promoting any repackaged project.
