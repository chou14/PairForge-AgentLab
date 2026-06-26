from __future__ import annotations

from pathlib import Path

from .hermes_adapter import export_hermes_bundle
from .mentor import generate_digest
from .project_inspector import inspect_roots
from .reports import generate_analysis_markdown, generate_brief, generate_dashboard
from .storage import LabStore
from .world_model import design_experiment, validate_world


def create_demo(workspace: Path) -> dict:
    store = LabStore(workspace)
    store.initialize()
    project = workspace / "pairforge-lab-demo" / "hermes-harness"
    (project / "agents").mkdir(parents=True, exist_ok=True)
    (project / "skills" / "research").mkdir(parents=True, exist_ok=True)
    (project / "memory").mkdir(parents=True, exist_ok=True)
    (project / "evals").mkdir(parents=True, exist_ok=True)
    (project / "agents/planner_agent.py").write_text(
        "class PlannerStrategy:\n    def plan(self): return 'plan'\n", encoding="utf-8"
    )
    (project / "skills/research/SKILL.md").write_text(
        "# Research skill\nObserve -> hypothesize -> test", encoding="utf-8"
    )
    (project / "memory/profile.md").write_text(
        "# Memory\nPrefer evidence-backed summaries.", encoding="utf-8"
    )
    (project / "evals/golden_cases.md").write_text("# Eval cases", encoding="utf-8")
    (project / "AGENTS.md").write_text("# Agent guidance", encoding="utf-8")

    initiative = store.create_initiative(
        "Hermes 长任务纠偏实验",
        "验证显式 session reconciliation 是否减少错误行动延续",
    )
    store.attach_root(initiative, project, "hermes")
    explorer = store.open_session(initiative, "hermes", "explorer")
    modeler = store.open_session(initiative, "codex", "modeler")
    evaluator = store.open_session(initiative, "hermes", "evaluator")
    store.delegate(initiative, None, explorer, "收集跨会话断裂事实", "read-only")
    store.delegate(initiative, explorer, modeler, "建立因果模型", "model-write")
    store.delegate(initiative, modeler, evaluator, "设计证伪实验", "experiment")

    old = store.add_event(
        initiative, explorer, "assumption", "EXPLORE",
        "更多上下文一定降低错误率", claim_key="context_effect",
        claim_value="always_positive", confidence=0.4, blocking=True
    )
    store.add_event(
        initiative, explorer, "correction", "MODEL",
        "更正：无结构上下文可能增加冲突和注意力稀释",
        claim_key="context_effect", claim_value="structure_dependent",
        confidence=0.8, supersedes_event_id=old
    )
    hypothesis = store.add_hypothesis(
        initiative, modeler,
        "显式 correction + revision sync 会减少旧认知继续驱动行动的比例",
        0.7,
    )
    node_a = store.add_node(initiative, "显式纠偏协议", "intervention", "correction + supersedes")
    node_b = store.add_node(initiative, "旧认知延续率", "outcome", "后续行动仍依赖旧 claim 的比例")
    edge = store.add_edge(
        initiative, node_a, node_b, "inhibits", 0.7,
        "同步 canonical state 并标记 superseded claim，降低旧 claim 的可见优先级",
        "待实验",
    )
    experiment = design_experiment(store, initiative, edge, hypothesis)
    inspect_roots(store, initiative)
    generate_analysis_markdown(store, initiative)
    generate_brief(store, initiative, explorer)
    cockpit = generate_dashboard(store, initiative)
    learning = generate_digest(store, initiative)
    hermes = export_hermes_bundle(
        store, initiative, workspace / ".hermes-export" / initiative
    )
    return {
        "initiative_id": initiative,
        "sessions": [explorer, modeler, evaluator],
        "experiment": experiment,
        "world": validate_world(store, initiative),
        "cockpit": str(cockpit),
        "learning": learning,
        "hermes_export": hermes,
    }
