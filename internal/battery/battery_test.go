package battery

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

var start = time.Date(2026, 12, 18, 22, 10, 0, 0, time.UTC)

// supply writes one power supply under root from "name=value" pairs.
func supply(t *testing.T, root, name string, values ...string) {
	t.Helper()
	dir := filepath.Join(root, name)
	if err := os.MkdirAll(dir, 0o755); err != nil {
		t.Fatal(err)
	}
	for _, v := range values {
		k, val, _ := strings.Cut(v, "=")
		if err := os.WriteFile(filepath.Join(dir, k), []byte(val+"\n"), 0o644); err != nil {
			t.Fatal(err)
		}
	}
}

func text(p *float64) string {
	b, _ := json.Marshal(p)
	return string(b)
}

func TestRead(t *testing.T) {
	for _, c := range []struct {
		name            string
		supplies        map[string][]string
		present         bool
		percent, health string
		external        string
	}{
		{"none", nil, false, "null", "null", "null"},
		{"mouse and charger only", map[string][]string{"hid": {"type=Battery", "scope=Device", "capacity=50"}, "AC": {"type=Mains", "online=1"}}, false, "null", "null", "null"},
		{"empty bay", map[string][]string{"BAT0": {"type=Battery", "present=0"}}, false, "null", "null", "null"},
		{"energy", map[string][]string{"BAT0": {"type=Battery", "present=1", "status=Discharging", "energy_now=30000000", "energy_full=40000000", "energy_full_design=50000000"}}, true, "75", "80", "false"},
		{"charge", map[string][]string{"BAT0": {"type=Battery", "status=Charging", "charge_now=1000000", "charge_full=3000000", "charge_full_design=4000000"}}, true, "33.3", "75", "true"},
		{"two batteries", map[string][]string{
			"BAT0": {"type=Battery", "status=Unknown", "energy_now=10000000", "energy_full=20000000", "energy_full_design=20000000"},
			"BAT1": {"type=Battery", "status=Discharging", "energy_now=50000000", "energy_full=60000000", "energy_full_design=80000000"}}, true, "75", "80", "false"},
		{"two batteries, one without a design", map[string][]string{
			"BAT0": {"type=Battery", "energy_now=10000000", "energy_full=20000000", "energy_full_design=0"},
			"BAT1": {"type=Battery", "energy_now=50000000", "energy_full=60000000", "energy_full_design=80000000"}}, true, "75", "null", "null"},
		{"capacity only", map[string][]string{"BAT0": {"type=Battery", "status=Full", "capacity=99"}}, true, "99", "null", "true"},
		{"no readings", map[string][]string{"BAT0": {"type=Battery", "status=Unknown"}}, true, "null", "null", "null"},
		{"garbage", map[string][]string{"BAT0": {"type=Battery", "energy_now=-5", "energy_full=x", "capacity="}}, true, "null", "null", "null"},
		{"fuller than its design", map[string][]string{"BAT0": {"type=Battery", "energy_now=52000000", "energy_full=51000000", "energy_full_design=50000000"}}, true, "100", "100", "null"},
	} {
		t.Run(c.name, func(t *testing.T) {
			root := t.TempDir()
			for n, v := range c.supplies {
				supply(t, root, n, v...)
			}
			s := Read(root)
			ext, _ := json.Marshal(s.External)
			if s.Present != c.present || text(s.Percent) != c.percent || text(s.Health) != c.health || string(ext) != c.external {
				t.Errorf("got present %v percent %s health %s external %s", s.Present, text(s.Percent), text(s.Health), ext)
			}
		})
	}
	if Read(filepath.Join(t.TempDir(), "missing")).Present {
		t.Error("a missing folder is a battery")
	}
}

func state(percent float64) State { return State{Present: true, Percent: &percent} }

func TestSleepAndWake(t *testing.T) {
	var h History
	h.Sleep(state(80), start, "boot1")
	h.Wake(state(76), start.Add(8*time.Hour), "boot1")
	if len(h.Sleeps) != 1 || h.Pending != nil {
		t.Fatalf("%+v", h)
	}
	s := h.Sleeps[0]
	if *s.Before.Percent != 80 || *s.After.Percent != 76 || s.After.Time.Sub(s.Before.Time) != 8*time.Hour {
		t.Errorf("%+v", s)
	}

	// A wake nobody saw the start of says nothing about the drain.
	h.Wake(state(70), start.Add(9*time.Hour), "boot1")
	if len(h.Sleeps) != 1 {
		t.Error("a wake without a sleep was recorded")
	}
	// Under a minute is an aborted suspend.
	h.Sleep(state(70), start.Add(10*time.Hour), "boot1")
	h.Wake(state(70), start.Add(10*time.Hour+30*time.Second), "boot1")
	if len(h.Sleeps) != 1 || h.Pending != nil {
		t.Errorf("an aborted suspend was recorded: %+v", h)
	}
}

func TestMissingReadingsStayUnknown(t *testing.T) {
	var h History
	h.Sleep(State{Present: true}, start, "b")
	h.Wake(state(50), start.Add(time.Hour), "b")
	if len(h.Sleeps) != 1 || h.Sleeps[0].Before.Percent != nil || *h.Sleeps[0].After.Percent != 50 {
		t.Errorf("%+v", h)
	}
	// Without a battery there is nothing to record.
	h = History{}
	h.Sleep(State{}, start, "b")
	if h.Pending != nil {
		t.Error("recorded a machine without a battery")
	}
}

// The battery ran out or the machine was restarted while asleep: no wake
// was seen, and the next boot's charge is not taken for one.
func TestRebootWhileAsleep(t *testing.T) {
	for name, next := range map[string]func(*History){
		"wake":   func(h *History) { h.Wake(state(5), start.Add(time.Hour), "boot2") },
		"sleep":  func(h *History) { h.Sleep(state(5), start.Add(time.Hour), "boot2") },
		"expire": func(h *History) { h.Expire(start.Add(time.Hour), "boot2") },
	} {
		var h History
		h.Sleep(state(80), start, "boot1")
		next(&h)
		if len(h.Sleeps) != 1 || h.Sleeps[0].After != nil {
			t.Errorf("%s: %+v", name, h)
		}
	}
	// Still asleep as far as anyone knows: kept as it is.
	var h History
	h.Sleep(state(80), start, "boot1")
	if h.Expire(start.Add(time.Second), "boot1") || h.Pending == nil {
		t.Error("the sleep in progress was closed")
	}
}

func TestBounds(t *testing.T) {
	var h History
	for i := range MaxSleeps + 5 {
		at := start.Add(time.Duration(i) * time.Hour)
		h.Sleep(state(80), at, "b")
		h.Wake(state(79), at.Add(30*time.Minute), "b")
	}
	if len(h.Sleeps) != MaxSleeps || !h.Sleeps[0].Before.Time.Equal(start.Add(5*time.Hour)) {
		t.Errorf("%d sleeps from %v", len(h.Sleeps), h.Sleeps[0].Before.Time)
	}
	last := h.Sleeps[MaxSleeps-1].Before.Time
	if !h.Expire(last.Add(MaxAge), "b") || len(h.Sleeps) != 1 {
		t.Errorf("after the age limit: %d sleeps", len(h.Sleeps))
	}
	if h.Expire(last.Add(MaxAge), "b") {
		t.Error("nothing to expire, but reported a change")
	}
}

func TestLoadAndSave(t *testing.T) {
	path := filepath.Join(t.TempDir(), "state", "battery.json")
	if h, err := Load(path); err != nil || len(h.Sleeps) != 0 {
		t.Errorf("missing file: %+v %v", h, err)
	}
	var h History
	h.Sleep(state(80), start, "b")
	h.Wake(State{Present: true}, start.Add(time.Hour), "b")
	if err := h.Save(path); err != nil {
		t.Fatal(err)
	}
	if info, err := os.Stat(path); err != nil || info.Mode().Perm() != 0o600 {
		t.Errorf("mode %v %v", info, err)
	}
	got, err := Load(path)
	if err != nil || len(got.Sleeps) != 1 || got.Sleeps[0].After.Percent != nil {
		t.Errorf("%+v %v", got, err)
	}
	if err := os.WriteFile(path, []byte("{half"), 0o600); err != nil {
		t.Fatal(err)
	}
	if h, err := Load(path); err == nil || len(h.Sleeps) != 0 {
		t.Errorf("broken file: %+v %v", h, err)
	}
}
