"""Run the preserved 144 native-tool security checks without pytest or PyTorch.

Usage: python3 -B tests/security/run_tools_security.py [--report output.json]
Only an explicit --report writes outside auto-cleaned temporary fixtures.
"""
import sys
sys.dont_write_bytecode = True
import argparse
import contextlib
import hashlib
import io
import json
from pathlib import Path
import runpy

EXPECTED_SHA = '48e858df0f3ef5b07f3f730d80593ffe8e533b91'
SUITES = [('tools_regression.py', 39), ('tools_focused.py', 81), ('tools_listing.py', 24)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, help='Explicit destination for a sanitized JSON report')
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    source = here.parents[1] / 'genesis_model' / 'tools.py'
    raw = source.read_bytes()
    sha = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
    if sha != EXPECTED_SHA:
        raise SystemExit('Source hash differs from the reviewed Phase 3C checkpoint; review before updating test pins.')
    suites = []
    checks = []
    for filename, expected_count in SUITES:
        # Legacy diagnostics may print absolute fixture paths. Capture them;
        # never include those logs or unfiltered result details in the report.
        captured = io.StringIO()
        with contextlib.redirect_stdout(captured), contextlib.redirect_stderr(captured):
            state = runpy.run_path(str(here / filename), run_name='__main__')
        if filename == 'tools_focused.py':
            data = state['report']['candidate']
            records = data['tests']
            summary = data['summary']
            extra = {'rejection_probes': data['rejection_probes'],
                     'invalid_handler_violations': len(data['invalid_handler_violations'])}
        else:
            records = state['records']
            summary = state['summary']
            extra = {}
            if filename == 'tools_regression.py':
                extra['preservation'] = state['groups']['Preserve']
        if len(records) != expected_count:
            raise SystemExit('Unexpected check count in ' + filename)
        suites.append({'file': filename, 'checks': expected_count, 'summary': summary, **extra})
        for record in records:
            # Names/statuses only: error details can contain private local paths.
            checks.append({'suite': filename, 'test': record['test'], 'status': record['status']})
        print(filename + ': ' + json.dumps(summary, sort_keys=True))
        state.clear()  # release auto-cleaned scratch directories
    if source.read_bytes() != raw:
        raise SystemExit('Source changed during testing')
    totals = {status: sum(check['status'] == status for check in checks)
              for status in ('PASS', 'FAIL', 'BLOCKED', 'NOT RUN')}
    report = {
        'source_git_blob_sha': sha,
        'source_sha256': hashlib.sha256(raw).hexdigest(),
        'python_version': sys.version.split()[0],
        'suites': suites,
        'summary': totals,
        'checks': checks,
        'limitations': [
            'Execution verified only in the Pi iPad runtime.',
            'Permission/resolution error handling used controlled fault injection; OS permission enforcement was not tested.',
            'No live HTTP/SSRF, resource-exhaustion or filesystem race tests.',
            'This suite is not a comprehensive security certification or the full model test suite.'
        ]
    }
    if args.report:
        args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('TOTAL: ' + json.dumps(totals, sort_keys=True))
    return 0 if totals == {'PASS': 144, 'FAIL': 0, 'BLOCKED': 0, 'NOT RUN': 0} else 1


if __name__ == '__main__':
    raise SystemExit(main())
