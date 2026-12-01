"""Verification suite for R36-T049 (exercises/practice/camicia)."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / 'exercises' / 'practice' / 'camicia'
CONFIG_PATH = EXERCISE_DIR / '.meta' / 'config.json'
RUNNER_SCRIPT = REPO_ROOT / 'tools' / 'course_checks' / 'r36-t049.py'
MAINTENANCE_DOC = REPO_ROOT / 'docs' / 'maintenance' / 'camicia.md'
EVIDENCE_PATH = Path(__file__).resolve().with_name('evidence.json')

NAMED_CASES = (
    'test_two_cards_one_trick',
    'test_three_cards_one_trick',
    'test_four_cards_one_trick',
)


def sha256_file(path):
    """Return the hex SHA-256 digest for a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_exercise_paths():
    """Resolve solution, test, and example paths from .meta/config.json."""
    config = json.loads(CONFIG_PATH.read_text(encoding='utf-8'))
    files = config['files']
    return {
        'solution': files['solution'][0],
        'test': files['test'][0],
        'example': files['example'][0],
    }


def invoke_runner(extra_args):
    """Invoke tools/course_checks/r36-t049.py --json and return (returncode, payload)."""
    cmd = [sys.executable, str(RUNNER_SCRIPT), '--json', *extra_args]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if not proc.stdout.strip():
        raise RuntimeError(
            f'Runner produced empty stdout (rc={proc.returncode}): {proc.stderr!r}'
        )
    return proc.returncode, json.loads(proc.stdout)


def get_tool_versions():
    """Collect Python and pytest versions for reproducibility evidence."""
    pytest_proc = subprocess.run(
        [sys.executable, '-m', 'pytest', '--version'],
        capture_output=True,
        text=True,
        check=True,
    )
    return {
        'python': sys.version.split()[0],
        'pytest': pytest_proc.stdout.strip(),
    }


def verify_maintenance_doc():
    """Verify docs/maintenance/camicia.md documents the runner command and tools."""
    if not MAINTENANCE_DOC.is_file():
        raise FileNotFoundError(f'Missing maintenance doc: {MAINTENANCE_DOC}')
    text = MAINTENANCE_DOC.read_text(encoding='utf-8')
    for required in ('tools/course_checks/r36-t049.py', 'pytest', 'pytest-subtests', 'configlet'):
        if required not in text:
            raise AssertionError(f'Maintenance doc missing {required!r}')


def main():
    if not RUNNER_SCRIPT.is_file():
        raise FileNotFoundError(f'Missing runner script: {RUNNER_SCRIPT}')

    paths = load_exercise_paths()
    stub_path = EXERCISE_DIR / paths['solution']
    stub_hash_initial = sha256_file(stub_path)
    if 'pass' not in stub_path.read_text(encoding='utf-8'):
        raise AssertionError('Learner stub does not contain expected pass placeholder.')

    verify_maintenance_doc()

    # 1. Real reference run (default .meta/example.py)
    ref_rc, ref_payload = invoke_runner([])
    if ref_rc != 0 or not ref_payload['ok']:
        raise AssertionError(f'Real reference run failed: rc={ref_rc}, payload={ref_payload}')
    if ref_payload['executed_cases'] <= 0:
        raise AssertionError('Real reference executed 0 cases.')
    missing_named = [name for name in NAMED_CASES if name not in ref_payload['passed_names']]
    if missing_named:
        raise AssertionError(f'Missing named cases in reference run: {missing_named}')
    if not ref_payload['temp_cleaned'] or not ref_payload['learner_unchanged']:
        raise AssertionError('Reference run left temp files or altered learner stub.')
    if sha256_file(stub_path) != stub_hash_initial:
        raise AssertionError('Learner stub hash changed after reference run.')

    # 2. Untouched learner stub run (must fail non-zero, hash unchanged)
    stub_rc, stub_payload = invoke_runner(['--solution', str(stub_path)])
    if stub_rc == 0 or stub_payload['ok'] or stub_payload['failed_count'] == 0:
        raise AssertionError(f'Learner stub unexpectedly passed: {stub_payload}')
    if not stub_payload['temp_cleaned'] or not stub_payload['learner_unchanged']:
        raise AssertionError('Stub run left temp files or altered learner stub.')
    if sha256_file(stub_path) != stub_hash_initial:
        raise AssertionError('Learner stub hash changed after stub run.')

    # 3. Deliberately failing reference run (must exit non-zero, hash unchanged)
    with tempfile.NamedTemporaryFile('w', suffix='.py', delete=False, encoding='utf-8') as tmp_fail:
        tmp_fail.write(
            'def simulate_game(player_a, player_b):\n'
            "    return {'status': 'wrong', 'cards': -1, 'tricks': -1}\n"
        )
        failing_ref_path = Path(tmp_fail.name)

    try:
        fail_rc, fail_payload = invoke_runner(['--solution', str(failing_ref_path)])
    finally:
        failing_ref_path.unlink(missing_ok=True)

    if fail_rc == 0 or fail_payload['ok'] or fail_payload['failed_count'] == 0:
        raise AssertionError(f'Failing reference run did not fail as expected: {fail_payload}')
    if not fail_payload['temp_cleaned'] or not fail_payload['learner_unchanged']:
        raise AssertionError('Failing reference run left temp files or altered learner stub.')
    if sha256_file(stub_path) != stub_hash_initial:
        raise AssertionError('Learner stub hash changed after failing reference run.')

    # 4. Empty test selection run (must exit non-zero with 0 executed cases, hash unchanged)
    empty_rc, empty_payload = invoke_runner(['-k', '__no_such_test_r36_t049__'])
    if empty_rc == 0 or empty_payload['ok'] or empty_payload['executed_cases'] != 0:
        raise AssertionError(f'Empty test selection did not fail as expected: {empty_payload}')
    if not empty_payload['temp_cleaned'] or not empty_payload['learner_unchanged']:
        raise AssertionError('Empty selection run left temp files or altered learner stub.')
    if sha256_file(stub_path) != stub_hash_initial:
        raise AssertionError('Learner stub hash changed after empty selection run.')

    evidence = {
        'task_id': 'R36-T049',
        'exercise': 'exercises/practice/camicia',
        'runner': str(RUNNER_SCRIPT.relative_to(REPO_ROOT)),
        'resolved_paths': paths,
        'tool_versions': get_tool_versions(),
        'learner_stub': {
            'path': str(stub_path.relative_to(REPO_ROOT)),
            'sha256': stub_hash_initial,
            'unsolved_verified': True,
            'all_runs_hash_identical': True,
        },
        'runs': {
            'real_reference': {
                'inputs': {'solution': paths['example'], 'k_expr': None},
                'expected': {'runner_rc': 0, 'all_passed': True, 'temp_cleaned': True},
                'actual': {
                    'runner_rc': ref_rc,
                    'child_returncode': ref_payload['child_returncode'],
                    'executed_cases': ref_payload['executed_cases'],
                    'passed_count': ref_payload['passed_count'],
                    'failed_count': ref_payload['failed_count'],
                    'named_cases': {
                        name: (name in ref_payload['passed_names']) for name in NAMED_CASES
                    },
                    'learner_unchanged': ref_payload['learner_unchanged'],
                    'temp_cleaned': ref_payload['temp_cleaned'],
                },
            },
            'learner_stub': {
                'inputs': {'solution': paths['solution'], 'k_expr': None},
                'expected': {'runner_rc': 1, 'failed_gt_zero': True, 'temp_cleaned': True},
                'actual': {
                    'runner_rc': stub_rc,
                    'child_returncode': stub_payload['child_returncode'],
                    'executed_cases': stub_payload['executed_cases'],
                    'failed_count': stub_payload['failed_count'],
                    'learner_unchanged': stub_payload['learner_unchanged'],
                    'temp_cleaned': stub_payload['temp_cleaned'],
                },
            },
            'failing_reference': {
                'inputs': {'solution': 'temporary_wrong_implementation', 'k_expr': None},
                'expected': {'runner_rc': 1, 'failed_gt_zero': True, 'temp_cleaned': True},
                'actual': {
                    'runner_rc': fail_rc,
                    'child_returncode': fail_payload['child_returncode'],
                    'executed_cases': fail_payload['executed_cases'],
                    'failed_count': fail_payload['failed_count'],
                    'learner_unchanged': fail_payload['learner_unchanged'],
                    'temp_cleaned': fail_payload['temp_cleaned'],
                },
            },
            'empty_test_selection': {
                'inputs': {'solution': paths['example'], 'k_expr': '__no_such_test_r36_t049__'},
                'expected': {'runner_rc': 1, 'executed_cases': 0, 'temp_cleaned': True},
                'actual': {
                    'runner_rc': empty_rc,
                    'child_returncode': empty_payload['child_returncode'],
                    'executed_cases': empty_payload['executed_cases'],
                    'learner_unchanged': empty_payload['learner_unchanged'],
                    'temp_cleaned': empty_payload['temp_cleaned'],
                },
            },
        },
    }

    EVIDENCE_PATH.write_text(json.dumps(evidence, indent=2) + os.linesep, encoding='utf-8')
    print(
        f"R36-T049 OK: reference={ref_payload['passed_count']}/{ref_payload['executed_cases']} passed, "
        f"failing_ref_rc={fail_rc} (failed={fail_payload['failed_count']}), "
        f"empty_sel_rc={empty_rc} (executed={empty_payload['executed_cases']}), "
        f"stub_unsolved=True (hash_unchanged=True)"
    )


if __name__ == '__main__':
    main()
