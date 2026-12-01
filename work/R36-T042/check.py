
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
EXERCISE = ROOT / "exercises/practice/ocr-numbers"
CONFIG = json.loads((EXERCISE / ".meta/config.json").read_text())

SOLUTION = EXERCISE / CONFIG["files"]["solution"][0]
TEST_FILE = EXERCISE / CONFIG["files"]["test"][0]
EXAMPLE = EXERCISE / CONFIG["files"]["example"][0]

REQUIRED_CASES = [
    "test_recognizes_0",
    "test_recognizes_1",
    "test_unreadable_but_correctly_sized_inputs_return",
]

EXPECTED_TESTS = 17


def run_command(command, cwd):
    result = subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Command failed: {' '.join(command)}\n"
            f"{result.stdout}\n{result.stderr}"
        )
    return result.stdout + result.stderr


def normalize_timestamp(content):
    return re.sub(
        r"# File last updated on \d{4}-\d{2}-\d{2}",
        "# File last updated on NORMALIZED",
        content,
    )


def make_copy(destination):
    shutil.copytree(
        ROOT,
        destination,
        ignore=shutil.ignore_patterns(
            ".git", ".venv", "__pycache__", "work"
        ),
    )


def main():
    original_solution = SOLUTION.read_bytes()

    with tempfile.TemporaryDirectory() as temporary:
        temporary = Path(temporary)
        generated_files = []

        # Generate tests independently in two fresh repository copies.
        for number in (1, 2):
            copy_path = temporary / f"copy{number}"
            make_copy(copy_path)

            run_command(
                [
                    "python3",
                    "bin/generate_tests.py",
                    "ocr-numbers",
                    "-p",
                    ".problem-specifications",
                ],
                copy_path,
            )

            generated = (
                copy_path / "exercises/practice/ocr-numbers/ocr_numbers_test.py"
            )
            generated_files.append(generated.read_text())

        first = normalize_timestamp(generated_files[0])
        second = normalize_timestamp(generated_files[1])

        assert first == second, "Two generated test files differ!"

        print("PASS: Two fresh generations match after timestamp normalization.")

        # Verify the required canonical cases and total test count.
        for case in REQUIRED_CASES:
            assert case in first, f"Missing required case: {case}"

        test_count = len(re.findall(r"^\s+def test_", first, re.MULTILINE))
        assert test_count == EXPECTED_TESTS, (
            f"Expected {EXPECTED_TESTS} tests, found {test_count}"
        )

        print(f"PASS: All {test_count} generated test cases are present.")

        # Test the maintained reference solution in a temporary copy.
        test_copy = temporary / "test-copy"
        make_copy(test_copy)

        test_exercise = test_copy / "exercises/practice/ocr-numbers"
        test_solution = test_exercise / CONFIG["files"]["solution"][0]
        test_example = test_exercise / CONFIG["files"]["example"][0]

        shutil.copy2(test_example, test_solution)

        output = run_command(
            ["python3", "-m", "pytest", "-q"],
            test_exercise,
        )
        print(output)

        match = re.search(r"(\d+) passed", output)
        assert match, "Pytest did not report passing tests."
        assert int(match.group(1)) == EXPECTED_TESTS, (
            f"Expected {EXPECTED_TESTS} passing tests."
        )

        print(f"PASS: Reference solution passed all {EXPECTED_TESTS} tests.")

    assert SOLUTION.read_bytes() == original_solution, (
        "The learner solution was modified!"
    )

    print("PASS: Learner solution remains unchanged.")
    print("\nALL R36-T042 CHECKS PASSED.")


if __name__ == "__main__":
    main()

