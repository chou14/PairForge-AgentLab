from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pairforge_lab.blackbox import export_blackbox
from pairforge_lab.codex_exec import run_codex
from pairforge_lab.court import convene_court
from pairforge_lab.graph_ui import export_dashboard
from pairforge_lab.java_ast import scan_java_project
from pairforge_lab.knowledge_export import export_knowledge
from pairforge_lab.mcp_server import MCPServer
from pairforge_lab.storage import LabStore
from pairforge_lab.vue_trace import TRACE_INIT_SCRIPT, generate_vue_plugin


class AgentLabV10Tests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.workspace=Path(self.temp.name);self.store=LabStore(self.workspace);self.store.initialize()
        self.root=self.workspace/'harness';(self.root/'skills/demo').mkdir(parents=True);(self.root/'skills/demo/SKILL.md').write_text('# skill',encoding='utf-8')
        source=self.root/'src';source.mkdir();(source/'Agent.java').write_text('class Agent { void run(){ if(true){ tool.call(); } } Tool tool; } class Tool { void call(){} }',encoding='utf-8')
        self.iid=self.store.create_initiative('Hermes harness reliability','Build a causal, observable agent harness')
        self.store.attach_root(self.iid,self.root,'harness')
        self.sid=self.store.open_session(self.iid,'codex','modeler')
        self.hid=self.store.add_hypothesis(self.iid,self.sid,'Better eval evidence reduces false confidence',0.6,'initial observation')
        a=self.store.add_node(self.iid,'Evaluation evidence','intervention','quality of evaluation evidence')
        b=self.store.add_node(self.iid,'False confidence','outcome','unsupported confidence')
        self.edge=self.store.add_edge(self.iid,a,b,'inhibits',0.65,'better tests expose unsupported claims','pilot evidence')
    def tearDown(self):self.temp.cleanup()
    def test_java_ast_and_vue_instrumentation(self):
        ast=scan_java_project(self.root);self.assertEqual(ast['parser'],'tree-sitter-java');self.assertIn('IfStatement',{n['kind'] for n in ast['nodes']})
        self.assertIn('__VUE_DEVTOOLS_GLOBAL_HOOK__',TRACE_INIT_SCRIPT);plugin=generate_vue_plugin(self.workspace/'trace.mjs');self.assertIn('app.mixin',plugin.read_text())
    def test_knowledge_graph_blackbox(self):
        out=export_knowledge(self.store,self.iid,export_dir=self.workspace/'obsidian');self.assertTrue(Path(out['index']).exists());self.assertIn('费曼',Path(out['index']).read_text(encoding='utf-8'))
        dash=export_dashboard(self.store,self.iid);self.assertTrue(dash.exists());bb=export_blackbox(self.store,self.iid);self.assertTrue(Path(bb['html']).exists())
    def test_codex_court_dry_run_and_mcp(self):
        run=run_codex(self.store,initiative_id=self.iid,session_id=self.sid,role='modeler',prompt='review',cwd=self.root,dry_run=True);self.assertEqual(run['status'],'PLANNED')
        court=convene_court(self.store,initiative_id=self.iid,session_id=self.sid,question='Is the causal claim supported?',cwd=self.root,dry_run=True);self.assertEqual(court['status'],'PLANNED')
        mcp=MCPServer(self.workspace);init=mcp.respond({'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-11-25'}});self.assertEqual(init['result']['protocolVersion'],'2025-11-25')
        tools=mcp.respond({'jsonrpc':'2.0','id':2,'method':'tools/list'});names={t['name'] for t in tools['result']['tools']};self.assertIn('pairforge_lab_court_convene',names);self.assertIn('pairforge_lab_knowledge_export',names)

if __name__=='__main__':unittest.main()
