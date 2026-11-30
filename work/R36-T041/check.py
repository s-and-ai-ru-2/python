#!/usr/bin/env python3
"""Automated verification script for Task R36-T041 (resistor-color-expert).

Validates:
- .meta/config.json path resolution
- Isolated temporary exercise copy (including hidden files/directories)
- Reference substitution only in the temporary copy (learner stub untouched)
- Python syntax and pytest collection/execution (`python3 -m pytest -q`)
- .meta/tests.toml schema, counts before/after, and rationales for target UUIDs
- Mapping of all 10 canonical UUIDs to Python tests + 2 Python-only tests
- Evidence artifacts written under work/R36-T041/
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python < 3.11 fallback
    import tomli as tomllib  # type: ignore[no-redef]


TASK_ID = "R36-T041"
EXERCISE_REL = Path("exercises/practice/resistor-color-expert")
DOC_REL = Path("docs/maintenance/resistor-color-expert.md")
WORK_REL = Path("work/R36-T041")

TARGET_UUIDS = {
    "8c4f9fb6-d477-4250-bc57-b325d2be226f": "test_orange_orange_black_and_red",
    "d1d4a769-9210-43cc-9a14-6af6ce4c0b00": "test_blue_grey_brown_and_violet",
    "6af91bc3-8275-4c38-920a-185d30feb5f3": "test_red_black_red_and_green",
}

CANONICAL_TO_PYTHON_TEST = [
    ("8c4f9fb6-d477-4250-bc57-b325d2be226f", "test_orange_orange_black_and_red"),
    ("d1d4a769-9210-43cc-9a14-6af6ce4c0b00", "test_blue_grey_brown_and_violet"),
    ("6af91bc3-8275-4c38-920a-185d30feb5f3", "test_red_black_red_and_green"),
    ("9c4630bf-0dda-4212-baca-2f5111530b4d", "test_green_brown_orange_and_grey"),
    ("5880ddf1-0dc6-4bd0-b9de-5626117cd2c7", "test_one_black_band"),
    ("a5cfda34-3c02-4bda-b183-726791fb43b2", "test_orange_orange_yellow_black_and_brown"),
    ("4f0ad96c-cdab-4c84-95dd-7074e889e001", "test_red_green_yellow_yellow_and_brown"),
    ("48c66841-208c-46a7-8992-1e84a2eda9e2", "test_blue_grey_white_brown_and_brown"),
    ("4f3aeb0c-fd9d-4cbd-b204-554e61978f73", "test_violet_orange_red_and_grey"),
    ("1ae3a17f-8bc0-449c-9831-fddfd2d91c5d", "test_brown_red_orange_green_and_blue"),
]

ALLOWED_TOML_KEYS = {"description", "include", "comment", "reimplements"}


class CheckError(RuntimeError):
    """Raised when any verification step fails."""


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def find_pytest_python(repo_root: Path) -> tuple[str, str]:
    """Return (python_executable, pytest_version_output) that has pytest installed."""
    candidates = [sys.executable]
    venv_python = repo_root / ".venv" / "bin" / "python3"
    if venv_python.exists() and str(venv_python) != sys.executable:
        candidates.append(str(venv_python))

    for candidate in candidates:
        proc = subprocess.run(
            [candidate, "-m", "pytest", "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            version_text = (proc.stdout or proc.stderr).strip()
            return candidate, version_text

    raise CheckError(
        "pytest is not installed in sys.executable or .venv/bin/python3; "
        "cannot run automated exercise verification."
    )


def count_toml_entries(data: dict[str, Any]) -> dict[str, int]:
    total = len(data)
    excluded = sum(1 for entry in data.values() if entry.get("include") is False)
    included = total - excluded
    return {"total": total, "included": included, "excluded": excluded}


def load_baseline_tests_toml(repo_root: Path, tests_toml_rel: Path) -> tuple[str, dict[str, Any]]:
    """Load pre-change tests.toml from git (`main` if available, else `HEAD`)."""
    for ref in ("main", "HEAD"):
        proc = subprocess.run(
            ["git", "show", f"{ref}:{tests_toml_rel.as_posix()}"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return ref, tomllib.loads(proc.stdout)
    raise CheckError(f"Unable to read baseline {tests_toml_rel} from git history (`main` or `HEAD`).")


def parse_python_test_cases(test_file: Path) -> list[dict[str, Any]]:
    """Extract test method names, inputs, and expected outputs via AST."""
    tree = ast.parse(test_file.read_text(encoding="utf-8"), filename=str(test_file))
    cases: list[dict[str, Any]] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name.startswith("test_"):
                    test_input = None
                    expected_output = None
                    for stmt in ast.walk(item):
                        if (
                            isinstance(stmt, ast.Call)
                            and isinstance(stmt.func, ast.Attribute)
                            and stmt.func.attr == "assertEqual"
                            and len(stmt.args) >= 2
                        ):
                            call_arg, expected_arg = stmt.args[0], stmt.args[1]
                            if isinstance(call_arg, ast.Call) and call_arg.args:
                                test_input = ast.literal_eval(call_arg.args[0])
                            expected_output = ast.literal_eval(expected_arg)
                    cases.append(
                        {
                            "test_function": item.name,
                            "input": test_input,
                            "expected": expected_output,
                        }
                    )
    return cases


def evaluate_reference_cases(temp_solution: Path, test_cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Import the substituted reference solution in the temp copy and record actual outputs."""
    spec = importlib.util.spec_from_file_location("_temp_resistor_color_expert", temp_solution)
    if spec is None or spec.loader is None:
        raise CheckError(f"Failed to load temporary solution module from {temp_solution}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "resistor_label"):
        raise CheckError("Substituted reference solution does not define `resistor_label`.")

    results: list[dict[str, Any]] = []
    for case in test_cases:
        actual = module.resistor_label(case["input"])
        passed = actual == case["expected"]
        if not passed:
            raise CheckError(
                f"Reference mismatch for {case['test_function']}: "
                f"expected {case['expected']!r}, got {actual!r}"
            )
        results.append(
            {
                "test_function": case["test_function"],
                "input": case["input"],
                "expected": case["expected"],
                "actual": actual,
                "passed": passed,
            }
        )
    return results


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    exercise_dir = repo_root / EXERCISE_REL
    config_path = exercise_dir / ".meta" / "config.json"
    tests_toml_path = exercise_dir / ".meta" / "tests.toml"
    doc_path = repo_root / DOC_REL
    work_dir = repo_root / WORK_REL
    work_dir.mkdir(parents=True, exist_ok=True)

    if not config_path.is_file():
        raise CheckError(f"Missing exercise config file: {config_path}")
    if not tests_toml_path.is_file():
        raise CheckError(f"Missing tests.toml file: {tests_toml_path}")
    if not doc_path.is_file():
        raise CheckError(f"Missing maintenance documentation: {doc_path}")

    config_data = json.loads(config_path.read_text(encoding="utf-8"))
    files_cfg = config_data.get("files", {})
    solution_rel_list = files_cfg.get("solution", [])
    test_rel_list = files_cfg.get("test", [])
    example_rel_list = files_cfg.get("example", [])
    if not (solution_rel_list and test_rel_list and example_rel_list):
        raise CheckError(f"Incomplete 'files' configuration in {config_path}: {files_cfg}")

    solution_rel = Path(solution_rel_list[0])
    test_rel = Path(test_rel_list[0])
    example_rel = Path(example_rel_list[0])

    actual_solution = exercise_dir / solution_rel
    actual_test = exercise_dir / test_rel
    actual_example = exercise_dir / example_rel

    for p in (actual_solution, actual_test, actual_example):
        if not p.is_file():
            raise CheckError(f"Configured file not found: {p}")

    # Record learner solution digest before any work.
    learner_sha_before = sha256_file(actual_solution)
    learner_text_before = actual_solution.read_text(encoding="utf-8")
    if "pass" not in learner_text_before or "COLORS_TOLERANCE" in learner_text_before:
        raise CheckError(f"Actual learner solution {actual_solution} does not appear to be the untouched stub.")

    # Check Python syntax on key Python files.
    for py_file in (Path(__file__), actual_solution, actual_test, actual_example):
        py_compile.compile(str(py_file), doraise=True)

    # Parse and validate tests.toml (before and after).
    baseline_ref, baseline_toml = load_baseline_tests_toml(repo_root, EXERCISE_REL / ".meta" / "tests.toml")
    current_toml = tomllib.loads(tests_toml_path.read_text(encoding="utf-8"))

    counts_before = count_toml_entries(baseline_toml)
    counts_after = count_toml_entries(current_toml)

    if counts_after["total"] != 10 or counts_after["included"] != 10 or counts_after["excluded"] != 0:
        raise CheckError(
            f"Unexpected canonical counts in {tests_toml_path}: {counts_after} "
            "(expected total=10, included=10, excluded=0)."
        )

    for uuid, entry in current_toml.items():
        if not isinstance(entry, dict):
            raise CheckError(f"TOML entry [{uuid}] must be a table.")
        unknown_keys = set(entry.keys()) - ALLOWED_TOML_KEYS
        if unknown_keys:
            raise CheckError(f"Unsupported TOML keys in [{uuid}]: {sorted(unknown_keys)}")
        if "description" not in entry or not str(entry["description"]).strip():
            raise CheckError(f"Missing description in [{uuid}]")

    for target_uuid, expected_test_name in TARGET_UUIDS.items():
        if target_uuid not in current_toml:
            raise CheckError(f"Missing target UUID in tests.toml: {target_uuid}")
        comment = current_toml[target_uuid].get("comment", "")
        if not isinstance(comment, str) or not comment.strip():
            raise CheckError(f"Target UUID [{target_uuid}] is missing a non-empty 'comment' rationale.")
        if expected_test_name not in comment:
            raise CheckError(
                f"Target UUID [{target_uuid}] comment must name Python test {expected_test_name!r}."
            )

    # Verify maintenance doc covers all 10 UUIDs and test functions.
    doc_text = doc_path.read_text(encoding="utf-8")
    for uuid, test_name in CANONICAL_TO_PYTHON_TEST:
        if uuid not in doc_text:
            raise CheckError(f"Maintenance doc {doc_path} is missing UUID {uuid}.")
        if test_name not in doc_text:
            raise CheckError(f"Maintenance doc {doc_path} is missing Python test {test_name}.")

    # Parse Python test suite and verify mapping.
    parsed_cases = parse_python_test_cases(actual_test)
    python_test_names = [case["test_function"] for case in parsed_cases]
    canonical_test_names = [test_name for _, test_name in CANONICAL_TO_PYTHON_TEST]

    for uuid, test_name in CANONICAL_TO_PYTHON_TEST:
        if uuid not in current_toml:
            raise CheckError(f"Canonical UUID missing from tests.toml: {uuid}")
        if test_name not in python_test_names:
            raise CheckError(f"Mapped Python test {test_name} missing from {actual_test}")

    extra_python_tests = [name for name in python_test_names if name not in canonical_test_names]

    pytest_python, pytest_version = find_pytest_python(repo_root)

    # Create isolated temporary copy including hidden files/directories and substitute reference only there.
    with tempfile.TemporaryDirectory(prefix="r36_t041_") as tmp_dir_str:
        temp_exercise_dir = Path(tmp_dir_str) / "resistor-color-expert"
        shutil.copytree(exercise_dir, temp_exercise_dir)

        for expected_hidden in (
            temp_exercise_dir / ".meta" / "config.json",
            temp_exercise_dir / ".meta" / "tests.toml",
            temp_exercise_dir / ".meta" / "example.py",
            temp_exercise_dir / ".docs" / "instructions.md",
        ):
            if not expected_hidden.is_file():
                raise CheckError(f"Hidden file was not copied into temporary directory: {expected_hidden}")

        temp_solution = temp_exercise_dir / solution_rel
        temp_example = temp_exercise_dir / example_rel
        shutil.copy2(temp_example, temp_solution)

        pytest_proc = subprocess.run(
            [pytest_python, "-m", "pytest", "-q"],
            cwd=temp_exercise_dir,
            capture_output=True,
            text=True,
            check=False,
        )
        if pytest_proc.returncode != 0:
            raise CheckError(
                f"pytest failed with exit code {pytest_proc.returncode}:\n"
                f"STDOUT:\n{pytest_proc.stdout}\nSTDERR:\n{pytest_proc.stderr}"
            )

        passed_match = re.search(r"(\d+)\s+passed", pytest_proc.stdout)
        if not passed_match:
            raise CheckError(f"Could not determine passed test count from pytest output:\n{pytest_proc.stdout}")
        passed_count = int(passed_match.group(1))
        if passed_count < 1:
            raise CheckError("Zero tests were collected/passed by pytest.")
        if passed_count != len(parsed_cases):
            raise CheckError(
                f"Expected {len(parsed_cases)} tests to pass, but pytest reported {passed_count} passed."
            )

        case_results = evaluate_reference_cases(temp_solution, parsed_cases)

    # Confirm actual learner solution remained untouched.
    learner_sha_after = sha256_file(actual_solution)
    if learner_sha_before != learner_sha_after:
        raise CheckError("Actual learner solution changed during verification!")

    # Gather tool versions.
    git_version = subprocess.run(["git", "--version"], capture_output=True, text=True, check=True).stdout.strip()
    pytest_python_version = subprocess.run(
        [pytest_python, "--version"], capture_output=True, text=True, check=True
    ).stdout.strip()
    configlet_path = repo_root / "bin" / "configlet"
    configlet_version = None
    if configlet_path.is_file():
        cfg_proc = subprocess.run(
            [str(configlet_path), "--version"], capture_output=True, text=True, check=False
        )
        if cfg_proc.returncode == 0:
            configlet_version = cfg_proc.stdout.strip()

    # Save evidence files under work/R36-T041/.
    (work_dir / "pytest_output.txt").write_text(
        f"$ {pytest_python} -m pytest -q\n"
        f"returncode: {pytest_proc.returncode}\n\n"
        f"{pytest_proc.stdout}",
        encoding="utf-8",
    )

    uuid_by_test = {test_name: uuid for uuid, test_name in CANONICAL_TO_PYTHON_TEST}
    enriched_cases = []
    for res in case_results:
        uuid = uuid_by_test.get(res["test_function"])
        enriched_cases.append(
            {
                "canonical_uuid": uuid,
                "canonical_description": current_toml[uuid]["description"] if uuid else None,
                "source": "canonical" if uuid else "python-track-addition",
                **res,
            }
        )

    report = {
        "task_id": TASK_ID,
        "exercise": EXERCISE_REL.as_posix(),
        "config_paths": {
            "solution": solution_rel.as_posix(),
            "test": test_rel.as_posix(),
            "example": example_rel.as_posix(),
        },
        "canonical_counts": {
            "baseline_ref": baseline_ref,
            "before": counts_before,
            "after": counts_after,
        },
        "python_tests": {
            "total_collected_and_passed": passed_count,
            "canonical_mapped": len(CANONICAL_TO_PYTHON_TEST),
            "python_only_additions": extra_python_tests,
        },
        "target_uuid_rationales": {
            uuid: {
                "test_function": TARGET_UUIDS[uuid],
                "description": current_toml[uuid]["description"],
                "comment": current_toml[uuid]["comment"],
            }
            for uuid in TARGET_UUIDS
        },
        "learner_stub_check": {
            "path": actual_solution.relative_to(repo_root).as_posix(),
            "sha256_before": learner_sha_before,
            "sha256_after": learner_sha_after,
            "unchanged": learner_sha_before == learner_sha_after,
        },
        "pytest": {
            "command": f"{pytest_python} -m pytest -q",
            "returncode": pytest_proc.returncode,
            "passed": passed_count,
        },
        "tool_versions": {
            "script_python": sys.version.split()[0],
            "pytest_python": pytest_python_version,
            "pytest": pytest_version,
            "git": git_version,
            "configlet": configlet_version,
        },
        "test_cases": enriched_cases,
    }
    (work_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(
        f"[{TASK_ID}] PASS: {passed_count}/{len(parsed_cases)} pytest cases passed in isolated temp copy; "
        f"canonical counts before={counts_before} after={counts_after}; "
        f"learner stub unchanged ({learner_sha_after[:12]})."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except CheckError as exc:
        print(f"[{TASK_ID}] FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
