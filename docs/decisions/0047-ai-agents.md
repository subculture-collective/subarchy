---
title: "ADR 0047: AI agent integration"
type: decision
status: accepted
adr: 47
created: 2026-11-06
updated: 2026-12-23
tags: [decision, adr, apps, ai]
aliases: [ADR 0047, A8, AI agents]
---

# ADR 0047: AI agent integration

Decision map item A8. Accepted 2026-11-06.

## Decision

Built into the base system, lighter than Omarchy:

- **Default agent**: a role in the app list
  ([[0044-default-apps|ADR 0044]]), set with the default picker, with a
  launcher command and keybinding.
- **Usage widget**: the bar widget showing usage, limits and pace per agent,
  ported to Subarchy's plugin API ([[0035-plugin-api|ADR 0035]]).
- **Agent skills** for Subarchy's own commands, generated from the CLI's
  `commands --json` ([[0046-distribution-cli|ADR 0046]]), so agents can
  operate the system.
- **Sign-in** stays with each tool (`claude`, `codex` and so on). Subarchy
  does not manage agent accounts.

## Options considered

| Option | Why not chosen |
|---|---|
| Full Omarchy parity | `omarchy agent account` (add, copy, exec, home, list, mode, remove, rename, state, transfer, use) plus 23 usage providers is a large surface to maintain. |
| Optional add-on | The owner uses agents daily; they belong in the base. |

## Borrowed from Omarchy

- The `omarchy.agents` bar widget and the `omarchy agent usage <provider>`
  readers for the providers the owner uses.
- `default/agents/skills/` (`omarchy`, `omarchy-app`, `diagnose-crash`) as
  models for Subarchy's skills.
- `omarchy default agent` and its launcher.

## Consequences

- Usage readers depend on each provider's local files or APIs and break when
  those change; each reader needs a test fixture.
- Agent CLIs install through mise or the app installer, not as system
  packages ([[0028-developer-toolchains|ADR 0028]]).
- Dictation (voxtype on the Linux workstation) is a separate app-list role.
- Browser control comes from the Chromium extensions in
  [[0042-browser|ADR 0042]]; desktop control from Subarchy's MCP server in
  [[0059-agent-desktop-control|ADR 0059]].

## Progress

- 2026-11-08: the usage widget (`subcult.agents`, off by default, issue
  #92). `subcult agent usage` (`internal/agentusage`) reads Claude Code's
  transcripts and Codex's rollouts for tokens today and this week, the
  pace over the last hour and the rate limits Codex writes to disk; Claude
  Code keeps none locally, so the widget shows its tokens instead. A cache
  keyed by file size and modification time keeps a refresh to the sessions
  still running (about 0.2 s warm on the Linux workstation, 2 s cold). Two providers
  for now; the Omarchy readers that call provider APIs were not ported.
- 2026-12-19: the panel starts and resumes agents (issue #384). `subcult
  agent launch <agent> [--resume]` replaces itself with the tool, so
  accounts, settings and defaults stay the tool's, and it passes no prompt.
  Resume opens the tool's own picker: `claude --resume`, started in the
  folder of the newest session because that picker lists one project at a
  time, and `codex resume --all` (flags checked against Claude Code 2.1.353
  and Codex 0.179.0). A rate-limit window that has reset since Codex wrote
  it no longer counts in the bar.
- 2026-12-19: Codex can start against one of the user's local or tailnet
  models ([[agent-local-models|Local models for agents]], issue #403) through
  per-session `-c` overrides. Claude Code is left out: an `env` block in its
  settings outranks the process environment, so a session pointed elsewhere
  by variables could keep the user's gateway or token, and `--settings`,
  which outranks that, would need the key in an argument or a file. The key
  stays in the keyring and nothing falls back to a cloud model.
- 2026-12-23: the agent skill for Subarchy's commands is built (#324).
  `tools/agent/skill.py` writes `default/agents/skills/subarchy/SKILL.md`
  from `tools/site/commands.json`, the file the manual's command tables
  come from, so `make manual-check` and the skill's `--check` (both in
  `make verify`) fail when a command is missing from either. The skill
  marks commands that need sudo and those marked dangerous, and tells the
  agent to ask before a dangerous one. The metadata has no read-only
  field, so the skill does not say which commands only read. Codex loads
  it from `/etc/codex/skills/subarchy`, a link the package installs;
  Claude Code reads skills only from the user's `~/.claude/skills`, where
  the installer and a migration add a link. The Omarchy skills for apps
  and crash diagnosis were not ported.

Related: [[decision-map|Decision map]] · [[0046-distribution-cli|ADR 0046]] · [[0044-default-apps|ADR 0044]]
