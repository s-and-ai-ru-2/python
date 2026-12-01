# Invariant: A candidate is an anagram iff its case-folded multiset of characters
# matches `word` (checked via sorted(s.lower())) and it is not identical to `word`
# case-insensitively.
# Complexity: For N candidates of length L (target length L_w), each iteration
# recomputes _letters(candidate) in O(L log L) and _letters(word) in O(L_w log L_w),
# giving O(N * (L log L + L_w log L_w)) time and O(L + L_w + M * L) space for M matches.
def find_anagrams(word, candidates):
    return [candidate
            for candidate in candidates
            if _letters(candidate) == _letters(word)
            if candidate.lower() != word.lower()]


def _letters(word):
    return sorted(word.lower())
