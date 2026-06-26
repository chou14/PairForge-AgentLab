from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
import json
import re

from .storage import LabStore
from .utils import safe_node


def detect_route(path: Path) -> dict:
    markers = []
    scores = {"hermes": 0, "harness": 0, "general_code": 0}
    lower_names = {p.name.lower() for p in path.iterdir()} if path.exists() else set()

    if "skills" in lower_names:
        scores["hermes"] += 2
        scores["harness"] += 1
        markers.append("skills/")
    if "memory" in lower_names or "memories" in lower_names:
        scores["hermes"] += 2
        markers.append("memory/")
    if ".hermes" in lower_names or any("hermes" in name for name in lower_names):
        scores["hermes"] += 4
        markers.append("hermes-marker")
    for marker in ("agents", "prompts", "evals", "tools", "toolsets"):
        if marker in lower_names:
            scores["harness"] += 2
            markers.append(marker + "/")
    if (path / "AGENTS.md").exists():
        scores["harness"] += 2
        markers.append("AGENTS.md")
    if any(path.rglob("*.py")) or any(path.rglob("*.ts")) or any(path.rglob("*.java")):
        scores["general_code"] += 2
        markers.append("source-files")

    route = max(scores, key=scores.get)
    if scores[route] == 0:
        route = "research"
    total = sum(scores.values()) or 1
    confidence = round(scores.get(route, 1) / total, 2)
    return {"route": route, "confidence": confidence, "scores": scores, "markers": markers}


def pattern_findings(path: Path, max_files: int = 500) -> list[dict]:
    findings = []
    patterns = {
        "Strategy": re.compile(r"\bclass\s+\w*Strategy\b|Protocol\)|ABC\)"),
        "Adapter": re.compile(r"\bclass\s+\w*Adapter\b"),
        "Registry": re.compile(r"\b(registry|register_plugin|register_tool)\b", re.I),
        "State Machine": re.compile(r"\b(state_machine|StateMachine|transition)\b"),
        "Event Log": re.compile(r"\b(event_log|events\.jsonl|append_event|audit)\b", re.I),
        "Evaluation Harness": re.compile(r"\b(eval|evaluator|benchmark|golden_case)\b", re.I),
        "Plugin System": re.compile(r"\b(plugin|entry_points|hook)\b", re.I),
        "Memory Layer": re.compile(r"\b(memory|context_store|long_term)\b", re.I),
    }
    files = []
    for suffix in ("*.py", "*.ts", "*.js", "*.java", "*.md", "*.toml", "*.yaml", "*.yml"):
        files.extend(path.rglob(suffix))
    for file in files[:max_files]:
        text = file.read_text(encoding="utf-8", errors="ignore")
        for name, regex in patterns.items():
            if regex.search(text):
                findings.append({
                    "pattern": name,
                    "file": str(file.relative_to(path)),
                    "evidence": regex.pattern,
                })
    unique = {}
    for finding in findings:
        unique.setdefault((finding["pattern"], finding["file"]), finding)
    return list(unique.values())


def inspect_common(path: Path, route: str) -> dict:
    skills = [str(p.relative_to(path)) for p in path.rglob("SKILL.md")][:100]
    agents = [
        str(p.relative_to(path)) for p in list(path.rglob("*agent*.py")) + list(path.rglob("*agent*.md"))
    ][:100]
    tools = [
        str(p.relative_to(path)) for p in list(path.rglob("*tool*.py")) + list(path.rglob("*mcp*.json"))
    ][:100]
    memory = [
        str(p.relative_to(path)) for p in list(path.rglob("*memory*")) + list(path.rglob("*context*.md"))
        if p.is_file()
    ][:100]
    patterns = pattern_findings(path)

    ast = ["flowchart TD", f'Root["{path.name}<br/>{route}"]']
    for index, (label, items) in enumerate(
        (("Skills", skills), ("Agents", agents), ("Tools", tools), ("Memory", memory))
    ):
        node = f"N{index}"
        ast.append(f'Root --> {node}["{label}: {len(items)}"]')
        for item_index, item in enumerate(items[:5]):
            ast.append(f'{node} --> {node}_{item_index}["{item}"]')

    dag = [
        "flowchart LR",
        'Input["Task / Message"] --> Context["Context files"]',
        'Context --> Planner["Planner / Router"]',
        'Planner --> Tools["Tools / Skills"]',
        'Tools --> Environment["Environment"]',
        'Environment --> Evaluator["Evaluation"]',
        'Evaluator --> Memory["Memory candidate"]',
        'Memory --> Context',
    ]

    keywords = """SESSION
 ├── SESSION_START
 ├── SESSION_STALE_CONTEXT
DELEGATION
 ├── DELEGATION_GRANTED
 ├── AUTHORITY_SCOPE
TOOL
 ├── TOOL_CALL_START
 ├── TOOL_CALL_RESULT
MEMORY
 ├── MEMORY_CANDIDATE
 ├── MEMORY_REJECTED
EXPERIMENT
 ├── INTERVENTION_START
 ├── OBSERVATION_RECORDED
 └── HYPOTHESIS_FALSIFIED"""

    java_ast = None
    if any(path.rglob("*.java")):
        try:
            from .java_ast import scan_java_project
            java_ast = scan_java_project(path, max_files=200)
        except Exception as exc:
            java_ast = {"status": "UNKNOWN", "detail": str(exc)}

    return {
        "route": route,
        "skills": skills,
        "agents": agents,
        "tools": tools,
        "memory": memory,
        "patterns": patterns,
        "java_ast": java_ast,
        "ast_mermaid": java_ast.get("ast_mermaid") if isinstance(java_ast, dict) and java_ast.get("ast_mermaid") else "\n".join(ast),
        "dag_mermaid": "\n".join(dag),
        "keyword_tree": keywords,
    }


class InspectStrategy(ABC):
    @abstractmethod
    def inspect(self, path: Path) -> dict:
        raise NotImplementedError


class HermesStrategy(InspectStrategy):
    def inspect(self, path: Path) -> dict:
        data = inspect_common(path, "hermes")
        data["focus"] = [
            "persistent memory boundaries",
            "skills as procedural knowledge",
            "tool authority",
            "session continuity",
        ]
        return data


class HarnessStrategy(InspectStrategy):
    def inspect(self, path: Path) -> dict:
        data = inspect_common(path, "harness")
        data["focus"] = [
            "planner-executor-evaluator loop",
            "evaluation cases",
            "tool contracts",
            "observability",
        ]
        return data


class GeneralCodeStrategy(InspectStrategy):
    def inspect(self, path: Path) -> dict:
        data = inspect_common(path, "general_code")
        data["focus"] = ["architecture patterns", "interfaces", "tests", "configuration"]
        return data


class ResearchStrategy(InspectStrategy):
    def inspect(self, path: Path) -> dict:
        return {
            "route": "research",
            "focus": ["questions", "hypotheses", "causal variables", "experiments"],
            "skills": [],
            "agents": [],
            "tools": [],
            "memory": [],
            "patterns": [],
            "ast_mermaid": 'flowchart TD\nQuestion --> Hypothesis --> Model --> Experiment',
            "dag_mermaid": 'flowchart LR\nObserve --> Hypothesize --> Intervene --> Measure --> Update',
            "keyword_tree": "RESEARCH\n ├── QUESTION_OPEN\n ├── HYPOTHESIS_ACTIVE\n └── EXPERIMENT_RESULT",
        }


def inspect_roots(store: LabStore, initiative_id: str) -> list[dict]:
    strategies = {
        "hermes": HermesStrategy(),
        "harness": HarnessStrategy(),
        "general_code": GeneralCodeStrategy(),
        "research": ResearchStrategy(),
    }
    output_dir = store.meta / "initiatives" / initiative_id / "analysis"
    output_dir.mkdir(parents=True, exist_ok=True)
    outputs = []
    for root in store.roots(initiative_id):
        path = Path(root["path"])
        detection = detect_route(path)
        strategy = strategies[detection["route"]]
        result = strategy.inspect(path)
        result["detection"] = detection
        result["label"] = root["label"]
        result["path"] = str(path)
        store.update_root(root["id"], detection["route"], detection)
        target = output_dir / f"{root['label']}.json"
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        outputs.append(result)
    return outputs
