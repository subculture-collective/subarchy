package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"git.subcult.tv/subculture-collective/subarchy/internal/dispatch"
)

// The test binary stands in for the command itself, since launch replaces
// its process with the agent.
func TestMain(m *testing.M) {
	if os.Getenv("SUBCULT_AGENT_TEST_MAIN") == "1" {
		main()
	}
	os.Exit(m.Run())
}

var now = time.Date(2026, 11, 8, 15, 0, 0, 0, time.UTC)

func TestUsage(t *testing.T) {
	home := t.TempDir()
	t.Setenv("PATH", home)
	t.Setenv("XDG_CONFIG_HOME", home)
	p := filepath.Join(home, ".codex", "sessions", "2026", "11", "08", "rollout-x.jsonl")
	if err := os.MkdirAll(filepath.Dir(p), 0o755); err != nil {
		t.Fatal(err)
	}
	line := `{"timestamp":"2026-11-08T14:40:00Z","type":"event_msg","payload":{"type":"token_count","info":{"last_token_usage":{"input_tokens":2000,"output_tokens":300}},"rate_limits":{"primary":{"used_percent":42.5,"window_minutes":300,"resets_at":1794200000},"plan_type":"pro"}}}` + "\n"
	if err := os.WriteFile(p, []byte(line), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.Chtimes(p, now, now); err != nil {
		t.Fatal(err)
	}
	cache := filepath.Join(home, "c.json")
	var out, errOut bytes.Buffer
	if code := run([]string{"usage", "--json", "--home", home, "--cache", cache}, &out, &errOut, now); code != 0 {
		t.Fatalf("exit %d: %s", code, errOut.String())
	}
	var r struct {
		Agents []struct {
			ID    string `json:"id"`
			Found bool   `json:"found"`
			Today struct {
				Total int `json:"total"`
			} `json:"today"`
			Limits []struct {
				UsedPercent float64 `json:"usedPercent"`
			} `json:"limits"`
		} `json:"agents"`
	}
	if err := json.Unmarshal(out.Bytes(), &r); err != nil || len(r.Agents) != 2 {
		t.Fatalf("json: %s %v", out.String(), err)
	}
	if r.Agents[0].ID != "claude" || r.Agents[0].Found || r.Agents[1].ID != "codex" || !r.Agents[1].Found ||
		r.Agents[1].Today.Total != 2300 || len(r.Agents[1].Limits) != 1 || r.Agents[1].Limits[0].UsedPercent != 42.5 {
		t.Errorf("report: %s", out.String())
	}
	if _, err := os.Stat(cache); err != nil {
		t.Errorf("cache not written: %v", err)
	}
	out.Reset()
	if code := run([]string{"usage", "--home", home, "--cache", cache}, &out, &errOut, now); code != 0 {
		t.Fatalf("exit %d: %s", code, errOut.String())
	}
	text := out.String()
	if !strings.Contains(text, "Claude Code  not installed") || !strings.Contains(text, "Codex        today 2.3k (300 out)  week 2.3k  pace 2.3k/h  primary 42%") {
		t.Errorf("table:\n%s", text)
	}
}

func TestUsageAndMetadata(t *testing.T) {
	var out, errOut bytes.Buffer
	if code := run(nil, &out, &errOut, now); code != 2 || !strings.Contains(errOut.String(), "Usage") {
		t.Errorf("no args: %d %s", code, errOut.String())
	}
	out.Reset()
	if code := run([]string{dispatch.MetadataFlag}, &out, &errOut, now); code != 0 {
		t.Fatalf("metadata: %d", code)
	}
	var described []dispatch.Described
	if err := json.Unmarshal(out.Bytes(), &described); err != nil || len(described) != 2 || described[0].Words[1] != "usage" {
		t.Errorf("metadata: %s %v", out.String(), err)
	}
	if tokens(999) != "999" || tokens(1234) != "1.2k" || tokens(2345678) != "2.3M" || tokens(3456789012) != "3.5G" {
		t.Error("tokens formatting")
	}
}

func TestLaunch(t *testing.T) {
	home := t.TempDir()
	bin, project := filepath.Join(home, "bin"), filepath.Join(home, "work")
	sessions := filepath.Join(home, ".claude", "projects", "-work")
	for _, d := range []string{bin, project, sessions} {
		if err := os.MkdirAll(d, 0o755); err != nil {
			t.Fatal(err)
		}
	}
	fixture := "#!/bin/sh\necho \"$(pwd -P)|$*\"\nexit 7\n"
	if err := os.WriteFile(filepath.Join(bin, "claude"), []byte(fixture), 0o755); err != nil {
		t.Fatal(err)
	}
	transcript := filepath.Join(sessions, "a.jsonl")
	line := `{"type":"user","cwd":"` + project + `","message":{"content":"a private prompt"}}` + "\n"
	if err := os.WriteFile(transcript, []byte(line), 0o600); err != nil {
		t.Fatal(err)
	}
	launch := func(args ...string) (string, int) {
		cmd := exec.Command(os.Args[0], append([]string{"launch"}, args...)...)
		cmd.Dir = home
		cmd.Env = []string{"SUBCULT_AGENT_TEST_MAIN=1", "HOME=" + home, "PATH=" + bin + ":/usr/bin:/bin"}
		out, _ := cmd.CombinedOutput()
		return string(out), cmd.ProcessState.ExitCode()
	}
	real := func(p string) string {
		r, err := filepath.EvalSymlinks(p)
		if err != nil {
			t.Fatal(err)
		}
		return r
	}
	for _, c := range []struct {
		args []string
		out  string
		code int
	}{
		{[]string{"claude"}, real(home) + "|\n", 7},
		{[]string{"claude", "--resume"}, real(project) + "|--resume\n", 7},
		{[]string{"nope"}, "subcult agent: unknown agent \"nope\"\n", 1},
		{nil, "Usage: subcult agent launch <agent> [--resume | --model <name>]\n", 2},
		{[]string{"claude", "a prompt"}, "Usage: subcult agent launch <agent> [--resume | --model <name>]\n", 2},
	} {
		if out, code := launch(c.args...); out != c.out || code != c.code {
			t.Errorf("launch %q: exit %d %q, want %d %q", c.args, code, out, c.code, c.out)
		}
	}
	if b, err := os.ReadFile(transcript); err != nil || string(b) != line {
		t.Errorf("the session file changed: %v", err)
	}
}

func TestLaunchLocalModel(t *testing.T) {
	home := t.TempDir()
	write := func(path, content string, mode os.FileMode) {
		t.Helper()
		if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(path, []byte(content), mode); err != nil {
			t.Fatal(err)
		}
	}
	requests := make(chan string, 8)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		requests <- r.Method + " " + r.URL.Path + " " + r.Header.Get("Authorization")
		fmt.Fprint(w, `{"data":[{"id":"fixture"}]}`)
	}))
	defer srv.Close()
	account := filepath.Join(home, ".codex", "auth.json")
	write(account, "{}", 0o600)
	write(filepath.Join(home, "bin", "codex"), "#!/bin/sh\necho \"started|$*|$NO_PROXY\"\n", 0o755)
	write(filepath.Join(home, "bin", "claude"), "#!/bin/sh\necho started\n", 0o755)
	write(filepath.Join(home, "bin", "secret-tool"), "#!/bin/sh\nprintf s3cret\n", 0o755)
	config := filepath.Join(home, ".config", "subcult", "agent-models.toml")
	write(config, fmt.Sprintf("schema = 1\n[[model]]\nname = \"desk\"\nurl = \"%s/v1\"\nmodel = \"fixture\"\nkey = true\n"+
		"[[model]]\nname = \"gone\"\nurl = \"http://127.0.0.1:1/v1\"\nmodel = \"fixture\"\n", srv.URL), 0o644)
	launch := func(stdin string, args ...string) (string, int) {
		cmd := exec.Command(os.Args[0], append([]string{"launch"}, args...)...)
		cmd.Dir, cmd.Stdin = home, strings.NewReader(stdin)
		cmd.Env = []string{"SUBCULT_AGENT_TEST_MAIN=1", "HOME=" + home, "PATH=" + filepath.Join(home, "bin") + ":/usr/bin:/bin",
			"http_proxy=http://127.0.0.1:1", "no_proxy=example.org"}
		out, _ := cmd.CombinedOutput()
		return string(out), cmd.ProcessState.ExitCode()
	}

	out, code := launch("\n", "codex", "--model", "desk")
	shown, started, ok := strings.Cut(out, "started|")
	if code != 0 || !ok || !strings.Contains(shown, srv.URL+"/v1 (desk)") || !strings.Contains(shown, "Model        fixture") {
		t.Fatalf("the destination and model come first: exit %d %q", code, out)
	}
	if !strings.Contains(started, "127.0.0.1,example.org") || strings.Contains(out, "s3cret") {
		t.Errorf("the proxy exemption, and no key anywhere: %q", out)
	}
	if n := len(requests); n != 2 {
		t.Fatalf("%d requests, want the two model lists", n)
	}
	if first, second := <-requests, <-requests; first != "GET /v1/models Bearer s3cret" || second != "GET /api/tags Bearer s3cret" {
		t.Errorf("requests %q, %q", first, second)
	}
	for _, c := range []struct {
		name, stdin, want string
		args              []string
	}{
		{"end of input", "", "cancelled", []string{"codex", "--model", "desk"}},
		{"typed text", "no\n", "cancelled", []string{"codex", "--model", "desk"}},
		{"offline", "\n", "does not answer; the agent was not started", []string{"codex", "--model", "gone"}},
		{"removed", "\n", "no model \"other\"", []string{"codex", "--model", "other"}},
		{"unsupported agent", "\n", "cannot be started against a local model", []string{"claude", "--model", "desk"}},
	} {
		if out, code := launch(c.stdin, c.args...); code != 1 || !strings.Contains(out, c.want) || strings.Contains(out, "started|") {
			t.Errorf("%s: exit %d %q", c.name, code, out)
		}
	}
	if out, code := launch("", "codex"); code != 0 || out != "started||\n" {
		t.Errorf("an ordinary launch takes no model: exit %d %q", code, out)
	}
	if b, err := os.ReadFile(account); err != nil || string(b) != "{}" {
		t.Errorf("the account file changed: %v", err)
	}
}
