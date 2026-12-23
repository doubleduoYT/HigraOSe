# Tests

Run: `python3 -m unittest discover -s tests`

- `test_ent_inspect.py`, `test_ent_dump.py`, `test_ent_privacy.py`, `test_ent_patch.py`: tests on hand-made **synthetic** `project.json` fixtures (not project data). They verify tool logic only.
- `test_patch_docs.py`: no fixtures at all — checks that `patches/README.md`, `patches/pipeline.json` and the patch modules agree (same set of patches, same stage, same issue number, same section order) and that every runtime id cited in the patch table exists in `docs/RUNTIME_MATRIX.md`. Add a patch without documenting it and this fails.
- `test_real_archives.py`: verifies checksums and known v0.4.3e baseline facts against the **real** Release archives, and that the proposed privacy policy produces the pinned sanitized hashes (values are never printed). Skipped unless `HIGRAOS_ARCHIVES` points to a directory containing the downloaded `.ent` files:
  `HIGRAOS_ARCHIVES=originals python3 -m unittest tests.test_real_archives`

Planned: path traversal and unsafe member rejection, round-trip packaging tests (Codex), manual Entry runtime checklist (`docs/RUNTIME_MATRIX.md`).

## Counting results

`unittest` includes skips in its `Ran N` line and reports a broken fixture as an *error*, not a *failure*. Report the four numbers separately so an environment problem is never read as a passing or a failing product check. On Windows (2026-12-23):

| run | passed | failed | errors | skipped |
|---:|---:|---:|---:|---:|
| 138 | 124 | 0 | 1 | 13 |

The 13 skips are `test_real_archives.py` without `HIGRAOS_ARCHIVES`.

## Environment limit, not a product defect

`test_ent_package.EntryPackageTests.test_pack_rejects_symlink_and_keeps_existing_output` errors on this Windows host with `OSError: [WinError 1314]`.

- **Where it breaks**: the fixture line `(self.tree / "temp/link").symlink_to(self.source)`, before any packaging code runs. Creating a symlink on Windows needs `SeCreateSymbolicLinkPrivilege`, which a normal user process does not have.
- **What it means for the product**: the behaviour under test — `ent_package.pack` refusing a tree that contains a symlink — is **unverified on Windows**, not passing. It should not be counted as either. The guard is present and statically confirmed (`tools/ent_package.py` takes `lstat()` and rejects anything that is not `S_ISREG`/`S_ISDIR` with `unsupported input file type`), and the second half of the test (`pack` must not overwrite an existing output) is independently reachable through the `os.path.lexists(destination)` check.
- **How to run it here**: enable Windows Developer Mode (Settings › System › For developers) or run the suite from an elevated shell. Linux and CI runners need no privilege.
- **If it ever fails after the fixture is created**, that is a real packaging defect and belongs in an issue, not in this note.
