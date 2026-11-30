#!/usr/bin/env python3
"""Automated check for R36-T038: Map the maintained files for diamond."""

import copy
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "diamond"
CONFIG_PATH = EXERCISE_DIR / ".meta" / "config.json"
OUT_DIR = Path(__file__).resolve().parent
EVIDENCE_PATH = OUT_DIR / "evidence.json"

import importlib.util

spec = importlib.util.spec_from_file_location(
    "r36_t038", str(REPO_ROOT / "tools" / "course_checks" / "r36-t038.py")
)
r36_t038 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r36_t038)
ConfigValidationError = r36_t038.ConfigValidationError
validate_diamond_config = r36_t038.validate_diamond_config

REQUIRED_TESTS = [
    "test_degenerate_case_with_a_single_a_row",
    "test_degenerate_case_with_no_row_containing_3_distinct_groups_of_spaces",
    "test_smallest_non_degenerate_case_with_odd_diamond_side_length",
]


def get_tool_version(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return (res.stdout.strip() or res.stderr.strip()).splitlines()[0]


def is_unsolved_stub(path: Path) -> bool:
    content = path.read_text(encoding="utf-8")
    return "pass" in content and "make_half" not in content


def test_invalid_fixtures(real_config_data: dict, tmp_path: Path):
    """Test three deliberately invalid metadata configurations."""
    results = {}

    # Fixture 1: Missing reference file
    cfg_missing_ref = copy.deepcopy(real_config_data)
    cfg_missing_ref["files"]["example"] = [".meta/nonexistent_example.py"]
    p1 = tmp_path / "missing_ref_config.json"
    p1.write_text(json.dumps(cfg_missing_ref), encoding="utf-8")
    try:
        validate_diamond_config(p1, EXERCISE_DIR)
        failed_expectedly_1 = False
        err_msg_1 = ""
    except ConfigValidationError as e:
        failed_expectedly_1 = "Declared file does not exist in files.example" in str(e)
        err_msg_1 = str(e)
    results["missing_reference"] = {
        "failed_as_expected": failed_expectedly_1,
        "error_message": err_msg_1,
    }

    # Fixture 2: Missing test file
    cfg_missing_test = copy.deepcopy(real_config_data)
    cfg_missing_test["files"]["test"] = ["missing_diamond_test.py"]
    p2 = tmp_path / "missing_test_config.json"
    p2.write_text(json.dumps(cfg_missing_test), encoding="utf-8")
    try:
        validate_diamond_config(p2, EXERCISE_DIR)
        failed_expectedly_2 = False
        err_msg_2 = ""
    except ConfigValidationError as e:
        failed_expectedly_2 = "Declared file does not exist in files.test" in str(e)
        err_msg_2 = str(e)
    results["missing_test"] = {
        "failed_as_expected": failed_expectedly_2,
        "error_message": err_msg_2,
    }

    # Fixture 3: Outside exercise / parent traversal
    cfg_outside = copy.deepcopy(real_config_data)
    cfg_outside["files"]["solution"] = ["../outside_solution.py"]
    p3 = tmp_path / "outside_config.json"
    p3.write_text(json.dumps(cfg_outside), encoding="utf-8")
    try:
        validate_diamond_config(p3, EXERCISE_DIR)
        failed_expectedly_3 = False
        err_msg_3 = ""
    except ConfigValidationError as e:
        failed_expectedly_3 = (
            "Parent directory traversal rejected" in str(e) or "escapes exercise root" in str(e)
        )
        err_msg_3 = str(e)
    results["outside_exercise"] = {
        "failed_as_expected": failed_expectedly_3,
        "error_message": err_msg_3,
    }

    return results


def main() -> int:
    real_config_data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    solution_rel = real_config_data["files"]["solution"][0]
    test_rel = real_config_data["files"]["test"][0]
    example_rel = real_config_data["files"]["example"][0]

    source_stub_path = EXERCISE_DIR / solution_rel
    stub_hash_before = hashlib.sha256(source_stub_path.read_bytes()).hexdigest()

    if not is_unsolved_stub(source_stub_path):
        print("ERROR: Learner stub is not in unsolved state.", file=sys.stderr)
        return 1

    # 1. Validate real configuration
    try:
        real_validation = validate_diamond_config(CONFIG_PATH, EXERCISE_DIR)
    except ConfigValidationError as err:
        print(f"ERROR: Real config failed validation: {err}", file=sys.stderr)
        return 1

    # 2. Test invalid fixtures
    with tempfile.TemporaryDirectory(prefix="r36_t038_fixtures_") as tmp_fixtures:
        fixture_results = test_invalid_fixtures(real_config_data, Path(tmp_fixtures))

    for name, f_info in fixture_results.items():
        if not f_info["failed_as_expected"]:
            print(f"ERROR: Deliberately invalid fixture '{name}' did not fail as expected!", file=sys.stderr)
            return 1

    # 3. Verify named test cases exist
    test_file_content = (EXERCISE_DIR / test_rel).read_text(encoding="utf-8")
    for req_test in REQUIRED_TESTS:
        if f"def {req_test}(" not in test_file_content:
            print(f"ERROR: Required test {req_test} not found in {test_rel}", file=sys.stderr)
            return 1

    # 4. Run reference in temporary scratch copy
    with tempfile.TemporaryDirectory(prefix="r36_t038_run_") as tmp_run:
        scratch_dir = Path(tmp_run) / "diamond"
        shutil.copytree(EXERCISE_DIR, scratch_dir)
        shutil.copy2(scratch_dir / example_rel, scratch_dir / solution_rel)

        cmd = [sys.executable, "-m", "pytest", "-q", test_rel]
        proc = subprocess.run(
            cmd, cwd=scratch_dir, capture_output=True, text=True, check=False
        )

    output = proc.stdout + "\n" + proc.stderr
    match = re.search(r"(\d+)\s+passed", output)
    passed_count = int(match.group(1)) if match else 0

    if proc.returncode != 0 or passed_count == 0:
        print(f"ERROR: Pytest failed: {output}", file=sys.stderr)
        return 1

    stub_hash_after = hashlib.sha256(source_stub_path.read_bytes()).hexdigest()
    if stub_hash_before != stub_hash_after:
        print("ERROR: Learner stub was modified during check!", file=sys.stderr)
        return 1

    evidence = {
        "task": "R36-T038",
        "exercise": "diamond",
        "resolved_paths": {
            "solution": solution_rel,
            "test": test_rel,
            "example": example_rel,
            "config": ".meta/config.json",
            "maintenance_doc": "docs/maintenance/diamond.md",
            "validator_tool": "tools/course_checks/r36-t038.py",
        },
        "tool_versions": {
            "python": sys.version.split()[0],
            "pytest": get_tool_version([sys.executable, "-m", "pytest", "--version"]),
        },
        "real_config_validation": real_validation,
        "invalid_fixtures_tested": fixture_results,
        "required_test_cases": REQUIRED_TESTS,
        "pytest_run": {
            "command": " ".join(cmd),
            "return_code": proc.returncode,
            "passed_count": passed_count,
            "stdout": proc.stdout.strip(),
        },
        "learner_stub_unsolved": is_unsolved_stub(source_stub_path),
        "learner_stub_unchanged": stub_hash_before == stub_hash_after,
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    EVIDENCE_PATH.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")

    print(f"Real config validated: {real_validation['resolved_files']}")
    print(f"Invalid fixtures verified: all 3 failed as expected")
    print(f"Executed tests passed: {passed_count} (exit {proc.returncode})")
    print(f"Required tests verified: {REQUIRED_TESTS}")
    print(f"Learner stub intact and unsolved: True")
    print(f"Evidence saved to: {EVIDENCE_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
