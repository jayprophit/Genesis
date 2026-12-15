"""Native tool focused security checks: 81 original expectations."""
import sys
sys.dont_write_bytecode = True
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import time
import traceback
import urllib.request
from unittest.mock import patch
from security_support import SOURCE, EXPECTED_SHA, check_checkpoint, require

_ARTIFACTS = tempfile.TemporaryDirectory(prefix='genesis-tools-focused-')
ROOT = Path(_ARTIFACTS.name).resolve()
modules = {}
source_bytes = {}
for label, file, expected in (
    ('candidate', str(SOURCE), EXPECTED_SHA),
):
    path = ROOT / file
    raw = path.read_bytes()
    check_checkpoint(raw)
    source_bytes[file] = raw
    compile(raw, str(path), 'exec')
    spec = importlib.util.spec_from_file_location('genesis_tools_security_focused', path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    modules[label] = mod
require('genesis_model' not in sys.modules, "tools_focused.py: safety invariant failed")
cases = []

def schema_for(spec):
    return {'type':'object','properties':{'value':spec},'required':['value'],'additionalProperties':False}

def probe(group, name, spec, value, error=None, wrapped=True):
    schema = schema_for(spec) if wrapped else spec
    args = {'value':value} if wrapped else value
    def run(m, state):
        handled=[]
        def handler(values, context):
            handled.append(True)
            return {'accepted':True}
        reg=m.ToolRegistry([m.ToolSpec('probe','Disposable validation probe',schema,handler)])
        result=reg.call('probe',args,state['context'])
        if error:
            ok=not result.ok and result.error_code==error and len(handled)==0
            state['rejection_probes']+=1
            if handled:
                state['rejected_handler_violations'].append(name)
        else:
            ok=result.ok and len(handled)==1
        return ok, {'expected_error':error,'actual_ok':result.ok,'actual_error':result.error_code,'handler_calls':len(handled)}
    cases.append((group,name,run))

leaf={'type':'object','properties':{'count':{'type':'integer','minimum':1,'maximum':3}},'required':['count'],'additionalProperties':False}
recursive={'type':'array','items':{'type':'object','properties':{'rows':{'type':'array','items':leaf}},'required':['rows'],'additionalProperties':False}}
probe('Recursive','valid recursive objects/arrays',recursive,[{'rows':[{'count':1},{'count':3}]}])
probe('Recursive','nested array missing count',recursive,[{'rows':[{}]}],'invalid_arguments')
probe('Recursive','nested missing rows',recursive,[{}],'invalid_arguments')
probe('Recursive','nested wrong array item type',recursive,[{'rows':[7]}],'invalid_arguments')
probe('Recursive','nested extra property',recursive,[{'rows':[{'count':1,'extra':True}]}],'invalid_arguments')
probe('Recursive','nested count is bool',recursive,[{'rows':[{'count':True}]}],'invalid_arguments')
probe('Recursive','nested bound violation',recursive,[{'rows':[{'count':4}]}],'invalid_arguments')
probe('Recursive','empty nested arrays accepted',recursive,[{'rows':[]}])
for kind,value,error in (
    ('boolean',True,None),('boolean',False,None),('boolean',1,'invalid_arguments'),
    ('integer',1,None),('integer',1.0,None),('integer',-2,None),('integer',-0.0,None),
    ('integer',1.25,'invalid_arguments'),('integer',True,'invalid_arguments'),('integer',False,'invalid_arguments'),
    ('number',1,None),('number',1.25,None),('number',True,'invalid_arguments'),('number',False,'invalid_arguments'),
    ('number','1','invalid_arguments'),('number',None,'invalid_arguments'),
):
    probe('Types',f'{kind} versus {value!r}',{'type':kind},value,error)
for name,spec,value,error in (
    ('inclusive lower boundary',{'minimum':1,'maximum':3},1,None),
    ('inclusive upper float boundary',{'minimum':1,'maximum':3},3.0,None),
    ('below inclusive lower',{'minimum':1,'maximum':3},0.999,'invalid_arguments'),
    ('above inclusive upper',{'minimum':1,'maximum':3},3.001,'invalid_arguments'),
    ('exclusive lower equality',{'exclusiveMinimum':1,'exclusiveMaximum':3},1,'invalid_arguments'),
    ('exclusive upper equality',{'exclusiveMinimum':1,'exclusiveMaximum':3},3,'invalid_arguments'),
    ('exclusive interior',{'exclusiveMinimum':1,'exclusiveMaximum':3},2,None),
    ('exclusive outside lower',{'exclusiveMinimum':1},0,'invalid_arguments'),
    ('exclusive outside upper',{'exclusiveMaximum':3},4,'invalid_arguments'),
    ('zero minimum retained',{'minimum':0},-1,'invalid_arguments'),
    ('zero maximum retained',{'maximum':0},1,'invalid_arguments'),
):
    probe('Bounds',name,dict(type='number',**spec),value,error)
for name,spec,value,error in (
    ('numeric enum accepts integral float',{'type':'number','enum':[1]},1.0,None),
    ('numeric enum excludes boolean value',{'type':'number','enum':[1]},True,'invalid_arguments'),
    ('boolean enum excludes numeric choice',{'type':'boolean','enum':[1]},True,'invalid_arguments'),
    ('numeric enum excludes boolean choice',{'type':'number','enum':[True]},1,'invalid_arguments'),
    ('boolean enum valid',{'type':'boolean','enum':[True]},True,None),
    ('string enum excludes number',{'type':'number','enum':['1']},1,'invalid_arguments'),
    ('nested enum distinguishes bool/number',{'type':'object','enum':[{'flag':True}],'properties':{'flag':{'type':'number'}},'required':['flag'],'additionalProperties':False},{'flag':1},'invalid_arguments'),
    ('array enum distinguishes bool/number',{'type':'array','enum':[[True]],'items':{'type':'number'}},[1],'invalid_arguments'),
    ('object enum valid',{'type':'object','enum':[{'n':1}],'properties':{'n':{'type':'number'}},'required':['n'],'additionalProperties':False},{'n':1.0},None),
):
    probe('Enum',name,spec,value,error)
for keyword,val in [('pattern','^x$'),('maxLength',2),('format','uri'),('anyOf',[{'type':'string'}])]:
    probe('Unsupported','reject keyword '+keyword,dict(type='string',**{keyword:val}),'x','unsupported_schema')
probe('Unsupported','reject union type list',{'type':['integer','string']},1,'unsupported_schema')
probe('Unsupported','reject missing explicit type',{},1,'unsupported_schema')
probe('Unsupported','reject legacy boolean exclusive bound',{'type':'number','exclusiveMinimum':True},2,'unsupported_schema')
probe('Unsupported','reject schema-valued additionalProperties',{'type':'object','additionalProperties':{'type':'integer'}},{},'unsupported_schema')
probe('Unsupported','reject unknown keyword on ABSENT optional property',{'type':'object','properties':{'optional':{'type':'string','pattern':'^x$'}},'additionalProperties':False},{},'unsupported_schema',wrapped=False)
probe('Unsupported','reject array unsupported minItems',{'type':'array','minItems':1},[],'unsupported_schema')
for value in (float('nan'),float('inf'),float('-inf')):
    probe('Nonfinite',f'reject numeric {value!r}',{'type':'number'},value,'invalid_arguments')
probe('Nonfinite','reject nonfinite in untyped array',{'type':'array'},[float('nan')],'invalid_arguments')
probe('Nonfinite','reject nonfinite in permitted extra property',{'type':'object','additionalProperties':True},{'n':float('inf')},'invalid_arguments')
probe('Nonfinite','reject nonfinite schema bound',{'type':'number','maximum':float('inf')},1,'unsupported_schema')
probe('Nonfinite','reject nonfinite enum',{'type':'number','enum':[float('nan')]},1,'unsupported_schema')
probe('Nonfinite','reject tuple masquerading as JSON array',{'type':'array'},(1,2),'invalid_arguments')
probe('Nonfinite','reject non-string object key',{'type':'object'},{1:'x'},'invalid_arguments')

def nested_schema(n):
    node={'type':'integer'}
    for _ in range(n): node={'type':'array','items':node}
    return node
probe('Nesting','schema exactly at depth 32',nested_schema(31),[])
probe('Nesting','schema exceeds depth 32',nested_schema(32),[],'unsupported_schema')

def nested_value(n):
    value=1
    for _ in range(n): value=[value]
    return value
probe('Nesting','data exactly at depth 32',{'type':'array'},nested_value(31))
probe('Nesting','data exceeds depth 32',{'type':'array'},nested_value(32),'invalid_arguments')
cyclic_schema={'type':'object','properties':{}}
cyclic_schema['properties']['self']=cyclic_schema
probe('Nesting','cyclic schema fails bounded preflight',cyclic_schema,{},'unsupported_schema')
cyclic_value=[]
cyclic_value.append(cyclic_value)
probe('Nesting','cyclic input fails bounded traversal',{'type':'array'},cyclic_value,'invalid_arguments')

# Symlink policy declared in advance: a missing target must not be reported as
# an ordinary file or directory. Omitting it, or explicitly labeling it
# symlink/unavailable with no size, is acceptable. No assertions are relaxed.
def require_links(state):
    if state['link_error']:
        raise NotImplementedError('Symlink fixture unavailable: '+state['link_error'])

def link_read(link, expected_error=None, expected_content=None):
    def run(m,state):
        require_links(state)
        r=state['registry'].call('read_file',{'path':link},state['context'])
        ok=(not r.ok and r.error_code==expected_error) if expected_error else (r.ok and r.output['content']==expected_content)
        return ok,r.to_dict()
    return run
cases.append(('Symlinks','internal file link read',link_read('internal_file',expected_content='Local harmless data.')))
cases.append(('Symlinks','external file link read denied',link_read('external_file','path_outside_workspace')))
cases.append(('Symlinks','internal broken link read refused',link_read('broken_internal','not_a_file')))
cases.append(('Symlinks','external broken link read refused',link_read('broken_external','path_outside_workspace')))

def links_listing(m,state):
    require_links(state)
    r=state['registry'].call('list_dir',{},state['context'])
    entries={e['name']:e for e in r.output.get('entries',[])} if r.ok else {}
    forbidden={'external_file','external_dir','broken_external'}
    return r.ok and not (forbidden & entries.keys()) and entries.get('internal_file',{}).get('type')=='file' and entries.get('internal_dir',{}).get('type')=='directory',{'ok':r.ok,'external_entries':sorted(forbidden & entries.keys()),'error':r.error_code}
cases.append(('Symlinks','listing confines external links and preserves internal links',links_listing))

def broken_label(m,state):
    require_links(state)
    r=state['registry'].call('list_dir',{},state['context'])
    found=[e for e in r.output.get('entries',[]) if e['name']=='broken_internal'] if r.ok else []
    ok=r.ok and (not found or (found[0].get('type') in ('symlink','unavailable') and found[0].get('size') is None))
    return ok,{'expected':'omit missing target or label symlink/unavailable without target size','observed':found,'error':r.error_code}
cases.append(('Symlinks','broken link not mislabeled ordinary directory',broken_label))

def through_internal_dir(m,state):
    require_links(state)
    r=state['registry'].call('list_dir',{'path':'internal_dir'},state['context'])
    return r.ok and any(e['name']=='child.txt' for e in r.output['entries']),r.to_dict()
cases.append(('Symlinks','list through confined internal directory link',through_internal_dir))

# Approval order and actual approved filesystem effects remain observable.
def approval_probe(allow,invalid=False):
    def run(m,state):
        handlers=[]; approvals=[]
        def handler(args,ctx): handlers.append(True); return {'accepted':True}
        def approver(call,tool): approvals.append(call.arguments.copy()); return allow
        schema=schema_for({'type':'number'})
        reg=m.ToolRegistry([m.ToolSpec('approval_probe','Disposable high-risk probe',schema,handler,risk='high',requires_approval=True)])
        ctx=m.ToolContext(workspace=state['workspace'],approver=approver)
        r=reg.call('approval_probe',{'value':True if invalid else 2},ctx)
        code='invalid_arguments' if invalid else (None if allow else 'approval_required')
        ok=(r.ok and len(handlers)==1 and len(approvals)==1) if code is None else (not r.ok and r.error_code==code and not handlers and len(approvals)==(0 if invalid else 1))
        return ok,{'error':r.error_code,'handler_calls':len(handlers),'approval_calls':len(approvals)}
    return run
cases.append(('Approval','refusing approver prevents handler',approval_probe(False)))
cases.append(('Approval','granting approver permits valid handler',approval_probe(True)))
cases.append(('Approval','invalid args rejected BEFORE approval',approval_probe(True,invalid=True)))

def approved_io(m,state):
    events=[]
    def permit(call,tool): events.append(call.name); return True
    approved=m.ToolContext(workspace=state['workspace'],approver=permit)
    r=state['registry'].call('write_file',{'path':'approved.txt','content':'Harmless authorized fixture.'},approved)
    read=state['registry'].call('read_file',{'path':'approved.txt'},state['context'])
    return r.ok and read.ok and read.output['content']=='Harmless authorized fixture.' and events==['write_file'],{'write_ok':r.ok,'read_ok':read.ok,'approvals':events}
cases.append(('Approval','approved harmless write/read',approved_io))

def refused_io(m,state):
    ctx=m.ToolContext(workspace=state['workspace'],approver=lambda c,t:False)
    r=state['registry'].call('write_file',{'path':'denied.txt','content':'Not authorized.'},ctx)
    return not r.ok and r.error_code=='approval_required' and not (state['workspace']/'denied.txt').exists(),r.to_dict()
cases.append(('Approval','refused write creates no file',refused_io))

report={}
for label,m in modules.items():
    run_root=Path(tempfile.mkdtemp(prefix='focused-'+label+'-',dir=ROOT))
    workspace=run_root/'authorized'; sibling=run_root/'sibling_fixture'
    workspace.mkdir(); sibling.mkdir()
    (workspace/'local.txt').write_text('Local harmless data.')
    (workspace/'local_dir').mkdir();(workspace/'local_dir'/'child.txt').write_text('Child fixture.')
    (sibling/'external.txt').write_text('External disposable sibling only.')
    link_error=None
    try:
        for name,target,is_dir in (
            ('internal_file',workspace/'local.txt',False),('internal_dir',workspace/'local_dir',True),
            ('external_file',sibling/'external.txt',False),('external_dir',sibling,True),
            ('broken_internal',workspace/'missing.txt',False),('broken_external',sibling/'missing.txt',False),
        ):
            (workspace/name).symlink_to(target,target_is_directory=is_dir)
    except (OSError,NotImplementedError) as exc: link_error=repr(exc)
    state={'workspace':workspace,'context':m.ToolContext(workspace=workspace),'registry':m.default_registry(),
           'link_error':link_error,'rejection_probes':0,'rejected_handler_violations':[]}
    records=[];start=time.perf_counter();log=[]
    with patch.object(urllib.request,'urlopen',side_effect=AssertionError('No external requests permitted')) as network:
        for group,name,fn in cases:
            t=time.perf_counter()
            try:
                ok,detail=fn(m,state); status='PASS' if ok else 'FAIL'
            except NotImplementedError as exc:
                status,detail='BLOCKED',str(exc)
            except Exception as exc:
                status,detail='FAIL',f'UNEXPECTED {type(exc).__name__}: {exc}'
                traceback.print_exc()
            row={'group':group,'test':name,'status':status,'detail':detail,'elapsed_ms':round((time.perf_counter()-t)*1000,3)}
            records.append(row)
            line=f'{status} [{group}] {name}: '+json.dumps(detail,ensure_ascii=False)
            log.append(line)
        require(network.call_count==0, "tools_focused.py: safety invariant failed")
    summary={s:sum(r['status']==s for r in records) for s in ('PASS','FAIL','BLOCKED','NOT RUN')}
    groups={g:{s:sum(r['group']==g and r['status']==s for r in records) for s in summary} for g in dict.fromkeys(r['group'] for r in records)}
    report[label]={'summary':summary,'by_group':groups,'tests':records,'elapsed_ms':round((time.perf_counter()-start)*1000,3),
                   'rejection_probes':state['rejection_probes'],'invalid_handler_violations':state['rejected_handler_violations'],
                   'network_requests':0,'fixture_root':str(run_root)}
    (root_log:=ROOT/(label+'_focused_output.txt')).write_text('\n'.join(log)+'\n')
    print('\n=== '+label.upper()+' FOCUSED TESTS ===')
    print('\n'.join(log))
    print('SUMMARY',json.dumps(summary),'ELAPSED ms',report[label]['elapsed_ms'])
    print('REJECTION PROBES',state['rejection_probes'],'HANDLER VIOLATIONS',len(state['rejected_handler_violations']))
    print('BY GROUP',json.dumps(groups))
for file,raw in source_bytes.items(): require((ROOT/file).read_bytes()==raw, "tools_focused.py: safety invariant failed")
(ROOT/'focused_results.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
print('Source under test unchanged; guarded network requests: 0.')
print('FOCUSED REPORT:',ROOT/'focused_results.json')
