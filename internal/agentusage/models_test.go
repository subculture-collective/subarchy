package agentusage

import (
	"context"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/BurntSushi/toml"
)

func TestLoadModels(t *testing.T) {
	path := filepath.Join(t.TempDir(), "agent-models.toml")
	if m, err := LoadModels(path); err != nil || len(m) != 0 {
		t.Errorf("a new system has no models: %+v %v", m, err)
	}
	load := func(body string) ([]LocalModel, error) {
		write(t, path, body, now)
		return LoadModels(path)
	}
	const good = "schema = 1\n[[model]]\nname = \"desk\"\nmodel = \"m\"\n"
	if m, err := load(good + "url = \"http://desk:11434/v1/\"\nkey = true\n"); err != nil || len(m) != 1 ||
		m[0] != (LocalModel{Name: "desk", URL: "http://desk:11434/v1", Model: "m", Key: true}) {
		t.Errorf("models: %+v %v", m, err)
	}
	for _, body := range []string{
		"[[model]]\nname = \"a\"\nurl = \"http://a/v1\"\nmodel = \"m\"\n",
		good + "url = \"ftp://desk\"\n",
		good + "url = \"http://me:s3cret@desk/v1\"\n",
		good + "url = \"http://desk/v1?key=s3cret\"\n",
		good + "url = \"http://desk/v1\"\napi_key = \"s3cret\"\n",
		good + "url = \"http://desk/v1\"\nkey = \"s3cret\"\n",
		good + "url = \"http://desk/v1\"\nkey = s3cret\n",
		good + "url = \"http://desk/v1\"\n[[model]]\nname = \"desk\"\nurl = \"http://b/v1\"\nmodel = \"m\"\n",
	} {
		if _, err := load(body); err == nil || strings.Contains(err.Error(), "s3cret") {
			t.Errorf("%q: %v", body, err)
		}
	}
}

func TestOnlyLocal(t *testing.T) {
	for addrs, want := range map[string]bool{
		"127.0.0.1": true, "::1": true, "100.99.21.109": true, "fd7a:115c:a1e0::1": true, "::ffff:127.0.0.1": true,
		"10.0.0.50": false, "100.128.0.1": false, "1.1.1.1": false, "127.0.0.1 1.1.1.1": false, "": false,
	} {
		var list []netip.Addr
		for _, a := range strings.Fields(addrs) {
			list = append(list, netip.MustParseAddr(a))
		}
		if onlyLocal(list) != want {
			t.Errorf("%q: want %v", addrs, want)
		}
	}
}

func TestCheck(t *testing.T) {
	bin := t.TempDir()
	t.Setenv("PATH", bin)
	tool := filepath.Join(bin, "secret-tool")
	write(t, tool, "#!/bin/sh\n[ \"$*\" = \"lookup service subcult-agent-model model desk\" ] && echo s3cret\n", now)
	if err := os.Chmod(tool, 0o755); err != nil {
		t.Fatal(err)
	}
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch {
		case r.URL.Path == "/moved/models":
			http.Redirect(w, r, "/v1/models", http.StatusTemporaryRedirect)
		case r.URL.Path != "/v1/models":
			http.NotFound(w, r)
		case r.Header.Get("Authorization") != "Bearer s3cret":
			w.WriteHeader(http.StatusUnauthorized)
		default:
			_, _ = w.Write([]byte(`{"data":[{"id":"m"}]}`))
		}
	}))
	defer srv.Close()
	for _, c := range []struct {
		m    LocalModel
		want string
	}{
		{LocalModel{Name: "desk", URL: srv.URL + "/v1", Model: "m", Key: true}, ""},
		{LocalModel{Name: "desk", URL: srv.URL + "/v1", Model: "m"}, "refused access (HTTP 401)"},
		{LocalModel{Name: "other", URL: srv.URL + "/v1", Model: "m", Key: true}, "no key for"},
		{LocalModel{Name: "desk", URL: srv.URL + "/v1", Model: "absent", Key: true}, `has no model "absent"`},
		{LocalModel{Name: "desk", URL: srv.URL + "/moved", Model: "m", Key: true}, "HTTP 307"},
		{LocalModel{Name: "desk", URL: srv.URL, Model: "m", Key: true}, "HTTP 404"},
		{LocalModel{Name: "desk", URL: "http://127.0.0.1:1/v1", Model: "m"}, "does not answer"},
		{LocalModel{Name: "desk", URL: "http://192.0.2.1/v1", Model: "m", Key: true}, "neither this machine nor on the tailnet"},
	} {
		err := c.m.Check(context.Background())
		if c.want == "" && err != nil || c.want != "" && (err == nil || !strings.Contains(err.Error(), c.want)) {
			t.Errorf("%+v: %v, want %q", c.m, err, c.want)
		}
	}
}

// An Ollama on this machine passes a cloud model's prompts on to ollama.com.
func TestCheckRefusesCloudModels(t *testing.T) {
	tags := `{"models":[{"name":"local"},{"name":"renamed","remote_host":"https://ollama.com:443"}]}`
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/v1/models", "/other/v1/models":
			_, _ = w.Write([]byte(`{"data":[{"id":"local"},{"id":"renamed"},{"id":"big:cloud"},{"id":"big:120b-cloud"}]}`))
		case "/api/tags":
			_, _ = w.Write([]byte(tags))
		default: // not Ollama
			http.NotFound(w, r)
		}
	}))
	defer srv.Close()
	for _, c := range []struct {
		path, model string
		refused     bool
	}{
		{"/v1", "local", false},
		{"/v1", "renamed", true},
		{"/v1", "big:cloud", true},
		{"/other/v1", "big:120b-cloud", true},
		{"/other/v1", "local", false},
	} {
		err := LocalModel{Name: "desk", URL: srv.URL + c.path, Model: c.model}.Check(context.Background())
		if refused := err != nil && strings.Contains(err.Error(), "cloud model"); refused != c.refused || !refused && err != nil {
			t.Errorf("%s %s: %v", c.path, c.model, err)
		}
	}
	// An Ollama that does not say where its models run is not trusted.
	tags = "<html>"
	if err := (LocalModel{Name: "desk", URL: srv.URL + "/v1", Model: "local"}).Check(context.Background()); err == nil {
		t.Error("accepted an unreadable model list")
	}
}

func TestCodexLocal(t *testing.T) {
	m := LocalModel{Name: `the "desk"`, URL: "http://desk:11434/v1", Model: "m", Key: true}
	// Codex reads each -c value as TOML.
	var overrides []string
	args := codexLocal(m)
	for i, a := range args {
		if a == "-c" {
			overrides = append(overrides, args[i+1])
		}
	}
	var got struct {
		Provider  string `toml:"model_provider"`
		Providers map[string]struct {
			Name string `toml:"name"`
			URL  string `toml:"base_url"`
			Wire string `toml:"wire_api"`
			Auth struct {
				Command string   `toml:"command"`
				Args    []string `toml:"args"`
			} `toml:"auth"`
		} `toml:"model_providers"`
	}
	if _, err := toml.Decode(strings.Join(overrides, "\n"), &got); err != nil {
		t.Fatal(err)
	}
	p := got.Providers[got.Provider]
	if p.Name != m.Name || p.URL != m.URL || p.Wire != "responses" || p.Auth.Command != "secret-tool" || p.Auth.Args[4] != m.Name {
		t.Errorf("provider %+v", p)
	}
	m.Key = false
	if strings.Contains(strings.Join(codexLocal(m), " "), "secret-tool") {
		t.Error("a model without a key looks one up")
	}
}
