#!/usr/bin/env python3
"""Automated check for task R36-T059: run say without altering its learner files.

Run from the repository root:

    python3 work/R36-T059/check.py

What it does:

1. Reads the solution, test and example paths from
   exercises/practice/say/.meta/config.json.
2. Copies the whole exercise (dotfiles included) into a temporary directory
   and, only in that copy, puts the reference at the solution filename; runs
   ``python3 -m pytest -q`` there for the reference and the untouched learner
   stub (which must still fail: it stays unsolved).
3. Checks every child return code, the number of executed cases and that the
   named cases test_zero, test_one and test_fourteen pass, and runs negative
   controls (wrong answer, zero-test run, non-zero child exit).
4. Calls the reference directly on every test input and compares expected and
   actual results (including the ValueError messages).
5. Drives tools/course_checks/r36-t059.py through five runs: the real
   reference, the learner stub, a deliberately failing reference, an empty
   test selection and an interrupted run. For every run it checks the exit
   status, the reported case count, that the temporary directory is gone and
   that the learner files hash the same before and after.
6. Checks docs/maintenance/say.md documents the command, exit codes and tools.
7. Writes everything to work/R36-T059/evidence.json and exits non-zero if any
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
import signal
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

try:
    import tomllib
except ImportError:  # Python < 3.11 (the track supports 3.10)
    try:
        import tomli as tomllib
    except ImportError:
        tomllib = None


TASK = "R36-T059"
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
EXERCISE = REPO / "exercises" / "practice" / "say"
RUNNER = REPO / "tools" / "course_checks" / "r36-t059.py"
MAINTENANCE_DOC = REPO / "docs" / "maintenance" / "say.md"
EVIDENCE = HERE / "evidence.json"
NAMED_CASES = ("test_zero", "test_one", "test_fourteen")
IGNORED_DIRS = ("__pycache__", ".pytest_cache")
CHILD_TIMEOUT = 300
INTERRUPT_AFTER_SECONDS = 1.5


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
    """The number passed to say() and either the expected words or the expected ValueError message."""
    tree = ast.parse(test_file.read_text(encoding="utf-8"))
    vectors = {}
    for node in ast.walk(tree):
        if not (isinstance(node, ast.FunctionDef) and node.name.startswith("test_")):
            continue
        call = expected = error = None
        for inner in ast.walk(node):
            if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) and inner.func.id == "say":
                call = inner
            if (isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute)
                    and inner.func.attr == "assertEqual"):
                first, second = inner.args
                if isinstance(first, ast.Call) and isinstance(first.func, ast.Name) and first.func.id == "say":
                    expected = ast.literal_eval(second)
                elif isinstance(first, ast.Subscript) and "args" in ast.unparse(first):
                    error = ast.literal_eval(second)
        require(call is not None and (expected is not None or error is not None),
                f"could not read the test vector for {node.name}")
        vectors[node.name] = {"number": ast.literal_eval(call.args[0]),
                              "expected": {"error": error} if error is not None else expected}
    return vectors


DIRECT_CALL = r"""
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("impl", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
results = {}
for name, vector in json.loads(sys.stdin.read()).items():
    try:
        results[name] = module.say(vector["number"])
    except ValueError as err:
        results[name] = {"error": err.args[0] if err.args else None}
print(json.dumps(results))
"""


def direct_outputs(implementation: Path, vectors: dict) -> dict:
    proc = subprocess.run([sys.executable, "-I", "-c", DIRECT_CALL, str(implementation)],
                          input=json.dumps(vectors), capture_output=True, text=True,
                          env=child_env(), timeout=CHILD_TIMEOUT)
    require(proc.returncode == 0, f"direct call of {implementation} exited {proc.returncode}: {proc.stderr}")
    return json.loads(proc.stdout)


# --------------------------------------------------------------------------
# Driving the isolated runner
# --------------------------------------------------------------------------

def learner_hashes(paths: dict[str, str]) -> dict[str, str]:
    return {paths[key]: hashlib.sha256((EXERCISE / paths[key]).read_bytes()).hexdigest()
            for key in ("solution", "test")}


def scratch_from_stderr(stderr: str) -> str | None:
    match = re.search(r"scratch: (.+)", stderr)
    return match.group(1).strip() if match else None


def drive_runner(label: str, paths: dict[str, str], args: list[str], interrupt: bool = False) -> dict:
    """Run the isolated runner once; record exit status, report, clean-up and learner hashes."""
    before = learner_hashes(paths)
    cmd = [sys.executable, str(RUNNER), "--json", *args]
    if interrupt:
        proc = subprocess.Popen(cmd, cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, env=child_env())
        first_line = proc.stderr.readline()  # the runner announces its scratch directory, then starts pytest
        time.sleep(INTERRUPT_AFTER_SECONDS)
        proc.send_signal(signal.SIGINT)
        stdout, stderr = proc.communicate(timeout=CHILD_TIMEOUT)
        stderr = first_line + stderr
        returncode = proc.returncode
    else:
        done = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, env=child_env(),
                              timeout=CHILD_TIMEOUT)
        stdout, stderr, returncode = done.stdout, done.stderr, done.returncode
    after = learner_hashes(paths)
    try:
        report = json.loads(stdout)
    except ValueError:
        report = {}
    scratch = report.get("scratch") or scratch_from_stderr(stderr)
    return {
        "label": label,
        "command": ["python3", "tools/course_checks/r36-t059.py", "--json", *args],
        "interrupted_with_sigint": interrupt,
        "exit_status": returncode,
        "runner_reason": report.get("reason"),
        "executed": report.get("executed"),
        "passed": report.get("passed"),
        "failed": report.get("failed"),
        "scratch_dir": scratch,
        "scratch_removed": scratch is not None and not Path(scratch).exists(),
        "learner_hashes_before": before,
        "learner_hashes_after": after,
        "learner_files_unchanged": before == after,
        "runner_saw_learner_files_unchanged": report.get("learner_hashes_before") == report.get("learner_hashes_after"),
    }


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
            subtests = "not installed (not needed: say_test.py uses no subtests)"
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
        "exercise": "exercises/practice/say",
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
        evidence["enabled_cases"] = {"count_from_tests_toml_and_additional_tests": enabled,
                                     "test_functions": expected_cases}
        require(len(expected_cases) == enabled,
                f"{paths['test']} has {len(expected_cases)} tests but the metadata enables {enabled}")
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

            # 3. Negative controls: the check must reject bad runs.
            mutant_source = reference_source.replace("'fourteen'", "'forteen'")
            require(mutant_source != reference_source, "could not build the mutant")
            mutant_file = tmp / "failing_reference.py"
            mutant_file.write_text(mutant_source, encoding="utf-8")
            scratch = scratch_exercise(tmp, "mutant", paths["solution"], mutant_source)
            runs["mutant_misspelt_fourteen"] = run_pytest(scratch, paths["test"])
            scratch = scratch_exercise(tmp, "zero_tests", paths["solution"], reference_source)
            runs["zero_test_run"] = run_pytest(scratch, paths["test"], ("-k", "no_such_case"))
            all_passed = {name: "passed" for name in expected_cases}
            synthetic_zero = {"returncode": 0, "summary": "", "executed": 0, "cases": {}}
            synthetic_exit = {"returncode": 1, "summary": f"{len(expected_cases)} passed",
                              "executed": len(expected_cases), "cases": all_passed}
            negative_controls = {
                "assertion_failure (mutant says 'forteen')":
                    expect_rejected("mutant", runs["mutant_misspelt_fourteen"], expected_cases),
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
            actual = direct_outputs(reference_copy, vectors)
            comparison = {}
            for name, vector in vectors.items():
                row = dict(vector, actual=actual[name], match=actual[name] == vector["expected"])
                comparison[name] = row
                require(row["match"], f"{name}: expected {vector['expected']!r}, got {actual[name]!r}")
            evidence["expected_vs_actual"] = comparison
            log(f"expected == actual for the reference on {len(comparison)} inputs")
            evidence["pytest_runs"] = runs

            # 5. The isolated runner: exit status, real case count, clean-up, learner hashes.
            slow_file = tmp / "slow_reference.py"
            slow_file.write_text("import time\ntime.sleep(120)  # keeps pytest busy until interrupted\n"
                                 + reference_source, encoding="utf-8")
            scenarios = [
                ("real reference", [], False, 0, len(expected_cases), len(expected_cases)),
                ("learner stub", ["--implementation", "stub"], False, 1, len(expected_cases), 0),
                ("deliberately failing reference", ["--implementation", str(mutant_file)], False, 1,
                 len(expected_cases), len(expected_cases) - 1),
                ("empty test selection", ["-k", "no_such_case"], False, 5, 0, 0),
                ("interrupted run (SIGINT)", ["--implementation", str(slow_file)], True, 2, None, None),
            ]
            runner_runs = []
            for label, args, interrupt, want_exit, want_executed, want_passed in scenarios:
                result = drive_runner(label, paths, args, interrupt)
                result["expected_exit_status"] = want_exit
                runner_runs.append(result)
                require(result["exit_status"] == want_exit,
                        f"runner, {label}: exit status {result['exit_status']}, expected {want_exit}")
                if want_executed is not None:
                    require(result["executed"] == want_executed and result["passed"] == want_passed,
                            f"runner, {label}: reported {result['executed']} executed / {result['passed']} passed, "
                            f"expected {want_executed} / {want_passed}")
                require(result["scratch_removed"], f"runner, {label}: temporary directory {result['scratch_dir']} left behind")
                require(result["learner_files_unchanged"], f"runner, {label}: learner files changed")
                if not interrupt:
                    require(result["runner_saw_learner_files_unchanged"],
                            f"runner, {label}: the runner's own hashes disagree")
                log(f"runner, {label}: exit {result['exit_status']}, executed {result['executed']}, "
                    f"temp removed, learner hashes unchanged")
            evidence["isolated_runner_runs"] = runner_runs

        # 6. The maintenance document.
        require(MAINTENANCE_DOC.is_file(), "docs/maintenance/say.md is missing")
        doc = MAINTENANCE_DOC.read_text(encoding="utf-8")
        doc_checks = {
            "documents_command": "python3 tools/course_checks/r36-t059.py" in doc,
            "documents_every_exit_status": all(f"| {code} |" in doc for code in range(6)),
            "documents_tool_requirements": all(s in doc for s in ("pytest", "Python 3.10")),
            "states_real_case_count": f"{len(expected_cases)} passed" in doc,
            "names_config_paths": all(paths[k] in doc for k in ("solution", "test", "example")),
        }
        evidence["maintenance_doc_checks"] = doc_checks
        failed = [name for name, ok in doc_checks.items() if not ok]
        require(not failed, f"docs/maintenance/say.md checks failed: {failed}")
        log("docs/maintenance/say.md documents the command, exit statuses and requirements")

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
