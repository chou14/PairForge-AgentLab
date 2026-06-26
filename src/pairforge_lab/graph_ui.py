from __future__ import annotations
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http import HTTPStatus
from pathlib import Path
from urllib.parse import urlparse
import json,time
from .html_ui import graph_script, shell
from .reconcile import reconcile_initiative
from .v10_schema import ensure_v10_schema


def _id(value): return 'n_' + ''.join(c if c.isalnum() else '_' for c in str(value))

def build_snapshot(store,initiative_id,*,live=False):
    ensure_v10_schema(store)
    initiative=dict(store.get_initiative(initiative_id));sessions=[dict(r) for r in store.sessions(initiative_id)];events=[dict(r) for r in store.events(initiative_id)]
    hypotheses=[dict(r) for r in store.hypotheses(initiative_id)];nodes=[dict(r) for r in store.nodes(initiative_id)];edges=[dict(r) for r in store.edges(initiative_id)];experiments=[dict(r) for r in store.experiments(initiative_id)];roots=[dict(r) for r in store.roots(initiative_id)]
    snodes=[{"id":_id(s['id']),"label":f"{s['role']}\n{s['agent']}","kind":"session","detail":s['id']} for s in sessions];sedges=[]
    for d in store.delegations(initiative_id):
        source=_id(d['from_session_id'] or 'initiative')
        if not d['from_session_id']:snodes.append({"id":source,"label":"Initiative controller","kind":"controller"})
        sedges.append({"source":source,"target":_id(d['to_session_id']),"label":d['objective']})
    cnodes=[{"id":_id(n['id']),"label":n['name'],"kind":n['kind'],"detail":n['description']} for n in nodes]
    by_id={n['id']:n for n in nodes};cedges=[]
    for e in edges:
        cedges.append({"source":_id(e['source_node_id']),"target":_id(e['target_node_id']),"label":e['relation']})
    hnodes=[{"id":_id(h['id']),"label":h['statement'][:90],"kind":"hypothesis","detail":f"status={h['status']} confidence={h['confidence']}"} for h in hypotheses]
    with closing(store.connect()) as conn:
        court=[dict(r) for r in conn.execute("SELECT * FROM court_cases WHERE initiative_id=? ORDER BY created_at",(initiative_id,)).fetchall()]
        codex=[dict(r) for r in conn.execute("SELECT * FROM codex_runs WHERE initiative_id=? ORDER BY started_at",(initiative_id,)).fetchall()]
        traces=[dict(r) for r in conn.execute("SELECT * FROM trace_runs WHERE initiative_id=? ORDER BY started_at",(initiative_id,)).fetchall()]
    return {"live":live,"initiative":initiative,"snapshot":reconcile_initiative(store,initiative_id),"sessions":sessions,"events":events,"hypotheses":hypotheses,"causal_nodes":nodes,"causal_edges":edges,"experiments":experiments,"roots":roots,"court":court,"codex_runs":codex,"traces":traces,"graphs":{"sessions":{"nodes":list({n['id']:n for n in snodes}.values()),"edges":sedges},"causal":{"nodes":cnodes,"edges":cedges},"hypotheses":{"nodes":hnodes,"edges":[]}}}

def body():
    return """<div class='grid'>
<section class='panel quarter'><div class='muted'>状态</div><div id='task-status' class='kpi'>-</div></section>
<section class='panel quarter'><div class='muted'>Revision</div><div id='task-revision' class='kpi'>-</div></section>
<section class='panel quarter'><div class='muted'>冲突</div><div id='conflict-count' class='kpi'>-</div></section>
<section class='panel quarter'><div class='muted'>阻断未知</div><div id='unknown-count' class='kpi'>-</div></section>
<section class='panel'><div class='row'><h2 class='grow'>AgentLab 实时认知驾驶舱</h2><span id='live-status' class='badge'>loading</span></div><p class='muted'>显示外部化的假设、因果边、实验、会话委托、Codex 法庭和纠偏事件，而不是假装读取模型隐藏思维。</p></section>
<section class='panel half'><h2>多 Agent 责任图</h2><div id='session-graph' class='graph'></div></section>
<section class='panel half'><h2>因果世界模型</h2><div id='code-graph' class='graph'></div></section>
<section class='panel'><h2>假设图</h2><div id='flow-graph' class='graph'></div></section>
<section class='panel'><h2>事件时间线</h2><div id='timeline' class='timeline'></div></section></div>"""

def _script(payload,live=False):
    # Reuse the generic renderer; map initiative fields to task fields expected by the shared JS.
    adapted=dict(payload);adapted['task']={"revision":payload['initiative']['revision'],"status":payload['initiative']['status']};adapted['graphs']={"sessions":payload['graphs']['sessions'],"code":payload['graphs']['causal'],"flow":payload['graphs']['hypotheses']}
    return graph_script(adapted,live=live)

def export_dashboard(store,initiative_id,output=None):
    payload=build_snapshot(store,initiative_id);output=output or store.meta/'initiatives'/initiative_id/'dashboard'/'index.html';output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(shell(f"PairForge-AgentLab — {payload['initiative']['title']}",body(),script=_script(payload)),encoding='utf-8');return output

class Server(ThreadingHTTPServer):
    daemon_threads=True;allow_reuse_address=True
    def __init__(self,address,handler,store,initiative_id):super().__init__(address,handler);self.store=store;self.initiative_id=initiative_id
class Handler(BaseHTTPRequestHandler):
    server:Server
    def log_message(self,fmt,*args):return
    def send(self,body,ctype,status=200):
        self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def do_GET(self):
        route=urlparse(self.path).path
        if route=='/':
            p=build_snapshot(self.server.store,self.server.initiative_id,live=True);self.send(shell(f"PairForge-AgentLab Live — {p['initiative']['title']}",body(),script=_script(p,True)).encode(),'text/html; charset=utf-8');return
        if route=='/api/snapshot':self.send(json.dumps(build_snapshot(self.server.store,self.server.initiative_id,live=True),ensure_ascii=False).encode(),'application/json; charset=utf-8');return
        if route=='/api/events/stream':
            self.send_response(200);self.send_header('Content-Type','text/event-stream; charset=utf-8');self.send_header('Cache-Control','no-cache');self.send_header('Connection','keep-alive');self.end_headers();last=None
            try:
                while True:
                    p=build_snapshot(self.server.store,self.server.initiative_id,live=True);rev=p['initiative']['revision']
                    if rev!=last:
                        adapted=dict(p);adapted['task']={"revision":rev,"status":p['initiative']['status']};adapted['graphs']={"sessions":p['graphs']['sessions'],"code":p['graphs']['causal'],"flow":p['graphs']['hypotheses']}
                        self.wfile.write(("data: "+json.dumps(adapted,ensure_ascii=False).replace('\n','\\n')+'\n\n').encode());self.wfile.flush();last=rev
                    else:self.wfile.write(b': keepalive\n\n');self.wfile.flush()
                    time.sleep(1)
            except (BrokenPipeError,ConnectionResetError):pass
            return
        self.send(b'not found','text/plain',HTTPStatus.NOT_FOUND)

def serve_dashboard(store,initiative_id,host='127.0.0.1',port=8766):
    server=Server((host,port),Handler,store,initiative_id);print(f"PairForge-AgentLab live cockpit: http://{host}:{port}")
    try:server.serve_forever(.25)
    except KeyboardInterrupt:pass
    finally:server.server_close()
