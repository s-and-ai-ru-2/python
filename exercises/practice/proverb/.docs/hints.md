# Hints

## General

- Every line except the last one is about two _neighbouring_ inputs: the one that was wanted and the one after it, which was lost.
- The last line always goes back to the _first_ input, with the `qualifier` in front of it when one is given.
- Decide early what should happen with no inputs at all, and with exactly one input.

## Choosing an approach

There are two natural ways to get each input together with the input that comes after it.
Both pass every test, so pick the one that matches how you think about the rhyme.

### Pair the inputs up front

Line the inputs up against themselves shifted along by one place, then read the pairs side by side.
For `proverb("nail", "shoe", "horse", qualifier=None)`:

| wanted (the inputs) | lost (the inputs shifted by one) | line                                     |
| ------------------- | -------------------------------- | ---------------------------------------- |
| `nail`              | `shoe`                           | `For want of a nail the shoe was lost.`  |
| `shoe`              | `horse`                          | `For want of a shoe the horse was lost.` |
| `horse`             | _(nothing left)_                 | _(no line)_                              |

The pairing stops when the shorter side runs out, so the last input never starts a line of its own.
The built-in [`zip()`][zip] does this lining-up for you, and it fits well in a [list comprehension][list-comprehension].

### Walk once and remember the previous input

Go through the inputs one at a time and keep the input you saw just before in a variable.
For the same call:

| step | remembered before | current | line added                               | remembered after |
| ---- | ----------------- | ------- | ---------------------------------------- | ---------------- |
| 1    | _(nothing yet)_   | `nail`  | _(none: keep `nail` for the last line)_  | `nail`           |
| 2    | `nail`            | `shoe`  | `For want of a nail the shoe was lost.`  | `shoe`           |
| 3    | `shoe`            | `horse` | `For want of a shoe the horse was lost.` | `horse`          |

Both ways then finish with `And all for the want of a nail.`
With `qualifier="horseshoe"` the last line becomes `And all for the want of a horseshoe nail.`

### Which one should you pick?

- **Pairing up front** reads almost like the rhyme itself ("each input with the next one") and is usually the shortest code.
  The cost is a little extra memory: the shifted version is a second sequence holding all but one of the inputs, and a small pair is made for each line.
  For a seven-line proverb that is nothing, but it grows with the input.
- **Walking once** needs only one extra variable however long the input is, and the same technique works on input you can only read once, such as a generator or lines from a file.
  The cost is more moving parts: you handle the first input and the empty case yourself, and if you forget to update the remembered input, every line repeats the same pair.
- Whichever you choose, hold on to the first input before you start, because the last line needs it.

Check the small cases against your plan:

- zero inputs: there is no first input, so there is no last line either, and the result is `[]`.
- one input, `"nail"`: there are no pairs, so the only line is `And all for the want of a nail.`
- two inputs, `"nail"` and `"shoe"`: exactly one pair line, then the last line.

[list-comprehension]: https://docs.python.org/3/tutorial/datastructures.html#list-comprehensions
[zip]: https://docs.python.org/3/library/functions.html#zip
