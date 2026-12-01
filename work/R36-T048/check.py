"""Isolated verification script for R36-T048 (exercises/practice/food-chain)."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / 'exercises' / 'practice' / 'food-chain'
CONFIG_PATH = EXERCISE_DIR / '.meta' / 'config.json'
CHECKER_SCRIPT = REPO_ROOT / 'tools' / 'course_checks' / 'r36-t048.py'
MAINTENANCE_DOC = REPO_ROOT / 'docs' / 'maintenance' / 'food-chain.md'
EVIDENCE_PATH = Path(__file__).resolve().with_name('evidence.json')

NAMED_CASES = (
    'test_fly',
    'test_spider',
    'test_bird',
)


def sha256_file(path):
    """Return the hex SHA-256 digest for a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_exercise_paths():
    """Resolve solution, test, and example relative paths from .meta/config.json."""
    config = json.loads(CONFIG_PATH.read_text(encoding='utf-8'))
    files = config['files']
    return {
        'solution': files['solution'][0],
        'test': files['test'][0],
        'example': files['example'][0],
    }


def run_in_temp_copy(candidate_source, paths, expect_pass=True):
    """Copy the exercise into a temp dir, swap in candidate_source if given, and run pytest -q."""
    with tempfile.TemporaryDirectory(prefix='r36_t048_') as tmp_dir:
        scratch_exercise = Path(tmp_dir) / 'food-chain'
        shutil.copytree(EXERCISE_DIR, scratch_exercise)

        solution_target = scratch_exercise / paths['solution']
        if candidate_source is not None:
            shutil.copy2(candidate_source, solution_target)

        junit_path = Path(tmp_dir) / 'junit.xml'
        cmd = [
            sys.executable,
            '-m',
            'pytest',
            '-q',
            f'--junitxml={junit_path}',
            paths['test'],
        ]
        proc = subprocess.run(
            cmd,
            cwd=scratch_exercise,
            capture_output=True,
            text=True,
            check=False,
        )

        if not junit_path.exists():
            raise RuntimeError(
                f'pytest did not produce {junit_path}; rc={proc.returncode}, '
                f'stdout={proc.stdout!r}, stderr={proc.stderr!r}'
            )

        tree = ET.parse(junit_path)
        root = tree.getroot()
        testcases = root.findall('.//testcase')
        executed = len(testcases)
        passed_names = []
        failed_names = []
        skipped_names = []

        for case in testcases:
            name = case.attrib['name']
            if case.find('failure') is not None or case.find('error') is not None:
                failed_names.append(name)
            elif case.find('skipped') is not None:
                skipped_names.append(name)
            else:
                passed_names.append(name)

        if expect_pass:
            if proc.returncode != 0:
                raise AssertionError(
                    f'Expected pytest pass, got rc={proc.returncode}\n'
                    f'stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}'
                )
            if executed == 0:
                raise AssertionError('Zero-test run detected.')
            if failed_names or skipped_names:
                raise AssertionError(
                    f'Unexpected failed={failed_names} skipped={skipped_names}'
                )
            missing_named = [name for name in NAMED_CASES if name not in passed_names]
            if missing_named:
                raise AssertionError(f'Missing named cases: {missing_named}')
        else:
            if proc.returncode == 0 or not failed_names:
                raise AssertionError('Learner stub appears solved; expected test failures.')

        return {
            'returncode': proc.returncode,
            'executed_cases': executed,
            'passed_count': len(passed_names),
            'failed_count': len(failed_names),
            'skipped_count': len(skipped_names),
            'named_cases': {
                name: (name in passed_names) for name in NAMED_CASES
            },
            'passed_names': passed_names,
            'stdout_tail': proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else '',
        }


def run_metadata_checker(exercise_dir):
    """Run tools/course_checks/r36-t048.py against exercise_dir."""
    return subprocess.run(
        [sys.executable, str(CHECKER_SCRIPT), '--exercise-dir', str(exercise_dir), '--json'],
        capture_output=True,
        text=True,
        check=False,
    )


def verify_metadata_fixtures():
    """Verify real metadata passes and all three invalid fixtures fail for the intended reason."""
    if not CHECKER_SCRIPT.is_file():
        raise FileNotFoundError(f'Missing metadata checker: {CHECKER_SCRIPT}')

    real_proc = run_metadata_checker(EXERCISE_DIR)
    if real_proc.returncode != 0:
        raise AssertionError(f'Real metadata check failed: {real_proc.stderr}')
    real_output = json.loads(real_proc.stdout)

    fixtures = [
        (
            'missing_reference',
            {'example': ['.meta/missing_example.py']},
            'declared file does not exist',
        ),
        (
            'missing_test',
            {'test': ['missing_food_chain_test.py']},
            'declared file does not exist',
        ),
        (
            'outside_exercise_path',
            {'solution': ['../outside.py']},
            'parent traversal not allowed',
        ),
    ]

    fixture_results = []
    for name, files_patch, expected_reason in fixtures:
        with tempfile.TemporaryDirectory(prefix=f'r36_t048_{name}_') as tmp_dir:
            scratch = Path(tmp_dir) / 'food-chain'
            shutil.copytree(EXERCISE_DIR, scratch)
            cfg_path = scratch / '.meta' / 'config.json'
            cfg = json.loads(cfg_path.read_text(encoding='utf-8'))
            cfg['files'].update(files_patch)
            cfg_path.write_text(json.dumps(cfg, indent=2) + os.linesep, encoding='utf-8')

            proc = run_metadata_checker(scratch)
            if proc.returncode == 0:
                raise AssertionError(f'Invalid fixture {name} unexpectedly passed.')
            if expected_reason not in proc.stderr:
                raise AssertionError(
                    f'Fixture {name} failed for unexpected reason: {proc.stderr!r}'
                )
            fixture_results.append({
                'fixture': name,
                'files_patch': files_patch,
                'expected_reason': expected_reason,
                'returncode': proc.returncode,
                'stderr': proc.stderr.strip(),
            })

    return real_output, fixture_results


def verify_maintenance_doc(paths):
    """Ensure docs/maintenance/food-chain.md names real paths and distinguishes generated files."""
    if not MAINTENANCE_DOC.is_file():
        raise FileNotFoundError(f'Missing maintenance doc: {MAINTENANCE_DOC}')
    text = MAINTENANCE_DOC.read_text(encoding='utf-8')
    required_snippets = (
        f"exercises/practice/food-chain/{paths['solution']}",
        f"exercises/practice/food-chain/{paths['test']}",
        f"exercises/practice/food-chain/{paths['example']}",
        'template.j2',
        'tests.toml',
        'Generated',
        'tools/course_checks/r36-t048.py',
    )
    missing = [item for item in required_snippets if item not in text]
    if missing:
        raise AssertionError(f'Maintenance doc missing required references: {missing}')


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


def main():
    paths = load_exercise_paths()
    stub_path = EXERCISE_DIR / paths['solution']
    example_path = EXERCISE_DIR / paths['example']

    stub_hash_before = sha256_file(stub_path)
    stub_text = stub_path.read_text(encoding='utf-8')
    if 'pass' not in stub_text:
        raise AssertionError('Learner stub does not contain expected placeholder pass statements.')

    stub_result = run_in_temp_copy(None, paths, expect_pass=False)
    ref_result = run_in_temp_copy(example_path, paths, expect_pass=True)
    real_metadata, fixture_results = verify_metadata_fixtures()
    verify_maintenance_doc(paths)

    stub_hash_after = sha256_file(stub_path)
    if stub_hash_before != stub_hash_after:
        raise AssertionError('Working-tree learner stub was modified during check.')

    evidence = {
        'task_id': 'R36-T048',
        'exercise': 'exercises/practice/food-chain',
        'resolved_paths': paths,
        'tool_versions': get_tool_versions(),
        'learner_stub': {
            'path': str(stub_path.relative_to(REPO_ROOT)),
            'sha256': stub_hash_after,
            'unsolved_verified': True,
            'executed_cases': stub_result['executed_cases'],
            'failed_count': stub_result['failed_count'],
        },
        'reference': {
            'source': str(example_path.relative_to(REPO_ROOT)),
            'returncode': ref_result['returncode'],
            'executed_cases': ref_result['executed_cases'],
            'passed_count': ref_result['passed_count'],
            'named_cases': ref_result['named_cases'],
            'passed_names': ref_result['passed_names'],
            'summary': ref_result['stdout_tail'],
        },
        'metadata_check': {
            'checker': str(CHECKER_SCRIPT.relative_to(REPO_ROOT)),
            'real_config': real_metadata,
            'invalid_fixtures': fixture_results,
        },
    }

    EVIDENCE_PATH.write_text(json.dumps(evidence, indent=2) + os.linesep, encoding='utf-8')
    print(
        f"R36-T048 OK: reference={ref_result['passed_count']}/{ref_result['executed_cases']} passed, "
        f"real_metadata=OK, invalid_fixtures={len(fixture_results)} failed as expected, "
        f"stub_unsolved=True (failed={stub_result['failed_count']}/{stub_result['executed_cases']})"
    )


if __name__ == '__main__':
    main()
