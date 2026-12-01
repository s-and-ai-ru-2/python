# Maintenance Notes: `bottle-song`

## Overview

Task **R36-T043** verifies the `bottle-song` pluralization contract using a mutation-driven regression check against the maintained reference implementation (`exercises/practice/bottle-song/.meta/example.py`) without modifying the learner stub (`bottle_song.py`) or generated tests (`bottle_song_test.py`).

- **Enabled canonical cases in `.meta/tests.toml`:** 7 (0 exclusions)
- **Generated test methods in `bottle_song_test.py`:** 7

---

## Mutation Experiment

### Mutated Condition

In `exercises/practice/bottle-song/.meta/example.py` (`last_verse(number)`):

- **Original condition:** `if number -1 == 1:` (remaining bottle count is `1`)
- **Mutant condition:** `if number == 1:` (mistakenly checks starting bottle count instead of remaining count)

### Rejecting Test Case

- **Test function:** `test_verse_with_2_bottles`
- **Canonical UUID:** `f61f3c97-131f-459e-b40a-7428f3ed99d9`
- **Smallest diagnostic input:** `recite(start=2)`

| Version | Final Line Output for `recite(start=2)` | `test_verse_with_2_bottles` | `test_first_generic_verse` | `test_last_generic_verse` |
|---|---|---|---|---|
| Original (`number - 1 == 1`) | `"There'll be one green bottle hanging on the wall."` | PASS | PASS | PASS |
| Mutant (`number == 1`) | `"There'll be one green bottles hanging on the wall."` | FAIL | PASS | PASS |

### Why It Matters

The generic verses (`recite(start=10)` and `recite(start=3)`) both start and end with plural counts, so they do not catch an off-by-one pluralization check on the final line. `test_verse_with_2_bottles` (`recite(start=2)`) is the smallest single-verse input that transitions from plural (`Two green bottles`) to singular (`one green bottle`) and immediately rejects the mutant.

---

## Verification

Run from the repository root:

```bash
python3 work/R36-T043/check.py
```

The checker:
1. Resolves exercise paths from `exercises/practice/bottle-song/.meta/config.json`.
2. Copies the exercise (including dotfiles) into isolated temporary directories.
3. Runs `python3 -m pytest -q` against the unmodified reference (must pass all 7 tests).
4. Runs `python3 -m pytest -q` against the `number == 1` mutant (must fail `test_verse_with_2_bottles` while `test_first_generic_verse` and `test_last_generic_verse` pass).
5. Confirms `bottle_song.py` and `bottle_song_test.py` remain untouched and saves evidence under `work/R36-T043/`.
