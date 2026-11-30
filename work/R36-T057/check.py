#!/usr/bin/env python3
"""Automated check for task R36-T057: Python-specific guidance for run-length-encoding.

Run from the repository root:

    python3 work/R36-T057/check.py

What it does, without touching the working tree:

1. Reads the solution, test and example paths from
   exercises/practice/run-length-encoding/.meta/config.json.
2. Copies the whole exercise (dotfiles included) into a temporary directory
   and, only in that copy, puts the reference at the solution filename.
3. Runs ``python3 -m pytest -q`` there for the maintained reference and for
   the untouched learner stub (which must still fail: it stays unsolved).
4. Checks every child return code, the number of executed cases and that the
   named cases test_encode_empty_string,
   test_encode_single_characters_only_are_encoded_without_count and
   test_encode_string_with_no_single_characters pass.
5. Calls the reference directly on every test input and compares expected and
   actual results.
6. Runs negative controls to prove the check fails on a wrong answer, on a
   zero-test run and on a non-zero child exit. The wrong answer is the very
   pitfall the hint describes: matching one digit (\\d) instead of all of them.
7. Confirms the construct the hint teaches (re.sub with a function
   replacement) is really what decode uses, and records what decode does for
   iteration, mutation versus copying, and exceptions.
8. Runs the micro-example published in hints.md and asserts both printed
   lines, which must also match the output block shown in the hint.
9. Writes everything to work/R36-T057/evidence.json and exits non-zero if any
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

TASK = "R36-T057"
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
EXERCISE = REPO / "exercises" / "practice" / "run-length-encoding"
HINTS = EXERCISE / ".docs" / "hints.md"
EVIDENCE = HERE / "evidence.json"
NAMED_CASES = (
    "test_encode_empty_string",
    "test_encode_single_characters_only_are_encoded_without_count",
    "test_encode_string_with_no_single_characters",
)
# The two lines the hint's micro-example must print, in order.
MICRO_EXAMPLE_OUTPUT = ["a<1>b<22>c", "a<1>b<2><2>c"]
# The exercise-level pitfall stated in the hint: one-digit matching turns 12W into 1WW.
PITFALL_INPUT, PITFALL_RIGHT, PITFALL_WRONG = "12W", "W" * 12, "1WW"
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


def call_tree(node: ast.AST):
    """encode("x") -> ["encode", "x"]; decode(encode("x")) -> ["decode", ["encode", "x"]]."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        require(node.func.id in ("encode", "decode") and len(node.args) == 1,
                f"unexpected call in tests: {ast.dump(node)}")
        return [node.func.id, call_tree(node.args[0])]
    return ast.literal_eval(node)


def test_vectors(test_file: Path) -> dict[str, dict]:
    """Read the call and expected string for every test from the test file."""
    tree = ast.parse(test_file.read_text(encoding="utf-8"))
    vectors = {}
    for node in ast.walk(tree):
        if not (isinstance(node, ast.FunctionDef) and node.name.startswith("test_")):
            continue
        for inner in ast.walk(node):
            if (isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute)
                    and inner.func.attr.startswith("assert")):
                call, expected = inner.args
                vectors[node.name] = {"call": call_tree(call), "expected": ast.literal_eval(expected)}
        require(node.name in vectors, f"could not read the test vector for {node.name}")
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
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("impl", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
def evaluate(call):
    if isinstance(call, list):
        name, argument = call
        return getattr(module, name)(evaluate(argument))
    return call
calls = json.loads(sys.stdin.read())
print(json.dumps({name: evaluate(call) for name, call in calls.items()}))
"""


def direct_outputs(implementation: Path, calls: dict) -> dict:
    proc = subprocess.run([sys.executable, "-I", "-c", DIRECT_CALL, str(implementation)],
                          input=json.dumps(calls), capture_output=True, text=True,
                          env=child_env(), timeout=CHILD_TIMEOUT)
    require(proc.returncode == 0, f"direct call of {implementation} exited {proc.returncode}: {proc.stderr}")
    return json.loads(proc.stdout)


# --------------------------------------------------------------------------
# What decode actually uses
# --------------------------------------------------------------------------

def decode_examination(reference_source: str) -> dict:
    """Look at decode for the three candidate topics: iteration, mutation/copying, exceptions."""
    tree = ast.parse(reference_source)
    sub_names = {alias.asname or alias.name for node in ast.walk(tree)
                 if isinstance(node, ast.ImportFrom) and node.module == "re"
                 for alias in node.names if alias.name == "sub"}
    decode = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "decode"), None)
    require(decode is not None, "the reference has no decode function")
    nodes = list(ast.walk(decode))

    sub_calls = [n for n in nodes if isinstance(n, ast.Call) and (
        (isinstance(n.func, ast.Name) and n.func.id in sub_names)
        or (isinstance(n.func, ast.Attribute) and n.func.attr == "sub"
            and isinstance(n.func.value, ast.Name) and n.func.value.id == "re"))]
    pattern = repl_kind = None
    if sub_calls:
        call = sub_calls[0]
        pattern = ast.literal_eval(call.args[0]) if call.args else None
        repl = call.args[1] if len(call.args) > 1 else None
        repl_kind = type(repl).__name__ if repl is not None else None

    mutations = [ast.unparse(n) for n in nodes if isinstance(n, ast.AugAssign) or (
        isinstance(n, ast.Assign) and any(isinstance(t, (ast.Subscript, ast.Attribute)) for t in n.targets))
        or (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and n.func.attr in ("append", "extend", "insert", "pop", "remove", "clear", "update"))]
    raises_or_catches = [type(n).__name__ for n in nodes if isinstance(n, (ast.Raise, ast.Try))]
    explicit_loops = [type(n).__name__ for n in nodes if isinstance(n, (ast.For, ast.While))]

    return {
        "decode_source": ast.unparse(decode),
        "iteration": {
            "used": bool(sub_calls),
            "how": "re.sub walks the string left to right over non-overlapping matches "
                   "and calls the replacement once per match",
            "re_sub_pattern": pattern,
            "replacement_is_a": repl_kind,
            "explicit_loops_in_decode": explicit_loops,
        },
        "mutation_versus_copying": {
            "mutating_statements_in_decode": mutations,
            "note": "str is immutable; re.sub returns a new string and the argument is left as it was",
        },
        "exception_contract": {
            "raise_or_try_in_decode": raises_or_catches,
            "note": "decode neither raises nor catches; text outside the pattern is copied unchanged",
        },
        "selected": "iteration (re.sub with a function replacement)",
    }


# --------------------------------------------------------------------------
# The hint's micro-example
# --------------------------------------------------------------------------

def hint_blocks(hints: str) -> tuple[str, list[str]]:
    """The python block of the Python-specific section and the text block after 'Output:'."""
    section = hints.split("## Python-specific", 1)
    require(len(section) == 2, "hints.md has no '## Python-specific' section")
    code = re.search(r"```python\n(.*?)```", section[1], re.S)
    output = re.search(r"Output:\s*\n\s*```text\n(.*?)```", section[1], re.S)
    require(code is not None, "hints.md has no python micro-example")
    require(output is not None, "hints.md shows no 'Output:' block for the micro-example")
    return code.group(1), output.group(1).splitlines()


def run_micro_example(tmp: Path, code: str) -> dict:
    script = tmp / "micro_example.py"
    script.write_text(code, encoding="utf-8")
    proc = subprocess.run([sys.executable, "-I", str(script)], cwd=tmp, capture_output=True,
                          text=True, env=child_env(), timeout=CHILD_TIMEOUT)
    return {"returncode": proc.returncode, "stdout_lines": proc.stdout.splitlines(),
            "stderr_tail": proc.stderr.strip().splitlines()[-5:]}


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
            subtests = "not installed (not needed: run_length_encoding_test.py uses no subtests)"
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
        "exercise": "exercises/practice/run-length-encoding",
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

            # 3. Negative controls. The mutant is the pitfall from the hint: \d instead of \d+.
            mutant_source = reference_source.replace(r"(\d+)(\D)", r"(\d)(\D)")
            require(mutant_source != reference_source, "could not build the one-digit mutant")
            scratch = scratch_exercise(tmp, "mutant", paths["solution"], mutant_source)
            runs["mutant_one_digit"] = run_pytest(scratch, paths["test"])
            scratch = scratch_exercise(tmp, "zero_tests", paths["solution"], reference_source)
            runs["zero_test_run"] = run_pytest(scratch, paths["test"], ("-k", "no_such_case"))
            all_passed = {name: "passed" for name in expected_cases}
            synthetic_zero = {"returncode": 0, "summary": "", "executed": 0, "cases": {}}
            synthetic_exit = {"returncode": 1, "summary": f"{len(expected_cases)} passed",
                              "executed": len(expected_cases), "cases": all_passed}
            negative_controls = {
                "assertion_failure (mutant matches one digit: \\d instead of \\d+)":
                    expect_rejected("mutant", runs["mutant_one_digit"], expected_cases),
                "zero_test_run (pytest -k no_such_case)":
                    expect_rejected("zero-test run", runs["zero_test_run"], expected_cases),
                "zero_tests_with_exit_0 (synthetic)":
                    expect_rejected("synthetic zero", synthetic_zero, expected_cases),
                "non_zero_exit_with_all_passed (synthetic)":
                    expect_rejected("synthetic exit", synthetic_exit, expected_cases),
            }
            evidence["negative_controls_rejected_with"] = negative_controls
            log(f"negative controls rejected: {len(negative_controls)}/{len(negative_controls)}")

            # 4. Expected versus actual, calling the reference directly.
            reference_copy = tmp / "reference" / EXERCISE.name / paths["solution"]
            actual = direct_outputs(reference_copy, {n: v["call"] for n, v in vectors.items()})
            comparison = {}
            for name, vector in vectors.items():
                row = dict(vector, actual=actual[name], match=actual[name] == vector["expected"])
                comparison[name] = row
                require(row["match"], f"{name}: expected {vector['expected']!r}, got {actual[name]!r}")
            evidence["expected_vs_actual"] = comparison
            log(f"expected == actual for the reference on {len(comparison)} inputs")

            # 5. The construct the hint teaches is really what decode uses.
            examination = decode_examination(reference_source)
            evidence["decode_examination"] = examination
            iteration = examination["iteration"]
            require(iteration["used"], "decode does not call re.sub any more")
            require(iteration["re_sub_pattern"] is not None and r"\d+" in iteration["re_sub_pattern"],
                    f"decode's pattern {iteration['re_sub_pattern']!r} no longer reads whole counts with \\d+")
            require(iteration["replacement_is_a"] in ("Lambda", "Name", "Attribute"),
                    "decode's re.sub replacement is not a function")
            require(not examination["mutation_versus_copying"]["mutating_statements_in_decode"],
                    "decode now mutates something; the hint's 'returns a new string' needs revisiting")
            require(not examination["exception_contract"]["raise_or_try_in_decode"],
                    "decode now raises or catches; the hint should cover that contract")
            log("decode uses re.sub with a function replacement and pattern containing \\d+")

            # 6. The exercise-level pitfall stated in the hint.
            mutant_copy = tmp / "mutant" / EXERCISE.name / paths["solution"]
            pitfall = {
                "input": PITFALL_INPUT,
                "reference_whole_count": direct_outputs(reference_copy, {"x": ["decode", PITFALL_INPUT]})["x"],
                "one_digit_mutant": direct_outputs(mutant_copy, {"x": ["decode", PITFALL_INPUT]})["x"],
            }
            evidence["exercise_pitfall"] = pitfall
            require(pitfall["reference_whole_count"] == PITFALL_RIGHT,
                    f"reference decodes {PITFALL_INPUT!r} to {pitfall['reference_whole_count']!r}")
            require(pitfall["one_digit_mutant"] == PITFALL_WRONG,
                    f"one-digit pattern decodes {PITFALL_INPUT!r} to {pitfall['one_digit_mutant']!r}, "
                    f"not {PITFALL_WRONG!r} as the hint says")
            log(f"pitfall confirmed: {PITFALL_INPUT} -> twelve W with \\d+, -> {PITFALL_WRONG} with \\d")

            # 7. The micro-example in hints.md: run it and assert both outputs.
            require(HINTS.is_file(), "exercises/practice/run-length-encoding/.docs/hints.md is missing")
            hints = HINTS.read_text(encoding="utf-8")
            code, published_output = hint_blocks(hints)
            micro = run_micro_example(tmp, code)
            evidence["micro_example"] = {
                "code": code,
                "published_output": published_output,
                "expected_output": MICRO_EXAMPLE_OUTPUT,
                "actual": micro,
            }
            require(micro["returncode"] == 0, f"the micro-example exited with {micro['returncode']}")
            require(micro["stdout_lines"] == MICRO_EXAMPLE_OUTPUT,
                    f"micro-example printed {micro['stdout_lines']}, expected {MICRO_EXAMPLE_OUTPUT}")
            require(published_output == MICRO_EXAMPLE_OUTPUT,
                    f"hints.md shows {published_output}, but the example prints {MICRO_EXAMPLE_OUTPUT}")
            require(MICRO_EXAMPLE_OUTPUT[0] != MICRO_EXAMPLE_OUTPUT[1], "the contrast lines should differ")
            hint_checks = {
                "names_re_sub": "re.sub()" in hints,
                "links_language_reference": "https://docs.python.org/3/library/re.html#re.sub" in hints,
                "mentions_greedy_plus": r"\d+" in hints and "greedy" in hints,
                "states_exercise_pitfall": PITFALL_INPUT in hints and PITFALL_WRONG in hints,
                "micro_example_does_not_solve_exercise": not re.search(r"def (encode|decode)\b", code)
                                                       and "groupby" not in code,
            }
            evidence["hint_checks"] = hint_checks
            failed = [name for name, ok in hint_checks.items() if not ok]
            require(not failed, f"hints.md checks failed: {failed}")
            log(f"micro-example prints {MICRO_EXAMPLE_OUTPUT}, matching hints.md")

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
