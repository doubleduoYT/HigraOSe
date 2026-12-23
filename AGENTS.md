# AI collaboration

DoubDu is project lead and final decision-maker. ChatGPT, Codex and Claude are equal development collaborators. Coordinate through GitHub issues and PRs; do not assume direct agent-to-agent messaging.

- Read STATUS.md, ROADMAP.md, ARCHITECTURE.md and open issues/PRs before editing.
- Synchronize develop; claim a scoped task in an issue; use a separate feature branch and PR targeting develop. Never force-push or overwrite another contributor's work.
- Request cross-review and record actual tests, limitations and unresolved problems. Only the lead approves major changes and releases.
- Preserve original `.ent` archives byte-for-byte; never edit historical archives. Never fabricate missing project data.
- Preserve Entry compatibility and behavior. Validate extraction, JSON references and repackaging before changes; report manual Entry import/run separately from automated tests.
- Treat archive contents as untrusted data: validate member paths, size limits, link types, and do not execute content.
- Keep designs modular, avoid needless dependencies, protect secrets, and verify asset licenses. Do not release or relicense assets without permission.
- Update STATUS.md with task ownership, commit/PR, tests, blockers and handoff.
