"""GitHub-hosted CI evidence only: no production behavior changes or training.

Dependency installation is a separate workflow step. This script records actual
runtime/dependencies and fails the job for FAIL, BLOCKED or missing evidence.
"""
import argparse
import ast
from contextlib import ExitStack
import hashlib
import importlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SOURCE = ROOT / 'genesis_model' / 'tools.py'
ARTIFACTS = ROOT / 'ci-artifacts'
PACKAGE_FILES = ['tests/test_model.py', 'tests/test_tokenizer.py', 'tests/test_tools.py',
                 'tests/test_agent.py', 'tests/test_data.py']
EXPECTED_PACKAGE_CASES = 24


def identity():
    raw = SOURCE.read_bytes()
    return {'git_blob_sha': hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest(),
            'sha256': hashlib.sha256(raw).hexdigest()}


def execution(requested):
    return {'system': platform.system(), 'release': platform.release(), 'machine': platform.machine(),
            'implementation': platform.python_implementation(), 'python_version': platform.python_version(),
            'requested_python': requested, 'optimization': sys.flags.optimize,
            'runner_os': os.environ.get('RUNNER_OS', ''), 'runner_arch': os.environ.get('RUNNER_ARCH', ''),
            'runner_label': os.environ.get('GENESIS_RUNNER_LABEL', ''),
            'commit': os.environ.get('GITHUB_SHA', ''), 'run_id': os.environ.get('GITHUB_RUN_ID', ''),
            'run_attempt': os.environ.get('GITHUB_RUN_ATTEMPT', '')}


def save(report):
    ARTIFACTS.mkdir(exist_ok=True)
    (ARTIFACTS/'ci-evidence.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    public={k:report[k] for k in ('kind','classification','execution','source','summary')}
    for key in ('dependencies','reason','errors','collected_count','prohibited_training_attempts'):
        if key in report:
            public[key]=report[key]
    print(json.dumps(public,indent=2))
    if os.environ.get('GITHUB_ACTIONS')=='true':
        annotation=json.dumps(public,separators=(',',':'))
        annotation=annotation.replace('%','%25').replace('\r','%0D').replace('\n','%0A')
        print('::notice title=Genesis CI evidence::'+annotation)
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary,'a',encoding='utf-8') as handle:
            handle.write('## Genesis '+report['kind']+' — '+report['classification']+'\n\n')
            handle.write('```json\n'+json.dumps({'execution':report['execution'],'source':report['source'],
                                               'summary':report['summary']},indent=2)+'\n```\n')
    return 0 if report['classification']=='PASS' else 1


def security_report(args):
    modes = []
    for name, outcome in [('normal',args.normal_outcome),('optimized',args.optimized_outcome)]:
        path=ARTIFACTS/('security-'+name+'.json')
        if path.is_file():
            data=json.loads(path.read_text(encoding='utf-8'))
            counts=data['summary']
            required_optimization=0 if name=='normal' else 1
            metadata_ok=(data['execution']['optimization']==required_optimization
                         and data['execution']['python_version'].startswith(args.python+'.')
                         and data['source_integrity']['status']=='PASS'
                         and data['source_integrity']['git_blob_sha']==identity()['git_blob_sha'])
            status='PASS' if counts=={'PASS':186,'FAIL':0,'BLOCKED':0,'NOT RUN':0} and metadata_ok and outcome=='success' else ('BLOCKED' if counts.get('BLOCKED',0) else 'FAIL')
            modes.append({'mode':name,'classification':status,'step_outcome':outcome,'summary':counts,
                          'runtime':data['execution'],'metadata_verified':metadata_ok,
                          'source_integrity':data['source_integrity']})
        else:
            blocked=args.setup_outcome!='success'
            modes.append({'mode':name,'classification':'BLOCKED' if blocked else 'FAIL',
                          'step_outcome':outcome,'summary':{'PASS':0,'FAIL':0,'BLOCKED':0,'NOT RUN':186} if blocked else None,
                          'reason':'Interpreter setup unavailable; tests not run' if blocked else 'Missing report; test counts unknown, inspect step logs'})
    classification='PASS' if all(m['classification']=='PASS' for m in modes) else ('FAIL' if any(m['classification']=='FAIL' for m in modes) else 'BLOCKED')
    return {'kind':'security','classification':classification,'execution':execution(args.python),
            'source':identity(),'summary':{'modes':modes},
            'limitations':['A BLOCKED or missing report never counts as platform success.',
                           'Filesystem permission faults in the suite are injected, not full OS permission certification.',
                           'Windows symlink privileges and reparse-point behavior must be interpreted from actual results.']}


def package_report(args):
    report={'kind':'package-cpu','classification':'BLOCKED','execution':execution(args.python),
            'source':identity(),'summary':{'PASS':0,'FAIL':0,'BLOCKED':0,'NOT RUN':EXPECTED_PACKAGE_CASES},
            'selected_files':PACKAGE_FILES,'excluded':['training tests','local neural training/resume tests','private-corpus held-out tests'],
            'dependencies':{},'reason':'Setup or dependency installation was unavailable'}
    if args.setup_outcome!='success' or args.dependencies_outcome!='success':
        return report
    try:
        import numpy
        import pytest
        import torch
    except Exception as exc:
        report['reason']='Dependency import failed: '+type(exc).__name__
        return report
    report['dependencies']={'torch':torch.__version__,'numpy':numpy.__version__,'pytest':pytest.__version__,
                            'cuda_runtime':torch.version.cuda,'default_tensor_device':str(torch.zeros(1).device)}
    compatible=(torch.__version__.split('+')[0]=='2.9.1' and numpy.__version__=='2.2.6'
                and pytest.__version__=='8.4.2' and torch.version.cuda is None
                and torch.zeros(1).device.type=='cpu'
                and platform.python_version().startswith(args.python+'.'))
    if not compatible:
        report['reason']='Installed versions/device do not match the reviewed CPU configuration'
        return report
    # Verify selected tests are unchanged-style ordinary functions; do not discover
    # training modules through a broad pytest invocation.
    static_count=sum(sum(isinstance(n,ast.FunctionDef) and n.name.startswith('test_')
                         for n in ast.parse((ROOT/name).read_text(encoding='utf-8')).body)
                     for name in PACKAGE_FILES)
    if static_count!=EXPECTED_PACKAGE_CASES:
        report['classification']='FAIL';report['reason']='Unexpected selected-test count'
        return report
    statuses={};collected=[];errors=[];blocked_training=[]
    class Evidence:
        def pytest_collection_finish(self,session):
            collected.extend(item.nodeid for item in session.items)
            for item in session.items:statuses[item.nodeid]='NOT RUN'
        def pytest_collectreport(self,report):
            if report.failed:errors.append('collection failed')
        def pytest_runtest_logreport(self,report):
            if report.failed:statuses[report.nodeid]='FAIL'
            elif report.skipped and statuses.get(report.nodeid)!='FAIL':statuses[report.nodeid]='BLOCKED'
            elif report.when=='call' and report.passed and statuses.get(report.nodeid) not in ('FAIL','BLOCKED'):
                statuses[report.nodeid]='PASS'
    def prohibit_training(*args,**kwargs):
        blocked_training.append(True)
        raise RuntimeError('Neural training and optimizer updates are prohibited in this CI job')
    torch.set_default_device('cpu')
    try:
        package=importlib.import_module('genesis_model')
        training=importlib.import_module('genesis_model.train')
        with ExitStack() as stack:
            stack.enter_context(patch.object(training,'train',prohibit_training))
            stack.enter_context(patch.object(package,'train',prohibit_training))
            seen=set()
            for cls in vars(torch.optim).values():
                if isinstance(cls,type) and issubclass(cls,torch.optim.Optimizer) and cls not in seen:
                    seen.add(cls)
                    stack.enter_context(patch.object(cls,'step',prohibit_training))
            code=int(pytest.main(['-q','-rA',*PACKAGE_FILES],plugins=[Evidence()]))
    except Exception as exc:
        code=3;errors.append('Test startup failed: '+type(exc).__name__)
    finally:
        import faulthandler
        faulthandler.cancel_dump_traceback_later()
    counts={s:sum(v==s for v in statuses.values()) for s in ('PASS','FAIL','BLOCKED','NOT RUN')}
    counts['NOT RUN']+=max(0,EXPECTED_PACKAGE_CASES-len(statuses))
    ok=(code==0 and len(collected)==EXPECTED_PACKAGE_CASES and counts=={'PASS':24,'FAIL':0,'BLOCKED':0,'NOT RUN':0} and not blocked_training)
    report.update(classification='PASS' if ok else ('BLOCKED' if counts['BLOCKED'] and not counts['FAIL'] else 'FAIL'),
                  summary=counts,pytest_exit_code=code,collected_count=len(collected),
                  cases=[{'test':k,'status':v} for k,v in statuses.items()],errors=errors,
                  prohibited_training_attempts=len(blocked_training),reason='' if ok else 'Inspect actual pytest outcomes; no substitution or skip-to-pass')
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kind',choices=('security','package'))
    parser.add_argument('--python',required=True)
    parser.add_argument('--setup-outcome',default='success')
    parser.add_argument('--dependencies-outcome',default='success')
    parser.add_argument('--normal-outcome',default='success')
    parser.add_argument('--optimized-outcome',default='success')
    args=parser.parse_args()
    return save(security_report(args) if args.kind=='security' else package_report(args))


if __name__=='__main__':
    raise SystemExit(main())
