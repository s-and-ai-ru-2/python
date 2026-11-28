import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "grep"
CONFIG_PATH = EXERCISE_DIR / ".meta" / "config.json"
OUT_DIR = Path(__file__).resolve().parent

TARGET_LINE = "        pattern = pattern.lower()"
MUTATED_LINE = "        pass  # MUTANT: omit pattern.lower() under -i"
REJECTING_TEST = "test_one_file_one_match_case_insensitive_flag"


def get_tool_version(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return (res.stdout.strip() or res.stderr.strip()).splitlines()[0]


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    solution_rel = config["files"]["solution"][0]
    test_rel = config["files"]["test"][0]
    example_rel = config["files"]["example"][0]

    with tempfile.TemporaryDirectory(prefix="r36_t033_") as tmp:
        tmp_path = Path(tmp)

        # 1. Original reference in scratch copy
        orig_dir = tmp_path / "orig_grep"
        shutil.copytree(EXERCISE_DIR, orig_dir)
        shutil.copy2(orig_dir / example_rel, orig_dir / solution_rel)

        orig_cmd = [sys.executable, "-m", "pytest", "-q", test_rel]
        orig_proc = subprocess.run(
            orig_cmd, cwd=orig_dir, capture_output=True, text=True, check=False
        )
        orig_mod = load_module(orig_dir / solution_rel, "grep_orig")
        orig_min_result = orig_mod.matches("a\n", "A", "-i")

        # 2. Mutated reference in separate scratch copy
        mut_dir = tmp_path / "mutant_grep"
        shutil.copytree(EXERCISE_DIR, mut_dir)
        src = (mut_dir / example_rel).read_text(encoding="utf-8")
        if TARGET_LINE not in src:
            print("ERROR: Expected target line not found in example.py", file=sys.stderr)
            return 1
        mut_src = src.replace(TARGET_LINE, MUTATED_LINE, 1)
        (mut_dir / solution_rel).write_text(mut_src, encoding="utf-8")

        mut_cmd = [
            sys.executable, "-m", "pytest", "-q", test_rel, "-k", REJECTING_TEST
        ]
        mut_proc = subprocess.run(
            mut_cmd, cwd=mut_dir, capture_output=True, text=True, check=False
        )
        mut_mod = load_module(mut_dir / solution_rel, "grep_mutant")
        mut_min_result = mut_mod.matches("a\n", "A", "-i")

    orig_output = orig_proc.stdout + "\n" + orig_proc.stderr
    match = re.search(r"(\d+)\s+passed", orig_output)
    passed_count = int(match.group(1)) if match else 0

    evidence = {
        "task": "R36-T033",
        "resolved_paths": {
            "solution": solution_rel,
            "test": test_rel,
            "example": example_rel,
        },
        "tool_versions": {
            "python": sys.version.split()[0],
            "pytest": get_tool_version([sys.executable, "-m", "pytest", "--version"]),
        },
        "original_run": {
            "command": " ".join(orig_cmd),
            "expected": {"return_code": 0, "passed_count_gt_zero": True},
            "actual": {
                "return_code": orig_proc.returncode,
                "passed_count": passed_count,
                "stdout": orig_proc.stdout.strip(),
            },
        },
        "mutant_run": {
            "mutation": "In matches(), omitted pattern = pattern.lower() when '-i' flag is set",
            "rejecting_test": REJECTING_TEST,
            "command": " ".join(mut_cmd),
            "expected": {"return_code_nonzero": True},
            "actual": {
                "return_code": mut_proc.returncode,
                "stdout": mut_proc.stdout.strip(),
            },
        },
        "minimal_diagnostic_case": {
            "call": "matches(line='a\\n', pattern='A', flags='-i')",
            "expected_original": True,
            "actual_original": orig_min_result,
            "expected_mutant": False,
            "actual_mutant": mut_min_result,
        },
    }

    evidence_path = OUT_DIR / "evidence.json"
    evidence_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")

    print(f"Original suite passed: {passed_count}")
    print(f"Mutant rejecting test ({REJECTING_TEST}) exit code: {mut_proc.returncode}")
    print(f"Minimal case matches('a\\n', 'A', '-i') -> orig={orig_min_result}, mutant={mut_min_result}")
    print(f"Evidence saved to: {evidence_path}")

    if orig_proc.returncode != 0 or passed_count == 0:
        print("ERROR: Original reference failed or ran zero tests.", file=sys.stderr)
        return 1
    if mut_proc.returncode == 0:
        print(f"ERROR: Mutant was NOT rejected by {REJECTING_TEST}.", file=sys.stderr)
        return 1
    if orig_min_result is not True or mut_min_result is not False:
        print("ERROR: Minimal diagnostic case did not distinguish original vs mutant.", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
