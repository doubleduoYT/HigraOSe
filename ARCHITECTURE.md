# Architecture (initial working plan)

Current baseline: HigraOS Beta v0.4.3e, awaiting source import. Four historical `.ent` files were locally confirmed to be gzip-compressed tar archives containing `temp/project.json` and resources. The latest archive is recovered and its gzip header and SHA-256 verified; internal schema and runtime behavior remain unverified.

Proposed layout: `archives/` (checksums and release asset index for immutable historical and baseline exports), `src/entry/` (editable extracted source after format validation), `tools/` (safe import/export and validation), `tests/` (automated tests). Do not assume project schemas or resource mapping; inspect actual JSON and archive structure before implementation.

Preserve original bytes and record original filenames in the manifest; upload binary originals via Release assets (the latest is larger than 100 MiB). Validate round-trip semantics and manual Entry import prior to promoting any repackaged project.
