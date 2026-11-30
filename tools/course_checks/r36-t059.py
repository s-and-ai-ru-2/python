#!/usr/bin/env python3
"""Isolated test runner for exercises/practice/say.

Usage (from the repository root):

    python3 tools/course_checks/r36-t059.py [--implementation reference|stub|PATH]
                                             [-k EXPRESSION] [--exercise DIR] [--json]

The runner reads the solution, test and example paths from the exercise's
.meta/config.json, copies the whole exercise (dotfiles included) into a new
temporary directory, puts the chosen implementation at the solution filename
in that copy only, and runs ``python3 -m pytest -q`` there. The learner files
in the repository are hashed before and after the run and are never written.
The temporary directory is removed when the run ends, even after a failure or
Ctrl-C.

    --implementation reference   the maintained .meta/example.py (default)
    --implementation stub        the learner stub as it is (expected to fail)
    --implementation PATH        any other file, e.g. a deliberately broken copy

Exit status (same numbers pytest uses where they overlap):

    0  every selected test passed and at least one test ran
    1  at least one test failed or errored
    2  the run was interrupted (Ctrl-C or SIGTERM)
    3  the learner files changed during the run (should never happen)
    4  usage or configuration error (bad config.json, missing file)
    5  no tests ran (for example a -k expression that selects nothing)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEFAULT_EXERCISE = REPO / "exercises" / "practice" / "say"
IGNORED = ("__pycache__", ".pytest_cache")

EXIT_OK, EXIT_FAILED, EXIT_INTERRUPTED, EXIT_LEARNER_CHANGED, EXIT_USAGE, EXIT_NO_TESTS = 0, 1, 2, 3, 4, 5


class UsageError(Exception):
    pass


def log(message: str) -> None:
    print(f"[r36-t059] {message}", file=sys.stderr, flush=True)


def exercise_files(exercise: Path) -> dict[str, Path]:
    """solution, test and example paths from .meta/config.json, each checked to stay inside the exercise."""
    try:
        files = json.loads((exercise / ".meta" / "config.json").read_text(encoding="utf-8"))["files"]
    except (OSError, ValueError, KeyError) as exc:
        raise UsageError(f"cannot read the files object of {exercise}/.meta/config.json: {exc}") from exc
    root = exercise.resolve()
    paths = {}
    for role in ("solution", "test", "example"):
        entries = files.get(role)
        if not isinstance(entries, list) or len(entries) != 1:
            raise UsageError(f"config.json files.{role} must list exactly one file, got {entries!r}")
        path = (root / entries[0]).resolve()
        if root not in path.parents or not path.is_file():
            raise UsageError(f"config.json files.{role} = {entries[0]!r} is not a file inside {exercise}")
        paths[role] = path
    return paths


def learner_hashes(exercise: Path, paths: dict[str, Path]) -> dict[str, str]:
    """SHA-256 of the learner-facing files: the solution stub and the test file."""
    return {p.relative_to(exercise.resolve()).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (paths["solution"], paths["test"])}


def parse_junit(junit: Path) -> dict[str, str]:
    cases = {}
    if junit.exists():
        for case in ET.parse(junit).getroot().iter("testcase"):
            outcome = "passed"
            for tag, name in (("failure", "failed"), ("error", "error"), ("skipped", "skipped")):
                if case.find(tag) is not None:
                    outcome = name
            cases[case.get("name")] = outcome
    return cases


def raise_keyboard_interrupt(signum, frame):  # SIGTERM -> same clean-up path as Ctrl-C
    raise KeyboardInterrupt


def run(exercise: Path, implementation: str, keyword: str | None) -> dict:
    paths = exercise_files(exercise)
    if implementation == "reference":
        source = paths["example"]
    elif implementation == "stub":
        source = None
    else:
        source = Path(implementation).resolve()
        if not source.is_file():
            raise UsageError(f"implementation file not found: {implementation}")

    result: dict = {
        "exercise": str(exercise),
        "implementation": implementation,
        "keyword": keyword,
        "learner_hashes_before": learner_hashes(exercise, paths),
    }
    scratch_root = Path(tempfile.mkdtemp(prefix="r36-t059-say-"))
    result["scratch"] = str(scratch_root)
    log(f"scratch: {scratch_root}")
    try:
        scratch = scratch_root / exercise.name
        shutil.copytree(exercise, scratch, ignore=shutil.ignore_patterns(*IGNORED))
        solution_in_copy = scratch / paths["solution"].relative_to(exercise.resolve())
        if source is not None:
            shutil.copyfile(source, solution_in_copy)
        junit = scratch_root / "junit.xml"
        cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={junit}"]
        if keyword is not None:
            cmd += ["-k", keyword]
        cmd.append(paths["test"].relative_to(exercise.resolve()).as_posix())
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        env.pop("PYTHONPATH", None)
        proc = subprocess.run(cmd, cwd=scratch, capture_output=True, text=True, env=env)
        cases = parse_junit(junit)
        executed = sum(1 for outcome in cases.values() if outcome != "skipped")
        passed = sum(1 for outcome in cases.values() if outcome == "passed")
        summary = next((line.strip() for line in reversed(proc.stdout.splitlines())
                        if re.search(r"\b(passed|failed|errors?|no tests ran|deselected)\b", line)), "")
        result.update(pytest_returncode=proc.returncode, summary=summary, executed=executed,
                      passed=passed, failed=executed - passed, cases=cases)
        if executed == 0 or proc.returncode == 5:
            result.update(exit=EXIT_NO_TESTS, reason="no tests ran")
        elif proc.returncode != 0 or passed != executed:
            result.update(exit=EXIT_FAILED, reason=f"{executed - passed} of {executed} tests did not pass")
        else:
            result.update(exit=EXIT_OK, reason=f"{executed} tests passed")
        return result
    except KeyboardInterrupt:
        # subprocess.run has already killed the pytest child before re-raising
        result.update(exit=EXIT_INTERRUPTED, reason="interrupted; the pytest child was stopped")
        return result
    finally:
        shutil.rmtree(scratch_root, ignore_errors=True)
        result["scratch_removed"] = not scratch_root.exists()
        after = learner_hashes(exercise, paths)
        result["learner_hashes_after"] = after
        if after != result["learner_hashes_before"]:
            result.update(exit=EXIT_LEARNER_CHANGED, reason="learner files changed during the run")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Isolated test runner for the say exercise.")
    parser.add_argument("--exercise", type=Path, default=DEFAULT_EXERCISE)
    parser.add_argument("--implementation", default="reference",
                        help="reference (default), stub, or a path to another implementation")
    parser.add_argument("-k", dest="keyword", help="pytest -k expression to select tests")
    parser.add_argument("--json", action="store_true", help="print the full result as JSON on stdout")
    args = parser.parse_args(argv)

    signal.signal(signal.SIGTERM, raise_keyboard_interrupt)
    try:
        result = run(args.exercise, args.implementation, args.keyword)
    except UsageError as exc:
        log(f"error: {exc}")
        return EXIT_USAGE
    except KeyboardInterrupt:
        log("interrupted")
        return EXIT_INTERRUPTED

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        unchanged = result["learner_hashes_after"] == result["learner_hashes_before"]
        print(f"say [{result['implementation']}]: {result.get('summary') or result['reason']}")
        print(f"executed: {result.get('executed', 0)}  passed: {result.get('passed', 0)}  "
              f"failed: {result.get('failed', 0)}")
        print(f"learner files unchanged: {unchanged}  temporary directory removed: {result['scratch_removed']}")
        print(f"exit status: {result['exit']} ({result['reason']})")
    return result["exit"]


if __name__ == "__main__":
    sys.exit(main())
