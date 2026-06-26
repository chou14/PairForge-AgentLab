from __future__ import annotations
from contextlib import closing
from pathlib import Path
import json
from .court import court_report
from .graph_ui import build_snapshot
from .html_ui import shell
from .utils import utc_now
from .v10_schema import ensure_v10_schema

def export_blackbox(store,initiative_id,output_dir=None):
    ensure_v10_schema(store);output_dir=output_dir or store.meta/'initiatives'/initiative_id/'blackbox';output_dir.mkdir(parents=True,exist_ok=True);snapshot=build_snapshot(store,initiative_id);cases=court_report(store,initiative_id)
    with closing(store.connect()) as conn:
        codex=[dict(r) for r in conn.execute("SELECT * FROM codex_runs WHERE initiative_id=? ORDER BY started_at",(initiative_id,)).fetchall()];traces=[dict(r) for r in conn.execute("SELECT * FROM trace_runs WHERE initiative_id=? ORDER BY started_at",(initiative_id,)).fetchall()]
    bundle={'format':'pairforge-agentlab-blackbox-v10','generated_at':utc_now(),'snapshot':snapshot,'court':cases,'codex_runs':codex,'traces':traces};json_path=output_dir/'blackbox.json';json_path.write_text(json.dumps(bundle,ensure_ascii=False,indent=2),encoding='utf-8')
    timeline=[]
    for x in snapshot['events']:timeline.append({'ts':x['created_at'],'kind':'event','payload':x})
    for x in snapshot['hypotheses']:timeline.append({'ts':x['created_at'],'kind':'hypothesis','payload':x})
    for x in snapshot['experiments']:timeline.append({'ts':x['created_at'],'kind':'experiment','payload':x})
    for x in codex:
        timeline.append({'ts':x['started_at'],'kind':'codex:start','payload':x})
        if x.get('ended_at'):timeline.append({'ts':x['ended_at'],'kind':'codex:end','payload':x})
    timeline.sort(key=lambda x:(x['ts'],x['kind']));jsonl=output_dir/'timeline.jsonl';jsonl.write_text('\n'.join(json.dumps(x,ensure_ascii=False) for x in timeline)+'\n',encoding='utf-8')
    payload=json.dumps(timeline,ensure_ascii=False).replace('</','<\\/');body="""<div class='grid'><section class='panel'><h2>认知事故回放</h2><input id='s' type='range' min='0' value='0' style='width:100%'><div class='row'><button id='p'>◀</button><button id='a'>▶ 播放</button><button id='n'>▶</button><span id='pos' class='badge'></span></div></section><section class='panel half'><h2>帧</h2><pre id='frame'></pre></section><section class='panel half'><h2>累计类型</h2><pre id='sum'></pre></section><section class='panel'><div class='feynman'>回放的目标不是偷窥模型思维，而是发现：哪个假设先出现、谁把它当事实、哪个实验本可提前证伪、哪个工具结果被忽略。</div></section></div>"""
    script="""const xs=__X__;let i=0,t=null,s=document.getElementById('s');s.max=Math.max(0,xs.length-1);function r(){if(!xs.length){frame.textContent='empty';return}i=Math.max(0,Math.min(i,xs.length-1));s.value=i;pos.textContent=`${i+1}/${xs.length}`;frame.textContent=JSON.stringify(xs[i],null,2);let c={};xs.slice(0,i+1).forEach(x=>c[x.kind]=(c[x.kind]||0)+1);sum.textContent=JSON.stringify(c,null,2)}s.oninput=()=>{i=+s.value;r()};p.onclick=()=>{i--;r()};n.onclick=()=>{i++;r()};a.onclick=()=>{if(t){clearInterval(t);t=null;return}t=setInterval(()=>{if(i>=xs.length-1){clearInterval(t);t=null}else{i++;r()}},800)};r();""".replace('__X__',payload)
    html=output_dir/'replay.html';html.write_text(shell(f"AgentLab Blackbox — {snapshot['initiative']['title']}",body,script=script),encoding='utf-8')
    return {'status':'PASS','json':str(json_path),'timeline':str(jsonl),'html':str(html),'frames':len(timeline)}
