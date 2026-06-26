from __future__ import annotations
from contextlib import closing
from pathlib import Path
import os
from .utils import utc_now
from .v10_schema import ensure_v10_schema

DEFAULTS={"obsidian_path":"","codex_binary":"codex","codex_model":"","browser_executable":""}

def load_config(store):
    ensure_v10_schema(store)
    result=dict(DEFAULTS)
    with closing(store.connect()) as conn:
        result.update({r["key"]:r["value"] for r in conn.execute("SELECT key,value FROM settings").fetchall()})
    mapping={"obsidian_path":"PAIRFORGE_LAB_OBSIDIAN_PATH","codex_binary":"PAIRFORGE_CODEX_BINARY","codex_model":"PAIRFORGE_CODEX_MODEL","browser_executable":"PAIRFORGE_BROWSER_EXECUTABLE"}
    for key,env in mapping.items():
        if os.environ.get(env): result[key]=os.environ[env]
    return result

def set_config(store,key,value):
    ensure_v10_schema(store)
    with closing(store.connect()) as conn:
        conn.execute("INSERT INTO settings(key,value,updated_at) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated_at=excluded.updated_at",(key,value,utc_now()))
        conn.commit()

def resolve_obsidian_path(store, explicit=None):
    raw=explicit or load_config(store).get("obsidian_path")
    if not raw: raise ValueError("Set an absolute Obsidian path with pairforge-lab config set --key obsidian_path --value <path> or PAIRFORGE_LAB_OBSIDIAN_PATH")
    p=Path(raw).expanduser()
    if not p.is_absolute(): raise ValueError(f"Obsidian path must be absolute: {p}")
    p.mkdir(parents=True,exist_ok=True)
    return p
