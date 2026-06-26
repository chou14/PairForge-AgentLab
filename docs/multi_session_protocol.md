# 多会话 / 多 Agent 连续性

```mermaid
flowchart TD
Goal["Initiative goal"] --> Ledger["Canonical initiative ledger"]
Ledger --> H1["Hermes session: explorer"]
Ledger --> C1["Codex session: modeler"]
Ledger --> H2["Hermes session: evaluator"]
H1 --> Events["Externalized events"]
C1 --> Events
H2 --> Events
Events --> Correction["Correction / supersede"]
Events --> Delegation["Delegation / authority"]
Events --> Reconcile["Claim reconciliation"]
Reconcile --> Brief["Shared session brief"]
Brief --> H1
Brief --> C1
Brief --> H2
```

V10 不尝试拼接三个聊天窗口的全部文本，而是抽取跨会话必须共享的高价值状态：

- observation
- hypothesis
- causal claim
- decision
- action
- evidence
- correction
- delegation

这样能保留责任链，又不会让上下文变成一锅 20 万 token 的认知粥。
