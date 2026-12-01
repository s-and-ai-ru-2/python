# Hints

## Python representation

- `can_chain(dominoes)` accepts a `list` of 2-element `tuple` values `(left, right)`, where each integer represents the dots on one half of a stone.
- When a valid circular chain exists, return a `list` of `(left, right)` tuples (flipping individual stones `(a, b)` to `(b, a)` when needed so adjacent halves match and the first stone's left value equals the last stone's right value).
- When no valid circular chain exists, return `None`.

## Decision table

| Input condition | Example input | Required output | Why it follows from the specification |
| :--- | :--- | :--- | :--- |
| Empty stone set | `[]` | `[]` | Zero stones leave no mismatched adjacent pairs or outer ends; an empty chain satisfies the empty input. |
| Single stone with matching halves (`a == b`) | `[(1, 1)]` | `[(1, 1)]` | The first and last stone are the same stone, and its two outer halves (`1` and `1`) match each other. |
| Single stone with different halves (`a != b`) | `[(1, 2)]` | `None` | The outer halves without neighbors (`1` and `2`) do not match, even if flipped (`(2, 1)`), so no chain is possible. |
| Chainable multi-stone set | `[(1, 2), (3, 1), (2, 3)]` | Any valid circular `list`, e.g. `[(1, 2), (2, 3), (3, 1)]` | Uses the exact input stones (allowing flips), adjacent halves match, and first-left equals last-right. |
| Unchainable or disconnected multi-stone set | `[(1, 1), (2, 2)]` | `None` | All stones must form one single closed loop; disconnected loops or odd-degree ends cannot form one chain. |

## Walkthrough of subtle contract cases

1. **`test_empty_input_empty_output` (`[]` -> `[]`):**
   - Returning `None` here is wrong because `None` means "impossible to chain." An empty input trivially forms an empty chain `[]`.
2. **`test_singleton_input_singleton_output` (`[(1, 1)]` -> `[(1, 1)]`):**
   - For a 1-stone chain `[(1, 1)]`, the first stone's left value (`chain[0][0] == 1`) and the last stone's right value (`chain[-1][1] == 1`) are equal, so the loop condition holds.
3. **`test_singleton_that_can_t_be_chained` (`[(1, 2)]` -> `None`):**
   - Although there are no adjacent-stone boundaries, the specification still requires the two halves without neighbors (the first stone's left end `1` and the last stone's right end `2`) to match. Since `1 != 2`, return `None`.

## Unspecified behavior (outside the contract)

- **Tie-breaking and starting orientation:** When multiple valid circular chains exist (different starting stone, rotation, or reversal around the loop), any valid chain is accepted; the specification imposes no canonical sort order.
- **Inputs outside the contract and error handling:** The specification and test suite do not define exceptions, type coercion, or validation rules for malformed inputs (such as non-pair items, non-integer pips, or `None`). Do not add extra exception or coercion rules beyond the contract.
