
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
EXERCISE = "exercises/practice/ocr-numbers/ocr_numbers_test.py"

EXPECTED_TESTS = 17
REQUIRED_CASES = [
    "test_recognizes_0",
    "test_recognizes_1",
    "test_unreadable_but_correctly_sized_inputs_return",
]


def normalize_timestamp(content):
    return re.sub(
        r"# File last updated on \d{4}-\d{2}-\d{2}",
        "# File last updated on NORMALIZED",
        content,
    )


def generate_copy(destination):
    shutil.copytree(
        ROOT,
        destination,
        ignore=shutil.ignore_patterns(
            ".git", ".venv", "__pycache__", "work"
        ),
    )

    subprocess.run(
        [
            "python3",
            "bin/generate_tests.py",
            "ocr-numbers",
            "-p",
            ".problem-specifications",
        ],
        cwd=destination,
        check=True,
    )

    return (destination / EXERCISE).read_text()


def main():
    with tempfile.TemporaryDirectory() as temporary:
        temporary = Path(temporary)

        first = generate_copy(temporary / "copy1")
        second = generate_copy(temporary / "copy2")

        assert normalize_timestamp(first) == normalize_timestamp(second), (
            "Generated test files differ!"
        )

        for case in REQUIRED_CASES:
            assert case in first, f"Missing required test: {case}"

        count = len(re.findall(r"^\s+def test_", first, re.MULTILINE))
        assert count == EXPECTED_TESTS, (
            f"Expected {EXPECTED_TESTS} tests, found {count}"
        )

        print("PASS: Both fresh generations match.")
        print(f"PASS: All {count} canonical tests are present.")
        print("R36-T042 regeneration check passed.")


if __name__ == "__main__":
    main()

