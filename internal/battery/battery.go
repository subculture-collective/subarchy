// Package battery reads battery health and charge from sysfs and keeps a
// short local history of the charge across sleep (issue #396, ADR 0054).
//
// Nothing here runs in the background. hypridle, which already listens for
// logind's PrepareForSleep, runs `subcult battery sleep` and `wake`; the
// battery panel reads the rest when it opens. A reading the firmware does
// not give is nil, never 0.
package battery

import (
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"

	"git.subcult.tv/subculture-collective/subarchy/internal/atomicfile"
)

// What the history keeps: at most this many sleeps, none older than MaxAge.
const (
	MaxSleeps = 30
	MaxAge    = 30 * 24 * time.Hour
	// minSleep: anything shorter is an aborted suspend and says nothing
	// about the drain.
	minSleep = time.Minute
)

// State is the laptop's batteries together, as sysfs has them now.
type State struct {
	Present bool
	Percent *float64 // charge, 0–100
	Health  *float64 // full charge against the design, 0–100
	// External: on a charger (charging, full or held at a limit).
	External *bool
}

// Read adds up the laptop batteries under root (/sys/class/power_supply).
// Batteries of mice and headsets have the scope Device and do not count.
func Read(root string) State {
	var s State
	dirs, _ := filepath.Glob(filepath.Join(root, "*"))
	var now, full, design float64
	var capacity *float64
	count, unit := 0, ""
	charge, health := true, true
	discharging, external := false, false
	for _, dir := range dirs {
		if word(dir, "type") != "Battery" || word(dir, "scope") == "Device" || word(dir, "present") == "0" {
			continue
		}
		count++
		switch word(dir, "status") {
		case "Discharging":
			discharging = true
		case "Charging", "Full", "Not charging":
			external = true
		}
		u := "energy"
		if number(dir, "energy_full") == nil {
			u = "charge"
		}
		n, f, d := number(dir, u+"_now"), number(dir, u+"_full"), number(dir, u+"_full_design")
		// µWh and µAh do not add up.
		if f == nil || *f == 0 || unit != "" && u != unit {
			charge, health = false, false
		} else {
			unit = u
			full += *f
			if n != nil {
				now += *n
			} else {
				charge = false
			}
			if d != nil && *d > 0 {
				design += *d
			} else {
				health = false
			}
		}
		capacity = number(dir, "capacity")
	}
	if count == 0 {
		return s
	}
	s.Present = true
	if charge {
		s.Percent = percent(now / full * 100)
	} else if count == 1 && capacity != nil {
		s.Percent = percent(*capacity)
	}
	if health {
		s.Health = percent(full / design * 100)
	}
	// With two batteries one can idle while the other drains.
	if discharging || external {
		on := !discharging
		s.External = &on
	}
	return s
}

func percent(v float64) *float64 {
	v = math.Min(math.Round(v*10)/10, 100)
	return &v
}

func word(dir, name string) string {
	b, err := os.ReadFile(filepath.Join(dir, name))
	if err != nil {
		return ""
	}
	return strings.TrimSpace(string(b))
}

func number(dir, name string) *float64 {
	n, err := strconv.ParseUint(word(dir, name), 10, 63)
	if err != nil {
		return nil
	}
	v := float64(n)
	return &v
}

// Reading is the charge at one moment.
type Reading struct {
	Time     time.Time `json:"time"`
	Percent  *float64  `json:"percent"`
	External *bool     `json:"external"`
}

// Sleep is one suspend or hibernation. After is nil when no wake was seen:
// the battery ran out, or the machine was restarted.
type Sleep struct {
	Before Reading  `json:"before"`
	After  *Reading `json:"after"`
}

// Pending is a sleep whose wake has not come yet.
type Pending struct {
	BootID string  `json:"bootId"`
	Before Reading `json:"before"`
}

// History is the file: the sleeps, oldest first.
type History struct {
	Pending *Pending `json:"pending,omitempty"`
	Sleeps  []Sleep  `json:"sleeps"`
}

func reading(s State, now time.Time) Reading {
	return Reading{Time: now, Percent: s.Percent, External: s.External}
}

// Sleep notes the charge before the machine sleeps.
func (h *History) Sleep(s State, now time.Time, bootID string) {
	h.closePending()
	h.Expire(now, bootID)
	if s.Present {
		h.Pending = &Pending{BootID: bootID, Before: reading(s, now)}
	}
}

// Wake pairs the charge after the sleep with the one before it. Without a
// Sleep on this boot there is nothing to compare with.
func (h *History) Wake(s State, now time.Time, bootID string) {
	h.Expire(now, bootID)
	p := h.Pending
	if p == nil {
		return
	}
	h.Pending = nil
	// A clock set back during the sleep is kept; its length reads unknown.
	if d := now.Sub(p.Before.Time); d >= 0 && d < minSleep {
		return
	}
	after := reading(s, now)
	h.Sleeps = append(h.Sleeps, Sleep{Before: p.Before, After: &after})
	h.Expire(now, bootID)
}

// Expire drops what is past the limits and closes a sleep an earlier boot
// left open. It reports whether anything changed.
func (h *History) Expire(now time.Time, bootID string) bool {
	changed := false
	if h.Pending != nil && h.Pending.BootID != bootID {
		h.closePending()
		changed = true
	}
	var keep []Sleep
	for _, s := range h.Sleeps {
		if now.Sub(s.Before.Time) <= MaxAge {
			keep = append(keep, s)
		}
	}
	keep = keep[max(0, len(keep)-MaxSleeps):]
	changed = changed || len(keep) != len(h.Sleeps)
	h.Sleeps = keep
	return changed
}

func (h *History) closePending() {
	if h.Pending != nil {
		h.Sleeps = append(h.Sleeps, Sleep{Before: h.Pending.Before})
		h.Pending = nil
	}
}

// Load reads the history; a missing file is an empty one. A broken file is
// an error with an empty history, which the next Save puts in its place.
func Load(path string) (History, error) {
	b, err := os.ReadFile(path)
	if errors.Is(err, os.ErrNotExist) {
		return History{}, nil
	}
	if err != nil {
		return History{}, err
	}
	var h History
	if err := json.Unmarshal(b, &h); err != nil {
		return History{}, fmt.Errorf("%s: %w", path, err)
	}
	return h, nil
}

// Save writes the history, readable by its owner only.
func (h History) Save(path string) error {
	b, err := json.Marshal(h)
	if err != nil {
		return err
	}
	return atomicfile.Write(path, append(b, '\n'), 0o600)
}
