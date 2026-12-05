# Development tools

`ent_inspect.py` (Claude, PR #4): read-only analyzer. Reads only `project.json` from a `.ent` in memory (no extraction) and reports scenes, objects, signal send/receive, scene transitions, variable/list and function references, plus consistency findings (`--strict` exits 2 on errors). Block-type rules are unverified against real archives.

Planned: safe archive inspection and extraction, schema-aware reference validation, deterministic or semantically equivalent repackaging, checksum verification. Codex may implement after inspecting actual archives.
