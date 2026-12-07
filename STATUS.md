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

2026-12-06 — Codex independently reproduced the frozen UT3 integration build (`579525a`) and its three pinned stage hashes. The separate [pointer candidate in PR #45](https://github.com/doubleduoYT/HigraOSe/pull/45) passed desktop and mobile-viewport Chromium pointer checks and the grouped EntryJS regressions. [PR #46](https://github.com/doubleduoYT/HigraOSe/pull/46) hardens the delivery verifier against duplicate UI picture destinations. Both await cross-review and the lead's decision. Physical input, audible sound, and official Entry Offline import/re-save remain open.

2026-12-07 — Codex added individual shell edge case selection for the frozen UT3 3 runtime check ([Issue #44](https://github.com/doubleduoYT/HigraOSe/issues/44)). Each selected case starts a fresh Chromium renderer and uses the existing assertions. The pinned UT3 3 pipeline output and optimized-Python delivery verification reproduced. Official Entry Offline and physical input checks remain with the UT3 user test.

The [shell runner draft PR #48](https://github.com/doubleduoYT/HigraOSe/pull/48) passed K8 through K11 in separate EntryJS 4.0.22 sessions, with zero Entry errors. K11 confirms the existing loss of the unfinished keyboard line in all five rounds, and the mobile command and subsequent keyboard commands completed.

2026-12-07 — Codex added the opt-in draft restoration patch for [Issue #44](https://github.com/doubleduoYT/HigraOSe/issues/44). The experiment is stacked on the separate shell runner and uses the frozen UT3 3 archive. The derived archive has SHA-256 `aa251adf179a0a99d40bd3831963bd88fb95d7f2b1f8f222eebddeb3d18bbaa6`. The default pipeline is unchanged. Physical mobile input and official Entry Offline are pending.

[Draft PR #49](https://github.com/doubleduoYT/HigraOSe/pull/49) passed local EntryJS K7, K9, K11 and K12 on the separate candidate. K11 preserved the original command in 5/5 simultaneous submissions, compared with 0/5 on the frozen control. K12 verified visible editing after a mobile command. K9 cleared an in-flight draft on three separate shell re-entries.
