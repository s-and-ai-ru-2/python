# R36-T058: map the maintained files for `change`

Student: Ashmita Malik (2601010073) · Issue: s-and-ai-ru-2/python#33

## What goes into the PR

- **`tools/course_checks/r36-t058.py`**: a new path and configuration checker. It parses the `files` object of `.meta/config.json` and does not guess file names. Each declared path is resolved, and symlinks are followed. The checker reports a reason for every problem: `absolute-path`, `parent-traversal`, `outside-exercise` or `missing-file`. It also reports problems with the object itself: `missing-role`, `conflicting-roles`, `unknown-role` and `not-a-list-of-strings`. Exit status: 0 when the metadata is valid, 1 when there are problems, 2 when `config.json` can't be read.
- **`docs/maintenance/change.md`**: a file-role map covering all 9 files of the exercise. It marks which files are generated (`change_test.py`), which are synced by configlet (`instructions.md`, `introduction.md`, `tests.toml`) and which are hand-written. It explains how `bin/test_exercises.py` uses `config.json` to find `change_test.py` and `.meta/example.py`, and it gives the commands to reproduce the validation.
- **`exercises/practice/change/.meta/config.json` is not changed.** The checker found no mismatch: `change.py`, `change_test.py` and `.meta/example.py` all exist inside the exercise.

## The check

```bash
python3 work/R36-T058/check.py
```

The check needs `pytest`. On Python older than 3.11 it also needs `tomli`, because `bin/data.py` uses it. It:

1. Runs the reference in a temporary copy. All 13 cases pass, including `test_change_for_1_cent`, `test_single_coin_change` and `test_multiple_coin_change`.
2. Runs the untouched learner stub, which still fails all 13 cases.
3. Runs four negative controls, and the check must reject each one:
   - a mutant that uses `coin < change` instead of `<=` (9 cases fail);
   - a `-k` run that selects no tests (exit 5);
   - a synthetic zero-test result;
   - a synthetic non-zero exit.
4. Compares expected and actual output for all 13 inputs, including the three `ValueError` messages.
5. Runs the checker on the real metadata. It passes, and the files resolve to `change.py`, `change_test.py` and `.meta/example.py`.
6. Runs the checker on broken copies, each of which must fail with exactly the intended problems:

   | Fixture | What was broken (in a temporary copy) | Problems reported |
   | --- | --- | --- |
   | missing reference | `.meta/example.py` deleted | `example: missing-file` |
   | missing test | `change_test.py` deleted | `test: missing-file` |
   | outside the exercise | `files.solution = ["../elsewhere/change.py"]`, and that file does exist | `solution: parent-traversal`, `solution: outside-exercise` |
   | symlink escape (extra) | `files.editor = ["helper.py"]`, a symlink that points outside | `editor: outside-exercise` |

7. Runs the track's own runner, `python3 bin/test_exercises.py change` (13 passed).
8. Checks `docs/maintenance/change.md` against the real file tree.
9. Confirms the exercise folder is unchanged, by comparing a SHA-256 hash taken before and after the run.

The results go to `evidence.json`. Leave `work/R36-T058/` out of any later upstream PR.
