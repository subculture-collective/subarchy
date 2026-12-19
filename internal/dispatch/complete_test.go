package dispatch

import (
	"bytes"
	"reflect"
	"strings"
	"testing"
)

func TestParseValues(t *testing.T) {
	m, err := ParseMetadata(strings.NewReader("#!/bin/bash\n" +
		"# subcult:values=probe | set\n" +
		"# subcult:values set=quiet | two words | $(id)\n" +
		"# subcult:values --size=24 | 32\n" +
		"# subcult:values --name=\n" +
		"# subcult:valuesque=no\n"))
	if err != nil {
		t.Fatal(err)
	}
	want := map[string][]string{
		"": {"probe", "set"}, "set": {"quiet", "two words", "$(id)"},
		"--size": {"24", "32"}, "--name": nil,
	}
	if !reflect.DeepEqual(m.Values, want) {
		t.Fatalf("got %#v, want %#v", m.Values, want)
	}
}

func completeFixture(t *testing.T) *Registry {
	t.Helper()
	dir := t.TempDir()
	writeCmd(t, dir, "subcult-power", "#!/bin/bash\n"+
		"# subcult:values=state | set | charging\n"+
		"# subcult:values state=--json\n"+
		"# subcult:values set=quiet | cool | two words | $(id); `id`\n"+
		"# subcult:values charging set=adaptive\n", 0o755)
	writeCmd(t, dir, "subcult-dns-set", "#!/bin/bash\n"+
		"# subcult:values=trusted\n"+
		"# subcult:values trusted=--connection | --no-check\n"+
		"# subcult:values --connection=\n", 0o755)
	writeCmd(t, dir, "subcult-app-install", "#!/bin/bash\n"+
		"# subcult:values=--dry-run\n"+
		"# subcult:values *=--dry-run\n", 0o755)
	writeCmd(t, dir, "subcult-cursor-set", "#!/bin/bash\n"+
		"# subcult:values=--role | --size\n"+
		"# subcult:values --role=\n"+
		"# subcult:values --size=24 | 32\n", 0o755)
	writeCmd(t, dir, "subcult-plain", "#!/bin/bash\n", 0o755)
	reg, err := Discover([]string{dir})
	if err != nil {
		t.Fatal(err)
	}
	return reg
}

func TestComplete(t *testing.T) {
	reg := completeFixture(t)
	first := []string{"state", "set", "charging"}
	tests := []struct {
		typed string // words after "subcult", split on spaces
		want  []string
	}{
		{"power", first},
		{"power set", []string{"quiet", "cool", "two words", "$(id); `id`"}},
		{"power state", []string{"--json"}},
		{"power state --json", nil},
		{"power charging set", []string{"adaptive"}},
		{"dns set", []string{"trusted"}},
		{"dns set trusted", []string{"--connection", "--no-check"}},
		{"dns set trusted --connection", nil},
		{"dns set trusted --connection Home", []string{"--no-check"}},
		{"dns set trusted --connection=Home", []string{"--no-check"}},
		{"app install", []string{"--dry-run"}},
		{"app install steam lutris", []string{"--dry-run"}},
		{"app install steam --dry-run", nil},
		{"cursor set", []string{"--role", "--size"}},
		{"cursor set --size", []string{"24", "32"}},
		{"cursor set --size 32", []string{"--role"}},
		{"cursor set --size = 32", []string{"--role"}}, // bash splits at =
		// Invalid input and commands without values offer nothing.
		{"power bogus", nil},
		{"power state extra", nil},
		{"dns set bogus", nil},
		{"plain", nil},
		{"nope", nil},
		{"", nil},
	}
	for _, tt := range tests {
		t.Run(tt.typed, func(t *testing.T) {
			got := reg.Complete(strings.Fields(tt.typed))
			if len(got)+len(tt.want) > 0 && !reflect.DeepEqual(got, tt.want) {
				t.Fatalf("got %q, want %q", got, tt.want)
			}
		})
	}
	// One quoted argument is one word, not two.
	if got := reg.Complete([]string{"power", "charging set"}); len(got) != 0 {
		t.Fatalf("quoted words matched a two-word key: %q", got)
	}
}

// subcult complete prints one value per line, as written, and runs nothing.
func TestRunComplete(t *testing.T) {
	var out, errb bytes.Buffer
	app := &App{Registry: completeFixture(t), Stdout: &out, Stderr: &errb, Exec: func(path string, _ []string) error {
		t.Fatalf("completion ran %s", path)
		return nil
	}}
	if code := app.Run([]string{"complete", "power", "set"}); code != 0 {
		t.Fatalf("code %d: %s", code, errb.String())
	}
	if want := "quiet\ncool\ntwo words\n$(id); `id`\n"; out.String() != want {
		t.Fatalf("got %q, want %q", out.String(), want)
	}
}
