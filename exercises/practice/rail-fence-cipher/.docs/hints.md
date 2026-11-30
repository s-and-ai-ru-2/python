# Hints

## General

- Number the positions in the message from 0.
  With `r` rails, the rail numbers go down `0, 1, …, r - 1`, then back up `r - 2, …, 1`, and the pattern repeats.
  One full down-and-up stroke covers `2 × (r - 1)` positions.
- Encoding reads the rails from the top rail to the bottom rail.
  Decoding has to work out how many characters each rail holds before it can fill them back in.

## How the encode tests follow from the zig-zag

| Test | `message` (length) | `rails` | stroke length | where the message ends | rails, top to bottom | expected result |
| --- | --- | --- | --- | --- | --- | --- |
| `test_encode_with_two_rails` | `"XOXOXOXOXOXOXOXOXO"` (18) | `2` | 2 | 9 full strokes, last character on rail 1 | `XXXXXXXXX` · `OOOOOOOOO` | `"XXXXXXXXXOOOOOOOOO"` |
| `test_encode_with_three_rails` | `"WEAREDISCOVEREDFLEEATONCE"` (25) | `3` | 4 | 6 full strokes + 1, last character on rail 0 | `WECRLTE` · `ERDSOEEFEAOC` · `AIVDEN` | `"WECRLTEERDSOEEFEAOCAIVDEN"` |
| `test_encode_with_ending_in_the_middle` | `"EXERCISES"` (9) | `4` | 6 | 1 full stroke + 3, last character on rail 2 | `ES` · `XIE` · `ECS` · `R` | `"ESXIEECSR"` |

The last case is the one that catches people out, because the message stops partway down the second stroke:

| position | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
| -------- | - | - | - | - | - | - | - | - | - |
| letter   | E | X | E | R | C | I | S | E | S |
| rail     | 0 | 1 | 2 | 3 | 2 | 1 | 0 | 1 | 2 |

The rails do not have to be the same length.
Rail 3 only holds `R`, and nothing is padded or dropped to even them out.

### What the specification requires

| Input condition | Required result |
| --- | --- |
| A message with two or more rails, as in every test | Each character goes to exactly one rail, chosen by its position in the zig-zag. The result has the same length and the same characters as the input. |
| Several characters on the same rail | They keep their original left-to-right order. |
| The message ends partway through a stroke | The rails that were not reached again just hold fewer characters. |
| Reading the result | Rail 0 first, then rail 1, and so on down to the bottom rail, joined with nothing in between. |

## Python representation

- `encode(message, rails)` and `decode(encoded_message, rails)` take a `str` and an `int` and return a new `str`.
  Characters are copied exactly as they are: no expected result changes letter case or drops a character.
  Digits are characters like any other, as the six-rail decode test shows.
- One helpful representation is to label every position with its rail, as in the table above, which gives `(rail, position)` pairs.
  Python compares tuples item by item, so sorting those pairs puts them in rail order, and keeps position order inside a rail.
  That is exactly the reading order the tests expect.

## What the exercise leaves unspecified

No test and no part of the instructions covers the inputs below.
So the exercise does not require any particular behaviour for them, and you do not need to add rules, checks or exceptions:

- fewer than two rails (`1`, `0` or a negative number);
- an empty message;
- spaces or punctuation: the instructions write their example sentence with spaces but draw it on the fence without them, and no test contains a space;
- invalid input in general: the exercise never asks for an exception, so there is no required error type or message.

One case is not tested but does follow from the description.
With more rails than characters, every character lands on its own rail on the way down, so reading the rails gives back the original message.
