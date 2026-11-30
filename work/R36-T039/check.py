#!/usr/bin/env python3
"""Automated check for R36-T039: Run isogram without altering its learner files."""

import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "isogram"
CONFIG_PATH = EXERCISE_DIR / ".meta" / "config.json"
OUT_DIR = Path(__file__).resolve().parent
EVIDENCE_PATH = OUT_DIR / "evidence.json"

spec = importlib.util.spec_from_file_location(
    "r36_t039", str(REPO_ROOT / "tools" / "course_checks" / "r36-t039.py")
)
r36_t039 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r36_t039)
run_isolated_isogram_test = r36_t039.run_isolated_isogram_test

REQUIRED_TESTS = [
    "test_empty_string",
    "test_isogram_with_only_lower_case_characters",
    "test_word_with_one_duplicated_character",
]

FAILING_SOLUTION = """
def is_isogram(string):
    # Deliberately inverted implementation to trigger test failure
    return False
"""


def get_tool_version(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return (res.stdout.strip() or res.stderr.strip()).splitlines()[0]


def is_unsolved_stub(path: Path) -> bool:
    content = path.read_text(encoding="utf-8")
    return "pass" in content and "isalpha" not in content and "set(" not in content


def main() -> int:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    solution_rel = config["files"]["solution"][0]
    test_rel = config["files"]["test"][0]
    example_rel = config["files"]["example"][0]

    learner_stub_path = EXERCISE_DIR / solution_rel
    hash_initial = hashlib.sha256(learner_stub_path.read_bytes()).hexdigest()

    if not is_unsolved_stub(learner_stub_path):
        print("ERROR: Learner stub is not in unsolved state.", file=sys.stderr)
        return 1

    test_file_content = (EXERCISE_DIR / test_rel).read_text(encoding="utf-8")
    for req_test in REQUIRED_TESTS:
        if f"def {req_test}(" not in test_file_content:
            print(f"ERROR: Required test {req_test} not found in {test_rel}", file=sys.stderr)
            return 1

    # 1. Scenario 1: Real reference implementation (Must succeed)
    hash_before_1 = hashlib.sha256(learner_stub_path.read_bytes()).hexdigest()
    res_real = run_isolated_isogram_test(exercise_dir=EXERCISE_DIR)
    hash_after_1 = hashlib.sha256(learner_stub_path.read_bytes()).hexdigest()

    if res_real["return_code"] != 0:
        print(f"ERROR: Real reference failed tests: {res_real['output']}", file=sys.stderr)
        return 1
    if res_real["passed_count"] == 0:
        print("ERROR: Zero tests passed in real reference run.", file=sys.stderr)
        return 1
    if hash_before_1 != hash_after_1 or hash_after_1 != hash_initial:
        print("ERROR: Learner stub modified during real reference run!", file=sys.stderr)
        return 1

    # 2. Scenario 2: Deliberately failing reference (Must report non-zero return code)
    with tempfile.TemporaryDirectory(prefix="r36_t039_failing_") as tmp_failing:
        failing_file = Path(tmp_failing) / "isogram_failing.py"
        failing_file.write_text(FAILING_SOLUTION, encoding="utf-8")

        hash_before_2 = hashlib.sha256(learner_stub_path.read_bytes()).hexdigest()
        res_failing = run_isolated_isogram_test(
            exercise_dir=EXERCISE_DIR, custom_solution_source=failing_file
        )
        hash_after_2 = hashlib.sha256(learner_stub_path.read_bytes()).hexdigest()

    if res_failing["return_code"] == 0:
        print("ERROR: Failing reference unexpectedly returned code 0!", file=sys.stderr)
        return 1
    if res_failing["failed_count"] == 0:
        print("ERROR: Failing reference did not record any failures!", file=sys.stderr)
        return 1
    if hash_before_2 != hash_after_2 or hash_after_2 != hash_initial:
        print("ERROR: Learner stub modified during failing run!", file=sys.stderr)
        return 1

    # 3. Scenario 3: Empty test selection (Must detect zero tests and non-zero / error exit)
    hash_before_3 = hashlib.sha256(learner_stub_path.read_bytes()).hexdigest()
    res_empty = run_isolated_isogram_test(
        exercise_dir=EXERCISE_DIR, pytest_extra_args=["-k", "nonexistent_test_selector_pattern"]
    )
    hash_after_3 = hashlib.sha256(learner_stub_path.read_bytes()).hexdigest()

    # pytest returns code 5 when no tests are collected
    empty_detected = res_empty["passed_count"] == 0 and res_empty["return_code"] != 0
    if not empty_detected:
        print(f"ERROR: Empty test selection was not detected as failure (exit {res_empty['return_code']}, passed {res_empty['passed_count']})", file=sys.stderr)
        return 1
    if hash_before_3 != hash_after_3 or hash_after_3 != hash_initial:
        print("ERROR: Learner stub modified during empty test run!", file=sys.stderr)
        return 1

    evidence = {
        "task": "R36-T039",
        "exercise": "isogram",
        "resolved_paths": {
            "solution": solution_rel,
            "test": test_rel,
            "example": example_rel,
            "tool": "tools/course_checks/r36-t039.py",
            "doc": "docs/maintenance/isogram.md",
        },
        "tool_versions": {
            "python": sys.version.split()[0],
            "pytest": get_tool_version([sys.executable, "-m", "pytest", "--version"]),
        },
        "required_test_cases": REQUIRED_TESTS,
        "scenarios": {
            "real_reference": {
                "return_code": res_real["return_code"],
                "passed_count": res_real["passed_count"],
                "expected_return_code": 0,
                "scratch_cleaned": res_real["temporary_cleaned"],
                "hash_preserved": res_real["hashes_match"],
            },
            "failing_reference": {
                "return_code": res_failing["return_code"],
                "failed_count": res_failing["failed_count"],
                "expected_nonzero_return": True,
                "scratch_cleaned": res_failing["temporary_cleaned"],
                "hash_preserved": res_failing["hashes_match"],
            },
            "empty_test_selection": {
                "return_code": res_empty["return_code"],
                "passed_count": res_empty["passed_count"],
                "expected_zero_tests": True,
                "scratch_cleaned": res_empty["temporary_cleaned"],
                "hash_preserved": res_empty["hashes_match"],
            },
        },
        "learner_file_integrity": {
            "initial_sha256": hash_initial,
            "final_sha256": hashlib.sha256(learner_stub_path.read_bytes()).hexdigest(),
            "unbroken_across_all_runs": True,
            "learner_stub_unsolved": is_unsolved_stub(learner_stub_path),
        },
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    EVIDENCE_PATH.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")

    print(f"Scenario 1 (Real): {res_real['passed_count']} passed tests (exit {res_real['return_code']})")
    print(f"Scenario 2 (Failing): {res_failing['failed_count']} failed tests (exit {res_failing['return_code']})")
    print(f"Scenario 3 (Empty): 0 tests (exit {res_empty['return_code']} as expected)")
    print(f"Learner stub hash: {hash_initial} (preserved across all 3 scenarios)")
    print(f"Evidence saved to: {EVIDENCE_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
