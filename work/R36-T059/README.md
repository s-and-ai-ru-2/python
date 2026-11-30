# R36-T059: run `say` without altering its learner files

Student: Ashmita Malik (2601010073) · Issue: s-and-ai-ru-2/python#34

## What goes into the PR

- **`tools/course_checks/r36-t059.py`**: a new isolated runner for `exercises/practice/say`. Here is what it does:
  - It reads `solution`, `test` and `example` from `.meta/config.json`.
  - It copies the exercise, dotfiles included, into a fresh temporary directory and puts the chosen implementation at `say.py` in that copy only. The choice is `reference`, `stub` or a file path.
  - It runs `python3 -m pytest -q` there and reports the real number of cases, using pytest's JUnit XML report.
  - It hashes `say.py` and `say_test.py` before and after, and always removes the temporary directory, even when the tests fail or you press Ctrl-C.

  Exit statuses: 0 means passed, 1 failed, 2 interrupted, 3 learner files changed, 4 usage error, 5 no tests ran.
- **`docs/maintenance/say.md`**: the command, its variations, what the runner does, the exit statuses and the tool requirements.

## The check

```bash
python3 work/R36-T059/check.py
```

The check needs `pytest`. It:

1. Runs the reference in its own temporary copy. All 20 cases pass, including `test_zero`, `test_one` and `test_fourteen`. The 20 cases are the 19 from `tests.toml` plus 1 from `additional_tests.json`.
2. Runs the untouched learner stub, which still fails all 20 cases.
3. Runs four negative controls, and the check must reject each one:
   - a mutant that misspells `fourteen`;
   - a `-k` run that selects no tests (exit 5);
   - a synthetic zero-test result;
   - a synthetic non-zero exit.
4. Compares expected and actual output for all 20 inputs, including both `input out of range` errors.
5. Drives the isolated runner through five runs:

   | Run | Expected exit | Cases reported |
   | --- | --- | --- |
   | real reference | 0 | 20 executed, 20 passed |
   | learner stub | 1 | 20 executed, 0 passed |
   | deliberately failing reference (`'forteen'`) | 1 | 20 executed, 19 passed |
   | empty test selection (`-k no_such_case`) | 5 | 0 executed |
   | interrupted run (SIGINT while pytest is busy) | 2 | n/a |

   For every run, the check confirms that the temporary directory no longer exists. It also hashes `say.py` and `say_test.py` itself, independently of the runner, and confirms they are identical before and after, including the failing and interrupted runs.
6. Checks that `docs/maintenance/say.md` documents the command, all six exit statuses and the requirements.
7. Confirms the exercise folder is unchanged, by comparing a SHA-256 hash taken before and after the run.

The results go to `evidence.json`. Leave `work/R36-T059/` out of any later upstream PR.
