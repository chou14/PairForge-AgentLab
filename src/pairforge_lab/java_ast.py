from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import json
from typing import Iterable


class TreeSitterUnavailable(RuntimeError):
    pass


@dataclass
class AstNode:
    id: str
    kind: str
    label: str
    file: str
    start_line: int
    end_line: int
    text: str
    parent_id: str | None = None


@dataclass
class AstEdge:
    source: str
    target: str
    relation: str


def _load_parser():
    try:
        from tree_sitter import Language, Parser
        import tree_sitter_java
    except ImportError as exc:
        raise TreeSitterUnavailable(
            "Real Java AST requires tree-sitter and tree-sitter-java. "
            "Install this project with pip install -e ."
        ) from exc
    language = Language(tree_sitter_java.language())
    return Parser(language)


def _node_text(source: bytes, node, limit: int = 180) -> str:
    text = source[node.start_byte:node.end_byte].decode("utf-8", errors="ignore")
    text = " ".join(text.split())
    return text[:limit] + ("…" if len(text) > limit else "")


def _identifier(node, source: bytes) -> str:
    child = node.child_by_field_name("name")
    return _node_text(source, child, 100) if child else node.type


def _walk(node) -> Iterable:
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        stack.extend(reversed(current.children))


def parse_java_file(path: Path, root: Path | None = None) -> dict:
    parser = _load_parser()
    source = path.read_bytes()
    tree = parser.parse(source)
    relative = str(path.relative_to(root)) if root else str(path)
    nodes: list[AstNode] = []
    edges: list[AstEdge] = []
    classes: list[dict] = []
    calls: list[dict] = []
    sequence = 0

    interesting = {
        "class_declaration": "ClassDeclaration",
        "interface_declaration": "InterfaceDeclaration",
        "enum_declaration": "EnumDeclaration",
        "record_declaration": "RecordDeclaration",
        "method_declaration": "MethodDeclaration",
        "constructor_declaration": "ConstructorDeclaration",
        "if_statement": "IfStatement",
        "switch_expression": "SwitchExpression",
        "switch_statement": "SwitchStatement",
        "for_statement": "ForStatement",
        "enhanced_for_statement": "EnhancedForStatement",
        "while_statement": "WhileStatement",
        "do_statement": "DoStatement",
        "try_statement": "TryStatement",
        "catch_clause": "CatchClause",
        "return_statement": "ReturnStatement",
        "throw_statement": "ThrowStatement",
        "method_invocation": "MethodInvocation",
        "object_creation_expression": "ObjectCreationExpression",
        "assignment_expression": "AssignmentExpression",
        "lambda_expression": "LambdaExpression",
    }

    def visit(node, parent_interesting_id: str | None = None, class_name: str | None = None, method_name: str | None = None):
        nonlocal sequence
        current_parent = parent_interesting_id
        next_class = class_name
        next_method = method_name
        if node.type in interesting:
            sequence += 1
            kind = interesting[node.type]
            label = _identifier(node, source) if node.type.endswith("declaration") else kind
            if node.type == "method_invocation":
                obj = node.child_by_field_name("object")
                name = node.child_by_field_name("name")
                target = _node_text(source, obj, 80) if obj else "this"
                method = _node_text(source, name, 80) if name else _identifier(node, source)
                label = f"{target}.{method}()"
            elif node.type in {"if_statement", "while_statement", "for_statement", "enhanced_for_statement", "switch_statement", "switch_expression"}:
                cond = node.child_by_field_name("condition")
                label = f"{kind}: {_node_text(source, cond, 110) if cond else _node_text(source, node, 110)}"
            elif node.type == "return_statement":
                label = f"Return: {_node_text(source, node, 110)}"
            elif node.type == "throw_statement":
                label = f"Throw: {_node_text(source, node, 110)}"
            node_id = f"java_{abs(hash((relative, node.start_byte, node.end_byte, sequence)))}"
            item = AstNode(
                id=node_id,
                kind=kind,
                label=label,
                file=relative,
                start_line=node.start_point.row + 1,
                end_line=node.end_point.row + 1,
                text=_node_text(source, node),
                parent_id=parent_interesting_id,
            )
            nodes.append(item)
            if parent_interesting_id:
                edges.append(AstEdge(parent_interesting_id, node_id, "contains"))
            current_parent = node_id
            if node.type in {"class_declaration", "interface_declaration", "enum_declaration", "record_declaration"}:
                next_class = label
                classes.append({
                    "name": label,
                    "kind": kind,
                    "file": relative,
                    "line": node.start_point.row + 1,
                    "methods": [],
                })
            elif node.type in {"method_declaration", "constructor_declaration"}:
                next_method = label
                if classes:
                    classes[-1]["methods"].append({
                        "name": label,
                        "kind": kind,
                        "line": node.start_point.row + 1,
                        "signature": _node_text(source, node.child_by_field_name("name") or node, 120),
                    })
            elif node.type == "method_invocation":
                calls.append({
                    "class": class_name,
                    "method": method_name,
                    "call": label,
                    "file": relative,
                    "line": node.start_point.row + 1,
                    "node_id": node_id,
                })
        for child in node.children:
            visit(child, current_parent, next_class, next_method)

    visit(tree.root_node)
    errors = [
        {"type": n.type, "line": n.start_point.row + 1, "text": _node_text(source, n)}
        for n in _walk(tree.root_node) if n.is_error or n.is_missing
    ]
    return {
        "file": relative,
        "language": "java",
        "parser": "tree-sitter-java",
        "root_type": tree.root_node.type,
        "has_error": tree.root_node.has_error,
        "errors": errors,
        "classes": classes,
        "calls": calls,
        "nodes": [asdict(n) for n in nodes],
        "edges": [asdict(e) for e in edges],
    }


def scan_java_project(root: Path, *, max_files: int = 500) -> dict:
    root = root.resolve()
    files = sorted(root.rglob("*.java"))[:max_files]
    outputs = [parse_java_file(path, root) for path in files]
    nodes = [node for item in outputs for node in item["nodes"]]
    edges = [edge for item in outputs for edge in item["edges"]]
    classes = [cls for item in outputs for cls in item["classes"]]
    calls = [call for item in outputs for call in item["calls"]]
    class_by_simple = {c["name"]: c for c in classes}
    resolved_edges = []
    for call in calls:
        target = call["call"].split(".", 1)[0]
        normalized = target[:1].upper() + target[1:]
        candidate = next((name for name in class_by_simple if name.lower() in {target.lower(), normalized.lower(), (normalized + "Service").lower(), (normalized + "Mapper").lower(), (normalized + "Repository").lower()}), None)
        if candidate and call.get("class"):
            resolved_edges.append({"source": call["class"], "target": candidate, "label": call["call"]})
    mermaid = ["flowchart TD"]
    for node in nodes[:240]:
        safe = "n" + "".join(ch if ch.isalnum() else "_" for ch in node["id"])
        label = node["label"].replace('"', "'")
        mermaid.append(f'{safe}["{node["kind"]}<br/>{label}<br/>{node["file"]}:{node["start_line"]}"]')
    node_ids = {n["id"] for n in nodes[:240]}
    for edge in edges:
        if edge["source"] in node_ids and edge["target"] in node_ids:
            a = "n" + "".join(ch if ch.isalnum() else "_" for ch in edge["source"])
            b = "n" + "".join(ch if ch.isalnum() else "_" for ch in edge["target"])
            mermaid.append(f"{a} --> {b}")
    return {
        "kind": "backend",
        "framework": "Java/Spring",
        "parser": "tree-sitter-java",
        "root": str(root),
        "file_count": len(files),
        "files": outputs,
        "classes": classes,
        "calls": calls,
        "resolved_edges": resolved_edges,
        "nodes": nodes,
        "edges": edges,
        "has_error": any(item["has_error"] for item in outputs),
        "ast_mermaid": "\n".join(mermaid),
    }


def write_java_ast(root: Path, output: Path, *, max_files: int = 500) -> Path:
    data = scan_java_project(root, max_files=max_files)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return output
