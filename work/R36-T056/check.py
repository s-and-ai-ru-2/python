#!/usr/bin/env python3
"""Automated check for task R36-T056: two approaches to the proverb exercise.

Run from the repository root:

    python3 work/R36-T056/check.py

What it does, without touching the working tree:

1. Reads the solution, test and example paths from
   exercises/practice/proverb/.meta/config.json.
2. Copies the whole exercise (dotfiles included) into a temporary directory
   and, only in that copy, puts an implementation at the solution filename.
3. Runs ``python3 -m pytest -q`` there for:
   - the maintained reference (.meta/example.py),
   - the alternative in work/R36-T056/alternative.py,
   - the untouched learner stub (must still fail: the stub stays unsolved).
4. Checks every child return code and test count, and that the named cases
   test_zero_pieces, test_one_piece and test_two_pieces pass.
5. Calls both implementations directly on every test input and compares the
   expected and actual results.
6. Runs negative controls to prove the check itself fails on a wrong answer,
   on a zero-test run and on a non-zero child exit.
7. Confirms the two implementations use different techniques (not just
   renamed variables) and records a small memory/time measurement.
8. Writes everything to work/R36-T056/evidence.json and exits non-zero if any
   assertion fails.
"""

from __future__ import annotations

import ast
import datetime as dt
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

try:
    import tomllib
except ImportError:  # Python < 3.11 (the track supports 3.10)
    try:
        import tomli as tomllib
    except ImportError:
        tomllib = None

TASK = "R36-T056"
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
EXERCISE = REPO / "exercises" / "practice" / "proverb"
ALTERNATIVE = HERE / "alternative.py"
EVIDENCE = HERE / "evidence.json"
NAMED_CASES = ("test_zero_pieces", "test_one_piece", "test_two_pieces")
IGNORED_DIRS = ("__pycache__", ".pytest_cache")
CHILD_TIMEOUT = 300


class CheckFailed(AssertionError):
    """Raised when one of the task's assertions does not hold."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise CheckFailed(message)


def log(message: str) -> None:
    print(f"[{TASK}] {message}", flush=True)


# --------------------------------------------------------------------------
# Paths, test cases and test vectors
# --------------------------------------------------------------------------

def exercise_paths() -> dict[str, str]:
    """Return solution/test/example paths, as listed in .meta/config.json."""
    config = json.loads((EXERCISE / ".meta" / "config.json").read_text(encoding="utf-8"))
    files = config["files"]
    paths = {}
    for key in ("solution", "test", "example"):
        require(len(files[key]) == 1, f"expected exactly one {key} file, got {files[key]}")
        paths[key] = files[key][0]
        require((EXERCISE / paths[key]).is_file(), f"{key} file missing: {paths[key]}")
    return paths


def test_name(description: str) -> str:
    return "test_" + re.sub(r"[^a-z0-9]+", "_", description.lower()).strip("_")


def parse_tests_toml(text: str) -> dict[str, dict]:
    """tests.toml as a dict; falls back to a tiny parser when tomllib/tomli are missing."""
    if tomllib is not None:
        return tomllib.loads(text)
    table: dict[str, dict] = {}
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = table.setdefault(line[1:-1].strip(), {})
        elif "=" in line and current is not None:
            key, value = (part.strip() for part in line.split("=", 1))
            current[key] = {"true": True, "false": False}.get(value, value.strip('"'))
    return table


def enabled_cases() -> list[str]:
    """Canonical cases left enabled in tests.toml plus the track-specific ones."""
    toml = parse_tests_toml((EXERCISE / ".meta" / "tests.toml").read_text(encoding="utf-8"))
    names = [test_name(case["description"]) for case in toml.values()
             if case.get("include", True)]
    extra_file = EXERCISE / ".meta" / "additional_tests.json"
    if extra_file.exists():
        extra = json.loads(extra_file.read_text(encoding="utf-8"))
        names += [test_name(case["description"]) for case in extra["cases"]]
    return names


def test_vectors(test_file: Path) -> dict[str, dict]:
    """Read input, qualifier and expected list for every test from the test file."""
    tree = ast.parse(test_file.read_text(encoding="utf-8"))
    vectors = {}
    for node in ast.walk(tree):
        if not (isinstance(node, ast.FunctionDef) and node.name.startswith("test_")):
            continue
        input_data = qualifier = expected = None
        for inner in ast.walk(node):
            if (isinstance(inner, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == "input_data" for t in inner.targets)):
                input_data = ast.literal_eval(inner.value)
            if (isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute)
                    and inner.func.attr == "assertEqual"):
                call, expected_node = inner.args
                qualifier = next(ast.literal_eval(k.value) for k in call.keywords if k.arg == "qualifier")
                expected = ast.literal_eval(expected_node)
        require(input_data is not None and expected is not None,
                f"could not read the test vector for {node.name}")
        vectors[node.name] = {"input": input_data, "qualifier": qualifier, "expected": expected}
    return vectors


# --------------------------------------------------------------------------
# Working-tree safety
# --------------------------------------------------------------------------

def tree_digest(root: Path) -> str:
    """SHA-256 over every file (dotfiles included) below root."""
    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        if any(part in IGNORED_DIRS for part in path.relative_to(root).parts):
            continue
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def stub_is_unsolved(stub_source: str) -> bool:
    """True when every function in the learner stub only contains `pass` (or a docstring)."""
    functions = [n for n in ast.walk(ast.parse(stub_source)) if isinstance(n, ast.FunctionDef)]
    if not functions:
        return False
    for func in functions:
        for stmt in func.body:
            is_docstring = (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
                            and isinstance(stmt.value.value, str))
            if not (isinstance(stmt, ast.Pass) or is_docstring):
                return False
    return True


# --------------------------------------------------------------------------
# Scratch copies and child processes
# --------------------------------------------------------------------------

def child_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PYTHONPATH", None)
    return env


def scratch_exercise(tmp: Path, label: str, solution: str, implementation: str | None) -> Path:
    """Copy the exercise (dotfiles included); optionally replace the solution file in the copy."""
    dest = tmp / label / EXERCISE.name
    shutil.copytree(EXERCISE, dest, ignore=shutil.ignore_patterns(*IGNORED_DIRS))
    for dotted in (".meta/config.json", ".meta/example.py", ".docs/instructions.md"):
        require((dest / dotted).is_file(), f"{label}: dotfile {dotted} was not copied")
    if implementation is not None:
        (dest / solution).write_text(implementation, encoding="utf-8")
    return dest


def run_pytest(scratch: Path, test_file: str, extra_args: tuple[str, ...] = ()) -> dict:
    """Run `python3 -m pytest -q` in a scratch exercise and collect per-case outcomes."""
    junit = scratch.parent / "junit.xml"
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
           f"--junitxml={junit}", *extra_args, test_file]
    proc = subprocess.run(cmd, cwd=scratch, capture_output=True, text=True,
                          env=child_env(), timeout=CHILD_TIMEOUT)
    cases: dict[str, str] = {}
    if junit.exists():
        for case in ET.parse(junit).getroot().iter("testcase"):
            outcome = "passed"
            for tag in ("failure", "error", "skipped"):
                if case.find(tag) is not None:
                    outcome = {"failure": "failed", "error": "error", "skipped": "skipped"}[tag]
            cases[case.get("name")] = outcome
    summary = next((line.strip() for line in reversed(proc.stdout.splitlines())
                    if re.search(r"\b(passed|failed|error|errors|no tests ran|deselected)\b", line)), "")
    return {
        "command": ["python3", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                    "--junitxml=<scratch>/junit.xml", *extra_args, test_file],
        "returncode": proc.returncode,
        "summary": summary,
        "executed": sum(1 for outcome in cases.values() if outcome != "skipped"),
        "cases": cases,
        "stderr_tail": proc.stderr.strip().splitlines()[-5:],
    }


def verify_green(run: dict, expected_cases: list[str], label: str) -> None:
    """The assertions a passing implementation must meet."""
    require(run["returncode"] == 0, f"{label}: pytest exited with {run['returncode']} ({run['summary']})")
    require(run["executed"] > 0, f"{label}: zero tests were executed")
    missing = sorted(set(expected_cases) - set(run["cases"]))
    require(not missing, f"{label}: enabled cases did not run: {missing}")
    not_passed = sorted(name for name, outcome in run["cases"].items() if outcome != "passed")
    require(not not_passed, f"{label}: cases did not pass: {not_passed}")
    for name in NAMED_CASES:
        require(run["cases"].get(name) == "passed", f"{label}: named case {name} did not pass")
    match = re.search(r"(\d+) passed", run["summary"])
    require(match is not None and int(match.group(1)) == run["executed"],
            f"{label}: pytest summary '{run['summary']}' disagrees with {run['executed']} executed cases")


def expect_rejected(label: str, run: dict, expected_cases: list[str]) -> str:
    """A negative control: verify_green must refuse this run."""
    try:
        verify_green(run, expected_cases, label)
    except CheckFailed as reason:
        return str(reason)
    raise CheckFailed(f"negative control '{label}' was accepted, so the check is too weak")


DIRECT_CALL = r"""
import contextlib, importlib.util, io, json, sys
spec = importlib.util.spec_from_file_location("impl", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
vectors = json.loads(sys.stdin.read())
results = {}
for name, vector in vectors.items():
    with contextlib.redirect_stdout(io.StringIO()):
        results[name] = module.proverb(*vector["input"], qualifier=vector["qualifier"])
print(json.dumps(results))
"""


def direct_outputs(implementation: Path, vectors: dict) -> dict:
    proc = subprocess.run([sys.executable, "-I", "-c", DIRECT_CALL, str(implementation)],
                          input=json.dumps(vectors), capture_output=True, text=True,
                          env=child_env(), timeout=CHILD_TIMEOUT)
    require(proc.returncode == 0, f"direct call of {implementation.name} exited {proc.returncode}: {proc.stderr}")
    return json.loads(proc.stdout)


# --------------------------------------------------------------------------
# Approach comparison
# --------------------------------------------------------------------------

def approach_fingerprint(source: str) -> dict[str, bool]:
    """Which core techniques a proverb implementation uses."""
    nodes = list(ast.walk(ast.parse(source)))
    called = {n.func.id for n in nodes if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    called |= {n.func.attr for n in nodes if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    return {
        "pairs_with_zip": "zip" in called or "pairwise" in called,
        "slices_a_shifted_copy": any(isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Slice)
                                     for n in nodes),
        "list_comprehension": any(isinstance(n, ast.ListComp) for n in nodes),
        "explicit_for_loop": any(isinstance(n, ast.For) for n in nodes),
        "single_iterator_with_next": "iter" in called and "next" in called,
        "indexing_by_position": any(isinstance(n, ast.Subscript) and not isinstance(n.slice, ast.Slice)
                                    for n in nodes),
    }


def without_debug_prints(source: str) -> str:
    """Drop bare print(...) statements so the measurement compares techniques only."""
    tree = ast.parse(source)

    class Strip(ast.NodeTransformer):
        def visit_Expr(self, node):
            if (isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name)
                    and node.value.func.id == "print"):
                return None
            return node

    return ast.unparse(ast.fix_missing_locations(Strip().visit(tree)))


MEASURE = r"""
import importlib.util, json, sys, timeit, tracemalloc
def load(path):
    spec = importlib.util.spec_from_file_location("impl_" + str(abs(hash(path))), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.proverb
impls = {"reference": load(sys.argv[1]), "alternative": load(sys.argv[2])}
report = {}
for n, loops in ((7, 20000), (10000, 40)):
    items = [f"item{i}" for i in range(n)]
    row = {}
    for label, func in impls.items():
        func(*items, qualifier=None)
        tracemalloc.start()
        func(*items, qualifier=None)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        seconds = min(timeit.repeat(lambda: func(*items, qualifier=None), number=loops, repeat=3))
        row[label] = {"peak_bytes": peak, "microseconds_per_call": round(seconds / loops * 1e6, 3)}
    report[str(n)] = row
print(json.dumps(report))
"""


def measure(tmp: Path, reference_source: str) -> dict:
    """Informational only (timings vary by machine); not used as a pass/fail assertion."""
    clean_reference = tmp / "reference_without_debug_print.py"
    clean_reference.write_text(without_debug_prints(reference_source), encoding="utf-8")
    proc = subprocess.run([sys.executable, "-I", "-c", MEASURE, str(clean_reference), str(ALTERNATIVE)],
                          capture_output=True, text=True, env=child_env(), timeout=CHILD_TIMEOUT)
    require(proc.returncode == 0, f"measurement exited {proc.returncode}: {proc.stderr}")
    return json.loads(proc.stdout)


# --------------------------------------------------------------------------
# Tool versions
# --------------------------------------------------------------------------

def tool_versions() -> dict:
    def output(cmd):
        try:
            proc = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, timeout=60)
            return (proc.stdout or proc.stderr).strip() or f"exit {proc.returncode}"
        except (OSError, subprocess.TimeoutExpired) as exc:
            return f"unavailable: {exc}"

    try:
        from importlib.metadata import PackageNotFoundError, version
        try:
            subtests = version("pytest-subtests")
        except PackageNotFoundError:
            subtests = "not installed (not needed: proverb_test.py uses no subtests)"
    except ImportError:
        subtests = "unknown"
    return {
        "python": sys.version.split()[0],
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "pytest": output([sys.executable, "-m", "pytest", "--version"]),
        "pytest_subtests": subtests,
        "git_head": output(["git", "rev-parse", "HEAD"]),
    }


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def main() -> int:
    evidence: dict = {
        "task": TASK,
        "exercise": "exercises/practice/proverb",
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "status": "fail",
    }
    try:
        evidence["tool_versions"] = tool_versions()
        paths = exercise_paths()
        evidence["paths_from_config_json"] = paths
        expected_cases = enabled_cases()
        evidence["enabled_cases"] = expected_cases

        test_file = EXERCISE / paths["test"]
        vectors = test_vectors(test_file)
        require(sorted(vectors) == sorted(expected_cases),
                f"test file cases {sorted(vectors)} != enabled cases {sorted(expected_cases)}")
        for name in NAMED_CASES:
            require(name in vectors, f"named case {name} is missing from {paths['test']}")

        stub_path = EXERCISE / paths["solution"]
        stub_source = stub_path.read_text(encoding="utf-8")
        reference_source = (EXERCISE / paths["example"]).read_text(encoding="utf-8")
        alternative_source = ALTERNATIVE.read_text(encoding="utf-8")
        before = tree_digest(EXERCISE)
        evidence["working_tree"] = {"exercise_sha256_before": before}

        with tempfile.TemporaryDirectory(prefix=f"{TASK}-") as tmp_name:
            tmp = Path(tmp_name)
            runs = {}

            # 1. The maintained reference and the alternative must both be green.
            for label, source in (("reference", reference_source), ("alternative", alternative_source)):
                scratch = scratch_exercise(tmp, label, paths["solution"], source)
                runs[label] = run_pytest(scratch, paths["test"])
                verify_green(runs[label], expected_cases, label)
                log(f"{label}: {runs[label]['summary']} (exit {runs[label]['returncode']})")

            require(set(runs["reference"]["cases"]) == set(runs["alternative"]["cases"]),
                    "reference and alternative did not run the same test cases")

            # 2. The untouched learner stub must still fail every case.
            scratch = scratch_exercise(tmp, "learner_stub", paths["solution"], None)
            runs["learner_stub"] = run_pytest(scratch, paths["test"])
            stub_run = runs["learner_stub"]
            require(stub_is_unsolved(stub_source), f"{paths['solution']} is no longer an unsolved stub")
            require(stub_run["returncode"] != 0, "the learner stub passed the tests, so it is not unsolved")
            require(stub_run["executed"] == len(expected_cases)
                    and all(o in ("failed", "error") for o in stub_run["cases"].values()),
                    f"the learner stub should fail every case, got {stub_run['cases']}")
            log(f"learner stub still unsolved: {stub_run['summary']} (exit {stub_run['returncode']})")

            # 3. Negative controls: the check must reject bad runs.
            mutant_source = reference_source.replace("was lost.", "were lost.")
            require(mutant_source != reference_source, "could not build the mutant")
            scratch = scratch_exercise(tmp, "mutant", paths["solution"], mutant_source)
            runs["mutant_wrong_wording"] = run_pytest(scratch, paths["test"])
            scratch = scratch_exercise(tmp, "zero_tests", paths["solution"], reference_source)
            runs["zero_test_run"] = run_pytest(scratch, paths["test"], ("-k", "no_such_case"))
            all_passed = {name: "passed" for name in expected_cases}
            synthetic_zero = {"returncode": 0, "summary": "", "executed": 0, "cases": {}}
            synthetic_exit = {"returncode": 1, "summary": f"{len(expected_cases)} passed",
                              "executed": len(expected_cases), "cases": all_passed}
            negative_controls = {
                "assertion_failure (mutant says 'were lost')":
                    expect_rejected("mutant", runs["mutant_wrong_wording"], expected_cases),
                "zero_test_run (pytest -k no_such_case)":
                    expect_rejected("zero-test run", runs["zero_test_run"], expected_cases),
                "zero_tests_with_exit_0 (synthetic)":
                    expect_rejected("synthetic zero", synthetic_zero, expected_cases),
                "non_zero_exit_with_all_passed (synthetic)":
                    expect_rejected("synthetic exit", synthetic_exit, expected_cases),
            }
            evidence["negative_controls_rejected_with"] = negative_controls
            log(f"negative controls rejected: {len(negative_controls)}/{len(negative_controls)}")

            # 4. Expected versus actual, calling each implementation directly.
            reference_copy = tmp / "reference" / EXERCISE.name / paths["solution"]
            alternative_copy = tmp / "alternative" / EXERCISE.name / paths["solution"]
            reference_out = direct_outputs(reference_copy, vectors)
            alternative_out = direct_outputs(alternative_copy, vectors)
            comparison = {}
            for name, vector in vectors.items():
                row = dict(vector)
                row["reference_actual"] = reference_out[name]
                row["alternative_actual"] = alternative_out[name]
                row["match"] = reference_out[name] == vector["expected"] == alternative_out[name]
                comparison[name] = row
                require(row["match"], f"{name}: expected {vector['expected']}, reference gave "
                                      f"{reference_out[name]}, alternative gave {alternative_out[name]}")
            evidence["expected_vs_actual"] = comparison
            log(f"expected == actual for both implementations on {len(comparison)} inputs")

            # 5. Two genuinely different techniques, not a renamed copy.
            fingerprints = {"reference": approach_fingerprint(reference_source),
                            "alternative": approach_fingerprint(alternative_source)}
            evidence["approach_fingerprints"] = fingerprints
            ref, alt = fingerprints["reference"], fingerprints["alternative"]
            require(ref["pairs_with_zip"] and ref["slices_a_shifted_copy"],
                    "the reference no longer pairs items with zip over a shifted slice")
            require(not alt["pairs_with_zip"] and not alt["slices_a_shifted_copy"]
                    and not alt["indexing_by_position"],
                    "the alternative still pairs items by zip, slicing or indexing")
            require(alt["explicit_for_loop"] and alt["single_iterator_with_next"],
                    "the alternative should walk one iterator and carry the previous item")
            log("approaches differ: zip over a shifted slice vs. one iterator carrying the previous item")

            # 6. The hint: worked example and trade-off, but no solution listing.
            hints_file = EXERCISE / ".docs" / "hints.md"
            require(hints_file.is_file(), "exercises/practice/proverb/.docs/hints.md is missing")
            hints = hints_file.read_text(encoding="utf-8")
            hint_checks = {
                "has_approach_section": "## Choosing an approach" in hints,
                "worked_example_uses_exercise_inputs": all(w in hints for w in ("nail", "shoe", "horse")),
                "worked_example_shows_a_line": "For want of a nail the shoe was lost." in hints,
                "covers_zero_one_two_inputs": all(w in hints for w in ("zero inputs", "one input", "two inputs")),
                "states_a_trade_off": "The cost is" in hints and "memory" in hints,
                "no_solution_listing": ("def " not in hints and "return " not in hints
                                        and "```python" not in hints),
            }
            evidence["hint_checks"] = hint_checks
            failed_hint_checks = [name for name, ok in hint_checks.items() if not ok]
            require(not failed_hint_checks, f"hints.md checks failed: {failed_hint_checks}")
            log("hints.md has a worked example and a trade-off, and no solution listing")

            # 7. Informational measurement of extra memory and work.
            evidence["measurement"] = {
                "note": ("Informational, not asserted. The reference is measured with its "
                         "debug print(rhyme_items) removed so only the techniques are compared."),
                "results": measure(tmp, reference_source),
            }
            evidence["pytest_runs"] = runs

        after = tree_digest(EXERCISE)
        evidence["working_tree"]["exercise_sha256_after"] = after
        require(before == after, "the exercise directory changed while the check ran")
        require(stub_path.read_text(encoding="utf-8") == stub_source, "the learner stub was modified")
        log("working tree unchanged")

        evidence["status"] = "pass"
        return 0
    except CheckFailed as failure:
        evidence["error"] = str(failure)
        log(f"FAILED: {failure}")
        return 1
    except Exception as exc:  # noqa: BLE001 - any crash must make the check fail
        evidence["error"] = f"{type(exc).__name__}: {exc}"
        log(f"FAILED with an unexpected error: {type(exc).__name__}: {exc}")
        return 1
    finally:
        EVIDENCE.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
        if evidence["status"] == "pass":
            log(f"check passed; evidence written to {EVIDENCE.relative_to(REPO)}")


if __name__ == "__main__":
    sys.exit(main())
