#!/usr/bin/env python3
"""Automated check for task R36-T060: the subtle contract cases in rail-fence-cipher.

Run from the repository root:

    python3 work/R36-T060/check.py

What it does, without touching the working tree:

1. Reads the solution, test and example paths from
   exercises/practice/rail-fence-cipher/.meta/config.json.
2. Copies the whole exercise (dotfiles included) into a temporary directory
   and, only in that copy, puts the reference at the solution filename; runs
   ``python3 -m pytest -q`` there for the reference and the untouched learner
   stub (which must still fail: it stays unsolved).
3. Checks every child return code, the number of executed cases and that the
   named cases test_encode_with_two_rails, test_encode_with_three_rails and
   test_encode_with_ending_in_the_middle pass, and runs negative controls
   (wrong answer, zero-test run, non-zero child exit).
4. Reproduces every test input against the reference by calling it directly.
5. Parses the decision table in hints.md and checks every row against the
   exact test input, the expected output, the reference's output and an
   independent zig-zag computation (stroke length, where the message ends,
   the contents of each rail).
6. Checks that the hint adds no exception rule, coercion or ordering
   requirement the specification does not make, and that it states plainly
   which inputs are unspecified. The reference's behaviour on those inputs is
   recorded for information only.
7. Writes everything to work/R36-T060/evidence.json and exits non-zero if any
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


TASK = "R36-T060"
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
EXERCISE = REPO / "exercises" / "practice" / "rail-fence-cipher"
HINTS = EXERCISE / ".docs" / "hints.md"
EVIDENCE = HERE / "evidence.json"
NAMED_CASES = (
    "test_encode_with_two_rails",
    "test_encode_with_three_rails",
    "test_encode_with_ending_in_the_middle",
)
# Words that would impose an exception rule, a coercion or an extra ordering rule.
FORBIDDEN_IN_HINT = ("raise", "ValueError", "TypeError", ".upper(", ".lower(", "strip(", "isalpha",
                     "must be sorted", "must reject", "must raise")
# Inputs the exercise does not specify; the reference is probed on them for information only.
UNSPECIFIED_PROBES = [("encode", "", 3), ("encode", "HELLO", 1), ("encode", "HELLO", 0),
                      ("encode", "HELLO", -1), ("encode", "WE ARE", 3), ("decode", "", 3)]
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


def enabled_case_count() -> int:
    """Canonical cases left enabled in tests.toml, plus any track-specific ones."""
    toml = parse_tests_toml((EXERCISE / ".meta" / "tests.toml").read_text(encoding="utf-8"))
    count = sum(1 for case in toml.values() if case.get("include", True))
    extra_file = EXERCISE / ".meta" / "additional_tests.json"
    if extra_file.exists():
        count += len(json.loads(extra_file.read_text(encoding="utf-8"))["cases"])
    return count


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




# --------------------------------------------------------------------------
# Test vectors and direct calls
# --------------------------------------------------------------------------

def test_vectors(test_file: Path) -> dict[str, dict]:
    """function, message, rails and expected string for every test."""
    tree = ast.parse(test_file.read_text(encoding="utf-8"))
    vectors = {}
    for node in ast.walk(tree):
        if not (isinstance(node, ast.FunctionDef) and node.name.startswith("test_")):
            continue
        for inner in ast.walk(node):
            if (isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute)
                    and inner.func.attr.startswith("assert")):
                call, expected = inner.args
                require(isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                        and call.func.id in ("encode", "decode") and len(call.args) == 2,
                        f"unexpected assertion in {node.name}")
                message, rails = (ast.literal_eval(arg) for arg in call.args)
                vectors[node.name] = {"function": call.func.id, "message": message, "rails": rails,
                                      "expected": ast.literal_eval(expected)}
        require(node.name in vectors, f"could not read the test vector for {node.name}")
    return vectors


DIRECT_CALL = r"""
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("impl", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
results = {}
for name, call in json.loads(sys.stdin.read()).items():
    try:
        results[name] = {"returned": getattr(module, call["function"])(call["message"], call["rails"])}
    except Exception as exc:
        results[name] = {"raised": type(exc).__name__ + ": " + str(exc)}
print(json.dumps(results))
"""


def direct_outputs(implementation: Path, calls: dict) -> dict:
    proc = subprocess.run([sys.executable, "-I", "-c", DIRECT_CALL, str(implementation)],
                          input=json.dumps(calls), capture_output=True, text=True,
                          env=child_env(), timeout=CHILD_TIMEOUT)
    require(proc.returncode == 0, f"direct call of {implementation} exited {proc.returncode}: {proc.stderr}")
    return json.loads(proc.stdout)


# --------------------------------------------------------------------------
# An independent zig-zag, used to check the hint's decision table
# --------------------------------------------------------------------------

def rail_of(position: int, rails: int) -> int:
    stroke = 2 * (rails - 1)
    offset = position % stroke
    return offset if offset < rails else stroke - offset


def fence(message: str, rails: int) -> list[str]:
    rows = [""] * rails
    for position, char in enumerate(message):
        rows[rail_of(position, rails)] += char
    return rows


def table_rows(markdown: str, first_cell_prefix: str) -> list[list[str]]:
    rows = []
    for line in markdown.splitlines():
        if line.startswith(f"| {first_cell_prefix}"):
            rows.append([cell.strip() for cell in line.strip().strip("|").split("|")])
    return rows


def unquote(cell: str) -> str:
    match = re.fullmatch(r'`"(.*)"`(?: \((\d+)\))?', cell)
    require(match is not None, f"cannot read the quoted string in table cell {cell!r}")
    return match.group(1)


def check_decision_table(hints: str, vectors: dict, reference_out: dict) -> dict:
    rows = table_rows(hints, "`test_encode_")
    report = {}
    for cells in rows:
        require(len(cells) == 7, f"decision table row has {len(cells)} cells, expected 7: {cells}")
        name = cells[0].strip("`")
        require(name in vectors, f"decision table names an unknown test {name}")
        vector = vectors[name]
        message, rails = vector["message"], vector["rails"]
        stroke = 2 * (rails - 1)
        full, extra = divmod(len(message), stroke)
        last_rail = rail_of(len(message) - 1, rails)
        expected_rows = fence(message, rails)
        ends = f"{full} full stroke{'s' if full != 1 else ''}" + (f" + {extra}" if extra else "")
        checks = {
            "message_matches_test": unquote(cells[1]) == message,
            "length_matches": cells[1].endswith(f"({len(message)})"),
            "rails_match_test": cells[2] == f"`{rails}`",
            "stroke_length": cells[3] == str(stroke),
            "where_it_ends": cells[4].startswith(ends) and cells[4].endswith(f"on rail {last_rail}"),
            "rail_contents": [part.strip("` ") for part in cells[5].split("·")] == expected_rows,
            "expected_matches_test": unquote(cells[6]) == vector["expected"],
            "reference_agrees": reference_out[name].get("returned") == vector["expected"],
            "independent_zigzag_agrees": "".join(expected_rows) == vector["expected"],
        }
        report[name] = {"cells": cells, "computed": {"stroke": stroke, "full_strokes": full, "extra": extra,
                                                      "last_rail": last_rail, "rails": expected_rows},
                        "checks": checks}
        failed = [key for key, ok in checks.items() if not ok]
        require(not failed, f"decision table row {name} does not match: {failed}")
    require(sorted(report) == sorted(NAMED_CASES),
            f"decision table covers {sorted(report)}, expected exactly {sorted(NAMED_CASES)}")

    # The position table for the 'ending in the middle' case.
    middle = vectors["test_encode_with_ending_in_the_middle"]
    letters = table_rows(hints, "letter")
    rails_row = table_rows(hints, "rail ")
    require(len(letters) == 1 and len(rails_row) == 1, "hints.md should have one letter row and one rail row")
    require(letters[0][1:] == list(middle["message"]), f"letter row {letters[0][1:]} != {list(middle['message'])}")
    computed = [str(rail_of(p, middle["rails"])) for p in range(len(middle["message"]))]
    require(rails_row[0][1:] == computed, f"rail row {rails_row[0][1:]} != computed {computed}")
    report["position_table (ending in the middle)"] = {"letters": letters[0][1:], "rails": computed}
    return report


def check_no_extra_rules(hints: str) -> dict:
    lowered = hints.lower()
    found = [word for word in FORBIDDEN_IN_HINT if word.lower() in lowered]
    unspecified = hints.split("## What the exercise leaves unspecified", 1)
    checks = {
        "no_exception_coercion_or_ordering_rule_imposed": not found,
        "has_unspecified_section": len(unspecified) == 2,
        "unspecified_names_few_rails": len(unspecified) == 2 and "fewer than two rails" in unspecified[1],
        "unspecified_names_empty_message": len(unspecified) == 2 and "empty message" in unspecified[1],
        "unspecified_names_spaces": len(unspecified) == 2 and "spaces" in unspecified[1],
        "unspecified_says_no_required_error": len(unspecified) == 2 and "no required error" in unspecified[1],
    }
    require(not found, f"hints.md imposes rules the specification does not make: {found}")
    failed = [key for key, ok in checks.items() if not ok]
    require(not failed, f"hints.md unspecified-behaviour checks failed: {failed}")
    return checks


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
            subtests = "not installed (not needed: rail_fence_cipher_test.py uses no subtests)"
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
        "exercise": "exercises/practice/rail-fence-cipher",
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "status": "fail",
    }
    try:
        evidence["tool_versions"] = tool_versions()
        paths = exercise_paths()
        evidence["paths_from_config_json"] = paths

        test_file = EXERCISE / paths["test"]
        vectors = test_vectors(test_file)
        expected_cases = sorted(vectors)
        enabled = enabled_case_count()
        evidence["enabled_cases"] = {"count_from_tests_toml": enabled, "test_functions": expected_cases}
        require(len(expected_cases) == enabled,
                f"{paths['test']} has {len(expected_cases)} tests but tests.toml enables {enabled}")
        for name in NAMED_CASES:
            require(name in vectors, f"named case {name} is missing from {paths['test']}")

        stub_path = EXERCISE / paths["solution"]
        stub_source = stub_path.read_text(encoding="utf-8")
        reference_source = (EXERCISE / paths["example"]).read_text(encoding="utf-8")
        before = tree_digest(EXERCISE)
        evidence["working_tree"] = {"exercise_sha256_before": before}

        with tempfile.TemporaryDirectory(prefix=f"{TASK}-") as tmp_name:
            tmp = Path(tmp_name)
            runs = {}

            # 1. The maintained reference must be green.
            scratch = scratch_exercise(tmp, "reference", paths["solution"], reference_source)
            runs["reference"] = run_pytest(scratch, paths["test"])
            verify_green(runs["reference"], expected_cases, "reference")
            log(f"reference: {runs['reference']['summary']} (exit {runs['reference']['returncode']})")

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

            # 3. Negative controls. The mutant reads characters in zig-zag order instead of rail order.
            mutant_source = reference_source.replace("for _, idx in sorted(fence))", "for _, idx in fence)")
            require(mutant_source != reference_source, "could not build the mutant")
            scratch = scratch_exercise(tmp, "mutant", paths["solution"], mutant_source)
            runs["mutant_unsorted_rails"] = run_pytest(scratch, paths["test"])
            scratch = scratch_exercise(tmp, "zero_tests", paths["solution"], reference_source)
            runs["zero_test_run"] = run_pytest(scratch, paths["test"], ("-k", "no_such_case"))
            all_passed = {name: "passed" for name in expected_cases}
            synthetic_zero = {"returncode": 0, "summary": "", "executed": 0, "cases": {}}
            synthetic_exit = {"returncode": 1, "summary": f"{len(expected_cases)} passed",
                              "executed": len(expected_cases), "cases": all_passed}
            negative_controls = {
                "assertion_failure (mutant skips sorting by rail)":
                    expect_rejected("mutant", runs["mutant_unsorted_rails"], expected_cases),
                "zero_test_run (pytest -k no_such_case)":
                    expect_rejected("zero-test run", runs["zero_test_run"], expected_cases),
                "zero_tests_with_exit_0 (synthetic)":
                    expect_rejected("synthetic zero", synthetic_zero, expected_cases),
                "non_zero_exit_with_all_passed (synthetic)":
                    expect_rejected("synthetic exit", synthetic_exit, expected_cases),
            }
            evidence["negative_controls_rejected_with"] = negative_controls
            log(f"negative controls rejected: {len(negative_controls)}/{len(negative_controls)}")

            # 4. Reproduce every test input against the reference.
            reference_copy = tmp / "reference" / EXERCISE.name / paths["solution"]
            reference_out = direct_outputs(reference_copy, vectors)
            comparison = {}
            for name, vector in vectors.items():
                actual = reference_out[name].get("returned")
                comparison[name] = dict(vector, actual=reference_out[name], match=actual == vector["expected"])
                require(actual == vector["expected"], f"{name}: expected {vector['expected']!r}, got {reference_out[name]}")
            evidence["expected_vs_actual"] = comparison
            log(f"expected == actual for the reference on {len(comparison)} inputs")

            # 5. The hint's decision table against the exact tests.
            require(HINTS.is_file(), "exercises/practice/rail-fence-cipher/.docs/hints.md is missing")
            hints = HINTS.read_text(encoding="utf-8")
            evidence["decision_table"] = check_decision_table(hints, vectors, reference_out)
            log("decision table matches the three selected test inputs and outcomes")

            # 6. No extra rules; unspecified inputs stated, and probed for information only.
            evidence["no_extra_rules"] = check_no_extra_rules(hints)
            probes = {f"{fn}({msg!r}, {rails})": {"function": fn, "message": msg, "rails": rails}
                      for fn, msg, rails in UNSPECIFIED_PROBES}
            probe_out = direct_outputs(reference_copy, probes)
            evidence["unspecified_inputs_reference_behaviour"] = {
                "note": "Informational only: the exercise does not specify these, so nothing is asserted.",
                "results": probe_out,
            }
            follows = direct_outputs(reference_copy, {"x": {"function": "encode", "message": "HI", "rails": 5}})
            require(follows["x"].get("returned") == "HI",
                    "the hint says more rails than characters gives the message back, but the reference disagrees")
            evidence["follows_from_description"] = {"encode('HI', 5)": follows["x"]}
            log("hint imposes no extra exception, coercion or ordering rule; unspecified inputs are named")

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
