# R36-T057: Python-specific guidance for `run-length-encoding`

Student: Ashmita Malik (2601010073) · Issue: s-and-ai-ru-2/python#32

## Which construct, and why

The reference's `decode` is one line:

```python
sub(r'(\d+)(\D)', lambda main: main.group(2) * int(main.group(1)), string)
```

The task asked to look at three topics for `decode` and pick the one it actually depends on:

| Topic | What `decode` does | Chosen? |
| --- | --- | --- |
| Iteration | `re.sub` walks the string from left to right, one non-overlapping match at a time, and calls the lambda once per match. Text between matches is copied unchanged. | **Yes.** This is what turns `12WB` into twelve `W`s and keeps the `B`. |
| Mutation versus copying | Nothing is mutated. `str` is immutable, and `re.sub` returns a new string. | Mentioned in one line only, because there is no pitfall here for this exercise. |
| Exception contract | `decode` neither raises nor catches. Input outside the pattern, such as a trailing digit, is just copied. | No. The exercise does not specify any errors. |

`check.py` confirms these facts from the reference's syntax tree (AST). If the reference changes, the check fails and the hint needs another look.

## The hint

`exercises/practice/run-length-encoding/.docs/hints.md` gets a new "Python-specific: `re.sub()` with a function" section. It contains:

- a standalone micro-example, `re.sub(r"\d+", bracket, "a1b22c")`, which prints `a<1>b<22>c`;
- the contrasting expression `re.sub(r"\d", bracket, "a1b22c")`, which prints `a<1>b<2><2>c`;
- why the two outputs differ: `+` is greedy, so `22` is one match;
- the pitfall as it shows up in this exercise: with a one-digit pattern, `12W` decodes to `1WW`;
- links to the Python reference for `re.sub` and match objects.

The example does not solve `encode` or `decode`.

## The check

```bash
python3 work/R36-T057/check.py
```

The check needs `pytest`. It:

1. Runs the reference in a temporary copy. All 13 cases pass, including the three named encode cases.
2. Runs the untouched learner stub, which still fails all 13 cases.
3. Runs four negative controls, and the check must reject each one:
   - the one-digit mutant `(\d)(\D)`, which fails `test_decode_single_characters_with_repeated_characters`;
   - a `-k` run that selects no tests (exit 5);
   - a synthetic zero-test result;
   - a synthetic non-zero exit.
4. Compares expected and actual output for every test input, plus `decode("12W")` for the reference and for the mutant.
5. Runs the micro-example from `hints.md`. It asserts both printed lines, and that they match the "Output:" block published in the hint.
6. Confirms the exercise folder is unchanged, by comparing a SHA-256 hash taken before and after the run.

The results go to `evidence.json`. Leave `work/R36-T057/` out of any later upstream PR.
