#!/usr/bin/env python3
"""Automated check for R36-T036: Explain two approaches to diffie-hellman in Python."""

import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "diffie-hellman"
CONFIG_PATH = EXERCISE_DIR / ".meta" / "config.json"
OUT_DIR = Path(__file__).resolve().parent
EVIDENCE_PATH = OUT_DIR / "evidence.json"

REQUIRED_TESTS = [
    "test_private_key_is_greater_than_1_and_less_than_p",
    "test_private_key_is_random",
    "test_can_calculate_public_key_using_private_key",
]

ALTERNATIVE_IMPLEMENTATION = """
import secrets

def private_key(p):
    return secrets.randbelow(p - 2) + 2

def mod_pow(base, exp, mod):
    result = 1
    base = base % mod
    while exp > 0:
        if exp & 1:
            result = (result * base) % mod
        exp >>= 1
        base = (base * base) % mod
    return result

def public_key(p, g, private):
    return mod_pow(g, private, p)

def secret(p, public, private):
    return mod_pow(public, private, p)
"""


def get_tool_version(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return (res.stdout.strip() or res.stderr.strip()).splitlines()[0]


def is_unsolved_stub(path: Path) -> bool:
    content = path.read_text(encoding="utf-8")
    return "pass" in content and "pow(" not in content and "randint" not in content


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

    # 1. Test reference implementation in temporary scratch directory
    with tempfile.TemporaryDirectory(prefix="r36_t036_ref_") as tmp_ref:
        scratch_ref = Path(tmp_ref) / "diffie-hellman"
        shutil.copytree(EXERCISE_DIR, scratch_ref)
        shutil.copy2(scratch_ref / example_rel, scratch_ref / solution_rel)

        cmd_ref = [sys.executable, "-m", "pytest", "-q", test_rel]
        proc_ref = subprocess.run(
            cmd_ref, cwd=scratch_ref, capture_output=True, text=True, check=False
        )

    ref_output = proc_ref.stdout + "\n" + proc_ref.stderr
    match_ref = re.search(r"(\d+)\s+passed", ref_output)
    ref_passed_count = int(match_ref.group(1)) if match_ref else 0

    if proc_ref.returncode != 0 or ref_passed_count == 0:
        print(f"ERROR: Reference implementation failed pytest: {ref_output}", file=sys.stderr)
        return 1

    # 2. Test alternative implementation in another temporary scratch directory
    with tempfile.TemporaryDirectory(prefix="r36_t036_alt_") as tmp_alt:
        scratch_alt = Path(tmp_alt) / "diffie-hellman"
        shutil.copytree(EXERCISE_DIR, scratch_alt)
        (scratch_alt / solution_rel).write_text(ALTERNATIVE_IMPLEMENTATION, encoding="utf-8")

        cmd_alt = [sys.executable, "-m", "pytest", "-q", test_rel]
        proc_alt = subprocess.run(
            cmd_alt, cwd=scratch_alt, capture_output=True, text=True, check=False
        )

    alt_output = proc_alt.stdout + "\n" + proc_alt.stderr
    match_alt = re.search(r"(\d+)\s+passed", alt_output)
    alt_passed_count = int(match_alt.group(1)) if match_alt else 0

    if proc_alt.returncode != 0 or alt_passed_count == 0:
        print(f"ERROR: Alternative implementation failed pytest: {alt_output}", file=sys.stderr)
        return 1

    # Verify learner stub untouched
    stub_hash_after = hashlib.sha256(source_stub_path.read_bytes()).hexdigest()
    if stub_hash_before != stub_hash_after:
        print("ERROR: Learner stub was modified during check!", file=sys.stderr)
        return 1

    evidence = {
        "task": "R36-T036",
        "exercise": "diffie-hellman",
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
        "reference_run": {
            "command": " ".join(cmd_ref),
            "return_code": proc_ref.returncode,
            "passed_count": ref_passed_count,
            "stdout": proc_ref.stdout.strip(),
        },
        "alternative_run": {
            "command": " ".join(cmd_alt),
            "return_code": proc_alt.returncode,
            "passed_count": alt_passed_count,
            "stdout": proc_alt.stdout.strip(),
        },
        "both_passed_same_test_count": ref_passed_count == alt_passed_count,
        "learner_stub_unsolved": is_unsolved_stub(source_stub_path),
        "learner_stub_unchanged": stub_hash_before == stub_hash_after,
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    EVIDENCE_PATH.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")

    print(f"Reference run: {ref_passed_count} passed tests (exit {proc_ref.returncode})")
    print(f"Alternative run: {alt_passed_count} passed tests (exit {proc_alt.returncode})")
    print(f"Required tests verified: {REQUIRED_TESTS}")
    print(f"Learner stub intact and unsolved: True")
    print(f"Evidence saved to: {EVIDENCE_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
