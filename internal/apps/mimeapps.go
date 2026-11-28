package apps

import (
	"fmt"
	"sort"
	"strings"
)

// Mimeapps returns the system-wide default-apps file, /etc/xdg/mimeapps.list,
// for the catalogue's default_for roles. It carries the same associations
// `subcult app default` writes with xdg-mime, so users created after install
// start with them. A user's own ~/.config/mimeapps.list comes first in the
// XDG search order and overrides it.
//
// Roles without a MIME mapping, and roles with no default, add nothing. A
// default that has a MIME mapping but no desktop file is an error.
func Mimeapps(list []App) (string, error) {
	byRole := map[string]App{}
	for _, a := range list {
		for _, role := range a.DefaultFor {
			if _, ok := mimeTypes[role]; !ok {
				continue
			}
			if a.Desktop == "" {
				return "", fmt.Errorf("%s: default for %s but no desktop file", a.ID, role)
			}
			byRole[role] = a
		}
	}
	roles := make([]string, 0, len(byRole))
	for role := range byRole {
		roles = append(roles, role)
	}
	sort.Strings(roles)

	var b strings.Builder
	b.WriteString("# Generated from default/apps.toml (default_for) by the Mimeapps test in\n")
	b.WriteString("# internal/apps; regenerate with SUBARCHY_UPDATE=1 go test ./internal/apps.\n")
	b.WriteString("# A user's ~/.config/mimeapps.list overrides this file.\n")
	b.WriteString("[Default Applications]\n")
	for _, role := range roles {
		fmt.Fprintf(&b, "# %s: %s\n", role, byRole[role].ID)
		for _, t := range mimeTypes[role] {
			fmt.Fprintf(&b, "%s=%s;\n", t, byRole[role].Desktop)
		}
	}
	return b.String(), nil
}
