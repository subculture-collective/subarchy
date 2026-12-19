package agentusage

import (
	"bufio"
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"
)

// Launch returns the command that starts an agent, or that opens its own
// session picker when resume is set, and the folder to start it in ("" for
// the caller's own). It only reads: accounts and settings stay the tool's.
func Launch(home, id string, resume bool) (argv []string, dir string, err error) {
	for _, p := range providers {
		if p.id != id {
			continue
		}
		path, err := exec.LookPath(p.bin)
		if err != nil {
			return nil, "", fmt.Errorf("%s is not installed (no %s on PATH)", p.name, p.bin)
		}
		if !resume {
			return []string{path}, "", nil
		}
		if len(p.resume) == 0 {
			return nil, "", fmt.Errorf("%s cannot resume a session", p.name)
		}
		if st, err := os.Stat(p.dir(home)); err != nil || !st.IsDir() {
			return nil, "", fmt.Errorf("%s has no sessions to resume", p.name)
		}
		if p.resumeDir != nil {
			dir = p.resumeDir(home)
		}
		return append([]string{path}, p.resume...), dir, nil
	}
	return nil, "", fmt.Errorf("unknown agent %q", id)
}

// claudeLastDir is the folder of the newest Claude Code session, or "" when
// it is unknown or gone. Claude Code's picker lists one project at a time,
// so it has to start there. Of a transcript only the folder is kept.
func claudeLastDir(home string) string {
	files, _ := filepath.Glob(filepath.Join(home, ".claude", "projects", "*", "*.jsonl"))
	var newest string
	var at time.Time
	for _, f := range files {
		if st, err := os.Stat(f); err == nil && st.ModTime().After(at) {
			newest, at = f, st.ModTime()
		}
	}
	f, err := os.Open(newest)
	if err != nil {
		return ""
	}
	defer f.Close()
	sc := bufio.NewScanner(f)
	sc.Buffer(nil, 64*1024*1024)
	for sc.Scan() {
		if !strings.Contains(sc.Text(), `"cwd"`) {
			continue
		}
		var d struct {
			Cwd string `json:"cwd"`
		}
		if json.Unmarshal(sc.Bytes(), &d) != nil || d.Cwd == "" {
			continue
		}
		if st, err := os.Stat(d.Cwd); err != nil || !st.IsDir() {
			return ""
		}
		return d.Cwd
	}
	return ""
}
