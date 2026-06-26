from __future__ import annotations

from collections import defaultdict

from .storage import LabStore


def reconcile_initiative(store: LabStore, initiative_id: str) -> dict:
    initiative = store.get_initiative(initiative_id)
    events = list(store.events(initiative_id))
    superseded = {event["supersedes_event_id"] for event in events if event["supersedes_event_id"]}
    active = [event for event in events if event["id"] not in superseded]

    claims = defaultdict(list)
    for event in active:
        if event["claim_key"] and event["claim_value"] is not None:
            claims[event["claim_key"]].append(event)

    conflicts = []
    canonical = {}
    for key, entries in claims.items():
        values = {entry["claim_value"] for entry in entries}
        if len(values) > 1:
            conflicts.append({
                "kind": "CLAIM_CONFLICT",
                "key": key,
                "values": sorted(values),
                "events": [entry["id"] for entry in entries],
            })
        else:
            canonical[key] = entries[-1]["claim_value"]

    unknowns = [
        {"event": e["id"], "message": e["message"]}
        for e in active
        if e["blocking"] and e["event_type"] in {"unknown", "question", "assumption"}
    ]

    stale = []
    for session in store.sessions(initiative_id):
        if session["base_revision"] < initiative["revision"]:
            stale.append({
                "session": session["id"],
                "agent": session["agent"],
                "base_revision": session["base_revision"],
                "current_revision": initiative["revision"],
            })

    if conflicts:
        status = "CONTESTED"
        next_action = "Run a discriminating experiment or choose an explicit adjudicator."
    elif unknowns:
        status = "BLOCKED"
        next_action = "Turn blocking unknowns into observable tests or code inspections."
    elif canonical:
        status = "ACTIVE"
        next_action = "Execute a small reversible experiment and record evidence."
    else:
        status = "EXPLORING"
        next_action = "Externalize hypotheses and define causal variables."

    store.update_status(initiative_id, status)
    return {
        "initiative_id": initiative_id,
        "revision": initiative["revision"],
        "status": status,
        "canonical_claims": canonical,
        "conflicts": conflicts,
        "blocking_unknowns": unknowns,
        "stale_sessions": stale,
        "active_event_ids": [e["id"] for e in active],
        "next_action": next_action,
    }
