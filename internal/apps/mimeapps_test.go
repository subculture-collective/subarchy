package apps

import (
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"

	"github.com/BurntSushi/toml"
)

const (
	catalogPath = "../../default/apps.toml"
	mimeappsRel = "../../default/mimeapps.list"
)

func loadSystemCatalog(t *testing.T) []App {
	t.Helper()
	f, err := os.Open(catalogPath)
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	list, err := Parse(f, catalogPath)
	if err != nil {
		t.Fatal(err)
	}
	return list
}

// default/mimeapps.list is generated from the catalogue; the package installs
// it as /etc/xdg/mimeapps.list. SUBARCHY_UPDATE=1 rewrites it.
func TestMimeappsListIsCurrent(t *testing.T) {
	want, err := Mimeapps(loadSystemCatalog(t))
	if err != nil {
		t.Fatal(err)
	}
	if os.Getenv("SUBARCHY_UPDATE") != "" {
		if err := os.WriteFile(mimeappsRel, []byte(want), 0o644); err != nil {
			t.Fatal(err)
		}
		return
	}
	got, err := os.ReadFile(mimeappsRel)
	if err != nil {
		t.Fatal(err)
	}
	if string(got) != want {
		t.Fatalf("default/mimeapps.list is out of date; run: SUBARCHY_UPDATE=1 go test ./internal/apps")
	}
}

// Every handler is a desktop file that a package of the default app installs.
func TestMimeappsHandlersAreShipped(t *testing.T) {
	var rec struct {
		Packages map[string][]string `toml:"packages"`
	}
	if _, err := toml.DecodeFile(filepath.Join("testdata", "desktop-files.toml"), &rec); err != nil {
		t.Fatal(err)
	}
	shipped := map[string]bool{} // desktop ids of mapped defaults
	for _, a := range loadSystemCatalog(t) {
		mapped := false
		for _, r := range a.DefaultFor {
			_, ok := mimeTypes[r]
			mapped = mapped || ok
		}
		if !mapped {
			continue
		}
		found := false
		for _, p := range a.Packages {
			found = found || slices.Contains(rec.Packages[p], a.Desktop)
		}
		if !found {
			t.Errorf("%s: %s is in none of its packages' recorded desktop files", a.ID, a.Desktop)
		}
		shipped[a.Desktop] = true
	}
	data, err := os.ReadFile(mimeappsRel)
	if err != nil {
		t.Fatal(err)
	}
	n := 0
	for _, line := range strings.Split(string(data), "\n") {
		if line == "" || line[0] == '#' || line[0] == '[' {
			continue
		}
		_, handler, _ := strings.Cut(line, "=")
		if !shipped[strings.TrimSuffix(handler, ";")] {
			t.Errorf("handler %s is not a shipped desktop file", handler)
		}
		n++
	}
	if n == 0 {
		t.Error("no associations in default/mimeapps.list")
	}
}
