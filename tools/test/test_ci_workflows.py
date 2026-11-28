#!/usr/bin/env python3
"""Check how the Gitea main-branch workflows share the single subarchy-kvm slot.

On 2026-11-20 the packages publish job waited behind ISO runs on the one
slot for hours, and an ISO run scheduled before its commit's packages were
published could not find new pins (#264). A main push must therefore start
one run on that label, whose ISO job waits for the publish job.

Since #350 that run publishes to edge only. Stable receives a build from
promote.yml, which the weekly snapshot run or the owner starts, and only once
that build's iso-net job passed.
"""

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".gitea/workflows"


def load(name):
    """Split a workflow into its top-level sections and its jobs, as text.

    Plain text, not YAML: the Ubuntu verify jobs need not have PyYAML.
    """
    text = (WORKFLOWS / name).read_text()
    sections = dict(re.findall(r"^([a-z]\w*):\n((?:(?:[ #].*)?\n)*)", text, re.M))
    jobs = dict(re.findall(r"^  ([\w-]+):\n((?:(?:    .*)?\n)*)", sections["jobs"], re.M))
    return sections, jobs


def field(job, key):
    found = re.search(rf"^    {key}: (.*)$", job, re.M)
    return found and found.group(1)


def steps(job):
    return job.split("\n    steps:\n", 1)[1]


class MainBranchQueue(unittest.TestCase):
    def test_one_workflow_uses_the_kvm_slot_on_a_main_push(self):
        users = []
        for path in sorted(WORKFLOWS.glob("*.yml")):
            sections, jobs = load(path.name)
            kvm = [job for job in jobs.values() if field(job, "runs-on") == "subarchy-kvm"]
            if kvm and re.search(r"^    branches: \[main\]$", sections["on"], re.M):
                users.append(path.name)
        self.assertEqual(users, ["packages.yml"])

    def test_iso_runs_after_publish(self):
        _, jobs = load("packages.yml")
        net = jobs["iso-net"]
        self.assertEqual(field(net, "needs"), "publish")
        self.assertEqual(field(net, "if"), field(jobs["publish"], "if"))
        self.assertIn("tools/ci/build-iso.sh net", steps(net))
        self.assertIn("tools/ci/install-test.sh net", steps(net))

    def test_iso_workflow_keeps_tags_and_manual_runs(self):
        sections, jobs = load("iso.yml")
        self.assertEqual(sections["on"], "  push:\n    tags: ['v*']\n  workflow_dispatch:\n\n")
        self.assertIsNone(field(jobs["net"], "if"))

    def test_full_online_runs_only_on_tags_and_manual_runs(self):
        # #337: the guided online install of the full image, on the single slot.
        _, jobs = load("iso.yml")
        online = jobs["full-online"]
        self.assertEqual(field(online, "if"), field(jobs["full"], "if"))
        self.assertEqual(field(online, "runs-on"), "subarchy-kvm")
        self.assertEqual(field(online, "timeout-minutes"), "120")
        self.assertIn("tools/ci/build-iso.sh full", steps(online))
        self.assertIn("tools/ci/install-test.sh full-online", steps(online))
        for job in load("packages.yml")[1].values():
            self.assertNotIn("full-online", job)

    def test_both_net_jobs_run_the_same_steps(self):
        # The main-push copy must not drift from the tag and manual one.
        self.assertEqual(steps(load("packages.yml")[1]["iso-net"]).rstrip(),
                         steps(load("iso.yml")[1]["net"]).rstrip())


def step_list(job):
    """A job's steps, as text, one per `- ` item."""
    return [text for text in re.split(r"(?m)^      - ", steps(job)) if text.strip()]


def step(job, needle):
    found = [text for text in step_list(job) if needle in text]
    assert len(found) == 1, f"{len(found)} steps contain {needle!r}"
    return found[0]


MAIN_PUSH = "github.event_name == 'push' && github.ref == 'refs/heads/main'"


class Channels(unittest.TestCase):
    """#350: main publishes to edge only, and stable receives a build only by
    promotion, once its ISO build and install test passed."""

    def test_a_main_push_publishes_to_edge_only(self):
        _, jobs = load("packages.yml")
        publish = steps(jobs["publish"])
        self.assertIn("python3 tools/ci/publish-packages.py", publish)
        self.assertIn("/arch/edge/$arch", publish)
        self.assertNotIn("stable", publish)
        builder = (ROOT / "tools/ci/build-packages.sh").read_text()
        self.assertIn('--served edge "$file"', builder)
        self.assertNotIn("for channel in stable", builder)

    def test_a_tag_builds_and_publishes_nothing(self):
        sections, jobs = load("packages.yml")
        self.assertEqual(sections["on"], "  push:\n    branches: [main]\n    tags: ['v*']\n\n")
        self.assertIsNone(field(jobs["build"], "if"))
        for name in ("publish", "iso-net"):
            self.assertEqual(field(jobs[name], "if"), MAIN_PUSH)
        self.assertEqual(set(jobs), {"build", "publish", "iso-net"})

    def test_ci_tests_the_commits_packages_and_users_stay_on_stable(self):
        # The ISO build takes pins from edge, where its own commit's are; the
        # net install test installs from the checkout's build/repo. The
        # installer itself still puts users on stable.
        self.assertIn("\nregistry=https://git.subcult.tv/api/packages/subculture-collective/arch/edge\n",
                      (ROOT / "tools/ci/build-iso.sh").read_text())
        self.assertIn('" --repo file:///run/src/build/repo" if net', (ROOT / "tools/iso/install-test.py").read_text())
        self.assertIn("defaultRepo = channel.RepoServer(channel.Stable)", (ROOT / "cmd/subarchy-setup/main.go").read_text())
        self.assertIn("subcult-channel set stable --quiet", (ROOT / "install/subarchy-install").read_text())

    def test_promotion_runs_by_dispatch_on_main(self):
        sections, jobs = load("promote.yml")
        self.assertTrue(sections["on"].startswith("  workflow_dispatch:\n    inputs:\n      commit:\n"))
        self.assertNotRegex(sections["on"], r"(?m)^  (push|schedule|pull_request)")
        self.assertEqual(sections["permissions"], "  contents: read\n  actions: read\n\n")
        self.assertEqual(set(jobs), {"promote"})
        job = jobs["promote"]
        self.assertEqual(field(job, "if"), "github.ref == 'refs/heads/main'")
        self.assertEqual(field(job, "runs-on"), "subarchy-kvm")

    def test_each_promotion_step_gets_only_its_token(self):
        job = load("promote.yml")[1]["promote"]
        pick = step(job, "promote-stable.py pick")
        self.assertIn("GITEA_TOKEN: ${{ secrets.GITEA_TOKEN }}", pick)
        self.assertIn("COMMIT: ${{ github.event.inputs.commit }}", pick)
        listing = step(job, "tools/ci/package-files.sh")
        copy = step(job, "promote-stable.py copy")
        self.assertIn("SUBARCHY_PACKAGE_TOKEN: ${{ secrets.SUBARCHY_PACKAGE_TOKEN }}", copy)
        check = step(job, "/arch/stable/$arch")
        self.assertIn("SigLevel = Required", check)
        for text in (pick, listing, check):
            self.assertNotIn("SUBARCHY_PACKAGE_TOKEN", text)
        for text in (listing, copy, check):
            self.assertNotIn("GITEA_TOKEN", text)
        order = [step_list(job).index(text) for text in (pick, listing, copy, check)]
        self.assertEqual(order, sorted(order))

    def test_only_publish_and_promote_hold_the_package_token(self):
        holders = sorted(f"{path.name}:{name}" for path in WORKFLOWS.glob("*.yml")
                         for name, job in load(path.name)[1].items() if "SUBARCHY_PACKAGE_TOKEN" in job)
        self.assertEqual(holders, ["packages.yml:publish", "promote.yml:promote"])

    def test_the_weekly_snapshot_run_starts_the_promotion(self):
        script = (ROOT / "tools/ci/advance-snapshot.sh").read_text()
        start = script.index("/actions/workflows/promote.yml/dispatches")
        # Before any of the early exits, so a week without a new date still promotes.
        self.assertLess(start, script.index("is not newer"))
        self.assertLess(script.index('flock -n 9'), start)
        self.assertIn('if [[ ${SUBARCHY_SNAPSHOT_DRY:-0} != 1 ]]; then\n  answer=$(tea api --login subcult-agent -i', script)


if __name__ == "__main__":
    unittest.main()
