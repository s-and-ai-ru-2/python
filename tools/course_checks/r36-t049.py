"""Isolated test runner for exercises/practice/camicia."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EXERCISE_DIR = REPO_ROOT / 'exercises' / 'practice' / 'camicia'


def sha256_file(path):
    """Return the hex SHA-256 digest for a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_exercise_paths(exercise_dir):
    """Resolve solution, test, and example paths from .meta/config.json."""
    exercise_root = Path(exercise_dir).resolve()
    config_path = exercise_root / '.meta' / 'config.json'
    config = json.loads(config_path.read_text(encoding='utf-8'))
    files = config['files']
    example_entries = files.get('example') or files.get('exemplar')
    resolved = {}
    for role, rel_path in (
        ('solution', files['solution'][0]),
        ('test', files['test'][0]),
        ('example', example_entries[0]),
    ):
        candidate = Path(rel_path)
        if candidate.is_absolute() or '..' in candidate.parts:
            raise ValueError(f'{role}: invalid relative path {rel_path!r}')
        full_path = (exercise_root / candidate).resolve()
        if not full_path.is_relative_to(exercise_root):
            raise ValueError(f'{role}: escapes exercise dir: {rel_path!r}')
        if not full_path.is_file():
            raise FileNotFoundError(f'{role}: missing file {full_path}')
        resolved[role] = rel_path
    return exercise_root, resolved


def parse_junit(junit_path):
    """Parse executed, passed, failed, and skipped test cases from JUnit XML."""
    if not junit_path.is_file():
        return 0, [], [], []
    tree = ET.parse(junit_path)
    testcases = tree.getroot().findall('.//testcase')
    passed = []
    failed = []
    skipped = []
    for case in testcases:
        name = case.attrib['name']
        if case.find('failure') is not None or case.find('error') is not None:
            failed.append(name)
        elif case.find('skipped') is not None:
            skipped.append(name)
        else:
            passed.append(name)
    return len(testcases), passed, failed, skipped


def run_isolated(exercise_dir=DEFAULT_EXERCISE_DIR, solution_override=None, k_expr=None):
    """Run pytest -q on camicia inside an isolated temporary copy."""
    exercise_root, paths = load_exercise_paths(exercise_dir)
    learner_stub = exercise_root / paths['solution']
    hash_before = sha256_file(learner_stub)

    candidate = (
        Path(solution_override).resolve()
        if solution_override is not None
        else exercise_root / paths['example']
    )
    if not candidate.is_file():
        raise FileNotFoundError(f'Candidate solution file not found: {candidate}')

    temp_root_path = None
    proc = None
    executed = 0
    passed = []
    failed = []
    skipped = []
    hash_after = None

    try:
        with tempfile.TemporaryDirectory(prefix='r36_t049_run_') as tmp_dir:
            temp_root_path = Path(tmp_dir)
            scratch_exercise = temp_root_path / 'camicia'
            shutil.copytree(exercise_root, scratch_exercise)
            shutil.copy2(candidate, scratch_exercise / paths['solution'])

            junit_path = temp_root_path / 'junit.xml'
            cmd = [sys.executable, '-m', 'pytest', '-q', f'--junitxml={junit_path}']
            if k_expr:
                cmd.extend(['-k', k_expr])
            cmd.append(paths['test'])

            proc = subprocess.run(
                cmd,
                cwd=scratch_exercise,
                capture_output=True,
                text=True,
                check=False,
            )
            executed, passed, failed, skipped = parse_junit(junit_path)
    finally:
        hash_after = sha256_file(learner_stub)
        if hash_before != hash_after:
            raise RuntimeError(
                f'Learner stub {learner_stub} modified during run: '
                f'{hash_before} != {hash_after}'
            )

    temp_cleaned = temp_root_path is not None and not temp_root_path.exists()
    ok = (
        proc is not None
        and proc.returncode == 0
        and executed > 0
        and not failed
        and not skipped
        and temp_cleaned
    )

    return {
        'ok': ok,
        'child_returncode': proc.returncode if proc is not None else 1,
        'executed_cases': executed,
        'passed_count': len(passed),
        'failed_count': len(failed),
        'skipped_count': len(skipped),
        'passed_names': passed,
        'failed_names': failed,
        'learner_stub': str(learner_stub.relative_to(REPO_ROOT)),
        'learner_hash_before': hash_before,
        'learner_hash_after': hash_after,
        'learner_unchanged': hash_before == hash_after,
        'temp_cleaned': temp_cleaned,
        'stdout': proc.stdout.strip() if proc is not None else '',
        'stderr': proc.stderr.strip() if proc is not None else '',
    }


def main():
    parser = argparse.ArgumentParser(
        description='Run camicia tests in an isolated temp directory.'
    )
    parser.add_argument(
        '--solution',
        type=Path,
        default=None,
        help='Optional path to candidate solution (defaults to .meta/example.py).',
    )
    parser.add_argument(
        '-k',
        dest='k_expr',
        default=None,
        help='Optional pytest -k filter expression.',
    )
    parser.add_argument(
        '--json',
        action='store_true',
        help='Emit structured JSON output.',
    )
    args = parser.parse_args()

    try:
        result = run_isolated(
            DEFAULT_EXERCISE_DIR,
            solution_override=args.solution,
            k_expr=args.k_expr,
        )
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        print(f'R36-T049 runner error: {exc}', file=sys.stderr)
        raise SystemExit(1) from exc

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        status = 'OK' if result['ok'] else 'FAILED'
        print(
            f"R36-T049 runner {status}: "
            f"executed={result['executed_cases']}, "
            f"passed={result['passed_count']}, "
            f"failed={result['failed_count']}, "
            f"child_rc={result['child_returncode']}, "
            f"learner_unchanged={result['learner_unchanged']}"
        )

    if not result['ok']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
