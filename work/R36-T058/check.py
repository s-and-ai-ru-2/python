#!/usr/bin/env python3
"""Automated check for task R36-T058: map and verify the maintained files of change.

Run from the repository root:

    python3 work/R36-T058/check.py

What it does, without touching the working tree:

1. Reads the solution, test and example paths from
   exercises/practice/change/.meta/config.json.
2. Copies the whole exercise (dotfiles included) into a temporary directory
   and, only in that copy, puts the reference at the solution filename.
3. Runs ``python3 -m pytest -q`` there for the maintained reference and for
   the untouched learner stub (which must still fail: it stays unsolved).
4. Checks every child return code, the number of executed cases and that the
   named cases test_change_for_1_cent, test_single_coin_change and
   test_multiple_coin_change pass.
5. Calls the reference directly on every test input (results and error
   messages) and compares expected and actual results.
6. Runs negative controls to prove the check fails on a wrong answer, on a
   zero-test run and on a non-zero child exit.
7. Runs tools/course_checks/r36-t058.py on the real metadata (must pass) and
   on three deliberately broken copies: missing reference, missing test and a
   path outside the exercise. Each must fail for exactly the intended reason.
   A fourth copy uses a symlink that escapes the exercise.
8. Runs the track's own runner (bin/test_exercises.py change), which finds
   change_test.py and .meta/example.py through config.json.
9. Checks that docs/maintenance/change.md names the real stub, reference and
   test paths, covers every file in the exercise, and marks generated files.
10. Writes everything to work/R36-T058/evidence.json and exits non-zero if any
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

TASK = "R36-T058"
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
EXERCISE = REPO / "exercises" / "practice" / "change"
CHECKER = REPO / "tools" / "course_checks" / "r36-t058.py"
MAINTENANCE_DOC = REPO / "docs" / "maintenance" / "change.md"
EVIDENCE = HERE / "evidence.json"
NAMED_CASES = ("test_change_for_1_cent", "test_single_coin_change", "test_multiple_coin_change")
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
    """coins, target and either the expected list or the expected ValueError message."""
    tree = ast.parse(test_file.read_text(encoding="utf-8"))
    vectors = {}
    for node in ast.walk(tree):
        if not (isinstance(node, ast.FunctionDef) and node.name.startswith("test_")):
            continue
        call = expected = error = None
        for inner in ast.walk(node):
            if (isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name)
                    and inner.func.id == "find_fewest_coins"):
                call = inner
            if (isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute)
                    and inner.func.attr == "assertEqual"):
                first, second = inner.args
                if (isinstance(first, ast.Call) and isinstance(first.func, ast.Name)
                        and first.func.id == "find_fewest_coins"):
                    expected = ast.literal_eval(second)
                elif isinstance(first, ast.Subscript) and "args" in ast.unparse(first):
                    error = ast.literal_eval(second)
        require(call is not None and (expected is not None or error is not None),
                f"could not read the test vector for {node.name}")
        coins, target = (ast.literal_eval(arg) for arg in call.args)
        vectors[node.name] = {"coins": coins, "target": target,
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
        results[name] = module.find_fewest_coins(vector["coins"], vector["target"])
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
# The metadata checker and its fixtures
# --------------------------------------------------------------------------

def run_checker(exercise_dir: Path) -> dict:
    proc = subprocess.run([sys.executable, str(CHECKER), str(exercise_dir), "--json"],
                          cwd=REPO, capture_output=True, text=True, env=child_env(), timeout=CHILD_TIMEOUT)
    try:
        report = json.loads(proc.stdout)
    except ValueError:
        report = {"unparsed_stdout": proc.stdout}
    return {"returncode": proc.returncode, "report": report, "stderr_tail": proc.stderr.strip().splitlines()[-5:]}


def problem_set(result: dict) -> set[tuple[str, str]]:
    return {(p["role"], p["reason"]) for p in result["report"].get("problems", [])}


def build_fixtures(tmp: Path, paths: dict[str, str]) -> dict[str, dict]:
    """Broken copies of the exercise, each with the exact problems it must produce."""
    fixtures = {}

    copy = tmp / "fixture_missing_reference" / EXERCISE.name
    shutil.copytree(EXERCISE, copy, ignore=shutil.ignore_patterns(*IGNORED_DIRS))
    (copy / paths["example"]).unlink()
    fixtures["missing_reference"] = {
        "dir": copy, "change": f"deleted {paths['example']} in the copy",
        "intended": {("example", "missing-file")},
    }

    copy = tmp / "fixture_missing_test" / EXERCISE.name
    shutil.copytree(EXERCISE, copy, ignore=shutil.ignore_patterns(*IGNORED_DIRS))
    (copy / paths["test"]).unlink()
    fixtures["missing_test"] = {
        "dir": copy, "change": f"deleted {paths['test']} in the copy",
        "intended": {("test", "missing-file")},
    }

    base = tmp / "fixture_outside_exercise"
    copy = base / EXERCISE.name
    shutil.copytree(EXERCISE, copy, ignore=shutil.ignore_patterns(*IGNORED_DIRS))
    outside = base / "elsewhere" / paths["solution"]
    outside.parent.mkdir(parents=True)
    shutil.copyfile(EXERCISE / paths["solution"], outside)  # it exists, so the only fault is where it is
    config_path = copy / ".meta" / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    config["files"]["solution"] = [f"../elsewhere/{paths['solution']}"]
    config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    fixtures["outside_exercise"] = {
        "dir": copy, "change": f'files.solution set to ["../elsewhere/{paths["solution"]}"] (the file exists)',
        "intended": {("solution", "parent-traversal"), ("solution", "outside-exercise")},
    }

    base = tmp / "fixture_symlink_escape"
    copy = base / EXERCISE.name
    shutil.copytree(EXERCISE, copy, ignore=shutil.ignore_patterns(*IGNORED_DIRS))
    target = base / "elsewhere" / "helper.py"
    target.parent.mkdir(parents=True)
    target.write_text("# lives outside the exercise\n", encoding="utf-8")
    try:
        (copy / "helper.py").symlink_to(target)
    except (OSError, NotImplementedError):
        return fixtures  # symlinks unavailable (e.g. Windows without privileges): skip this extra fixture
    config_path = copy / ".meta" / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    config["files"]["editor"] = ["helper.py"]
    config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    fixtures["symlink_escape (extra)"] = {
        "dir": copy, "change": 'files.editor = ["helper.py"], a symlink to a file outside the exercise',
        "intended": {("editor", "outside-exercise")},
    }
    return fixtures


# --------------------------------------------------------------------------
# The maintenance document
# --------------------------------------------------------------------------

def doc_rows(doc: str) -> dict[str, str]:
    """Map each `path` in the file-role table to its full table row."""
    rows = {}
    for line in doc.splitlines():
        if line.startswith("| `exercises/practice/change/"):
            path = line.split("`")[1]
            rows[path] = line
    return rows


def check_doc(paths: dict[str, str]) -> dict:
    require(MAINTENANCE_DOC.is_file(), "docs/maintenance/change.md is missing")
    doc = MAINTENANCE_DOC.read_text(encoding="utf-8")
    rows = doc_rows(doc)
    prefix = "exercises/practice/change/"
    real_files = sorted(prefix + p.relative_to(EXERCISE).as_posix() for p in EXERCISE.rglob("*")
                        if p.is_file() and p.name != ".DS_Store"
                        and not any(part in IGNORED_DIRS for part in p.parts))
    stub, test, reference = (prefix + paths[key] for key in ("solution", "test", "example"))
    checks = {
        "names_real_stub_path": stub in rows and "Learner stub" in rows[stub],
        "names_real_test_path": test in rows and "Test suite" in rows[test],
        "names_real_reference_path": reference in rows and "Reference solution" in rows[reference],
        "every_exercise_file_is_mapped": sorted(rows) == real_files,
        "every_mapped_path_exists": all((REPO / path).is_file() for path in rows),
        "test_file_marked_generated": test in rows and "**Generated" in rows[test]
                                      and "bin/generate_tests.py" in rows[test],
        "stub_and_reference_marked_hand_written": all("**Hand-written" in rows.get(p, "")
                                                      for p in (stub, reference)),
        "synced_docs_marked_synced": all("**Synced" in rows.get(prefix + p, "")
                                         for p in (".docs/instructions.md", ".docs/introduction.md",
                                                   ".meta/tests.toml")),
        "explains_runner_lookup": all(s in doc for s in ("bin/test_exercises.py", "copy_solution_files",
                                                         "copy_test_files", "files.example")),
        "has_validation_command": "python3 tools/course_checks/r36-t058.py exercises/practice/change" in doc,
    }
    return {"rows": rows, "real_files": real_files, "checks": checks}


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
            subtests = "not installed (not needed: change_test.py uses no subtests)"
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
        "exercise": "exercises/practice/change",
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
        config_before = (EXERCISE / ".meta" / "config.json").read_bytes()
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
            mutant_source = reference_source.replace("if coin <= change:", "if coin < change:")
            require(mutant_source != reference_source, "could not build the mutant")
            scratch = scratch_exercise(tmp, "mutant", paths["solution"], mutant_source)
            runs["mutant_off_by_one"] = run_pytest(scratch, paths["test"])
            scratch = scratch_exercise(tmp, "zero_tests", paths["solution"], reference_source)
            runs["zero_test_run"] = run_pytest(scratch, paths["test"], ("-k", "no_such_case"))
            all_passed = {name: "passed" for name in expected_cases}
            synthetic_zero = {"returncode": 0, "summary": "", "executed": 0, "cases": {}}
            synthetic_exit = {"returncode": 1, "summary": f"{len(expected_cases)} passed",
                              "executed": len(expected_cases), "cases": all_passed}
            negative_controls = {
                "assertion_failure (mutant: coin < change instead of <=)":
                    expect_rejected("mutant", runs["mutant_off_by_one"], expected_cases),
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

            # 5. The metadata checker: real config passes, broken fixtures fail for the intended reason.
            real = run_checker(EXERCISE)
            evidence["checker_on_real_config"] = real
            require(real["returncode"] == 0 and real["report"].get("ok") is True,
                    f"the real config.json failed the checker: {real['report'].get('problems')}")
            resolved = {(f["role"], f["resolved"]) for f in real["report"]["files"]}
            require(resolved == {("solution", paths["solution"]), ("test", paths["test"]),
                                 ("example", paths["example"])},
                    f"the checker resolved unexpected files: {sorted(resolved)}")
            log("real config.json passes: solution, test and example resolve inside the exercise")

            fixture_results = {}
            for label, fixture in build_fixtures(tmp, paths).items():
                result = run_checker(fixture["dir"])
                found = problem_set(result)
                fixture_results[label] = {
                    "change": fixture["change"],
                    "intended_problems": sorted(map(list, fixture["intended"])),
                    "found_problems": sorted(map(list, found)),
                    "returncode": result["returncode"],
                }
                require(result["returncode"] == 1, f"fixture {label}: checker exited {result['returncode']}, not 1")
                require(found == fixture["intended"],
                        f"fixture {label}: expected {sorted(fixture['intended'])}, got {sorted(found)}")
            evidence["checker_fixtures"] = fixture_results
            for name in ("missing_reference", "missing_test", "outside_exercise"):
                require(name in fixture_results, f"fixture {name} did not run")
            log(f"invalid fixtures fail for the intended reason: {len(fixture_results)}/{len(fixture_results)}")

            evidence["pytest_runs"] = runs

        # 6. The track's own runner finds the files through config.json.
        require(tomllib is not None,
                "bin/test_exercises.py needs tomllib (Python 3.11+) or tomli: run "
                "'python3 -m pip install tomli' (it is listed in requirements.txt)")
        proc = subprocess.run([sys.executable, str(REPO / "bin" / "test_exercises.py"), "change"],
                              cwd=REPO, capture_output=True, text=True, env=child_env(), timeout=CHILD_TIMEOUT)
        runner_summary = next((line.strip("= ").strip() for line in reversed(proc.stdout.splitlines())
                               if " passed" in line), "")
        evidence["track_runner"] = {"command": "python3 bin/test_exercises.py change",
                                    "returncode": proc.returncode, "summary": runner_summary}
        require(proc.returncode == 0, f"bin/test_exercises.py change exited {proc.returncode}")
        require(runner_summary.startswith(f"{len(expected_cases)} passed"),
                f"bin/test_exercises.py ran '{runner_summary}', expected {len(expected_cases)} passed")
        log(f"track runner: {runner_summary}")

        # 7. The maintenance document.
        doc = check_doc(paths)
        evidence["maintenance_doc"] = doc
        failed = [name for name, ok in doc["checks"].items() if not ok]
        require(not failed, f"docs/maintenance/change.md checks failed: {failed}")
        log("docs/maintenance/change.md maps every file and marks the generated test file")

        after = tree_digest(EXERCISE)
        evidence["working_tree"]["exercise_sha256_after"] = after
        evidence["working_tree"]["config_json_changed"] = (EXERCISE / ".meta" / "config.json").read_bytes() != config_before
        require(before == after, "the exercise directory changed while the check ran")
        require(stub_path.read_text(encoding="utf-8") == stub_source, "the learner stub was modified")
        log("working tree unchanged; config.json needed no correction")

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
