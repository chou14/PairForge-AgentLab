from __future__ import annotations
from contextlib import closing

V10_SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY,value TEXT NOT NULL,updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS codex_runs (
 id TEXT PRIMARY KEY, initiative_id TEXT NOT NULL REFERENCES initiatives(id) ON DELETE CASCADE,
 session_id TEXT REFERENCES sessions(id) ON DELETE SET NULL, role TEXT NOT NULL,prompt_path TEXT NOT NULL,
 events_path TEXT,final_path TEXT,status TEXT NOT NULL,exit_code INTEGER,sandbox TEXT NOT NULL,model TEXT,
 started_at TEXT NOT NULL,ended_at TEXT,detail TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS court_cases (
 id TEXT PRIMARY KEY,initiative_id TEXT NOT NULL REFERENCES initiatives(id) ON DELETE CASCADE,
 session_id TEXT REFERENCES sessions(id) ON DELETE SET NULL,question TEXT NOT NULL,status TEXT NOT NULL,
 verdict TEXT,confidence REAL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS court_opinions (
 id TEXT PRIMARY KEY,case_id TEXT NOT NULL REFERENCES court_cases(id) ON DELETE CASCADE,role TEXT NOT NULL,
 run_id TEXT REFERENCES codex_runs(id) ON DELETE SET NULL,position TEXT NOT NULL,evidence_json TEXT NOT NULL DEFAULT '[]',
 risks_json TEXT NOT NULL DEFAULT '[]',unknowns_json TEXT NOT NULL DEFAULT '[]',recommendation TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS trace_runs (
 id TEXT PRIMARY KEY,initiative_id TEXT REFERENCES initiatives(id) ON DELETE CASCADE,
 session_id TEXT REFERENCES sessions(id) ON DELETE SET NULL,kind TEXT NOT NULL,target TEXT NOT NULL,status TEXT NOT NULL,
 output_path TEXT,started_at TEXT NOT NULL,ended_at TEXT,metadata_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS knowledge_exports (
 id TEXT PRIMARY KEY,initiative_id TEXT NOT NULL REFERENCES initiatives(id) ON DELETE CASCADE,
 export_dir TEXT NOT NULL,format TEXT NOT NULL,status TEXT NOT NULL,created_at TEXT NOT NULL,metadata_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_lab_codex_runs ON codex_runs(initiative_id,started_at);
CREATE INDEX IF NOT EXISTS idx_lab_court_cases ON court_cases(initiative_id,created_at);
"""

def ensure_v10_schema(store) -> None:
    with closing(store.connect()) as conn:
        conn.executescript(V10_SCHEMA)
        conn.commit()
