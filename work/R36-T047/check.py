"""Isolated verification script for R36-T047 (exercises/practice/accumulate)."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_DIR = REPO_ROOT / 'exercises' / 'practice' / 'accumulate'
CONFIG_PATH = EXERCISE_DIR / '.meta' / 'config.json'
HINTS_PATH = EXERCISE_DIR / '.docs' / 'hints.md'
EVIDENCE_PATH = Path(__file__).resolve().with_name('evidence.json')

NAMED_CASES = (
    'test_empty_sequence',
    'test_pow',
    'test_divmod',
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
    with tempfile.TemporaryDirectory(prefix='r36_t047_') as tmp_dir:
        scratch_exercise = Path(tmp_dir) / 'accumulate'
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


def verify_hint_micro_examples():
    """Execute the published Python micro-examples in hints.md and assert their outputs."""
    if not HINTS_PATH.exists():
        raise FileNotFoundError(f'Missing hints file: {HINTS_PATH}')

    hints_text = HINTS_PATH.read_text(encoding='utf-8')
    if 'def accumulate(' in hints_text:
        raise AssertionError('hints.md must not include a full accumulate() solution listing.')
    if 'https://docs.python.org/3/' not in hints_text:
        raise AssertionError('hints.md must link to the official Python documentation.')

    blocks = re.findall(r'```python\n(.*?)```', hints_text, flags=re.DOTALL)
    if len(blocks) != 2:
        raise AssertionError(f'Expected exactly 2 python code blocks in hints.md, found {len(blocks)}.')

    copy_ns = {}
    exec(compile(blocks[0], str(HINTS_PATH), 'exec'), {}, copy_ns)
    expected_copy = {'results': [20, 40, 60], 'original': [10, 20, 30]}
    actual_copy = {'results': copy_ns.get('results'), 'original': copy_ns.get('original')}
    if actual_copy != expected_copy:
        raise AssertionError(f'Copy micro-example mismatch: expected={expected_copy}, actual={actual_copy}')

    pitfall_ns = {}
    exec(compile(blocks[1], str(HINTS_PATH), 'exec'), {}, pitfall_ns)
    expected_pitfall = {'original': [20, 40, 60], 'pitfall_error': 'TypeError'}
    actual_pitfall = {
        'original': pitfall_ns.get('original'),
        'pitfall_error': pitfall_ns.get('pitfall_error'),
    }
    if actual_pitfall != expected_pitfall:
        raise AssertionError(f'Pitfall micro-example mismatch: expected={expected_pitfall}, actual={actual_pitfall}')

    for token in ('[20, 40, 60]', '[10, 20, 30]', 'TypeError'):
        if token not in hints_text:
            raise AssertionError(f'Expected output token {token!r} missing from hints.md.')

    return [
        {
            'name': 'non_mutating_copy_for_append',
            'code': blocks[0].strip(),
            'expected': expected_copy,
            'actual': actual_copy,
        },
        {
            'name': 'contrasting_inplace_mutation_pitfall',
            'code': blocks[1].strip(),
            'expected': expected_pitfall,
            'actual': actual_pitfall,
        },
    ]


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
    micro_examples = verify_hint_micro_examples()

    stub_hash_after = sha256_file(stub_path)
    if stub_hash_before != stub_hash_after:
        raise AssertionError('Working-tree learner stub was modified during check.')

    evidence = {
        'task_id': 'R36-T047',
        'exercise': 'exercises/practice/accumulate',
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
        'micro_examples': micro_examples,
    }

    EVIDENCE_PATH.write_text(json.dumps(evidence, indent=2) + os.linesep, encoding='utf-8')
    print(
        f"R36-T047 OK: reference={ref_result['passed_count']}/{ref_result['executed_cases']} passed, "
        f"micro_examples={len(micro_examples)} verified, "
        f"stub_unsolved=True (failed={stub_result['failed_count']}/{stub_result['executed_cases']})"
    )


if __name__ == '__main__':
    main()
