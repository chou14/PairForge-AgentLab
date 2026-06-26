from __future__ import annotations

from pathlib import Path
import json

from .reconcile import reconcile_initiative
from .storage import LabStore
from .world_model import world_mermaid


def export_hermes_bundle(store: LabStore, initiative_id: str, output: Path) -> dict:
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    (output / "skills" / "pairforge-v10").mkdir(parents=True, exist_ok=True)

    initiative = store.get_initiative(initiative_id)
    snapshot = reconcile_initiative(store, initiative_id)
    hypotheses = [
        row for row in store.hypotheses(initiative_id) if row["status"] == "ACTIVE"
    ]
    experiments = list(store.experiments(initiative_id))
    cards = list(store.cards(initiative_id))

    context = f"""# HERMES CONTEXT — PairForge V10

## Initiative
- ID: `{initiative_id}`
- Title: {initiative['title']}
- Goal: {initiative['goal']}
- Revision: `{snapshot['revision']}`
- Status: `{snapshot['status']}`

## Canonical claims
{chr(10).join(f"- `{k}` = `{v}`" for k, v in snapshot['canonical_claims'].items()) or "- 暂无"}

## Active hypotheses
{chr(10).join(f"- `{h['id']}` conf={h['confidence']:.2f}: {h['statement']}" for h in hypotheses) or "- 暂无"}

## Causal graph
```mermaid
{world_mermaid(store, initiative_id)}
```

## Experiments
{chr(10).join(f"- `{e['id']}` {e['status']}: {e['intervention']}" for e in experiments) or "- 暂无"}

## Session rule
- Read this context at session start.
- Treat PairForge IDs as canonical references.
- Record corrections instead of overwriting prior beliefs.
- Do not promote memory without evidence and confidence.
"""
    context_path = output / "HERMES_CONTEXT.md"
    context_path.write_text(context, encoding="utf-8")

    skill = f"""---
name: pairforge-v10
description: Maintain multi-session initiative state, causal hypotheses, experiments and knowledge feedback.
---

# PairForge V10 Skill

When working on initiative `{initiative_id}`:

1. Read `HERMES_CONTEXT.md`.
2. State role and current revision.
3. Externalize material observation/hypothesis/decision/action/evidence.
4. Use correction with superseded event ID when understanding changes.
5. For causal claims, provide mechanism, confounders and falsifier.
6. End with a memory-candidate list separated from session-only context.
"""
    skill_path = output / "skills" / "pairforge-v10" / "SKILL.md"
    skill_path.write_text(skill, encoding="utf-8")

    memory_candidates = []
    for card in cards:
        confidence = card["confidence"]
        if confidence in {"CONFIRMED", "INFERRED"}:
            memory_candidates.append({
                "source_card": card["id"],
                "domain": card["domain"],
                "title": card["title"],
                "confidence": confidence,
                "candidate": card["content"][:2000],
            })
    memory_path = output / "memory_candidates.json"
    memory_path.write_text(
        json.dumps(memory_candidates, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return {
        "context": str(context_path),
        "skill": str(skill_path),
        "memory_candidates": str(memory_path),
    }
