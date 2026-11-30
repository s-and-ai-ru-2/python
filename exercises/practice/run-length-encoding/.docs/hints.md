# Hints

## General

- Encoding and decoding are two separate jobs: one turns runs of the same character into a count plus that character, the other turns them back.
- A character that appears only once is written without a count, so when decoding, not every character comes after a number.
- Counts can have more than one digit, for example `12W` means twelve `W`s.

## Python-specific: `re.sub()` with a function

One way to decode in Python is [`re.sub()`][re-sub] with a _function_ as the replacement instead of a fixed string.
Python then works through the text from left to right, one non-overlapping match at a time:

- every time the pattern matches, your function is called once with a [match object][match-objects], and whatever string it returns is put in place of the match;
- text that does not match is copied into the result unchanged;
- the original string is not modified: `re.sub()` returns a new string.

This standalone example shows those rules without solving the exercise.
It wraps each number in angle brackets:

```python
import re


def bracket(match):
    return "<" + match.group() + ">"


print(re.sub(r"\d+", bracket, "a1b22c"))
print(re.sub(r"\d", bracket, "a1b22c"))
```

Output:

```text
a<1>b<22>c
a<1>b<2><2>c
```

### The pitfall: one digit or all of them?

The two lines differ only in the `+`.
`\d+` is greedy: it takes every digit in a row, so `22` is a single match and the function runs once for it.
`\d` takes exactly one digit, so `22` becomes two matches and the function runs twice.

That difference matters in this exercise.
In `12WB12W3B24WB` the counts `12` and `24` have to be read as whole numbers.
A pattern that only takes one digit would leave the `1` of `12W` behind as plain text and repeat `W` only twice, turning `12W` into `1WW` instead of twelve `W`s.

The "copied unchanged" rule matters too: a single character with no count in front of it, such as `B` in `12WB` or the letters in `XYZ`, is simply not matched, so it passes through as it is.
Spaces are characters like any other here, so `2 ` decodes to two spaces.

[match-objects]: https://docs.python.org/3/library/re.html#match-objects
[re-sub]: https://docs.python.org/3/library/re.html#re.sub
