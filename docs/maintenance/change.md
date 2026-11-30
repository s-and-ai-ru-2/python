# Maintaining `change`

This page maps every file in `exercises/practice/change/` to its job, says which files are generated or synced and which are hand-written, and gives commands to check that the exercise metadata still adds up.

## File-role map

| File | Role | How it is maintained |
| --- | --- | --- |
| `exercises/practice/change/change.py` | **Learner stub.** Students start from it, and it must stay unsolved: `find_fewest_coins(coins, target)` with only `pass`. Declared as `files.solution`. | **Hand-written.** Change it only when the function signature changes. |
| `exercises/practice/change/change_test.py` | **Test suite** that the runner executes. Declared as `files.test`. | **Generated** by `bin/generate_tests.py` from the problem-specifications `canonical-data.json`, filtered by `.meta/tests.toml` and rendered with `.meta/template.j2`. Do not edit it by hand. CI regenerates it with `bin/generate_tests.py --check` and fails if it differs. |
| `exercises/practice/change/.meta/example.py` | **Reference solution.** It proves the tests can pass and is never shown to students as a starting point. Declared as `files.example`. | **Hand-written.** |
| `exercises/practice/change/.meta/config.json` | **Metadata**: authors, contributors, blurb, source, and the `files` object that tells tools which file plays which role. | **Hand-written**, except `blurb`, `source` and `source_url`, which `configlet sync --metadata` can update. |
| `exercises/practice/change/.meta/tests.toml` | **Which canonical cases are enabled.** Each UUID is a case from problem-specifications. An `include = false` key turns that case off. | **Synced** by `configlet sync --tests`. Only the `include` choices are made by hand. |
| `exercises/practice/change/.meta/template.j2` | **Jinja template** for `change_test.py`. It turns error cases into `assertRaises(ValueError)` plus a message check. | **Hand-written.** Edit this, not the generated test file. |
| `exercises/practice/change/.docs/instructions.md` | **Problem statement** shown to students. | **Synced** from problem-specifications by `configlet sync --docs`. Do not edit here. |
| `exercises/practice/change/.docs/introduction.md` | **Story introduction** shown before the instructions. | **Synced** from problem-specifications by `configlet sync --docs`. Do not edit here. |
| `exercises/practice/change/.docs/instructions.append.md` | **Python-specific addition**: the `ValueError` messages the tests expect. | **Hand-written** by the Python track. |

The exercise has no `editor`, `invalidator` or `.meta/additional_tests.json` files.

## How the runner finds the test and the reference

`bin/test_exercises.py`, which CI runs as `./bin/test_exercises.py`, does not guess file names when `.meta/config.json` exists:

1. `Config.load()` reads the track's root `config.json` and finds the exercise directory `exercises/practice/change`.
2. `copy_exercise_files()` copies `.meta/config.json` into a temporary directory. It then loads the `files` object through `ExerciseConfig` in `bin/data.py`. For practice exercises, `files.example` (`[".meta/example.py"]`) is stored as the "exemplar".
3. `copy_solution_files()` pairs each `files.solution` entry with each `files.example` entry. It copies the **content of `.meta/example.py`** to the **solution filename `change.py`** inside the temporary directory. The learner stub is not copied.
4. `copy_test_files()` copies each `files.test` entry, here `change_test.py`, into the same temporary directory.
5. `python -m pytest` runs in that temporary directory. `change_test.py` does `from change import find_fewest_coins`, so it imports the reference.

Only when `.meta/config.json` is missing does the runner fall back to globbing: `*_test.py` for the test, `.meta/example.py` for the reference, and the first other `*.py` file for the stub. That is why these three paths in `files` must be correct and must resolve inside the exercise.

## Validation commands

Run these from the repository root:

```bash
# 1. The files object: every declared path exists and stays inside the exercise.
python3 tools/course_checks/r36-t058.py exercises/practice/change

# 2. The reference passes the tests, run the same way CI runs them (needs pytest).
python3 bin/test_exercises.py change
```

Expected output of the first command:

```text
ok   solution  change.py -> change.py
ok   test      change_test.py -> change_test.py
ok   example   .meta/example.py -> .meta/example.py
config.json files: OK
```

The checker exits with 1 and names the reason for each problem. The reasons are `missing-file`, `parent-traversal`, `outside-exercise`, `absolute-path`, `missing-role`, `conflicting-roles`, `unknown-role` and `not-a-list-of-strings`. It exits with 2 when `config.json` cannot be read.

To check that the generated test file is still in sync, install `requirements-generator.txt` and clone problem-specifications. Then run:

```bash
bin/generate_tests.py -p path/to/problem-specifications --check change
```
