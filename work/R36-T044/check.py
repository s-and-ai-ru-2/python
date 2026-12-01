#!/usr/bin/env python3
"""Automated verification script for Task R36-T044 (series).

Verifies:
- .meta/config.json path resolution
- Isolated temporary exercise copies (including dotfiles)
- Original (origin/main) and refactored (.meta/example.py) references both pass
  all 11 enabled canonical tests via `python3 -m pytest -q`
- Before/after outputs and ValueError messages agree across all 11 canonical cases
- Learner solution (`series.py`) and generated tests (`series_test.py`) remain unchanged
- Evidence saved under work/R36-T044/
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import ast
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python < 3.11 fallback
    import tomli as tomllib  # type: ignore[no-redef]


TASK_ID = "R36-T044"
EXERCISE_REL = Path("exercises/practice/series")
WORK_REL = Path("work/R36-T044")
EXPECTED_TOTAL_TESTS = 11

NAMED_CASES = (
    "test_slices_of_one_from_one",
    "test_slices_of_one_from_two",
    "test_slices_of_two",
)

CANONICAL_CASES = [
    ("7ae7a46a-d992-4c2a-9c15-a112d125ebad", "test_slices_of_one_from_one", ("1", 1), ["1"], None),
    ("3143b71d-f6a5-4221-aeae-619f906244d2", "test_slices_of_one_from_two", ("12", 1), ["1", "2"], None),
    ("dbb68ff5-76c5-4ccd-895a-93dbec6d5805", "test_slices_of_two", ("35", 2), ["35"], None),
    ("19bbea47-c987-4e11-a7d1-e103442adf86", "test_slices_of_two_overlap", ("9142", 2), ["91", "14", "42"], None),
    ("8e17148d-ba0a-4007-a07f-d7f87015d84c", "test_slices_can_include_duplicates", ("777777", 3), ["777", "777", "777", "777"], None),
    ("bd5b085e-f612-4f81-97a8-6314258278b0", "test_slices_of_a_long_series", ("918493904243", 5), ["91849", "18493", "84939", "49390", "93904", "39042", "90424", "04243"], None),
    ("6d235d85-46cf-4fae-9955-14b6efef27cd", "test_slice_length_is_too_large", ("12345", 6), None, "slice length cannot be greater than series length"),
    ("d7957455-346d-4e47-8e4b-87ed1564c6d7", "test_slice_length_is_way_too_large", ("12345", 42), None, "slice length cannot be greater than series length"),
    ("d34004ad-8765-4c09-8ba1-ada8ce776806", "test_slice_length_cannot_be_zero", ("12345", 0), None, "slice length cannot be zero"),
    ("10ab822d-8410-470a-a85d-23fbeb549e54", "test_slice_length_cannot_be_negative", ("123", -1), None, "slice length cannot be negative"),
    ("c7ed0812-0e4b-4bf3-99c4-28cbbfc246a2", "test_empty_series_is_invalid", ("", 1), None, "series cannot be empty"),
]


class CheckError(RuntimeError):
    """Raised when any verification step fails."""


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def find_pytest_python(repo_root: Path) -> tuple[str, str]:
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
            return candidate, (proc.stdout or proc.stderr).strip()

    raise CheckError("pytest is not installed in sys.executable or .venv/bin/python3.")


def run_pytest(pytest_python: str, cwd: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [pytest_python, "-m", "pytest", *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def copy_exercise_isolated(exercise_dir: Path, dest_dir: Path) -> None:
    shutil.copytree(exercise_dir, dest_dir)
    for hidden in (
        dest_dir / ".meta" / "config.json",
        dest_dir / ".meta" / "tests.toml",
        dest_dir / ".meta" / "example.py",
        dest_dir / ".docs" / "instructions.md",
    ):
        if not hidden.is_file():
            raise CheckError(f"Expected hidden file missing in temp copy: {hidden}")


def load_slices(solution_path: Path, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, solution_path)
    if spec is None or spec.loader is None:
        raise CheckError(f"Unable to load {solution_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "slices"):
        raise CheckError(f"{solution_path} does not define `slices`")
    return module.slices


def evaluate_cases(slices_fn) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for uuid, test_name, (series_arg, length_arg), expected_value, expected_error in CANONICAL_CASES:
        if expected_error is None:
            actual = slices_fn(series_arg, length_arg)
            if actual != expected_value:
                raise CheckError(f"{test_name}: expected {expected_value!r}, got {actual!r}")
            results.append(
                {
                    "uuid": uuid,
                    "test_function": test_name,
                    "input": {"series": series_arg, "length": length_arg},
                    "expected": expected_value,
                    "actual": actual,
                }
            )
        else:
            try:
                slices_fn(series_arg, length_arg)
            except ValueError as err:
                msg = err.args[0] if err.args else ""
                if msg != expected_error:
                    raise CheckError(f"{test_name}: expected ValueError({expected_error!r}), got {msg!r}")
                actual_repr = f"ValueError: {msg}"
            else:
                raise CheckError(f"{test_name}: expected ValueError({expected_error!r}), did not raise")
            results.append(
                {
                    "uuid": uuid,
                    "test_function": test_name,
                    "input": {"series": series_arg, "length": length_arg},
                    "expected": f"ValueError: {expected_error}",
                    "actual": actual_repr,
                }
            )
    return results


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    exercise_dir = repo_root / EXERCISE_REL
    config_path = exercise_dir / ".meta" / "config.json"
    tests_toml_path = exercise_dir / ".meta" / "tests.toml"
    work_dir = repo_root / WORK_REL
    work_dir.mkdir(parents=True, exist_ok=True)

    config_data = json.loads(config_path.read_text(encoding="utf-8"))
    files_cfg = config_data["files"]
    solution_rel = Path(files_cfg["solution"][0])
    test_rel = Path(files_cfg["test"][0])
    example_rel = Path(files_cfg["example"][0])

    actual_solution = exercise_dir / solution_rel
    actual_test = exercise_dir / test_rel
    actual_example = exercise_dir / example_rel

    for py_file in (Path(__file__), actual_solution, actual_test, actual_example):
        ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))

    learner_sha_before = sha256_file(actual_solution)
    test_sha_before = sha256_file(actual_test)
    if "pass" not in actual_solution.read_text(encoding="utf-8"):
        raise CheckError(f"Learner stub {actual_solution} appears modified.")

    tests_toml = tomllib.loads(tests_toml_path.read_text(encoding="utf-8"))
    excluded = sum(1 for v in tests_toml.values() if v.get("include") is False)
    if len(tests_toml) != EXPECTED_TOTAL_TESTS or excluded != 0:
        raise CheckError(f"Unexpected canonical counts: total={len(tests_toml)}, excluded={excluded}")

    baseline_proc = subprocess.run(
        ["git", "show", f"origin/main:{(EXERCISE_REL / example_rel).as_posix()}"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if baseline_proc.returncode != 0:
        raise CheckError(f"Failed to read baseline example.py from origin/main: {baseline_proc.stderr}")
    baseline_example_src = baseline_proc.stdout
    refactored_example_src = actual_example.read_text(encoding="utf-8")

    pytest_python, pytest_version = find_pytest_python(repo_root)

    with tempfile.TemporaryDirectory(prefix="r36_t044_") as tmp_str:
        tmp_root = Path(tmp_str)

        # 1. Original reference from origin/main
        before_dir = tmp_root / "before"
        copy_exercise_isolated(exercise_dir, before_dir)
        before_solution = before_dir / solution_rel
        before_solution.write_text(baseline_example_src, encoding="utf-8")

        before_proc = run_pytest(pytest_python, before_dir, ["-q"])
        if before_proc.returncode != 0:
            raise CheckError(f"Original reference failed pytest:\n{before_proc.stdout}\n{before_proc.stderr}")
        before_match = re.search(r"(\d+)\s+passed", before_proc.stdout)
        if not before_match or int(before_match.group(1)) != EXPECTED_TOTAL_TESTS:
            raise CheckError(f"Expected {EXPECTED_TOTAL_TESTS} passed tests (before), got: {before_proc.stdout}")

        before_results = evaluate_cases(load_slices(before_solution, "_before_series"))

        # 2. Refactored reference from working tree
        after_dir = tmp_root / "after"
        copy_exercise_isolated(exercise_dir, after_dir)
        after_solution = after_dir / solution_rel
        after_solution.write_text(refactored_example_src, encoding="utf-8")

        after_proc = run_pytest(pytest_python, after_dir, ["-q"])
        if after_proc.returncode != 0:
            raise CheckError(f"Refactored reference failed pytest:\n{after_proc.stdout}\n{after_proc.stderr}")
        after_match = re.search(r"(\d+)\s+passed", after_proc.stdout)
        if not after_match or int(after_match.group(1)) != EXPECTED_TOTAL_TESTS:
            raise CheckError(f"Expected {EXPECTED_TOTAL_TESTS} passed tests (after), got: {after_proc.stdout}")

        after_verbose = run_pytest(pytest_python, after_dir, ["-v"])
        for named in NAMED_CASES:
            if f"::{named} PASSED" not in after_verbose.stdout:
                raise CheckError(f"Expected {named} to PASS on refactored reference.")

        after_results = evaluate_cases(load_slices(after_solution, "_after_series"))

    if before_results != after_results:
        raise CheckError("Before and after outputs differ!")

    if sha256_file(actual_solution) != learner_sha_before or sha256_file(actual_test) != test_sha_before:
        raise CheckError("Actual learner stub or generated test file was modified!")

    py_ver = subprocess.run([pytest_python, "--version"], capture_output=True, text=True, check=True).stdout.strip()
    git_ver = subprocess.run(["git", "--version"], capture_output=True, text=True, check=True).stdout.strip()

    (work_dir / "tool-versions.txt").write_text(
        f"R36-T044 tool versions\n{py_ver}\n{pytest_version}\n{git_ver}\n",
        encoding="utf-8",
    )
    (work_dir / "pytest_output.txt").write_text(
        f"=== Before (origin/main): {pytest_python} -m pytest -q (rc={before_proc.returncode}) ===\n"
        f"{before_proc.stdout}\n"
        f"=== After (refactored): {pytest_python} -m pytest -q (rc={after_proc.returncode}) ===\n"
        f"{after_proc.stdout}\n"
        f"=== After verbose ===\n"
        f"{after_verbose.stdout}",
        encoding="utf-8",
    )

    report = {
        "task_id": TASK_ID,
        "exercise": "series",
        "canonical_cases": {
            "total": len(tests_toml),
            "included": len(tests_toml) - excluded,
            "excluded": excluded,
        },
        "before_pytest": {"returncode": before_proc.returncode, "passed": int(before_match.group(1))},
        "after_pytest": {"returncode": after_proc.returncode, "passed": int(after_match.group(1))},
        "before_after_identical": before_results == after_results,
        "learner_solution_unchanged": True,
        "generated_tests_unchanged": True,
        "tool_versions": {"python": py_ver, "pytest": pytest_version, "git": git_ver},
        "cases": after_results,
        "status": "passed",
    }
    (work_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(
        f"[{TASK_ID}] PASS: Before and after passed {EXPECTED_TOTAL_TESTS}/{EXPECTED_TOTAL_TESTS} tests "
        f"with identical outputs across all {len(after_results)} canonical cases; learner stub and tests unchanged."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except CheckError as exc:
        print(f"[{TASK_ID}] FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
