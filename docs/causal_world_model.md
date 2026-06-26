# 因果世界模型

## 节点

变量、状态、干预、结果、环境因素或隐藏因素。

## 边

- `causes`：直接促成。
- `enables`：提供必要或促进条件。
- `inhibits`：抑制。
- `observes`：仅观测关系。
- `correlates`：相关，不声称因果。
- `confounds`：混杂。

## 规则

因果边必须包含：

1. mechanism
2. confidence
3. evidence
4. 可设计的 intervention
5. falsifier

```mermaid
flowchart LR
Observation --> Hypothesis
Hypothesis --> Variables
Variables --> CausalDAG
CausalDAG --> Intervention
Intervention --> Outcome
Outcome --> Update["Update / Falsify model"]
```

V10 的世界模型是工程建模辅助，不是万能真理机。隐藏变量、反馈环和时延仍需显式处理。
