from __future__ import annotations

from pathlib import Path
import json

from .reconcile import reconcile_initiative
from .storage import LabStore
from .world_model import validate_world, world_mermaid


def _dir(store: LabStore, initiative_id: str) -> Path:
    path = store.meta / "initiatives" / initiative_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def generate_brief(store: LabStore, initiative_id: str, session_id: str) -> Path:
    initiative = store.get_initiative(initiative_id)
    session = store.get_session(session_id)
    snapshot = reconcile_initiative(store, initiative_id)
    active_hypotheses = [
        row for row in store.hypotheses(initiative_id) if row["status"] == "ACTIVE"
    ]
    claims = "\n".join(
        f"- `{key}` = `{value}`" for key, value in snapshot["canonical_claims"].items()
    ) or "- 暂无 canonical claim"
    hypotheses = "\n".join(
        f"- `{row['id']}` conf={row['confidence']:.2f}: {row['statement']}"
        for row in active_hypotheses
    ) or "- 暂无 active hypothesis"
    unknowns = "\n".join(
        f"- {row['message']}" for row in snapshot["blocking_unknowns"]
    ) or "- 暂无阻断未知"

    content = f"""# SESSION BRIEF

- Initiative: `{initiative_id}` — {initiative['title']}
- Goal: {initiative['goal']}
- Session: `{session_id}`
- Agent: `{session['agent']}`
- Role: `{session['role']}`
- Revision: `{snapshot['revision']}`
- Status: `{snapshot['status']}`

## Canonical claims
{claims}

## Active hypotheses
{hypotheses}

## Blocking unknowns
{unknowns}

## Next action
{snapshot['next_action']}

## Role discipline
- explorer：找事实和反例，不抢着下结论。
- modeler：定义变量、边、机制与模型边界。
- builder：做最小可逆实现。
- evaluator：设计能证伪的评估。
- red-team：寻找混杂、泄漏、错误归因与权限问题。

认知发生变化时必须 correction；不要让昨天的自信悄悄换件衣服又回来。
"""
    path = _dir(store, initiative_id) / "SESSION_BRIEF.md"
    path.write_text(content, encoding="utf-8")
    return path


def generate_analysis_markdown(store: LabStore, initiative_id: str) -> list[Path]:
    outputs = []
    analysis_dir = _dir(store, initiative_id) / "analysis"
    for file in analysis_dir.glob("*.json"):
        data = json.loads(file.read_text(encoding="utf-8"))
        patterns = "\n".join(
            f"- {item['pattern']}: `{item['file']}`" for item in data.get("patterns", [])[:30]
        ) or "- 暂无稳定模式线索"
        content = f"""# Project Analysis — {data['label']}

- Path: `{data['path']}`
- Route: `{data['detection']['route']}`
- Confidence: `{data['detection']['confidence']}`
- Markers: {', '.join(data['detection']['markers'])}

## AST / 结构索引
```mermaid
{data['ast_mermaid']}
```

## DAG / Agent 行为链
```mermaid
{data['dag_mermaid']}
```

## 关键词树
```text
{data['keyword_tree']}
```

## 开源工程模式线索
{patterns}

> 这是面向理解和决策的轻量结构索引，不是编译器级 AST，也不会因为发现 `Strategy` 类名就给架构颁奖。
"""
        out = file.with_suffix(".md")
        out.write_text(content, encoding="utf-8")
        outputs.append(out)
    return outputs


def generate_dashboard(store: LabStore, initiative_id: str) -> Path:
    initiative = store.get_initiative(initiative_id)
    snapshot = reconcile_initiative(store, initiative_id)
    sessions = store.sessions(initiative_id)
    delegations = store.delegations(initiative_id)
    hypotheses = store.hypotheses(initiative_id)
    experiments = store.experiments(initiative_id)
    world = validate_world(store, initiative_id)

    delegation_graph = ["flowchart LR", 'Human["Human / Lab leader"]']
    for session in sessions:
        node = session["id"].replace("-", "_")
        delegation_graph.append(
            f'Human --> {node}["{session["agent"]}<br/>{session["role"]}"]'
        )
    for item in delegations:
        if item["from_session_id"]:
            delegation_graph.append(
                f'{item["from_session_id"].replace("-", "_")} -->|"{item["authority_scope"]}"| '
                f'{item["to_session_id"].replace("-", "_")}'
            )

    conflict_text = "\n".join(
        f"- 🔴 `{c['key']}`: {', '.join(c['values'])}" for c in snapshot["conflicts"]
    ) or "- 无 claim conflict"
    hypothesis_rows = "\n".join(
        f"| `{h['id']}` | {h['confidence']:.2f} | {h['status']} | {h['statement']} |"
        for h in hypotheses
    ) or "| - | - | - | 暂无 |"
    experiment_rows = "\n".join(
        f"| `{e['id']}` | {e['status']} | {e['intervention']} | {e['falsifier']} |"
        for e in experiments
    ) or "| - | - | 暂无 | 暂无 |"

    content = f"""# PairForge Agent Lab Cockpit — {initiative['title']}

## 一屏结论
- Goal: {initiative['goal']}
- Status: **{snapshot['status']}**
- Revision: `{snapshot['revision']}`
- Sessions: `{len(sessions)}`
- World model valid: `{world['valid']}`
- Next: {snapshot['next_action']}

## Delegation / accountability graph
```mermaid
{chr(10).join(delegation_graph)}
```

## Causal world model
```mermaid
{world_mermaid(store, initiative_id)}
```

## Claim conflicts
{conflict_text}

## Hypotheses
| ID | Confidence | Status | Statement |
|---|---:|---|---|
{hypothesis_rows}

## Experiments
| ID | Status | Intervention | Falsifier |
|---|---|---|---|
{experiment_rows}

## Observability keyword tree
```text
INITIATIVE
 ├── REVISION_CHANGED
 ├── CLAIM_CONTESTED
SESSION
 ├── SESSION_STALE
 ├── SESSION_SYNC
DELEGATION
 ├── AUTHORITY_GRANTED
 ├── DELEGATED_ACTION
HYPOTHESIS
 ├── HYPOTHESIS_CREATED
 ├── HYPOTHESIS_CORRECTED
 ├── HYPOTHESIS_FALSIFIED
WORLD_MODEL
 ├── CAUSAL_EDGE_ADDED
 ├── CYCLE_DETECTED
EXPERIMENT
 ├── INTERVENTION_DESIGNED
 ├── OBSERVATION_RECORDED
MEMORY
 ├── MEMORY_CANDIDATE
 └── MEMORY_PROMOTED
```
"""
    path = _dir(store, initiative_id) / "COCKPIT.md"
    path.write_text(content, encoding="utf-8")
    return path
