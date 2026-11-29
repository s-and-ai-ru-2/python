#!/usr/bin/env python3
"""Check the Armstrong example against every enabled generated test case."""

import ast
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[2]
WORK = Path(__file__).resolve().parent
EXERCISE = Path("exercises/practice/armstrong-numbers")
CONFIG_REL = EXERCISE / ".meta/config.json"
TESTS_TOML_REL = EXERCISE / ".meta/tests.toml"


def read_configured_cases(test_paths, enabled_count):
    cases = []
    for test_path in test_paths:
        source = (ROOT / test_path).read_text()
        tree = ast.parse(source, filename=str(test_path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            if node.func.attr != "assertIs" or len(node.args) < 2:
                continue
            invocation, expected_node = node.args[:2]
            if not isinstance(invocation, ast.Call) or not isinstance(invocation.func, ast.Name):
                continue
            if invocation.func.id != "is_armstrong_number" or len(invocation.args) != 1:
                continue
            cases.append({
                "test_file": str(test_path),
                "test": next((n.name for n in ast.walk(tree)
                              if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                              and n.lineno <= node.lineno <= n.end_lineno), "unknown"),
                "input": ast.literal_eval(invocation.args[0]),
                "expected": ast.literal_eval(expected_node),
            })
    if len(cases) == 0:
        raise RuntimeError("No enabled test inputs were found; refusing a zero-test run.")
    if len(cases) != enabled_count:
        raise RuntimeError(
            f"Found {len(cases)} test inputs but tests.toml enables {enabled_count}."
        )
    return cases


def evaluate(source, cases):
    namespace = {}
    exec(compile(source, "example.py", "exec"), namespace)
    function = namespace["is_armstrong_number"]
    results = []
    for case in cases:
        actual = function(case["input"])
        results.append({
            **case,
            "actual": actual,
            "matches_expected": actual == case["expected"],
        })
    return results


def count_tests(output):
    counts = re.findall(
        r"(\d+)\s+(?:passed|failed|error|errors|skipped|xfailed|xpassed)",
        output,
    )
    return sum(int(count) for count in counts)


def run_pytest(label, source, configured_files):
    solution_paths = [Path(item) for item in configured_files["solution"]]
    test_paths = [Path(item) for item in configured_files["test"]]
    with tempfile.TemporaryDirectory(prefix=f"r36-t054-{label}-") as scratch_dir:
        scratch = Path(scratch_dir)
        scratch_exercise = scratch / EXERCISE
        shutil.copytree(ROOT / EXERCISE, scratch_exercise)
        for solution_path in solution_paths:
            destination = scratch / solution_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            # The reference is placed only in the disposable scratch tree.
            destination.write_text(source)
        command = ["python3", "-m", "pytest", "-q", *map(str, test_paths)]
        completed = subprocess.run(
            command,
            cwd=scratch,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
            env=os.environ.copy(),
        )
    output = completed.stdout
    tested = count_tests(output)
    print(f"--- {label}: {' '.join(command)} ---")
    print(output, end="" if output.endswith("\n") else "\n")
    print(f"{label} reported test count: {tested}")
    if tested == 0:
        raise RuntimeError(f"{label} pytest reported zero tests.")
    if completed.returncode != 0:
        raise RuntimeError(f"{label} pytest exited with status {completed.returncode}.")
    return {"command": command, "returncode": completed.returncode,
            "test_count": tested, "output": output}


def command_version(command):
    try:
        result = subprocess.run(command, cwd=ROOT, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                check=False)
        return {"command": command, "returncode": result.returncode,
                "output": result.stdout.strip()}
    except OSError as error:
        return {"command": command, "error": str(error)}


def main():
    config = json.loads((ROOT / CONFIG_REL).read_text())
    configured_files = {
        key: [EXERCISE / Path(item) for item in config["files"][key]]
        for key in ("solution", "test", "example")
    }
    test_paths = configured_files["test"]
    example_path = configured_files["example"][0]
    enabled_tests = tomllib.loads((ROOT / TESTS_TOML_REL).read_text())
    enabled_count = sum(
        1 for options in enabled_tests.values()
        if isinstance(options, dict) and options.get("include", True)
    )
    cases = read_configured_cases(test_paths, enabled_count)
    inputs = [{key: case[key] for key in ("test_file", "test", "input", "expected")}
              for case in cases]
    (WORK / "inputs.json").write_text(json.dumps(inputs, indent=2) + "\n")

    before_source = subprocess.run(
        ["git", "show", f"HEAD:{example_path.as_posix()}"],
        cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        check=True,
    ).stdout
    after_source = (ROOT / example_path).read_text()

    before_results = evaluate(before_source, cases)
    after_results = evaluate(after_source, cases)
    results = {"before": before_results, "after": after_results}
    (WORK / "expected_vs_actual.json").write_text(
        json.dumps(results, indent=2) + "\n"
    )
    for label, rows in results.items():
        print(f"--- {label} input / expected / actual ---")
        for row in rows:
            print(f"{row['test']}: input={row['input']!r}, "
                  f"expected={row['expected']!r}, actual={row['actual']!r}")
        if not all(row["matches_expected"] for row in rows):
            raise AssertionError(f"{label} reference disagreed with enabled expected values.")

    versions = {
        "python": command_version(["python3", "--version"]),
        "pytest": command_version(["python3", "-m", "pytest", "--version"]),
        "pytest_subtests": command_version([
            "python3", "-c",
            "import importlib.metadata as m; print(m.version('pytest-subtests'))",
        ]),
        "git": command_version(["git", "--version"]),
        "configlet": shutil.which("configlet"),
    }
    (WORK / "tool_versions.json").write_text(json.dumps(versions, indent=2) + "\n")
    print("--- tool versions ---")
    print(json.dumps(versions, indent=2))

    phase_results = {}
    for label, source in (("before", before_source), ("after", after_source)):
        phase_results[label] = run_pytest(label, source, configured_files)
    (WORK / "pytest_results.json").write_text(
        json.dumps(phase_results, indent=2) + "\n"
    )
    if phase_results["before"]["test_count"] != enabled_count:
        raise RuntimeError("Before run did not execute every enabled case.")
    if phase_results["after"]["test_count"] != enabled_count:
        raise RuntimeError("After run did not execute every enabled case.")
    if before_results != after_results:
        raise AssertionError("Before and after reference results differ.")
    print(f"PASS: before and after each passed all {enabled_count} enabled cases.")


if __name__ == "__main__":
    main()
