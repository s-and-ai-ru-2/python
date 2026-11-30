# R36-T060: the subtle contract cases in `rail-fence-cipher`

Student: Ashmita Malik (2601010073) · Issue: s-and-ai-ru-2/python#35

## What goes into the PR

**`exercises/practice/rail-fence-cipher/.docs/hints.md`** (new). It contains:

- **A decision table for the three selected encode cases.** For each one it gives the exact input, the stroke length `2 × (rails − 1)`, where the message ends, the contents of each rail and the expected output.
- **A position-by-position table for `test_encode_with_ending_in_the_middle`.** `EXERCISES` with 4 rails stops on rail 2, partway down the second stroke, so rail 3 holds only `R`.
- **A table of what the specification actually requires.** Every character goes to exactly one rail, characters keep their order within a rail, rails are read from top to bottom, and nothing is padded.
- **The Python representation.** The functions take a `str` and an `int` and return a new `str`. The hint also shows the `(rail, position)` labelling that the reference sorts on (`fence_pattern`, `.meta/example.py` line 4).
- **An explicit list of unspecified inputs**: fewer than two rails, an empty message, spaces and punctuation, and error handling. The hint says no particular behaviour is required for them, and it adds no exception, coercion or ordering rule.

The generated instructions and tests are not changed.

## The check

```bash
python3 work/R36-T060/check.py
```

The check needs `pytest`. It:

1. Runs the reference in a temporary copy. All 6 cases pass, including the three named encode cases.
2. Runs the untouched learner stub, which still fails all 6 cases.
3. Runs four negative controls, and the check must reject each one:
   - a mutant that skips sorting by rail;
   - a `-k` run that selects no tests (exit 5);
   - a synthetic zero-test result;
   - a synthetic non-zero exit.
4. Reproduces all 6 test inputs against the reference.
5. Parses the decision table in `hints.md`. It checks every cell against the exact test input and expected output, the reference's output, and an independent zig-zag computation in `check.py`: stroke length, full strokes and remainder, the last rail, and the rail contents. It checks the position table the same way.
6. Fails if the hint contains words that would impose a rule, such as `raise`, `ValueError`, `.upper(` or `strip(`. It also checks that the unspecified inputs are named.
7. Records how the reference behaves on unspecified inputs, for information only. It asserts nothing about them.

The results go to `evidence.json`.

## Observation (not changed)

With `rails` of 0 or less, the reference returns an empty string, so the message is lost without any error. With 1 rail it returns the message unchanged. The exercise doesn't specify either case, so the hint doesn't promise anything about them. These cases could be added to problem-specifications as a future improvement.

Leave `work/R36-T060/` out of any later upstream PR.
