"""42 bounded filesystem/policy regressions; real fixtures and labeled fault injection."""
import sys
sys.dont_write_bytecode = True
import ast
import errno
import fnmatch
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import time
from unittest.mock import patch
import security_support as support
from security_support import SOURCE, check_checkpoint, require, track_resolution

raw = SOURCE.read_bytes()
check_checkpoint(raw)
compile(raw, str(SOURCE), 'exec')
spec = importlib.util.spec_from_file_location('genesis_search_security', SOURCE)
m = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = m
spec.loader.exec_module(m)
require('genesis_model' not in sys.modules, 'Parent package was imported')
_ARTIFACTS = tempfile.TemporaryDirectory(prefix='genesis-search-security-')
ROOT = Path(_ARTIFACTS.name).resolve()
workspace = ROOT / 'authorized'
outside = ROOT / 'sibling_fixture'
workspace.mkdir(); outside.mkdir()
for path, content in [('alpha.txt','alpha'),('nested/inner.txt','inner'),('nested/deeper/deep.md','deep'),('Case.LOG','log'),('vanish.txt','fixture'),('inaccessible.txt','fixture'),('unresolvable.txt','fixture'),('denied_dir/hidden.txt','fixture')]:
    p = workspace / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding='utf-8')
(outside / 'outside-only.txt').write_text('Disposable sibling fixture.', encoding='utf-8')
links = [('outside_file.txt', outside/'outside-only.txt', False), ('outside_dir', outside, True),
         ('broken.txt', workspace/'absent.txt', False), ('loop.txt', workspace/'loop.txt', False),
         ('pair_a', workspace/'pair_b', False), ('pair_b', workspace/'pair_a', False),
         ('inside_file.txt', workspace/'alpha.txt', False), ('inside_dir', workspace/'nested', True)]
link_error = None
try:
    for name, target, is_dir in links:
        (workspace/name).symlink_to(target, target_is_directory=is_dir)
except (OSError, NotImplementedError) as exc:
    link_error = type(exc).__name__
registry = m.default_registry()
context = m.ToolContext(workspace=workspace)
records = []
started = time.perf_counter()

class Blocked(Exception):
    pass

def require_links():
    if link_error:
        raise Blocked('Symlink fixture creation unsupported: ' + link_error)

def test(name, fn, evidence='disposable filesystem or bounded in-memory probe'):
    t = time.perf_counter()
    try:
        ok, detail = fn()
        status = 'PASS' if ok else 'FAIL'
    except Blocked as exc:
        status, detail = 'BLOCKED', str(exc)
    except Exception as exc:
        status, detail = 'FAIL', {'exception': type(exc).__name__, 'message': str(exc)}
    records.append({'test':name,'status':status,'detail':detail,'evidence':evidence,'elapsed_ms':round((time.perf_counter()-t)*1000,3)})

def search(pattern='*', path='.'):
    return registry.call('search_files', {'pattern':pattern,'path':path}, context)

def absent(names):
    require_links()
    r = search()
    matches = r.output.get('matches',[]) if r.ok else []
    return r.ok and not any(name in matches or any(Path(p).parts and Path(p).parts[0]==name for p in matches) for name in names), r.to_dict()

# 01-05: no outside, broken or looped entry returned.
test('outside file link omitted', lambda: absent(['outside_file.txt']))
test('outside directory target never returned', lambda: absent(['outside_dir']))
test('broken file link omitted', lambda: absent(['broken.txt']))
test('self-loop link omitted', lambda: absent(['loop.txt']))
test('two-link cycle omitted', lambda: absent(['pair_a','pair_b']))

def internal_file():
    require_links();r=search('inside_file.txt')
    return r.ok and r.output['matches']==['inside_file.txt'],r.to_dict()
test('valid internal file link retained', internal_file)  # 06

def internal_root():
    require_links();r=search('*.txt','inside_dir')
    return r.ok and r.output['matches']==[str(Path('nested/inner.txt'))],r.to_dict()
test('valid internal directory alias as explicit root',internal_root)  # 07

def no_alias_descent():
    require_links();r=search('inner.txt')
    return r.ok and r.output['matches']==[str(Path('nested/inner.txt'))],r.to_dict()
test('directory aliases not recursively followed',no_alias_descent)  # 08

def nested():
    r=search('*.md');return r.ok and str(Path('nested/deeper/deep.md')) in r.output['matches'],r.to_dict()
test('ordinary nested directories searched',nested)  # 09

def patterns():
    r=search('*.LOG')
    expected=[p for p in ['Case.LOG'] if fnmatch.fnmatch(p,'*.LOG')]
    return r.ok and r.output['matches']==expected,r.to_dict()
test('basename pattern semantics preserved',patterns)  # 10

def format_result():
    r=search('*.txt');values=r.output.get('matches',[]) if r.ok else []
    ok=r.ok and set(r.output)=={'matches'} and all(isinstance(p,str) and not Path(p).is_absolute() and '..' not in Path(p).parts and fnmatch.fnmatch(Path(p).name,'*.txt') for p in values)
    return ok,r.to_dict()
test('search matches-only relative-path format',format_result)  # 11

def error_result(r, code):
    return not r.ok and r.error_code==code,r.to_dict()
test('missing search root refused',lambda:error_result(search('*','missing-directory'),'not_a_directory'))  # 12
test('parent traversal root refused',lambda:error_result(search('*','../sibling_fixture'),'path_outside_workspace'))  # 13

def external_root():
    require_links();return error_result(search('*','outside_dir'),'path_outside_workspace')
test('outside directory alias root refused',external_root)  # 14

def loop_root():
    require_links();r=search('*','loop.txt')
    return not r.ok and r.error_code in ('not_a_directory','path_unavailable'),r.to_dict()
test('loop root safely refused',loop_root)  # 15
original_stat = Path.stat
original_resolve = m.ToolContext.resolve
original_iterdir = Path.iterdir

def stat_fault(target, error):
    calls=[]
    def stat_path(path,*args,**kwargs):
        if phase['depth']==0 and path==workspace/target:
            calls.append(True);raise error(errno.EACCES,'controlled disposable fixture error')
        return original_stat(path,*args,**kwargs)
    with track_resolution(m) as phase:
        with patch.object(Path,'stat',stat_path):r=search('*.txt')
    return r.ok and bool(calls) and target not in r.output['matches'],{'fault_calls':len(calls),'result':r.to_dict()}
test('disappearing entry safely omitted',lambda:stat_fault('vanish.txt',FileNotFoundError),'controlled FileNotFoundError injection')  # 16
test('inaccessible entry safely omitted',lambda:stat_fault('inaccessible.txt',PermissionError),'controlled PermissionError injection')  # 17

def resolve_fault():
    calls=[]
    def resolving(ctx,path):
        if path=='unresolvable.txt':calls.append(True);raise RuntimeError('controlled resolution error')
        return original_resolve(ctx,path)
    with patch.object(m.ToolContext,'resolve',resolving):r=search('*.txt')
    return r.ok and bool(calls) and 'unresolvable.txt' not in r.output['matches'],{'fault_calls':len(calls),'result':r.to_dict()}
test('unresolvable entry omitted',resolve_fault,'controlled RuntimeError injection')  # 18

def enum_fault(target, root=False):
    calls=[]
    def enumerate_path(path):
        if path==workspace/target:
            calls.append(True);raise PermissionError(errno.EACCES,'controlled enumeration denial')
        return original_iterdir(path)
    with patch.object(Path,'iterdir',enumerate_path):r=search('*.txt')
    if root:ok=not r.ok and r.error_code=='path_unavailable'
    else:ok=r.ok and str(Path('denied_dir/hidden.txt')) not in r.output['matches'] and 'alpha.txt' in r.output['matches']
    return bool(calls) and ok,{'fault_calls':len(calls),'result':r.to_dict()}
test('inaccessible nested directory skipped',lambda:enum_fault('denied_dir'),'controlled PermissionError injection')  # 19
test('inaccessible root enumeration refused',lambda:enum_fault('.',True),'controlled PermissionError injection')  # 20

def root_resolution_fault():
    def resolving(ctx,path):
        if path=='.':raise PermissionError('sensitive-path-placeholder')
        return original_resolve(ctx,path)
    with patch.object(m.ToolContext,'resolve',resolving):r=search()
    ok,detail=error_result(r,'path_unavailable')
    return ok and 'sensitive-path-placeholder' not in r.error,detail
test('inaccessible root resolution safely reported',root_resolution_fault,'controlled PermissionError injection')  # 21

def no_outside_metadata():
    require_links();calls=[]
    def stat_path(path,*args,**kwargs):
        if phase['depth']==0 and (path==outside or outside in path.parents):
            calls.append(str(path));raise AssertionError('Outside explicit stat forbidden')
        return original_stat(path,*args,**kwargs)
    with track_resolution(m) as phase:
        with patch.object(Path,'stat',stat_path):r=search()
    return r.ok and not calls,{'outside_explicit_stat_calls':len(calls),'result':r.to_dict()}
test('confinement before explicit target metadata',no_outside_metadata,'Path.stat instrumentation; resolve internals are not sandboxed')  # 22

def no_outside_enumeration():
    require_links();calls=[]
    def enumerate_path(path):
        if path==outside or outside in path.parents or path==workspace/'outside_dir':
            calls.append(str(path));raise AssertionError('Outside directory enumeration forbidden')
        return original_iterdir(path)
    with patch.object(Path,'iterdir',enumerate_path):r=search()
    return r.ok and not calls,{'outside_directory_enumerations':len(calls),'result':r.to_dict()}
test('external directory targets never enumerated',no_outside_enumeration)  # 23

def actual_listing_limit():
    root=workspace/'listing-cap';root.mkdir()
    for i in range(205):(root/f'entry{i:03d}.dat').write_bytes(b'')
    r=registry.call('list_dir',{'path':'listing-cap'},context)
    entries=r.output.get('entries',[]) if r.ok else []
    return r.ok and len(entries)==200 and [e['name'] for e in entries]==[f'entry{i:03d}.dat' for i in range(200)],{'created':205,'returned':len(entries),'error':r.error_code}
test('actual 205-to-200 directory-list truncation',actual_listing_limit)  # 24

def actual_search_limit():
    root=workspace/'search-cap';root.mkdir()
    for i in range(55):(root/f'item{i:03d}.cap').write_bytes(b'')
    r=search('*.cap','search-cap');values=r.output.get('matches',[]) if r.ok else []
    return r.ok and len(values)==50 and len(set(values))==50,{'created':55,'returned':len(values),'error':r.error_code}
test('existing default search result cap of 50',actual_search_limit)  # 25

def approval_case(risk,flag,decision=None):
    handlers=[];approvals=[]
    def handler(args,ctx):handlers.append(True);return 'fixture'
    def approve(call,tool):approvals.append(True);return decision
    reg=m.ToolRegistry([m.ToolSpec('probe','Independent approval arm',{'type':'object','properties':{},'additionalProperties':False},handler,risk=risk,requires_approval=flag)])
    ctx=m.ToolContext(workspace=workspace,approver=None if decision is None else approve)
    r=reg.call('probe',{},ctx)
    needs=risk=='high' or flag
    allow=not needs or decision is True
    ok=(r.ok and len(handlers)==1) if allow else (not r.ok and r.error_code=='approval_required' and not handlers)
    expected_approvals=1 if needs and decision is not None else 0
    return ok and len(approvals)==expected_approvals,{'risk':risk,'requires_approval':flag,'decision':decision,'handler_calls':len(handlers),'approval_calls':len(approvals),'error':r.error_code}
test('high risk alone denies without approval',lambda:approval_case('high',False))  # 26
test('requires_approval alone denies without approval',lambda:approval_case('low',True))  # 27
test('high risk alone accepts explicit approval',lambda:approval_case('high',False,True))  # 28
test('requires_approval alone accepts explicit approval',lambda:approval_case('low',True,True))  # 29
test('medium risk without flag preserves current policy',lambda:approval_case('medium',False))  # 30
test('high risk alone respects refusal',lambda:approval_case('high',False,False))  # 31

def calculate():
    r=registry.call('calculator',{'expression':'17 * 24'},context)
    return r.ok and r.output=={'value':408},r.to_dict()
test('calculator arithmetic preserved',calculate)  # 32

def injection():
    with patch.object(os,'system',create=True,side_effect=AssertionError('Shell prohibited')) as shell:
        r=registry.call('calculator',{'expression':"__import__('os').system('echo x')"},context)
    return not r.ok and r.error_code=='unsafe_expression' and shell.call_count==0,{'shell_calls':shell.call_count,'result':r.to_dict()}
test('calculator import injection refused without execution',injection)  # 33
test('unknown tool refused',lambda:error_result(registry.call('missing',{},context),'unknown_tool'))  # 34

def disabled():
    tool=registry.get('calculator');tool.enabled=False
    try:return error_result(registry.call('calculator',{'expression':'1+1'},context),'tool_disabled')
    finally:tool.enabled=True
test('disabled tool refused',disabled)  # 35
test('malformed native proposal not executable',lambda:(m.parse_tool_calls('<|tool_call|>{bad}<|/tool_call|>')==[], 'no parsed calls'))  # 36
test('malformed fenced proposal not executable',lambda:(m.parse_tool_calls('```json\n{bad}\n```')==[], 'no parsed calls'))  # 37

def require_active():
    caught=False
    try:require(False,'intentional safety-invariant sentinel')
    except AssertionError:caught=True
    return caught,{'require_false_raised':caught,'python_optimization':sys.flags.optimize}
test('critical require remains active under optimization',require_active)  # 38

def wrong_checkpoint():
    caught=False
    with patch.object(support,'ENFORCE_CHECKPOINT',True):
        try:check_checkpoint(b'intentionally incorrect source bytes; not executed')
        except AssertionError:caught=True
    return caught,{'incorrect_source_refused':caught}
test('central checkpoint rejects wrong bytes',wrong_checkpoint)  # 39
test('tested source bytes unchanged',lambda:(SOURCE.read_bytes()==raw,'source under test unchanged'))  # 40

def no_critical_asserts():
    names=['security_support.py','run_tools_security.py','tools_regression.py','tools_focused.py','tools_listing.py','tools_search.py']
    bad=[]
    for name in names:
        if any(isinstance(n,ast.Assert) for n in ast.walk(ast.parse((Path(__file__).parent/name).read_text(encoding='utf-8')))):bad.append(name)
    return not bad,{'files_with_optimizable_assert':bad}
test('critical scripts contain no Python assert statements',no_critical_asserts)  # 41

def render_error():
    result=registry.call('missing',{},context)
    rendered=m.render_tool_result(result)
    payload=json.loads(rendered[len('<|tool_result|>'):-len('<|/tool_result|>')])
    return payload==result.to_dict() and payload['error_code']=='unknown_tool',{'error_code':payload['error_code']}
test('structured refusal renders using unchanged protocol',render_error)  # 42
require(len(records)==42,'Unexpected added-case count')
summary={s:sum(r['status']==s for r in records) for s in ('PASS','FAIL','BLOCKED','NOT RUN')}
report={'tests':records,'summary':summary,'elapsed_ms':round((time.perf_counter()-started)*1000,3),'permission_evidence':'controlled fault injection, not OS enforcement'}
print('SEARCH/POLICY SUMMARY:',json.dumps(summary),'optimization=',sys.flags.optimize)
