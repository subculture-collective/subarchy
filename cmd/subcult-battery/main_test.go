package main

import (
	"bytes"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func put(t *testing.T, dir, name, value string) {
	t.Helper()
	if err := os.MkdirAll(dir, 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(dir, name), []byte(value), 0o644); err != nil {
		t.Fatal(err)
	}
}

func TestSleepWakeShowClear(t *testing.T) {
	root := t.TempDir()
	bat := filepath.Join(root, "supply", "BAT0")
	for k, v := range map[string]string{"type": "Battery", "status": "Discharging", "energy_now": "40000000", "energy_full": "50000000", "energy_full_design": "50000000"} {
		put(t, bat, k, v)
	}
	var out, errs bytes.Buffer
	now := time.Date(2026, 12, 18, 22, 10, 0, 0, time.UTC)
	a := &app{stdout: &out, stderr: &errs, supplies: filepath.Join(root, "supply"),
		path: filepath.Join(root, "state", "battery.json"), bootID: "b", now: func() time.Time { return now }}
	run := func(want int, args ...string) string {
		t.Helper()
		out.Reset()
		errs.Reset()
		if code := a.run(args); code != want {
			t.Fatalf("%q: exit %d, %s", args, code, errs.String())
		}
		return out.String()
	}

	if got := run(0); !strings.Contains(got, "Health 100 %") || !strings.Contains(got, "No sleeps recorded") {
		t.Errorf("empty: %s", got)
	}
	if _, err := os.Stat(a.path); err == nil {
		t.Error("showing wrote a file")
	}
	run(0, "sleep")
	now = now.Add(8 * time.Hour)
	put(t, bat, "energy_now", "38000000")
	run(0, "wake")
	if got := run(0); !strings.Contains(got, "80 % → 76 %") || !strings.Contains(got, "8h0m") {
		t.Errorf("one sleep: %s", got)
	}

	// A wake without a reading reads unknown, not 0.
	now = now.Add(time.Hour)
	run(0, "sleep")
	now = now.Add(time.Hour)
	for _, f := range []string{"energy_now", "energy_full"} {
		os.Remove(filepath.Join(bat, f))
	}
	run(0, "wake")
	if got := run(0); !strings.Contains(got, "76 % → unknown") || !strings.Contains(got, "Health unknown") {
		t.Errorf("no reading: %s", got)
	}

	var doc struct {
		Present bool
		Health  *float64
		Sleeps  []struct {
			Before struct{ Percent *float64 }
			After  *struct{ Percent *float64 }
		}
	}
	if err := json.Unmarshal([]byte(run(0, "--json")), &doc); err != nil {
		t.Fatal(err)
	}
	if !doc.Present || doc.Health != nil || len(doc.Sleeps) != 2 || doc.Sleeps[0].After.Percent != nil || *doc.Sleeps[1].After.Percent != 76 {
		t.Errorf("newest first: %+v", doc)
	}

	// Entries past the age limit leave the file when it is shown.
	now = now.Add(40 * 24 * time.Hour)
	run(0)
	if b, _ := os.ReadFile(a.path); strings.Contains(string(b), "percent") {
		t.Errorf("expired entries stay on disk: %s", b)
	}

	run(0, "sleep")
	run(0, "clear")
	if _, err := os.Stat(a.path); !os.IsNotExist(err) {
		t.Errorf("after clear: %v", err)
	}
	run(0, "clear")

	// A broken file is replaced at the next sleep instead of blocking it.
	put(t, filepath.Dir(a.path), "battery.json", "{half")
	run(0, "sleep")
	if b, _ := os.ReadFile(a.path); !json.Valid(b) {
		t.Errorf("broken file kept: %s", b)
	}
	run(2, "nonsense")
}
