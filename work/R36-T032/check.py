import difflib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "etl"
CONFIG_PATH = EXERCISE_DIR / ".meta" / "config.json"
OUT_DIR = Path(__file__).resolve().parent

ANCHOR_TESTS = [
    "test_single_letter",
    "test_single_score_with_multiple_letters",
    "test_multiple_scores_with_multiple_letters",
]

TIMESTAMP_RE = re.compile(r"(?i)^(#.*(?:timestamp|generated on|date).*)$", re.MULTILINE)


def get_tool_version(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    out = res.stdout.strip() or res.stderr.strip()
    return out.splitlines()[0] if out else "unknown"


def normalize_generated(text: str) -> str:
    return TIMESTAMP_RE.sub("# <NORMALIZED_TIMESTAMP>", text)


def setup_gen_workspace(dest: Path) -> None:
    shutil.copytree(REPO_ROOT / "bin", dest / "bin")
    if (REPO_ROOT / "config.json").exists():
        shutil.copy2(REPO_ROOT / "config.json", dest / "config.json")
    ex_dest = dest / "exercises" / "practice" / "etl"
    shutil.copytree(EXERCISE_DIR, ex_dest)


def main() -> int:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    solution_rel = config["files"]["solution"][0]
    test_rel = config["files"]["test"][0]
    example_rel = config["files"]["example"][0]

    with tempfile.TemporaryDirectory(prefix="r36_t032_") as tmp:
        tmp_path = Path(tmp)

        # 1. Run pytest against reference in a scratch copy
        scratch_dir = tmp_path / "scratch_etl"
        shutil.copytree(EXERCISE_DIR, scratch_dir)
        shutil.copy2(scratch_dir / example_rel, scratch_dir / solution_rel)

        pytest_cmd = [sys.executable, "-m", "pytest", "-q", test_rel]
        pytest_proc = subprocess.run(
            pytest_cmd, cwd=scratch_dir, capture_output=True, text=True, check=False
        )

        # 2. Regenerate etl_test.py in two fresh temporary workspaces
        spec_dir = (
            REPO_ROOT / ".problem-specifications"
            if (REPO_ROOT / ".problem-specifications").exists()
            else tmp_path / ".problem-specifications"
        )

        # Shim dataclasses._MISSING_TYPE for Python 3.15+ without altering repo files
        runner_code = (
            "import dataclasses, runpy, sys; "
            "setattr(dataclasses, '_MISSING_TYPE', getattr(dataclasses, '_MISSING_TYPE', type(dataclasses.MISSING))); "
            "sys.path.insert(0, 'bin'); sys.argv = sys.argv[1:]; "
            "runpy.run_path(sys.argv[0], run_name='__main__')"
        )

        gen_outputs = []
        gen_return_codes = []
        gen_stderrs = []
        for idx in (1, 2):
            ws = tmp_path / f"gen_{idx}"
            setup_gen_workspace(ws)
            gen_cmd = [
                sys.executable,
                "-c",
                runner_code,
                "bin/generate_tests.py",
                "-p",
                str(spec_dir),
                "etl",
            ]
            proc = subprocess.run(
                gen_cmd, cwd=ws, capture_output=True, text=True, check=False
            )
            gen_return_codes.append(proc.returncode)
            gen_stderrs.append(proc.stderr.strip())
            gen_file = ws / "exercises" / "practice" / "etl" / test_rel
            gen_outputs.append(gen_file.read_text(encoding="utf-8"))

    pytest_out = pytest_proc.stdout + "\n" + pytest_proc.stderr
    match = re.search(r"(\d+)\s+passed", pytest_out)
    passed_count = int(match.group(1)) if match else 0

    norm_1 = normalize_generated(gen_outputs[0])
    norm_2 = normalize_generated(gen_outputs[1])
    diff_lines = list(
        difflib.unified_diff(
            norm_1.splitlines(),
            norm_2.splitlines(),
            fromfile="gen_1/etl_test.py",
            tofile="gen_2/etl_test.py",
            lineterm="",
        )
    )
    missing_anchors = [t for t in ANCHOR_TESTS if f"def {t}(" not in norm_1]

    evidence = {
        "task": "R36-T032",
        "resolved_paths": {
            "solution": solution_rel,
            "test": test_rel,
            "example": example_rel,
            "tests_toml": ".meta/tests.toml",
            "template": ".meta/template.j2",
        },
        "tool_versions": {
            "python": sys.version.split()[0],
            "pytest": get_tool_version([sys.executable, "-m", "pytest", "--version"]),
            "generate_tests": get_tool_version(
                [sys.executable, str(REPO_ROOT / "bin" / "generate_tests.py"), "--version"]
            ),
        },
        "pytest_run": {
            "command": " ".join(pytest_cmd),
            "expected": {"return_code": 0, "passed_count_gt_zero": True},
            "actual": {
                "return_code": pytest_proc.returncode,
                "passed_count": passed_count,
                "stdout": pytest_proc.stdout.strip(),
            },
        },
        "regeneration_check": {
            "command": "python3 bin/generate_tests.py etl",
            "expected": {
                "return_codes": [0, 0],
                "normalized_diff_empty": True,
                "missing_anchors": [],
            },
            "actual": {
                "return_codes": gen_return_codes,
                "normalized_diff_empty": len(diff_lines) == 0,
                "diff_lines": diff_lines,
                "missing_anchors": missing_anchors,
                "stderrs": gen_stderrs,
            },
        },
    }

    evidence_path = OUT_DIR / "evidence.json"
    evidence_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")

    print(f"Executed tests passed: {passed_count}")
    print(f"Regeneration return codes: {gen_return_codes}")
    print(f"Normalized two-run diff lines: {len(diff_lines)}")
    print(f"Missing anchor tests: {missing_anchors}")
    print(f"Evidence saved to: {evidence_path}")

    if pytest_proc.returncode != 0 or passed_count == 0:
        print("ERROR: pytest failed or ran zero tests.", file=sys.stderr)
        return 1
    if any(rc != 0 for rc in gen_return_codes):
        print(f"ERROR: generate_tests.py failed: {gen_stderrs}", file=sys.stderr)
        return 1
    if diff_lines:
        print("ERROR: Two regenerations differed after normalization.", file=sys.stderr)
        return 1
    if missing_anchors:
        print(f"ERROR: Missing anchor tests: {missing_anchors}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
