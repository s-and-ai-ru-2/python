import importlib.util
import json
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "variable-length-quantity"
CONFIG_PATH = EXERCISE_DIR / ".meta" / "config.json"
OUT_DIR = Path(__file__).resolve().parent

# Three valid inputs from the 32-bit unsigned integer VLQ domain
BENCHMARK_CASES = [
    {
        "label": "1-byte (7-bit max)",
        "output_bytes": 1,
        "input": 0x7F,
        "expected": [0x7F],
        "while_iterations": 0,
    },
    {
        "label": "3-byte (21-bit max)",
        "output_bytes": 3,
        "input": 0x1FFFFF,
        "expected": [0xFF, 0xFF, 0x7F],
        "while_iterations": 2,
    },
    {
        "label": "5-byte (32-bit uint32 max)",
        "output_bytes": 5,
        "input": 0xFFFFFFFF,
        "expected": [0x8F, 0xFF, 0xFF, 0xFF, 0x7F],
        "while_iterations": 4,
    },
]

REPETITIONS = 7
CALLS_PER_REP = 10_000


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

    with tempfile.TemporaryDirectory(prefix="r36_t035_") as tmp:
        scratch_dir = Path(tmp) / "variable-length-quantity"
        shutil.copytree(EXERCISE_DIR, scratch_dir)
        shutil.copy2(scratch_dir / example_rel, scratch_dir / solution_rel)

        # 1. Run pytest in scratch exercise
        cmd = [sys.executable, "-m", "pytest", "-q", test_rel]
        proc = subprocess.run(
            cmd, cwd=scratch_dir, capture_output=True, text=True, check=False
        )

        # 2. Load reference from scratch copy to assert correctness & measure scaling
        mod = load_module(scratch_dir / solution_rel, "vlq_ref")
        encode_single = mod.encode_single

        measurements = []
        for case in BENCHMARK_CASES:
            actual = encode_single(case["input"])
            if actual != case["expected"]:
                print(
                    f"ASSERTION FAILED for {case['label']}: expected {case['expected']}, got {actual}",
                    file=sys.stderr,
                )
                return 1

            # In-process timing (excludes Python/pytest startup overhead)
            rep_ns_per_call = []
            val = case["input"]
            for _ in range(REPETITIONS):
                t0 = time.perf_counter_ns()
                for _ in range(CALLS_PER_REP):
                    encode_single(val)
                elapsed_ns = time.perf_counter_ns() - t0
                rep_ns_per_call.append(round(elapsed_ns / CALLS_PER_REP, 2))

            k = case["output_bytes"]
            iters = case["while_iterations"]
            measurements.append(
                {
                    "label": case["label"],
                    "input_hex": hex(case["input"]),
                    "output_bytes_k": k,
                    "expected": case["expected"],
                    "actual": actual,
                    "operations": {
                        "while_iterations": iters,
                        "bit_shifts": 1 + iters,
                        "bitwise_masks_and_ors": 1 + (2 * iters),
                        "list_appends": iters,
                        "reverse_slice_elements": k,
                    },
                    "repetitions_ns_per_call": rep_ns_per_call,
                    "median_ns_per_call": round(statistics.median(rep_ns_per_call), 2),
                }
            )

    output = proc.stdout + "\n" + proc.stderr
    match = re.search(r"(\d+)\s+passed", output)
    passed_count = int(match.group(1)) if match else 0

    evidence = {
        "task": "R36-T035",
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
        "scaling_measurements": {
            "repetitions": REPETITIONS,
            "calls_per_repetition": CALLS_PER_REP,
            "cases": measurements,
        },
    }

    evidence_path = OUT_DIR / "evidence.json"
    evidence_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")

    print(f"Executed tests passed: {passed_count}")
    for m in measurements:
        print(
            f"  {m['label']} (k={m['output_bytes_k']}): "
            f"while_iters={m['operations']['while_iterations']}, "
            f"median={m['median_ns_per_call']} ns/call"
        )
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
