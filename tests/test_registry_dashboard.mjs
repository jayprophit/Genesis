// Exercise the exact inline dashboard script with a minimal DOM test double.
// HTTP behavior and actual registry records are separately verified by Python.
import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInNewContext} from "node:vm";

const python = readFileSync(new URL("../genesis_model/registry_server.py", import.meta.url),"utf8");
const script = python.match(/<script>([\s\S]*?)<\/script>/)?.[1];
assert.ok(script,"dashboard script exists");
class Element {
  constructor(tag){this.tag=tag;this.children=[];this.textContent="";this.disabled=false;this.hidden=false;this.attrs={};this.events={};}
  appendChild(child){this.children.push(child);return child;}
  replaceChildren(fragment){this.children=[...fragment.children];}
  setAttribute(k,v){this.attrs[k]=v;}
  addEventListener(k,callback){this.events[k]=callback;}
  click(){if(!this.disabled&&!this.hidden)this.events.click?.();}
}
function fixture({failFirst=false}={}) {
  const rows=Array.from({length:53},(_,i)=>({req_id:"REQ-"+i,name:"<script>literal</script>",req_type:"capability",ladder_state:"MAPPED",impl_status:"UNKNOWN_UNAUDITED",description:"Fixture",acceptance:"Verified criterion"}));
  const ids=Object.fromEntries(["summary","parts","batches","registry-status","requirements","req-status","req-prev","req-next","req-retry"].map(id=>[id,new Element("fixture")]));
  ids["req-prev"].disabled=ids["req-next"].disabled=true;
  ids["req-retry"].hidden=true;
  const calls=[],failed=new Set(failFirst?[0]:[]);
  const fetch=async path=>{
    calls.push(path);
    if(path==="/api/coverage")return {ok:true,json:async()=>({known_atomic_requirements:rows.length,verified_implementation_fraction:null})};
    if(path==="/api/registry")return {ok:true,json:async()=>({parts:[],queue:[]})};
    const u=new URL(path,"http://local.invalid"),offset=Number(u.searchParams.get("offset")),limit=Number(u.searchParams.get("limit"));
    assert.equal(limit,25);
    if(failed.delete(offset))return {ok:false,json:async()=>({error:"fixture"})};
    return {ok:true,json:async()=>rows.slice(offset,offset+limit)};
  };
  const document={getElementById:id=>ids[id],createElement:tag=>new Element(tag),createDocumentFragment:()=>new Element("fragment")};
  runInNewContext(script,{document,fetch});
  return {ids,calls,failed};
}
const settle=async()=>{for(let i=0;i<5;i++)await new Promise(resolve=>setImmediate(resolve));};
function headings(f){return f.ids.requirements.children.map(x=>x.children[0].textContent);}

test("dashboard pages each record, retains prior page on failure and retries exact offset",async()=>{
 const f=fixture();await settle();
 assert.equal(f.ids["req-status"].textContent,"Showing 1–25 of 53");
 assert.equal(headings(f).length,25);
 assert.equal(headings(f)[0],"REQ-0 – <script>literal</script>");
 assert.equal(f.ids["req-prev"].disabled,true);
 f.failed.add(25);f.ids["req-next"].click();await settle();
 assert.equal(headings(f)[0],"REQ-0 – <script>literal</script>");
 assert.match(f.ids["req-status"].textContent,/Previous results/);
 assert.equal(f.ids["req-retry"].hidden,false);
 f.ids["req-retry"].click();await settle();
 assert.equal(f.ids["req-status"].textContent,"Showing 26–50 of 53");
 assert.equal(headings(f)[0],"REQ-25 – <script>literal</script>");
 f.ids["req-next"].click();await settle();
 assert.equal(f.ids["req-status"].textContent,"Showing 51–53 of 53");
 assert.equal(headings(f).length,3);assert.equal(f.ids["req-next"].disabled,true);
 f.ids["req-prev"].click();await settle();
 assert.equal(f.ids["req-status"].textContent,"Showing 26–50 of 53");
 assert.equal(f.ids.requirements.attrs["aria-busy"],"false");
 assert.equal(f.calls.filter(p=>p.endsWith("offset=25")).length,3);
});

test("initial page failure does not offer navigation to an unverified offset",async()=>{
 const f=fixture({failFirst:true});await settle();
 assert.equal(f.ids["req-next"].disabled,true);
 assert.equal(f.ids["req-prev"].disabled,true);
 assert.equal(f.ids["req-retry"].hidden,false);
 f.ids["req-retry"].click();await settle();
 assert.equal(f.ids["req-status"].textContent,"Showing 1–25 of 53");
 assert.equal(f.ids["req-next"].disabled,false);
});
