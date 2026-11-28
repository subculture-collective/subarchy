#!/usr/bin/env python3
"""tools/ci/check-package-coverage.py (#339): what the scanner finds in each
kind of shipped file, how the table is checked, and the requirements that
once reached existing installs only through a migration."""

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("coverage", ROOT / "tools/ci/check-package-coverage.py")
cov = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cov)


def commands(scan):
    return [f.name for f in scan.found
            if not (f.shell and (f.name in cov.BUILTINS or f.name in scan.defined))]


def shell(text, live=False):
    scan = cov.Scan("x.sh", live)
    scan.shell(text)
    return commands(scan)


class Shell(unittest.TestCase):
    def test_commands_after_separators_and_keywords(self):
        found = shell("if foo; then bar | baz && qux || quux; fi\nwhile w; do d & done\n{ g; }\n(s)\n! n")
        self.assertEqual(found, ["foo", "bar", "baz", "qux", "quux", "w", "d", "g", "s", "n"])

    def test_wrappers_run_the_next_command(self):
        found = shell("sudo -u root pacman -S x\nenv A=1 B=2 jq .\n"
                      "flock /run/l systemd-run --property=After=x /usr/bin/subcult-power-auto\n"
                      "uwsm-app -- xdg-open f\ntimeout 5 curl x\nsetpriv --reuid=1 -- env X=1 notify-send hi")
        self.assertEqual(found, ["sudo", "pacman", "env", "jq", "flock", "systemd-run", "subcult-power-auto",
                                 "uwsm-app", "xdg-open", "timeout", "curl", "setpriv", "env", "notify-send"])

    def test_a_wrapper_runs_a_program_not_a_builtin(self):
        self.assertEqual(shell("sudo true"), ["sudo", "true"])
        self.assertEqual(shell("true"), [])

    def test_arch_chroot_runs_in_the_new_system(self):
        scan = cov.Scan("install/subarchy-install", live=True)
        scan.shell('arch-chroot "$target" runuser -u "$user" -- pult apply')
        self.assertEqual([(f.name, f.live) for f in scan.found],
                         [("arch-chroot", True), ("runuser", False), ("pult", False)])

    def test_substitutions(self):
        found = shell('x=$(grep a b | sed s/a/b/)\necho "$(date +%s) `hostname`" ${v:-$(id -un)}\n'
                      'diff <(sort a) b\nn=$((1 + $(nproc)))')
        self.assertEqual(sorted(found), ["date", "diff", "grep", "hostname", "id", "nproc", "sed", "sort"])

    def test_scripts_written_out(self):
        found = shell("sh -c 'linecast --json'\neval 'starship init zsh'\nalias ls='eza -l'\n"
                      "trap 'rm -f \"$tmp\"' EXIT\nls\nbash -euc \"jq .\"")
        self.assertEqual(found, ["sh", "linecast", "starship", "eza", "rm", "bash", "jq"])

    def test_command_v_names(self):
        self.assertEqual(shell("command -v tailscale >/dev/null || exit 127"), ["tailscale"])

    def test_words_that_are_not_commands(self):
        text = """
cat <<'EOF' >out
notacommand here
EOF
case $x in
  start|stop) svc "$x" ;;
  (*) other ;;
esac
f() { inner; }
function g { :; }
function h { fninner; }
f; g; h
((n++))
if ((n > 2)); then :; fi
for ((i = 0; i < 3; i++)); do :; done
for word in a b; do :; done
[[ -n $y && $z == w ]]
v=1 w=2
a=(one two)
echo hi > target 2>&1
# comment word
"$cmd" arg
${cmd} arg
"""
        self.assertEqual(shell(text), ["cat", "svc", "other", "inner", "fninner"])


class OtherLanguages(unittest.TestCase):
    def test_javascript_and_qml(self):
        text = """
function fetchCommand(x) { return ["curl", "-sf", x] }
function command(on) { return on ? ["hyprctl", "reload"] : ["hyprctl", "eval", x] }
function other() { return ["critical", "x"] }
const names = ["weather", "moon"]
Process { command: ["fc-match", "-f", "%{family}", "monospace"] }
p.command = ["qalc", e]
Quickshell.execDetached(["uwsm-app", "--", "xdg-open", url])
Quickshell.execDetached(["sh", "-c", 'sleep 0.2; exec wtype -- "$1"', "sh", t])
// Quickshell.execDetached(["commented"])
const script = 'for c in ' + LIST.join(" ") + '; do linecast "$c" || echo null; done'
function almanacCommand(l) { return ["sh", "-c", script, "sh", l] }
"""
        scan = cov.Scan("a.js")
        scan.js(text, cov.js_constants([("a.js", text)]))
        self.assertEqual(commands(scan), ["curl", "hyprctl", "hyprctl", "fc-match", "qalc", "uwsm-app",
                                          "xdg-open", "sh", "sleep", "wtype", "linecast", "sh"])

    def test_go(self):
        text = r"""
out, err := exec.Command("lsblk", "-J").Output()
exec.CommandContext(ctx, "gws", args...)
r.Run(ctx, "sudo", "pacman", "-Syu")
if u.R.Has("snapper") {}
a.output([]string{"wl-paste", "--list-types"}, nil)
return []Step{{Argv: append([]string{"flatpak", "install"}, p...)}}
b.WriteString("    on-timeout = loginctl lock-session\n")
names := []string{"hw", "app"}
	// exec.Command("commented")
"""
        scan = cov.Scan("a.go")
        scan.go(text)
        self.assertEqual(commands(scan), ["lsblk", "gws", "sudo", "pacman", "wl-paste", "flatpak", "snapper",
                                          "loginctl"])

    def test_lua(self):
        scan = cov.Scan("a.lua")
        scan.lua('sub.bind("SUPER + RETURN", "Terminal", sub.launch("xdg-terminal-exec"))\n'
                 'sub.bind("XF86AudioMute", "Mute", "wpctl set-mute x", { locked = true })\n'
                 '-- sub.bind("SUPER + B", "Browser", sub.launch("zen-browser"))\n'
                 'hl.exec_cmd("dbus-update-activation-environment --all")\n'
                 'local l = io.popen("ls -1 \'" .. dir .. "\'")\n')
        self.assertEqual(sorted(commands(scan)), ["dbus-update-activation-environment", "ls", "wpctl", "xdg-terminal-exec"])

    def test_python(self):
        scan = cov.Scan("a.py")
        scan.python('import subprocess\ncommand = ["ffmpeg", "-y"]\nsubprocess.run(["notify-send", x])\n'
                    'names = ["notacommand"]\n')
        self.assertEqual(commands(scan), ["ffmpeg", "notify-send"])

    def test_units_rules_and_desktop_entries(self):
        scan = cov.Scan("a.service")
        scan.unit("ExecStart=/usr/bin/quickshell -n\n"
                  "ExecStartPre=-/bin/sh -c 'ufw-docker install && ufw reload'\n"
                  'ACTION=="add", RUN+="/usr/bin/chmod g+w /sys/x"\n'
                  "TryExec=uwsm\n")
        self.assertEqual(commands(scan), ["quickshell", "sh", "ufw-docker", "ufw", "chmod", "uwsm"])


def found(name, live=False):
    return cov.Found(name, "x.sh", 1, live, False)


TABLE = {
    "packages": {"foo": ["foo"], "gum": ["gum"]},
    "optional": {"maybe": "the caller checks first"},
    "unscanned": {"bar": ["barctl"]},
    "required": {"rtkit": "realtime scheduling"},
}


class Table(unittest.TestCase):
    def evaluate(self, uses, named=("foo", "bar", "rtkit"), live=("gum",)):
        return cov.evaluate(uses, TABLE, set(named), set(live))

    def test_passes(self):
        self.assertEqual(self.evaluate([found("foo"), found("maybe"), found("gum", live=True)]), [])

    def test_a_command_without_an_entry_fails(self):
        errors = self.evaluate([found("foo"), found("maybe"), found("gum", True), found("new")])
        self.assertEqual(len(errors), 1)
        self.assertIn("new (x.sh:1) has no entry", errors[0])

    def test_a_package_in_no_list_fails(self):
        errors = self.evaluate([found("foo"), found("maybe"), found("gum", True)], named=("bar", "rtkit"))
        self.assertEqual(errors, ["foo is in no install list and not in depends=; shipped files call foo (x.sh:1)"])

    def test_the_live_list_serves_only_the_installer(self):
        uses = [found("foo"), found("maybe"), found("gum", True), found("gum")]
        self.assertEqual(self.evaluate(uses), [
            "gum is in no install list and not in depends=; shipped files call gum (x.sh:1)"])

    def test_stale_entries_fail(self):
        errors = self.evaluate([found("foo"), found("gum", True), found("barctl")])
        self.assertEqual(len(errors), 2)
        self.assertIn("barctl (x.sh:1) is found by the scanner now", errors[0])
        self.assertIn("maybe is under [optional]", errors[1])

    def test_unscanned_and_required_packages_are_checked(self):
        errors = self.evaluate([found("foo"), found("maybe"), found("gum", True)], named=("foo",))
        self.assertEqual(errors, [
            "bar is in no install list and not in depends=; shipped files call barctl ([unscanned])",
            "rtkit is in no install list and not in depends=; it is required: realtime scheduling"])


class ShippedTree(unittest.TestCase):
    def test_the_shipped_files_pass(self):
        self.assertEqual(cov.check(), [])

    def test_every_optional_and_required_entry_gives_a_reason(self):
        import tomllib
        table = tomllib.loads((ROOT / cov.TABLE).read_text())
        for section in ("optional", "required"):
            for key, why in table[section].items():
                self.assertTrue(why.strip(), f"[{section}] {key}")

    def test_each_package_a_migration_installed_is_required(self):
        """The gaps closed by migrations 1794612592 (linecast), 1794684878
        (inetutils) and 1794690530 (usbutils, inotify-tools, rtkit), and the
        two found when the check was added: with any of them left out of
        the install lists, the check fails and names it."""
        lists = cov.install_lists(ROOT)
        for package in ("linecast", "inetutils", "usbutils", "inotify-tools", "rtkit", "xdg-utils", "fontconfig"):
            with self.subTest(package=package):
                self.assertIn(package, lists)
                errors = cov.check(lists=lists - {package})
                self.assertTrue(errors)
                self.assertTrue(all(e.startswith(f"{package} is in no install list") for e in errors), errors)

    def test_the_weather_widget_needs_linecast(self):
        errors = cov.check(lists=cov.install_lists(ROOT) - {"linecast"})
        self.assertIn("shell/widgets/weather/Model.js", errors[0])


if __name__ == "__main__":
    unittest.main()
