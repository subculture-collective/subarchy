#!/usr/bin/env python3
"""The agent skill (#324): tools/agent/skill.py against a fixture registry,
and the committed skill against the manual's commands.json."""
import importlib.util
import json
import pathlib
import re
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("skill", ROOT / "tools" / "agent" / "skill.py")
skill = importlib.util.module_from_spec(spec)
spec.loader.exec_module(skill)
FIXTURE = ROOT / "tools" / "test" / "fixtures" / "agent-skill" / "commands.json"


class AgentSkill(unittest.TestCase):
    def test_fixture_output(self):
        text = skill.render(json.loads(FIXTURE.read_text())["commands"])
        body = text[len(skill.HEAD) + 1:]
        self.assertEqual(body, """## disk

| Command | Summary | Marks |
|---|---|---|
| `subcult disk wipe <a \\| b>` | Wipe a \\| b | sudo, dangerous |

## theme

| Command | Summary | Marks |
|---|---|---|
| `subcult theme list` | List themes |  |
| `subcult theme set <name>` | Apply a theme |  |

```bash
subcult theme set subcult-minimal
```
""")

    def test_frontmatter_loads_in_both_agents(self):
        # Codex and Claude Code need name and a one-line description.
        m = re.match(r"---\nname: ([a-z-]+)\ndescription: (.+)\n---\n", skill.HEAD)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), "subarchy")
        self.assertLess(len(m.group(2)), 1024)

    def test_check_fails_on_a_stale_skill(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "SKILL.md"
            args = ["--commands", str(FIXTURE), "--out", str(out)]
            self.assertEqual(skill.main(["--check"] + args), 1)
            self.assertEqual(skill.main(args), 0)
            self.assertEqual(skill.main(["--check"] + args), 0)
            out.write_text(out.read_text().replace("subcult theme list", "x"))
            self.assertEqual(skill.main(["--check"] + args), 1)

    def test_committed_skill_names_every_command(self):
        text = skill.OUT.read_text()
        commands = json.loads(skill.COMMANDS.read_text())["commands"]
        for c in commands:
            self.assertIn(f"| `{c['route']}", text, c["route"])
        self.assertNotRegex(text, r"/home/|onnwee|token=")


if __name__ == "__main__":
    unittest.main()
