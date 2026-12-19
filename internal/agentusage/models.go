package agentusage

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/netip"
	"net/url"
	"os"
	"os/exec"
	"strconv"
	"strings"
	"time"

	"github.com/BurntSushi/toml"
)

// LocalModel is a model served on this machine or the tailnet that an agent
// can be started against, for that session only (issue #403). Nothing secret
// lives here: with key set, the endpoint's key comes from the keyring
// (`secret-tool store --label "Model <name>" service subcult-agent-model
// model <name>`).
type LocalModel struct {
	Name  string `toml:"name" json:"name"`
	URL   string `toml:"url" json:"url"` // the API base, as in http://127.0.0.1:11434/v1
	Model string `toml:"model" json:"model"`
	Key   bool   `toml:"key" json:"key"`
}

// LoadModels reads ~/.config/subcult/agent-models.toml; a missing file has
// no models.
func LoadModels(path string) ([]LocalModel, error) {
	raw, err := os.ReadFile(path)
	if errors.Is(err, os.ErrNotExist) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	var c struct {
		Schema int          `toml:"schema"`
		Models []LocalModel `toml:"model"`
	}
	// The parser's own message can quote the file, so it is not repeated.
	md, err := toml.Decode(string(raw), &c)
	if err != nil {
		var pe toml.ParseError
		if errors.As(err, &pe) {
			return nil, fmt.Errorf("%s: line %d is not valid", path, pe.Position.Line)
		}
		return nil, fmt.Errorf("%s: a field has the wrong type", path)
	}
	if un := md.Undecoded(); len(un) > 0 {
		return nil, fmt.Errorf("%s: unknown field %s (a key belongs in the keyring, not here)", path, un[0])
	}
	if c.Schema != 1 {
		return nil, fmt.Errorf("%s: schema must be 1", path)
	}
	seen := map[string]bool{}
	for i, m := range c.Models {
		u, err := url.Parse(m.URL)
		switch {
		case strings.TrimSpace(m.Name) == "" || strings.HasPrefix(m.Name, "-"):
			return nil, fmt.Errorf("%s: model %d needs a name", path, i+1)
		case seen[m.Name]:
			return nil, fmt.Errorf("%s: model %q listed twice", path, m.Name)
		case m.Model == "":
			return nil, fmt.Errorf("%s: %q names no model", path, m.Name)
		case err != nil || u.Scheme != "http" && u.Scheme != "https" || u.Hostname() == "":
			return nil, fmt.Errorf("%s: %q: url must be http or https", path, m.Name)
		case u.User != nil || u.RawQuery != "" || u.Fragment != "":
			return nil, fmt.Errorf("%s: %q: url must hold no user, password or query (a key belongs in the keyring)", path, m.Name)
		}
		c.Models[i].URL = strings.TrimRight(m.URL, "/")
		seen[m.Name] = true
	}
	return c.Models, nil
}

// Tailscale's address ranges.
var tailnet = []netip.Prefix{netip.MustParsePrefix("100.64.0.0/10"), netip.MustParsePrefix("fd7a:115c:a1e0::/48")}

// onlyLocal reports whether every address is this machine or the tailnet.
func onlyLocal(addrs []netip.Addr) bool {
	for _, a := range addrs {
		a = a.Unmap()
		if !a.IsLoopback() && !tailnet[0].Contains(a) && !tailnet[1].Contains(a) {
			return false
		}
	}
	return len(addrs) > 0
}

// Check asks the endpoint for its models, and fails when it is not on this
// machine or the tailnet, does not answer, refuses the key, lacks the model
// or runs it in Ollama's cloud. It sends no prompt, uses no proxy and
// follows no redirect.
func (m LocalModel) Check(ctx context.Context) error {
	ctx, cancel := context.WithTimeout(ctx, 10*time.Second)
	defer cancel()
	u, err := url.Parse(m.URL)
	if err != nil {
		return err
	}
	addrs, err := net.DefaultResolver.LookupNetIP(ctx, "ip", u.Hostname())
	if err != nil {
		return fmt.Errorf("cannot find %s", u.Hostname())
	}
	if !onlyLocal(addrs) {
		return fmt.Errorf("%s is neither this machine nor on the tailnet", u.Hostname())
	}
	var key string
	if m.Key {
		out, err := exec.CommandContext(ctx, "secret-tool", m.keyArgs()...).Output()
		if err != nil || len(out) == 0 {
			return fmt.Errorf("no key for %q in the keyring (secret-tool store --label 'Model %s' service subcult-agent-model model '%s')", m.Name, m.Name, m.Name)
		}
		key = strings.TrimSpace(string(out))
	}
	client := http.Client{
		Transport:     &http.Transport{DisableKeepAlives: true},
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
	}
	get := func(url string, into any) (status int, err error) {
		req, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
		if err != nil {
			return 0, err
		}
		if key != "" {
			req.Header.Set("Authorization", "Bearer "+key)
		}
		resp, err := client.Do(req)
		if err != nil {
			return 0, fmt.Errorf("%s does not answer", m.URL)
		}
		defer resp.Body.Close()
		if resp.StatusCode == http.StatusOK && json.NewDecoder(io.LimitReader(resp.Body, 4<<20)).Decode(into) != nil {
			err = fmt.Errorf("%s did not answer with a model list", url)
		}
		return resp.StatusCode, err
	}
	var list struct {
		Data []struct {
			ID string `json:"id"`
		} `json:"data"`
	}
	status, err := get(m.URL+"/models", &list)
	if err != nil {
		return err
	}
	switch status {
	case http.StatusOK:
	case http.StatusUnauthorized, http.StatusForbidden:
		return fmt.Errorf("%s refused access (HTTP %d); check the model's key, or share it with this machine on its host", m.URL, status)
	default:
		return fmt.Errorf("%s/models answered HTTP %d, not a model list", m.URL, status)
	}
	found := false
	for _, d := range list.Data {
		found = found || d.ID == m.Model
	}
	if !found {
		return fmt.Errorf("%s has no model %q", m.URL, m.Model)
	}
	// Ollama passes prompts for its cloud models on to ollama.com. Its own
	// API says which those are; other servers do not have that path.
	cloud := strings.HasSuffix(m.Model, ":cloud") || strings.HasSuffix(m.Model, "-cloud")
	var ollama struct {
		Models []struct {
			Name       string `json:"name"`
			RemoteHost string `json:"remote_host"`
		} `json:"models"`
	}
	if _, err := get(strings.TrimSuffix(m.URL, "/v1")+"/api/tags", &ollama); err != nil {
		return err
	}
	for _, o := range ollama.Models {
		cloud = cloud || o.Name == m.Model && o.RemoteHost != ""
	}
	if cloud {
		return fmt.Errorf("%q is a cloud model: %s would send your prompts on to another server", m.Model, m.URL)
	}
	return nil
}

func (m LocalModel) keyArgs() []string {
	return []string{"lookup", "service", "subcult-agent-model", "model", m.Name}
}

// codexLocal points one Codex session at a model. The overrides outrank the
// user's config.toml and leave it alone. A provider of its own keeps the
// saved OpenAI login away from the endpoint, and Codex has no fallback to
// another provider. Codex fetches the key itself, so it is in no argument or
// environment. The shared background server would run with its own settings.
func codexLocal(m LocalModel) []string {
	q := strconv.Quote
	provider := fmt.Sprintf(`{name=%s,base_url=%s,wire_api="responses"`, q(m.Name), q(m.URL))
	if m.Key {
		args := m.keyArgs()
		for i, a := range args {
			args[i] = q(a)
		}
		provider += `,auth={command="secret-tool",args=[` + strings.Join(args, ",") + `]}`
	}
	return []string{"--no-daemon", "--model", m.Model,
		"-c", `model_provider="subcult-local"`, "-c", "model_providers.subcult-local=" + provider + "}",
		"-c", `web_search="disabled"`, "-c", "analytics.enabled=false"}
}

// LaunchLocal returns the command that starts an agent against a model, for
// the agents that can be pointed at one per session.
func LaunchLocal(id string, m LocalModel) ([]string, error) {
	argv, _, err := Launch("", id, false)
	if err != nil {
		return nil, err
	}
	for _, p := range providers {
		if p.id == id && p.local != nil {
			return append(argv, p.local(m)...), nil
		}
	}
	return nil, fmt.Errorf("%s cannot be started against a local model here", id)
}

// WithoutProxy returns env with the model's host exempt from any proxy, so
// requests reach the endpoint itself.
func (m LocalModel) WithoutProxy(env []string) []string {
	u, err := url.Parse(m.URL)
	if err != nil {
		return env
	}
	hosts := u.Hostname()
	var out []string
	for _, e := range env {
		name, value, _ := strings.Cut(e, "=")
		if !strings.EqualFold(name, "no_proxy") {
			out = append(out, e)
		} else if value != "" {
			hosts += "," + value
		}
	}
	return append(out, "NO_PROXY="+hosts, "no_proxy="+hosts)
}
