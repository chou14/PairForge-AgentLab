from __future__ import annotations
from contextlib import closing
from pathlib import Path
import json, os, shutil, subprocess
from .config import load_config
from .utils import new_id, utc_now
from .v10_schema import ensure_v10_schema

OPINION_SCHEMA={"$schema":"https://json-schema.org/draft/2020-12/schema","type":"object","required":["position","evidence","risks","unknowns","recommendation"],"properties":{"position":{"type":"string"},"evidence":{"type":"array","items":{"type":"string"}},"risks":{"type":"array","items":{"type":"string"}},"unknowns":{"type":"array","items":{"type":"string"}},"recommendation":{"type":"string"},"confidence":{"type":"number","minimum":0,"maximum":1}},"additionalProperties":True}

class CodexUnavailable(RuntimeError): pass

def find_codex(store, explicit=None):
    configured=explicit or load_config(store).get("codex_binary") or "codex"
    path=shutil.which(configured)
    if path: return path
    if Path(configured).exists(): return str(Path(configured).resolve())
    raise CodexUnavailable("Codex CLI not found. Configure PAIRFORGE_CODEX_BINARY or pairforge-lab config set --key codex_binary --value <path>.")

def codex_doctor(store, explicit=None):
    try: binary=find_codex(store,explicit)
    except CodexUnavailable as exc: return {"status":"UNKNOWN","detail":str(exc)}
    version=subprocess.run([binary,"--version"],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=False,timeout=15)
    login=subprocess.run([binary,"login","status"],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=False,timeout=30)
    return {"status":"PASS" if version.returncode==0 and login.returncode==0 else "UNKNOWN","binary":binary,"version":version.stdout.strip(),"login_status":login.stdout.strip()}

def run_codex(store,*,initiative_id,session_id,role,prompt,cwd:Path,sandbox="read-only",model=None,output_schema=None,binary=None,timeout=1800,dry_run=False):
    ensure_v10_schema(store);run_id=new_id("codex");run_dir=store.meta/"initiatives"/initiative_id/"codex"/run_id;run_dir.mkdir(parents=True,exist_ok=True)
    prompt_path=run_dir/"prompt.md";events_path=run_dir/"events.jsonl";final_path=run_dir/"final.json";schema_path=run_dir/"output.schema.json"
    prompt_path.write_text(prompt,encoding="utf-8");schema_path.write_text(json.dumps(output_schema or OPINION_SCHEMA,ensure_ascii=False,indent=2),encoding="utf-8")
    with closing(store.connect()) as conn:
        conn.execute("INSERT INTO codex_runs(id,initiative_id,session_id,role,prompt_path,events_path,final_path,status,sandbox,model,started_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(run_id,initiative_id,session_id,role,str(prompt_path),str(events_path),str(final_path),"PLANNED" if dry_run else "RUNNING",sandbox,model,utc_now()));conn.commit()
    if dry_run:return {"run_id":run_id,"status":"PLANNED","prompt":str(prompt_path),"schema":str(schema_path)}
    executable=find_codex(store,binary);cmd=[executable,"exec","--ephemeral","--json","--sandbox",sandbox,"--output-last-message",str(final_path),"--output-schema",str(schema_path)]
    if model:cmd.extend(["--model",model])
    cmd.append(prompt);status="FAIL";code=None;detail=""
    try:
        done=subprocess.run(cmd,cwd=cwd,env={**os.environ,"CODEX_NON_INTERACTIVE":"1"},text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout,check=False)
        code=done.returncode;events_path.write_text(done.stdout,encoding="utf-8",errors="ignore");status="PASS" if code==0 else "FAIL";detail=f"codex exec exit={code}"
    except Exception as exc:detail=f"{type(exc).__name__}: {exc}"
    with closing(store.connect()) as conn:
        conn.execute("UPDATE codex_runs SET status=?,exit_code=?,ended_at=?,detail=? WHERE id=?",(status,code,utc_now(),detail,run_id));conn.commit()
    result=None
    if final_path.exists():
        raw=final_path.read_text(encoding="utf-8",errors="ignore").strip()
        try:result=json.loads(raw)
        except json.JSONDecodeError:result={"raw":raw}
    return {"run_id":run_id,"status":status,"exit_code":code,"prompt":str(prompt_path),"events":str(events_path),"final":str(final_path),"result":result,"detail":detail}
