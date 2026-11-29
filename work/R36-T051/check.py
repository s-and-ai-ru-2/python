#!/usr/bin/env python3
"""Verify the Leap example against its configured tests in an isolated copy."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib


ROOT = Path(__file__).resolve().parents[2]
WORK_DIR = Path(__file__).resolve().parent
EXERCISE_RELATIVE = Path("exercises/practice/leap")
TESTS_RELATIVE = EXERCISE_RELATIVE / ".meta/tests.toml"
CONFIG_RELATIVE = EXERCISE_RELATIVE / ".meta/config.json"
REQUIRED_COMMENT_UUIDS = {
    "6466b30d-519c-438e-935d-388224ab5223",
    "ac227e82-ee82-4a09-9eb6-4f84331ffdb0",
    "4fe9b84c-8e65-489e-970b-856d60b8b78e",
}
EXPECTED_TEST_COUNT = 9


def run(command, *, cwd=None):
    """Run a command and capture both output streams."""
    return subprocess.run(
        command,
        cwd=cwd,
        check=False,
        capture_output=True,
        text=True,
        env=os.environ.copy(),
    )


def parse_test_count(output):
    """Return pytest's total reported test count, or zero if none is reported."""
    summaries = re.findall(
        r"(?m)^\s*((?:\d+\s+(?:passed|failed|error|skipped|xfailed|xpassed|deselected)(?:,?\s*)?)+)",
        output,
    )
    if not summaries:
        return 0
    return sum(int(count) for count in re.findall(r"(\d+)\s+\w+", summaries[-1]))


def case_inclusion(data):
    return {uuid: case.get("include", True) for uuid, case in data.items()}


def normalize_output(output, scratch_path):
    """Remove elapsed times and temporary paths from saved pytest output."""
    output = output.replace(str(scratch_path), "<scratch-exercise>")
    return re.sub(r"\bin \d+(?:\.\d+)?s\b", "in <duration>", output)


def parse_test_cases(source):
    pattern = (
        r"def (test_\w+)\(self\):\s+"
        r"self\.assertIs\(leap_year\((\d+)\), (True|False)\)"
    )
    return [
        {"test": name, "year": int(year), "expected": expected == "True"}
        for name, year, expected in re.findall(pattern, source)
    ]


def main():
    errors = []
    exercise = ROOT / EXERCISE_RELATIVE
    tests_path = ROOT / TESTS_RELATIVE
    config_path = ROOT / CONFIG_RELATIVE
    current_tests = tomllib.loads(tests_path.read_text(encoding="utf-8"))

    baseline_result = run(
        ["git", "show", f"HEAD~1:{TESTS_RELATIVE.as_posix()}"], cwd=ROOT
    )
    if baseline_result.returncode:
        errors.append("Could not read baseline tests.toml with git show HEAD~1.")
        baseline_tests = {}
    else:
        baseline_tests = tomllib.loads(baseline_result.stdout)

    baseline_inclusion = case_inclusion(baseline_tests)
    current_inclusion = case_inclusion(current_tests)
    baseline_counts = {
        "included": sum(baseline_inclusion.values()),
        "excluded": sum(not included for included in baseline_inclusion.values()),
    }
    if current_inclusion != baseline_inclusion:
        errors.append("The effective include/exclude values differ from the HEAD~1 baseline.")

    baseline_comment_uuids = {
        uuid for uuid, case in baseline_tests.items() if "comment" in case
    }
    current_comment_uuids = {
        uuid for uuid, case in current_tests.items() if "comment" in case
    }
    added_comment_uuids = current_comment_uuids - baseline_comment_uuids
    removed_comment_uuids = baseline_comment_uuids - current_comment_uuids
    if added_comment_uuids != REQUIRED_COMMENT_UUIDS:
        errors.append("Only the three approved UUIDs may gain comment keys.")
    if removed_comment_uuids:
        errors.append("A pre-existing comment key was removed.")
    if current_comment_uuids != REQUIRED_COMMENT_UUIDS:
        errors.append("Comment keys must exist on exactly the three approved UUIDs.")

    for uuid in sorted(REQUIRED_COMMENT_UUIDS):
        comment = current_tests.get(uuid, {}).get("comment")
        if not isinstance(comment, str) or not comment.strip():
            errors.append(f"Missing non-empty comment key for UUID {uuid}.")

    config = json.loads(config_path.read_text(encoding="utf-8"))
    files = config["files"]
    solution_paths = files["solution"]
    test_paths = files["test"]
    example_paths = files["example"]
    if len(solution_paths) != len(example_paths):
        errors.append("Configured solution and example path counts do not match.")

    python_version = run(["python3", "--version"])
    pytest_version = run(["python3", "-m", "pytest", "--version"])
    versions_text = (
        f"python3 --version (exit {python_version.returncode}):\n"
        f"{python_version.stdout}{python_version.stderr}"
        f"python3 -m pytest --version (exit {pytest_version.returncode}):\n"
        f"{pytest_version.stdout}{pytest_version.stderr}"
    )

    test_cases = []
    for test_relative in test_paths:
        test_source = (exercise / test_relative).read_text(encoding="utf-8")
        test_cases.extend(parse_test_cases(test_source))
    if len(test_cases) != EXPECTED_TEST_COUNT:
        errors.append(f"Expected {EXPECTED_TEST_COUNT} parsed test inputs, got {len(test_cases)}.")

    inputs = {
        "exercise": EXERCISE_RELATIVE.as_posix(),
        "config_path": CONFIG_RELATIVE.as_posix(),
        "solution_paths": solution_paths,
        "test_paths": test_paths,
        "example_paths": example_paths,
        "expected_test_count": EXPECTED_TEST_COUNT,
        "required_comment_uuids": sorted(REQUIRED_COMMENT_UUIDS),
        "included_excluded_counts_from_HEAD_tilde_1": baseline_counts,
        "current_included_excluded_counts": {
            "included": sum(current_inclusion.values()),
            "excluded": sum(not included for included in current_inclusion.values()),
        },
        "effective_include_values_match_HEAD_tilde_1": current_inclusion == baseline_inclusion,
        "baseline_comment_uuids": sorted(baseline_comment_uuids),
        "current_comment_uuids": sorted(current_comment_uuids),
        "added_comment_uuids": sorted(added_comment_uuids),
        "removed_comment_uuids": sorted(removed_comment_uuids),
        "test_inputs_and_expected_values": test_cases,
    }

    test_result = None
    test_count = 0
    if len(solution_paths) == len(example_paths) and test_paths:
        with tempfile.TemporaryDirectory(prefix=".leap-check-", dir=WORK_DIR) as temp:
            scratch_exercise = Path(temp) / "leap"
            shutil.copytree(exercise, scratch_exercise, dirs_exist_ok=True)

            for solution_relative, example_relative in zip(solution_paths, example_paths):
                solution_destination = scratch_exercise / solution_relative
                example_source = scratch_exercise / example_relative
                solution_destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(example_source, solution_destination)

            test_result = run(
                ["python3", "-m", "pytest", "-q"], cwd=scratch_exercise
            )
            normalized_stdout = normalize_output(test_result.stdout, scratch_exercise)
            normalized_stderr = normalize_output(test_result.stderr, scratch_exercise)
            test_count = parse_test_count(normalized_stdout + normalized_stderr)

    if test_result is None:
        errors.append("Could not run pytest because exercise paths were invalid.")
        actual = {"returncode": None, "stdout": "", "stderr": "", "test_count": 0}
    else:
        actual = {
            "command": "python3 -m pytest -q",
            "returncode": test_result.returncode,
            "stdout": normalized_stdout,
            "stderr": normalized_stderr,
            "test_count": test_count,
        }
        if test_count == 0:
            errors.append("Pytest reported zero tests.")
        if test_count != EXPECTED_TEST_COUNT:
            errors.append(
                f"Expected {EXPECTED_TEST_COUNT} tests, but pytest reported {test_count}."
            )
        if test_result.returncode != 0:
            errors.append(f"Pytest exited with status {test_result.returncode}.")

    if python_version.returncode or pytest_version.returncode:
        errors.append("Could not determine Python and pytest versions.")

    result_data = {
        "expected": {
            "test_count": EXPECTED_TEST_COUNT,
            "pytest_exit_code": 0,
            "required_comments_present": True,
            "include_values_match_HEAD_tilde_1": True,
            "comments_match_baseline_plus_three": True,
        },
        "actual": actual,
        "checks": {
            "required_comments_present": not any(
                error.startswith("Missing non-empty comment key") for error in errors
            ),
            "include_values_match_HEAD_tilde_1": current_inclusion == baseline_inclusion,
            "comments_match_baseline_plus_three": (
                added_comment_uuids == REQUIRED_COMMENT_UUIDS
                and not removed_comment_uuids
                and current_comment_uuids == REQUIRED_COMMENT_UUIDS
                and all(
                    isinstance(current_tests.get(uuid, {}).get("comment"), str)
                    and current_tests[uuid]["comment"].strip()
                    for uuid in REQUIRED_COMMENT_UUIDS
                )
            ),
            "test_count": test_count,
        },
        "errors": errors,
    }

    WORK_DIR.mkdir(parents=True, exist_ok=True)
    (WORK_DIR / "check-inputs.json").write_text(
        json.dumps(inputs, indent=2) + "\n", encoding="utf-8"
    )
    (WORK_DIR / "check-results.json").write_text(
        json.dumps(result_data, indent=2) + "\n", encoding="utf-8"
    )
    (WORK_DIR / "tool-versions.txt").write_text(versions_text, encoding="utf-8")

    print(f"HEAD~1 baseline tests.toml: {baseline_counts['included']} included, "
          f"{baseline_counts['excluded']} excluded")
    print(f"Pytest test count: {test_count} (expected {EXPECTED_TEST_COUNT})")
    print(f"Comment keys: added {len(added_comment_uuids)} approved UUIDs; "
          f"removed {len(removed_comment_uuids)} baseline UUIDs")
    if test_result is not None:
        print(normalized_stdout, end="")
        if normalized_stderr:
            print(normalized_stderr, end="")
    print(f"Inputs: {WORK_DIR / 'check-inputs.json'}")
    print(f"Expected vs actual: {WORK_DIR / 'check-results.json'}")
    print(f"Tool versions: {WORK_DIR / 'tool-versions.txt'}")
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    print("All Leap checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
