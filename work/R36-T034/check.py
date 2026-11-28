import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "simple-cipher"
CONFIG_PATH = EXERCISE_DIR / ".meta" / "config.json"
OUT_DIR = Path(__file__).resolve().parent


def get_tool_version(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return (res.stdout.strip() or res.stderr.strip()).splitlines()[0]


def main() -> int:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    solution_rel = config["files"]["solution"][0]
    test_rel = config["files"]["test"][0]
    example_rel = config["files"]["example"][0]

    with tempfile.TemporaryDirectory(prefix="r36_t034_") as tmp:
        scratch_dir = Path(tmp) / "simple-cipher"
        shutil.copytree(EXERCISE_DIR, scratch_dir)
        shutil.copy2(scratch_dir / example_rel, scratch_dir / solution_rel)

        cmd = [sys.executable, "-m", "pytest", "-q", test_rel]
        proc = subprocess.run(
            cmd, cwd=scratch_dir, capture_output=True, text=True, check=False
        )

    output = proc.stdout + "\n" + proc.stderr
    match = re.search(r"(\d+)\s+passed", output)
    passed_count = int(match.group(1)) if match else 0

    evidence = {
        "task": "R36-T034",
        "resolved_paths": {
            "solution": solution_rel,
            "test": test_rel,
            "example": example_rel,
        },
        "command": " ".join(cmd),
        "tool_versions": {
            "python": sys.version.split()[0],
            "pytest": get_tool_version([sys.executable, "-m", "pytest", "--version"]),
        },
        "expected": {
            "return_code": 0,
            "passed_count_gt_zero": True,
        },
        "actual": {
            "return_code": proc.returncode,
            "passed_count": passed_count,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
        },
    }

    evidence_path = OUT_DIR / "evidence.json"
    evidence_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")

    print(f"Executed tests passed: {passed_count}")
    print(f"Evidence saved to: {evidence_path}")

    if proc.returncode != 0:
        print(f"ERROR: pytest exited with code {proc.returncode}", file=sys.stderr)
        print(output, file=sys.stderr)
        return proc.returncode

    if passed_count == 0:
        print("ERROR: Zero tests were executed/passed.", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
