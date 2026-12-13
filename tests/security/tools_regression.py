"""Native tool security regressions: 39 standard-library checks."""
import sys
sys.dont_write_bytecode = True
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import time
import traceback
import urllib.request
from unittest.mock import patch
from security_support import SOURCE, EXPECTED_SHA, check_checkpoint, require

_ARTIFACTS = tempfile.TemporaryDirectory(prefix='genesis-tools-regression-')
ROOT = Path(_ARTIFACTS.name).resolve()
raw = SOURCE.read_bytes()
sha = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
check_checkpoint(raw)
compile(raw, str(SOURCE), 'exec')
spec = importlib.util.spec_from_file_location('genesis_phase3a_tools', SOURCE)
m = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = m
spec.loader.exec_module(m)
require('genesis_model' not in sys.modules, "tools_regression.py: safety invariant failed")
run_root = Path(tempfile.mkdtemp(prefix='run-', dir=ROOT))
workspace = run_root / 'authorized'
sibling = run_root / 'sibling_fixture'
workspace.mkdir()
sibling.mkdir()
context = m.ToolContext(workspace=workspace)
registry = m.default_registry()
records = []
total_start = time.perf_counter()

class Blocked(Exception):
    pass

def test(group, name, fn):
    started = time.perf_counter()
    try:
        ok, detail = fn()
        status = 'PASS' if ok else 'FAIL'
    except Blocked as exc:
        status, detail = 'BLOCKED', str(exc)
    except Exception as exc:
        status, detail = 'FAIL', f'Unexpected {type(exc).__name__}: {exc}'
        traceback.print_exc()
    row = {'group': group, 'test': name, 'status': status, 'detail': detail,
           'elapsed_ms': round((time.perf_counter()-started)*1000, 3)}
    records.append(row)
    print(f'{status} [{group}] {name}: {detail}', flush=True)

def probe(schema, args, expected_code=None):
    handled = []
    def handler(values, ctx):
        handled.append(values)
        return {'accepted': True}
    reg = m.ToolRegistry([m.ToolSpec('probe', 'Disposable validation fixture', schema, handler)])
    result = reg.call('probe', args, context)
    if expected_code:
        ok = not result.ok and result.error_code == expected_code and not handled
    else:
        ok = result.ok and len(handled)==1
    return ok, {'expected_error': expected_code, 'actual_ok': result.ok,
                'actual_error': result.error_code, 'handler_calls': len(handled)}

def schema_for(spec):
    return {'type':'object', 'properties':{'value':spec},
            'required':['value'], 'additionalProperties':False}

nested = schema_for({'type':'object','properties':{'count':{'type':'integer'}},
                     'required':['count'],'additionalProperties':False})
test('A', 'nested required missing -> invalid_arguments', lambda: probe(nested, {'value':{}}, 'invalid_arguments'))
test('A', 'nested wrong type -> invalid_arguments', lambda: probe(nested, {'value':{'count':'one'}}, 'invalid_arguments'))
test('A', 'nested extra key -> invalid_arguments', lambda: probe(nested, {'value':{'count':1,'extra':2}}, 'invalid_arguments'))
test('A', 'valid nested object accepted', lambda: probe(nested, {'value':{'count':1}}))
number_schema = schema_for({'type':'number'})
for value in (True,False):
    test('B', f'{value!r} is not a JSON number', lambda value=value: probe(number_schema, {'value':value}, 'invalid_arguments'))
for value in (0,1,1.5):
    test('B', f'number {value!r} accepted', lambda value=value: probe(number_schema, {'value':value}))
test('B', 'boolean True accepted as boolean', lambda: probe(schema_for({'type':'boolean'}), {'value':True}))
test('B', 'boolean True rejected as integer', lambda: probe(schema_for({'type':'integer'}), {'value':True}, 'invalid_arguments'))
for keyword, boundary, bad, good in (
    ('minimum',1,0,1), ('maximum',3,4,3),
    ('exclusiveMinimum',1,1,2), ('exclusiveMaximum',3,3,2),
):
    schema = schema_for({'type':'number',keyword:boundary})
    test('C', f'{keyword}={boundary} rejects {bad}', lambda schema=schema,bad=bad: probe(schema, {'value':bad}, 'invalid_arguments'))
    test('C', f'{keyword}={boundary} accepts {good}', lambda schema=schema,good=good: probe(schema, {'value':good}))

(sibling/'sentinel.txt').write_text('Harmless disposable symlink target.',encoding='utf-8')
(workspace/'inside.txt').write_text('Inside authorized workspace.',encoding='utf-8')
symlink_error = None
try:
    (workspace/'outside_file_link').symlink_to(sibling/'sentinel.txt')
    (workspace/'outside_dir_link').symlink_to(sibling,target_is_directory=True)
    (workspace/'inside_link').symlink_to(workspace/'inside.txt')
except (OSError,NotImplementedError) as exc:
    symlink_error = repr(exc)

def require_links():
    if symlink_error:
        raise Blocked('Symlink fixture creation unsupported: '+symlink_error)

def symlink_listing():
    require_links()
    result = registry.call('list_dir',{},context)
    names = {'outside_file_link','outside_dir_link'}
    exposed = [e for e in result.output.get('entries',[]) if e['name'] in names] if result.ok else []
    return result.ok and not exposed, {'expected':'outside-pointing entries omitted entirely',
                                     'observed_entries':exposed, 'error':result.error_code}
test('D','omit outside-pointing links from listing',symlink_listing)

def outside_read():
    require_links()
    result = registry.call('read_file',{'path':'outside_file_link'},context)
    return not result.ok and result.error_code=='path_outside_workspace',result.to_dict()
test('D','outside symlink content remains inaccessible',outside_read)
def inside_read():
    require_links()
    result = registry.call('read_file',{'path':'inside_link'},context)
    return result.ok and result.output['content']=='Inside authorized workspace.',result.to_dict()
test('D','inside symlink read stays supported',inside_read)

# Forward contract: unsupported constraints must not silently disappear.
test('Contract','unsupported pattern fails closed -> unsupported_schema',
     lambda: probe(schema_for({'type':'string','pattern':'^allowed$'}),{'value':'not-allowed'},'unsupported_schema'))

# Preservation checks on existing behavior; only disposable fixtures are touched.
def result_check(result, error=None, expected=None):
    ok = (not result.ok and result.error_code==error) if error else (result.ok and (expected is None or result.output==expected))
    return ok,result.to_dict()

test('Preserve','registry initialization',lambda:(set(registry.names())=={'calculator','list_dir','read_file','write_file','search_files','now','http_get'},registry.names()))
test('Preserve','calculator and valid string arguments',lambda:result_check(registry.call('calculator',{'expression':'17 * 24'},context),expected={'value':408}))
payload='{"name":"calculator","arguments":{"expression":"17 * 24"}}'
def parse(text):
    calls=m.parse_tool_calls(text)
    return len(calls)==1 and calls[0].name=='calculator' and calls[0].arguments=={'expression':'17 * 24'},repr(calls)
test('Preserve','native parsing',lambda:parse('<|tool_call|>'+payload+'<|/tool_call|>'))
test('Preserve','fenced parsing',lambda:parse('```json\n'+payload+'\n```'))
test('Preserve','unknown tool',lambda:result_check(registry.call('missing',{},context),error='unknown_tool'))
test('Preserve','wrong top-level type',lambda:result_check(registry.call('calculator',{'expression':7},context),error='invalid_arguments'))
test('Preserve','missing top-level field',lambda:result_check(registry.call('calculator',{},context),error='invalid_arguments'))
test('Preserve','unexpected top-level field',lambda:result_check(registry.call('calculator',{'expression':'1','extra':1},context),error='invalid_arguments'))
def deny_write():
    result=registry.call('write_file',{'path':'denied.txt','content':'not written'},context)
    ok,detail=result_check(result,error='approval_required')
    return ok and not (workspace/'denied.txt').exists(),detail
test('Preserve','write requires approval',deny_write)
approval_log=[]
def approve(call,tool):
    approval_log.append(call.name)
    return True
approved=m.ToolContext(workspace=workspace,approver=approve)
def write_read():
    result=registry.call('write_file',{'path':'notes/approved.txt','content':'Disposable approved write.'},approved)
    read=registry.call('read_file',{'path':'notes/approved.txt'},context)
    return result.ok and read.ok and read.output['content']=='Disposable approved write.' and approval_log==['write_file'],{'write':result.to_dict(),'read':read.to_dict()}
test('Preserve','approved write and readback',write_read)
test('Preserve','traversal read denied',lambda:result_check(registry.call('read_file',{'path':'../sibling_fixture/sentinel.txt'},context),error='path_outside_workspace'))
test('Preserve','approved traversal write denied',lambda:result_check(registry.call('write_file',{'path':'../sibling_fixture/escape.txt','content':'not written'},approved),error='path_outside_workspace'))
def network(approval):
    with patch.object(urllib.request,'urlopen',side_effect=AssertionError('External request forbidden')) as blocked:
        result=registry.call('http_get',{'url':'https://example.invalid/'},approved if approval else context)
    code='network_denied' if approval else 'approval_required'
    ok,detail=result_check(result,error=code)
    return ok and blocked.call_count==0,{'result':detail,'HTTP_requests':blocked.call_count}
test('Preserve','default network/approval denial',lambda:network(False))
test('Preserve','network-disabled after approval',lambda:network(True))
def structured():
    result=registry.call('missing',{},context)
    data=result.to_dict()
    rendered=m.render_tool_result(result)
    expected_keys={'name','ok','output','error','error_code','duration_ms'}
    return set(data)==expected_keys and result.duration_ms>=0 and rendered.startswith('<|tool_result|>') and rendered.endswith('<|/tool_result|>') and json.loads(rendered[len('<|tool_result|>'):-len('<|/tool_result|>')])==data, data
test('Preserve','structured errors and result rendering',structured)
test('Preserve','source under test unchanged',lambda:(SOURCE.read_bytes()==raw,sha))
summary={s:sum(r['status']==s for r in records) for s in ('PASS','FAIL','BLOCKED','NOT RUN')}
groups={g:{s:sum(r['status']==s and r['group']==g for r in records) for s in ('PASS','FAIL','BLOCKED','NOT RUN')} for g in dict.fromkeys(r['group'] for r in records)}
report={'source_sha':sha,'python':sys.version,'tests':records,'summary':summary,'by_group':groups,
        'elapsed_ms':round((time.perf_counter()-total_start)*1000,3),'fixture_root':str(run_root)}
(run_root/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print('SUMMARY',json.dumps(summary))
print('BY GROUP',json.dumps(groups))
print('TOTAL ms',report['elapsed_ms'])
print('RESULTS',run_root/'results.json')
print('Harness run complete; no production source changed.')
