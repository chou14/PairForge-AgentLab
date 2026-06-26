# Codex Exec and MCP

## Codex Exec

Run `pairforge-lab codex doctor` before real execution. PairForge writes prompts, JSONL events, final output and metadata under the initiative directory. Default sandbox is read-only. Use workspace-write only for an explicitly approved experiment or build slice.

## MCP

Start the stdio server with:

```bash
pairforge-lab --workspace /absolute/state/path mcp serve
```

The server supports initialize, tools/list, tools/call, resources/list and resources/read. See `integrations/codex_mcp_config.example.toml`.
