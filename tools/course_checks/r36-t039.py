#!/usr/bin/env python3
"""Isolated test runner for exercises/practice/isogram (R36-T039).

Runs the test suite against the reference solution in an isolated temporary directory,
guaranteeing that learner-facing starter files remain untouched.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "isogram"
DEFAULT_CONFIG_PATH = DEFAULT_EXERCISE_DIR / ".meta" / "config.json"


def compute_file_hash(path: Path) -> str:
    """Return SHA-256 hex digest of file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_isolated_isogram_test(
    exercise_dir: Path = DEFAULT_EXERCISE_DIR,
    custom_solution_source: Path = None,
    pytest_extra_args: list = None,
) -> dict:
    """Execute pytest against the exercise in an isolated scratch directory.

    Guarantees learner starter files are preserved without modification.
    """
    config_path = exercise_dir / ".meta" / "config.json"
    if not config_path.is_file():
        raise FileNotFoundError(f"Config not found: {config_path}")

    config = json.loads(config_path.read_text(encoding="utf-8"))
    solution_rel = config["files"]["solution"][0]
    test_rel = config["files"]["test"][0]
    example_rel = config["files"]["example"][0]

    learner_file = exercise_dir / solution_rel
    hash_before = compute_file_hash(learner_file)

    pytest_args = pytest_extra_args if pytest_extra_args is not None else [test_rel]

    temp_dir_path = None
    try:
        with tempfile.TemporaryDirectory(prefix="isogram_isolated_") as tmp:
            temp_dir_path = Path(tmp)
            scratch_dir = temp_dir_path / "isogram"
            shutil.copytree(exercise_dir, scratch_dir)

            # Substitute reference or custom solution in scratch copy
            scratch_solution = scratch_dir / solution_rel
            if custom_solution_source:
                shutil.copy2(custom_solution_source, scratch_solution)
            else:
                shutil.copy2(scratch_dir / example_rel, scratch_solution)

            cmd = [sys.executable, "-m", "pytest", "-q"] + pytest_args
            proc = subprocess.run(
                cmd, cwd=scratch_dir, capture_output=True, text=True, check=False
            )

            output = (proc.stdout or "") + "\n" + (proc.stderr or "")
            match = re.search(r"(\d+)\s+passed", output)
            passed_count = int(match.group(1)) if match else 0

            failed_match = re.search(r"(\d+)\s+failed", output)
            failed_count = int(failed_match.group(1)) if failed_match else 0

            return_code = proc.returncode
            stdout_str = proc.stdout.strip()
            stderr_str = proc.stderr.strip()
    finally:
        # Guarantee learner file untouched regardless of outcome
        hash_after = compute_file_hash(learner_file)
        if hash_before != hash_after:
            raise RuntimeError(
                f"FATAL: Learner file {learner_file} was modified! "
                f"Hash before: {hash_before}, Hash after: {hash_after}"
            )

    # Check cleanup
    tmp_cleaned = temp_dir_path is None or not temp_dir_path.exists()

    return {
        "return_code": return_code,
        "passed_count": passed_count,
        "failed_count": failed_count,
        "output": output,
        "stdout": stdout_str,
        "stderr": stderr_str,
        "hash_before": hash_before,
        "hash_after": hash_after,
        "hashes_match": hash_before == hash_after,
        "temporary_cleaned": tmp_cleaned,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Isolated test runner for isogram.")
    parser.add_argument(
        "--exercise-dir",
        type=Path,
        default=DEFAULT_EXERCISE_DIR,
        help="Path to isogram exercise directory",
    )
    parser.add_argument(
        "--solution-source",
        type=Path,
        default=None,
        help="Optional custom solution source to test (defaults to .meta/example.py)",
    )
    parser.add_argument(
        "pytest_args",
        nargs=argparse.REMAINDER,
        help="Additional arguments passed to pytest",
    )
    args = parser.parse_args()

    extra_args = args.pytest_args if args.pytest_args else None
    result = run_isolated_isogram_test(
        exercise_dir=args.exercise_dir,
        custom_solution_source=args.solution_source,
        pytest_extra_args=extra_args,
    )

    print(f"Isolated run complete:")
    print(f"  Return code: {result['return_code']}")
    print(f"  Passed tests: {result['passed_count']}")
    print(f"  Failed tests: {result['failed_count']}")
    print(f"  Learner file hash preserved: {result['hashes_match']}")
    print(f"  Scratch cleaned up: {result['temporary_cleaned']}")

    if result["stdout"]:
        print(f"\n--- Pytest Output ---\n{result['stdout']}")
    if result["stderr"]:
        print(f"\n--- Pytest Stderr ---\n{result['stderr']}")

    return result["return_code"]


if __name__ == "__main__":
    sys.exit(main())
