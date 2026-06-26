from __future__ import annotations

from html import escape
import json


BASE_CSS = r"""
:root{color-scheme:light;--bg:#f5f7fb;--panel:#fff;--ink:#172033;--muted:#667085;--line:#d9e0ec;--ok:#067647;--warn:#b54708;--bad:#b42318;--accent:#175cd3;--soft:#eef4ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font-family:Inter,"Microsoft YaHei",system-ui,-apple-system,sans-serif;line-height:1.55}
a{color:var(--accent);text-decoration:none}code,pre{font-family:"Cascadia Code",Consolas,monospace}code{background:#f1f3f7;padding:.12rem .35rem;border-radius:.25rem}
header{position:sticky;top:0;z-index:5;background:rgba(255,255,255,.95);border-bottom:1px solid var(--line);backdrop-filter:blur(8px);padding:12px 22px;display:flex;justify-content:space-between;gap:16px;align-items:center}
header h1{font-size:18px;margin:0}.shell{max-width:1480px;margin:0 auto;padding:18px}.grid{display:grid;grid-template-columns:repeat(12,1fr);gap:14px}.panel{grid-column:span 12;background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px;box-shadow:0 1px 2px rgba(16,24,40,.04)}
.half{grid-column:span 6}.third{grid-column:span 4}.quarter{grid-column:span 3}@media(max-width:900px){.half,.third,.quarter{grid-column:span 12}}
.kpi{font-size:26px;font-weight:750}.muted{color:var(--muted)}.badge{display:inline-flex;align-items:center;padding:3px 9px;border-radius:999px;background:var(--soft);color:var(--accent);font-size:12px;font-weight:700}.PASS{color:var(--ok)}.FAIL{color:var(--bad)}.UNKNOWN,.BLOCKED{color:var(--warn)}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top;text-align:left}th{background:#f8fafc}.scroll{overflow:auto;max-height:520px}.nav{display:flex;gap:10px;flex-wrap:wrap}.nav a{padding:5px 9px;border:1px solid var(--line);border-radius:7px;background:#fff}
pre{white-space:pre-wrap;overflow:auto;background:#101828;color:#e6edf7;border-radius:9px;padding:14px;font-size:13px}.feynman{border-left:4px solid #7f56d9;background:#f9f5ff;padding:12px 14px;border-radius:8px}.risk{border-left:4px solid var(--warn);background:#fff8eb;padding:12px 14px;border-radius:8px}
.graph{height:500px;border:1px solid var(--line);border-radius:10px;background:linear-gradient(#fff,#fbfcff);overflow:hidden}.graph svg{width:100%;height:100%}.node rect{fill:#fff;stroke:#98a2b3;stroke-width:1.2}.node text{font-size:12px;fill:#172033;pointer-events:none}.edge{stroke:#667085;stroke-width:1.3;fill:none;marker-end:url(#arrow)}.edge-label{font-size:10px;fill:#475467}.timeline{border-left:2px solid #d0d5dd;margin-left:8px;padding-left:16px}.event{position:relative;margin-bottom:14px}.event:before{content:"";position:absolute;width:10px;height:10px;border-radius:50%;background:#175cd3;left:-22px;top:7px}.event.blocking:before{background:#b42318}.source-comment{font-size:12px;color:#667085;border-top:1px dashed #d0d5dd;padding-top:8px;margin-top:10px}
button,input,select{font:inherit}button{cursor:pointer;border:1px solid #b2c3e2;border-radius:7px;background:#eef4ff;color:#1849a9;padding:6px 10px}.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.grow{flex:1}.hidden{display:none}
"""


def shell(title: str, body: str, *, nav: list[tuple[str, str]] | None = None, script: str = "") -> str:
    links = "".join(f'<a href="{escape(url)}">{escape(label)}</a>' for label, url in (nav or []))
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)}</title><style>{BASE_CSS}</style></head>
<body><header><h1>{escape(title)}</h1><div class="nav">{links}</div></header><main class="shell">{body}</main>
<script>{script}</script></body></html>"""


def status_class(value: str) -> str:
    value = (value or "UNKNOWN").upper()
    return value if value in {"PASS", "FAIL", "UNKNOWN", "BLOCKED"} else ""


def table(headers: list[str], rows: list[list[object]]) -> str:
    head = "".join(f"<th>{escape(str(h))}</th>" for h in headers)
    body = []
    for row in rows:
        body.append("<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in row) + "</tr>")
    return f"<div class='scroll'><table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>"


def graph_script(initial_payload: dict, *, live: bool = False) -> str:
    payload = json.dumps(initial_payload, ensure_ascii=False).replace("</", "<\\/")
    live_code = r"""
const es=new EventSource('/api/events/stream');
es.onmessage=(e)=>{try{const next=JSON.parse(e.data);window.PF_STATE=next;renderAll(next)}catch(err){console.error(err)}};
es.onerror=()=>setStatus('实时连接暂时中断，浏览器会自动重连');
""" if live else ""
    return r"""
window.PF_STATE = __PAYLOAD__;
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function setStatus(s){const el=document.getElementById('live-status');if(el)el.textContent=s}
function drawGraph(containerId, graph){
 const box=document.getElementById(containerId); if(!box||!graph)return; box.innerHTML='';
 const nodes=graph.nodes||[], edges=graph.edges||[]; const w=Math.max(900,box.clientWidth||900),h=Math.max(480,Math.ceil(nodes.length/6)*120);
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox',`0 0 ${w} ${h}`);
 svg.innerHTML='<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#667085"/></marker></defs>';
 const positions={}; const cols=Math.max(1,Math.min(6,Math.ceil(Math.sqrt(nodes.length||1))));
 nodes.forEach((n,i)=>{const row=Math.floor(i/cols),col=i%cols;positions[n.id]={x:40+col*(w-80)/cols,y:35+row*110};});
 edges.forEach(e=>{const a=positions[e.source],b=positions[e.target];if(!a||!b)return;const line=document.createElementNS(svg.namespaceURI,'path');line.setAttribute('class','edge');line.setAttribute('d',`M ${a.x+130} ${a.y+25} C ${(a.x+b.x)/2+60} ${a.y+25}, ${(a.x+b.x)/2+60} ${b.y+25}, ${b.x} ${b.y+25}`);svg.appendChild(line);if(e.label){const t=document.createElementNS(svg.namespaceURI,'text');t.setAttribute('class','edge-label');t.setAttribute('x',(a.x+b.x)/2+55);t.setAttribute('y',(a.y+b.y)/2+15);t.textContent=e.label;svg.appendChild(t)}});
 nodes.forEach(n=>{const p=positions[n.id];const g=document.createElementNS(svg.namespaceURI,'g');g.setAttribute('class','node');const r=document.createElementNS(svg.namespaceURI,'rect');r.setAttribute('x',p.x);r.setAttribute('y',p.y);r.setAttribute('rx','8');r.setAttribute('width','130');r.setAttribute('height','50');g.appendChild(r);const t=document.createElementNS(svg.namespaceURI,'text');t.setAttribute('x',p.x+65);t.setAttribute('y',p.y+20);t.setAttribute('text-anchor','middle');const lines=String(n.label||n.id).match(/.{1,18}/g)||[''];lines.slice(0,2).forEach((line,j)=>{const s=document.createElementNS(svg.namespaceURI,'tspan');s.setAttribute('x',p.x+65);s.setAttribute('dy',j?15:0);s.textContent=line;t.appendChild(s)});g.appendChild(t);g.onclick=()=>alert(`${n.kind||'node'}\n${n.label||n.id}\n${n.detail||''}`);svg.appendChild(g)});
 box.appendChild(svg)
}
function renderTimeline(events){const el=document.getElementById('timeline');if(!el)return;el.innerHTML=(events||[]).slice().reverse().map(x=>`<div class="event ${x.blocking?'blocking':''}"><b>${esc(x.event_type)}</b> <span class="badge">${esc(x.phase)}</span><div>${esc(x.message)}</div><small class="muted">${esc(x.created_at)} · ${esc(x.session_id||'')}</small></div>`).join('')||'<p class="muted">暂无事件</p>'}
function renderAll(s){
 setStatus(`revision ${s.task?.revision??'-'} · ${s.live?'实时':'静态'} · ${new Date().toLocaleTimeString()}`);
 const status=document.getElementById('task-status');if(status){status.textContent=s.snapshot?.status||s.task?.status||'UNKNOWN';status.className='kpi '+(s.snapshot?.status||'UNKNOWN')}
 const rev=document.getElementById('task-revision');if(rev)rev.textContent=s.task?.revision??'-';
 const conflicts=document.getElementById('conflict-count');if(conflicts)conflicts.textContent=(s.snapshot?.conflicts||[]).length;
 const unknown=document.getElementById('unknown-count');if(unknown)unknown.textContent=(s.snapshot?.blocking_unknowns||[]).length;
 renderTimeline(s.events);drawGraph('session-graph',s.graphs?.sessions);drawGraph('code-graph',s.graphs?.code);drawGraph('flow-graph',s.graphs?.flow);
}
renderAll(window.PF_STATE);
__LIVE__
""".replace("__PAYLOAD__", payload).replace("__LIVE__", live_code)
