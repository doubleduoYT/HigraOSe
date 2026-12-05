# Development tools

- `ent_inspect.py` (Claude, PR #4): read-only analyzer. Reads `project.json` from a `.ent` in memory (no extraction) and reports scenes, objects, signal send/receive, scene transitions, variable/list read/write, function calls, duplicated scripts and archive member stats (hardlinks, symlinks, unsafe paths). `--strict` exits 2 on error findings; `--compare` prints a multi-version table. Reference slot rules are calibrated on all six Release archives. List values are never printed; cloud lists are reported by count only.
- `ent_dump.py` (Claude, PR #4): renders block scripts as indented pseudo-code with resolved names (`$var`, `@list`, `!signal`, `#scene`). Review aid and diff view, not a packaging input.
- `ent_privacy.py` (Claude, PR #4, Issue #19): `audit` / `sanitize` / `verify`. Builds a sanitized copy from a per-archive policy (`privacy/policy.json`) and leaves the original untouched. Never prints values or value hashes, and refuses undecided cloud/real-time variables. Deterministic output.
- `ent_patch.py` (Claude, Issue #8/#9/#10/#12/#13): `list` / `apply IN OUT`. Applies the block patches in `patches/` to a copy (never the input). Each patch checks block IDs, types and params first and stops without writing if the baseline differs. Untouched scripts stay byte-identical; new blocks are clones of existing blocks with deterministic new IDs. Writes a change report (block IDs and types only, no values).
- `upload-originals.sh` (ChatGPT, PR #3): uploads original archives to the Release.

Planned (Codex, #2/#7): safe extraction, schema-aware validation, round-trip repackaging, checksum verification.
