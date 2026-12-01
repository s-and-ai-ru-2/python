# Maintenance Notes: `exercises/practice/camicia`

## Isolated Test Runner

`tools/course_checks/r36-t049.py` validates `exercises/practice/camicia` without modifying `exercises/practice/camicia/camicia.py`:

1. Reads `files.solution` (`camicia.py`), `files.test` (`camicia_test.py`), and `files.example` (`.meta/example.py`) from `exercises/practice/camicia/.meta/config.json`.
2. Hashes `exercises/practice/camicia/camicia.py` before execution and verifies the identical SHA-256 digest in a `finally` block afterward.
3. Copies `exercises/practice/camicia/` (including `.meta/` and `.docs/`) into a `TemporaryDirectory`, substitutes the candidate solution only inside the temporary directory, and runs `python3 -m pytest -q`.
4. Exits non-zero if `pytest` fails, `0` cases execute, any test fails/skips, or the temporary directory is not cleaned up.

## Command

Run the default isolated check against `.meta/example.py`:

```bash
python3 tools/course_checks/r36-t049.py
```

Optional flags:

- `--solution <path>` — test an alternative/candidate implementation in isolation instead of `.meta/example.py`.
- `-k <expr>` — pass a `pytest -k` filter expression (zero-test matches exit non-zero).
- `--json` — print structured execution counts, hashes, and child exit code as JSON.

## Tool Requirements

- Python matching track CI (`docs/TESTS.md`)
- `pytest` and `pytest-subtests`
- `configlet` (when syncing or linting exercise configs; see `bin/fetch-configlet`)
