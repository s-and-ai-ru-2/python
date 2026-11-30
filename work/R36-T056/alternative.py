"""Alternative approach to the proverb exercise (task R36-T056).

The maintained reference (exercises/practice/proverb/.meta/example.py) builds
the "For want of a ... the ... was lost." lines by zipping the arguments with a
copy of themselves shifted by one place (``zip(items, items[1:])``) inside a
list comprehension.

This version uses a different control flow: it walks the arguments once with a
single iterator and carries the previous item forward in a variable. No shifted
copy and no pair tuples are made, so the extra memory stays constant however
long the rhyme is. The price is a few more moving parts: the first item and the
empty case have to be handled by hand.

This file is experiment evidence for the coursework check. It is not the
learner solution: exercises/practice/proverb/proverb.py stays unsolved.
"""

_NOTHING = object()


def proverb(*rhyme_items, qualifier):
    items = iter(rhyme_items)

    first = next(items, _NOTHING)
    if first is _NOTHING:
        return []

    lines = []
    wanted = first
    for lost in items:
        lines.append(f'For want of a {wanted} the {lost} was lost.')
        wanted = lost

    root_cause = f'{qualifier} {first}' if qualifier else first
    lines.append(f'And all for the want of a {root_cause}.')
    return lines
