# R36-T056: two approaches to `proverb`

Student: Ashmita Malik (2601010073) · Issue: s-and-ai-ru-2/python#31

## What is compared

| | Reference: `.meta/example.py` | Alternative: `work/R36-T056/alternative.py` |
| --- | --- | --- |
| Main operation | `zip(rhyme_items, rhyme_items[1:])` inside a list comprehension | one iterator, a `for` loop and a variable that carries the previous item |
| Representation | the inputs paired with a shifted copy of themselves | a stream of items; only the previous one is kept |
| Empty input | `if not rhyme_items: return []` | `next(items, sentinel)` finds there is no first item |
| Extra memory | a tuple of n − 1 references for the slice, plus one short-lived pair per line | constant: the iterator and two variables |
| Extra work | copying n − 1 references into the slice before any line is built | one `next()` call and a sentinel check up front, then one variable update per line |

Both return the same lists for all 8 enabled cases, including `test_zero_pieces`, `test_one_piece` and `test_two_pieces`.

## When is the alternative clearer?

- When you think of the rhyme as "previous and current" while walking through it, or when the input is a stream you can read only once.
- The reference is clearer when you think of it as "each item with the next one": it is shorter and has no state to update by hand.
- For a seven-item proverb the memory difference does not matter. It only shows for long inputs: with 10,000 items the shifted slice adds about 80 KB, which the measurement in `evidence.json` shows.

## The check

```bash
python3 work/R36-T056/check.py
```

The check needs `pytest` (`python3 -m pip install pytest`). It:

1. Reads the solution, test and example paths from `.meta/config.json`.
2. Copies the exercise, dotfiles included, into a temporary directory. The working tree is never changed, and this is checked with a SHA-256 of the exercise folder taken before and after.
3. Runs `python3 -m pytest -q` against the reference, the alternative and the untouched learner stub. The stub must still fail every case.
4. Checks the return codes, the number of cases run, the three named cases and that every other enabled case passed.
5. Calls both implementations directly and compares expected and actual output for every test input.
6. Runs four negative controls: a mutant reference, a `-k` run that selects no tests, a synthetic zero-test result and a synthetic non-zero exit. The check must reject each one.
7. Confirms the two techniques really differ, by inspecting each implementation's syntax tree (AST).
8. Confirms `hints.md` has the worked example and the trade-off, and no solution code.

It writes the results to `evidence.json` and exits non-zero if any assertion fails.

## Note for a later upstream PR

`work/R36-T056/` is coursework evidence. Leave it out of any upstream PR to exercism/python; only `exercises/practice/proverb/.docs/hints.md` belongs there.

Also noticed, and not changed here so this PR stays focused: `.meta/example.py` still has a debug `print(rhyme_items)` on its first line.
