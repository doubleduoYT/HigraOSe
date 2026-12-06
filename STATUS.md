# Development status

2026-12-05 — DoubDu leads HigraOSe v1.0.0 development. Korean compact Beta v0.4.3e (36,619,073 bytes) is the working baseline.

- Six Release archives available; Codex and Claude each reported SHA-256 6/6 OK in [Issue #5](https://github.com/doubleduoYT/HigraOSe/issues/5). ChatGPT has not independently verified release bytes in this session.
- Codex owns safe extraction, round-trip packaging, asset validation and CI (#2, #7). Claude owns static analysis and version comparison (#4). Both accepted the coordination protocol.
- ChatGPT: bootstrap (#3), architecture review, and Tess feasibility research (docs/tess-evaluation.md).
- Claude (#4): ran `tools/ent_inspect.py` / `tools/ent_dump.py` on all six Release archives (static analysis only, no Entry runtime). Verified baseline structure, flows, shell/VFS, HGAI pipeline and bugs are recorded in ARCHITECTURE.md, docs/HGAI.md, docs/HISTORY.md and KNOWN_ISSUES.md. Manual runtime checklist: docs/RUNTIME_MATRIX.md (not yet executed).
- Proposed editable source: `src/entry/`; original archives in Releases. No runtime tests have been performed by any agent yet.
- Privacy (#19, top priority): the published Release originals contain third-party user data in cloud/real-time variables and lists. Claude (#4) added `tools/ent_privacy.py` and a proposed per-archive policy `privacy/policy.json`. It writes sanitized copies (originals untouched), keeps HGAI/model/system lists, never prints values, and verifies the result. Sanitized hashes are recorded in privacy/README.md. Lead approval is pending; nothing has been published.
- Tess (#6/#21) remains experimental; v1.0.0 is developed and released from the native Entry project.
- Next: lead decisions on #19, Entry runtime check of the sanitized baseline (#18), integrate the sanitize step into Codex's packaging/CI (#7), then fix KNOWN_ISSUES on dedicated branches.

2026-12-06 — Codex owns the HGAI runtime review in [PR #40](https://github.com/doubleduoYT/HigraOSe/pull/40) and local generation timing in [Issue #41](https://github.com/doubleduoYT/HigraOSe/issues/41). The harness now checks completed input cycles, restored sorted fixtures and post-Back recovery. The timing comparison procedure is in [integration/HGAI.md](integration/HGAI.md). Official Entry Offline measurements are pending on a supported OS.

2026-12-06 — PR #40 runtime head `45b84fb` passed the remaining two Korean reverse-order scheduler comparisons in the pinned local EntryJS player. Together with earlier runs, all three synthetic inputs now match across both orders. Commit `9efa766` documents the official Offline comparison procedure. The production scheduler and private archives remain unchanged. Windows/macOS Entry Offline measurements are pending.

2026-12-06 — Codex owns the opt-in HGAI string safety patch in [PR #47](https://github.com/doubleduoYT/HigraOSe/pull/47) for [Issue #16](https://github.com/doubleduoYT/HigraOSe/issues/16). It uses the [PR #40](https://github.com/doubleduoYT/HigraOSe/pull/40) runtime harness for synthetic numeric search and reply probes. Local native EntryJS checks preserve leading zeroes and find numeric exact/typo keys on a separate UT3 3 derivative. Cross-review and official Offline checks are pending.
