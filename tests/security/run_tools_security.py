"""Standalone native-tool checks: 144 preserved cases plus 42 Phase 3F cases.

Default --mode all verifies a reviewed source checkpoint AND behavior.
--mode integrity verifies only the checkpoint. --mode behavior explicitly skips
checkpoint attestation but still checks source immutability. No pin is updated.
"""
import sys
sys.dont_write_bytecode = True
import argparse
import contextlib
import io
import json
from pathlib import Path
import platform
import runpy
import socket
import urllib.request
from unittest.mock import patch
import security_support as support
from security_support import SOURCE, REPOSITORY, require

SUITES = [('tools_regression.py',39),('tools_focused.py',81),('tools_listing.py',24),('tools_search.py',42)]


def sanitize(value, roots):
    if isinstance(value,str):
        for root,label in sorted(roots,key=lambda pair:len(pair[0]),reverse=True):
            for spelling in (root.replace('\\','\\\\'),root,root.replace('\\','/')):
                value=value.replace(spelling,label)
        return value
    if isinstance(value,dict):
        return {str(k):sanitize(v,roots) for k,v in value.items()}
    if isinstance(value,(list,tuple)):
        return [sanitize(v,roots) for v in value]
    return value


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=('all','integrity','behavior'),default='all')
    parser.add_argument('--report',type=Path,help='Explicit output destination for a sanitized report')
    args=parser.parse_args()
    support.ENFORCE_CHECKPOINT=args.mode!='behavior'
    before=SOURCE.read_bytes()
    identity=support.check_checkpoint(before)
    integrity={'status':'PASS' if support.ENFORCE_CHECKPOINT else 'NOT RUN',
               'expected_git_blob_sha':support.EXPECTED_SHA,**identity}
    execution={'python_version':sys.version.split()[0],'implementation':platform.python_implementation(),
               'system':platform.system(),'machine':platform.machine(),'sys_platform':sys.platform,
               'optimization':sys.flags.optimize}
    checks=[];suites=[];network_attempts=[]
    def forbidden(*args,**kwargs):
        network_attempts.append(True)
        raise AssertionError('External network access prohibited by security test runner')
    if args.mode!='integrity':
        for filename,expected_count in SUITES:
            captured=io.StringIO()
            with contextlib.redirect_stdout(captured),contextlib.redirect_stderr(captured):
                with patch.object(urllib.request,'urlopen',forbidden),patch.object(socket.socket,'connect',forbidden),patch.object(socket.socket,'connect_ex',forbidden):
                    state=runpy.run_path(str(Path(__file__).parent/filename),run_name='__main__')
            if filename=='tools_focused.py':
                data=state['report']['candidate'];records=data['tests'];summary=data['summary']
                extra={'rejection_probes':data['rejection_probes'],'invalid_handler_violations':len(data['invalid_handler_violations'])}
            else:
                records=state['records'];summary=state['summary'];extra={}
                if filename=='tools_regression.py':extra['preservation']=state['groups']['Preserve']
            require(len(records)==expected_count,'Unexpected case count in '+filename)
            roots=[(str(state['ROOT']),'<fixture>'),(str(REPOSITORY),'<repository>')]
            safe_records=sanitize(records,roots)
            suites.append({'file':filename,'checks':expected_count,'summary':summary,**extra})
            checks.extend({'suite':filename,**record} for record in safe_records)
            print(filename+': '+json.dumps(summary,sort_keys=True))
            for record in safe_records:
                if record['status']!='PASS':
                    print(record['status']+': '+record['test']+' | '+json.dumps(record['detail'],ensure_ascii=False))
            state.clear()
            if summary['FAIL'] or summary['BLOCKED']:
                break  # Report an unexpected problem; do not proceed or weaken tests.
    require(SOURCE.read_bytes()==before,'Source changed during testing')
    require(not network_attempts,'A prohibited network call was attempted')
    totals={s:sum(c['status']==s for c in checks) for s in ('PASS','FAIL','BLOCKED','NOT RUN')}
    if args.mode!='integrity':
        unrun=sum(count for filename,count in SUITES)-len(checks)
        totals['NOT RUN']+=unrun
    report={'execution':execution,'mode':args.mode,'source_integrity':integrity,'suites':suites,
            'summary':totals,'checks':checks,'guarded_network_attempts':len(network_attempts),
            'limitations':[
                'Results apply only to the recorded runtime, not all operating systems.',
                'Permission/resolution faults were injected; real OS permission enforcement was not tested.',
                'No live HTTP/SSRF, resource-exhaustion attacks or filesystem race exploitation.',
                'Network guards cover the exercised urllib and socket paths, not an OS-level network sandbox.',
                'This is not the full model test suite or a security certification.'
            ]}
    if args.report:args.report.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print('EXECUTION: '+json.dumps(execution,sort_keys=True))
    print('INTEGRITY: '+integrity['status']+' '+identity['git_blob_sha'])
    print('TOTAL: '+json.dumps(totals,sort_keys=True))
    if args.mode=='integrity':return 0
    return 0 if totals=={'PASS':186,'FAIL':0,'BLOCKED':0,'NOT RUN':0} else 1


if __name__=='__main__':
    raise SystemExit(main())
