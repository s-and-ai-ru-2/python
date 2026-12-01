#!/usr/bin/env python3
"""Automated verification and scaling measurement script for Task R36-T045 (anagram).

Verifies:
- .meta/config.json path resolution
- Isolated temporary exercise copy (including dotfiles)
- Maintained reference passes all 18 enabled canonical tests via `python3 -m pytest -q`
- Named tests (`test_no_matches`, `test_detects_two_anagrams`,
  `test_does_not_detect_anagram_subsets`) pass
- Scaling measurement across 4 valid input sizes (N = 10, 100, 1000, 5000 candidates,
  7 repetitions each, median reported, correctness asserted before timing)
- Learner stub (`anagram.py`) and generated tests (`anagram_test.py`) remain unchanged
- Evidence saved under work/R36-T045/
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
import statistics
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python < 3.11 fallback
    import tomli as tomllib  # type: ignore[no-redef]


TASK_ID = "R36-T045"
EXERCISE_REL = Path("exercises/practice/anagram")
DOC_REL = Path("docs/maintenance/anagram.md")
WORK_REL = Path("work/R36-T045")

EXPECTED_TOTAL_TOML = 22
EXPECTED_EXCLUDED_TOML = 4
EXPECTED_ENABLED_TESTS = 18

REQUIRED_NAMED_TESTS = (
    "test_no_matches",
    "test_detects_two_anagrams",
    "test_does_not_detect_anagram_subsets",
)

BENCHMARK_SIZES = (10, 100, 1000, 5000)
REPETITIONS = 7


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


def load_find_anagrams(solution_path: Path):
    spec = importlib.util.spec_from_file_location("_temp_anagram", solution_path)
    if spec is None or spec.loader is None:
        raise CheckError(f"Unable to load {solution_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "find_anagrams"):
        raise CheckError(f"{solution_path} does not define `find_anagrams`")
    return module.find_anagrams


def build_benchmark_case(size: int) -> tuple[str, list[str], list[str]]:
    """Construct a valid ASCII alphabetic input of `size` 8-letter candidates."""
    target = "listenup"
    # Base 10-word pattern: 2 true anagrams (mixed case), 1 case-only self-match, 7 non-anagrams.
    block = [
        "SilentUp",   # anagram
        "upListen",   # anagram
        "LISTENUP",   # same word, different case -> must be excluded
        "asterism",
        "bananass",
        "cherries",
        "diamonds",
        "elephant",
        "flamingo",
        "gardenia",
    ]
    repeats = size // len(block)
    candidates = block * repeats
    assert len(candidates) == size
    expected = ["SilentUp", "upListen"] * repeats
    return target, candidates, expected


def run_scaling_benchmark(find_anagrams_fn) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for size in BENCHMARK_SIZES:
        target, candidates, expected = build_benchmark_case(size)

        # Assert correctness BEFORE timing.
        actual = find_anagrams_fn(target, candidates)
        if actual != expected:
            raise CheckError(
                f"Benchmark correctness failed for N={size}: "
                f"expected {len(expected)} matches, got {len(actual)}"
            )

        timings_ns: list[int] = []
        for _ in range(REPETITIONS):
            start_ns = time.perf_counter_ns()
            out = find_anagrams_fn(target, candidates)
            elapsed_ns = time.perf_counter_ns() - start_ns
            if out != expected:
                raise CheckError(f"Timed run mismatch for N={size}")
            timings_ns.append(elapsed_ns)

        median_ns = statistics.median(timings_ns)
        results.append(
            {
                "candidate_count": size,
                "word_length": len(target),
                "repetitions": REPETITIONS,
                "expected_match_count": len(expected),
                "actual_match_count": len(actual),
                "correctness_verified": True,
                "timings_ms": [round(t / 1_000_000, 4) for t in timings_ns],
                "median_ms": round(median_ns / 1_000_000, 4),
                "min_ms": round(min(timings_ns) / 1_000_000, 4),
                "max_ms": round(max(timings_ns) / 1_000_000, 4),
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

    for required in (config_path, tests_toml_path, doc_path):
        if not required.is_file():
            raise CheckError(f"Missing required file: {required}")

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
    enabled = len(tests_toml) - excluded
    if len(tests_toml) != EXPECTED_TOTAL_TOML or excluded != EXPECTED_EXCLUDED_TOML or enabled != EXPECTED_ENABLED_TESTS:
        raise CheckError(
            f"Unexpected tests.toml counts: total={len(tests_toml)}, excluded={excluded}, enabled={enabled}"
        )

    pytest_python, pytest_version = find_pytest_python(repo_root)

    with tempfile.TemporaryDirectory(prefix="r36_t045_") as tmp_str:
        temp_exercise = Path(tmp_str) / "anagram"
        copy_exercise_isolated(exercise_dir, temp_exercise)

        temp_solution = temp_exercise / solution_rel
        shutil.copy2(temp_exercise / example_rel, temp_solution)

        pytest_proc = run_pytest(pytest_python, temp_exercise, ["-q"])
        if pytest_proc.returncode != 0:
            raise CheckError(
                f"pytest failed (rc={pytest_proc.returncode}):\n{pytest_proc.stdout}\n{pytest_proc.stderr}"
            )
        passed_match = re.search(r"(\d+)\s+passed", pytest_proc.stdout)
        if not passed_match:
            raise CheckError(f"Could not parse passed count from pytest output:\n{pytest_proc.stdout}")
        passed_count = int(passed_match.group(1))
        if passed_count < 1 or passed_count != EXPECTED_ENABLED_TESTS:
            raise CheckError(f"Expected {EXPECTED_ENABLED_TESTS} passed tests, got {passed_count}.")

        verbose_proc = run_pytest(pytest_python, temp_exercise, ["-v"])
        for named in REQUIRED_NAMED_TESTS:
            if f"::{named} PASSED" not in verbose_proc.stdout:
                raise CheckError(f"Expected {named} to PASS, output:\n{verbose_proc.stdout}")

        find_anagrams_fn = load_find_anagrams(temp_solution)
        benchmark_results = run_scaling_benchmark(find_anagrams_fn)

    if sha256_file(actual_solution) != learner_sha_before or sha256_file(actual_test) != test_sha_before:
        raise CheckError("Actual learner stub or generated test file was modified!")

    py_ver = subprocess.run([pytest_python, "--version"], capture_output=True, text=True, check=True).stdout.strip()
    git_ver = subprocess.run(["git", "--version"], capture_output=True, text=True, check=True).stdout.strip()

    (work_dir / "tool-versions.txt").write_text(
        f"R36-T045 tool versions\n{py_ver}\n{pytest_version}\n{git_ver}\n",
        encoding="utf-8",
    )
    (work_dir / "pytest_output.txt").write_text(
        f"$ {pytest_python} -m pytest -q\nreturncode: {pytest_proc.returncode}\n\n"
        f"{pytest_proc.stdout}\n"
        f"=== Verbose ===\n{verbose_proc.stdout}",
        encoding="utf-8",
    )
    (work_dir / "benchmark_results.json").write_text(
        json.dumps(
            {
                "input_size_definition": "candidate_count N (with fixed 8-char ASCII alphabetic words)",
                "repetitions_per_size": REPETITIONS,
                "results": benchmark_results,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    report = {
        "task_id": TASK_ID,
        "exercise": "anagram",
        "canonical_cases": {
            "total": len(tests_toml),
            "enabled": enabled,
            "excluded": excluded,
        },
        "pytest": {
            "returncode": pytest_proc.returncode,
            "passed": passed_count,
            "required_named_tests_passed": list(REQUIRED_NAMED_TESTS),
        },
        "benchmark_summary": [
            {
                "candidate_count": r["candidate_count"],
                "word_length": r["word_length"],
                "repetitions": r["repetitions"],
                "median_ms": r["median_ms"],
                "correctness_verified": r["correctness_verified"],
            }
            for r in benchmark_results
        ],
        "learner_solution_unchanged": True,
        "generated_tests_unchanged": True,
        "tool_versions": {"python": py_ver, "pytest": pytest_version, "git": git_ver},
        "status": "passed",
    }
    (work_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    summary = ", ".join(f"N={r['candidate_count']}: {r['median_ms']}ms" for r in benchmark_results)
    print(
        f"[{TASK_ID}] PASS: {passed_count}/{EXPECTED_ENABLED_TESTS} pytest cases passed; "
        f"scaling medians ({summary}); learner stub and tests unchanged."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except CheckError as exc:
        print(f"[{TASK_ID}] FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
