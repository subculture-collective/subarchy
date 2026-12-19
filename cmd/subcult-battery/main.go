// Command subcult-battery serves `subcult battery ...` (issue #396):
// `battery` shows the health and the charge used over recent sleeps,
// `battery clear` deletes that history, and `battery sleep` and `battery
// wake` record it, run by hypridle around a sleep (internal/idle).
package main

import (
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"time"

	"git.subcult.tv/subculture-collective/subarchy/internal/battery"
	"git.subcult.tv/subculture-collective/subarchy/internal/dispatch"
)

var routes = []dispatch.Described{
	{Words: []string{"battery"}, Metadata: dispatch.Metadata{
		Summary: "Show battery health and the charge used over recent sleeps", Args: "[--json]", Examples: []string{"subcult battery"}}},
	{Words: []string{"battery", "clear"}, Metadata: dispatch.Metadata{
		Summary: "Delete the recorded sleep history", Examples: []string{"subcult battery clear"}}},
	{Words: []string{"battery", "sleep"}, Metadata: dispatch.Metadata{
		Summary: "Record the charge before a sleep (the idle service)", Hidden: true}},
	{Words: []string{"battery", "wake"}, Metadata: dispatch.Metadata{
		Summary: "Record the charge after a sleep (the idle service)", Hidden: true}},
}

type app struct {
	stdout, stderr io.Writer
	supplies       string // /sys/class/power_supply
	path           string // the history file
	bootID         string
	now            func() time.Time
}

func (a *app) run(args []string) int {
	if len(args) == 1 && args[0] == dispatch.MetadataFlag {
		if err := json.NewEncoder(a.stdout).Encode(routes); err != nil {
			return 1
		}
		return 0
	}
	fs := flag.NewFlagSet("subcult battery", flag.ContinueOnError)
	fs.SetOutput(a.stderr)
	asJSON := fs.Bool("json", false, "print JSON")
	if err := fs.Parse(args); err != nil {
		return 2
	}
	var err error
	switch strings.Join(fs.Args(), " ") {
	case "":
		err = a.show(*asJSON)
	case "clear":
		if err = os.Remove(a.path); errors.Is(err, os.ErrNotExist) {
			err = nil
		}
	case "sleep":
		h := a.load()
		h.Sleep(battery.Read(a.supplies), a.now(), a.bootID)
		err = a.save(h)
	case "wake":
		h := a.load()
		h.Wake(battery.Read(a.supplies), a.now(), a.bootID)
		err = a.save(h)
	default:
		fmt.Fprintln(a.stderr, "Usage: subcult battery [--json] | battery clear")
		return 2
	}
	if err != nil {
		fmt.Fprintf(a.stderr, "subcult battery: %v\n", err)
		return 1
	}
	return 0
}

func (a *app) load() battery.History {
	h, err := battery.Load(a.path)
	if err != nil {
		fmt.Fprintf(a.stderr, "subcult battery: %v; starting a new history\n", err)
	}
	return h
}

// save leaves a machine without a battery without a file.
func (a *app) save(h battery.History) error {
	if h.Pending == nil && len(h.Sleeps) == 0 {
		if _, err := os.Stat(a.path); errors.Is(err, os.ErrNotExist) {
			return nil
		}
	}
	return h.Save(a.path)
}

func (a *app) show(asJSON bool) error {
	s := battery.Read(a.supplies)
	h, err := battery.Load(a.path)
	if err != nil {
		return err
	}
	if h.Expire(a.now(), a.bootID) {
		if err := a.save(h); err != nil {
			return err
		}
	}
	sleeps := append([]battery.Sleep{}, h.Sleeps...)
	slices.Reverse(sleeps)
	if asJSON {
		return json.NewEncoder(a.stdout).Encode(map[string]any{"present": s.Present, "health": s.Health, "sleeps": sleeps})
	}
	if !s.Present {
		fmt.Fprintln(a.stdout, "No laptop battery")
	} else {
		fmt.Fprintln(a.stdout, "Health "+percent(s.Health))
	}
	if len(sleeps) == 0 {
		fmt.Fprintln(a.stdout, "No sleeps recorded")
	}
	for _, sl := range sleeps {
		line := sl.Before.Time.Local().Format("2006-01-02 15:04") + "  " + percent(sl.Before.Percent) + " → "
		if sl.After == nil {
			fmt.Fprintln(a.stdout, line+"no wake recorded")
			continue
		}
		length := "unknown time"
		if d := sl.After.Time.Sub(sl.Before.Time); d > 0 {
			length = strings.TrimSuffix(d.Round(time.Minute).String(), "0s")
		}
		fmt.Fprintln(a.stdout, line+percent(sl.After.Percent)+" in "+length)
	}
	return nil
}

func percent(p *float64) string {
	if p == nil {
		return "unknown"
	}
	return fmt.Sprintf("%g %%", *p)
}

func main() {
	state := os.Getenv("XDG_STATE_HOME")
	if state == "" {
		state = filepath.Join(os.Getenv("HOME"), ".local", "state")
	}
	boot, _ := os.ReadFile("/proc/sys/kernel/random/boot_id")
	a := &app{
		stdout: os.Stdout, stderr: os.Stderr,
		supplies: "/sys/class/power_supply",
		path:     filepath.Join(state, "subcult", "battery.json"),
		bootID:   strings.TrimSpace(string(boot)),
		now:      time.Now,
	}
	os.Exit(a.run(os.Args[1:]))
}
