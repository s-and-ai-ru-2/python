# OCR Numbers Test Generation

## Source files

- `.problem-specifications/exercises/ocr-numbers/canonical-data.json`: upstream canonical test data.
- `exercises/practice/ocr-numbers/.meta/tests.toml`: controls included canonical UUIDs.
- `exercises/practice/ocr-numbers/.meta/template.j2`: generates Python tests.
- `exercises/practice/ocr-numbers/ocr_numbers_test.py`: generated test file.

## Generation

Run from the repository root:

    python bin/generate_tests.py ocr-numbers -p .problem-specifications

Check synchronization without modifying files:

    python bin/generate_tests.py ocr-numbers -p .problem-specifications --check

## Required canonical case mapping

| Canonical description | Generated test |
|---|---|
| Recognizes 0 | test_recognizes_0 |
| Recognizes 1 | test_recognizes_1 |
| Unreadable but correctly sized inputs return ? | test_unreadable_but_correctly_sized_inputs_return |

The remaining enabled cases cover invalid dimensions, digits 2–9, multiple numbers, garbled digits, and numbers separated by empty lines.

## Verification

Run:

    python3 work/R36-T042/check.py

The checker generates tests in two fresh copies, normalizes the generated date, compares the results, verifies all 17 cases, runs the reference solution tests, and confirms the learner solution remains unchanged.

Expected result: 17 tests pass.
