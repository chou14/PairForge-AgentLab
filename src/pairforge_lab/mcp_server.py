from __future__ import annotations
from pathlib import Path
import json,sys,traceback
from .blackbox import export_blackbox
from .config import set_config
from .court import convene_court
from .graph_ui import export_dashboard
from .knowledge_export import export_knowledge
from .project_inspector import inspect_roots
from .reports import generate_analysis_markdown,generate_brief
from .storage import LabStore
from .world_model import design_experiment,validate_world

PROTOCOL_VERSION='2025-11-25'
def tool(name,description,props,required=None):return {'name':name,'description':description,'inputSchema':{'type':'object','properties':props,'required':required or [],'additionalProperties':False}}
TOOLS=[
 tool('pairforge_lab_initiative_create','Create a shared research/engineering initiative.',{'title':{'type':'string'},'goal':{'type':'string'}},['title','goal']),
 tool('pairforge_lab_project_attach','Attach a Hermes/harness/code root.',{'initiative_id':{'type':'string'},'label':{'type':'string'},'path':{'type':'string'}},['initiative_id','label','path']),
 tool('pairforge_lab_project_analyze','Inspect skills, agents, tools, memory, patterns and code.',{'initiative_id':{'type':'string'}},['initiative_id']),
 tool('pairforge_lab_session_open','Open a role session.',{'initiative_id':{'type':'string'},'agent':{'type':'string'},'role':{'type':'string'}},['initiative_id','agent','role']),
 tool('pairforge_lab_event_add','Append observation/claim/correction/action/unknown.',{'initiative_id':{'type':'string'},'session_id':{'type':'string'},'event_type':{'type':'string'},'phase':{'type':'string'},'message':{'type':'string'},'claim_key':{'type':'string'},'claim_value':{'type':'string'},'supersedes_event_id':{'type':'string'},'blocking':{'type':'boolean'}},['initiative_id','session_id','event_type','phase','message']),
 tool('pairforge_lab_hypothesis_add','Add a falsifiable hypothesis.',{'initiative_id':{'type':'string'},'session_id':{'type':'string'},'statement':{'type':'string'},'confidence':{'type':'number'},'evidence':{'type':'string'}},['initiative_id','statement','confidence']),
 tool('pairforge_lab_world_add_node','Add causal variable.',{'initiative_id':{'type':'string'},'name':{'type':'string'},'kind':{'type':'string'},'description':{'type':'string'}},['initiative_id','name','kind']),
 tool('pairforge_lab_world_add_edge','Add causal/mechanistic relation.',{'initiative_id':{'type':'string'},'source':{'type':'string'},'target':{'type':'string'},'relation':{'type':'string'},'confidence':{'type':'number'},'mechanism':{'type':'string'},'evidence':{'type':'string'}},['initiative_id','source','target','relation','confidence','mechanism']),
 tool('pairforge_lab_experiment_design','Design a discriminating intervention for a causal edge.',{'initiative_id':{'type':'string'},'edge_id':{'type':'string'},'hypothesis_id':{'type':'string'}},['initiative_id','edge_id']),
 tool('pairforge_lab_court_convene','Run Codex multi-agent cognitive court.',{'initiative_id':{'type':'string'},'session_id':{'type':'string'},'question':{'type':'string'},'cwd':{'type':'string'},'roles':{'type':'array','items':{'type':'string'}},'dry_run':{'type':'boolean'}},['initiative_id','question','cwd']),
 tool('pairforge_lab_dashboard_export','Export graph cockpit.',{'initiative_id':{'type':'string'}},['initiative_id']),
 tool('pairforge_lab_knowledge_export','Export Hermes/causal/modeling/open-source Feynman HTML to Obsidian.',{'initiative_id':{'type':'string'},'export_dir':{'type':'string'}},['initiative_id']),
 tool('pairforge_lab_blackbox_export','Export cognitive accident replay.',{'initiative_id':{'type':'string'}},['initiative_id']),
 tool('pairforge_lab_config_set','Set persistent config such as obsidian_path.',{'key':{'type':'string'},'value':{'type':'string'}},['key','value']),
]
def text(v):return {'content':[{'type':'text','text':json.dumps(v,ensure_ascii=False,indent=2)}]}
def call(store,name,a):
    if name=='pairforge_lab_initiative_create':return text({'initiative_id':store.create_initiative(a['title'],a['goal'])})
    if name=='pairforge_lab_project_attach':return text({'root_id':store.attach_root(a['initiative_id'],Path(a['path']),a['label'])})
    if name=='pairforge_lab_project_analyze':
        out=inspect_roots(store,a['initiative_id']);reports=generate_analysis_markdown(store,a['initiative_id']);return text({'routes':[x['detection'] for x in out],'reports':[str(p) for p in reports]})
    if name=='pairforge_lab_session_open':
        sid=store.open_session(a['initiative_id'],a['agent'],a['role']);return text({'session_id':sid,'brief':str(generate_brief(store,a['initiative_id'],sid))})
    if name=='pairforge_lab_event_add':return text({'event_id':store.add_event(a['initiative_id'],a['session_id'],a['event_type'],a['phase'],a['message'],claim_key=a.get('claim_key'),claim_value=a.get('claim_value'),supersedes_event_id=a.get('supersedes_event_id'),blocking=bool(a.get('blocking',False)))})
    if name=='pairforge_lab_hypothesis_add':return text({'hypothesis_id':store.add_hypothesis(a['initiative_id'],a.get('session_id'),a['statement'],float(a['confidence']),a.get('evidence',''))})
    if name=='pairforge_lab_world_add_node':return text({'node_id':store.add_node(a['initiative_id'],a['name'],a['kind'],a.get('description',''))})
    if name=='pairforge_lab_world_add_edge':return text({'edge_id':store.add_edge(a['initiative_id'],a['source'],a['target'],a['relation'],float(a['confidence']),a['mechanism'],a.get('evidence',''))})
    if name=='pairforge_lab_experiment_design':return text(design_experiment(store,a['initiative_id'],a['edge_id'],a.get('hypothesis_id')))
    if name=='pairforge_lab_court_convene':return text(convene_court(store,initiative_id=a['initiative_id'],session_id=a.get('session_id'),question=a['question'],cwd=Path(a['cwd']),roles=a.get('roles'),dry_run=bool(a.get('dry_run',False))))
    if name=='pairforge_lab_dashboard_export':return text({'path':str(export_dashboard(store,a['initiative_id']))})
    if name=='pairforge_lab_knowledge_export':return text(export_knowledge(store,a['initiative_id'],export_dir=Path(a['export_dir']) if a.get('export_dir') else None))
    if name=='pairforge_lab_blackbox_export':return text(export_blackbox(store,a['initiative_id']))
    if name=='pairforge_lab_config_set':set_config(store,a['key'],a['value']);return text({'status':'PASS'})
    raise ValueError(name)
class MCPServer:
    def __init__(self,workspace):self.store=LabStore(workspace);self.store.initialize()
    def respond(self,r):
        m=r.get('method');i=r.get('id')
        if m=='initialize':return {'jsonrpc':'2.0','id':i,'result':{'protocolVersion':PROTOCOL_VERSION,'capabilities':{'tools':{'listChanged':False},'resources':{'subscribe':False,'listChanged':False}},'serverInfo':{'name':'PairForge-AgentLab','version':'10.0.0'},'instructions':'Externalize hypotheses, causal models, experiments, court opinions, knowledge and replay.'}}
        if m=='notifications/initialized':return None
        if m=='ping':return {'jsonrpc':'2.0','id':i,'result':{}}
        if m=='tools/list':return {'jsonrpc':'2.0','id':i,'result':{'tools':TOOLS}}
        if m=='tools/call':
            p=r.get('params',{})
            try:return {'jsonrpc':'2.0','id':i,'result':call(self.store,p['name'],p.get('arguments',{}))}
            except Exception as e:return {'jsonrpc':'2.0','id':i,'result':{'isError':True,'content':[{'type':'text','text':f'{type(e).__name__}: {e}'}]}}
        if m=='resources/list':return {'jsonrpc':'2.0','id':i,'result':{'resources':[{'uri':f"pairforge-lab://initiative/{x['id']}",'name':x['title'],'mimeType':'application/json'} for x in self.store.list_initiatives()]}}
        if m=='resources/read':
            uri=r.get('params',{}).get('uri','')
            if uri.startswith('pairforge-lab://initiative/'):
                iid=uri.rsplit('/',1)[-1];from .graph_ui import build_snapshot;return {'jsonrpc':'2.0','id':i,'result':{'contents':[{'uri':uri,'mimeType':'application/json','text':json.dumps(build_snapshot(self.store,iid),ensure_ascii=False,indent=2)}]}}
        return {'jsonrpc':'2.0','id':i,'error':{'code':-32601,'message':f'Method not found: {m}'}}
    def run(self):
        for line in sys.stdin:
            if not line.strip():continue
            try:
                res=self.respond(json.loads(line));
                if res is not None:sys.stdout.write(json.dumps(res,ensure_ascii=False,separators=(',',':'))+'\n');sys.stdout.flush()
            except Exception as e:traceback.print_exc(file=sys.stderr);sys.stdout.write(json.dumps({'jsonrpc':'2.0','id':None,'error':{'code':-32603,'message':str(e)}})+'\n');sys.stdout.flush()
def run_mcp(workspace):MCPServer(workspace).run()
