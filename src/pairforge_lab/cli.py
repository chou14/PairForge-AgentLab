from __future__ import annotations
import argparse,json,sys
from pathlib import Path
from .blackbox import export_blackbox
from .codex_exec import codex_doctor,run_codex
from .config import load_config,set_config
from .court import convene_court,court_report
from .demo import create_demo
from .graph_ui import export_dashboard,serve_dashboard
from .hermes_adapter import export_hermes_bundle
from .integrations import bootstrap,create_packet,ingest
from .java_ast import write_java_ast
from .knowledge_export import export_knowledge
from .mcp_server import run_mcp
from .mentor import generate_digest
from .project_inspector import detect_route,inspect_roots
from .reconcile import reconcile_initiative
from .reports import generate_analysis_markdown,generate_brief,generate_dashboard
from .storage import LabStore
from .v10_schema import ensure_v10_schema
from .vue_trace import generate_vue_plugin,run_vue_trace
from .world_model import causal_paths,design_experiment,validate_world,world_mermaid
from .trace_executor import run_traced
from .feedback_latency import LatencyTracker

def store_for(args):
    s=LabStore(Path(args.workspace));s.initialize();ensure_v10_schema(s);return s

def parser():
    p=argparse.ArgumentParser(prog='pairforge-lab',description='PairForge-AgentLab: Hermes/harness causal research control plane.')
    p.add_argument('--workspace',default='.')
    sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('init');sub.add_parser('doctor');sub.add_parser('demo')
    execp=sub.add_parser('exec')
    execp.add_argument('--cmd',required=True)
    execp.add_argument('--cwd',required=True)
    execp.add_argument('--out',required=True)
    cfg=sub.add_parser('config');cs=cfg.add_subparsers(dest='config_command',required=True);cs.add_parser('show');cset=cs.add_parser('set');cset.add_argument('--key',required=True);cset.add_argument('--value',required=True)
    initiative=sub.add_parser('initiative');isub=initiative.add_subparsers(dest='initiative_command',required=True);ic=isub.add_parser('create');ic.add_argument('--title',required=True);ic.add_argument('--goal',required=True);isub.add_parser('list')
    project=sub.add_parser('project');ps=project.add_subparsers(dest='project_command',required=True);pa=ps.add_parser('attach');pa.add_argument('--initiative',required=True);pa.add_argument('--path',required=True);pa.add_argument('--label',required=True);pd=ps.add_parser('detect');pd.add_argument('--path',required=True);pan=ps.add_parser('analyze');pan.add_argument('--initiative',required=True)
    session=sub.add_parser('session');ss=session.add_subparsers(dest='session_command',required=True);so=ss.add_parser('open');so.add_argument('--initiative',required=True);so.add_argument('--agent',required=True);so.add_argument('--role',required=True);sy=ss.add_parser('sync');sy.add_argument('--initiative',required=True);sy.add_argument('--session',required=True);sb=ss.add_parser('brief');sb.add_argument('--initiative',required=True);sb.add_argument('--session',required=True);sbo=ss.add_parser('bootstrap');sbo.add_argument('--initiative',required=True);sbo.add_argument('--session',required=True)
    event=sub.add_parser('event');es=event.add_subparsers(dest='event_command',required=True);ea=es.add_parser('add')
    for f in ('initiative','session','type','phase','message'):ea.add_argument(f'--{f}',required=True)
    ea.add_argument('--claim-key');ea.add_argument('--claim-value');ea.add_argument('--confidence',type=float,default=1.0);ea.add_argument('--evidence-ref');ea.add_argument('--supersedes');ea.add_argument('--blocking',action='store_true')
    dg=sub.add_parser('delegate');dg.add_argument('--initiative',required=True);dg.add_argument('--from-session');dg.add_argument('--to-session',required=True);dg.add_argument('--objective',required=True);dg.add_argument('--authority',required=True)
    hyp=sub.add_parser('hypothesis');hs=hyp.add_subparsers(dest='hypothesis_command',required=True);ha=hs.add_parser('add');ha.add_argument('--initiative',required=True);ha.add_argument('--session');ha.add_argument('--statement',required=True);ha.add_argument('--confidence',type=float,required=True);ha.add_argument('--evidence',default='');ha.add_argument('--supersedes');hl=hs.add_parser('list');hl.add_argument('--initiative',required=True)
    world=sub.add_parser('world');ws=world.add_subparsers(dest='world_command',required=True);wn=ws.add_parser('add-node');wn.add_argument('--initiative',required=True);wn.add_argument('--name',required=True);wn.add_argument('--kind',required=True);wn.add_argument('--description',default='');we=ws.add_parser('add-edge');we.add_argument('--initiative',required=True);we.add_argument('--source',required=True);we.add_argument('--target',required=True);we.add_argument('--relation',required=True);we.add_argument('--confidence',type=float,required=True);we.add_argument('--mechanism',required=True);we.add_argument('--evidence',default='');wv=ws.add_parser('validate');wv.add_argument('--initiative',required=True);wshow=ws.add_parser('show');wshow.add_argument('--initiative',required=True);wp=ws.add_parser('paths');wp.add_argument('--initiative',required=True);wp.add_argument('--source',required=True);wp.add_argument('--target',required=True)
    exp=sub.add_parser('experiment');xs=exp.add_subparsers(dest='experiment_command',required=True);xd=xs.add_parser('design');xd.add_argument('--initiative',required=True);xd.add_argument('--edge',required=True);xd.add_argument('--hypothesis');xr=xs.add_parser('record');xr.add_argument('--experiment',required=True);xr.add_argument('--outcome',required=True);xr.add_argument('--status',choices=['SUPPORTED','FALSIFIED','INCONCLUSIVE'],required=True)
    rec=sub.add_parser('reconcile');rec.add_argument('--initiative',required=True)
    dash=sub.add_parser('dashboard');ds=dash.add_subparsers(dest='dashboard_command',required=True);de=ds.add_parser('export');de.add_argument('--initiative',required=True);de.add_argument('--output');dv=ds.add_parser('serve');dv.add_argument('--initiative',required=True);dv.add_argument('--host',default='127.0.0.1');dv.add_argument('--port',type=int,default=8766);dm=ds.add_parser('markdown');dm.add_argument('--initiative',required=True)
    mentor=sub.add_parser('mentor');ms=mentor.add_subparsers(dest='mentor_command',required=True);md=ms.add_parser('digest');md.add_argument('--initiative',required=True);md.add_argument('--html',action='store_true');md.add_argument('--export-dir')
    knowledge=sub.add_parser('knowledge');ks=knowledge.add_subparsers(dest='knowledge_command',required=True);ke=ks.add_parser('export');ke.add_argument('--initiative',required=True);ke.add_argument('--export-dir')
    hermes=sub.add_parser('hermes');hms=hermes.add_subparsers(dest='hermes_command',required=True);he=hms.add_parser('export');he.add_argument('--initiative',required=True);he.add_argument('--output',required=True)
    ast=sub.add_parser('ast');ats=ast.add_subparsers(dest='ast_command',required=True);aj=ats.add_parser('java');aj.add_argument('--path',required=True);aj.add_argument('--output');aj.add_argument('--max-files',type=int,default=500)
    trace=sub.add_parser('trace');trs=trace.add_subparsers(dest='trace_command',required=True);tv=trs.add_parser('vue');tv.add_argument('--url',required=True);tv.add_argument('--initiative');tv.add_argument('--session');tv.add_argument('--actions');tv.add_argument('--duration-ms',type=int,default=1200);tv.add_argument('--browser-executable');tv.add_argument('--headed',action='store_true');tvg=trs.add_parser('vue-plugin');tvg.add_argument('--output',required=True)
    codex=sub.add_parser('codex');cxs=codex.add_subparsers(dest='codex_command',required=True);cxs.add_parser('doctor');cxe=cxs.add_parser('exec');cxe.add_argument('--initiative',required=True);cxe.add_argument('--session');cxe.add_argument('--role',default='explorer');cxe.add_argument('--prompt');cxe.add_argument('--prompt-file');cxe.add_argument('--cwd',required=True);cxe.add_argument('--sandbox',choices=['read-only','workspace-write','danger-full-access'],default='read-only');cxe.add_argument('--model');cxe.add_argument('--timeout',type=int,default=1800);cxe.add_argument('--dry-run',action='store_true')
    court=sub.add_parser('court');cos=court.add_subparsers(dest='court_command',required=True);cc=cos.add_parser('convene');cc.add_argument('--initiative',required=True);cc.add_argument('--session');cc.add_argument('--question',required=True);cc.add_argument('--cwd',required=True);cc.add_argument('--role',action='append');cc.add_argument('--model');cc.add_argument('--timeout',type=int,default=1800);cc.add_argument('--dry-run',action='store_true');cr=cos.add_parser('report');cr.add_argument('--initiative',required=True)
    bb=sub.add_parser('blackbox');bbs=bb.add_subparsers(dest='blackbox_command',required=True);bbe=bbs.add_parser('export');bbe.add_argument('--initiative',required=True);bbe.add_argument('--output-dir')
    mcp=sub.add_parser('mcp');mcps=mcp.add_subparsers(dest='mcp_command',required=True);mcps.add_parser('serve')
    inbox=sub.add_parser('inbox');ins=inbox.add_subparsers(dest='inbox_command',required=True);it=ins.add_parser('template');it.add_argument('--initiative',required=True);it.add_argument('--session',required=True);ins.add_parser('ingest')
    return p

def main(argv=None):
    a=parser().parse_args(argv);s=store_for(a)
    if a.command=='init':print(f'Initialized: {s.meta}');return 0
    if a.command=='doctor':print(json.dumps({'version':'10.0.0','python':sys.version.split()[0],'workspace':str(s.workspace),'config':load_config(s),'codex':codex_doctor(s),'tree_sitter_java':imp('tree_sitter_java'),'playwright':imp('playwright')},ensure_ascii=False,indent=2));return 0
    if a.command=="exec":print(run_traced(a.cmd,a.cwd,a.out));return 0
    if a.command=='demo':print(json.dumps(create_demo(s.workspace),ensure_ascii=False,indent=2));return 0
    if a.command=='config':
        if a.config_command=='show':print(json.dumps(load_config(s),ensure_ascii=False,indent=2))
        else:set_config(s,a.key,a.value);print('PASS')
        return 0
    if a.command=='initiative':
        if a.initiative_command=='create':print(s.create_initiative(a.title,a.goal))
        else:
            for x in s.list_initiatives():print(f"{x['id']}\t{x['status']}\t{x['title']}\trev={x['revision']}")
        return 0
    if a.command=='project':
        if a.project_command=='attach':print(s.attach_root(a.initiative,Path(a.path),a.label))
        elif a.project_command=='detect':print(json.dumps(detect_route(Path(a.path)),ensure_ascii=False,indent=2))
        else:
            out=inspect_roots(s,a.initiative);reports=generate_analysis_markdown(s,a.initiative);print(json.dumps({'routes':[x['detection'] for x in out],'reports':[str(p) for p in reports]},ensure_ascii=False,indent=2))
        return 0
    if a.command=='session':
        if a.session_command=='open':sid=s.open_session(a.initiative,a.agent,a.role);generate_brief(s,a.initiative,sid);print(sid)
        elif a.session_command=='sync':print(f"SYNCED revision={s.sync_session(a.initiative,a.session)}")
        elif a.session_command=='brief':print(generate_brief(s,a.initiative,a.session))
        else:print(bootstrap(s,a.initiative,a.session))
        return 0
    if a.command=='event':print(s.add_event(a.initiative,a.session,a.type,a.phase,a.message,claim_key=a.claim_key,claim_value=a.claim_value,confidence=a.confidence,evidence_ref=a.evidence_ref,supersedes_event_id=a.supersedes,blocking=a.blocking));return 0
    if a.command=='delegate':print(s.delegate(a.initiative,a.from_session,a.to_session,a.objective,a.authority));return 0
    if a.command=='hypothesis':
        if a.hypothesis_command=='add':print(s.add_hypothesis(a.initiative,a.session,a.statement,a.confidence,a.evidence,a.supersedes))
        else:
            for x in s.hypotheses(a.initiative):print(f"{x['id']}\t{x['status']}\tconf={x['confidence']:.2f}\t{x['statement']}")
        return 0
    if a.command=='world':
        if a.world_command=='add-node':print(s.add_node(a.initiative,a.name,a.kind,a.description))
        elif a.world_command=='add-edge':print(s.add_edge(a.initiative,a.source,a.target,a.relation,a.confidence,a.mechanism,a.evidence))
        elif a.world_command=='validate':print(json.dumps(validate_world(s,a.initiative),ensure_ascii=False,indent=2))
        elif a.world_command=='show':print(world_mermaid(s,a.initiative))
        else:print(json.dumps(causal_paths(s,a.initiative,a.source,a.target),ensure_ascii=False,indent=2))
        return 0
    if a.command=='experiment':
        if a.experiment_command=='design':print(json.dumps(design_experiment(s,a.initiative,a.edge,a.hypothesis),ensure_ascii=False,indent=2))
        else:s.record_experiment(a.experiment,a.outcome,a.status);print('RECORDED')
        return 0
    if a.command=='reconcile':print(json.dumps(reconcile_initiative(s,a.initiative),ensure_ascii=False,indent=2));return 0
    if a.command=='dashboard':
        if a.dashboard_command=='export':print(export_dashboard(s,a.initiative,Path(a.output) if a.output else None))
        elif a.dashboard_command=='serve':serve_dashboard(s,a.initiative,a.host,a.port)
        else:print(generate_dashboard(s,a.initiative))
        return 0
    if a.command=='mentor':
        r=generate_digest(s,a.initiative)
        if a.html:r['knowledge_export']=export_knowledge(s,a.initiative,export_dir=Path(a.export_dir) if a.export_dir else None)
        print(json.dumps(r,ensure_ascii=False,indent=2));return 0
    if a.command=='knowledge':print(json.dumps(export_knowledge(s,a.initiative,export_dir=Path(a.export_dir) if a.export_dir else None),ensure_ascii=False,indent=2));return 0
    if a.command=='hermes':print(json.dumps(export_hermes_bundle(s,a.initiative,Path(a.output)),ensure_ascii=False,indent=2));return 0
    if a.command=='ast':print(write_java_ast(Path(a.path),Path(a.output) if a.output else s.meta/'ast'/'java-ast.json',max_files=a.max_files));return 0
    if a.command=='trace':
        if a.trace_command=='vue-plugin':print(generate_vue_plugin(Path(a.output)))
        else:print(json.dumps(run_vue_trace(s,url=a.url,initiative_id=a.initiative,session_id=a.session,actions_path=Path(a.actions) if a.actions else None,duration_ms=a.duration_ms,browser_executable=a.browser_executable,headed=a.headed),ensure_ascii=False,indent=2))
        return 0
    if a.command=='codex':
        if a.codex_command=='doctor':print(json.dumps(codex_doctor(s),ensure_ascii=False,indent=2))
        else:
            prompt=a.prompt or (Path(a.prompt_file).read_text(encoding='utf-8') if a.prompt_file else '')
            if not prompt:raise ValueError('--prompt or --prompt-file required')
            print(json.dumps(run_codex(s,initiative_id=a.initiative,session_id=a.session,role=a.role,prompt=prompt,cwd=Path(a.cwd),sandbox=a.sandbox,model=a.model,timeout=a.timeout,dry_run=a.dry_run),ensure_ascii=False,indent=2))
        return 0
    if a.command=='court':
        if a.court_command=='report':print(json.dumps(court_report(s,a.initiative),ensure_ascii=False,indent=2))
        else:print(json.dumps(convene_court(s,initiative_id=a.initiative,session_id=a.session,question=a.question,cwd=Path(a.cwd),roles=a.role,model=a.model,dry_run=a.dry_run,timeout=a.timeout),ensure_ascii=False,indent=2))
        return 0
    if a.command=='blackbox':print(json.dumps(export_blackbox(s,a.initiative,Path(a.output_dir) if a.output_dir else None),ensure_ascii=False,indent=2));return 0
    if a.command=='mcp':run_mcp(Path(a.workspace));return 0
    if a.command=='inbox':
        if a.inbox_command=='template':print(create_packet(s,a.initiative,a.session))
        else:print(json.dumps(ingest(s),ensure_ascii=False,indent=2))
        return 0
    return 1

def imp(name):
    try:mod=__import__(name);return {'status':'PASS','version':getattr(mod,'__version__','installed')}
    except Exception as e:return {'status':'FAIL','detail':str(e)}
if __name__=='__main__':raise SystemExit(main())
