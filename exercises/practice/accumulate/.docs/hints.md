# Hints

## General

- The goal is to build and return a **new** collection rather than mutating the caller's input in place, and without using built-in `map()`.
- Notice how `test_composition` passes an input list `inp` and checks that the original values behave consistently across nested calls—mutating the input collection in place would corrupt caller state or fail on non-list iterables.

## Python-specific guidance: Iteration and non-mutating copying

In Python, the standard way to apply an operation to every element without mutating the input is to iterate with a [`for` statement][for-statement] and build a new `list` via [`list.append()`][list-append]:

- Iterating directly (`for element in collection:`) works uniformly over any iterable (`list`, `tuple`, `str`, or generator) without assuming index assignment is supported.
- Appending each transformed value into a fresh `list` (`results = []`) guarantees the original collection stays untouched.

### Micro-example: non-mutating copy (`for` + `list.append()`)

```python
original = [10, 20, 30]
results = []
for value in original:
    results.append(value * 2)
```

Expected output:
- `results` is `[20, 40, 60]`
- `original` remains `[10, 20, 30]`

### Contrasting pitfall: mutating in place

```python
original = [10, 20, 30]
for index in range(len(original)):
    original[index] = original[index] * 2

immutable = (10, 20, 30)
try:
    immutable[0] = immutable[0] * 2
except TypeError as exc:
    pitfall_error = type(exc).__name__
```

Expected output:
- `original` is overwritten in place to `[20, 40, 60]` (mutating the caller's list).
- Assigning to an immutable `tuple` raises `TypeError` (`pitfall_error == 'TypeError'`).

### Why the outcomes differ

- Building a new `list` with `results.append(...)` separates input iteration from output storage: the input only needs to be iterable, and its contents remain unchanged.
- Index-based reassignment (`original[index] = ...`) requires a mutable sequence (`MutableSequence`), silently alters caller data for `list` inputs, and fails with `TypeError` for `tuple` or `str` inputs.

[for-statement]: https://docs.python.org/3/reference/compound_stmts.html#the-for-statement
[list-append]: https://docs.python.org/3/tutorial/datastructures.html#more-on-lists
