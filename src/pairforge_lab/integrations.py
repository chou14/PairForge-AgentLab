from __future__ import annotations

from pathlib import Path
import json
import shutil

from .reports import generate_brief
from .storage import LabStore


FIELDS = {"initiative_id", "session_id", "event_type", "phase", "message"}


def create_packet(store: LabStore, initiative_id: str, session_id: str) -> Path:
    packet = {
        "initiative_id": initiative_id,
        "session_id": session_id,
        "event_type": "observation",
        "phase": "EXPLORE",
        "message": "替换为本轮事实、模型或实验结果",
        "claim_key": None,
        "claim_value": None,
        "confidence": 0.7,
        "evidence_ref": None,
        "supersedes_event_id": None,
        "blocking": False,
        "metadata": {"role": "explorer", "next_action": "replace-me"},
    }
    path = store.meta / "inbox" / f"{session_id}-turn.json"
    path.write_text(json.dumps(packet, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def ingest(store: LabStore) -> list[dict]:
    output = []
    for file in sorted((store.meta / "inbox").glob("*.json")):
        try:
            packet = json.loads(file.read_text(encoding="utf-8"))
            missing = FIELDS - packet.keys()
            if missing:
                raise ValueError(f"Missing fields: {sorted(missing)}")
            event_id = store.add_event(
                packet["initiative_id"], packet["session_id"],
                packet["event_type"], packet["phase"], packet["message"],
                claim_key=packet.get("claim_key"),
                claim_value=packet.get("claim_value"),
                confidence=float(packet.get("confidence", 1.0)),
                evidence_ref=packet.get("evidence_ref"),
                supersedes_event_id=packet.get("supersedes_event_id"),
                blocking=bool(packet.get("blocking", False)),
                metadata=packet.get("metadata", {}),
            )
            shutil.move(str(file), store.meta / "processed" / file.name)
            output.append({"file": file.name, "event_id": event_id, "status": "INGESTED"})
        except Exception as exc:
            output.append({"file": file.name, "status": "ERROR", "detail": str(exc)})
    return output


def bootstrap(store: LabStore, initiative_id: str, session_id: str) -> str:
    brief = generate_brief(store, initiative_id, session_id)
    return f"""你是 PairForge-AgentLab 中的一个独立执行会话。

1. 阅读 `{brief}`。
2. 同步 session revision。
3. 声明角色：explorer/modeler/builder/evaluator/red-team。
4. 将 observation、hypothesis、causal claim、decision、action、evidence 分开记录。
5. 认知变化必须 correction + supersedes。
6. 因果边必须提供 mechanism、confidence、evidence 与 falsifier。
7. 失败实验必须保留；不要把失败日志塞到地毯下面，地毯已经鼓成山了。
"""
