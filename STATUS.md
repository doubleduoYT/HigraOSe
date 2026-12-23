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

2026-12-23 — Claude: branch stack reorganization. No project code changed.

- `develop` still holds only `README.md`. All 93 commits / 118 files of work sit on `claude/ut3-integration`, which had no pull request of its own, so every other branch stacked on top of the previous one (up to 9 levels: `#47 → #40 → #38 → #37 → #36 → #35 → #33 → #30 → #4 → develop`). The integration branch is now proposed to `develop` as **#51**.
- 12 open pull requests were already fully contained in `claude/ut3-integration` (`git rev-list --count origin/claude/ut3-integration..origin/<branch>` = 0) and were closed with that evidence: #3, #4, #26, #30, #33, #34, #35, #36, #37, #38, #39, #43. Branches were kept, so any of them can be reopened.
- #31 and #32 were closed as superseded: no files of their own, and their single commit (`patches/200_phone_state.py`, `patches/300_messages_state.py`) continued into `210`–`250` and `310`–`350`.
- #29 was `CONFLICTING` only because the branch was 91 files behind. `patches/015_mobile_shell_modal_guard.py` is byte-identical to the integration copy; the remaining delta is `tests/test_real_archives.py::test_modal_guard_wraps_both_answer_paths`, which Codex should rebase. Bases of #29, #31, #32 and #40 were moved off closed branches to `claude/ut3-integration`.
- Open pull requests: 24 → 14, maximum base depth 9 → 3.
- **Gap found: there is no CI at all** (`.github/` is empty on `claude/ut3-integration`). `tests/` currently has 132 cases that only run by hand. #7 carries `.github/workflows/entry-validation.yml`; splitting just that file out is the suggested next step before #51 lands. CI remains Codex's area (AGENTS.md).
- `patches/README.md` documented 7 of the 26 patch modules. **#52** completes the table by `pipeline.json` stage and links each row to its `docs/RUNTIME_MATRIX.md` id. It also adds `tests/test_patch_docs.py` (6 checks, no archives needed) so the same drift fails the suite instead of going unnoticed: patch set == `pipeline.json` == table, issue numbers and stage sections match, and every runtime id cited in the table exists in `docs/RUNTIME_MATRIX.md`. Suite is now 138 cases.
- Tests run locally on Windows: 131 of 132 pass, 13 skipped (archives absent). The one error is `test_pack_rejects_symlink_and_keeps_existing_output` failing on `WinError 1314` (no symlink privilege) — environment, not code.
- Still blocked on the lead, unchanged: #19 (privacy, critical), #18 (hardlink import, official Offline runtime), #15 (music clone strategy), #17 (call/mesg scope). No original or sanitized archive was downloaded or published during this reorganization.
