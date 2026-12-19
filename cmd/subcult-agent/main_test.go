package main

import (
	"bytes"
	"encoding/json"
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
		{nil, "Usage: subcult agent launch <agent> [--resume]\n", 2},
		{[]string{"claude", "a prompt"}, "Usage: subcult agent launch <agent> [--resume]\n", 2},
	} {
		if out, code := launch(c.args...); out != c.out || code != c.code {
			t.Errorf("launch %q: exit %d %q, want %d %q", c.args, code, out, c.code, c.out)
		}
	}
	if b, err := os.ReadFile(transcript); err != nil || string(b) != line {
		t.Errorf("the session file changed: %v", err)
	}
}
