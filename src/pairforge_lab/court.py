from __future__ import annotations
from contextlib import closing
from pathlib import Path
import json
from .codex_exec import OPINION_SCHEMA, run_codex
from .utils import dumps, loads, new_id, utc_now
from .v10_schema import ensure_v10_schema

ROLES={
 "explorer":"你是探索者。扩展可能解释，但必须区分事实、假设和未知。",
 "causal_modeler":"你是因果建模者。审查变量、机制、混杂、干预与可证伪预测。",
 "harness_engineer":"你是 Agent Harness 工程师。审查工具、记忆、资源、权限、循环和评估闭环。",
 "builder":"你是实现者。提出最小可运行实现和可回滚切片，不用漂亮架构掩盖证据不足。",
 "evaluator":"你是评估者。设计 gold cases、反例、回归、可靠性和停止条件。",
 "red_team":"你是反方。寻找循环论证、代理指标、模型共识幻觉、工具误用和错误归因。",
 "judge":"你是认知法庭法官。依据证据、可证伪性、风险不对称与实验价值裁决。",
}
JUDGE_SCHEMA={"$schema":"https://json-schema.org/draft/2020-12/schema","type":"object","required":["verdict","confidence","accepted_findings","rejected_findings","blocking_unknowns","next_experiment"],"properties":{"verdict":{"enum":["SUPPORTED","FALSIFIED","INCONCLUSIVE","NEEDS_EXPERIMENT"]},"confidence":{"type":"number","minimum":0,"maximum":1},"accepted_findings":{"type":"array","items":{"type":"string"}},"rejected_findings":{"type":"array","items":{"type":"string"}},"blocking_unknowns":{"type":"array","items":{"type":"string"}},"next_experiment":{"type":"string"},"reasoning_summary":{"type":"string"}},"additionalProperties":True}

def _context(store,initiative_id):
    initiative=dict(store.get_initiative(initiative_id));events=[dict(r) for r in store.events(initiative_id)];hyp=[dict(r) for r in store.hypotheses(initiative_id)];nodes=[dict(r) for r in store.nodes(initiative_id)];edges=[dict(r) for r in store.edges(initiative_id)];experiments=[dict(r) for r in store.experiments(initiative_id)]
    return json.dumps({"initiative":initiative,"events":events[-60:],"hypotheses":hyp,"causal_nodes":nodes,"causal_edges":edges,"experiments":experiments},ensure_ascii=False,indent=2)

def convene_court(store,*,initiative_id,session_id,question,cwd:Path,roles=None,model=None,dry_run=False,timeout=1800):
    ensure_v10_schema(store);roles=roles or ["explorer","causal_modeler","harness_engineer","evaluator","red_team"]
    bad=[r for r in roles if r not in ROLES or r=="judge"]
    if bad:raise ValueError(f"Unsupported court roles: {bad}")
    case_id=new_id("court");now=utc_now()
    with closing(store.connect()) as conn:
        conn.execute("INSERT INTO court_cases(id,initiative_id,session_id,question,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",(case_id,initiative_id,session_id,question,"PLANNED" if dry_run else "RUNNING",now,now));conn.commit()
    context=_context(store,initiative_id);opinions=[]
    for role in roles:
        prompt=f"""# PairForge-AgentLab Cognitive Court — {role}\n\n{ROLES[role]}\n\n## Question\n{question}\n\n## Canonical context\n```json\n{context}\n```\n\nDo not edit files. Output only the schema object. Cite evidence and mark unknowns."""
        run=run_codex(store,initiative_id=initiative_id,session_id=session_id,role=f"court:{role}",prompt=prompt,cwd=cwd,sandbox="read-only",model=model,output_schema=OPINION_SCHEMA,dry_run=dry_run,timeout=timeout)
        result=run.get("result") or {"position":"UNKNOWN","evidence":[],"risks":[],"unknowns":[run.get("detail","No result")],"recommendation":"Design an experiment"}
        oid=new_id("opinion")
        with closing(store.connect()) as conn:
            conn.execute("INSERT INTO court_opinions(id,case_id,role,run_id,position,evidence_json,risks_json,unknowns_json,recommendation,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",(oid,case_id,role,run["run_id"],str(result.get("position","UNKNOWN")),dumps(result.get("evidence",[])),dumps(result.get("risks",[])),dumps(result.get("unknowns",[])),str(result.get("recommendation","")),utc_now()));conn.commit()
        opinions.append({"id":oid,"role":role,"run":run,"opinion":result})
    if dry_run:return {"case_id":case_id,"status":"PLANNED","opinions":opinions}
    judge_prompt=f"""# PairForge-AgentLab Judge\n\n{ROLES['judge']}\n\n## Question\n{question}\n\n## Canonical context\n```json\n{context}\n```\n\n## Opinions\n```json\n{json.dumps([{'role':x['role'],'opinion':x['opinion']} for x in opinions],ensure_ascii=False,indent=2)}\n```\n\nConsensus is not evidence. Prefer a discriminating next experiment. Output only schema JSON."""
    judge=run_codex(store,initiative_id=initiative_id,session_id=session_id,role="court:judge",prompt=judge_prompt,cwd=cwd,sandbox="read-only",model=model,output_schema=JUDGE_SCHEMA,timeout=timeout)
    verdict=judge.get("result") or {"verdict":"INCONCLUSIVE","confidence":0.0,"blocking_unknowns":[judge.get("detail","No judge result")],"next_experiment":"Collect evidence"}
    with closing(store.connect()) as conn:
        conn.execute("UPDATE court_cases SET status='CLOSED',verdict=?,confidence=?,updated_at=? WHERE id=?",(verdict.get("verdict","INCONCLUSIVE"),float(verdict.get("confidence",0)),utc_now(),case_id));conn.commit()
    if session_id:
        store.add_event(initiative_id,session_id,"court_verdict","REVIEW",f"Court verdict={verdict.get('verdict')} next={verdict.get('next_experiment')}",claim_key=f"court:{case_id}",claim_value=str(verdict.get("verdict")),confidence=float(verdict.get("confidence",0)),evidence_ref=judge.get("final"),blocking=verdict.get("verdict") not in {"SUPPORTED","FALSIFIED"})
    return {"case_id":case_id,"status":"CLOSED","opinions":opinions,"judge":judge,"verdict":verdict}

def court_report(store,initiative_id):
    ensure_v10_schema(store)
    with closing(store.connect()) as conn:
        cases=[dict(r) for r in conn.execute("SELECT * FROM court_cases WHERE initiative_id=? ORDER BY created_at",(initiative_id,)).fetchall()]
        for case in cases:
            ops=[dict(r) for r in conn.execute("SELECT * FROM court_opinions WHERE case_id=? ORDER BY created_at",(case["id"],)).fetchall()]
            for op in ops:
                op["evidence"]=loads(op.pop("evidence_json"),[]);op["risks"]=loads(op.pop("risks_json"),[]);op["unknowns"]=loads(op.pop("unknowns_json"),[])
            case["opinions"]=ops
    return cases
