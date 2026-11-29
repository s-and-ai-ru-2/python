# Atbash cipher reference scaling

`base_trans` filters the input to alphanumeric characters, lowercases the retained text, and translates each letter through the Atbash table. For an input of `n` characters and `m` retained alphanumeric characters, its deterministic operation count is **n `isalnum` calls plus 3m character operations**: one each for joining, lowercasing, and translation. Thus `m <= n`; for this exercise's variable-length text inputs, the work grows linearly with `n`. The intermediate list and strings use O(n) auxiliary space.

## Timing sample

The table below is one hand-collected sample from a single run. Each value is the median of seven calls to `base_trans`, after correctness assertions and after the reference module was imported. Inputs were constant within each size and contained letters, digits, spaces, and punctuation. The timed region excludes process startup and import time.

| Input characters (n) | Retained characters (m) | Operation count (n + 3m) | Median time (ms) |
| ---: | ---: | ---: | ---: |
| 1,000 | 546 | 2,638 | 0.010833 |
| 10,000 | 5,455 | 26,365 | 0.093708 |
| 100,000 | 54,546 | 263,638 | 0.991500 |

**Sample environment:** CPython 3.14.7 on macOS 27.2.1, arm64. This is a single sample and timing values will vary between runs and machines.

The evidence covers three input sizes, one machine, and one CPython version. It supports linear growth in practice for these inputs, but does not prove the complexity. No speedup is claimed.
