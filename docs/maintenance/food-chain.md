# Maintenance Map: `exercises/practice/food-chain`

## File Roles

All paths below are declared in `exercises/practice/food-chain/.meta/config.json` (under the `files` object) or reside inside `exercises/practice/food-chain/`:

| Role | Path | Maintained vs. Generated | Purpose |
| :--- | :--- | :--- | :--- |
| Learner stub | `exercises/practice/food-chain/food_chain.py` | Maintained | Unsolved starter signature (`recite(start_verse, end_verse)`); must stay unsolved in the repository. |
| Reference solution | `exercises/practice/food-chain/.meta/example.py` | Maintained | Reference implementation used in isolated test runs to verify the test suite. |
| Exercise test suite | `exercises/practice/food-chain/food_chain_test.py` | **Generated** | `unittest.TestCase` suite (`FoodChainTest`) generated from canonical problem specifications. |
| Exercise metadata | `exercises/practice/food-chain/.meta/config.json` | Maintained | Declares `files.solution`, `files.test`, and `files.example` relative to `exercises/practice/food-chain/`. |
| Test generator template | `exercises/practice/food-chain/.meta/template.j2` | Maintained | Jinja2 template consumed by `bin/generate_tests.py` to render `food_chain_test.py`. |
| Test inclusion manifest | `exercises/practice/food-chain/.meta/tests.toml` | **Synced (`configlet sync`)** | Maps canonical test UUIDs and descriptions; comments must use `comment` keys, not `#`. |
| Instructions | `exercises/practice/food-chain/.docs/instructions.md` | **Synced (`configlet generate`)** | Exercise prompt rendered from problem specifications. |

## How the Track Runner Resolves Test and Reference Files

1. `bin/data.py` (`ExerciseInfo.load_config` -> `ExerciseConfig.load`) parses `exercises/practice/food-chain/.meta/config.json` into `ExerciseFiles`. For practice exercises, `ExerciseFiles.__post_init__` maps `files.example` (`['.meta/example.py']`) onto `exemplar`.
2. `bin/test_exercises.py` (`check_assignment` -> `copy_exercise_files`) creates an isolated temporary directory (`workdir`) and copies `.meta/config.json` there.
3. `copy_solution_files` reads `files.solution` (`['food_chain.py']`) and `files.exemplar` (`['.meta/example.py']`), copying `exercises/practice/food-chain/.meta/example.py` into `workdir/food_chain.py` (never overwriting the working tree's learner stub).
4. `copy_test_files` reads `files.test` (`['food_chain_test.py']`) and copies `exercises/practice/food-chain/food_chain_test.py` into `workdir/food_chain_test.py` (stripping `@unittest.skip` decorators unless listed in `ALLOW_SKIP`).
5. `run_with_pytest` invokes `python -m pytest` inside `workdir`, where `food_chain_test.py` imports `recite` from the temporary `food_chain.py`.

*(If `.meta/config.json` is absent, `ExerciseInfo` falls back to `*_test.py` and `.meta/example.py` via `test_file` and `exemplar_file` in `bin/data.py`.)*

## Generated vs. Hand-Maintained Artifacts

- **Do not hand-edit `exercises/practice/food-chain/food_chain_test.py`:** Update `exercises/practice/food-chain/.meta/template.j2` or `exercises/practice/food-chain/.meta/tests.toml` and regenerate with `bin/generate_tests.py` / `configlet sync`.
- **Keep `exercises/practice/food-chain/food_chain.py` unsolved:** Only substitute `.meta/example.py` in a temporary directory during checks.

## Reproducible Validation

Validate that every path in `exercises/practice/food-chain/.meta/config.json` resolves strictly inside `exercises/practice/food-chain/` and exists on disk:

```bash
python3 tools/course_checks/r36-t048.py
```
