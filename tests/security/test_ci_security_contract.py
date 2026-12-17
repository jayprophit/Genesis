"""Bounded standard-library contract regressions (not the 186 suite).

Synthetic reports test consistency only; a coherent synthetic PASS is not proof
of execution. No model imports, external requests or source/pin updates.
"""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts import ci_security_contract as c
from scripts import ci_tools_evidence as helper

INVENTORY=c.inventory(ROOT/'tests/security/expected_tools_inventory.json')
SOURCE=helper.identity()
RUNTIME={'python_version':'3.14.7','implementation':'CPython','system':'Linux',
         'machine':'x86_64','sys_platform':'linux'}

def context(runtime=None):
    return {'source':dict(SOURCE),'runtime':dict(runtime or RUNTIME),'suites':deepcopy(INVENTORY)}

def report(mode='normal', runtime=None):
    r={'mode':'all','execution':{**dict(runtime or RUNTIME),'optimization':0 if mode=='normal' else 1},
       'source_integrity':{'status':'PASS','expected_git_blob_sha':SOURCE['git_blob_sha'],**SOURCE},
       'guarded_network_attempts':0,'checks':[],'suites':[]}
    for suite in INVENTORY:
        r['checks'].extend({'suite':suite['file'],**case,'status':'PASS','detail':{},'elapsed_ms':0.0} for case in suite['cases'])
        r['suites'].append({'file':suite['file'],'checks':len(suite['cases']),
                           'summary':{'PASS':len(suite['cases']),'FAIL':0,'BLOCKED':0,'NOT RUN':0}})
    recalc(r)
    return r

def recalc(r):
    for s in r['suites']:
        selected=[x for x in r['checks'] if x['suite']==s['file']]
        s['summary']=c.tally(selected)
        if s['file']=='tools_regression.py':s['preservation']=c.tally([x for x in selected if x.get('group')=='Preserve'])
        if s['file']=='tools_focused.py':s.update(rejection_probes=51,invalid_handler_violations=0)
    r['summary']=c.tally(r['checks'])
    r['summary']['NOT RUN']+=186-len(r['checks'])

MUTATIONS=[]
def mutate(name,fn):MUTATIONS.append((name,fn))
def setv(key,value):return lambda r:r.__setitem__(key,value)
def field(section,key,value):return lambda r:r[section].__setitem__(key,value)
def case(key,value):return lambda r:r['checks'][0].__setitem__(key,value)
mutate('missing case array',lambda r:r.pop('checks'))
mutate('empty case array',setv('checks',[]))
mutate('case array wrong type',setv('checks',{}))
mutate('missing one case',lambda r:r['checks'].pop())
mutate('duplicate replacing case',lambda r:r['checks'].__setitem__(0,deepcopy(r['checks'][1])))
mutate('duplicate appended case',lambda r:r['checks'].append(deepcopy(r['checks'][0])))
mutate('unknown case',case('test','unreviewed case'))
mutate('malformed identifier',case('test',[]))
mutate('unknown suite',case('suite','unreviewed.py'))
mutate('wrong group',case('group','Preserve'))
mutate('missing detail',lambda r:r['checks'][0].pop('detail'))
mutate('malformed record',lambda r:r['checks'].__setitem__(0,'PASS'))
mutate('unknown status',case('status','SKIP'))
mutate('missing status',lambda r:r['checks'][0].pop('status'))
mutate('negative elapsed',case('elapsed_ms',-1))
mutate('boolean elapsed',case('elapsed_ms',True))
mutate('nonfinite elapsed',case('elapsed_ms',float('nan')))
mutate('huge elapsed',case('elapsed_ms',10**1000))
mutate('missing suite array',lambda r:r.pop('suites'))
mutate('empty suites',setv('suites',[]))
mutate('duplicate suite',lambda r:r['suites'].__setitem__(1,deepcopy(r['suites'][0])))
mutate('wrong suite order',lambda r:r['suites'].reverse())
mutate('wrong suite count',lambda r:r['suites'][0].__setitem__('checks',38))
mutate('boolean suite count',lambda r:r['suites'][0].__setitem__('checks',True))
mutate('suite summary mismatch',lambda r:r['suites'][0]['summary'].__setitem__('PASS',38))
mutate('preservation mismatch',lambda r:r['suites'][0]['preservation'].__setitem__('PASS',15))
mutate('wrong rejection count',lambda r:r['suites'][1].__setitem__('rejection_probes',50))
mutate('handler violations in PASS',lambda r:r['suites'][1].__setitem__('invalid_handler_violations',1))
mutate('final total mismatch',field('summary','PASS',185))
mutate('boolean count',field('summary','FAIL',False))
mutate('float count',field('summary','FAIL',0.0))
mutate('negative count',field('summary','FAIL',-1))
mutate('unknown count key',field('summary','SKIP',0))
mutate('contradictory failed record',case('status','FAIL'))
mutate('wrong report mode',setv('mode','behavior'))
mutate('integrity-only mode',setv('mode','integrity'))
mutate('missing report mode',lambda r:r.pop('mode'))
mutate('wrong optimization',field('execution','optimization',1))
mutate('boolean optimization',field('execution','optimization',False))
mutate('wrong Python minor',field('execution','python_version','3.13.7'))
mutate('wrong Python patch',field('execution','python_version','3.14.6'))
mutate('wrong implementation',field('execution','implementation','PyPy'))
mutate('wrong system',field('execution','system','Darwin'))
mutate('wrong machine',field('execution','machine','arm64'))
mutate('wrong sys platform',field('execution','sys_platform','win32'))
mutate('missing runtime field',lambda r:r['execution'].pop('machine'))
mutate('missing runtime',lambda r:r.pop('execution'))
mutate('wrong source SHA',field('source_integrity','git_blob_sha','0'*40))
mutate('wrong expected source SHA',field('source_integrity','expected_git_blob_sha','0'*40))
mutate('wrong SHA256',field('source_integrity','sha256','0'*64))
mutate('missing SHA256',lambda r:r['source_integrity'].pop('sha256'))
mutate('source not attested',field('source_integrity','status','NOT RUN'))
mutate('network attempted',setv('guarded_network_attempts',1))
mutate('network unknown',lambda r:r.pop('guarded_network_attempts'))
mutate('boolean network counter',setv('guarded_network_attempts',False))
mutate('float network counter',setv('guarded_network_attempts',0.0))

def rejected(fn):
    try:fn()
    except (c.InvalidEvidence,TypeError,OverflowError):return True
    return False

class ContractTests(unittest.TestCase):
    def test_valid_modes_for_all_synthetic_matrix_hosts(self):
        for system,machine,plat in [('Linux','x86_64','linux'),('Windows','AMD64','win32'),('Darwin','arm64','darwin')]:
            for minor in range(10,15):
                runtime={**RUNTIME,'system':system,'machine':machine,'sys_platform':plat,'python_version':f'3.{minor}.1'}
                for mode in ['normal','optimized']:
                    with self.subTest(system=system,minor=minor,mode=mode):
                        self.assertEqual(c.validate(report(mode,runtime),context(runtime),mode,'success')['classification'],'PASS')

    def test_negative_mutations(self):
        for name,fn in MUTATIONS:
            with self.subTest(name=name):
                r=report();fn(r)
                self.assertTrue(rejected(lambda:c.validate(r,context(),'normal','success')))
        for value in [None,[],{},False]:
            with self.subTest(root=value):self.assertTrue(rejected(lambda:c.validate(value,context(),'normal','success')))

    def test_outcome_and_optimization_refusals(self):
        for outcome in ['failure','skipped','cancelled','']:
            with self.subTest(outcome=outcome):self.assertTrue(rejected(lambda:c.validate(report(),context(),'normal',outcome)))
        self.assertTrue(rejected(lambda:c.validate(report('optimized'),context(),'normal','success')))
        self.assertTrue(rejected(lambda:c.validate(report(),context(),'optimized','success')))

    def test_consistent_failed_final_suite_is_fail(self):
        r=report();r['checks'][-1]['status']='FAIL';recalc(r)
        self.assertEqual(c.validate(r,context(),'normal','failure')['classification'],'FAIL')
        self.assertTrue(rejected(lambda:c.validate(r,context(),'normal','success')))

    def test_valid_blocked_prefix_retains_not_run(self):
        r=report();r['checks']=r['checks'][:39];r['suites']=r['suites'][:1]
        r['checks'][0]['status']='BLOCKED';recalc(r)
        v=c.validate(r,context(),'normal','failure')
        self.assertEqual(v['classification'],'BLOCKED');self.assertEqual(v['summary']['NOT RUN'],147)
        r['checks'][0]['status']='PASS';recalc(r)
        self.assertTrue(rejected(lambda:c.validate(r,context(),'normal','failure')))

    def test_unexpected_continuation_after_failed_suite(self):
        r=report();r['checks'][0]['status']='FAIL';recalc(r)
        self.assertTrue(rejected(lambda:c.validate(r,context(),'normal','failure')))

    def test_strict_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'report.json'
            for raw in [b'{"a":1,"a":1}',b'{"a":NaN}',b'{"a":Infinity}',b'{"a":1e999}',b'{bad}',b'\xff']:
                with self.subTest(raw=raw):
                    p.write_bytes(raw)
                    with self.assertRaises((ValueError,UnicodeError)):c.strict_json(p)
            p.write_bytes(b' '*(c.MAX_JSON_BYTES+1))
            with self.assertRaises(c.InvalidEvidence):c.strict_json(p)

    def test_inventory_refuses_missing_duplicated_or_unknown_cases(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'inventory.json';base={'version':1,'suites':deepcopy(INVENTORY)}
            variants=[]
            d=deepcopy(base);d['suites'][0]['cases'].pop();variants.append(d)
            d=deepcopy(base);d['suites'][0]['cases'][0]=deepcopy(d['suites'][0]['cases'][1]);variants.append(d)
            d=deepcopy(base);d['suites'][0]['file']='other.py';variants.append(d)
            d=deepcopy(base);d['version']=True;variants.append(d)
            for d in variants:
                p.write_text(json.dumps(d))
                with self.assertRaises(c.InvalidEvidence):c.inventory(p)

    def test_actual_source_must_match_pinned_both_hashes(self):
        for key in ['git_blob_sha','sha256']:
            wrong={**SOURCE,key:'0'*len(SOURCE[key])}
            with self.subTest(key=key), self.assertRaises(c.InvalidEvidence):c.expectations(ROOT,'3.14',wrong)

    def test_runtime_environment_binding(self):
        for label,system,machine,plat,runner_os,arch in [('ubuntu-24.04','Linux','x86_64','linux','Linux','X64'),('windows-2025','Windows','AMD64','win32','Windows','X64'),('macos-15','Darwin','arm64','darwin','macOS','ARM64')]:
            with patch.object(c.platform,'python_version',return_value='3.14.7'),patch.object(c.platform,'python_implementation',return_value='CPython'),patch.object(c.platform,'system',return_value=system),patch.object(c.platform,'machine',return_value=machine),patch.object(c.sys,'platform',plat),patch.dict(c.os.environ,GENESIS_RUNNER_LABEL=label,RUNNER_OS=runner_os,RUNNER_ARCH=arch):
                self.assertEqual(c.expectations(ROOT,'3.14',SOURCE)['runtime']['system'],system)
                with patch.dict(c.os.environ,RUNNER_ARCH='UNEXPECTED'),self.assertRaises(c.InvalidEvidence):c.expectations(ROOT,'3.14',SOURCE)
                with self.assertRaises(c.InvalidEvidence):c.expectations(ROOT,'3.13',SOURCE)
                with patch.object(c.platform,'machine',return_value='UNEXPECTED'),self.assertRaises(c.InvalidEvidence):c.expectations(ROOT,'3.14',SOURCE)
                with patch.dict(c.os.environ,GENESIS_RUNNER_LABEL='UNEXPECTED'),self.assertRaises(c.InvalidEvidence):c.expectations(ROOT,'3.14',SOURCE)

    def test_integrated_helper_fails_closed_and_keeps_valid_other_mode(self):
        args=SimpleNamespace(python='3.14',setup_outcome='success',normal_outcome='success',optimized_outcome='success')
        with tempfile.TemporaryDirectory() as tmp,patch.object(helper,'ARTIFACTS',Path(tmp)),patch.object(helper,'expectations',return_value=context()):
            a=Path(tmp)/'security-normal.json';z=Path(tmp)/'security-optimized.json'
            a.write_text(json.dumps(report()));z.write_text(json.dumps(report('optimized')))
            self.assertEqual(helper.security_report(args)['classification'],'PASS')
            a.write_text('{"mode":"all","mode":"all"}')
            v=helper.security_report(args);self.assertEqual(v['classification'],'FAIL');self.assertIsNone(v['summary']['modes'][0]['summary']);self.assertEqual(v['summary']['modes'][1]['classification'],'PASS')
            a.unlink();self.assertEqual(helper.security_report(args)['classification'],'FAIL')
            args.setup_outcome='failure'
            v=helper.security_report(args);self.assertEqual(v['classification'],'BLOCKED');self.assertEqual(v['summary']['modes'][0]['summary']['NOT RUN'],186)

if __name__=='__main__':
    print('Synthetic malformed-report mutations:',len(MUTATIONS))
    unittest.main(verbosity=2)
