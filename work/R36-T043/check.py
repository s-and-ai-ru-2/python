#!/usr/bin/env python3
"""Automated verification script for Task R36-T043 (bottle-song).

Verifies:
- .meta/config.json path resolution
- Isolated temporary exercise copies (including dotfiles)
- Original reference passes all 7 tests via `python3 -m pytest -q`
- Mutant (`number -1 == 1` -> `number == 1`) fails `test_verse_with_2_bottles`
  for `recite(start=2)` while `test_first_generic_verse` and
  `test_last_generic_verse` still pass
- Learner solution and generated tests remain untouched
- Evidence artifacts saved under work/R36-T043/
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


TASK_ID = "R36-T043"
EXERCISE_REL = Path("exercises/practice/bottle-song")
DOC_REL = Path("docs/maintenance/bottle-song.md")
HINTS_REL = EXERCISE_REL / ".docs" / "hints.md"
WORK_REL = Path("work/R36-T043")

ORIGINAL_CONDITION = "if number -1 == 1:"
MUTANT_CONDITION = "if number == 1:"

REJECTING_TEST_NAME = "test_verse_with_2_bottles"
REJECTING_TEST_UUID = "f61f3c97-131f-459e-b40a-7428f3ed99d9"
GENERIC_TESTS = ("test_first_generic_verse", "test_last_generic_verse")
EXPECTED_TOTAL_TESTS = 7


class CheckError(RuntimeError):
    """Raised when any required verification check fails."""


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def find_pytest_python(repo_root: Path) -> tuple[str, str]:
    """Return (python_executable, pytest_version) with pytest available."""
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


def load_recite(solution_path: Path, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, solution_path)
    if spec is None or spec.loader is None:
        raise CheckError(f"Unable to import {solution_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "recite"):
        raise CheckError(f"{solution_path} does not define `recite`")
    return module.recite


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


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    exercise_dir = repo_root / EXERCISE_REL
    config_path = exercise_dir / ".meta" / "config.json"
    tests_toml_path = exercise_dir / ".meta" / "tests.toml"
    doc_path = repo_root / DOC_REL
    hints_path = repo_root / HINTS_REL
    work_dir = repo_root / WORK_REL
    work_dir.mkdir(parents=True, exist_ok=True)

    for required in (config_path, tests_toml_path, doc_path, hints_path):
        if not required.is_file():
            raise CheckError(f"Required file missing: {required}")

    config_data = json.loads(config_path.read_text(encoding="utf-8"))
    files_cfg = config_data.get("files", {})
    solution_rel = Path(files_cfg["solution"][0])
    test_rel = Path(files_cfg["test"][0])
    example_rel = Path(files_cfg["example"][0])

    actual_solution = exercise_dir / solution_rel
    actual_test = exercise_dir / test_rel
    actual_example = exercise_dir / example_rel

    for p in (actual_solution, actual_test, actual_example):
        if not p.is_file():
            raise CheckError(f"Configured file missing: {p}")

    # Verify syntax without writing __pycache__.
    for py_file in (Path(__file__), actual_solution, actual_test, actual_example):
        ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))

    # Verify learner stub is unsolved and record hashes before running.
    learner_sha_before = sha256_file(actual_solution)
    test_sha_before = sha256_file(actual_test)
    example_sha_before = sha256_file(actual_example)
    if "pass" not in actual_solution.read_text(encoding="utf-8"):
        raise CheckError(f"Learner stub {actual_solution} appears modified.")

    # Parse tests.toml and confirm 7 enabled canonical cases, 0 exclusions.
    tests_toml = tomllib.loads(tests_toml_path.read_text(encoding="utf-8"))
    excluded = sum(1 for v in tests_toml.values() if v.get("include") is False)
    total_canonical = len(tests_toml)
    if total_canonical != EXPECTED_TOTAL_TESTS or excluded != 0:
        raise CheckError(
            f"Expected {EXPECTED_TOTAL_TESTS} enabled canonical cases and 0 exclusions, "
            f"found total={total_canonical}, excluded={excluded}."
        )
    if REJECTING_TEST_UUID not in tests_toml:
        raise CheckError(f"Missing rejecting test UUID {REJECTING_TEST_UUID} in tests.toml")

    pytest_python, pytest_version = find_pytest_python(repo_root)

    with tempfile.TemporaryDirectory(prefix="r36_t043_") as tmp_str:
        tmp_root = Path(tmp_str)

        # 1. Original reference copy
        orig_dir = tmp_root / "original"
        copy_exercise_isolated(exercise_dir, orig_dir)
        orig_solution = orig_dir / solution_rel
        shutil.copy2(orig_dir / example_rel, orig_solution)

        orig_proc = run_pytest(pytest_python, orig_dir, ["-q"])
        if orig_proc.returncode != 0:
            raise CheckError(
                f"Original reference failed pytest (rc={orig_proc.returncode}):\n"
                f"{orig_proc.stdout}\n{orig_proc.stderr}"
            )
        orig_match = re.search(r"(\d+)\s+passed", orig_proc.stdout)
        if not orig_match:
            raise CheckError(f"Could not parse passed count from original pytest output:\n{orig_proc.stdout}")
        orig_passed = int(orig_match.group(1))
        if orig_passed != EXPECTED_TOTAL_TESTS:
            raise CheckError(f"Expected {EXPECTED_TOTAL_TESTS} passed tests, got {orig_passed}.")

        orig_recite = load_recite(orig_solution, "_orig_bottle_song")
        orig_2 = orig_recite(start=2)
        orig_10 = orig_recite(start=10)
        orig_3 = orig_recite(start=3)

        # 2. Mutant reference copy
        mut_dir = tmp_root / "mutant"
        copy_exercise_isolated(exercise_dir, mut_dir)
        mut_solution = mut_dir / solution_rel
        example_src = (mut_dir / example_rel).read_text(encoding="utf-8")
        if example_src.count(ORIGINAL_CONDITION) != 1:
            raise CheckError(
                f"Expected exactly 1 occurrence of {ORIGINAL_CONDITION!r} in {example_rel}"
            )
        mut_solution.write_text(
            example_src.replace(ORIGINAL_CONDITION, MUTANT_CONDITION, 1),
            encoding="utf-8",
        )

        mut_proc = run_pytest(pytest_python, mut_dir, ["-q"])
        if mut_proc.returncode == 0:
            raise CheckError("Mutant unexpectedly passed all tests!")

        mut_verbose = run_pytest(pytest_python, mut_dir, ["-v", "--tb=short"])
        for generic_name in GENERIC_TESTS:
            if f"::{generic_name} PASSED" not in mut_verbose.stdout:
                raise CheckError(f"Expected {generic_name} to PASS on mutant, output:\n{mut_verbose.stdout}")
        if f"::{REJECTING_TEST_NAME} FAILED" not in mut_verbose.stdout:
            raise CheckError(f"Expected {REJECTING_TEST_NAME} to FAIL on mutant, output:\n{mut_verbose.stdout}")

        mut_recite = load_recite(mut_solution, "_mut_bottle_song")
        mut_2 = mut_recite(start=2)
        mut_10 = mut_recite(start=10)
        mut_3 = mut_recite(start=3)
        if mut_10 != orig_10 or mut_3 != orig_3:
            raise CheckError("Mutant unexpectedly altered generic verse outputs (start=10 or start=3).")
        if orig_2[-1] == mut_2[-1]:
            raise CheckError("Mutant produced the same final line as original for recite(start=2).")

    # Confirm actual repo files remained untouched.
    if (
        sha256_file(actual_solution) != learner_sha_before
        or sha256_file(actual_test) != test_sha_before
        or sha256_file(actual_example) != example_sha_before
    ):
        raise CheckError("Actual exercise files were modified during verification!")

    # Tool versions
    py_ver = subprocess.run([pytest_python, "--version"], capture_output=True, text=True, check=True).stdout.strip()
    git_ver = subprocess.run(["git", "--version"], capture_output=True, text=True, check=True).stdout.strip()

    (work_dir / "tool-versions.txt").write_text(
        f"R36-T043 tool versions\n"
        f"{py_ver}\n"
        f"{pytest_version}\n"
        f"{git_ver}\n",
        encoding="utf-8",
    )

    (work_dir / "pytest_output.txt").write_text(
        f"=== Original reference: {pytest_python} -m pytest -q (rc={orig_proc.returncode}) ===\n"
        f"{orig_proc.stdout}\n"
        f"=== Mutant reference: {pytest_python} -m pytest -q (rc={mut_proc.returncode}) ===\n"
        f"{mut_proc.stdout}\n"
        f"=== Mutant verbose summary ===\n"
        f"{mut_verbose.stdout}",
        encoding="utf-8",
    )

    report: dict[str, Any] = {
        "task_id": TASK_ID,
        "exercise": "bottle-song",
        "canonical_cases": {
            "total": total_canonical,
            "included": total_canonical - excluded,
            "excluded": excluded,
        },
        "mutation": {
            "original_condition": ORIGINAL_CONDITION,
            "mutant_condition": MUTANT_CONDITION,
            "rejecting_test": REJECTING_TEST_NAME,
            "rejecting_uuid": REJECTING_TEST_UUID,
            "diagnostic_input": "recite(start=2)",
            "expected_final_line": orig_2[-1],
            "mutant_final_line": mut_2[-1],
            "generic_verses_pass_on_mutant": list(GENERIC_TESTS),
        },
        "original_pytest": {
            "returncode": orig_proc.returncode,
            "passed": orig_passed,
        },
        "mutant_pytest": {
            "returncode": mut_proc.returncode,
            "rejected_as_expected": True,
        },
        "learner_solution_unchanged": True,
        "tool_versions": {
            "python": py_ver,
            "pytest": pytest_version,
            "git": git_ver,
        },
        "status": "passed",
    }
    (work_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(
        f"[{TASK_ID}] PASS: Original passed {orig_passed}/{EXPECTED_TOTAL_TESTS} tests; "
        f"mutant failed {REJECTING_TEST_NAME} (rc={mut_proc.returncode}) while generic verses passed; "
        f"expected={orig_2[-1]!r} vs mutant={mut_2[-1]!r}; learner stub unchanged."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except CheckError as exc:
        print(f"[{TASK_ID}] FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
