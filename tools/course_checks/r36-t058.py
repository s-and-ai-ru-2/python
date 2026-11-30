#!/usr/bin/env python3
"""Check that an exercise's .meta/config.json file list resolves inside the exercise.

Usage (from the repository root):

    python3 tools/course_checks/r36-t058.py [EXERCISE_DIR] [--json]

EXERCISE_DIR defaults to exercises/practice/change.

The checker reads the "files" object of EXERCISE_DIR/.meta/config.json, the
same object bin/test_exercises.py and configlet use. It does not guess file
names. For every declared path it reports one or more of these reasons:

    absolute-path       the path is absolute, e.g. "/tmp/change.py"
    parent-traversal    the path contains "..", e.g. "../proverb/proverb.py"
    outside-exercise    after resolving (symlinks too) it is not inside EXERCISE_DIR
    missing-file        it is inside EXERCISE_DIR but no such file exists

It also reports problems with the object itself: missing-role (no solution,
test, or example/exemplar entry), conflicting-roles (both example and
exemplar), unknown-role and not-a-list-of-strings.

Exit status: 0 when every entry is valid, 1 when there is at least one
problem, 2 when config.json cannot be read.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath

REPO = Path(__file__).resolve().parents[2]
DEFAULT_EXERCISE = REPO / "exercises" / "practice" / "change"
REQUIRED_ROLES = ("solution", "test")
REFERENCE_ROLES = ("example", "exemplar")  # practice exercises use example, concept ones exemplar
KNOWN_ROLES = REQUIRED_ROLES + REFERENCE_ROLES + ("editor", "invalidator")


def is_inside(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def check_exercise(exercise_dir: Path) -> dict:
    """Return a report: every declared file with its resolved path, and a list of problems."""
    root = exercise_dir.resolve()
    config_path = exercise_dir / ".meta" / "config.json"
    report: dict = {"exercise": str(exercise_dir), "config": str(config_path), "files": [], "problems": []}

    def problem(role, declared, reason):
        report["problems"].append({"role": role, "declared": declared, "reason": reason})

    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        report["fatal"] = f"cannot read {config_path}: {exc}"
        report["ok"] = False
        return report

    files = config.get("files")
    if not isinstance(files, dict):
        problem("files", None, "missing-role")
        report["ok"] = False
        return report

    for role in REQUIRED_ROLES:
        if not files.get(role):
            problem(role, None, "missing-role")
    present_reference_roles = [role for role in REFERENCE_ROLES if files.get(role)]
    if not present_reference_roles:
        problem("example", None, "missing-role")
    elif len(present_reference_roles) > 1:
        problem("exemplar", None, "conflicting-roles")

    for role, entries in files.items():
        if role not in KNOWN_ROLES:
            problem(role, None, "unknown-role")
        if not isinstance(entries, list) or not all(isinstance(e, str) for e in entries):
            problem(role, entries, "not-a-list-of-strings")
            continue
        for declared in entries:
            reasons = []
            if PurePosixPath(declared).is_absolute() or PureWindowsPath(declared).is_absolute():
                reasons.append("absolute-path")
            if ".." in PurePosixPath(declared.replace("\\", "/")).parts:
                reasons.append("parent-traversal")
            resolved = (root / declared).resolve()
            if not is_inside(resolved, root):
                reasons.append("outside-exercise")
            elif not resolved.is_file():
                reasons.append("missing-file")
            report["files"].append({
                "role": role,
                "declared": declared,
                "resolved": resolved.relative_to(root).as_posix() if is_inside(resolved, root) else str(resolved),
                "ok": not reasons,
                "reasons": reasons,
            })
            for reason in reasons:
                problem(role, declared, reason)

    report["ok"] = not report["problems"]
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("exercise", nargs="?", type=Path, default=DEFAULT_EXERCISE,
                        help="exercise directory (default: exercises/practice/change)")
    parser.add_argument("--json", action="store_true", help="print the full report as JSON")
    args = parser.parse_args(argv)

    report = check_exercise(args.exercise)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        if "fatal" in report:
            print(f"error: {report['fatal']}")
            return 2
        for entry in report["files"]:
            status = "ok  " if entry["ok"] else "FAIL"
            detail = "" if entry["ok"] else f"  ({', '.join(entry['reasons'])})"
            print(f"{status} {entry['role']:<9} {entry['declared']} -> {entry['resolved']}{detail}")
        for item in report["problems"]:
            if item["declared"] is None:
                print(f"FAIL {item['role']:<9} ({item['reason']})")
        print("config.json files: OK" if report["ok"] else f"config.json files: {len(report['problems'])} problem(s)")
    if "fatal" in report:
        return 2
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
