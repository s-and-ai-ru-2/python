# Maintenance Notes: `resistor-color-expert`

## Overview

This document records the canonical test-case review for `exercises/practice/resistor-color-expert`, the mapping between `.meta/tests.toml` UUIDs and Python tests in `resistor_color_expert_test.py`, and the Python-specific implementation details in `.meta/example.py`.

### Inclusion / Exclusion Summary

- **Total canonical entries in `.meta/tests.toml`:** 10
- **Included canonical entries:** 10
- **Excluded canonical entries:** 0
- **Total Python tests in `resistor_color_expert_test.py`:** 12 (10 canonical tests + 2 Python-track edge-case tests)

No canonical case is excluded (`include = false` is not used). All 10 canonical cases are implemented and pass against the maintained reference implementation (`.meta/example.py`), while the learner stub (`resistor_color_expert.py`) remains unmodified.

---

## Canonical UUID to Python Test Mapping

| # | Canonical UUID | Python Test Function | Input (`colors`) | Expected Output | What It Verifies |
|---|---|---|---|---|---|
| 1 | `8c4f9fb6-d477-4250-bc57-b325d2be226f` | `test_orange_orange_black_and_red` | `["orange", "orange", "black", "red"]` | `"33 ohms ±2%"` | 4-band resistor with $10^0$ (`black`) multiplier (`< 1000` ohms) and integer tolerance (`red`, `2%`). |
| 2 | `d1d4a769-9210-43cc-9a14-6af6ce4c0b00` | `test_blue_grey_brown_and_violet` | `["blue", "grey", "brown", "violet"]` | `"680 ohms ±0.1%"` | 4-band resistor with $10^1$ (`brown`) multiplier remaining below `1000` ohms (`ohms` unit) and fractional tolerance (`0.1%`). |
| 3 | `6af91bc3-8275-4c38-920a-185d30feb5f3` | `test_red_black_red_and_green` | `["red", "black", "red", "green"]` | `"2 kiloohms ±0.5%"` | 4-band resistor scaling across `1000` into `kiloohms` with an exact integer quotient (`2`, not `2.0`) and fractional tolerance (`0.5%`). |
| 4 | `9c4630bf-0dda-4212-baca-2f5111530b4d` | `test_green_brown_orange_and_grey` | `["green", "brown", "orange", "grey"]` | `"51 kiloohms ±0.05%"` | 4-band resistor with $10^3$ (`orange`) multiplier producing two-digit `kiloohms` (`51`) and smallest tolerance (`grey`, `0.05%`). |
| 5 | `5880ddf1-0dc6-4bd0-b9de-5626117cd2c7` | `test_one_black_band` | `["black"]` | `"0 ohms"` | 1-band special case (`len(colors) == 1`) returning `"0 ohms"` with no tolerance suffix. |
| 6 | `a5cfda34-3c02-4bda-b183-726791fb43b2` | `test_orange_orange_yellow_black_and_brown` | `["orange", "orange", "yellow", "black", "brown"]` | `"334 ohms ±1%"` | 5-band resistor decoding (`100*d1 + 10*d2 + d3`) with $10^0$ (`black`) multiplier (`< 1000` ohms) and integer tolerance (`brown`, `1%`). |
| 7 | `4f0ad96c-cdab-4c84-95dd-7074e889e001` | `test_red_green_yellow_yellow_and_brown` | `["red", "green", "yellow", "yellow", "brown"]` | `"2.54 megaohms ±1%"` | 5-band resistor with $10^4$ (`yellow`) multiplier crossing `1_000_000` into `megaohms` with two fractional digits (`2.54`). |
| 8 | `48c66841-208c-46a7-8992-1e84a2eda9e2` | `test_blue_grey_white_brown_and_brown` | `["blue", "grey", "white", "brown", "brown"]` | `"6.89 kiloohms ±1%"` | 5-band resistor with $10^1$ (`brown`) multiplier scaling into `kiloohms` with two fractional digits (`6.89`). |
| 9 | `4f3aeb0c-fd9d-4cbd-b204-554e61978f73` | `test_violet_orange_red_and_grey` | `["violet", "orange", "red", "grey"]` | `"7.3 kiloohms ±0.05%"` | 4-band resistor with $10^2$ (`red`) multiplier producing fractional `kiloohms` (`7.3`) and `0.05%` tolerance. |
| 10 | `1ae3a17f-8bc0-449c-9831-fddfd2d91c5d` | `test_brown_red_orange_green_and_blue` | `["brown", "red", "orange", "green", "blue"]` | `"12.3 megaohms ±0.25%"` | 5-band resistor with $10^5$ (`green`) multiplier producing `12.3 megaohms` and `blue` (`0.25%`) tolerance. |

---

## Detailed Analysis of the Three Highlighted UUIDs

### 1. `8c4f9fb6-d477-4250-bc57-b325d2be226f` — `test_orange_orange_black_and_red`

- **Input:** `["orange", "orange", "black", "red"]`
- **Expected output:** `"33 ohms ±2%"`
- **Calculation & Python behavior:**
  - `len(colors) == 4` selects the 4-band branch in `resistor_label` (`.meta/example.py`).
  - Significant digits: `10 * COLORS.index('orange') + COLORS.index('orange') = 10 * 3 + 3 = 33`.
  - Multiplier: `33 * (10 ** COLORS.index('black')) = 33 * 10**0 = 33`.
  - Unit selection: `color_code(33)` sees `33 < 1000` and returns `(33 / 1, 'ohms')`. Because `/` in Python 3 is true division, `33 / 1` produces the `float` `33.0`.
  - Formatting normalization: `value = int(value) if value.is_integer() else value` detects `33.0.is_integer() == True` and converts `33.0` to `int` `33`, preventing `"33.0 ohms ±2%"`.
  - Tolerance lookup: `COLORS_TOLERANCE['red']` is stored as `int` `2` (rather than `2.0`), so `±{COLORS_TOLERANCE[colors[3]]}%` formats as `"±2%"`.
- **Decision:** Included (0 exclusions). Exercises base 4-band decoding, $10^0$ multiplier, and integer formatting of both resistance and tolerance.

### 2. `d1d4a769-9210-43cc-9a14-6af6ce4c0b00` — `test_blue_grey_brown_and_violet`

- **Input:** `["blue", "grey", "brown", "violet"]`
- **Expected output:** `"680 ohms ±0.1%"`
- **Calculation & Python behavior:**
  - Significant digits: `10 * 6 + 8 = 68`.
  - Multiplier: `68 * (10 ** COLORS.index('brown')) = 68 * 10**1 = 680`.
  - Unit selection: `680 < 1000`, so `color_code(680)` returns `(680 / 1, 'ohms') = (680.0, 'ohms')` rather than scaling to `kiloohms`.
  - Formatting normalization: `(680.0).is_integer()` is `True`, converting `value` to `int` `680`.
  - Tolerance lookup: `COLORS_TOLERANCE['violet']` is `float` `0.1`, exercising mixed integer-resistance / float-tolerance formatting (`"680 ohms ±0.1%"`).
- **Decision:** Included (0 exclusions). Exercises a non-zero multiplier (`brown`) that stays below the `1000`-ohm unit boundary alongside a fractional tolerance.

### 3. `6af91bc3-8275-4c38-920a-185d30feb5f3` — `test_red_black_red_and_green`

- **Input:** `["red", "black", "red", "green"]`
- **Expected output:** `"2 kiloohms ±0.5%"`
- **Calculation & Python behavior:**
  - Significant digits: `10 * 2 + 0 = 20`.
  - Multiplier: `20 * (10 ** COLORS.index('red')) = 20 * 10**2 = 2000`.
  - Unit selection: `1000 <= 2000 < 1000000`, so `color_code(2000)` computes `2000 / 1000` returning `(2.0, 'kiloohms')`.
  - Formatting normalization: In Python 3, `2000 / 1000` yields `float` `2.0`, not `int` `2`. Without `int(value) if value.is_integer() else value`, the f-string would emit `"2.0 kiloohms ±0.5%"`. With `is_integer()`, `2.0` is normalized to `2`.
  - Tolerance lookup: `COLORS_TOLERANCE['green']` is `float` `0.5`, producing `"2 kiloohms ±0.5%"`.
- **Decision:** Included (0 exclusions). Exercises the `ohms` → `kiloohms` boundary with an exact whole-number quotient after true division.

---

## Why `resistor_color_expert_test.py` Contains More Tests Than `.meta/tests.toml`

`resistor_color_expert_test.py` contains **12** test methods, whereas `.meta/tests.toml` contains **10** canonical entries. The two extra tests are Python-track-specific additions introduced in commit `83e71ed6` (PR `#3797`):

| Python Test Function | Input (`colors`) | Expected Output | Purpose |
|---|---|---|---|
| `test_brown_black_brown_yellow_and_violet` | `["brown", "black", "brown", "yellow", "violet"]` | `"1.01 megaohms ±0.1%"` | Verifies a 5-band resistor with a `0` middle digit (`101 * 10**4 = 1_010_000`) scaling to `1.01 megaohms` (`float` preserved when `value.is_integer()` is `False`). |
| `test_brown_black_red_and_red` | `["brown", "black", "red", "red"]` | `"1 kiloohms ±2%"` | Verifies the exact `1000`-ohm boundary (`10 * 10**2 = 1000` → `1.0` → `1`) and confirms the specification uses plural `"kiloohms"` even when the scaled value is `1`. |

Because `.meta/tests.toml` tracks only cases synced from Exercism's shared `problem-specifications/canonical-data.json`, track-specific regression tests added directly to `resistor_color_expert_test.py` do not have separate canonical UUID entries in `.meta/tests.toml`.

---

## Python-Specific Behaviors Explaining Implementation Details

1. **True division (`/`) and `float.is_integer()` normalization:** In `.meta/example.py`, `color_code` always divides using `/` (`color / 1`, `color / 1000`, `color / 1000000`), which returns a `float` in Python 3 even when the divisor is `1` or the division is exact. `resistor_label` explicitly strips `.0` via `int(value) if value.is_integer() else value` so exact values like `33.0`, `680.0`, `2.0`, and `1.0` render without a trailing decimal while fractional values like `2.54`, `6.89`, `7.3`, `12.3`, and `1.01` retain their decimals.
2. **Mixed `int`/`float` tolerance dictionary (`COLORS_TOLERANCE`):** Whole-percentage tolerances (`1`, `2`, `5`, `10`) are stored as `int` and sub-percent tolerances (`0.5`, `0.25`, `0.1`, `0.05`) as `float`, so `f"... ±{COLORS_TOLERANCE[...]}%"` produces `"±2%"` or `"±1%"` rather than `"±2.0%"`.
3. **1-band vs 4/5-band branching:** `resistor_label` checks `len(colors) == 1` to return `"0 ohms"` with no tolerance, `len(colors) == 4` for 2 significant digits, and `else` (5 bands) for 3 significant digits.
4. **Always-plural unit labels:** Even when the scaled quantity equals `1` (as in `test_brown_black_red_and_red`), `color_code` emits `"kiloohms"` (matching the exercise contract).
