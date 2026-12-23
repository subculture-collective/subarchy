#!/usr/bin/env bash
# The agent skill for subcult's commands (ADR 0047, #324): Claude Code reads
# skills only from ~/.claude/skills, so link Subarchy's there. Codex finds it
# in /etc/codex/skills, which the package installs. A skill of the same name
# that the user made is left alone.
link=$HOME/.claude/skills/subarchy
skill=/usr/share/subcult/default/agents/skills/subarchy
[[ -e $link || -L $link ]] && exit 0
mkdir -p "$HOME/.claude/skills"
ln -s "$skill" "$link"
