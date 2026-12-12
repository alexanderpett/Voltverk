"""Run the named unittest checks in the release coverage matrix."""

import argparse
import io
import json
import os
from pathlib import Path
import platform
import re
import sys
import tomllib
import traceback
import unittest


QA_DIR = Path(__file__).resolve().parent
ROLES = ('drawing', 'stress', 'standards')
TEST_NAME = re.compile(r'test_\w+\.\w+\.test_\w+')


def load_matrix(path):
    with path.open('rb') as file:
        matrix = tomllib.load(file)
    sources = matrix['sources']
    cases = matrix['cases']
    if not cases:
        raise ValueError('The matrix contains no cases')
    for key, source in sources.items():
        if not source['title'].strip() or not source['url'].startswith('https://'):
            raise ValueError(f'{key}: a source needs a title and HTTPS link')

    seen = set()
    for case in cases:
        key = case['id']
        if not re.fullmatch(r'[A-Z0-9-]+', key) or key in seen:
            raise ValueError(f'{key}: case IDs must be unique uppercase IDs')
        seen.add(key)
        if case['role'] not in ROLES:
            raise ValueError(f'{key}: unknown role {case["role"]!r}')
        for field in ('check', 'boundary'):
            if not case[field].strip():
                raise ValueError(f'{key}: missing {field}')
        tests = case.get('tests', [])
        if case['state'] == 'automated':
            if not tests or any(not TEST_NAME.fullmatch(test) for test in tests):
                raise ValueError(f'{key}: list exact unittest method IDs')
            if len(tests) != len(set(tests)):
                raise ValueError(f'{key}: test IDs in a case must be unique')
        elif case['state'] != 'pending' or tests:
            raise ValueError(f'{key}: state must be automated or pending, with tests only for automated cases')
        refs = case.get('sources', [])
        if case['role'] == 'standards' and not refs:
            raise ValueError(f'{key}: standards cases need source references')
        if set(refs) - sources.keys():
            raise ValueError(f'{key}: unknown source references {sorted(set(refs) - sources.keys())}')
    return sources, cases


def run_test(name):
    loader = unittest.TestLoader()
    output = io.StringIO()
    try:
        suite = loader.loadTestsFromName(name)
        if loader.errors:
            return {'status': 'load-error', 'log': '\n'.join(loader.errors)}
        cases = list(suite)
        if len(cases) != 1 or cases[0].id() != name:
            return {'status': 'missing', 'log': f'Expected exactly one test with ID {name}'}
        result = unittest.TextTestRunner(stream=output, verbosity=2).run(suite)
    except Exception:
        return {'status': 'error', 'log': traceback.format_exc()}

    if result.errors:
        status = 'error'
    elif result.failures:
        status = 'fail'
    elif result.skipped:
        status = 'skipped'
    elif result.expectedFailures or result.unexpectedSuccesses:
        status = 'expected-failure' if result.expectedFailures else 'unexpected-success'
    elif result.testsRun != 1:
        status = 'missing'
    else:
        status = 'pass'
    return {'status': status, 'log': output.getvalue().strip()}


def markdown(report):
    labels = {'pass': 'Testene bestått', 'fail': 'Testkjøringen feilet', 'pending': 'Valgte kontrollpunkter åpne'}
    status = labels[report['status']]
    lines = ['# Voltverk QA', '', f'**{status}** · {report["platform"]} · Python {report["python"]}']
    if report['revision']:
        lines.append(f'Revisjon `{report["revision"]}`')
    lines.extend(['', 'Resultatene gjelder de navngitte kontrollene. Faglig verifikasjon krever anleggets eget underlag.', '',
                  '| Kontroll-ID | Rolle | Resultat | Kontroll | Avgrensning | Kilder |',
                  '| --- | --- | --- | --- | --- | --- |'])
    for case in report['cases']:
        refs = ', '.join(f'[{key}]({report["sources"][key]["url"]})' for key in case.get('sources', []))
        columns = (case['id'], case['role'], case['result'], case['check'], case['boundary'], refs)
        lines.append('| ' + ' | '.join(s.replace('|', r'\|').replace('\n', ' ') for s in columns) + ' |')
    lines.extend(['', '## Testmetoder og kontroll-ID-er', ''])
    for name, result in report['tests'].items():
        case_ids = ', '.join(case['id'] for case in report['cases'] if name in case.get('tests', []))
        lines.append(f'- **{result["status"]}** `{name}` ({case_ids})')
    return '\n'.join(lines) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--role', choices=ROLES)
    group.add_argument('--case', metavar='ID', help='Run one matrix case')
    parser.add_argument('--output', type=Path, default=QA_DIR / 'results', help='Directory for JSON and Markdown')
    args = parser.parse_args(argv)
    try:
        sources, cases = load_matrix(QA_DIR / 'coverage.toml')
    except (OSError, KeyError, TypeError, AttributeError, ValueError) as error:
        parser.error(f'invalid coverage matrix: {error}')

    cases = [case for case in cases if (not args.role or case['role'] == args.role)
             and (not args.case or case['id'] == args.case)]
    if not cases:
        parser.error('no cases match the selection')

    root = QA_DIR.parent
    sys.path[:0] = [str(root / 'tests'), str(root)]
    tests = {}
    for case in cases:
        if case['state'] == 'pending':
            case['result'] = 'pending'
            continue
        for name in case['tests']:
            if name in tests:
                continue
            result = tests[name] = run_test(name)
            print(f'{result["status"]:>18} {name}', flush=True)
            if result['status'] != 'pass':
                print(result['log'], file=sys.stderr)
        case['result'] = 'pass' if all(tests[name]['status'] == 'pass' for name in case['tests']) else 'fail'

    failed = any(case['result'] == 'fail' for case in cases)
    status = 'fail' if failed else ('pass' if tests else 'pending')
    report = {'status': status, 'platform': platform.system(), 'python': platform.python_version(),
              'revision': os.environ.get('GITHUB_SHA'), 'sources': sources, 'cases': cases, 'tests': tests}
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    summary = markdown(report)
    (args.output / 'summary.md').write_text(summary, encoding='utf-8')
    if summary_path := os.environ.get('GITHUB_STEP_SUMMARY'):
        with Path(summary_path).open('a', encoding='utf-8') as file:
            file.write(summary)
    print(f'{status.upper()} — {len(tests)} named tests, {sum(c["result"] == "pending" for c in cases)} pending cases. '
          f'Reports in {args.output}')
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
