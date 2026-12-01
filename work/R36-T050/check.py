"""Isolated verification script for R36-T050 (exercises/practice/dominoes)."""

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / 'exercises' / 'practice' / 'dominoes'
CONFIG_PATH = EXERCISE_DIR / '.meta' / 'config.json'
HINTS_PATH = EXERCISE_DIR / '.docs' / 'hints.md'
EVIDENCE_PATH = Path(__file__).resolve().with_name('evidence.json')

NAMED_CASES = (
    'test_empty_input_empty_output',
    'test_singleton_input_singleton_output',
    'test_singleton_that_can_t_be_chained',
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
    with tempfile.TemporaryDirectory(prefix='r36_t050_') as tmp_dir:
        scratch_exercise = Path(tmp_dir) / 'dominoes'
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


def reproduce_contract_cases(example_path):
    """Execute the named subtle cases against a temp copy of .meta/example.py."""
    with tempfile.TemporaryDirectory(prefix='r36_t050_cases_') as tmp_dir:
        tmp_module = Path(tmp_dir) / 'dominoes_ref.py'
        shutil.copy2(example_path, tmp_module)
        spec = importlib.util.spec_from_file_location('r36_t050_ref', tmp_module)
        if spec is None or spec.loader is None:
            raise ImportError(f'Unable to load {tmp_module}')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        can_chain = module.can_chain

        cases = [
            {'case': 'test_empty_input_empty_output', 'input': [], 'expected': []},
            {'case': 'test_singleton_input_singleton_output', 'input': [(1, 1)], 'expected': [(1, 1)]},
            {'case': 'test_singleton_that_can_t_be_chained', 'input': [(1, 2)], 'expected': None},
        ]

        results = []
        for entry in cases:
            actual = can_chain(list(entry['input']))
            if actual != entry['expected']:
                raise AssertionError(
                    f"Contract mismatch for {entry['case']}: "
                    f"expected={entry['expected']!r}, actual={actual!r}"
                )
            results.append({
                'case': entry['case'],
                'input': entry['input'],
                'expected': entry['expected'],
                'actual': actual,
            })
        return results


def verify_hints_doc():
    """Verify hints.md includes the decision table, named cases, and unspecified boundary."""
    if not HINTS_PATH.is_file():
        raise FileNotFoundError(f'Missing hints file: {HINTS_PATH}')
    text = HINTS_PATH.read_text(encoding='utf-8')
    required = (
        '## Decision table',
        'test_empty_input_empty_output',
        'test_singleton_input_singleton_output',
        'test_singleton_that_can_t_be_chained',
        '`[]`',
        '`[(1, 1)]`',
        '`[(1, 2)]`',
        '`None`',
        'Unspecified behavior',
    )
    missing = [token for token in required if token not in text]
    if missing:
        raise AssertionError(f'hints.md missing required sections/tokens: {missing}')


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
    if 'pass' not in stub_path.read_text(encoding='utf-8'):
        raise AssertionError('Learner stub does not contain expected placeholder pass statement.')

    stub_result = run_in_temp_copy(None, paths, expect_pass=False)
    ref_result = run_in_temp_copy(example_path, paths, expect_pass=True)
    contract_cases = reproduce_contract_cases(example_path)
    verify_hints_doc()

    stub_hash_after = sha256_file(stub_path)
    if stub_hash_before != stub_hash_after:
        raise AssertionError('Working-tree learner stub was modified during check.')

    evidence = {
        'task_id': 'R36-T050',
        'exercise': 'exercises/practice/dominoes',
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
        'contract_cases': contract_cases,
    }

    EVIDENCE_PATH.write_text(json.dumps(evidence, indent=2) + os.linesep, encoding='utf-8')
    print(
        f"R36-T050 OK: reference={ref_result['passed_count']}/{ref_result['executed_cases']} passed, "
        f"contract_cases={len(contract_cases)} verified, "
        f"stub_unsolved=True (failed={stub_result['failed_count']}/{stub_result['executed_cases']})"
    )


if __name__ == '__main__':
    main()
