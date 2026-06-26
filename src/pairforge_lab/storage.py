from __future__ import annotations

from contextlib import contextmanager, closing
from pathlib import Path
import sqlite3

from .utils import dumps, new_id, utc_now


SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS initiatives (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    goal TEXT NOT NULL,
    status TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS project_roots (
    id TEXT PRIMARY KEY,
    initiative_id TEXT NOT NULL REFERENCES initiatives(id) ON DELETE CASCADE,
    path TEXT NOT NULL,
    label TEXT NOT NULL,
    route TEXT,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    UNIQUE(initiative_id, path)
);

CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    initiative_id TEXT NOT NULL REFERENCES initiatives(id) ON DELETE CASCADE,
    agent TEXT NOT NULL,
    role TEXT NOT NULL,
    status TEXT NOT NULL,
    base_revision INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    initiative_id TEXT NOT NULL REFERENCES initiatives(id) ON DELETE CASCADE,
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    phase TEXT NOT NULL,
    message TEXT NOT NULL,
    claim_key TEXT,
    claim_value TEXT,
    confidence REAL NOT NULL DEFAULT 1.0,
    evidence_ref TEXT,
    supersedes_event_id TEXT REFERENCES events(id) ON DELETE SET NULL,
    blocking INTEGER NOT NULL DEFAULT 0,
    stale_context INTEGER NOT NULL DEFAULT 0,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS delegations (
    id TEXT PRIMARY KEY,
    initiative_id TEXT NOT NULL REFERENCES initiatives(id) ON DELETE CASCADE,
    from_session_id TEXT REFERENCES sessions(id) ON DELETE SET NULL,
    to_session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    objective TEXT NOT NULL,
    authority_scope TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS hypotheses (
    id TEXT PRIMARY KEY,
    initiative_id TEXT NOT NULL REFERENCES initiatives(id) ON DELETE CASCADE,
    session_id TEXT REFERENCES sessions(id) ON DELETE SET NULL,
    statement TEXT NOT NULL,
    confidence REAL NOT NULL,
    status TEXT NOT NULL,
    evidence TEXT NOT NULL DEFAULT '',
    supersedes_hypothesis_id TEXT REFERENCES hypotheses(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS causal_nodes (
    id TEXT PRIMARY KEY,
    initiative_id TEXT NOT NULL REFERENCES initiatives(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    description TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(initiative_id, name)
);

CREATE TABLE IF NOT EXISTS causal_edges (
    id TEXT PRIMARY KEY,
    initiative_id TEXT NOT NULL REFERENCES initiatives(id) ON DELETE CASCADE,
    source_node_id TEXT NOT NULL REFERENCES causal_nodes(id) ON DELETE CASCADE,
    target_node_id TEXT NOT NULL REFERENCES causal_nodes(id) ON DELETE CASCADE,
    relation TEXT NOT NULL,
    confidence REAL NOT NULL,
    mechanism TEXT NOT NULL,
    evidence TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS experiments (
    id TEXT PRIMARY KEY,
    initiative_id TEXT NOT NULL REFERENCES initiatives(id) ON DELETE CASCADE,
    hypothesis_id TEXT REFERENCES hypotheses(id) ON DELETE SET NULL,
    edge_id TEXT REFERENCES causal_edges(id) ON DELETE SET NULL,
    intervention TEXT NOT NULL,
    predicted_outcome TEXT NOT NULL,
    falsifier TEXT NOT NULL,
    observed_outcome TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge_cards (
    id TEXT PRIMARY KEY,
    initiative_id TEXT NOT NULL REFERENCES initiatives(id) ON DELETE CASCADE,
    domain TEXT NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    confidence TEXT NOT NULL,
    source_refs TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


class LabStore:
    def __init__(self, workspace: Path):
        self.workspace = workspace.resolve()
        self.meta = self.workspace / ".pairforge-lab"
        self.db_path = self.meta / "pairforge-lab.db"

    def initialize(self) -> None:
        self.meta.mkdir(parents=True, exist_ok=True)
        (self.meta / "initiatives").mkdir(exist_ok=True)
        (self.meta / "inbox").mkdir(exist_ok=True)
        (self.meta / "processed").mkdir(exist_ok=True)
        with closing(self.connect()) as conn:
            conn.executescript(SCHEMA)

    def connect(self):
        self.meta.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=30000")
        return conn

    @contextmanager
    def tx(self):
        conn = self.connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def create_initiative(self, title: str, goal: str) -> str:
        initiative_id = new_id("initiative")
        now = utc_now()
        with self.tx() as conn:
            conn.execute(
                """INSERT INTO initiatives(id,title,goal,status,revision,created_at,updated_at)
                   VALUES(?,?,?,?,?,?,?)""",
                (initiative_id, title, goal, "OPEN", 0, now, now),
            )
        return initiative_id

    def list_initiatives(self):
        with closing(self.connect()) as conn:
            return conn.execute(
                "SELECT * FROM initiatives ORDER BY created_at DESC"
            ).fetchall()

    def get_initiative(self, initiative_id: str):
        with closing(self.connect()) as conn:
            row = conn.execute(
                "SELECT * FROM initiatives WHERE id=?", (initiative_id,)
            ).fetchone()
            if not row:
                raise ValueError(f"Initiative not found: {initiative_id}")
            return row

    def update_status(self, initiative_id: str, status: str) -> None:
        with self.tx() as conn:
            conn.execute(
                "UPDATE initiatives SET status=?,updated_at=? WHERE id=?",
                (status, utc_now(), initiative_id),
            )

    def attach_root(self, initiative_id: str, path: Path, label: str) -> str:
        root_id = new_id("root")
        with self.tx() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO project_roots
                   (id,initiative_id,path,label,created_at) VALUES(?,?,?,?,?)""",
                (root_id, initiative_id, str(path.resolve()), label, utc_now()),
            )
        return root_id

    def roots(self, initiative_id: str):
        with closing(self.connect()) as conn:
            return conn.execute(
                "SELECT * FROM project_roots WHERE initiative_id=? ORDER BY label",
                (initiative_id,),
            ).fetchall()

    def update_root(self, root_id: str, route: str, metadata: dict):
        with self.tx() as conn:
            conn.execute(
                "UPDATE project_roots SET route=?,metadata_json=? WHERE id=?",
                (route, dumps(metadata), root_id),
            )

    def open_session(self, initiative_id: str, agent: str, role: str) -> str:
        session_id = new_id("session")
        initiative = self.get_initiative(initiative_id)
        now = utc_now()
        with self.tx() as conn:
            conn.execute(
                """INSERT INTO sessions(id,initiative_id,agent,role,status,base_revision,
                   created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)""",
                (
                    session_id, initiative_id, agent, role, "OPEN",
                    initiative["revision"], now, now,
                ),
            )
        return session_id

    def sessions(self, initiative_id: str):
        with closing(self.connect()) as conn:
            return conn.execute(
                "SELECT * FROM sessions WHERE initiative_id=? ORDER BY created_at",
                (initiative_id,),
            ).fetchall()

    def get_session(self, session_id: str):
        with closing(self.connect()) as conn:
            row = conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
            if not row:
                raise ValueError(f"Session not found: {session_id}")
            return row

    def sync_session(self, initiative_id: str, session_id: str) -> int:
        initiative = self.get_initiative(initiative_id)
        with self.tx() as conn:
            conn.execute(
                "UPDATE sessions SET base_revision=?,updated_at=? WHERE id=? AND initiative_id=?",
                (initiative["revision"], utc_now(), session_id, initiative_id),
            )
        return initiative["revision"]

    def add_event(
        self,
        initiative_id: str,
        session_id: str,
        event_type: str,
        phase: str,
        message: str,
        *,
        claim_key: str | None = None,
        claim_value: str | None = None,
        confidence: float = 1.0,
        evidence_ref: str | None = None,
        supersedes_event_id: str | None = None,
        blocking: bool = False,
        metadata: dict | None = None,
    ) -> str:
        event_id = new_id("evt")
        with self.tx() as conn:
            initiative = conn.execute(
                "SELECT revision FROM initiatives WHERE id=?", (initiative_id,)
            ).fetchone()
            session = conn.execute(
                "SELECT base_revision FROM sessions WHERE id=? AND initiative_id=?",
                (session_id, initiative_id),
            ).fetchone()
            if not initiative or not session:
                raise ValueError("Invalid initiative/session")
            stale = int(session["base_revision"] < initiative["revision"])
            new_revision = initiative["revision"] + 1
            conn.execute(
                """INSERT INTO events(id,initiative_id,session_id,event_type,phase,message,
                   claim_key,claim_value,confidence,evidence_ref,supersedes_event_id,blocking,
                   stale_context,metadata_json,created_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    event_id, initiative_id, session_id, event_type, phase, message,
                    claim_key, claim_value, confidence, evidence_ref, supersedes_event_id,
                    int(blocking), stale, dumps(metadata or {}), utc_now(),
                ),
            )
            conn.execute(
                "UPDATE initiatives SET revision=?,updated_at=? WHERE id=?",
                (new_revision, utc_now(), initiative_id),
            )
            conn.execute(
                "UPDATE sessions SET base_revision=?,updated_at=? WHERE id=?",
                (new_revision, utc_now(), session_id),
            )
        return event_id

    def events(self, initiative_id: str):
        with closing(self.connect()) as conn:
            return conn.execute(
                "SELECT * FROM events WHERE initiative_id=? ORDER BY created_at,id",
                (initiative_id,),
            ).fetchall()

    def delegate(
        self, initiative_id: str, from_session_id: str | None, to_session_id: str,
        objective: str, authority_scope: str
    ) -> str:
        delegation_id = new_id("dlg")
        with self.tx() as conn:
            conn.execute(
                """INSERT INTO delegations(id,initiative_id,from_session_id,to_session_id,
                   objective,authority_scope,status,created_at)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (
                    delegation_id, initiative_id, from_session_id, to_session_id,
                    objective, authority_scope, "ACTIVE", utc_now(),
                ),
            )
        return delegation_id

    def delegations(self, initiative_id: str):
        with closing(self.connect()) as conn:
            return conn.execute(
                "SELECT * FROM delegations WHERE initiative_id=? ORDER BY created_at",
                (initiative_id,),
            ).fetchall()

    def add_hypothesis(
        self, initiative_id: str, session_id: str | None, statement: str,
        confidence: float, evidence: str = "", supersedes: str | None = None
    ) -> str:
        hypothesis_id = new_id("hyp")
        with self.tx() as conn:
            conn.execute(
                """INSERT INTO hypotheses(id,initiative_id,session_id,statement,confidence,
                   status,evidence,supersedes_hypothesis_id,created_at)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    hypothesis_id, initiative_id, session_id, statement, confidence,
                    "ACTIVE", evidence, supersedes, utc_now(),
                ),
            )
            if supersedes:
                conn.execute(
                    "UPDATE hypotheses SET status='SUPERSEDED' WHERE id=?", (supersedes,)
                )
        return hypothesis_id

    def hypotheses(self, initiative_id: str):
        with closing(self.connect()) as conn:
            return conn.execute(
                "SELECT * FROM hypotheses WHERE initiative_id=? ORDER BY created_at",
                (initiative_id,),
            ).fetchall()

    def add_node(self, initiative_id: str, name: str, kind: str, description: str) -> str:
        node_id = new_id("node")
        with self.tx() as conn:
            conn.execute(
                """INSERT INTO causal_nodes(id,initiative_id,name,kind,description,created_at)
                   VALUES(?,?,?,?,?,?)""",
                (node_id, initiative_id, name, kind, description, utc_now()),
            )
        return node_id

    def nodes(self, initiative_id: str):
        with closing(self.connect()) as conn:
            return conn.execute(
                "SELECT * FROM causal_nodes WHERE initiative_id=? ORDER BY created_at",
                (initiative_id,),
            ).fetchall()

    def add_edge(
        self, initiative_id: str, source: str, target: str, relation: str,
        confidence: float, mechanism: str, evidence: str
    ) -> str:
        edge_id = new_id("edge")
        with self.tx() as conn:
            conn.execute(
                """INSERT INTO causal_edges(id,initiative_id,source_node_id,target_node_id,
                   relation,confidence,mechanism,evidence,created_at)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    edge_id, initiative_id, source, target, relation,
                    confidence, mechanism, evidence, utc_now(),
                ),
            )
        return edge_id

    def edges(self, initiative_id: str):
        with closing(self.connect()) as conn:
            return conn.execute(
                "SELECT * FROM causal_edges WHERE initiative_id=? ORDER BY created_at",
                (initiative_id,),
            ).fetchall()

    def get_edge(self, edge_id: str):
        with closing(self.connect()) as conn:
            row = conn.execute(
                """SELECT e.*, s.name source_name, t.name target_name
                   FROM causal_edges e
                   JOIN causal_nodes s ON s.id=e.source_node_id
                   JOIN causal_nodes t ON t.id=e.target_node_id
                   WHERE e.id=?""",
                (edge_id,),
            ).fetchone()
            if not row:
                raise ValueError(f"Edge not found: {edge_id}")
            return row

    def add_experiment(
        self, initiative_id: str, hypothesis_id: str | None, edge_id: str | None,
        intervention: str, predicted_outcome: str, falsifier: str
    ) -> str:
        experiment_id = new_id("exp")
        now = utc_now()
        with self.tx() as conn:
            conn.execute(
                """INSERT INTO experiments(id,initiative_id,hypothesis_id,edge_id,intervention,
                   predicted_outcome,falsifier,status,created_at,updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    experiment_id, initiative_id, hypothesis_id, edge_id, intervention,
                    predicted_outcome, falsifier, "DESIGNED", now, now,
                ),
            )
        return experiment_id

    def record_experiment(self, experiment_id: str, outcome: str, status: str) -> None:
        with self.tx() as conn:
            conn.execute(
                """UPDATE experiments SET observed_outcome=?,status=?,updated_at=?
                   WHERE id=?""",
                (outcome, status, utc_now(), experiment_id),
            )

    def experiments(self, initiative_id: str):
        with closing(self.connect()) as conn:
            return conn.execute(
                "SELECT * FROM experiments WHERE initiative_id=? ORDER BY created_at",
                (initiative_id,),
            ).fetchall()

    def add_card(
        self, initiative_id: str, domain: str, title: str, content: str,
        confidence: str, source_refs: list[str]
    ) -> str:
        card_id = new_id("card")
        with self.tx() as conn:
            conn.execute(
                """INSERT INTO knowledge_cards(id,initiative_id,domain,title,content,
                   confidence,source_refs,created_at) VALUES(?,?,?,?,?,?,?,?)""",
                (
                    card_id, initiative_id, domain, title, content, confidence,
                    dumps(source_refs), utc_now(),
                ),
            )
        return card_id

    def cards(self, initiative_id: str):
        with closing(self.connect()) as conn:
            return conn.execute(
                "SELECT * FROM knowledge_cards WHERE initiative_id=? ORDER BY created_at",
                (initiative_id,),
            ).fetchall()
