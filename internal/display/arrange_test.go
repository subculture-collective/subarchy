package display

import (
	"strings"
	"testing"
)

// Two identical panels without a serial, one rotated and left of the
// origin, beside a fractionally scaled laptop panel.
func desk() []Monitor {
	return []Monitor{
		{Name: "eDP-1", Description: "Samsung 0x414D", Width: 3456, Height: 2160, RefreshRate: 60.001, X: 0, Y: 0, Scale: 1.6},
		{Name: "DP-3", Description: "ONN 100002487", Width: 1920, Height: 1080, RefreshRate: 60, X: 2160, Y: 0, Scale: 1},
		{Name: "DP-4", Description: "ONN 100002487", Width: 1920, Height: 1080, RefreshRate: 60, X: -1080, Y: -200, Scale: 1, Transform: 1},
	}
}

func TestArrangeMovesOnlyPositionsAndCanGoBack(t *testing.T) {
	live := desk()
	p := Capture("", live, nil)
	p.Monitors[2].Position = "4080x-840"
	// Only the position is taken from the request.
	p.Monitors[2].Mode, p.Monitors[2].Scale, p.Monitors[2].Transform = "640x480@60", 3, 0
	apply, revert, err := Arrange(p, live)
	if err != nil {
		t.Fatal(err)
	}
	moved := `hl.monitor({ output = "DP-4", disabled = false, mode = "1920x1080@60", position = "4080x-840", scale = 1, transform = 1, mirror = "" })`
	if !strings.Contains(apply, moved) || !strings.Contains(apply, `output = "eDP-1", disabled = false, mode = "3456x2160@60.001", position = "0x0", scale = 1.6, transform = 0`) {
		t.Errorf("apply = %s", apply)
	}
	if !strings.Contains(revert, strings.Replace(moved, "4080x-840", "-1080x-200", 1)) || strings.Count(revert, "hl.monitor(") != 3 {
		t.Errorf("revert = %s", revert)
	}
}

// Identical displays follow a unique serial even when the connectors
// changed since the panel read them.
func TestArrangeUsesProfileIdentity(t *testing.T) {
	live := desk()
	live[1].Serial, live[2].Serial = "A", "B"
	p := Capture("", live, nil)
	p.Monitors[1].Position = "9000x0" // serial A
	live[1].Serial, live[2].Serial = "B", "A"
	apply, _, err := Arrange(p, live)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(apply, `output = "DP-4", disabled = false, mode = "1920x1080@60", position = "9000x0"`) {
		t.Errorf("serial A is on DP-4 now: %s", apply)
	}
}

func TestArrangeLeavesADisabledPanelAlone(t *testing.T) {
	live := desk()
	live[0].Disabled = true
	apply, revert, err := Arrange(Capture("", live, nil), live)
	if err != nil || strings.Contains(apply+revert, "eDP-1") {
		t.Errorf("err %v: %s", err, apply)
	}
}

func TestArrangeRefuses(t *testing.T) {
	for name, change := range map[string]func(p *Profile, live *[]Monitor){
		"display gone":       func(_ *Profile, live *[]Monitor) { *live = (*live)[:2] },
		"display added":      func(p *Profile, _ *[]Monitor) { p.Monitors = p.Monitors[:2] },
		"display re-enabled": func(p *Profile, _ *[]Monitor) { p.Monitors[0].Disabled = true },
		"bad position":       func(p *Profile, _ *[]Monitor) { p.Monitors[0].Position = "auto" },
		"mirrored display":   func(_ *Profile, live *[]Monitor) { (*live)[1].MirrorOf = "0" },
		"no identity":        func(_ *Profile, live *[]Monitor) { (*live)[1].Description = "" },
		"nothing to arrange": func(p *Profile, live *[]Monitor) { p.Monitors, *live = nil, nil },
	} {
		live := desk()
		p := Capture("", live, nil)
		change(&p, &live)
		if _, _, err := Arrange(p, live); err == nil {
			t.Errorf("%s: accepted", name)
		}
	}
}
