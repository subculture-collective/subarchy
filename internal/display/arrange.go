package display

import (
	"errors"
	"fmt"
	"regexp"
	"strings"
)

var position = regexp.MustCompile(`^-?\d{1,6}x-?\d{1,6}$`)

// Arrange plans a move of the connected, enabled displays to the positions
// in p, found by the same identity a saved profile uses. Mode, scale and
// rotation stay as they are. It returns the Lua that applies the positions
// and the Lua that restores the present ones. The second names the outputs
// connected now, so it also corrects the rule of one unplugged meanwhile.
func Arrange(p Profile, monitors []Monitor) (apply, revert string, err error) {
	var live []Monitor
	for _, m := range monitors {
		if m.Disabled || m.Name == "FALLBACK" {
			continue
		}
		if m.MirrorOf != "" && m.MirrorOf != "none" {
			return "", "", fmt.Errorf("%s mirrors another display; stop mirroring first", m.Name)
		}
		if m.Description == "" {
			return "", "", fmt.Errorf("%s reports no make or model to identify it by", m.Name)
		}
		live = append(live, m)
	}
	var wanted Profile
	for _, pm := range p.Monitors {
		if !pm.Disabled {
			wanted.Monitors = append(wanted.Monitors, pm)
		}
	}
	if len(live) == 0 || len(wanted.Monitors) != len(live) {
		return "", "", errors.New("the connected displays changed; arrange them again")
	}
	var to, back []string
	for i, m := range match(wanted, live) {
		if m == nil {
			return "", "", errors.New("the connected displays changed; arrange them again")
		}
		if !position.MatchString(wanted.Monitors[i].Position) {
			return "", "", fmt.Errorf("%s: position %q is not <x>x<y>", m.Name, wanted.Monitors[i].Position)
		}
		pm := Capture("", []Monitor{*m}, nil).Monitors[0]
		back = append(back, rule(m.Name, pm))
		pm.Position = wanted.Monitors[i].Position
		to = append(to, rule(m.Name, pm))
	}
	return strings.Join(to, "\n"), strings.Join(back, "\n"), nil
}
