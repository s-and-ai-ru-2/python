"""Isolated verification script for R36-T046 (exercises/practice/allergies)."""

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
EXERCISE_DIR = REPO_ROOT / 'exercises' / 'practice' / 'allergies'
CONFIG_PATH = EXERCISE_DIR / '.meta' / 'config.json'
ALTERNATIVE_PATH = Path(__file__).resolve().with_name('alternative.py')
EVIDENCE_PATH = Path(__file__).resolve().with_name('evidence.json')

NAMED_CASES = (
    'test_eggs_not_allergic_to_anything',
    'test_allergic_only_to_eggs',
    'test_allergic_to_eggs_and_something_else',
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
    with tempfile.TemporaryDirectory(prefix='r36_t046_') as tmp_dir:
        scratch_exercise = Path(tmp_dir) / 'allergies'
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


def load_allergies_class(module_path, module_name):
    """Load Allergies class from an arbitrary module file without modifying sys.path."""
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f'Unable to load module spec from {module_path}')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.Allergies


def compare_sample_inputs(example_path):
    """Compare expected vs actual outputs for named and boundary inputs."""
    ref_cls = load_allergies_class(example_path, 'r36_t046_ref')
    alt_cls = load_allergies_class(ALTERNATIVE_PATH, 'r36_t046_alt')

    samples = [
        {'case': 'test_eggs_not_allergic_to_anything', 'score': 0, 'item': 'eggs', 'expected': False},
        {'case': 'test_allergic_only_to_eggs', 'score': 1, 'item': 'eggs', 'expected': True},
        {'case': 'test_allergic_to_eggs_and_something_else', 'score': 3, 'item': 'eggs', 'expected': True},
        {'case': 'worked_example_score_34', 'score': 34, 'item': None, 'expected': ['peanuts', 'chocolate']},
        {'case': 'worked_example_score_257', 'score': 257, 'item': None, 'expected': ['eggs']},
        {
            'case': 'test_no_allergen_score_parts',
            'score': 509,
            'item': None,
            'expected': ['eggs', 'shellfish', 'strawberries', 'tomatoes', 'chocolate', 'pollen', 'cats'],
        },
    ]

    comparisons = []
    for sample in samples:
        score = sample['score']
        item = sample['item']
        expected = sample['expected']
        if item is not None:
            ref_actual = ref_cls(score).allergic_to(item)
            alt_actual = alt_cls(score).allergic_to(item)
        else:
            ref_actual = ref_cls(score).lst
            alt_actual = alt_cls(score).lst

        if ref_actual != expected or alt_actual != expected:
            raise AssertionError(
                f"Sample mismatch for {sample['case']}: "
                f'expected={expected!r}, ref={ref_actual!r}, alt={alt_actual!r}'
            )
        comparisons.append({
            'case': sample['case'],
            'inputs': {'score': score, 'item': item},
            'expected': expected,
            'reference_actual': ref_actual,
            'alternative_actual': alt_actual,
        })
    return comparisons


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

    if not ALTERNATIVE_PATH.exists():
        raise FileNotFoundError(f'Missing alternative implementation: {ALTERNATIVE_PATH}')

    stub_hash_before = sha256_file(stub_path)
    stub_text = stub_path.read_text(encoding='utf-8')
    if 'pass' not in stub_text:
        raise AssertionError('Learner stub does not contain expected placeholder pass statements.')

    stub_result = run_in_temp_copy(None, paths, expect_pass=False)
    ref_result = run_in_temp_copy(example_path, paths, expect_pass=True)
    alt_result = run_in_temp_copy(ALTERNATIVE_PATH, paths, expect_pass=True)

    if ref_result['passed_names'] != alt_result['passed_names']:
        raise AssertionError('Reference and alternative passed test sets do not match.')

    sample_comparisons = compare_sample_inputs(example_path)

    stub_hash_after = sha256_file(stub_path)
    if stub_hash_before != stub_hash_after:
        raise AssertionError('Working-tree learner stub was modified during check.')

    evidence = {
        'task_id': 'R36-T046',
        'exercise': 'exercises/practice/allergies',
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
            'summary': ref_result['stdout_tail'],
        },
        'alternative': {
            'source': str(ALTERNATIVE_PATH.relative_to(REPO_ROOT)),
            'returncode': alt_result['returncode'],
            'executed_cases': alt_result['executed_cases'],
            'passed_count': alt_result['passed_count'],
            'named_cases': alt_result['named_cases'],
            'summary': alt_result['stdout_tail'],
        },
        'agreement': {
            'same_executed_count': ref_result['executed_cases'] == alt_result['executed_cases'],
            'same_passed_set': ref_result['passed_names'] == alt_result['passed_names'],
            'named_cases_all_passed': all(
                ref_result['named_cases'][name] and alt_result['named_cases'][name]
                for name in NAMED_CASES
            ),
        },
        'sample_comparisons': sample_comparisons,
    }

    EVIDENCE_PATH.write_text(json.dumps(evidence, indent=2) + os.linesep, encoding='utf-8')
    print(
        f"R36-T046 OK: reference={ref_result['passed_count']}/{ref_result['executed_cases']} passed, "
        f"alternative={alt_result['passed_count']}/{alt_result['executed_cases']} passed, "
        f"stub_unsolved=True (failed={stub_result['failed_count']}/{stub_result['executed_cases']})"
    )


if __name__ == '__main__':
    main()
