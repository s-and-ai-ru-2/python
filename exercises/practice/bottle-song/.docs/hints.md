# Hints

## General

- Notice that the bottle count changes between the opening lines of a verse and its final line.

## Singular vs. plural `"bottle"` on the final line

When deciding between `"bottle"` and `"bottles"` on the `"There'll be ..."` line, check the **remaining** count (`number - 1 == 1`), not the verse's starting count (`number == 1`).

A small diagnostic input to test this boundary is `recite(start=2)`:

- The verse starts with `"Two green bottles..."` (plural).
- After one bottle falls, `1` bottle remains, so the final line must be singular:

```text
There'll be one green bottle hanging on the wall.
```

If your code checks `number == 1` instead of `number - 1 == 1`, `recite(start=2)` will incorrectly produce `"one green bottles"` on the final line.
