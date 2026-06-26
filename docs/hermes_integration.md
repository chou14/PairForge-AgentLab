# Hermes 集成

PairForge 把 Hermes 看成长期执行 Agent，而不是重新实现 Hermes。

`pairforge-lab hermes export` 会生成：

```text
.hermes-export/
├── HERMES_CONTEXT.md
├── skills/
│   └── pairforge-v10/
│       └── SKILL.md
└── memory_candidates.json
```

- `HERMES_CONTEXT.md`：当前 initiative 的共享事实、假设、因果图和实验。
- `SKILL.md`：跨会话记录、纠偏和实验纪律。
- `memory_candidates.json`：从学习卡中筛出的长期记忆候选。

它不会直接写入你正在运行的 Hermes 内存，也不会代替 Hermes 的工具权限与安全配置。
