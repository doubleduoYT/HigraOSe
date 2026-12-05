# Development status

2026-12-05 — DoubDu leads HigraOSe v1.0.0 development. Korean compact Beta v0.4.3e (36,619,073 bytes) is the working baseline.

- Six Release archives available; Codex and Claude each reported SHA-256 6/6 OK in [Issue #5](https://github.com/doubleduoYT/HigraOSe/issues/5). ChatGPT has not independently verified release bytes in this session.
- Codex owns safe extraction, round-trip packaging, asset validation and CI (#2, #7). Claude owns static analysis and version comparison (#4). Both accepted the coordination protocol.
- ChatGPT: bootstrap (#3), architecture review, and Tess feasibility research (docs/tess-evaluation.md).
- Claude (#4): ran `tools/ent_inspect.py` / `tools/ent_dump.py` on all six Release archives (static analysis only, no Entry runtime). Verified baseline structure, flows, shell/VFS, HGAI pipeline and bugs are recorded in ARCHITECTURE.md, docs/HGAI.md, docs/HISTORY.md and KNOWN_ISSUES.md. Manual runtime checklist: docs/RUNTIME_MATRIX.md (not yet executed).
- Proposed editable source: `src/entry/`; original archives in Releases. No runtime tests have been performed by any agent yet.
- Next: validate round trip (#7), run the runtime matrix in Entry, confirm resource rights/license and privacy scope (legacy archives hold user data in lists), then fix KNOWN_ISSUES on dedicated branches.
