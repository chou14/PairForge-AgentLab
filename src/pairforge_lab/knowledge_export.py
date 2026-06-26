from __future__ import annotations
from contextlib import closing
from html import escape
from pathlib import Path
import json,re
from .config import resolve_obsidian_path
from .court import court_report
from .graph_ui import build_snapshot
from .html_ui import graph_script,shell,table
from .mentor import generate_digest
from .utils import loads,new_id,utc_now
from .v10_schema import ensure_v10_schema
from .world_model import validate_world,world_mermaid

NAV=[('总览','index.html'),('Hermes','hermes.html'),('因果世界模型','causal.html'),('建模','modeling.html'),('开源工程','open-source.html'),('认知法庭','court.html'),('实验','experiments.html')]
def slug(v):return (re.sub(r'[^\w\u4e00-\u9fff-]+','-',v,flags=re.UNICODE).strip('-')[:70] or 'initiative')
def write(path,title,body,script=''):path.write_text(shell(title,body,nav=NAV,script=script),encoding='utf-8')
def comments(refs):
    safe=' | '.join(escape(x) for x in refs) or '暂无直接来源'
    return f"<div class='source-comment'>来源注释：{safe}</div><!-- PairForge refs: {safe} -->"
def card_sections(cards,domain):
    selected=[c for c in cards if c['domain']==domain]
    return ''.join(f"<section class='panel'><h2>{escape(c['title'])}</h2><pre>{escape(c['content'])}</pre><p>Confidence: <code>{escape(c['confidence'])}</code></p>{comments(loads(c['source_refs'],[]))}</section>" for c in selected) or "<section class='panel'><p class='UNKNOWN'>尚无知识卡。</p></section>"
def court_html(cases):
    rows=[[c['id'],c['status'],c.get('verdict') or 'UNKNOWN',c.get('confidence') or '-',c['question']] for c in cases]
    parts=[f"<section class='panel'><h2>案件</h2>{table(['Case','状态','裁决','置信度','问题'],rows) if rows else '<p>尚未召开。</p>'}</section>"]
    for c in cases:
        for o in c.get('opinions',[]):parts.append(f"<section class='panel'><h3>{escape(o['role'])}</h3><p>{escape(o['position'])}</p><p><b>建议：</b>{escape(o['recommendation'])}</p><pre>{escape(json.dumps({'evidence':o['evidence'],'risks':o['risks'],'unknowns':o['unknowns']},ensure_ascii=False,indent=2))}</pre></section>")
    return '<div class="grid">'+''.join(parts)+'</div>'

def export_knowledge(store,initiative_id,*,export_dir=None):
    ensure_v10_schema(store);generate_digest(store,initiative_id);snapshot=build_snapshot(store,initiative_id);initiative=snapshot['initiative'];base=export_dir or resolve_obsidian_path(store);target=base/f"{initiative_id}-{slug(initiative['title'])}";target.mkdir(parents=True,exist_ok=True)
    cards=[dict(r) for r in store.cards(initiative_id)];world=validate_world(store,initiative_id);cases=court_report(store,initiative_id)
    index=f"""<div class='grid'><section class='panel'><h2>{escape(initiative['title'])}</h2><p>{escape(initiative['goal'])}</p><div class='feynman'><b>费曼教授：</b>这里不是把模型输出存档，而是把每次探索变成可反驳的假设、可干预的因果边、可执行的实验和可复用的 Harness 设计课。</div></section><section class='panel half'><h2>因果图</h2><div id='code-graph' class='graph'></div></section><section class='panel half'><h2>多 Agent 责任图</h2><div id='session-graph' class='graph'></div></section></div>"""
    write(target/'index.html',f"AgentLab 知识库 — {initiative['title']}",index,graph_script({**snapshot,'task':{'revision':initiative['revision'],'status':initiative['status']},'graphs':{'sessions':snapshot['graphs']['sessions'],'code':snapshot['graphs']['causal'],'flow':snapshot['graphs']['hypotheses']}}, live=False))
    write(target/'hermes.html',f"Hermes 费曼课 — {initiative['title']}",'<div class="grid">'+card_sections(cards,'hermes')+"<section class='panel'><div class='feynman'><b>一句话：</b>Context 是本轮桌面，Memory 是长期笔记，Skill 是可复用实验步骤，Tool 是能影响环境的仪器。四者混成一锅粥，会造成记忆污染和权限失控。</div></section></div>")
    causal=f"<div class='grid'><section class='panel'><h2>世界模型健康</h2><pre>{escape(json.dumps(world,ensure_ascii=False,indent=2))}</pre></section>{card_sections(cards,'causal')}<section class='panel'><div class='feynman'><b>因果小白版：</b>A 和 B 一起出现只是相关；只有主动改变 A、控制混杂因素，并观察 B 是否按机制重复变化，才有资格把箭头画成 causes。</div></section></div>"
    write(target/'causal.html',f"因果世界模型 — {initiative['title']}",causal)
    write(target/'modeling.html',f"建模课 — {initiative['title']}",'<div class="grid">'+card_sections(cards,'modeling')+"<section class='panel'><div class='feynman'>模型像地图：必须比现实简单才能用，但也必须写清楚删掉了什么，否则你会把地图上的空白误当现实不存在。</div></section></div>")
    write(target/'open-source.html',f"开源工程思想 — {initiative['title']}",'<div class="grid">'+card_sections(cards,'open_source_engineering')+"<section class='panel'><div class='feynman'>不要只搬轮子。问四件事：它保护哪个变化点？边界在哪里？失败怎么隔离？不用它的代价是什么？</div></section></div>")
    write(target/'court.html',f"认知法庭 — {initiative['title']}",court_html(cases))
    exp_rows=[[e['id'],e['status'],e['intervention'],e['predicted_outcome'],e['falsifier'],e['observed_outcome']] for e in snapshot['experiments']]
    experiments_body=table(['ID','状态','干预','预测','证伪条件','观察'],exp_rows) if exp_rows else '<p class="UNKNOWN">暂无实验。</p>'
    write(target/'experiments.html',f"实验账本 — {initiative['title']}",f"<div class='grid'><section class='panel'>{experiments_body}</section></div>")
    quiz=store.meta/'initiatives'/initiative_id/'knowledge'/'QUIZ.md'
    if quiz.exists():write(target/'quiz.html',f"自测 — {initiative['title']}",'<pre>'+escape(quiz.read_text(encoding='utf-8'))+'</pre>')
    export_id=new_id('export')
    with closing(store.connect()) as conn:
        conn.execute("INSERT INTO knowledge_exports(id,initiative_id,export_dir,format,status,created_at,metadata_json) VALUES(?,?,?,?,?,?,?)",(export_id,initiative_id,str(target),'html','PASS',utc_now(),json.dumps({'files':[p.name for p in target.glob('*.html')]},ensure_ascii=False)));conn.commit()
    return {'export_id':export_id,'status':'PASS','target':str(target),'index':str(target/'index.html'),'files':sorted(str(p) for p in target.glob('*.html'))}
