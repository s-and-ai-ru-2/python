import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "minesweeper"
CONFIG_PATH = EXERCISE_DIR / ".meta" / "config.json"
TESTS_TOML_PATH = EXERCISE_DIR / ".meta" / "tests.toml"
OUT_DIR = Path(__file__).resolve().parent

SELECTED_UUIDS = {
    "0c5ec4bd-dea7-4138-8651-1203e1cb9f44": {
        "test_name": "test_no_rows",
        "sample_input": [],
        "expected_output": [],
        "rationale": (
            "Included (include=true by default). Handled directly by the early guard "
            "`if not minefield: return []` in `annotate()`, returning an empty list "
            "without indexing `minefield[0]`."
        ),
    },
    "650ac4c0-ad6b-4b41-acde-e4ea5852c3b8": {
        "test_name": "test_no_columns",
        "sample_input": [""],
        "expected_output": [""],
        "rationale": (
            "Included (include=true by default). Passes `verify_board([''])` with "
            "`row_len = len(minefield[0]) == 0`; the inner `range(row_len)` loop does "
            "not execute, and `[''.join(row) for row in board]` returns `['']`."
        ),
    },
    "6fbf8f6d-a03b-42c9-9a58-b489e9235478": {
        "test_name": "test_no_mines",
        "sample_input": ["   ", "   ", "   "],
        "expected_output": ["   ", "   ", "   "],
        "rationale": (
            "Included (include=true by default). Every cell is `' '` and has "
            "`counts == 0` across adjacent slices (`minefield[...][low:high].count('*')`), "
            "triggering `if counts == 0: continue` so spaces remain unchanged."
        ),
    },
}


def get_tool_version(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    out = res.stdout.strip() or res.stderr.strip()
    return out.splitlines()[0] if out else "unknown"


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    # 1. Parse tests.toml and count included/excluded entries
    toml_data = tomllib.loads(TESTS_TOML_PATH.read_text(encoding="utf-8"))
    total_entries = len(toml_data)
    excluded_entries = sum(
        1 for entry in toml_data.values() if entry.get("include", True) is False
    )
    included_entries = total_entries - excluded_entries

    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    solution_rel = config["files"]["solution"][0]
    test_rel = config["files"]["test"][0]
    example_rel = config["files"]["example"][0]

    with tempfile.TemporaryDirectory(prefix="r36_t031_") as tmp:
        scratch_dir = Path(tmp) / "minesweeper"
        shutil.copytree(EXERCISE_DIR, scratch_dir)
        shutil.copy2(scratch_dir / example_rel, scratch_dir / solution_rel)

        # 2. Run pytest in scratch copy
        pytest_cmd = [sys.executable, "-m", "pytest", "-q", test_rel]
        pytest_proc = subprocess.run(
            pytest_cmd, cwd=scratch_dir, capture_output=True, text=True, check=False
        )

        # 3. Verify reference behavior directly for the three selected UUIDs
        mod = load_module(scratch_dir / solution_rel, "minesweeper_ref")
        test_file_text = (scratch_dir / test_rel).read_text(encoding="utf-8")

        uuid_checks = {}
        for uuid, info in SELECTED_UUIDS.items():
            if uuid not in toml_data:
                print(f"ERROR: UUID {uuid} missing from tests.toml", file=sys.stderr)
                return 1
            if f"def {info['test_name']}(" not in test_file_text:
                print(
                    f"ERROR: {info['test_name']} missing from {test_rel}",
                    file=sys.stderr,
                )
                return 1

            actual = mod.annotate(info["sample_input"])
            if actual != info["expected_output"]:
                print(
                    f"ASSERTION FAILED for {uuid} ({info['test_name']}): "
                    f"expected {info['expected_output']}, got {actual}",
                    file=sys.stderr,
                )
                return 1

            uuid_checks[uuid] = {
                "description": toml_data[uuid].get("description"),
                "include": toml_data[uuid].get("include", True),
                "test_name": info["test_name"],
                "input": info["sample_input"],
                "expected": info["expected_output"],
                "actual": actual,
                "rationale": info["rationale"],
            }

    pytest_out = pytest_proc.stdout + "\n" + pytest_proc.stderr
    match = re.search(r"(\d+)\s+passed", pytest_out)
    passed_count = int(match.group(1)) if match else 0

    evidence = {
        "task": "R36-T031",
        "resolved_paths": {
            "solution": solution_rel,
            "test": test_rel,
            "example": example_rel,
            "tests_toml": ".meta/tests.toml",
        },
        "tool_versions": {
            "python": sys.version.split()[0],
            "pytest": get_tool_version([sys.executable, "-m", "pytest", "--version"]),
        },
        "toml_summary": {
            "parsed_ok": True,
            "before": {
                "total": total_entries,
                "included": included_entries,
                "excluded": excluded_entries,
            },
            "after": {
                "total": total_entries,
                "included": included_entries,
                "excluded": excluded_entries,
            },
        },
        "selected_uuid_checks": uuid_checks,
        "pytest_run": {
            "command": " ".join(pytest_cmd),
            "expected": {"return_code": 0, "passed_count_gt_zero": True},
            "actual": {
                "return_code": pytest_proc.returncode,
                "passed_count": passed_count,
                "stdout": pytest_proc.stdout.strip(),
            },
        },
    }

    evidence_path = OUT_DIR / "evidence.json"
    evidence_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")

    print(f"TOML parsed: {total_entries} total ({included_entries} included, {excluded_entries} excluded)")
    print(f"Executed tests passed: {passed_count}")
    print(f"Verified selected UUIDs: {len(uuid_checks)}/3")
    print(f"Evidence saved to: {evidence_path}")

    if pytest_proc.returncode != 0 or passed_count == 0:
        print("ERROR: pytest failed or ran zero tests.", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
