# Diamond File Roles and Maintenance

This document maps the maintained files and artifacts for the `diamond` exercise (`exercises/practice/diamond`) and explains how Exercism test runners and course tools locate and execute them.

## File Role Map

| File Path | Role | Origin / Maintenance Type |
|---|---|---|
| `exercises/practice/diamond/diamond.py` | Learner starter file / solution stub | Maintained in repo; defines `rows(letter)` with `pass` |
| `exercises/practice/diamond/diamond_test.py` | Test suite | Auto-generated via `bin/generate_tests.py` from canonical data and `template.j2` |
| `exercises/practice/diamond/.meta/example.py` | Reference solution | Maintained by track maintainers; passes all enabled tests |
| `exercises/practice/diamond/.meta/config.json` | Exercise metadata | Maintained by hand; specifies authors, blurbs, and file roles |
| `exercises/practice/diamond/.meta/template.j2` | Jinja2 test template | Maintained by hand; renders canonical test cases into Python unittest methods |
| `exercises/practice/diamond/.meta/tests.toml` | Test case inclusion metadata | Maintained by hand; tracks canonical problem-specifications UUIDs |
| `exercises/practice/diamond/.docs/instructions.md` | Exercise instructions | Synchronized from canonical problem-specifications |

### Generated Artifacts vs Hand-Maintained Files
- **Generated:** `diamond_test.py` is regenerated using `bin/generate_tests.py diamond`. It should not be hand-edited directly; canonical test adjustments should be made via `.meta/tests.toml` or `.meta/template.j2`.
- **Maintained:** `diamond.py` (starter stub), `.meta/example.py` (reference solution), `.meta/config.json` (metadata mapping), `.meta/tests.toml` (inclusion flags), and `.meta/template.j2` (test structure).

## How the Runner Finds Files

Exercism runners, automated checkers, and track CI inspect `exercises/practice/diamond/.meta/config.json`:
1. The `files` mapping defines:
   - `"solution"`: `["diamond.py"]`
   - `"test"`: `["diamond_test.py"]`
   - `"example"`: `[".meta/example.py"]`
2. All declared file paths are relative to `exercises/practice/diamond/`.
3. To verify track exercises without corrupting the unsolved starter code, the test runner creates an isolated temporary directory, mirrors the exercise tree, copies `.meta/example.py` onto `diamond.py`, and invokes `python3 -m pytest -q diamond_test.py`.

## Reproducible Validation Commands

To validate that all paths in `.meta/config.json` resolve correctly inside the exercise directory and that no parent traversals exist:
```bash
python3 tools/course_checks/r36-t038.py
```

To run the full suite check with deliberate failure fixtures:
```bash
python3 work/R36-T038/check.py
```
