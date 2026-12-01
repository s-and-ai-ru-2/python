# Hints

## General

- Each known allergen corresponds to a distinct power of two (`1, 2, 4, 8, 16, 32, 64, 128`), so an allergy score encodes a subset of those 8 items.
- Any component at or above `256` (`256, 512, 1024, ...`) lies outside the tested set and must be ignored.

## Approach selection

There are two common ways to structure `Allergies`:

1. **On-demand bitwise mask (lazy lookup):**
   - Keep only the raw `score` integer on the instance and test individual powers of two (`score & (1 << index)`) when `allergic_to(item)` is called, then filter the allergen list when `lst` is accessed.
   - **Work and memory:** Zero upfront computation or extra collection memory in `__init__`; each `allergic_to` check performs a single list lookup plus a bitwise test, and `lst` checks all 8 items each time it is read.

2. **Precomputed weight decomposition (eager lookup):**
   - Normalize the score once in `__init__` (`remaining = score % 256` to discard all weights `>= 256`) and subtract explicit `(allergen, weight)` pairs from `128` down to `1`, storing an ordered sequence for `lst` and a `set` (or `frozenset`) for `allergic_to(item)`.
   - **When it is clearer:** Mapping names directly to weights (`('cats', 128)`, ..., `('eggs', 1)`) makes the domain rules explicit without relying on bit-shift arithmetic or positional list indices, and lets `allergic_to` run as a direct membership test (`item in active_set`).
   - **Extra memory and work:** Every instance pays the upfront cost of decomposing all 8 weights during `__init__` and holds two small collections (`list` and `set`/`frozenset`) in memory, even if the caller only checks one allergen.

## Worked example

- **`score = 0`, `item = 'eggs'`:** No weights match (`0 % 256 == 0`), so `allergic_to('eggs')` is `False` and `lst` is `[]`.
- **`score = 1`, `item = 'eggs'`:** Only weight `1` (`'eggs'`) is active, so `allergic_to('eggs')` is `True` and `lst` is `['eggs']`.
- **`score = 3`, `item = 'eggs'`:** `3 = 2 + 1` activates `'peanuts'` and `'eggs'`, so `allergic_to('eggs')` is `True`.
- **`score = 34`:** `34 - 32 = 2` (`'chocolate'`), then `2 - 2 = 0` (`'peanuts'`), yielding `['peanuts', 'chocolate']`.
- **`score = 257`:** `257 % 256 = 1` (or bitwise `257 & 1 == 1` while `257 & 128 == 0`, etc.), discarding the `256` component and yielding `['eggs']`.
