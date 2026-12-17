"""Structural consistency checks for the trusted standalone producer.

Not a proof of execution and not protection from a compromised producer/runner.
The checked-in inventory/checkpoint and current job runtime are trusted inputs.
"""
import json
import math
from pathlib import Path
import platform
import os
import sys

COUNTS = {'tools_regression.py':39, 'tools_focused.py':81,
          'tools_listing.py':24, 'tools_search.py':42}
STATES = ('PASS','FAIL','BLOCKED','NOT RUN')
MAX_JSON_BYTES = 2_000_000

class InvalidEvidence(ValueError):
    pass

def need(condition, reason):
    if not condition:
        raise InvalidEvidence(reason)

def strict_json(path):
    def pairs(items):
        result = {}
        for key, value in items:
            need(key not in result, 'duplicate JSON object key')
            result[key] = value
        return result
    def constant(value):
        raise InvalidEvidence('non-finite JSON value')
    def number(raw):
        value = float(raw)
        need(math.isfinite(value), 'non-finite JSON number')
        return value
    path = Path(path)
    need(path.stat().st_size <= MAX_JSON_BYTES, 'JSON evidence exceeds byte limit')
    # Bound actual bytes too, in case a file grows after stat.
    with path.open('rb') as handle:
        raw = handle.read(MAX_JSON_BYTES + 1)
    need(len(raw) <= MAX_JSON_BYTES, 'JSON evidence exceeds byte limit')
    return json.loads(raw.decode('utf-8'), object_pairs_hook=pairs, parse_constant=constant, parse_float=number)

def counts(value):
    need(isinstance(value, dict) and set(value) == set(STATES), 'invalid summary keys')
    need(all(type(value[k]) is int and value[k] >= 0 for k in STATES), 'invalid summary count')
    return value

def tally(records):
    return {s:sum(r['status'] == s for r in records) for s in STATES}

def inventory(path):
    value = strict_json(path)
    need(isinstance(value, dict) and type(value.get('version')) is int
         and value['version'] == 1, 'invalid inventory version')
    suites = value.get('suites')
    need(isinstance(suites, list) and len(suites) == 4, 'invalid inventory suites')
    need([s.get('file') if isinstance(s,dict) else None for s in suites] == list(COUNTS),
         'invalid inventory order')
    for suite in suites:
        cases = suite.get('cases')
        need(isinstance(cases, list) and len(cases) == COUNTS[suite['file']], 'invalid inventory count')
        seen = set()
        for case in cases:
            need(isinstance(case, dict) and set(case) <= {'test','group'}
                 and isinstance(case.get('test'), str) and bool(case['test']), 'invalid inventory case')
            need(case['test'] not in seen, 'duplicate inventory case')
            seen.add(case['test'])
            need('group' not in case or isinstance(case['group'],str), 'invalid inventory group')
    return suites

def expectations(root, requested, actual_source):
    root = Path(root)
    pin = strict_json(root/'tests/security/checkpoint.json')
    need(isinstance(pin,dict) and type(pin.get('version')) is int and pin['version'] == 1
         and pin.get('source') == 'genesis_model/tools.py', 'invalid source checkpoint')
    need(actual_source == {'git_blob_sha':pin.get('source_git_blob_sha'),
                           'sha256':pin.get('source_sha256')}, 'source does not match reviewed checkpoint')
    need(requested in ('3.10','3.11','3.12','3.13','3.14'), 'unexpected requested Python')
    current = {'python_version':platform.python_version(), 'implementation':platform.python_implementation(),
               'system':platform.system(), 'machine':platform.machine(), 'sys_platform':sys.platform}
    need(current['implementation'] == 'CPython' and current['python_version'].startswith(requested+'.'),
         'unexpected classifier interpreter')
    hosts = {'ubuntu-24.04':('Linux','linux','x86_64','Linux','X64'),
             'windows-2025':('Windows','win32','amd64','Windows','X64'),
             'macos-15':('Darwin','darwin','arm64','macOS','ARM64')}
    label = os.environ.get('GENESIS_RUNNER_LABEL')
    need(label in hosts, 'unexpected runner label')
    system, sys_platform, machine, runner_os, runner_arch = hosts[label]
    need((current['system'],current['sys_platform'],current['machine'].lower()) == (system,sys_platform,machine)
         and os.environ.get('RUNNER_OS') == runner_os and os.environ.get('RUNNER_ARCH') == runner_arch,
         'runner platform/interpreter metadata mismatch')
    return {'source':actual_source, 'runtime':current,
            'suites':inventory(root/'tests/security/expected_tools_inventory.json')}

def validate(data, expected, mode, outcome):
    need(mode in ('normal','optimized'), 'invalid execution mode')
    need(outcome in ('success','failure'), 'report with non-executed step outcome')
    need(isinstance(data,dict) and data.get('mode') == 'all', 'not an attested all-mode report')
    runtime = data.get('execution')
    need(isinstance(runtime,dict), 'missing execution metadata')
    need(type(runtime.get('optimization')) is int and runtime['optimization'] == (0 if mode == 'normal' else 1),
         'incorrect optimization metadata')
    need(all(runtime.get(k) == v for k,v in expected['runtime'].items()), 'incorrect runtime metadata')
    attestation = data.get('source_integrity')
    want = {'status':'PASS','expected_git_blob_sha':expected['source']['git_blob_sha'], **expected['source']}
    need(isinstance(attestation,dict) and attestation == want, 'incorrect source attestation')
    need(type(data.get('guarded_network_attempts')) is int and data['guarded_network_attempts'] == 0,
         'prohibited or unknown network attempts')
    records = data.get('checks')
    summaries = data.get('suites')
    need(isinstance(records,list) and bool(records), 'missing per-case records')
    need(isinstance(summaries,list) and 1 <= len(summaries) <= 4, 'missing suite records')
    names = [s.get('file') if isinstance(s,dict) else None for s in summaries]
    wanted = expected['suites']
    need(names == [s['file'] for s in wanted[:len(names)]], 'suite inventory/order mismatch')
    expected_cases = {(s['file'],c['test']):c for s in wanted[:len(names)] for c in s['cases']}
    seen = set()
    for record in records:
        need(isinstance(record,dict) and isinstance(record.get('suite'),str)
             and isinstance(record.get('test'),str), 'malformed case identifier')
        case_id = (record['suite'],record['test'])
        need(case_id in expected_cases and case_id not in seen, 'unknown or duplicate case identifier')
        seen.add(case_id)
        need(record.get('status') in STATES, 'invalid case status')
        need('detail' in record, 'missing case observation')
        elapsed = record.get('elapsed_ms')
        need(type(elapsed) in (int,float) and math.isfinite(elapsed) and elapsed >= 0,
             'invalid case elapsed time')
        case = expected_cases[case_id]
        need(record.get('group') == case.get('group') and ('group' in record) == ('group' in case),
             'case group mismatch')
    need(seen == set(expected_cases), 'missing expected cases')
    for summary in summaries:
        name = summary['file']
        selected = [r for r in records if r['suite'] == name]
        need(type(summary.get('checks')) is int and summary['checks'] == COUNTS[name], 'suite count mismatch')
        need(counts(summary.get('summary')) == tally(selected), 'suite summary contradicts records')
        if name == 'tools_regression.py':
            preservation = [r for r in selected if r.get('group') == 'Preserve']
            need(len(preservation) == 16 and counts(summary.get('preservation')) == tally(preservation),
                 'preservation summary mismatch')
        if name == 'tools_focused.py':
            n, violations = summary.get('rejection_probes'), summary.get('invalid_handler_violations')
            need(type(n) is int and 0 <= n <= 51 and type(violations) is int and violations >= 0,
                 'malformed rejection-probe summary')
            if all(r['status'] == 'PASS' for r in selected):
                need(n == 51 and violations == 0, 'invalid passing rejection-probe summary')
    for summary in summaries[:-1]:
        need(summary['summary']['FAIL'] == 0 and summary['summary']['BLOCKED'] == 0,
             'producer continued after a stopping suite')
    # Existing producer stops after a whole suite fails/is blocked. Permit only
    # that complete prefix, with precisely derived NOT RUN trailing cases.
    missing = sum(len(s['cases']) for s in wanted[len(summaries):])
    if missing:
        last = summaries[-1]['summary']
        need(last['FAIL'] > 0 or last['BLOCKED'] > 0, 'unjustified missing suites')
    total = tally(records)
    total['NOT RUN'] += missing
    need(counts(data.get('summary')) == total, 'final summary contradicts records')
    passed = total == {'PASS':186,'FAIL':0,'BLOCKED':0,'NOT RUN':0}
    need((outcome == 'success') == passed, 'step outcome contradicts cases')
    classification = 'PASS' if passed else ('FAIL' if total['FAIL'] else ('BLOCKED' if total['BLOCKED'] else 'FAIL'))
    return {'mode':mode,'classification':classification,'step_outcome':outcome,
            'summary':total,'runtime':runtime,'metadata_verified':True,'source_integrity':attestation}
