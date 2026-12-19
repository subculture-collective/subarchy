package main

import (
	"bufio"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"testing"
	"time"

	"git.subcult.tv/subculture-collective/subarchy/internal/display"
)

// TestMain lets the preview tests run the real command as its own process:
// signals, its lock and a vanished parent need one.
func TestMain(m *testing.M) {
	if os.Getenv("SUBCULT_DISPLAY_MAIN") != "" {
		main()
		return
	}
	os.Exit(m.Run())
}

const hyprctlStub = `#!/bin/sh
case "$1" in
  monitors) cat "$STUB/monitors.json" ;;
  workspaces) echo '[{"id":1,"monitor":"DP-3"},{"id":2,"monitor":"eDP-1"}]' ;;
  eval) printf '%s\n--\n' "$2" >>"$STUB/evals"
    [ ! -e "$STUB/fail" ] || { rm "$STUB/fail"; echo "bad rule"; exit 1; }
    echo ok ;;
  *) echo ok ;;
esac
`

// session is a stand-in Hyprland: hyprctl on PATH and the event socket.
type session struct {
	t    *testing.T
	dir  string
	sock net.Listener
}

func newSession(t *testing.T) *session {
	t.Helper()
	dir, err := os.MkdirTemp("", "display") // short: a socket path has 108 bytes
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { os.RemoveAll(dir) })
	if err := os.MkdirAll(filepath.Join(dir, "hypr", "s"), 0o700); err != nil {
		t.Fatal(err)
	}
	s := &session{t: t, dir: dir}
	s.write("hyprctl", hyprctlStub)
	s.write("monitors.json", dockJSON)
	if s.sock, err = net.Listen("unix", filepath.Join(dir, "hypr", "s", ".socket2.sock")); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { s.sock.Close() })
	return s
}

func (s *session) write(name, text string) {
	s.t.Helper()
	if err := os.WriteFile(filepath.Join(s.dir, name), []byte(text), 0o700); err != nil {
		s.t.Fatal(err)
	}
}

func (s *session) command(args ...string) *exec.Cmd {
	c := exec.Command(os.Args[0], args...)
	c.Env = append(os.Environ(), "SUBCULT_DISPLAY_MAIN=1", "GORACE=atexit_sleep_ms=0", "STUB="+s.dir, "PATH="+s.dir+":"+os.Getenv("PATH"),
		"XDG_RUNTIME_DIR="+s.dir, "XDG_CONFIG_HOME="+s.dir, "HYPRLAND_INSTANCE_SIGNATURE=s")
	return c
}

func (s *session) evals() []string {
	raw, _ := os.ReadFile(filepath.Join(s.dir, "evals"))
	parts := strings.Split(string(raw), "\n--\n")
	return parts[:len(parts)-1]
}

func (s *session) profiles() []display.Profile {
	s.t.Helper()
	store, err := display.Load(filepath.Join(s.dir, "subcult", "display", "profiles.json"))
	if err != nil {
		s.t.Fatal(err)
	}
	return store.Profiles
}

type preview struct {
	*session
	cmd    *exec.Cmd
	in     io.WriteCloser
	stdout io.ReadCloser
	out    *bufio.Reader
	events net.Conn
}

// begin reads the layout as the panel does, moves DP-3 below the laptop
// panel and waits until that is on screen.
func (s *session) begin() *preview {
	s.t.Helper()
	raw, err := s.command("layout").Output()
	if err != nil {
		s.t.Fatal(err)
	}
	var p display.Profile
	if err := json.Unmarshal(raw, &p); err != nil || len(p.Monitors) != 2 {
		s.t.Fatalf("layout: %v %s", err, raw)
	}
	p.Monitors[1].Position = "4480x1350"
	request, _ := json.Marshal(p)
	v := &preview{session: s, cmd: s.command("preview")}
	v.cmd.Stderr = os.Stderr
	v.in, _ = v.cmd.StdinPipe()
	v.stdout, _ = v.cmd.StdoutPipe()
	v.out = bufio.NewReader(v.stdout)
	if err := v.cmd.Start(); err != nil {
		s.t.Fatal(err)
	}
	s.t.Cleanup(func() { v.cmd.Process.Kill() })
	fmt.Fprintf(v.in, "%s\n", request)
	if v.events, err = s.sock.Accept(); err != nil {
		s.t.Fatal(err)
	}
	if line := v.line(); line != "previewing 15" {
		s.t.Fatalf("preview said %q", line)
	}
	if e := s.evals(); len(e) != 1 || !strings.Contains(e[0], `output = "DP-3", disabled = false, mode = "2560x1440@143.972", position = "4480x1350"`) {
		s.t.Fatalf("applied %q", e)
	}
	return v
}

func (v *preview) line() string {
	v.t.Helper()
	line, err := v.out.ReadString('\n')
	if err != nil {
		v.t.Fatal(err)
	}
	return strings.TrimSpace(line)
}

// reverted checks that the old positions came back and nothing was saved.
func (v *preview) reverted() {
	v.t.Helper()
	done := make(chan error, 1)
	go func() { done <- v.cmd.Wait() }()
	select {
	case <-done:
	case <-time.After(5 * time.Second):
		v.t.Fatal("the preview did not end")
	}
	e := v.evals()
	if len(e) != 2 || !strings.Contains(e[1], `output = "DP-3", disabled = false, mode = "2560x1440@143.972", position = "0x0"`) || !strings.Contains(e[1], `position = "4480x0", scale = 1.6`) {
		v.t.Errorf("evals = %q", e)
	}
	if p := v.profiles(); len(p) != 0 {
		v.t.Errorf("an unconfirmed arrangement was saved: %+v", p)
	}
}

func TestPreviewRevertsWhenCancelled(t *testing.T) {
	v := newSession(t).begin()
	fmt.Fprintln(v.in, "cancel")
	if line := v.line(); line != "reverted cancelled" {
		t.Errorf("said %q", line)
	}
	v.reverted()
}

// The panel or the shell is gone: its end of both pipes closes.
func TestPreviewRevertsWhenThePanelDies(t *testing.T) {
	v := newSession(t).begin()
	v.stdout.Close()
	v.in.Close()
	v.reverted()
}

func TestPreviewRevertsWhenTerminated(t *testing.T) {
	v := newSession(t).begin()
	v.cmd.Process.Signal(syscall.SIGTERM)
	v.reverted()
}

func TestPreviewRevertsWhenADisplayDisconnects(t *testing.T) {
	v := newSession(t).begin()
	v.write("monitors.json", laptopJSON)
	fmt.Fprint(v.events, "workspace>>3\nmonitorremoved>>DP-3\n")
	if line := v.line(); line != "reverted displays changed" {
		t.Errorf("said %q", line)
	}
	v.reverted()
}

// A reload puts the configuration's layout on screen, so the preview is over
// and the old arrangement has to come back (#434).
func TestPreviewRevertsAfterAReload(t *testing.T) {
	v := newSession(t).begin()
	fmt.Fprint(v.events, "configreloaded>>\n")
	if line := v.line(); line != "reverted displays changed" {
		t.Errorf("said %q", line)
	}
	v.reverted()
}

// The watcher ends the preview itself before it puts the saved layout back,
// whichever of the two sees the reload first.
func TestWatchEndsAPreviewAfterAReload(t *testing.T) {
	s := newSession(t)
	v := s.begin()
	a, h, _, errOut := harness(t)
	a.run([]string{"profile", "save", "desk"})
	a.lockFile = filepath.Join(s.dir, "subcult", "display-preview.lock")
	a.events = func() (io.ReadCloser, error) { return io.NopCloser(strings.NewReader("configreloaded>>\n")), nil }
	if code := a.run([]string{"watch"}); code != 0 || len(h.evals) != 4 {
		t.Errorf("watch: %d %s, evals = %q", code, errOut, h.evals)
	}
	if line := v.line(); line != "reverted cancelled" {
		t.Errorf("said %q", line)
	}
	v.reverted()
}

// Keep was pressed as the display went: the event is still under way.
func TestPreviewDoesNotKeepForOtherDisplays(t *testing.T) {
	v := newSession(t).begin()
	v.write("monitors.json", laptopJSON)
	fmt.Fprintln(v.in, "keep")
	v.reverted()
}

// Another command that changes or saves the layout ends the preview first,
// so it never works on an unconfirmed arrangement.
func TestProfileSaveEndsAPreviewFirst(t *testing.T) {
	s := newSession(t)
	v := s.begin()
	if out, err := s.command("profile", "save", "desk").CombinedOutput(); err != nil {
		t.Fatalf("%v: %s", err, out)
	}
	if e := s.evals(); len(e) != 2 {
		t.Errorf("save did not wait for the revert: %q", e)
	}
	if line := v.line(); line != "reverted cancelled" {
		t.Errorf("said %q", line)
	}
}

func TestPreviewKeepSavesTheMatchingProfile(t *testing.T) {
	s := newSession(t)
	if out, err := s.command("profile", "save", "desk").CombinedOutput(); err != nil {
		t.Fatalf("%v: %s", err, out)
	}
	v := s.begin()
	s.write("monitors.json", strings.Replace(dockJSON, `"x":0,"y":0`, `"x":4480,"y":1350`, 1))
	fmt.Fprintln(v.in, "keep")
	if line := v.line(); line != "kept desk" {
		t.Errorf("said %q", line)
	}
	if err := v.cmd.Wait(); err != nil {
		t.Error(err)
	}
	if e := s.evals(); len(e) != 1 {
		t.Errorf("a kept arrangement was changed: %q", e)
	}
	p := s.profiles()
	if len(p) != 1 || p[0].Monitors[1].Position != "4480x1350" || p[0].Monitors[0].Position != "4480x0" || len(p[0].Monitors[1].Workspaces) != 1 {
		t.Errorf("saved %+v", p)
	}
}

func TestPreviewFailureRestores(t *testing.T) {
	s := newSession(t)
	ms, _ := display.ParseMonitors([]byte(dockJSON))
	request, _ := json.Marshal(display.Capture("", ms, nil))
	s.write("fail", "")
	c := s.command("preview")
	c.Stdin = strings.NewReader(string(request) + "\n")
	out, err := c.CombinedOutput()
	if err == nil || !strings.Contains(string(out), "bad rule") || len(s.evals()) != 2 {
		t.Errorf("err %v, out %s, evals %q", err, out, s.evals())
	}
}

func TestPreviewTimesOut(t *testing.T) {
	a, h, out, _ := harness(t)
	ms, _ := display.ParseMonitors([]byte(dockJSON))
	request, _ := json.Marshal(display.Capture("", ms, nil))
	in, w := io.Pipe()
	defer w.Close()
	go fmt.Fprintf(w, "%s\n", request)
	a.stdin = in
	quiet, ew := io.Pipe()
	defer ew.Close()
	a.events = func() (io.ReadCloser, error) { return quiet, nil }
	var asked time.Duration
	a.after = func(d time.Duration) <-chan time.Time {
		asked = d
		c := make(chan time.Time, 1)
		c <- time.Time{}
		return c
	}
	if code := a.run([]string{"preview"}); code != 0 || len(h.evals) != 2 || asked != 15*time.Second || !strings.Contains(out.String(), "reverted timeout") {
		t.Errorf("%d after %s: %q %q", code, asked, h.evals, out)
	}
}
