
from __future__ import annotations
import json, subprocess
from pathlib import Path
from datetime import datetime


def run_traced(command, cwd, out_dir):
    out_dir=Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    run_id=str(int(datetime.utcnow().timestamp()*1000))
    events=out_dir/f"{run_id}.jsonl"
    proc=subprocess.run(command,shell=True,cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    data={"id":run_id,"cmd":command,"exit":proc.returncode}
    events.write_text(json.dumps(data)+"\n",encoding='utf-8')
    return data
