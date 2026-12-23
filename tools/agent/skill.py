#!/usr/bin/env python3
"""Write the agent skill for Subarchy's own commands (ADR 0047, #324).

The source is tools/site/commands.json, the same file the manual's command
tables come from; `make manual-check` keeps it equal to
`subcult commands --json`. The output is one SKILL.md that Claude Code and
Codex both load. The core package installs it under
/usr/share/subcult/default/agents/skills/subarchy/, links it into Codex's
system skills (/etc/codex/skills), and the installer or a migration links
it into the user's ~/.claude/skills.

    tools/agent/skill.py           write default/agents/skills/subarchy/SKILL.md
    tools/agent/skill.py --check   fail if that file differs from commands.json
    tools/agent/skill.py --commands FILE --out FILE   another source or target
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
COMMANDS = ROOT / "tools" / "site" / "commands.json"
OUT = ROOT / "default" / "agents" / "skills" / "subarchy" / "SKILL.md"

HEAD = """---
name: subarchy
description: Operate a Subarchy system through its own `subcult` command line - themes, fonts, the bar, displays, power, updates, snapshots, Secure Boot, hardware setup, apps, agents and models. Use when the user asks to change or inspect something about this Subarchy machine, before editing its config files by hand.
---

# Subarchy's commands

Generated from `subcult commands --json` by `tools/agent/skill.py`; do not
edit by hand. `subcult` (also `sub`) runs `subcult <group> <action> [args]`.

## Rules

- Prefer a `subcult` command to editing files under `~/.config` or `/etc`:
  the commands keep Subarchy's defaults, the theme and the user's overrides
  apart. Files under `/usr/share/subcult` belong to the package; never
  edit them.
- Before running a command, read `subcult <group> <action> --help`; the
  table below is a summary. `subcult commands --json` lists what is
  installed now, and wins over this file if they differ.
- **sudo** marks commands that need administrator rights. They ask for the
  user's password; do not try to supply it. Give the user the command to
  run when you cannot answer a prompt.
- **dangerous** marks commands that change the system in ways that are hard
  to undo (disks, boot, keys, a reset). Tell the user what the command will
  do and get their confirmation before running one, even if they asked for
  the outcome.
- Commands with neither mark may still change settings; say what you
  changed afterwards.
- The online manual is https://subarchy.subcult.tv/docs/ and the offline
  copy opens with `subcult help manual`.
"""


def render(commands):
    groups = {}
    for c in commands:
        groups.setdefault(c["group"], []).append(c)
    out = [HEAD]
    for group in sorted(groups):
        out += [f"## {group}", "", "| Command | Summary | Marks |", "|---|---|---|"]
        for c in sorted(groups[group], key=lambda c: c["route"]):
            command = c["route"] + (f" {c['args']}" if c.get("args") else "")
            marks = ", ".join(m for m, on in (("sudo", c.get("requires_sudo")),
                                              ("dangerous", c.get("dangerous"))) if on)
            cell = command.replace("|", "\\|")
            summary = (c.get("summary") or "").replace("|", "\\|")
            out.append(f"| `{cell}` | {summary} | {marks} |")
        examples = [e for c in sorted(groups[group], key=lambda c: c["route"]) for e in c.get("examples") or []]
        if examples:
            out += ["", "```bash"] + examples + ["```"]
        out.append("")
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--commands", default=str(COMMANDS))
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args(argv)
    commands = json.loads(pathlib.Path(args.commands).read_text())["commands"]
    text = render(commands)
    out = pathlib.Path(args.out)
    if args.check:
        if not out.is_file() or out.read_text() != text:
            print(f"agent skill: {out} is out of date, run tools/agent/skill.py", file=sys.stderr)
            return 1
        print(f"agent skill: ok ({len(commands)} commands)")
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    print(f"agent skill: wrote {out} ({len(commands)} commands)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
