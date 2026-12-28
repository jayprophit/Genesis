"""Genesis registry full-stack (backend only, stdlib): read-only JSON API + single-page front end.

Run:  python3 -m genesis_model.registry_server [--port 8787] [--host 127.0.0.1]

Routes
  GET /                      single-page dashboard (inline HTML/CSS/JS, no external assets)
  GET /api/registry          CAPABILITY_REGISTRY.json (parts, engines, streams, queue)
  GET /api/requirements      all requirement shards (registry/requirements/shard-*.json)
  GET /api/coverage          coverage() computed from registry + shards

Proposal-only data. Read-only: no writes, no auth surface, binds to localhost by default.
Nothing here adds a language or framework: Python 3 stdlib is what the project needs.
"""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .capability_registry import (CapabilityRegistry, RegistryError, DEFAULT_PATH,
                                  load_requirement_shards)

PAGE = """<!doctype html><meta charset=utf-8><title>Genesis registry</title>
<style>body{font:13px/1.45 system-ui,sans-serif;margin:24px;max-width:900px}
h1{font-size:18px}table{border-collapse:collapse;width:100%}
td,th{border-bottom:1px solid #8884;padding:4px 6px;text-align:left}
code{background:#8881;padding:0 4px}</style>
<h1>Genesis — capability registry (read-only, proposal-only)</h1>
<p id=summary>loading…</p>
<h3>Parts</h3><table id=parts></table>
<h3>Batch queue</h3><table id=batches></table>
<p><a href=/api/registry>registry json</a> · <a href=/api/requirements>requirements json</a> ·
<a href=/api/coverage>coverage json</a></p>
<script>
const t=(id,rows,cols)=>{document.getElementById(id).innerHTML=
 '<tr>'+cols.map(c=>'<th>'+c+'</th>').join('')+'</tr>'+
 rows.map(r=>'<tr>'+r.map(c=>'<td>'+c+'</td>').join('')+'</tr>').join('')};
fetch('/api/coverage').then(r=>r.json()).then(c=>{
 document.getElementById('summary').innerHTML=
  'parts <b>'+c.parts_drafted+'/'+c.parts_total+'</b> · engines <b>'+c.engines_total+
  '</b> · streams <b>'+c.streams_total+'</b> · batches <b>'+c.batches_total+
  '</b> · atomic requirements <b>'+c.known_atomic_requirements+
  '</b> (research-only '+c.research_only_requirements+') · verified impl <b>'+
  (c.verified_implementation_fraction===null?'n/a (unaudited)':c.verified_implementation_fraction)+
  '</b> · actual impl <b>'+c.actual_implementation_coverage+'</b>'});
fetch('/api/registry').then(r=>r.json()).then(d=>{
 t('parts',d.parts.map(p=>[p.id,p.status,p.sections,p.title]),['id','status','sections','title']);
 t('batches',d.queue.map(b=>[b.id,b.state,b.objective]),['id','state','objective'])});
</script>"""


def _load():
    reg = CapabilityRegistry.load(DEFAULT_PATH)
    reqs = load_requirement_shards(DEFAULT_PATH.parent / "requirements")
    return reg, reqs


def routes() -> dict:
    reg, reqs = _load()
    cov = reg.coverage(reqs)
    research = sum(1 for r in reqs if r.get("req_type") == "research")
    cov["research_only_requirements"] = research
    cov["engineering_requirements"] = len(reqs) - research
    return {
        "/": (PAGE, "text/html; charset=utf-8"),
        "/api/registry": (json.dumps({
            "schema": reg.schema, "parts": reg.parts, "engines": reg.engines,
            "streams": reg.streams, "queue": reg.queue, "ladder": reg.ladder,
        }), "application/json"),
        "/api/requirements": (json.dumps(reqs), "application/json"),
        "/api/coverage": (json.dumps(cov), "application/json"),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "genesis-registry/1"

    def do_GET(self):  # noqa: N802
        path = urlparse(self.path).path
        try:
            body, ctype = routes().get(path, (json.dumps({"error": "not found"}), "application/json"))
            code = 200 if path in ("/", "/api/registry", "/api/requirements", "/api/coverage") else 404
        except (RegistryError, OSError, KeyError) as exc:
            body, ctype, code = json.dumps({"error": str(exc)}), "application/json", 500
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):  # keep stdout clean
        pass


def main(argv=None):
    import argparse

    ap = argparse.ArgumentParser(description="Genesis registry read-only server (stdlib)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8787)
    args = ap.parse_args(argv)
    srv = HTTPServer((args.host, args.port), Handler)
    print("registry server on http://%s:%d  (Ctrl-C to stop)" % (args.host, args.port))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
