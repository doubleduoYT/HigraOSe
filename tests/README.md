# Tests

Run: `python3 -m unittest discover -s tests`

- `test_ent_inspect.py`, `test_ent_dump.py`, `test_ent_privacy.py`, `test_ent_patch.py`: tests on hand-made **synthetic** `project.json` fixtures (not project data). They verify tool logic only.
- `test_real_archives.py`: verifies checksums and known v0.4.3e baseline facts against the **real** Release archives, and that the proposed privacy policy produces the pinned sanitized hashes (values are never printed). Skipped unless `HIGRAOS_ARCHIVES` points to a directory containing the downloaded `.ent` files:
  `HIGRAOS_ARCHIVES=originals python3 -m unittest tests.test_real_archives`
  Fetching those archives needs push access since 2026-12-23: the `entry-originals` release is a draft (#19, `archives/README.md`). Unauthenticated environments simply skip these cases.

Planned: path traversal and unsafe member rejection, round-trip packaging tests (Codex), manual Entry runtime checklist (`docs/RUNTIME_MATRIX.md`).
