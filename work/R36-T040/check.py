#!/usr/bin/env python3
"""Automated check for R36-T040: Explain the subtle contract cases in markdown."""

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
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "markdown"
CONFIG_PATH = EXERCISE_DIR / ".meta" / "config.json"
OUT_DIR = Path(__file__).resolve().parent
EVIDENCE_PATH = OUT_DIR / "evidence.json"

REQUIRED_TESTS = [
    "test_parses_normal_text_as_a_paragraph",
    "test_parsing_italics",
    "test_parsing_bold_text",
]

DECISION_TABLE_CASES = {
    "test_parses_normal_text_as_a_paragraph": {
        "input": "This will be a paragraph",
        "expected": "<p>This will be a paragraph</p>",
        "block": "paragraph",
        "inline": "none",
    },
    "test_parsing_italics": {
        "input": "_This will be italic_",
        "expected": "<p><em>This will be italic</em></p>",
        "block": "paragraph",
        "inline": "em",
    },
    "test_parsing_bold_text": {
        "input": "__This will be bold__",
        "expected": "<p><strong>This will be bold</strong></p>",
        "block": "paragraph",
        "inline": "strong",
    },
}


def get_tool_version(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return (res.stdout.strip() or res.stderr.strip()).splitlines()[0]


def main() -> int:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    solution_rel = config["files"]["solution"][0]
    test_rel = config["files"]["test"][0]
    example_rel = config["files"]["example"][0]

    learner_file_path = EXERCISE_DIR / solution_rel
    hash_before = hashlib.sha256(learner_file_path.read_bytes()).hexdigest()

    test_file_content = (EXERCISE_DIR / test_rel).read_text(encoding="utf-8")
    for req_test in REQUIRED_TESTS:
        if f"def {req_test}(" not in test_file_content:
            print(f"ERROR: Required test {req_test} not found in {test_rel}", file=sys.stderr)
            return 1

    # Load reference module for direct decision table verification
    example_path = EXERCISE_DIR / example_rel
    spec = importlib.util.spec_from_file_location("markdown_ref", example_path)
    ref_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ref_mod)

    decision_table_actual = {}
    for case_name, info in DECISION_TABLE_CASES.items():
        actual_output = ref_mod.parse(info["input"])
        if actual_output != info["expected"]:
            print(
                f"ERROR: Decision table mismatch for {case_name}: expected {info['expected']}, got {actual_output}",
                file=sys.stderr,
            )
            return 1
        decision_table_actual[case_name] = {
            "input": info["input"],
            "expected": info["expected"],
            "actual": actual_output,
            "matched": True,
        }

    # Run pytest in isolated scratch copy
    with tempfile.TemporaryDirectory(prefix="r36_t040_") as tmp:
        scratch_dir = Path(tmp) / "markdown"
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
        print(f"ERROR: Markdown pytest failed: {output}", file=sys.stderr)
        return 1

    hash_after = hashlib.sha256(learner_file_path.read_bytes()).hexdigest()
    if hash_before != hash_after:
        print("ERROR: Learner file was modified during check!", file=sys.stderr)
        return 1

    evidence = {
        "task": "R36-T040",
        "exercise": "markdown",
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
        "decision_table_verification": decision_table_actual,
        "pytest_run": {
            "command": " ".join(cmd),
            "return_code": proc.returncode,
            "passed_count": passed_count,
            "stdout": proc.stdout.strip(),
        },
        "learner_file_unmodified": hash_before == hash_after,
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    EVIDENCE_PATH.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")

    print(f"Decision table verified for {len(decision_table_actual)} cases: All matched")
    print(f"Executed tests passed: {passed_count} (exit {proc.returncode})")
    print(f"Required tests verified: {REQUIRED_TESTS}")
    print(f"Learner file intact: True")
    print(f"Evidence saved to: {EVIDENCE_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
