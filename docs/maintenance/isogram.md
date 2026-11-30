# Isogram Test Runner and Maintenance

This document details the isolated test execution mechanism for the `isogram` exercise (`exercises/practice/isogram`) and provides instructions for running maintenance checks without modifying learner starter files.

## Overview & Isolation Model

In the Exercism repository, learner starter files (e.g. `isogram.py`) must remain in an unsolved state with their original stubs (`def is_isogram(phrase): pass`). To run the test suite against the maintainer reference implementation without risking accidental modification or git diffs on learner-facing files:

1. The runner inspects `exercises/practice/isogram/.meta/config.json` to resolve paths for the solution stub, test suite, and example implementation.
2. It records the SHA-256 hash of `isogram.py` before test execution.
3. It spawns an isolated scratch directory using `tempfile.TemporaryDirectory`.
4. The exercise contents (including dotfiles) are mirrored to the temporary directory.
5. `.meta/example.py` is copied onto the scratch copy of `isogram.py`.
6. `pytest -q isogram_test.py` is executed inside the scratch directory.
7. Upon completion (or failure), the temporary directory is removed, and the SHA-256 hash of `isogram.py` is re-verified to confirm zero file modifications.

## Prerequisites & Tool Requirements

- **Python:** 3.10 to 3.13+ (tested with Python 3.14 / track CI standard)
- **pytest:** standard `pytest` runner (`python3 -m pytest`)
- **pytest-subtests:** installed for parameterized test reporting

## Running the Isolated Runner

To execute the test suite against the reference solution in an isolated scratch environment:

```bash
python3 tools/course_checks/r36-t039.py
```

### Passing Custom Pytest Arguments
You can pass additional pytest flags directly:
```bash
python3 tools/course_checks/r36-t039.py -k test_empty_string
```

### Full Maintenance Check
To run the full suite check that tests the runner across valid, deliberately failing, and empty test scenarios while validating learner hash preservation:

```bash
python3 work/R36-T039/check.py
```
