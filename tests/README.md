# Tests

Run: `python3 -m unittest discover -s tests`

- `test_ent_inspect.py`: 9 tests for `tools/ent_inspect.py` using a hand-made synthetic `project.json` (not project data).

Planned: path traversal and unsafe member rejection, JSON and resource reference validation, round-trip packaging tests, manual Entry import/run checklist. 
