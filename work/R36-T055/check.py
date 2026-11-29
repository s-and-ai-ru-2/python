#!/usr/bin/env python3
"""Check the Atbash reference and measure base_trans without saving timings."""

import importlib.util
import json
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import tempfile
import time

try:
    import tomllib
except ModuleNotFoundError:  # Python versions before 3.11
    import tomli as tomllib


TASK_DIR = Path(__file__).resolve().parent
REPO_ROOT = TASK_DIR.parents[1]
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "atbash-cipher"
REFERENCE = EXERCISE_DIR / ".meta" / "example.py"
CONFIG_PATH = EXERCISE_DIR / ".meta" / "config.json"
TESTS_TOML = EXERCISE_DIR / ".meta" / "tests.toml"
EVIDENCE_PATH = TASK_DIR / "evidence.json"
SIZES = (1_000, 10_000, 100_000)
REPETITIONS = 7
PATTERN = "AbC123, !? "
EXPECTED_TEST_NAMES = {"test_encode_yes", "test_encode_no", "test_encode_omg"}


def fixed_input(size):
    """Return deterministic, mixed-character text of exactly size characters."""
    repeats, remainder = divmod(size, len(PATTERN))
    return PATTERN * repeats + PATTERN[:remainder]


def expected_base_trans(text):
    """Independent expected transform for the ASCII benchmark inputs."""
    return "".join(
        chr(ord("z") - (ord(character.lower()) - ord("a")))
        if character.isalpha()
        else character
        for character in text
        if character.isalnum()
    )


def load_reference():
    spec = importlib.util.spec_from_file_location("atbash_reference", REFERENCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_tests():
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    solution_names = config["files"]["solution"]
    if len(solution_names) != 1:
        raise AssertionError("Expected exactly one configured solution filename")
    solution_path = Path(solution_names[0])

    included_cases = tomllib.loads(TESTS_TOML.read_text(encoding="utf-8"))
    expected_count = len(included_cases)

    with tempfile.TemporaryDirectory(prefix="atbash-check-", dir=TASK_DIR) as temporary:
        scratch_exercise = Path(temporary) / EXERCISE_DIR.name
        shutil.copytree(EXERCISE_DIR, scratch_exercise)
        shutil.copy2(REFERENCE, scratch_exercise / solution_path)
        junit_path = Path(temporary) / "pytest-results.xml"
        result = subprocess.run(
            ["python3", "-m", "pytest", "-q", f"--junitxml={junit_path}"],
            cwd=scratch_exercise,
            env=os.environ.copy(),
            check=False,
        )
        if result.returncode:
            raise SystemExit(result.returncode)
        if not junit_path.is_file():
            raise AssertionError("pytest did not produce its test report")

        import xml.etree.ElementTree as ET

        root = ET.parse(junit_path).getroot()
        testcases = root.findall(".//testcase")
        ran_names = {case.attrib.get("name") for case in testcases}
        actual_count = len(testcases)
        print(f"Test count: {actual_count} (expected {expected_count} from tests.toml)")
        assert actual_count > 0, "pytest collected zero tests"
        assert actual_count == expected_count, (
            f"pytest ran {actual_count} tests; tests.toml includes {expected_count} cases"
        )
        assert EXPECTED_TEST_NAMES <= ran_names, (
            f"required tests missing: {sorted(EXPECTED_TEST_NAMES - ran_names)}"
        )


def measure(reference):
    rows = []
    for size in SIZES:
        text = fixed_input(size)
        retained = sum(character.isalnum() for character in text)
        expected_retained = 6 * (size // len(PATTERN)) + sum(
            character.isalnum() for character in PATTERN[: size % len(PATTERN)]
        )
        assert len(text) == size
        assert retained == expected_retained
        assert retained < size

        expected = expected_base_trans(text)
        assert reference.base_trans(text) == expected, "reference correctness check failed"

        operation_count = size + 3 * retained
        assert operation_count == size + 3 * expected_retained
        samples_ns = []
        for _ in range(REPETITIONS):
            start = time.perf_counter_ns()
            reference.base_trans(text)
            samples_ns.append(time.perf_counter_ns() - start)
        median_ms = statistics.median(samples_ns) / 1_000_000
        print(
            f"Timing sample: n={size}, m={retained}, operations={operation_count}, "
            f"median={median_ms:.6f} ms ({REPETITIONS} repetitions)"
        )
        rows.append(
            {"n": size, "m": retained, "operation_count": operation_count}
        )

    EVIDENCE_PATH.write_text(
        json.dumps(
            {
                "operation_count": "n + 3m (n isalnum calls, then 3 character passes over m retained characters)",
                "measurements": rows,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def main():
    run_tests()
    reference = load_reference()
    measure(reference)
    print(f"Timing environment: CPython {platform.python_version()} on {platform.platform()}")
    print("Timings are console-only; deterministic counts saved to work/R36-T055/evidence.json")


if __name__ == "__main__":
    main()
