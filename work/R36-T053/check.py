#!/usr/bin/env python3
"""Check a deliberate React mutation in disposable exercise copies."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib


EXPECTED_TEST_COUNT = 14
EXPECTED_MUTANT_FAILURE = (
    "test_callbacks_should_not_be_called_if_dependencies_change_but_output_value_doesn_t_change"
)
REQUIRED_ORIGINAL_TESTS = (
    "test_input_cells_have_a_value",
    "test_an_input_cell_s_value_can_be_set",
    "test_compute_cells_calculate_initial_value",
)
MUTATION_FROM = "        self.counter += 1\n"
MUTATION_TO = "        self.counter += 0\n"
SCENARIO_CODE = """import json
from react import ComputeCell, InputCell

source = InputCell(0)
incremented = ComputeCell([source], lambda values: values[0] + 1)
unchanged = ComputeCell([source], lambda values: values[0])
difference = ComputeCell([incremented, unchanged], lambda values: values[0] - values[1])
callbacks = []
difference.add_callback(callbacks.append)
initial_value = difference.value
source.value = 1
print("SCENARIO=" + json.dumps({
    "initial_value": initial_value,
    "final_value": difference.value,
    "callbacks": callbacks,
}, sort_keys=True))
"""


class CheckFailure(Exception):
    """A deterministic check failure without environment-specific details."""


def require(condition, message):
    if not condition:
        raise CheckFailure(message)


def parse_pytest_result(output, test_name):
    test_prefix = re.escape(f"{test_name}::ReactTest::")
    status_lines = re.findall(
        rf"{test_prefix}(\w+) (PASSED|FAILED)", output
    )
    summary = next(
        (
            line.strip("= ")
            for line in reversed(output.splitlines())
            if re.search(r"\b\d+ (?:passed|failed)\b", line)
            and re.search(r"\bin [\d.]+s\b", line)
        ),
        None,
    )
    require(summary is not None, "pytest summary was missing")
    require(status_lines, "pytest collected zero tests")

    def count(status):
        match = re.search(rf"\b(\d+) {status}\b", summary)
        return int(match.group(1)) if match else 0

    return {
        "passed": count("passed"),
        "failed": count("failed"),
        "statuses": {name: status for name, status in status_lines},
        "child_exit_code": None,
    }


def run_pytest(exercise_copy, test_name, env, expected_exit_code):
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-vv", "--color=no", test_name],
        cwd=exercise_copy,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    output = result.stdout + result.stderr
    parsed = parse_pytest_result(output, test_name)
    parsed["child_exit_code"] = result.returncode
    require(
        result.returncode == expected_exit_code,
        "pytest child returned an unexpected exit code",
    )
    require(
        parsed["passed"] + parsed["failed"] == EXPECTED_TEST_COUNT,
        "pytest result count did not match the expected case count",
    )
    require(
        len(parsed["statuses"]) == EXPECTED_TEST_COUNT,
        "pytest did not report every expected test",
    )
    return parsed


def run_scenario(exercise_copy, env):
    result = subprocess.run(
        [sys.executable, "-c", SCENARIO_CODE],
        cwd=exercise_copy,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    require(result.returncode == 0, "scenario child returned a non-zero exit code")
    line = next(
        (line for line in result.stdout.splitlines() if line.startswith("SCENARIO=")),
        None,
    )
    require(line is not None, "scenario result was missing")
    try:
        return json.loads(line.removeprefix("SCENARIO="))
    except json.JSONDecodeError as error:
        raise CheckFailure("scenario result was not valid JSON") from error


def make_exercise_copy(source_exercise, scratch_exercise, solution_name, reference_name):
    shutil.copytree(source_exercise, scratch_exercise)
    reference_copy = scratch_exercise / reference_name
    solution_copy = scratch_exercise / solution_name
    require(reference_copy.is_file(), "configured reference file was missing")
    require(solution_copy.is_file(), "configured solution file was missing")
    shutil.copy2(reference_copy, solution_copy)
    return solution_copy


def main():
    script_path = Path(__file__).resolve()
    repository = script_path.parents[2]
    config_path = repository / "exercises/practice/react/.meta/config.json"
    exercise = config_path.parent.parent
    config = json.loads(config_path.read_text())
    solutions = config["files"]["solution"]
    references = config["files"]["example"]
    tests = config["files"]["test"]
    require(len(solutions) == 1, "exercise must configure exactly one solution file")
    require(len(references) == 1, "exercise must configure exactly one reference file")
    require(len(tests) == 1, "exercise must configure exactly one test file")

    solution_name = solutions[0]
    reference_name = references[0]
    test_name = tests[0]
    original_stub = (exercise / solution_name).read_bytes()
    toml_path = exercise / ".meta/tests.toml"
    cases = tomllib.loads(toml_path.read_text())
    included_count = sum(
        1 for options in cases.values() if options.get("include") is not False
    )
    require(
        included_count == EXPECTED_TEST_COUNT,
        "included TOML cases did not match the expected test count",
    )

    environment = os.environ.copy()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    evidence_path = script_path.parent / "evidence.json"

    with tempfile.TemporaryDirectory(prefix="r36-t053-") as temporary_directory:
        scratch_root = Path(temporary_directory).resolve()
        original_copy = scratch_root / "original" / "react"
        mutant_copy = scratch_root / "mutant" / "react"

        make_exercise_copy(
            exercise, original_copy, solution_name, reference_name
        )
        original_tests = run_pytest(
            original_copy, test_name, environment, expected_exit_code=0
        )
        require(
            original_tests["passed"] == EXPECTED_TEST_COUNT
            and original_tests["failed"] == 0,
            "original result did not equal 14 passed and 0 failed",
        )
        require(
            all(status == "PASSED" for status in original_tests["statuses"].values()),
            "original run included a test that did not pass",
        )
        original_required = {
            test_name: original_tests["statuses"].get(test_name)
            for test_name in REQUIRED_ORIGINAL_TESTS
        }
        require(
            all(status == "PASSED" for status in original_required.values()),
            "a required original test did not pass",
        )
        original_scenario = run_scenario(original_copy, environment)
        require(
            original_scenario
            == {"initial_value": 1, "final_value": 1, "callbacks": []},
            "original scenario did not match stable-state expectations",
        )

        mutant_solution = make_exercise_copy(
            exercise, mutant_copy, solution_name, reference_name
        )
        require(
            mutant_solution.resolve().is_relative_to(scratch_root),
            "mutant target was outside the temporary directory",
        )
        mutant_source = mutant_solution.read_text()
        require(
            mutant_source.count(MUTATION_FROM) == 1,
            "mutation target line did not match exactly once",
        )
        mutant_solution.write_text(mutant_source.replace(MUTATION_FROM, MUTATION_TO))
        require(
            mutant_solution.read_text().count(MUTATION_TO) == 1,
            "mutation was not applied exactly once",
        )

        mutant_tests = run_pytest(
            mutant_copy, test_name, environment, expected_exit_code=1
        )
        mutant_failures = sorted(
            name
            for name, status in mutant_tests["statuses"].items()
            if status == "FAILED"
        )
        require(
            mutant_tests["passed"] == 13 and mutant_tests["failed"] == 1,
            "mutant result did not equal 13 passed and 1 failed",
        )
        require(
            mutant_failures == [EXPECTED_MUTANT_FAILURE],
            "mutant failed a test other than the expected assertion",
        )
        mutant_scenario = run_scenario(mutant_copy, environment)
        require(
            mutant_scenario
            == {"initial_value": 1, "final_value": 1, "callbacks": [2, 1]},
            "mutant scenario did not match observed callback behavior",
        )

        require(
            (exercise / solution_name).read_bytes() == original_stub,
            "learner stub changed during the check",
        )

        evidence = {
            "purpose": "mutation test against a disposable copy of the reference",
            "included_toml_cases": included_count,
            "expected_test_count": EXPECTED_TEST_COUNT,
            "original": {
                "passed": original_tests["passed"],
                "failed": original_tests["failed"],
                "required_tests": original_required,
                "scenario": original_scenario,
            },
            "mutant": {
                "passed": mutant_tests["passed"],
                "failed": mutant_tests["failed"],
                "failed_test": mutant_failures[0],
                "scenario": mutant_scenario,
            },
            "learner_stub_unchanged": True,
        }

    evidence_text = json.dumps(evidence, indent=2, sort_keys=True) + "\n"
    evidence_path.write_text(evidence_text)
    sys.stdout.write(evidence_text)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        message = error.args[0] if isinstance(error, CheckFailure) else type(error).__name__
        print(f"CHECK FAILED: {message}", file=sys.stderr)
        raise SystemExit(1)
