#!/usr/bin/env python3
"""Run the focused resistor-color generation and learner-example check."""

import ast
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


TASK_DIR = Path(__file__).resolve().parent
REPO_ROOT = TASK_DIR.parents[1]
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "resistor-color"
CONFIG_PATH = EXERCISE_DIR / ".meta" / "config.json"
EVIDENCE_PATH = TASK_DIR / "evidence.json"
TOOL_PATH = REPO_ROOT / "tools" / "course_checks" / "r36-t052.py"
EXPECTED_COUNT = 4
REQUIRED_TEST_NAMES = {"test_black", "test_white", "test_orange"}
EXPECTED_STUB_FUNCTIONS = {"color_code", "colors"}


def fail(message):
    raise AssertionError(message)


def load_configured_files(config):
    files = config["files"]
    if len(files["solution"]) != 1 or len(files["example"]) != 1:
        fail("expected exactly one configured solution and example file")
    if len(files["test"]) != 1:
        fail("expected exactly one configured test file")
    return (
        Path(files["solution"][0]),
        Path(files["example"][0]),
        Path(files["test"][0]),
    )


def is_unsolved_stub(source):
    tree = ast.parse(source.decode("utf-8"))
    functions = {
        node.name: node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    if set(functions) != EXPECTED_STUB_FUNCTIONS:
        return False
    for function in functions.values():
        body = function.body[:]
        if body and isinstance(body[0], ast.Expr) and isinstance(
            body[0].value, (ast.Str, ast.Constant)
        ) and isinstance(getattr(body[0].value, "value", None), str):
            body = body[1:]
        if len(body) != 1:
            return False
        statement = body[0]
        if isinstance(statement, ast.Pass):
            continue
        if (
            isinstance(statement, ast.Raise)
            and isinstance(statement.exc, ast.Call)
            and isinstance(statement.exc.func, ast.Name)
            and statement.exc.func.id == "NotImplementedError"
        ):
            continue
        return False
    return True


def run_generation_tool(generated_output, existing_commit):
    command = [
        sys.executable,
        str(TOOL_PATH),
        "--generated-output",
        str(generated_output),
    ]
    if existing_commit:
        command.extend(["--spec-commit", existing_commit])
    result = subprocess.run(
        command,
        cwd=REPO_ROOT,
        env=os.environ.copy(),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.stdout:
        lines = result.stdout.splitlines()
        if result.returncode == 0:
            for line in lines[:-1]:
                print(line)
            return json.loads(lines[-1])
        print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)
    if result.returncode:
        raise SystemExit(result.returncode)
    fail("generation tool did not return its deterministic summary")


def pytest_names(report_path):
    root = ET.parse(report_path).getroot()
    return [case.attrib.get("name", "") for case in root.findall(".//testcase")]


def run_example_tests(config, generated_test, original_stub):
    solution_relative, example_relative, test_relative = load_configured_files(config)
    if not is_unsolved_stub(original_stub):
        fail("learner stub is not in its expected unsolved state")

    with tempfile.TemporaryDirectory(prefix="r36-t052-exercise-") as temporary:
        scratch = Path(temporary)
        scratch_exercise = scratch / EXERCISE_DIR.name
        # copytree preserves the exercise's dotfiles, including .meta/config.json.
        shutil.copytree(EXERCISE_DIR, scratch_exercise)
        generated_test_path = scratch_exercise / test_relative
        generated_test_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(generated_test, generated_test_path)

        reference_path = scratch_exercise / example_relative
        solution_path = scratch_exercise / solution_relative
        solution_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(reference_path, solution_path)
        if solution_path.read_bytes() != reference_path.read_bytes():
            fail("configured example was not copied into the scratch solution file")

        report = scratch / "pytest-results.xml"
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                f"--junitxml={report}",
            ],
            cwd=scratch_exercise,
            env=os.environ.copy(),
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            output = (result.stdout + result.stderr).replace(str(scratch), "<temporary>")
            print(output, end="", file=sys.stderr)
            raise SystemExit(result.returncode)
        if not report.is_file():
            fail("pytest did not create a test report; zero tests may have run")
        names = pytest_names(report)
        count = len(names)
        print(f"pytest test count: {count} (expected {EXPECTED_COUNT})")
        if count == 0:
            fail("pytest ran zero tests")
        if count != EXPECTED_COUNT:
            fail(f"pytest ran {count} tests; expected {EXPECTED_COUNT}")
        if not REQUIRED_TEST_NAMES.issubset(set(names)):
            fail(f"required tests did not run: {sorted(REQUIRED_TEST_NAMES - set(names))}")
        if set(names) != set(config["expected_test_names"]):
            fail("pytest did not run exactly the generated test methods")
    return count, sorted(names)


def main():
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    solution_relative, _, _ = load_configured_files(config)
    source_stub_path = EXERCISE_DIR / solution_relative
    stub_before = source_stub_path.read_bytes()
    if not is_unsolved_stub(stub_before):
        fail("learner stub is not in its expected unsolved state")

    previous_evidence = None
    if EVIDENCE_PATH.is_file():
        previous_evidence = json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))
    expected_commit = (
        previous_evidence.get("specifications_commit") if previous_evidence else None
    )

    with tempfile.TemporaryDirectory(prefix="r36-t052-") as temporary:
        temporary_root = Path(temporary)
        generated_output = temporary_root / "resistor_color_test.py"
        generation = run_generation_tool(generated_output, expected_commit)
        config["expected_test_names"] = generation["generated_test_names"]
        if generation["included_case_count"] != EXPECTED_COUNT:
            fail("tests.toml included-case count is not four")
        if generation["generated_test_count"] != EXPECTED_COUNT:
            fail("generated test count is not four")
        count, names = run_example_tests(config, generated_output, stub_before)

    stub_after = source_stub_path.read_bytes()
    if stub_after != stub_before:
        fail("learner stub changed during the scratch check")
    if not is_unsolved_stub(stub_after):
        fail("learner stub is no longer unsolved")

    evidence = {
        **generation,
        "pytest_count": count,
        "pytest_names": names,
        "learner_stub_unchanged": True,
        "learner_stub_unsolved": True,
    }
    if previous_evidence is not None and previous_evidence != evidence:
        fail("deterministic evidence differs from the previous successful run")
    EVIDENCE_PATH.write_text(
        json.dumps(evidence, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print("learner stub: unchanged and unsolved")
    print(f"specifications commit: {generation['specifications_commit']}")
    print("saved deterministic evidence: work/R36-T052/evidence.json")


if __name__ == "__main__":
    try:
        main()
    except (AssertionError, OSError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
