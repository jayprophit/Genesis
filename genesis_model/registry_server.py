"""Genesis registry dashboard (stdlib only): read-only JSON API + single-page front end.

BATCH-02D hardening (Kai GEN-DASH-F001..F008):
  F001 DOM creation + textContent only - no innerHTML with data.
  F002 loopback-only binding; --allow-remote is an explicit opt-in.
  F003/F004 per-response size limit, ?limit=&offset= pagination, cached snapshot.
  F005 generic error text to clients; details go to stderr only.
  F008 coverage classification delegated to CapabilityRegistry.coverage().

Run: python3 -m genesis_model.registry_server [--port 8787] [--allow-remote]
"""
from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .capability_registry import (CapabilityRegistry, RegistryError, DEFAULT_PATH,
                                  load_requirement_shards)

MAX_BODY = 512 * 1024
LOOPBACK = ("127.0.0.1", "::1", "localhost")

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Genesis registry</title>
<style>
body{font:15px/1.5 system-ui,sans-serif;margin:16px auto;padding:0 16px;max-width:1000px;color:#222;background:#fafafa}
h1{font-size:clamp(1.35rem,4vw,1.8rem)}h2{font-size:1.2rem}
.table-scroll{overflow-x:auto;border:1px solid #aaa;border-radius:6px}
table{border-collapse:collapse;width:100%;font-size:.9rem}td,th{border-bottom:1px solid #8884;padding:6px 8px;text-align:left;overflow-wrap:anywhere}
th{background:#eee}button{font:inherit;padding:.5rem .8rem;min-height:44px}button:focus-visible,a:focus-visible{outline:3px solid #0567c0}
nav{display:flex;gap:.75rem;align-items:center;flex-wrap:wrap;margin:.5rem 0}
article{border:1px solid #aaa;border-radius:6px;padding:.75rem;margin:.5rem 0;overflow-wrap:anywhere;background:white}
article h3{font-size:1rem;margin:0}article p{margin:.25rem 0}#summary{background:#eee;padding:.75rem;border-radius:6px}
</style></head><body><main>
<h1>Genesis – capability registry</h1><p>Read-only, proposal-only. Registry status is not independent verification.</p>
<p id="summary" role="status" aria-live="polite">Loading registry coverage…</p>
<h2>Parts</h2><div class="table-scroll" tabindex="0" aria-label="Capability parts"><table id="parts"></table></div>
<h2>Batch queue</h2><div class="table-scroll" tabindex="0" aria-label="Batch queue"><table id="batches"></table></div>
<p id="registry-status" role="status"></p>
<h2>Requirements</h2>
<nav aria-label="Requirements pages">
<button id="req-prev" type="button" disabled>Previous</button>
<button id="req-next" type="button" disabled>Next</button>
<button id="req-retry" type="button" hidden>Retry</button>
<span role="status" aria-live="polite" id="req-status">Loading requirements…</span>
</nav>
<section id="requirements" aria-label="Requirement records" aria-busy="true"></section>
<p><a href="/api/registry">Registry JSON</a> | <a href="/api/requirements?limit=50&amp;offset=0">Requirements JSON</a> |
<a href="/api/coverage">Coverage JSON</a></p>
</main>
<script>
function el(t,x){var e=document.createElement(t);if(x!==undefined)e.textContent=String(x);return e;}
function table(id,rows,cols){var b=document.getElementById(id);b.textContent="";
 var h=el("tr");cols.forEach(function(c){var th=el("th",c);th.scope="col";h.appendChild(th);});b.appendChild(h);
 rows.forEach(function(r){var tr=el("tr");r.forEach(function(c){tr.appendChild(el("td",c));});b.appendChild(tr);});}
function requestJSON(url){return fetch(url).then(function(r){if(!r.ok)throw Error("Request unsuccessful");return r.json();});}
var offset=0,total=null,pageSize=25,lastCount=0,busy=false,loaded=false,failedOffset=null;
var records=document.getElementById("requirements"),status=document.getElementById("req-status");
var prev=document.getElementById("req-prev"),next=document.getElementById("req-next"),retry=document.getElementById("req-retry");
function controls(){
 prev.disabled=busy||!loaded||offset===0;
 next.disabled=busy||!loaded||(total===null?lastCount<pageSize:offset+lastCount>=total);
 retry.hidden=busy||failedOffset===null;
}
function label(parent,name,value){var p=el("p");p.appendChild(el("strong",name+": "));p.appendChild(el("span",value==null?"—":value));parent.appendChild(p);}
function loadPage(target){
 if(busy)return;busy=true;failedOffset=null;records.setAttribute("aria-busy","true");status.textContent="Loading requirements…";controls();
 requestJSON("/api/requirements?limit="+pageSize+"&offset="+target).then(function(rows){
  if(!Array.isArray(rows)||rows.length>pageSize)throw Error("Unexpected requirements response");
  var fragment=document.createDocumentFragment();
  rows.forEach(function(r){
   var item=el("article");item.appendChild(el("h3",r.req_id+" – "+r.name));
   label(item,"Type",r.req_type);label(item,"Ladder state",r.ladder_state);label(item,"Registry implementation status",r.impl_status);
   label(item,"Description",r.description);label(item,"Acceptance criterion",r.acceptance);fragment.appendChild(item);
  });
  records.replaceChildren(fragment);offset=target;lastCount=rows.length;loaded=true;
  status.textContent=(rows.length?"Showing "+(offset+1)+"–"+(offset+rows.length):"No requirements on this page")+(total===null?"":" of "+total);
 }).catch(function(){failedOffset=target;status.textContent="Could not load requirements. Previous results, if any, are unchanged. Retry to load this page.";})
 .finally(function(){busy=false;records.setAttribute("aria-busy","false");controls();});
}
prev.addEventListener("click",function(){loadPage(Math.max(0,offset-pageSize));});
next.addEventListener("click",function(){loadPage(offset+pageSize);});
retry.addEventListener("click",function(){if(failedOffset!==null)loadPage(failedOffset);});
requestJSON("/api/coverage").then(function(c){
 if(Number.isSafeInteger(c.known_atomic_requirements)&&c.known_atomic_requirements>=0)total=c.known_atomic_requirements;
 document.getElementById("summary").textContent=
  "Parts "+c.parts_drafted+"/"+c.parts_total+" | engines "+c.engines_total+" | streams "+
  c.streams_total+" | batches "+c.batches_total+" | requirements "+c.known_atomic_requirements+
  " (research-only "+c.research_only_requirements+") | verified impl "+
  (c.verified_implementation_fraction===null?"n/a (unaudited)":c.verified_implementation_fraction)+
  " | actual impl "+c.actual_implementation_coverage;
}).catch(function(){document.getElementById("summary").textContent="Could not load coverage. No completion estimate available.";})
.finally(function(){loadPage(0);});
requestJSON("/api/registry").then(function(d){
 table("parts",d.parts.map(function(p){return [p.id,p.status,p.sections,p.title];}),["id","status","sections","title"]);
 table("batches",d.queue.map(function(b){return [b.id,b.state,b.objective||""];}),["id","state","objective"]);
}).catch(function(){document.getElementById("registry-status").textContent="Could not load parts or batch queue.";});
</script></body></html>"""

_cache: dict = {}


def _snapshot() -> dict:
    if "snap" in _cache:
        return _cache["snap"]
    reg = CapabilityRegistry.load(DEFAULT_PATH)
    reqs = load_requirement_shards(DEFAULT_PATH.parent / "requirements")
    cov = reg.coverage(reqs)
    snap = {"schema": reg.schema, "parts": reg.parts, "engines": reg.engines,
            "streams": reg.streams, "queue": reg.queue, "ladder": reg.ladder,
            "requirements": reqs, "coverage": cov,
            "engine_ids": {e["id"] for e in reg.engines},
            "stream_ids": {s["id"] for s in reg.streams}, "projects": ["Genesis"]}
    _cache["snap"] = snap
    return snap


def routes() -> dict:
    s = _snapshot()
    return {
        "/": (PAGE, "text/html; charset=utf-8"),
        "/api/registry": (json.dumps({"schema": s["schema"], "parts": s["parts"], "engines": s["engines"],
                                      "streams": s["streams"], "queue": s["queue"], "ladder": s["ladder"]}),
                          "application/json"),
        "/api/requirements": (json.dumps(s["requirements"]), "application/json"),
        "/api/coverage": (json.dumps(s["coverage"]), "application/json"),
    }


def page_requirements(limit: int = 100, offset: int = 0) -> tuple:
    reqs = _snapshot()["requirements"]
    limit = max(1, min(int(limit), 500))
    offset = max(0, int(offset))
    return json.dumps(reqs[offset:offset + limit]), "application/json"


class Handler(BaseHTTPRequestHandler):
    server_version = "genesis-registry/2"
    allow_remote = False

    def _send(self, code, body, ctype):
        data = body.encode("utf-8")
        if len(data) > MAX_BODY:
            # A truncated successful JSON/HTML response loses records and is
            # not parseable. Refuse it as a complete error instead.
            code = 413
            ctype = "application/json"
            data = json.dumps({"error": "response too large",
                               "hint": "for requirements, retry with a smaller limit and the same offset"}).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'")
        self.end_headers()
        self.wfile.write(data)

    def _has_loopback_host(self):
        # A loopback peer alone does not prevent a browser on that peer
        # reaching the dashboard through a DNS-rebound foreign origin.
        hosts = self.headers.get_all("Host", [])
        if len(hosts) != 1:
            return False
        port = self.server.server_address[1]
        accepted = {f"{host}:{port}" for host in ("127.0.0.1", "localhost", "[::1]")}
        if port == 80:
            accepted.update(("127.0.0.1", "localhost", "[::1]"))
        return hosts[0].lower() in accepted

    def do_GET(self):  # noqa: N802
        try:
            if not self.allow_remote and self.client_address[0] not in LOOPBACK:
                return self._send(403, json.dumps({"error": "loopback only"}), "application/json")
            if not self.allow_remote and not self._has_loopback_host():
                return self._send(403, json.dumps({"error": "loopback host required"}), "application/json")
            u = urlparse(self.path)
            if u.path == "/api/requirements":
                try:
                    q = parse_qs(u.query, keep_blank_values=True, strict_parsing=True,
                                 max_num_fields=2)
                    if (set(q) - {"limit", "offset"} or
                            any(len(values) != 1 or not values[0] for values in q.values())):
                        raise ValueError("ambiguous pagination")
                    lim = int(q.get("limit", ["100"])[0]); off = int(q.get("offset", ["0"])[0])
                except ValueError:
                    return self._send(400, json.dumps({"error": "bad query"}), "application/json")
                body, ctype = page_requirements(lim, off)
                return self._send(200, body, ctype)
            found = routes().get(u.path)
            if not found:
                return self._send(404, json.dumps({"error": "not found"}), "application/json")
            return self._send(200, found[0], found[1])
        except RegistryError as exc:
            print("registry error: %s" % exc, file=sys.stderr)
            return self._send(500, json.dumps({"error": "registry unavailable"}), "application/json")
        except Exception as exc:  # noqa: BLE001 - never leak details to clients (F005)
            print("server error: %r" % (exc,), file=sys.stderr)
            return self._send(500, json.dumps({"error": "internal error"}), "application/json")

    def log_message(self, fmt, *args):
        pass


def main(argv=None):
    import argparse

    ap = argparse.ArgumentParser(description="Genesis registry read-only server (stdlib)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--allow-remote", action="store_true",
                    help="allow non-loopback clients (unauthenticated; opt-in only)")
    args = ap.parse_args(argv)
    if args.host not in LOOPBACK and not args.allow_remote:
        ap.error("--host %s refused: loopback only unless --allow-remote" % args.host)
    Handler.allow_remote = bool(args.allow_remote)
    srv = HTTPServer((args.host, args.port), Handler)
    print("registry server on http://%s:%d" % (args.host, args.port))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
