# Development tools

- `ent_inspect.py` (Claude, PR #4): read-only analyzer. Reads `project.json` from a `.ent` in memory (no extraction) and reports scenes, objects, signal send/receive, scene transitions, variable/list read/write, function calls, duplicated scripts and archive member stats (hardlinks, symlinks, unsafe paths). `--strict` exits 2 on error findings; `--compare` prints a multi-version table. Reference slot rules are calibrated on all six Release archives. List values are never printed; cloud lists are reported by count only.
- `ent_dump.py` (Claude, PR #4): renders block scripts as indented pseudo-code with resolved names (`$var`, `@list`, `!signal`, `#scene`). Review aid and diff view, not a packaging input.
- `upload-originals.sh` (ChatGPT, PR #3): uploads original archives to the Release.

Planned (Codex, #2/#7): safe extraction, schema-aware validation, round-trip repackaging, checksum verification.
