#!/usr/bin/env python3
"""Path and configuration validator for exercises/practice/diamond (R36-T038)."""

import argparse
import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EXERCISE_DIR = REPO_ROOT / "exercises" / "practice" / "diamond"
DEFAULT_CONFIG_PATH = DEFAULT_EXERCISE_DIR / ".meta" / "config.json"


class ConfigValidationError(Exception):
    """Raised when configuration metadata fails path or role validation."""


def validate_diamond_config(config_path: Path, exercise_dir: Path = None) -> dict:
    """Parse and validate files object in config.json, rejecting parent traversal and missing files."""
    if not config_path.is_file():
        raise ConfigValidationError(f"Configuration file does not exist: {config_path}")

    if exercise_dir is None:
        # Default exercise root is two levels up from .meta/config.json
        exercise_dir = config_path.resolve().parents[1]

    exercise_root = exercise_dir.resolve()

    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as err:
        raise ConfigValidationError(f"Failed to parse JSON in {config_path}: {err}") from err

    if "files" not in data or not isinstance(data["files"], dict):
        raise ConfigValidationError("Missing or invalid 'files' object in configuration")

    files_obj = data["files"]
    required_keys = ("solution", "test", "example")
    resolved_files = {}

    for key in required_keys:
        if key not in files_obj or not isinstance(files_obj[key], list) or not files_obj[key]:
            raise ConfigValidationError(f"Missing required file entry: files.{key}")

        resolved_files[key] = []
        for rel_str in files_obj[key]:
            rel_path = Path(rel_str)
            if rel_path.is_absolute():
                raise ConfigValidationError(
                    f"Absolute path not allowed in files.{key}: {rel_str}"
                )

            # Check for parent directory traversal
            if ".." in rel_path.parts:
                raise ConfigValidationError(
                    f"Parent directory traversal rejected in files.{key}: {rel_str}"
                )

            candidate = (exercise_root / rel_path).resolve()
            try:
                candidate.relative_to(exercise_root)
            except ValueError:
                raise ConfigValidationError(
                    f"Path escapes exercise root in files.{key}: {rel_str}"
                )

            if not candidate.is_file():
                raise ConfigValidationError(
                    f"Declared file does not exist in files.{key}: {rel_str} (resolved to {candidate})"
                )

            resolved_files[key].append(str(candidate.relative_to(exercise_root)))

    return {
        "status": "valid",
        "exercise_root": str(exercise_root),
        "resolved_files": resolved_files,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate diamond exercise configuration.")
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help="Path to config.json (default: exercises/practice/diamond/.meta/config.json)",
    )
    parser.add_argument(
        "--exercise-dir",
        type=Path,
        default=None,
        help="Path to exercise directory root",
    )
    args = parser.parse_args()

    try:
        result = validate_diamond_config(args.config, args.exercise_dir)
        print("✓ Diamond metadata configuration is valid:")
        for role, paths in result["resolved_files"].items():
            print(f"  • {role}: {', '.join(paths)}")
        return 0
    except ConfigValidationError as err:
        print(f"✗ Validation error: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
