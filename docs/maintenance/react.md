# React exercise mutation check

This is a mutation test of the reference implementation, not a report that the reference is incorrect. The contract in `exercises/practice/react/.docs/instructions.md` says callbacks are called when a compute cell's value changes between stable states.

## Mutation

In `Cell.value`, the scratch-only mutant changes the counter update:

```diff
-        self.counter += 1
+        self.counter += 0
```

The mutant is applied only to a temporary copy of the configured reference implementation. The check verifies that the target line matches once before changing it.

## Existing test that rejects it

`test_callbacks_should_not_be_called_if_dependencies_change_but_output_value_doesn_t_change` fails. Its output is unchanged between stable states, so the expected callback list is empty. The mutant reports intermediate values while dependencies are still propagating.

## Minimal diagnostic scenario

Create an input with value `0`; compute `x + 1` and `x`; then watch their difference and set the input to `1`. The difference is `1` before and after the update, so the expected callback list is `[]` under the instructions. The mutation check records `[]` for the reference and `[2, 1]` for the mutant. This confirms the intermediate-callback explanation for this implementation and scenario.

Run `PATH="$HOME/Developer/venv-r36/bin:$PATH" python3 work/R36-T053/check.py` from the repository root. The script copies the exercise, including dotfiles, into a temporary directory, uses `.meta/config.json` to locate the test, learner solution and reference, and never writes the mutant to the repository. It asserts the exact test counts and failing test, and writes normalized, timing-free evidence to `work/R36-T053/evidence.json`.
