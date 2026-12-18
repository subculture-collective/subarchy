#!/usr/bin/env python3
"""Every package a shipped file calls must be named in an install list
(install/packages/*.txt) or in the subarchy package's depends=
(packaging/subarchy/PKGBUILD), so that a new install has it (#339). Only the
installer and the ISO read the install lists; a package named in neither
place reaches an existing system only through a migration.

The scanner reads the files the subarchy package installs and the live
image runs (shipped_files below) and finds the commands they call. Each
command it finds needs an entry in tools/ci/package-commands.toml: the
package that provides it ([packages]) or the reason a system may lack it
([optional]). The check fails when

- a command it finds has no entry, so a new dependency forces a decision;
- an entry's package is in no install list, not in depends= and not
  always present (the table's `base`);
- a [required] package, one no shipped file calls a command from, is in no
  install list and not in depends=;
- an entry is stale: [packages] or [optional] names a command the scanner
  no longer finds, or [unscanned] one it now finds.

Commands found only in the installer (install/subarchy-install,
cmd/subarchy-setup) may also come from the live image's own list,
iso/profile/packages.x86_64, except those run in the new system through
arch-chroot.

What the scanner reads, and what it misses:

- Shell scripts: words in command position, after separators, keywords and
  wrappers such as sudo, env, exec, flock, uwsm-app and arch-chroot; the
  scripts of `sh -c`, `eval`, `alias` and `trap` when written out;
  `$(...)`, backticks and process substitution; `command -v` names.
  Heredoc bodies, double-quoted values such as MANPAGER="sh -c '...'", and
  commands named by a variable are not read.
- systemd units (Exec*= lines), udev rules (RUN, PROGRAM), desktop entries
  (Exec, TryExec): the command line, read as shell.
- QML and JavaScript: array literals in `command:`, `.command =` and
  `execDetached(`, and those built in functions named `command`,
  `*Command` or `*Argv`; the script of `sh -c`, also through a constant
  such as `const script = ...`.
- Hyprland Lua: the strings given to sub.launch, sub.bind, exec_cmd,
  io.popen and os.execute.
- Python: list literals passed to subprocess or os, or assigned to
  command, cmd or argv.
- Go: exec.Command, exec.CommandContext and exec.LookPath with a literal
  name; a Runner's Run, Output and Has; an argument list passed straight
  to a helper that runs it, or kept in a field or variable named argv; the
  command lines Go writes into hypridle's config and desktop entries. Other
  argument lists are not read; the ones found by reading the code are
  listed under [unscanned].
- Services, libraries and D-Bus activation are not read: a package needed
  only for those goes under [required].
- Command lines in other configuration files (SDDM's `CompositorCommand=`
  in default/sddm/) are not read.

The check does not prove that a table entry names the right package; that
is reviewed by hand. A package installed only because another one depends
on it counts as missing unless the table's `base` lists it.

Exit status 0 when every check passes, 1 otherwise."""

import ast
import re
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TABLE = "tools/ci/package-commands.toml"

EXP = "\x00"  # stands for an expansion inside a word
NAME = re.compile(r"(?:[A-Za-z0-9_][A-Za-z0-9_.+-]*|/[A-Za-z0-9_./+-]+)\Z")
ASSIGN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\[[^]]*\])?\+?=")
REDIR = re.compile(r"&>>|&>|<<<|<<-|<<|<>|<&|>&|>>|>\||<|>")
SEPARATORS = ("&&", "||", ";;&", ";;", ";&", "|&", ";", "&", "|", "(", ")")
# Reserved words that may come before a command in the same simple command.
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "time",
            "{", "}", "fi", "done", "esac", "coproc"}
BUILTINS = set(
    ": . [ alias bg bind break builtin caller cd command compgen complete compopt "
    "continue declare dirs disown echo enable eval exec exit export false fc fg "
    "getopts hash help history jobs kill let local logout mapfile popd printf "
    "pushd pwd read readarray readonly return set shift shopt source suspend test "
    "times trap true type typeset ulimit umask unalias unset wait "
    # zsh
    "autoload bindkey compdef compinit emulate print setopt unsetopt whence "
    "zle zmodload zstyle".split())
# Commands that run another command: the options that take a value, and the
# words between the options and the command.
WRAPPERS = {
    "sudo": ({"-u", "-g", "-p", "-C", "-D", "-h", "-r", "-t", "-U", "-T"}, 0),
    "pkexec": ({"--user"}, 0),
    "env": ({"-u", "-C", "-S", "--unset", "--chdir"}, 0),
    "exec": ({"-a"}, 0),
    "nohup": (set(), 0),
    "setsid": (set(), 0),
    "setpriv": (set(), 0),
    "nice": ({"-n"}, 0),
    "ionice": ({"-c", "-n", "-t"}, 0),
    "stdbuf": ({"-i", "-o", "-e"}, 0),
    "timeout": ({"-s", "-k", "--signal", "--kill-after"}, 1),
    "flock": ({"-w", "-E", "--timeout", "--conflict-exit-code"}, 1),
    "xargs": ({"-I", "-n", "-P", "-d", "-L", "-s", "-E", "-a"}, 0),
    "systemd-run": ({"-p", "--property", "-u", "--unit", "-E", "--setenv", "-M",
                     "--machine", "--slice", "--description", "--uid", "--gid",
                     "--nice", "--working-directory"}, 0),
    "systemd-inhibit": ({"--what", "--who", "--why", "--mode"}, 0),
    "uwsm-app": ({"-a", "-u", "-d", "-t", "-s"}, 0),
    "xdg-terminal-exec": (set(), 0),
    "runuser": ({"-u", "-g", "-G", "--user", "--group"}, 0),
    "arch-chroot": ({"-u"}, 1),
    "watch": ({"-n", "-d", "--interval"}, 0),
}
SHELLS = {"sh", "bash", "zsh", "dash"}


@dataclass
class Word:
    text: str
    line: int


@dataclass
class Op:
    kind: str
    line: int


@dataclass
class Found:
    name: str
    path: str
    line: int
    live: bool  # runs on the live image, not on the installed system
    shell: bool  # named in shell, where builtins and functions count


class Scan:
    """The commands one file calls. `defined` holds the functions and aliases
    a shell file defines, which are not commands."""

    def __init__(self, path, live=False):
        self.path = path
        self.live = live
        self.found = []
        self.defined = set()

    def add(self, name, line, live, shell):
        if name.startswith(("/usr/bin/", "/usr/sbin/", "/bin/", "/sbin/")):
            name = name.rsplit("/", 1)[1]
        if NAME.match(name) and not name.isdigit():
            self.found.append(Found(name, self.path, line, live, shell))

    # Shell -------------------------------------------------------------

    def shell(self, text, line=1, live=None):
        live = self.live if live is None else live
        self.parse(self.lex(text, line, live), live)

    def lex(self, s, line, live):
        toks, heredocs = [], []
        word, wline = None, line
        i, n = 0, len(s)

        def end():
            nonlocal word
            if word is not None:
                toks.append(Word("".join(word), wline))
                word = None

        def put(text):
            nonlocal word, wline
            if word is None:
                word, wline = [], line
            word.append(text)

        while i < n:
            c = s[i]
            if c == "\\":
                if s[i + 1:i + 2] == "\n":
                    line += 1
                elif i + 1 < n:
                    put(s[i + 1])
                i += 2
            elif c in " \t\r":
                end()
                i += 1
            elif c == "#" and word is None:
                while i < n and s[i] != "\n":
                    i += 1
            elif c == "\n":
                end()
                toks.append(Op("\n", line))
                i += 1
                line += 1
                for delim, strip in heredocs:
                    while i < n:
                        j = s.find("\n", i)
                        j = n if j < 0 else j
                        body = s[i:j].lstrip("\t") if strip else s[i:j]
                        i, line = j + 1, line + 1
                        if body == delim:
                            break
                heredocs = []
            elif c == "'":
                j = s.find("'", i + 1)
                j = n if j < 0 else j
                put(s[i + 1:j])
                line += s.count("\n", i, j)
                i = j + 1
            elif c == '"':
                i, line = self.dquote(s, i + 1, line, live, put)
            elif c == "$":
                i, line = self.dollar(s, i, line, live, put)
            elif c == "`":
                j = self.backtick_end(s, i + 1)
                self.shell(s[i + 1:j], line, live)
                line += s.count("\n", i, j)
                put(EXP)
                i = j + 1
            elif c in "<>" and s[i + 1:i + 2] == "(":
                j = self.paren_end(s, i + 2)
                self.shell(s[i + 2:j], line, live)
                line += s.count("\n", i, j)
                put(EXP)
                i = j + 1
            elif c in "<>" or s.startswith("&>", i):
                if word is not None and "".join(word).isdigit():
                    word = None  # a file descriptor: 2>/dev/null
                end()
                m = REDIR.match(s, i)
                op = m.group(0)
                toks.append(Op("redir", line))
                i = m.end()
                if op in ("<<", "<<-"):
                    while i < n and s[i] in " \t":
                        i += 1
                    j = i
                    while j < n and s[j] not in " \t\n;&|<>()":
                        j += 1
                    delim = re.sub(r"[\"'\\]", "", s[i:j])
                    heredocs.append((delim, op == "<<-"))
                    toks.append(Word(delim, line))
                    i = j
            elif c in ";&|()":
                end()
                if s.startswith("((", i) and (not toks or isinstance(toks[-1], Op)
                                               or toks[-1].text in KEYWORDS | {"for"}):
                    i = self.paren_end(s, i + 2) + 2  # an arithmetic command: ((...))
                    continue
                op = next(o for o in SEPARATORS if s.startswith(o, i))
                toks.append(Op(op, line))
                i += len(op)
            else:
                put(c)
                i += 1
        end()
        return toks

    def dquote(self, s, i, line, live, put):
        buf, n = [], len(s)
        while i < n and s[i] != '"':
            c = s[i]
            if c == "\\" and i + 1 < n and s[i + 1] in '$`"\\\n':
                if s[i + 1] == "\n":
                    line += 1
                else:
                    buf.append(s[i + 1])
                i += 2
            elif c == "$" or c == "`":
                put("".join(buf))
                buf = []
                if c == "$":
                    i, line = self.dollar(s, i, line, live, put)
                else:
                    j = self.backtick_end(s, i + 1)
                    self.shell(s[i + 1:j], line, live)
                    line += s.count("\n", i, j)
                    put(EXP)
                    i = j + 1
            else:
                line += c == "\n"
                buf.append(c)
                i += 1
        put("".join(buf))
        return i + 1, line

    def dollar(self, s, i, line, live, put):
        nxt = s[i + 1:i + 2]
        if s.startswith("$((", i):
            j = self.paren_end(s, i + 3)
            self.substitutions(s[i + 3:j], line, live)
            put(EXP)
            return j + 2, line + s.count("\n", i, j)
        if nxt == "(":
            j = self.paren_end(s, i + 2)
            self.shell(s[i + 2:j], line, live)
            put(EXP)
            return j + 1, line + s.count("\n", i, j)
        if nxt == "{":
            j = self.brace_end(s, i + 2)
            self.substitutions(s[i + 2:j], line, live)
            put(EXP)
            return j + 1, line + s.count("\n", i, j)
        if nxt == "'":
            j = i + 2
            while j < len(s) and s[j] != "'":
                j += 2 if s[j] == "\\" else 1
            put(s[i + 2:j])
            return j + 1, line + s.count("\n", i, j)
        if nxt == '"':
            return self.dquote(s, i + 2, line, live, put)
        m = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|[0-9@*#?$!-]").match(s, i + 1)
        if m:
            put(EXP)
            return m.end(), line
        put("$")
        return i + 1, line

    def substitutions(self, s, line, live):
        """The $(...) and backtick commands inside ${...} or $((...))."""
        i = 0
        while i < len(s):
            if s.startswith("$(", i) and not s.startswith("$((", i):
                j = self.paren_end(s, i + 2)
                self.shell(s[i + 2:j], line + s.count("\n", 0, i), live)
                i = j + 1
            elif s[i] == "`":
                j = self.backtick_end(s, i + 1)
                self.shell(s[i + 1:j], line + s.count("\n", 0, i), live)
                i = j + 1
            else:
                i += 1

    @staticmethod
    def skip_quoted(s, i):
        """The index after the quoted string or escape at s[i]."""
        c, n = s[i], len(s)
        if c == "\\":
            return i + 2
        j = i + 1
        while j < n and s[j] != c:
            j += 2 if c == '"' and s[j] == "\\" else 1
        return j + 1

    def paren_end(self, s, i):
        """The index of the `)` that closes the `(` before s[i]."""
        depth = 1
        while i < len(s):
            c = s[i]
            if c in "'\"\\":
                i = self.skip_quoted(s, i)
                continue
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    return i
            i += 1
        return len(s)

    def brace_end(self, s, i):
        depth = 1
        while i < len(s):
            c = s[i]
            if c in "'\"\\":
                i = self.skip_quoted(s, i)
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return i
            i += 1
        return len(s)

    @staticmethod
    def backtick_end(s, i):
        while i < len(s) and s[i] != "`":
            i += 2 if s[i] == "\\" else 1
        return i

    def parse(self, toks, live):
        cases = []  # per open case: "pattern" or "body"
        cur = []
        target = False  # the next word is a redirection's target
        i = 0
        while i < len(toks):
            t = toks[i]
            i += 1
            if isinstance(t, Word):
                if target:
                    target = False
                elif cases and cases[-1] == "pattern":
                    if t.text == "esac":
                        cases.pop()
                elif t.text == "[[" and all(w.text in KEYWORDS for w in cur):
                    while i < len(toks) and not (isinstance(toks[i], Word) and toks[i].text == "]]"):
                        i += 1
                    i += 1
                elif t.text == "in" and [w.text for w in cur if w.text not in KEYWORDS][:1] == ["case"]:
                    cases.append("pattern")
                    cur = []
                else:
                    cur.append(t)
                continue
            if t.kind == "redir":
                target = True
            elif cases and cases[-1] == "pattern":
                if t.kind == ")":
                    cases[-1] = "body"
            elif t.kind == "(" and cur and ASSIGN.fullmatch(cur[-1].text):
                depth = 1  # an array assignment: name=(...)
                while i < len(toks) and depth:
                    if isinstance(toks[i], Op) and toks[i].kind in "()":
                        depth += 1 if toks[i].kind == "(" else -1
                    i += 1
            elif (t.kind == "(" and i < len(toks) and isinstance(toks[i], Op)
                  and toks[i].kind == ")" and cur
                  and (len(cur) == 1 or (len(cur) == 2 and cur[0].text == "function"))):
                self.defined.add(cur[-1].text)  # name() { ... }
                cur = []
                i += 1
            else:
                if cur and cur[0].text == "esac" and cases:
                    cases.pop()
                self.command(cur, live)
                cur = []
                if t.kind in (";;", ";&", ";;&") and cases:
                    cases[-1] = "pattern"
        if cur and cur[0].text == "esac" and cases:
            cases.pop()
        self.command(cur, live)

    def command(self, words, live):
        while words and words[0].text in KEYWORDS:
            words = words[1:]
        if not words:
            return
        if words[0].text == "function":
            if len(words) > 1:
                self.defined.add(words[1].text)
            # `function g { foo; }` on one line: the body's first command
            # follows the name (and an optional `()`) in the same list.
            rest = words[2:]
            while rest and rest[0].text in ("(", ")", "()"):
                rest = rest[1:]
            self.command(rest, live)
            return
        if words[0].text in ("for", "select", "case"):
            return
        self.simple(words, live, shell=True)

    def simple(self, words, live, shell):
        """Records the command of an argument list and the commands it runs.
        shell: the list is a shell command, where builtins count."""
        i = 0
        while i < len(words) and ASSIGN.match(words[i].text):
            i += 1
        if i >= len(words) or EXP in words[i].text:
            return
        name = words[i].text
        self.add(name, words[i].line, live, shell)
        base = name.rsplit("/", 1)[-1]
        rest = words[i + 1:]
        text = [w.text for w in rest]
        if base in WRAPPERS:
            takes, positional = WRAPPERS[base]
            j = 0
            while j < len(rest):
                v = rest[j].text
                if v == "--":
                    j += 1
                    break
                if v.startswith("-") and len(v) > 1:
                    j += 2 if v in takes else 1
                elif base == "env" and "=" in v:
                    j += 1
                else:
                    break
            j += positional
            if base == "runuser" and "-c" in text:
                self.shell(text[text.index("-c") + 1] if text.index("-c") + 1 < len(text) else "",
                           words[i].line, live)
                return
            # A wrapper executes the command, so a builtin's name is a program.
            self.simple(rest[j:], False if base == "arch-chroot" else live, shell=False)
        elif base in SHELLS:
            for j, v in enumerate(text):
                if v.startswith("-") and not v.startswith("--") and "c" in v:
                    if j + 1 < len(text):
                        self.shell(text[j + 1], rest[j + 1].line, live)
                    break
        elif base == "command" and shell:
            if rest and rest[0].text in ("-v", "-V"):
                for w in rest[1:]:
                    if EXP not in w.text:
                        self.add(w.text, w.line, live, shell)
            else:
                self.simple(rest[1:] if rest and rest[0].text == "-p" else rest, live, shell)
        elif base == "eval" and shell:
            self.shell(" ".join(text), words[i].line, live)
        elif base == "trap" and shell and rest:
            self.shell(text[0], words[i].line, live)
        elif base == "alias" and shell:
            for w in rest:
                if "=" in w.text:
                    alias, value = w.text.split("=", 1)
                    self.defined.add(alias)
                    self.shell(value, w.line, live)
        elif base == "find":
            for j, v in enumerate(text):
                if v in ("-exec", "-execdir", "-ok", "-okdir"):
                    self.simple(rest[j + 1:], live, shell=False)

    # Other languages ---------------------------------------------------

    def unit(self, text):
        """A systemd unit, udev rule or desktop entry."""
        for n, line in enumerate(text.splitlines(), 1):
            m = re.match(r"\s*(?:Exec\w*|TryExec)=[-@:+!|]*(.*)", line)
            if m:
                self.shell(m.group(1), n)
            for m in re.finditer(r'\b(?:RUN|PROGRAM)\{?\w*\}?\+?==?"([^"]*)"', line):
                self.shell(m.group(1), n)

    def lua(self, text):
        strip = []
        for line in text.splitlines():
            strip.append(re.sub(r'--(?=(?:[^"]*"[^"]*")*[^"]*$).*', "", line))
        text = "\n".join(strip)
        string = r'"((?:[^"\\]|\\.)*)"'
        calls = [r"sub\.launch\(\s*" + string,
                 r"exec_cmd\(\s*" + string,
                 r"io\.popen\(\s*" + string,
                 r"os\.execute\(\s*" + string,
                 r"sub\.(?:re)?bind\(\s*" + string + r"\s*,\s*(?:nil|" + string + r")\s*,\s*" + string]
        for pattern in calls:
            for m in re.finditer(pattern, text):
                self.shell(m.group(m.lastindex), text.count("\n", 0, m.start()) + 1)

    def python(self, text):
        tree = ast.parse(text)
        for node in ast.walk(tree):
            lst = None
            if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.List):
                f = node.func
                if (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name)
                        and f.value.id in ("subprocess", "os")):
                    lst = node.args[0]
            elif isinstance(node, ast.Assign) and isinstance(node.value, ast.List):
                if any(isinstance(t, ast.Name) and t.id in ("command", "cmd", "argv") for t in node.targets):
                    lst = node.value
            if lst is not None:
                words = [Word(e.value if isinstance(e, ast.Constant) and isinstance(e.value, str) else EXP,
                              e.lineno) for e in lst.elts]
                self.simple(words, self.live, shell=False)

    def go(self, text):
        text = re.sub(r"(?m)^[ \t]*//.*$", "", text)
        lit = r'"((?:[^"\\]|\\.)*)"'
        args = r"((?:\s*,\s*" + lit + r")*)"
        calls = (
            # exec.Command("name", ...) and exec.CommandContext(ctx, "name", ...)
            r"exec\.(?:Command\(|CommandContext\(\s*[\w.()]+\s*,)\s*" + lit + args,
            # A Runner's Run(ctx, "name", ...) and Output(ctx, "name", ...)
            r"(?:\.(?:Run|Output)\(\s*\w+\s*,|\binteractive\()\s*" + lit + args,
            # An argument list handed straight to a helper that runs it, or
            # kept in a field or variable named argv
            r"(?:\.(?:[Rr]un|[Oo]utput|exec|execve|detach|start)\w*\((?:\s*\w+\s*,)?|\b\w*[Aa]rgv\s*(?::=|=|:))"
            r"\s*(?:append\(\s*)?\[\]string\{\s*" + lit + args,
        )
        for pattern in calls:
            for m in re.finditer(pattern, text):
                line = text.count("\n", 0, m.start()) + 1
                words = [Word(m.group(1), line)] + [Word(a, line) for a in re.findall(lit, m.group(2))]
                self.simple(words, self.live, shell=False)
        for m in re.finditer(r"(?:exec\.LookPath|\.Has)\(\s*" + lit, text):
            self.add(m.group(1), text.count("\n", 0, m.start()) + 1, self.live, False)
        # Command lines Go writes into hypridle's config and desktop entries.
        for m in re.finditer(r"(?:\b\w+_cmd|\bon-timeout|\bon-resume|\\nExec)\s*=\s*([^\\\n\"%]*)", text):
            self.shell(m.group(1), text.count("\n", 0, m.start()) + 1)

    def js(self, text, constants):
        toks = js_tokens(text)
        func = []  # (name, brace depth at its body)
        depth = 0
        pending = None
        for k, t in enumerate(toks):
            kind, value = t[0], t[1]
            if kind == "id" and value == "function" and k + 1 < len(toks) and toks[k + 1][0] == "id":
                pending = toks[k + 1][1]
            elif kind == "p" and value == "{":
                depth += 1
                if pending:
                    func.append((pending, depth))
                    pending = None
            elif kind == "p" and value == "}":
                if func and func[-1][1] == depth:
                    func.pop()
                depth -= 1
            elif kind == "p" and value == "[":
                prev = [x[1] for x in toks[max(0, k - 2):k]]
                in_builder = func and re.fullmatch(r"command|\w*Command|\w*Argv", func[-1][0])
                if (prev[-1:] == ["("] and prev[-2:-1] == ["execDetached"]
                        or prev[-2:] in (["command", ":"], ["command", "="])
                        or in_builder and prev[-1:] in (["return"], ["="], ["?"], [":"])):
                    self.js_array(toks, k, constants)

    def js_array(self, toks, k, constants):
        elements = js_elements(toks, k)
        words = []
        for el in elements:
            line = el[0][2] if el else 0
            if len(el) == 1 and el[0][0] == "s":
                words.append(Word(el[0][1], line))
            else:
                words.append(Word(EXP, line))
        texts = [js_text(el) for el in elements]
        # sh -c with a script that is a constant: read the constant's strings.
        for j, w in enumerate(words[:-2]):
            if w.text in SHELLS and words[j + 1].text == "-c" and words[j + 2].text == EXP:
                el = elements[j + 2]
                if len(el) >= 1 and all(t[0] in ("id", "p") and t[1] not in "()" for t in el):
                    name = [t[1] for t in el if t[0] == "id"][-1]
                    here = self.path
                    for script, self.path, line in constants.get((here, name)) or constants.get(name, []):
                        self.shell(script, line)
                    self.path = here
                else:
                    self.shell(texts[j + 2], el[0][2])
        self.simple(words, self.live, shell=False)


# JavaScript ------------------------------------------------------------

JS_TOKEN = re.compile(r"""
    (?P<ws>\s+) | (?P<lc>//[^\n]*) | (?P<bc>/\*.*?\*/)
  | (?P<s>'(?:[^'\\\n]|\\.)*'|"(?:[^"\\\n]|\\.)*"|`(?:[^`\\]|\\.)*`)
  | (?P<id>[A-Za-z_$][\w$]*) | (?P<num>\d[\w.]*)
  | (?P<p>[{}()\[\],;:=+.?!&|<>*%^~-]|/)
""", re.S | re.X)
JS_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "0": "\0"}


def js_unescape(s):
    return re.sub(r"\\(.)", lambda m: JS_ESCAPES.get(m.group(1), m.group(1)), s[1:-1], flags=re.S)


def js_tokens(text):
    """(kind, value, line) for strings, names and punctuation; comments and
    regular expression literals are dropped."""
    toks, i, line = [], 0, 1
    while i < len(text):
        prev = toks[-1] if toks else ("p", ";", 0)
        if text[i] == "/" and (prev[0] == "p" and prev[1] in "([,=:!&|?{};+-*%<>~^" or prev[1] == "return") \
                and not text.startswith(("//", "/*"), i):
            m = re.compile(r"/(?:[^/\\\n\[]|\\.|\[(?:[^\]\\\n]|\\.)*\])+/[a-z]*").match(text, i)
            if m:
                line += m.group(0).count("\n")
                i = m.end()
                continue
        m = JS_TOKEN.match(text, i)
        if not m:
            i += 1
            continue
        kind = m.lastgroup
        if kind == "s":
            toks.append(("s", js_unescape(m.group(0)), line))
        elif kind in ("id", "num", "p"):
            toks.append((kind, m.group(0), line))
        line += m.group(0).count("\n")
        i = m.end()
    return toks


def js_elements(toks, k):
    """The elements of the array literal whose `[` is toks[k], each a list of tokens."""
    elements, cur, depth = [], [], 0
    for t in toks[k + 1:]:
        if t[0] == "p" and t[1] in "([{":
            depth += 1
        elif t[0] == "p" and t[1] in ")]}":
            if depth == 0:
                break
            depth -= 1
        elif t[0] == "p" and t[1] == "," and depth == 0:
            elements.append(cur)
            cur = []
            continue
        cur.append(t)
    if cur:
        elements.append(cur)
    return elements


def js_text(tokens):
    """An expression as shell text: its strings in order, an expansion for
    each run of code between them, and one line per element of a top-level
    array. Strings inside a call's arguments count as code."""
    out, depth, code = [], 0, False
    array = bool(tokens) and tokens[0][1] == "["
    for n, t in enumerate(tokens):
        if t[0] == "p" and t[1] == "(":
            depth += 1
        elif t[0] == "p" and t[1] == ")":
            depth -= 1
        if t[0] == "s" and depth == 0:
            if code:
                out.append(f" {EXP} ")
            out.append(t[1])
            code = False
        elif array and t[0] == "p" and t[1] == "," and depth == 0:
            out.append("\n")
            code = False
        elif not (t[0] == "p" and t[1] in "[]+") and not (n == 0 and array):
            code = True
    return "".join(out)


def js_constants(files):
    """The shell text and line of each `const|let|var name = ...` in the
    shipped JavaScript and QML, by (path, name) and by name. The expression
    ends at `;`, `}` or the next statement's keyword."""
    constants = {}
    for path, text in files:
        toks = js_tokens(text)
        for k, t in enumerate(toks):
            if not (t[0] == "id" and t[1] in ("const", "let", "var")
                    and k + 2 < len(toks) and toks[k + 2][1] == "="):
                continue
            expr, depth = [], 0
            for u in toks[k + 3:]:
                if depth == 0 and (u[1] in (";", "}") or u[0] == "id" and u[1] in (
                        "const", "let", "var", "return", "function", "if")):
                    break
                if u[0] == "p" and u[1] in "([{":
                    depth += 1
                elif u[0] == "p" and u[1] in ")]}":
                    depth -= 1
                expr.append(u)
            line = next((u[2] for u in expr if u[0] == "s"), t[2])
            script = (js_text(expr), path, line)
            constants.setdefault((path, toks[k + 1][1]), []).append(script)
            constants.setdefault(toks[k + 1][1], []).append(script)
    return constants


# The shipped files ------------------------------------------------------

def tracked(root, *patterns):
    out = subprocess.run(["git", "-C", str(root), "ls-files", "--", *patterns],
                         capture_output=True, text=True, check=True).stdout
    return [p for p in out.splitlines() if (root / p).is_file()]


def kind_of(path, text):
    """How to read a shipped file, or None to skip it."""
    name = path.rsplit("/", 1)[-1]
    first = text.split("\n", 1)[0]
    if "/tests/" in path or name.endswith((".md", ".json", ".toml", ".png", ".svg", ".gz", ".woff2", ".tsv")):
        return None
    if path.startswith("default/shell/completions/"):
        return None  # completion functions, not commands
    if name.endswith((".service", ".timer", ".rules", ".desktop")):
        return "unit"
    if name.endswith(".lua"):
        return "lua"
    if name.endswith((".qml", ".js")):
        return "js"
    if name.endswith(".go"):
        return None if name.endswith("_test.go") else "go"
    if name.endswith(".py") or re.match(r"#!.*python", first):
        return "python"
    if (name.endswith(".sh") or re.match(r"#!.*\b(ba|z|da)?sh\b", first)
            or text.startswith("# shellcheck shell=") or path in SOURCED_SHELL):
        return "shell"
    return None


SOURCED_SHELL = {"default/shell/zshrc", "default/system/uwsm-gpu-env"}
LIVE = ("install/subarchy-install", "cmd/subarchy-setup/")


def shipped_files(root):
    """The files the subarchy package installs or the live image runs: bin/,
    default/, the shell and lock, migrations, desktop entries, the Go
    commands and packages, the tools/ scripts the PKGBUILD installs, and the
    installer."""
    pkgbuild = (root / "packaging/subarchy/PKGBUILD").read_text()
    tools = sorted(set(re.findall(r'"\$root/(tools/[^"]+)"', pkgbuild)))
    files = tracked(root, "bin", "default", "config", "shell", "lock", "migrations",
                    "applications", "cmd", "internal", "install/subarchy-install")
    return sorted(set(files) | set(tools))


def scan_tree(root):
    """Every command the shipped files call, as Found records, and the
    functions and aliases each shell group defines."""
    files = []
    for path in shipped_files(root):
        text = (root / path).read_text(errors="replace")
        kind = kind_of(path, text)
        if kind:
            files.append((path, kind, text))
    constants = js_constants((path, text) for path, kind, text in files if kind == "js")
    found = []
    defined = {}
    for path, kind, text in files:
        scan = Scan(path, live=path.startswith(LIVE))
        if kind == "shell":
            scan.shell(text)
        elif kind == "js":
            scan.js(text, constants)
        else:
            getattr(scan, kind)(text)
        # The files in default/shell are sourced together.
        group = "default/shell" if path.startswith("default/shell/") else path
        # Secure Boot setup sources the read-only checks from status.
        if path in ("bin/subcult-secureboot-setup", "bin/subcult-secureboot-status"):
            group = "bin/subcult-secureboot-status"
        defined.setdefault(group, set()).update(scan.defined)
        for f in scan.found:
            found.append((group, f))
    return [f for group, f in found if not (f.shell and (f.name in BUILTINS or f.name in defined[group]))]


# The check -------------------------------------------------------------

def list_packages(path):
    names = set()
    for line in path.read_text().splitlines():
        name = line.split("#", 1)[0].strip()
        if name:
            names.add(name)
    return names


def depends(pkgbuild_text):
    m = re.search(r"^depends=\(([^)]*)\)", pkgbuild_text, re.M)
    words = m.group(1).split() if m else []
    return {re.split(r"[<>=]", w.strip("'\""))[0] for w in words}


def owned(root):
    """Commands Subarchy ships itself: the subarchy package's commands and
    the installer the live image carries (tools/iso/build.sh)."""
    names = {p.name for p in (root / "cmd").iterdir() if p.is_dir()}
    names |= {p.name for p in (root / "bin").glob("subcult-*")}
    return names | {"sub", "subarchy-install"}

def install_lists(root):
    names = set()
    for path in sorted((root / "install/packages").glob("*.txt")):
        names |= list_packages(path)
    return names


def evaluate(found, table, named, live):
    """The problems; empty when the check passes. found: the Found records
    of commands Subarchy does not ship itself. named: the packages a new
    install has (install lists, depends= and the table's base). live: the
    live image's packages."""
    provider, errors = {}, []
    for section in ("packages", "unscanned"):
        for package, commands in table.get(section, {}).items():
            for c in commands:
                if c in provider:
                    errors.append(f"{c} is listed twice in {TABLE}")
                provider[c] = (package, section)
    for c in table.get("optional", {}):
        if c in provider:
            errors.append(f"{c} is listed twice in {TABLE}")
        provider[c] = (None, "optional")

    seen = {}
    for f in found:
        seen.setdefault(f.name, []).append(f)
    missing = {}  # package -> the commands that need it, with where
    for name, uses in sorted(seen.items()):
        first = {}
        for u in uses:
            first.setdefault(u.path, f"{u.path}:{u.line}")
        where = ", ".join(list(first.values())[:3]) + (", ..." if len(first) > 3 else "")
        if name not in provider:
            errors.append(f"{name} ({where}) has no entry in {TABLE}: add it under the package that "
                          "provides it, or under [optional] with why a system may lack it")
            continue
        package, section = provider[name]
        if section == "unscanned":
            errors.append(f"{name} ({where}) is found by the scanner now: move it from [unscanned] to [packages]")
        elif package is not None and package not in named and not (
                all(u.live for u in uses) and package in live):
            missing.setdefault(package, []).append(f"{name} ({where})")
    for name, (package, section) in sorted(provider.items()):
        if section == "unscanned" and package not in named:
            missing.setdefault(package, []).append(f"{name} ([unscanned])")
        elif section != "unscanned" and name not in seen:
            errors.append(f"{name} is under [{section}] in {TABLE}, but no shipped file calls it: remove it")
    for package, uses in sorted(missing.items()):
        errors.append(f"{package} is in no install list and not in depends=; shipped files call {', '.join(uses)}")
    for package, why in sorted(table.get("required", {}).items()):
        if package not in named:
            errors.append(f"{package} is in no install list and not in depends=; it is required: {why}")
    return errors


def check(root=ROOT, lists=None):
    """Scans the tree at root against its table. lists: the packages the
    install lists name, to check a change to them without editing files."""
    table = tomllib.loads((root / TABLE).read_text())
    lists = install_lists(root) if lists is None else lists
    named = (lists | depends((root / "packaging/subarchy/PKGBUILD").read_text())
             | set(table.get("base", [])) | {"subarchy"})
    live = list_packages(root / "iso/profile/packages.x86_64")
    mine = owned(root)
    found = [f for f in scan_tree(root)
             if f.name not in mine and not f.name.startswith(("/usr/lib/subcult/", "/usr/share/subcult/"))]
    return evaluate(found, table, named, live)


def main():
    errors = check()
    for e in errors:
        print(f"check-package-coverage: {e}", file=sys.stderr)
    if errors:
        return 1
    print("check-package-coverage: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
