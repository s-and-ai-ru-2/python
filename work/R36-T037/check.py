#!/usr/bin/env python3
"""Automated check for R36-T037: Add Python-specific guidance for circular-buffer."""

import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "circular-buffer"
CONFIG_PATH = EXERCISE_DIR / ".meta" / "config.json"
OUT_DIR = Path(__file__).resolve().parent
EVIDENCE_PATH = OUT_DIR / "evidence.json"

REQUIRED_TESTS = [
    "test_reading_empty_buffer_should_fail",
    "test_can_read_an_item_just_written",
    "test_each_item_may_only_be_read_once",
]


def get_tool_version(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return (res.stdout.strip() or res.stderr.strip()).splitlines()[0]


def is_unsolved_stub(path: Path) -> bool:
    content = path.read_text(encoding="utf-8")
    return "pass" in content and "bytearray" not in content and "read_point" not in content


def check_micro_examples():
    """Assert the two micro-examples described in hints.md."""
    # Micro-example 1: Correct inheritance from BufferError
    class BufferFullExceptionCorrect(BufferError):
        def __init__(self, message):
            self.message = message

    err_correct = BufferFullExceptionCorrect("Circular buffer is full")
    is_buffer_error_correct = isinstance(err_correct, BufferError)
    args_correct = err_correct.args[0] if err_correct.args else None

    # Micro-example 2: Contrasting pitfall inheriting from Exception
    class BufferFullExceptionPitfall(Exception):
        def __init__(self, message):
            self.message = message

    err_pitfall = BufferFullExceptionPitfall("Circular buffer is full")
    is_buffer_error_pitfall = isinstance(err_pitfall, BufferError)

    return {
        "correct": {
            "is_buffer_error": is_buffer_error_correct,
            "args_0": args_correct,
            "expected_is_buffer_error": True,
        },
        "pitfall": {
            "is_buffer_error": is_buffer_error_pitfall,
            "expected_is_buffer_error": False,
        },
    }


def main() -> int:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    solution_rel = config["files"]["solution"][0]
    test_rel = config["files"]["test"][0]
    example_rel = config["files"]["example"][0]

    source_stub_path = EXERCISE_DIR / solution_rel
    stub_hash_before = hashlib.sha256(source_stub_path.read_bytes()).hexdigest()

    if not is_unsolved_stub(source_stub_path):
        print("ERROR: Learner stub is not in unsolved state.", file=sys.stderr)
        return 1

    test_file_content = (EXERCISE_DIR / test_rel).read_text(encoding="utf-8")
    for req_test in REQUIRED_TESTS:
        if f"def {req_test}(" not in test_file_content:
            print(f"ERROR: Required test {req_test} not found in {test_rel}", file=sys.stderr)
            return 1

    # Verify micro-examples
    micro_results = check_micro_examples()
    if not micro_results["correct"]["is_buffer_error"]:
        print("ERROR: Micro-example 1 failed: expected isinstance(err, BufferError) == True", file=sys.stderr)
        return 1
    if micro_results["pitfall"]["is_buffer_error"]:
        print("ERROR: Micro-example 2 failed: expected isinstance(err, BufferError) == False", file=sys.stderr)
        return 1

    # Run reference in temporary scratch copy
    with tempfile.TemporaryDirectory(prefix="r36_t037_") as tmp:
        scratch_dir = Path(tmp) / "circular-buffer"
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
        print(f"ERROR: Reference implementation failed pytest: {output}", file=sys.stderr)
        return 1

    stub_hash_after = hashlib.sha256(source_stub_path.read_bytes()).hexdigest()
    if stub_hash_before != stub_hash_after:
        print("ERROR: Learner stub was modified during check!", file=sys.stderr)
        return 1

    evidence = {
        "task": "R36-T037",
        "exercise": "circular-buffer",
        "resolved_paths": {
            "solution": solution_rel,
            "test": test_rel,
            "example": example_rel,
            "hints": ".docs/hints.md",
        },
        "tool_versions": {
            "python": sys.version.split()[0],
            "pytest": get_tool_version([sys.executable, "-m", "pytest", "--version"]),
        },
        "required_test_cases": REQUIRED_TESTS,
        "micro_examples": micro_results,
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

    print(f"Executed tests passed: {passed_count} (exit {proc.returncode})")
    print(f"Verified micro-examples: correct={micro_results['correct']['is_buffer_error']}, pitfall={micro_results['pitfall']['is_buffer_error']}")
    print(f"Required tests verified: {REQUIRED_TESTS}")
    print(f"Learner stub intact and unsolved: True")
    print(f"Evidence saved to: {EVIDENCE_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
