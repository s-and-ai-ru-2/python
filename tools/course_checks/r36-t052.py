#!/usr/bin/env python3
"""Check that resistor-color tests regenerate reproducibly."""

import argparse
import ast
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

try:
    import tomllib
except ModuleNotFoundError:  # Python versions before 3.11
    import tomli as tomllib


REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_RELATIVE = Path("exercises/practice/resistor-color")
EXERCISE_SLUG = "resistor-color"
SPECIFICATIONS_URL = "https://github.com/exercism/problem-specifications.git"
EXPECTED_TEST_NAMES = {
    "test_black",
    "test_white",
    "test_orange",
    "test_colors",
}
DATE_HEADER = re.compile(r"(?m)^# File last updated on \d{4}-\d{2}-\d{2}$")


class CheckFailure(Exception):
    """Raised when the focused regeneration check cannot be completed."""


def run_git(arguments, *, cwd=None):
    result = subprocess.run(
        ["git", *arguments],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise CheckFailure(f"git {' '.join(arguments)} failed: {detail}")
    return result.stdout.strip()


def specifications_checkout(temporary_root, requested_commit=None, cli_path=None):
    """Use a supplied checkout or clone one temporary specifications snapshot."""
    configured_path = cli_path or os.environ.get("PROBLEM_SPECIFICATIONS_PATH")
    if configured_path:
        specifications = Path(configured_path).expanduser().resolve()
        if not specifications.is_dir():
            raise CheckFailure("problem-specifications path does not exist")
    else:
        specifications = temporary_root / "problem-specifications"
        result = subprocess.run(
            ["git", "clone", "--quiet", SPECIFICATIONS_URL, str(specifications)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            detail = (result.stderr or result.stdout).strip()
            raise CheckFailure(
                "could not clone problem-specifications into a temporary directory"
                + (f": {detail}" if detail else "")
            )

    commit = run_git(["rev-parse", "HEAD"], cwd=specifications)
    if requested_commit:
        if configured_path:
            if commit != requested_commit:
                raise CheckFailure(
                    "problem-specifications checkout does not match the commit in the existing evidence"
                )
        elif commit != requested_commit:
            checkout = subprocess.run(
                ["git", "checkout", "--quiet", "--detach", requested_commit],
                cwd=specifications,
                capture_output=True,
                text=True,
                check=False,
            )
            if checkout.returncode:
                detail = (checkout.stderr or checkout.stdout).strip()
                raise CheckFailure(
                    "could not restore the problem-specifications commit recorded in evidence"
                    + (f": {detail}" if detail else "")
                )
            commit = run_git(["rev-parse", "HEAD"], cwd=specifications)
    canonical_data = (
        specifications / "exercises" / EXERCISE_SLUG / "canonical-data.json"
    )
    if not canonical_data.is_file():
        raise CheckFailure(
            "problem-specifications checkout is missing resistor-color/canonical-data.json"
        )
    return specifications, commit


def included_cases(tests_toml):
    data = tomllib.loads(tests_toml.read_text(encoding="utf-8"))
    return {
        uuid: details
        for uuid, details in data.items()
        if details.get("include", True) is not False
    }


def description_to_test_name(description):
    slug = re.sub(r"[^a-z0-9]+", "_", description.lower()).strip("_")
    return f"test_{slug}"


def generated_test_names(test_file):
    tree = ast.parse(test_file.read_text(encoding="utf-8"))
    return sorted(
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name.startswith("test_")
    )


def normalize_generated_date(content):
    normalized, count = DATE_HEADER.subn(
        "# File last updated on <generated-date>", content
    )
    if count != 1:
        raise CheckFailure("generated test file must contain exactly one date header")
    return normalized


def copy_generator_inputs(copy_root, exercise_source):
    shutil.copytree(REPO_ROOT / "bin", copy_root / "bin")
    shutil.copytree(REPO_ROOT / "config", copy_root / "config")
    shutil.copy2(
        REPO_ROOT / "requirements-generator.txt",
        copy_root / "requirements-generator.txt",
    )
    exercise_destination = copy_root / EXERCISE_RELATIVE
    exercise_destination.parent.mkdir(parents=True, exist_ok=True)
    # copytree includes hidden entries, including the exercise's .meta directory.
    shutil.copytree(exercise_source, exercise_destination)
    return exercise_destination


def generate_once(copy_root, exercise_source, specifications):
    exercise_copy = copy_generator_inputs(copy_root, exercise_source)
    temporary_files = copy_root / ".generator-tmp"
    temporary_files.mkdir()
    environment = os.environ.copy()
    environment["TMPDIR"] = str(temporary_files)
    command = [
        sys.executable,
        "bin/generate_tests.py",
        "--spec-path",
        str(specifications),
        EXERCISE_SLUG,
    ]
    result = subprocess.run(
        command,
        cwd=copy_root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        detail = (result.stderr or result.stdout).replace(str(copy_root), "<temporary-copy>")
        raise CheckFailure(f"test generation failed: {detail.strip()}")

    config = json.loads(
        (exercise_copy / ".meta" / "config.json").read_text(encoding="utf-8")
    )
    test_files = config["files"]["test"]
    if len(test_files) != 1:
        raise CheckFailure("expected one configured resistor-color test file")
    generated = exercise_copy / test_files[0]
    if not generated.is_file():
        raise CheckFailure("generator did not create the configured test file")
    return generated


def print_committed_comparison(committed, generated):
    committed_text = committed.read_text(encoding="utf-8")
    generated_text = generated.read_text(encoding="utf-8")
    if committed_text == generated_text:
        print("Committed generated-test comparison (informational): identical")
        return True
    print("Committed generated-test comparison (informational): differences follow")
    diff = difflib.unified_diff(
        committed_text.splitlines(keepends=True),
        generated_text.splitlines(keepends=True),
        fromfile="committed/resistor_color_test.py",
        tofile="generated/resistor_color_test.py",
    )
    sys.stdout.writelines(diff)
    return False


def run_check(specification_path=None, requested_commit=None, generated_output=None):
    exercise_source = REPO_ROOT / EXERCISE_RELATIVE
    config_path = exercise_source / ".meta" / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    test_files = config["files"]["test"]
    if len(test_files) != 1:
        raise CheckFailure("expected one configured resistor-color test file")
    committed_test = exercise_source / test_files[0]
    cases = included_cases(exercise_source / ".meta" / "tests.toml")
    if len(cases) != 4:
        raise CheckFailure(f"expected 4 included tests.toml entries; found {len(cases)}")
    names_from_metadata = {
        description_to_test_name(details["description"])
        for details in cases.values()
    }
    if names_from_metadata != EXPECTED_TEST_NAMES:
        raise CheckFailure("included tests.toml descriptions do not match the expected cases")

    with tempfile.TemporaryDirectory(prefix="r36-t052-") as temporary:
        temporary_root = Path(temporary)
        specifications, commit = specifications_checkout(
            temporary_root, requested_commit, specification_path
        )
        first_root = temporary_root / "first"
        second_root = temporary_root / "second"
        first_root.mkdir()
        second_root.mkdir()
        first_generated = generate_once(first_root, exercise_source, specifications)
        second_generated = generate_once(second_root, exercise_source, specifications)

        first_text = first_generated.read_text(encoding="utf-8")
        second_text = second_generated.read_text(encoding="utf-8")
        first_normalized = normalize_generated_date(first_text)
        second_normalized = normalize_generated_date(second_text)
        if first_normalized != second_normalized:
            diff = "".join(
                difflib.unified_diff(
                    first_normalized.splitlines(keepends=True),
                    second_normalized.splitlines(keepends=True),
                    fromfile="first-generation",
                    tofile="second-generation",
                )
            )
            raise CheckFailure(
                "fresh generations differ beyond the generated date header:\n" + diff
            )

        generated_names = generated_test_names(first_generated)
        if len(generated_names) != len(cases):
            raise CheckFailure(
                f"generated test count is {len(generated_names)}; tests.toml includes {len(cases)}"
            )
        if set(generated_names) != names_from_metadata:
            raise CheckFailure("generated method names do not cover every included tests.toml entry")
        if not EXPECTED_TEST_NAMES.issubset(set(generated_names)):
            raise CheckFailure("one or more required generated test methods are missing")

        committed_matches = print_committed_comparison(committed_test, first_generated)
        if generated_output:
            output_path = Path(generated_output).expanduser().resolve()
            output_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(first_generated, output_path)

        summary = {
            "exercise": EXERCISE_SLUG,
            "specifications_commit": commit,
            "included_case_count": len(cases),
            "generated_test_count": len(generated_names),
            "generated_test_names": generated_names,
            "normalized_generated_sha256": hashlib.sha256(
                first_normalized.encode("utf-8")
            ).hexdigest(),
            "committed_test_matches": committed_matches,
        }
        return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--spec-path",
        help="existing problem-specifications checkout (or set PROBLEM_SPECIFICATIONS_PATH)",
    )
    parser.add_argument(
        "--spec-commit",
        help="pin a temporary clone to this previously recorded commit",
    )
    parser.add_argument(
        "--generated-output",
        help="copy the first generated test file to this temporary artifact path",
    )
    options = parser.parse_args()
    try:
        summary = run_check(
            specification_path=options.spec_path,
            requested_commit=options.spec_commit,
            generated_output=options.generated_output,
        )
    except (CheckFailure, OSError, json.JSONDecodeError, tomllib.TOMLDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
