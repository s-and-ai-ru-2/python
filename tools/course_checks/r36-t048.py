"""Validate exercises/practice/food-chain/.meta/config.json file mappings."""

import argparse
import json
from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EXERCISE_DIR = REPO_ROOT / 'exercises' / 'practice' / 'food-chain'
REQUIRED_ROLES = ('solution', 'test')
EXAMPLE_ROLES = ('example', 'exemplar')
ALLOWED_ROLES = ('solution', 'test', 'example', 'exemplar', 'editor')


class MetadataValidationError(ValueError):
    """Raised when exercise metadata declares invalid or missing file paths."""


def resolve_declared_path(exercise_root, role, raw_path):
    """Resolve raw_path inside exercise_root, rejecting traversal and missing files."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise MetadataValidationError(f'{role}: path entry must be a non-empty string')

    candidate = Path(raw_path)
    if candidate.is_absolute():
        raise MetadataValidationError(f'{role}: absolute path not allowed: {raw_path}')
    if '..' in candidate.parts:
        raise MetadataValidationError(f'{role}: parent traversal not allowed: {raw_path}')

    resolved = (exercise_root / candidate).resolve()
    if not resolved.is_relative_to(exercise_root):
        raise MetadataValidationError(f'{role}: path resolves outside exercise directory: {raw_path}')
    if not resolved.is_file():
        raise MetadataValidationError(f'{role}: declared file does not exist: {raw_path}')
    return resolved


def validate_exercise_metadata(exercise_dir):
    """Parse .meta/config.json files object and validate every declared path."""
    exercise_root = Path(exercise_dir).resolve()
    config_path = exercise_root / '.meta' / 'config.json'
    if not config_path.is_file():
        raise MetadataValidationError(f'Missing config file: {config_path}')

    config = json.loads(config_path.read_text(encoding='utf-8'))
    files_obj = config.get('files')
    if not isinstance(files_obj, dict):
        raise MetadataValidationError('config.json must contain a files object')

    for role in REQUIRED_ROLES:
        entries = files_obj.get(role)
        if not isinstance(entries, list) or not entries:
            raise MetadataValidationError(f'files.{role} must be a non-empty list')

    has_example = any(
        isinstance(files_obj.get(role), list) and len(files_obj[role]) > 0
        for role in EXAMPLE_ROLES
    )
    if not has_example:
        raise MetadataValidationError('files must declare a non-empty example or exemplar list')

    resolved_roles = {}
    for role, entries in files_obj.items():
        if role not in ALLOWED_ROLES:
            raise MetadataValidationError(f'Unsupported files role: {role}')
        if not isinstance(entries, list):
            raise MetadataValidationError(f'files.{role} must be a list')
        resolved_roles[role] = [
            str(resolve_declared_path(exercise_root, role, entry).relative_to(exercise_root))
            for entry in entries
        ]

    return {
        'exercise_dir': str(exercise_root),
        'config_path': str(config_path.relative_to(exercise_root)),
        'resolved_files': resolved_roles,
    }


def main():
    parser = argparse.ArgumentParser(
        description='Validate exercise .meta/config.json file paths without heuristics.'
    )
    parser.add_argument(
        '--exercise-dir',
        type=Path,
        default=DEFAULT_EXERCISE_DIR,
        help='Path to exercise directory (defaults to exercises/practice/food-chain).',
    )
    parser.add_argument(
        '--json',
        action='store_true',
        help='Emit validation output as JSON.',
    )
    args = parser.parse_args()

    try:
        result = validate_exercise_metadata(args.exercise_dir)
    except (MetadataValidationError, json.JSONDecodeError, OSError) as exc:
        print(f'R36-T048 metadata check failed: {exc}', file=sys.stderr)
        raise SystemExit(1) from exc

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(
            f"R36-T048 metadata OK ({result['exercise_dir']}): "
            f"solution={result['resolved_files']['solution']}, "
            f"test={result['resolved_files']['test']}, "
            f"example={result['resolved_files'].get('example', result['resolved_files'].get('exemplar'))}"
        )


if __name__ == '__main__':
    main()
