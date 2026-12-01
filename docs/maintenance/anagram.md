# Maintenance Notes: `anagram`

## Algorithm and Invariant

In `exercises/practice/anagram/.meta/example.py`, `find_anagrams(word, candidates)` filters `candidates` using two conditions:

1. **Multiset equivalence (case-insensitive):** `_letters(candidate) == _letters(word)`, where `_letters(s)` computes `sorted(s.lower())`.
2. **Self-exclusion (case-insensitive):** `candidate.lower() != word.lower()`, ensuring a word is not treated as an anagram of itself regardless of letter case.

### Complexity

Let $N = \text{len(candidates)}$, $L_w = \text{len(word)}$, and $L$ be the length of each candidate word:

- Because `_letters(word)` is evaluated inside the list comprehension for every candidate, each iteration performs `sorted(candidate.lower())` in $O(L \log L)$, `sorted(word.lower())` in $O(L_w \log L_w)$, and a list equality check in $O(\min(L, L_w))$.
- Matching candidates also evaluate `candidate.lower() != word.lower()` in $O(L_w)$.
- **Total time complexity:** $O(N \cdot (L \log L + L_w \log L_w))$ (or $O(N \cdot L \log L)$ when words have uniform length $L$).
- **Auxiliary space complexity:** $O(L + L_w)$ for the temporary sorted character lists during each comparison, plus $O(M \cdot L)$ for the returned list of $M \le N$ matching anagrams.

---

## Input-Size Definition and Valid Domain

Per `exercises/practice/anagram/.docs/instructions.md`:
- The target word and candidate words consist of one or more ASCII alphabetic characters (`A`–`Z`, `a`–`z`).
- Case is ignored when checking anagrams, and matching candidates preserve their original casing.
- There is no fixed upper bound on the number of candidates $N$ or word length $L$, so `anagram` is a **variable-size** domain.

We define input size directly in exercise terms:
- **Candidate count ($N$):** number of words in `candidates`, varied across four valid sizes: $N \in \{10, 100, 1000, 5000\}$ with fixed valid 8-letter ASCII alphabetic words ($L = L_w = 8$).

---

## Measurement Method and Results

`work/R36-T045/check.py` validates correctness against expected outputs **before** timing, then measures `find_anagrams(word, candidates)` in-process using `time.perf_counter_ns()` over **7 repetitions** per input size and reports the **median** (in milliseconds).

| Candidate Count ($N$) | Word Length ($L$) | Repetitions | Median Time (ms) | Scaled Time / Candidate (µs) |
|---|---|---|---|---|
| 10 | 8 | 7 | 0.0034 | 0.34 |
| 100 | 8 | 7 | 0.0320 | 0.32 |
| 1000 | 8 | 7 | 0.3155 | 0.32 |
| 5000 | 8 | 7 | 1.5654 | 0.31 |

*(Exact measured timings for the current run are recorded in `work/R36-T045/report.json` and `work/R36-T045/benchmark_results.json`.)*

### Scope and Limitations

- **Algorithm work vs. overhead:** Timings use `time.perf_counter_ns()` directly around `find_anagrams(...)` inside a single Python process, excluding Python interpreter startup, `pytest` collection/startup, and bytecode compilation.
- **What the evidence establishes:** For fixed word length $L = 8$, runtime scales approximately linearly with candidate count $N$ across $N \in [10, 5000]$, consistent with $O(N \cdot L \log L)$.
- **What it does not establish:** It does not measure $O(L \log L)$ scaling as word length $L$ grows very large, nor does it claim any speedup (no alternative implementation was benchmarked).

---

## Verification

Run from the repository root:

```bash
python3 work/R36-T045/check.py
```

This runs `python3 -m pytest -q` against the maintained reference inside an isolated temporary copy (expecting all 18 enabled canonical tests to pass, including `test_no_matches`, `test_detects_two_anagrams`, and `test_does_not_detect_anagram_subsets`), runs the scaling benchmark, confirms `anagram.py` and `anagram_test.py` remain unchanged, and saves evidence under `work/R36-T045/`.
