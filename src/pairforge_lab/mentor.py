from __future__ import annotations

import json

from .storage import LabStore
from .world_model import validate_world


def _card(title: str, plain: str, analogy: str, principle: str,
          evidence: list[str], limits: list[str], teach_back: str) -> str:
    evidence_text = "\n".join(f"- `{item}`" for item in evidence) or "- 暂无直接证据"
    limits_text = "\n".join(f"- {item}" for item in limits) or "- 暂无"
    return f"""# {title}

## 先讲人话
{plain}

## 类比
{analogy}

## 背后的工程思想
{principle}

## 证据
{evidence_text}

## 别急着封神
{limits_text}

## 费曼复述
{teach_back}
"""


def generate_digest(store: LabStore, initiative_id: str) -> dict:
    initiative = store.get_initiative(initiative_id)
    analyses = []
    analysis_dir = store.meta / "initiatives" / initiative_id / "analysis"
    for file in sorted(analysis_dir.glob("*.json")) if analysis_dir.exists() else []:
        try:
            analyses.append(json.loads(file.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            continue

    hypotheses = [row for row in store.hypotheses(initiative_id) if row["status"] == "ACTIVE"]
    experiments = list(store.experiments(initiative_id))
    world = validate_world(store, initiative_id)
    cards = []

    hermes_refs = []
    pattern_refs = []
    patterns = set()
    for analysis in analyses:
        hermes_refs.extend(analysis.get("skills", [])[:6])
        hermes_refs.extend(analysis.get("memory", [])[:6])
        for finding in analysis.get("patterns", []):
            patterns.add(finding["pattern"])
            pattern_refs.append(finding["file"])

    cards.append((
        "hermes",
        "Hermes：记忆、上下文、技能、工具不是一锅粥",
        _card(
            "Hermes：记忆、上下文、技能、工具不是一锅粥",
            "上下文帮助当前会话理解局面，记忆保存长期事实，技能保存可复用程序，工具负责真实动作。",
            "像教授的桌面：正在看的讲义是 context，长期笔记是 memory，实验步骤是 skill，显微镜是 tool。",
            "把四者混在一起会导致记忆污染、提示词膨胀和权限失控；分层后才能知道该学什么、该忘什么、谁能动手。",
            hermes_refs,
            ["PairForge 只生成导出包，不会替你自动写入正在运行的 Hermes 实例。"],
            "举一个你自己的信息，判断它应该进入 context、memory、skill 还是 tool contract，并说明原因。",
        ),
        "INFERRED" if hermes_refs else "GENERAL",
        hermes_refs,
    ))

    causal_refs = [f"node:{row['name']}" for row in store.nodes(initiative_id)]
    causal_refs.extend(f"edge:{row['id']}" for row in store.edges(initiative_id))
    cards.append((
        "causal",
        "因果世界模型：箭头不是装饰线",
        _card(
            "因果世界模型：箭头不是装饰线",
            "因果边声称的是：如果主动改变原因，在控制其他因素后，结果会按机制改变。",
            "看到公鸡叫和太阳升起同时发生，不代表把公鸡静音就能让太阳迟到。",
            "V10 要求 causal edge 带机制、置信度与证据，并用 intervention 和 falsifier 设计实验。",
            causal_refs,
            [
                f"当前 causal DAG cycle_detected={world['cycle_detected']}",
                f"低置信度因果边：{world['low_confidence_edges']}",
            ],
            "选一条边，说出相关性证据、可能混杂变量、最小干预和能推翻它的结果。",
        ),
        "CONFIRMED" if world["edge_count"] else "UNKNOWN",
        causal_refs,
    ))

    model_refs = [f"hypothesis:{row['id']}" for row in hypotheses]
    model_refs.extend(f"experiment:{row['id']}" for row in experiments)
    cards.append((
        "modeling",
        "建模：模型是压缩现实，不是替代现实",
        _card(
            "建模：模型是压缩现实，不是替代现实",
            "状态机、DAG、反馈环和世界模型都在丢掉细节，以换取可推理和可验证。",
            "地图不会画每一块石头；画得和现实一样大的地图，只能拿来给仓库挡雨。",
            "好模型必须声明边界、变量、转换规则和可观测量，并允许新证据把它改掉。",
            model_refs,
            ["当前模型可能遗漏隐藏状态、延迟反馈和非平稳环境。"],
            "说出当前模型刻意忽略了什么；这个忽略在什么条件下会让结论失效？",
        ),
        "INFERRED" if model_refs else "GENERAL",
        model_refs,
    ))

    cards.append((
        "open_source_engineering",
        "开源工程思想：不要只偷轮子，要偷轮子的受力结构",
        _card(
            "开源工程思想：不要只偷轮子，要偷轮子的受力结构",
            f"本次代码中检测到的设计线索包括：{', '.join(sorted(patterns)) or '暂未检测到稳定模式'}。",
            "看桥梁不只记住钢材牌子，而要看为什么用桁架、哪里承重、坏了如何隔离。",
            "Strategy、Adapter、Registry、Event Log、Eval Harness 等模式的价值来自它们解决的变化、边界和反馈问题，不来自类名好听。",
            pattern_refs[:20],
            ["静态正则只能发现模式线索，不能证明该设计真的合理。"],
            "挑一个检测到的模式：它保护了哪个变化点？代价是什么？什么时候不该用？",
        ),
        "INFERRED" if patterns else "UNKNOWN",
        pattern_refs[:20],
    ))

    out_dir = store.meta / "initiatives" / initiative_id / "knowledge"
    out_dir.mkdir(parents=True, exist_ok=True)
    output = [f"# PairForge Agent Lab 学习反哺：{initiative['title']}\n"]
    ids = []
    for domain, title, content, confidence, refs in cards:
        card_id = store.add_card(
            initiative_id, domain, title, content, confidence, refs
        )
        ids.append(card_id)
        output.append(content)
        output.append(f"\n> Card `{card_id}` | Confidence `{confidence}`\n")

    digest = out_dir / "LEARNING_DIGEST.md"
    digest.write_text("\n---\n".join(output), encoding="utf-8")

    quiz = out_dir / "QUIZ.md"
    quiz.write_text("""# Agent Lab 五分钟自测

1. 当前 initiative 中，哪些内容属于 Hermes context，哪些应成为长期 memory？
2. 选一条因果边，给出机制、混杂变量、intervention 与 falsifier。
3. 当前世界模型刻意忽略了什么？
4. 检测到的一个开源设计模式保护了哪个变化点？代价是什么？
5. 哪条高置信度结论其实还没有实验支持？
""", encoding="utf-8")
    return {"digest": str(digest), "quiz": str(quiz), "cards": ids}
