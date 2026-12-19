---
title: "Local models for agents"
type: guide
status: active
created: 2026-12-19
updated: 2026-12-19
tags: [guide, ai, shell]
aliases: [Agent local models, agent-models.toml]
---

# Local models for agents

Codex can run a session against a model you serve on this machine or on
another tailnet machine. Subarchy installs no model server and lists no
models itself; you add each one to `~/.config/subcult/agent-models.toml`:

```toml
schema = 1

[[model]]
name = "desk"                        # the button's name
url = "http://127.0.0.1:11434/v1"    # the API base
model = "your-model:tag"             # as the server's /models lists it
```

The server has to offer the OpenAI Responses API (`/responses`) and a model
list (`/models`) under `url`. The host has to resolve only to this machine
or to Tailscale addresses; LAN and public addresses are refused.
Ollama's cloud models are refused as well, because a local Ollama sends their
prompts on to ollama.com. Subarchy recognises them by Ollama's own model list
and by names ending in `cloud`; it cannot tell when another kind of server
forwards prompts.

If the server wants a key, add `key = true` to the entry and store the key
in the keyring:

```sh
secret-tool store --label "Model desk" service subcult-agent-model model desk
```

## Start a session

Press **New session on desk** in the Agents panel, or run
`subcult agent launch codex --model desk`. The terminal shows the
destination and model, checks that the server answers and has the model, and
waits for Enter. If the server is offline, refuses the key or lacks the
model, it says so and Codex does not start. If the server goes away during a
session, Codex reports the error; it does not switch to another provider.

## What changes

Only that session. The overrides are arguments to Codex, which outrank
`~/.codex/config.toml` without writing to it. Your OpenAI login is not sent
to the server. Web search and Codex's analytics are off for the session.
Codex itself can still contact OpenAI and GitHub, for example to check for
updates, and MCP servers or agent roles in your Codex config keep their own
settings.

Remove the entry to remove the button. Clear its key with
`secret-tool clear service subcult-agent-model model desk`.

## Other agents

Claude Code is not offered. Its endpoint comes from environment variables,
and an `env` block in its settings outranks them, so a session could keep
your usual gateway or token.

Related: [[0047-ai-agents|ADR 0047]] · [[calendar-sync|Calendar sync]]
