package display

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"testing"
)

const monitorsJSON = `[
 {"id":0,"name":"eDP-1","description":"Samsung Display Corp. 0x414D","width":3456,"height":2160,"refreshRate":60.001,"x":4480,"y":0,"scale":1.6,"transform":0,"disabled":false},
 {"id":1,"name":"DP-3","description":"LG Electronics 32GK650F 108NTBKDK213","width":2560,"height":1440,"refreshRate":143.972,"x":0,"y":0,"scale":1.0,"transform":0,"disabled":false},
 {"id":2,"name":"DP-2","description":"ONN 100002487","width":1920,"height":1080,"refreshRate":60.0,"x":2560,"y":0,"scale":1.0,"transform":0,"disabled":false},
 {"id":3,"name":"DVI-I-1","description":"ONN 100002487","width":1920,"height":1080,"refreshRate":60.0,"x":-1080,"y":0,"scale":1.0,"transform":1,"disabled":false}
]`

const workspacesJSON = `[{"id":1,"monitor":"DP-3"},{"id":2,"monitor":"DP-3"},{"id":5,"monitor":"DVI-I-1"},{"id":8,"monitor":"DP-2"},{"id":-98,"monitor":"DP-3"}]`

func dock(t *testing.T) ([]Monitor, []Workspace) {
	t.Helper()
	ms, err := ParseMonitors([]byte(monitorsJSON))
	if err != nil {
		t.Fatal(err)
	}
	ws, err := ParseWorkspaces([]byte(workspacesJSON))
	if err != nil {
		t.Fatal(err)
	}
	return ms, ws
}

func TestIdentityIgnoresConnectors(t *testing.T) {
	ms, _ := dock(t)
	id := Identity(ms)
	want := []string{"LG Electronics 32GK650F 108NTBKDK213", "ONN 100002487", "ONN 100002487", "Samsung Display Corp. 0x414D"}
	if strings.Join(id, "|") != strings.Join(want, "|") {
		t.Errorf("identity = %v", id)
	}
	ms[1].Name, ms[2].Name = ms[2].Name, ms[1].Name // the dock swapped connectors
	if !sameIdentity(Identity(ms), want) {
		t.Error("connector names do not change the identity")
	}
	if sameIdentity(Identity(ms[:2]), want) {
		t.Error("fewer monitors is another identity")
	}
}

func TestCaptureAndPlan(t *testing.T) {
	ms, ws := dock(t)
	p := Capture("home-dock", ms, ws)
	if len(p.Monitors) != 4 || p.Monitors[1].Mode != "2560x1440@143.972" || p.Monitors[0].Position != "4480x0" || p.Monitors[3].Transform != 1 {
		t.Errorf("capture: %+v", p.Monitors)
	}
	if strings.Join(intsToStr(p.Monitors[1].Workspaces), ",") != "1,2" || strings.Join(intsToStr(p.Monitors[3].Workspaces), ",") != "5" {
		t.Errorf("workspaces: %+v", p.Monitors)
	}
	// Dock re-enumerated: the LG and the landscape ONN swapped connectors.
	ms[1].Name, ms[2].Name = "DP-2", "DP-3"
	steps, missing := Plan(p, ms)
	if len(missing) != 0 {
		t.Errorf("missing %v", missing)
	}
	var evals, moves []string
	for _, s := range steps {
		if s.Kind == "eval" {
			evals = append(evals, s.Lua)
		} else {
			moves = append(moves, s.Lua)
		}
	}
	if len(evals) != 4 || len(moves) != 4 {
		t.Fatalf("steps = %+v", steps)
	}
	if !strings.Contains(evals[1], `output = "DP-2"`) || !strings.Contains(evals[1], `mode = "2560x1440@143.972"`) || !strings.Contains(evals[1], `position = "0x0"`) {
		t.Errorf("the LG follows its description to DP-2: %s", evals[1])
	}
	if !strings.Contains(moves[0], `workspace = "1", monitor = "DP-2"`) {
		t.Errorf("workspace 1 goes with the LG: %s", moves[0])
	}
	// The two ONNs share a description: the portrait one is still on its
	// saved connector, DVI-I-1; the landscape one's DP-2 is now the LG, so
	// it takes the ONN left over, DP-3.
	if !strings.Contains(evals[2], `output = "DP-3"`) || !strings.Contains(evals[2], `transform = 0`) || !strings.Contains(evals[3], `output = "DVI-I-1"`) || !strings.Contains(evals[3], `transform = 1`) {
		t.Errorf("identical monitors map in name order: %s | %s", evals[2], evals[3])
	}
	if !strings.Contains(evals[0], `output = "eDP-1"`) || !strings.Contains(evals[0], `scale = 1.6`) {
		t.Errorf("panel: %s", evals[0])
	}
}

// Identical monitors (issue #98) go back to the connectors they were saved
// on. "DP-10" sorts before "DP-9", so connector-name order alone would swap
// these two. A profile saved before connectors were recorded keeps
// connector-name order.
func TestPlanIdenticalMonitorsByConnector(t *testing.T) {
	ms := []Monitor{
		{Name: "DP-9", Description: "ONN 100002487", Width: 1920, Height: 1080, RefreshRate: 60, Transform: 1},
		{Name: "DP-10", Description: "ONN 100002487", Width: 1920, Height: 1080, RefreshRate: 60, X: 1080},
	}
	p := Capture("pair", ms, nil)
	if p.Monitors[0].Connector != "DP-9" || p.Monitors[1].Connector != "DP-10" {
		t.Fatalf("capture records the connectors: %+v", p.Monitors)
	}
	steps, _ := Plan(p, ms)
	if !strings.Contains(steps[0].Lua, `output = "DP-9"`) || !strings.Contains(steps[0].Lua, `transform = 1`) || !strings.Contains(steps[1].Lua, `output = "DP-10"`) {
		t.Errorf("each layout returns to its connector: %s | %s", steps[0].Lua, steps[1].Lua)
	}
	for i := range p.Monitors {
		p.Monitors[i].Connector = ""
	}
	steps, _ = Plan(p, ms)
	if !strings.Contains(steps[0].Lua, `output = "DP-10"`) || !strings.Contains(steps[1].Lua, `output = "DP-9"`) {
		t.Errorf("an old profile keeps connector-name order: %s | %s", steps[0].Lua, steps[1].Lua)
	}
}

func TestPlanIdenticalMonitorsFollowSerialAcrossConnectorSwap(t *testing.T) {
	ms, err := ParseMonitors([]byte(`[
 {"name":"DP-9","description":"ONN pair","serial":"portrait","transform":1},
 {"name":"DP-10","description":"ONN pair","serial":"landscape","transform":0}
]`))
	if err != nil {
		t.Fatal(err)
	}
	p := Capture("pair", ms, []Workspace{{ID: 5, Monitor: "DP-9"}, {ID: 8, Monitor: "DP-10"}})
	raw, err := json.Marshal(p)
	if err != nil || !strings.Contains(string(raw), `"serial":"portrait"`) {
		t.Fatalf("capture must retain the hardware serial: %s, %v", raw, err)
	}
	p = Profile{}
	if err := json.Unmarshal(raw, &p); err != nil {
		t.Fatal(err)
	}
	ms[0].Name, ms[1].Name = ms[1].Name, ms[0].Name
	steps, missing := Plan(p, ms)
	if len(missing) != 0 || len(steps) != 4 {
		t.Fatalf("plan = %+v, missing %v", steps, missing)
	}
	if !strings.Contains(steps[0].Lua, `output = "DP-10"`) || !strings.Contains(steps[0].Lua, `transform = 1`) ||
		!strings.Contains(steps[1].Lua, `output = "DP-9"`) ||
		!strings.Contains(steps[2].Lua, `workspace = "5", monitor = "DP-10"`) ||
		!strings.Contains(steps[3].Lua, `workspace = "8", monitor = "DP-9"`) {
		t.Fatalf("layouts and workspaces must follow the physical monitors: %+v", steps)
	}
}

func TestPlanAmbiguousSerialsUseSavedConnectors(t *testing.T) {
	for _, tc := range []struct {
		name  string
		saved [2]string
		live  [2]string
	}{
		{"empty", [2]string{"", ""}, [2]string{"", ""}},
		{"blank", [2]string{" ", " "}, [2]string{" ", " "}},
		{"duplicate live", [2]string{"portrait", "landscape"}, [2]string{"portrait", "portrait"}},
		{"duplicate saved", [2]string{"shared", "shared"}, [2]string{"shared", "other"}},
		{"unmatched", [2]string{"old-portrait", "old-landscape"}, [2]string{"new-portrait", "new-landscape"}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			ms := []Monitor{
				{Name: "DP-9", Description: "ONN pair", Serial: tc.saved[0], Transform: 1},
				{Name: "DP-10", Description: "ONN pair", Serial: tc.saved[1]},
			}
			p := Capture("pair", ms, nil)
			ms[0].Serial, ms[1].Serial = tc.live[0], tc.live[1]
			steps, missing := Plan(p, ms)
			if len(missing) != 0 || len(steps) != 2 ||
				!strings.Contains(steps[0].Lua, `output = "DP-9"`) ||
				!strings.Contains(steps[0].Lua, `transform = 1`) ||
				!strings.Contains(steps[1].Lua, `output = "DP-10"`) {
				t.Fatalf("ambiguous serials must not override saved connectors: %+v, missing %v", steps, missing)
			}
		})
	}
}

// Exercise the saved store used by the watcher, not just an in-memory
// profile. Neither connector survives and live enumeration is reversed.
func TestStoredProfileFollowsSerialAfterFullRenumber(t *testing.T) {
	ms := []Monitor{
		{Name: "DP-9", Description: "ONN pair", Serial: "portrait", Width: 1920, Height: 1080, RefreshRate: 60, X: -1080, Scale: 1, Transform: 1},
		{Name: "DP-10", Description: "ONN pair", Serial: "landscape", Width: 1920, Height: 1080, RefreshRate: 75, X: 2560, Scale: 1.25},
	}
	path := filepath.Join(t.TempDir(), "profiles.json")
	if err := Save(path, Store{Profiles: []Profile{Capture("desk", ms, []Workspace{{ID: 5, Monitor: "DP-9"}, {ID: 8, Monitor: "DP-10"}})}}); err != nil {
		t.Fatal(err)
	}
	store, err := Load(path)
	if err != nil {
		t.Fatal(err)
	}
	ms[0].Name, ms[1].Name = "DP-12", "DP-11"
	ms[0], ms[1] = ms[1], ms[0]
	p, ok := store.Match(ms)
	if !ok || p.Name != "desk" {
		t.Fatalf("saved profile must still match the connected set: %+v, %v", p, ok)
	}
	steps, missing := Plan(p, ms)
	want := []Step{
		{"eval", `hl.monitor({ output = "DP-12", disabled = false, mode = "1920x1080@60", position = "-1080x0", scale = 1, transform = 1, mirror = "" })`},
		{"eval", `hl.monitor({ output = "DP-11", disabled = false, mode = "1920x1080@75", position = "2560x0", scale = 1.25, transform = 0, mirror = "" })`},
		{"dispatch", `hl.dsp.workspace.move({ workspace = "5", monitor = "DP-12" })`},
		{"dispatch", `hl.dsp.workspace.move({ workspace = "8", monitor = "DP-11" })`},
	}
	if len(missing) != 0 || len(steps) != len(want) {
		t.Fatalf("plan = %+v, missing %v", steps, missing)
	}
	for i := range want {
		if steps[i] != want[i] {
			t.Errorf("step %d = %+v, want %+v", i, steps[i], want[i])
		}
	}
}

func TestPlanReservesSerialBeforeConnectorFallback(t *testing.T) {
	ms := []Monitor{
		{Name: "DP-9", Description: "ONN pair"},
		{Name: "DP-10", Description: "ONN pair", Serial: "portrait", Transform: 1},
	}
	p := Capture("pair", ms, nil)
	ms[0].Name, ms[1].Name = ms[1].Name, ms[0].Name
	steps, missing := Plan(p, ms)
	if len(missing) != 0 || len(steps) != 2 ||
		!strings.Contains(steps[0].Lua, `output = "DP-10"`) ||
		!strings.Contains(steps[1].Lua, `output = "DP-9"`) ||
		!strings.Contains(steps[1].Lua, `transform = 1`) {
		t.Fatalf("connector fallback must not steal the serial match: %+v, missing %v", steps, missing)
	}
}

func TestPlanMissingAndDisabled(t *testing.T) {
	ms, ws := dock(t)
	p := Capture("home-dock", ms, ws)
	p.Monitors[0].Disabled = true // clamshell: the panel off
	steps, missing := Plan(p, ms[:3])
	if len(missing) != 1 || missing[0] != "ONN 100002487" {
		t.Errorf("one ONN unplugged: missing = %v", missing)
	}
	if steps[0].Lua != `hl.monitor({ output = "eDP-1", disabled = true })` {
		t.Errorf("disabled rule: %s", steps[0].Lua)
	}
}

func TestStoreMatchUpsertRemove(t *testing.T) {
	ms, ws := dock(t)
	path := filepath.Join(t.TempDir(), "display", "profiles.json")
	s, err := Load(path)
	if err != nil || s.Schema != 1 || len(s.Profiles) != 0 {
		t.Fatalf("empty store: %+v, %v", s, err)
	}
	s.Upsert(Capture("home-dock", ms, ws))
	s.Upsert(Capture("laptop", ms[:1], nil))
	s.Upsert(Capture("home-dock", ms, ws)) // replaces, not duplicates
	if len(s.Profiles) != 2 {
		t.Errorf("upsert: %d profiles", len(s.Profiles))
	}
	if err := Save(path, s); err != nil {
		t.Fatal(err)
	}
	back, err := Load(path)
	if err != nil || len(back.Profiles) != 2 {
		t.Fatalf("round trip: %+v, %v", back, err)
	}
	if p, ok := back.Match(ms); !ok || p.Name != "home-dock" {
		t.Errorf("match dock: %+v %v", p, ok)
	}
	if p, ok := back.Match(ms[:1]); !ok || p.Name != "laptop" {
		t.Errorf("match laptop: %+v %v", p, ok)
	}
	if _, ok := back.Match(ms[:2]); ok {
		t.Error("an unknown set matches nothing")
	}
	if !back.Remove("laptop") || back.Remove("laptop") || len(back.Profiles) != 1 {
		t.Error("remove")
	}
}

func TestConcurrentSavesLeaveACompletePrivateStore(t *testing.T) {
	path := filepath.Join(t.TempDir(), "display", "profiles.json")
	start := make(chan struct{})
	errors := make(chan error, 32)
	var writers sync.WaitGroup
	for i := range 32 {
		writers.Go(func() {
			<-start
			errors <- Save(path, Store{Profiles: []Profile{{Name: strconv.Itoa(i) + strings.Repeat("x", 4096)}}})
		})
	}
	close(start)
	writers.Wait()
	close(errors)
	for err := range errors {
		if err != nil {
			t.Errorf("concurrent save: %v", err)
		}
	}
	if saved, err := Load(path); err != nil || len(saved.Profiles) != 1 || len(saved.Profiles[0].Name) < 4097 {
		t.Errorf("incomplete final store: %+v, %v", saved, err)
	}
	info, err := os.Stat(path)
	if err != nil || info.Mode().Perm() != 0o600 {
		t.Fatalf("private store mode: %v, %v", info, err)
	}
	entries, err := os.ReadDir(filepath.Dir(path))
	if err != nil || len(entries) != 1 || entries[0].Name() != "profiles.json" {
		t.Errorf("save left temporary files: %v, %v", entries, err)
	}
}

func TestLuaStringAndEvents(t *testing.T) {
	if got := luaString(`A "quoted" \ name`); got != `"A \"quoted\" \\ name"` {
		t.Errorf("luaString = %s", got)
	}
	for line, want := range map[string]bool{"monitoradded>>DP-3": true, "monitoraddedv2>>1,DP-3,LG": true, "monitorremoved>>DP-3": true, "configreloaded>>": true, "workspace>>3": false, "focusedmon>>DP-3,1": false} {
		if MonitorEvent(line) != want {
			t.Errorf("%s: %v", line, !want)
		}
	}
}

func intsToStr(a []int) []string {
	out := make([]string, len(a))
	for i, v := range a {
		out[i] = strconv.Itoa(v)
	}
	return out
}
