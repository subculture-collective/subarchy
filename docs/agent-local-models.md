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
another tailnet machine. Subarchy ships no model server and lists no models
until you ask: [[#Run a model on this machine|install one here]], or add a
model you already serve to `~/.config/subcult/agent-models.toml`:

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

## Run a model on this machine

A faster tailnet machine answers sooner, so prefer one if you have it. To run
Qwen3.5 4B here instead, pick a server:

| Server | Why | Service |
|---|---|---|
| Ollama (default) | Downloads other models by name | System service; starting it asks for your password |
| llama.cpp | Tighter sandbox, no cloud feature | User service, no password |

```sh
subcult model install              # asks which; or name ollama or llama-cpp
subcult model start                # runs until you stop it or shut down
subcult model status
subcult model stop
```

`install` shows the packages, the download of about 3 GB and what the model
will run on, and continues only when you type `yes`. It refuses without AVX2,
16 GB of memory or 5 GB of free disk. It also adds the model to
`agent-models.toml`, so the Agents panel gets a button for it.

The servers appear in `subcult app list --role model-server` like any other
choice of app. With both installed, `subcult app default model-server
llama-cpp` picks the one that `start` runs; only one runs at a time.

Neither starts by itself. While one runs, it answers this machine only
unless you [[#Share it with another device|share it]], and
uses at most 8 GB of memory, and it unloads the model after 5 idle minutes.
Any program you run can use it. To change a setting, add a file such as
`60-local.conf` beside Subarchy's `50-subarchy.conf`, in
`/etc/systemd/system/ollama.service.d/` or
`~/.config/systemd/user/llama-server.service.d/`.

On a laptop with an RTX 3050 Ti, a 3,200-token prompt was answered after
about 4 s; on its CPU alone that took over a minute
([[inference-runtime-measurements]]).

`subcult model remove <server>` removes the program and keeps its models.
`subcult model delete <server>` lists the downloaded models and their size,
then deletes them all, including any you added to Ollama yourself.

## Share it with another device

While the model runs, you can let other devices on your tailnet use it:

```sh
subcult model share laptop         # or several names
subcult model unshare
```

Only the devices you name get in. Each request is checked against
Tailscale's record of which device sent it, so there is no key to copy, and a
new device that takes an old name is refused. Anyone using a named device can
send prompts. Web pages are refused, and so is everything but the model list
and prompts; nobody can download or delete your models this way.

`share` names the devices and their owners and waits for `yes`, then prints
the entry to add to `agent-models.toml` on each device. Running it again
replaces the list. Sharing ends with `unshare`, with `subcult model stop`,
when you log out or when you restart. It does not come back by itself.
`subcult model status` shows who has access.

The model listens on port 9932 of this machine's Tailscale address only. It
does not use Tailscale Serve or Funnel, so it is never on the public
internet. Your tailnet's access rules still apply: if they block that port
between two devices, sharing cannot get around them.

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

Related: [[0047-ai-agents|ADR 0047]] · [[0072-inference-runtime|ADR 0072]] · [[calendar-sync|Calendar sync]]
