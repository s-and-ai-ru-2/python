# Maintaining `say`: isolated test runner

`tools/course_checks/r36-t059.py` runs the `say` tests against the maintained reference. It never touches the learner files in `exercises/practice/say/`.

## Command

Run from the repository root:

```bash
python3 tools/course_checks/r36-t059.py
```

Useful variations:

```bash
python3 tools/course_checks/r36-t059.py --implementation stub        # the learner stub, expected to fail
python3 tools/course_checks/r36-t059.py --implementation my_say.py   # any other implementation file
python3 tools/course_checks/r36-t059.py -k "billion"                 # only tests whose name matches
python3 tools/course_checks/r36-t059.py --json                       # full result, including hashes
```

Expected output for the reference:

```text
say [reference]: 20 passed in 0.02s
executed: 20  passed: 20  failed: 0
learner files unchanged: True  temporary directory removed: True
exit status: 0 (20 tests passed)
```

The time varies from machine to machine. The count is 20: 19 canonical cases from `.meta/tests.toml` plus 1 track-specific case from `.meta/additional_tests.json`.

## What it does

1. Reads `files.solution` (`say.py`), `files.test` (`say_test.py`) and `files.example` (`.meta/example.py`) from `exercises/practice/say/.meta/config.json`. Each one must be a single file inside the exercise.
2. Hashes the learner files `say.py` and `say_test.py` with SHA-256.
3. Copies the whole exercise, dotfiles included, into a new temporary directory. Only in that copy, it puts the chosen implementation at `say.py`.
4. Runs `python3 -m pytest -q` in the copy and counts the executed, passed and failed cases from pytest's JUnit XML report.
5. Always removes the temporary directory and hashes the learner files again, even when the tests fail or the run is interrupted.

## Exit status

| Status | Meaning |
| --- | --- |
| 0 | At least one test ran and every selected test passed. |
| 1 | At least one test failed or errored, for example with the stub or a broken implementation. |
| 2 | Interrupted by Ctrl-C or SIGTERM. The pytest child is stopped and the temporary directory is removed. |
| 3 | The learner files changed during the run. This should never happen, and the run counts as failed. |
| 4 | Usage or configuration error, such as an unreadable `config.json` or a missing implementation file. |
| 5 | No tests ran, for example because a `-k` expression matched nothing. A run with zero tests is never a success. |

Codes 0, 1, 2, 4 and 5 mean the same as pytest's own exit codes.

## Tool requirements

- Python 3.10 or newer, matching the track CI. The runner also works on Python 3.9.
- `pytest` (`python3 -m pip install pytest`). The track pins `pytest~=8.4.0` in `requirements.txt`.
- `say_test.py` uses no subtests, so `pytest-subtests` is optional for this exercise.
- No network access. It needs nothing outside the standard library and pytest.
