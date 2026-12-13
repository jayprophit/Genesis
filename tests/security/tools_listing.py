"""Isolated listing tests; controlled permission/error injection is labeled explicitly."""
import sys
sys.dont_write_bytecode=True
import errno
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import time
import traceback
import urllib.request
from unittest.mock import patch
from security_support import SOURCE, EXPECTED_SHA, check_checkpoint, require, track_resolution

_ARTIFACTS=tempfile.TemporaryDirectory(prefix='genesis-tools-listing-')
ROOT=Path(_ARTIFACTS.name).resolve()
raw=(SOURCE).read_bytes()
check_checkpoint(raw)
spec=importlib.util.spec_from_file_location('phase3c_targeted_tools',SOURCE)
m=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=m
spec.loader.exec_module(m)
require('genesis_model' not in sys.modules, "tools_listing.py: safety invariant failed")
runroot=Path(tempfile.mkdtemp(prefix='targeted-',dir=ROOT))
workspace=runroot/'authorized';outside=runroot/'sibling_fixture'
workspace.mkdir();outside.mkdir()
(workspace/'Folder').mkdir();(workspace/'Folder'/'child.txt').write_text('Child fixture.')
(workspace/'Alpha.txt').write_text('Alpha harmless fixture.')
(workspace/'zeta.txt').write_text('Zeta harmless fixture.')
(outside/'outside.txt').write_text('Disposable sibling fixture.')
(workspace/'stat_error.txt').write_text('Disposable stat fault fixture.')
links=[('broken_internal',workspace/'missing.txt',False),('internal_file',workspace/'Alpha.txt',False),
       ('internal_dir',workspace/'Folder',True),('external_file',outside/'outside.txt',False),
       ('external_dir',outside,True),('broken_external',outside/'missing.txt',False),
       ('self_loop',workspace/'self_loop',False),('pair_a',workspace/'pair_b',False),
       ('pair_b',workspace/'pair_a',False),('resolve_error_link',workspace/'Alpha.txt',False)]
link_error=None
try:
    for name,target,dirflag in links:
        (workspace/name).symlink_to(target,target_is_directory=dirflag)
except (OSError,NotImplementedError) as exc:
    link_error=repr(exc)
registry=m.default_registry();context=m.ToolContext(workspace=workspace)
records=[];start=time.perf_counter()
class Blocked(Exception):pass

def test(name,fn,evidence='real disposable filesystem'):
    t=time.perf_counter()
    try:
        ok,detail=fn();status='PASS' if ok else 'FAIL'
    except Blocked as exc:
        status,detail='BLOCKED',str(exc)
    except Exception as exc:
        status,detail='FAIL',f'Unexpected {type(exc).__name__}: {exc}'
        traceback.print_exc()
    row={'test':name,'status':status,'detail':detail,'evidence':evidence,'elapsed_ms':round((time.perf_counter()-t)*1000,3)}
    records.append(row)
    print(f'{status}: {name} | {json.dumps(detail,ensure_ascii=False)} | {evidence}',flush=True)

def require_links():
    if link_error:raise Blocked('Symlink creation unavailable: '+link_error)

def listing():return registry.call('list_dir',{},context)
def entry_check(name,expected_type=None,absent=False):
    def run():
        require_links()
        result=listing()
        entries={entry['name']:entry for entry in result.output.get('entries',[])} if result.ok else {}
        observed=entries.get(name)
        ok=result.ok and ((observed is None) if absent else (observed is not None and observed['type']==expected_type))
        return ok,{'observed':observed,'error':result.error_code}
    return run

with patch.object(urllib.request,'urlopen',side_effect=AssertionError('No network allowed')) as network:
    for name,kind,absent in (
        ('broken_internal',None,True),('internal_file','file',False),('internal_dir','directory',False),
        ('external_file',None,True),('external_dir',None,True),('broken_external',None,True),
        ('self_loop',None,True),('pair_a',None,True),('pair_b',None,True),
        ('Alpha.txt','file',False),('Folder','directory',False),
    ):
        test('listing entry '+name,entry_check(name,kind,absent))

    def read_internal():
        require_links()
        result=registry.call('read_file',{'path':'internal_file'},context)
        return result.ok and result.output['content']=='Alpha harmless fixture.',result.to_dict()
    test('valid internal file link still readable',read_internal)

    def list_internal_directory():
        require_links()
        result=registry.call('list_dir',{'path':'internal_dir'},context)
        return result.ok and result.output['entries']==[{'name':'child.txt','type':'file','size':len('Child fixture.')}],result.to_dict()
    test('valid internal directory link still listable',list_internal_directory)

    def missing_target():
        result=registry.call('list_dir',{'path':'missing-directory'},context)
        return not result.ok and result.error_code=='not_a_directory',result.to_dict()
    test('missing requested directory returns structured refusal',missing_target)

    def loop_root():
        require_links()
        result=registry.call('list_dir',{'path':'self_loop'},context)
        return not result.ok and result.error_code in ('not_a_directory','path_unavailable'),result.to_dict()
    test('requested loop path safely refused',loop_root)

    def output_format():
        result=listing()
        if not result.ok:return False,result.to_dict()
        entries=result.output['entries']
        ok=set(result.output)=={'path','entries'} and result.output['path']=='.'
        ok=ok and all(set(e)=={'name','type','size'} and isinstance(e['name'],str) and e['type'] in ('file','directory') and ((e['type']=='file' and type(e['size']) is int and e['size']>=0) or (e['type']=='directory' and e['size'] is None)) for e in entries)
        ok=ok and entries==sorted(entries,key=lambda e:(e['type']=='file',e['name'].lower())) and len(entries)<=200
        return ok,result.to_dict()
    test('listing output keys/types/order/cap',output_format)

    original_resolve=m.ToolContext.resolve
    for exception_type in (PermissionError,RuntimeError):
        def child_resolution_error(exception_type=exception_type):
            require_links();seen=[]
            def resolving(ctx,relative):
                if relative=='resolve_error_link':
                    seen.append(relative)
                    raise exception_type('fixture-only resolution error')
                return original_resolve(ctx,relative)
            with patch.object(m.ToolContext,'resolve',resolving):
                result=listing()
            entries=result.output.get('entries',[]) if result.ok else []
            return result.ok and len(seen)==1 and not any(e['name']=='resolve_error_link' for e in entries),{'error':result.error_code,'fault_calls':len(seen),'entry_omitted':not any(e['name']=='resolve_error_link' for e in entries)}
        test('child resolution '+exception_type.__name__+' omitted',child_resolution_error,'controlled fault injection; not a real OS permission test')

    original_stat=Path.stat
    def inaccessible_stat():
        seen=[]
        def guarded(path,*args,**kwargs):
            if phase['depth']==0 and path==workspace/'stat_error.txt':
                seen.append(str(path))
                raise PermissionError(errno.EACCES,'disposable stat denial')
            return original_stat(path,*args,**kwargs)
        with track_resolution(m) as phase:
            with patch.object(Path,'stat',guarded):result=listing()
        entries=result.output.get('entries',[]) if result.ok else []
        return result.ok and len(seen)==1 and not any(e['name']=='stat_error.txt' for e in entries),{'fault_calls':len(seen),'entry_omitted':not any(e['name']=='stat_error.txt' for e in entries),'error':result.error_code}
    test('inaccessible target stat safely omitted',inaccessible_stat,'controlled PermissionError injection')

    def no_outside_stat():
        require_links();outside_calls=[]
        def guarded(path,*args,**kwargs):
            if phase['depth']==0 and (path==outside or outside in path.parents):
                outside_calls.append(str(path))
                raise AssertionError('Outside target stat must not be requested')
            return original_stat(path,*args,**kwargs)
        with track_resolution(m) as phase:
            with patch.object(Path,'stat',guarded):result=listing()
        return result.ok and not outside_calls,{'listing_ok':result.ok,'outside_target_stat_calls':len(outside_calls)}
    test('confinement checked before explicit outside target stat',no_outside_stat,'disposable links plus stat instrumentation; not a claim about resolve internals')

    for exception_type in (PermissionError,RuntimeError):
        def root_resolution_error(exception_type=exception_type):
            def resolving(ctx,relative):
                if relative=='.':raise exception_type('sensitive-path-placeholder')
                return original_resolve(ctx,relative)
            with patch.object(m.ToolContext,'resolve',resolving):result=listing()
            return not result.ok and result.error_code=='path_unavailable' and 'sensitive-path-placeholder' not in result.error,result.to_dict()
        test('requested directory resolution '+exception_type.__name__,root_resolution_error,'controlled fault injection')

    original_iterdir=Path.iterdir
    def denied_enumeration():
        def enumerate_path(path):
            if path==workspace:raise PermissionError(errno.EACCES,'sensitive-path-placeholder')
            return original_iterdir(path)
        with patch.object(Path,'iterdir',enumerate_path):result=listing()
        return not result.ok and result.error_code=='path_unavailable' and 'sensitive-path-placeholder' not in result.error,result.to_dict()
    test('requested directory enumeration denial',denied_enumeration,'controlled PermissionError injection')

    def external_root():
        result=registry.call('list_dir',{'path':'../sibling_fixture'},context)
        return not result.ok and result.error_code=='path_outside_workspace',result.to_dict()
    test('outside requested directory remains denied',external_root)
    require(network.call_count==0, "tools_listing.py: safety invariant failed")

require((SOURCE).read_bytes()==raw, "tools_listing.py: safety invariant failed")
summary={s:sum(r['status']==s for r in records) for s in ('PASS','FAIL','BLOCKED','NOT RUN')}
report={'tests':records,'summary':summary,'elapsed_ms':round((time.perf_counter()-start)*1000,3),'network_requests':0,'fixture_root':str(runroot),'real_os_permission_denial_tested':False}
(ROOT/'targeted_results.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
print('TARGETED SUMMARY:',json.dumps(summary),'ELAPSED ms:',report['elapsed_ms'])
print('Real symlink loops/broken links tested; permission failures injected deterministically. No permissions changed.')
print('External requests=0; source unchanged; unexpected exceptions are shown above if any.')
