# Architecture (initial working plan)

Current baseline: Korean compact HigraOS Beta v0.4.3e, 36,619,073 bytes. Codex and Claude reported successful Release checksum and gzip/tar validation in Issue #5. Internal schema and runtime behavior remain under investigation. The 359,689,257-byte alternate archive is not the selected baseline.

Proposed layout: `archives/` (checksum and release index), `src/entry/` (editable extracted source after format validation), `tools/` (safe import/export and validation), `tests/` (automated tests). Do not assume project schemas or resource mapping; inspect actual JSON and archive structure before implementation.

Preserve original archive bytes in Releases. Validate round-trip semantics and manual Entry import prior to promoting any repackaged project. Tess is an optional experimental representation; see [evaluation plan](docs/tess-evaluation.md). It must not replace the baseline before compatibility is demonstrated.
