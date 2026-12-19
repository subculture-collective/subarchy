package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"net/http"
	"net/http/httputil"
	"net/netip"
	"net/url"
	"os"
	"os/exec"
	"slices"
	"strings"
	"time"
)

// Sharing (issue #404) is a gate on this machine's tailnet address in front
// of the model server, which stays on loopback. The gate asks tailscaled
// which device each request comes from and lets through only the devices
// named when it was started. It is a transient user unit: nothing is saved,
// so stopping it, logging out or restarting ends the sharing.
const (
	shareUnit = "subcult-model-share.service"
	sharePort = "9932"
	gateWord  = "share-gate" // what the unit runs; not a user command
	shareDesc = "Model shared with "
)

type node struct {
	ID           string
	DNSName      string
	TailscaleIPs []string
	UserID       int64
}

func (n node) name() string { return strings.TrimSuffix(n.DNSName, ".") }

func (n node) matches(arg string) bool {
	short, _, _ := strings.Cut(n.name(), ".")
	arg = strings.ToLower(strings.TrimSuffix(arg, "."))
	return arg != "" && (arg == short || arg == n.name() || slices.Contains(n.TailscaleIPs, arg))
}

type tailnetStatus struct {
	BackendState string
	Self         node
	Peer         map[string]node
	User         map[string]struct{ LoginName string }
}

func (c *cli) tailnet() (tailnetStatus, error) {
	var st tailnetStatus
	out, err := c.output("tailscale", "status", "--json")
	if err != nil || json.Unmarshal(out, &st) != nil || st.BackendState != "Running" || len(st.Self.TailscaleIPs) == 0 {
		return st, errors.New("this machine is not connected to a tailnet; see `tailscale status`")
	}
	return st, nil
}

func (c *cli) share(args []string) error {
	st, err := c.tailnet()
	if err != nil {
		return err
	}
	var ids, names, lines []string
	for _, arg := range args {
		var found []node
		for _, p := range st.Peer {
			if p.matches(arg) {
				found = append(found, p)
			}
		}
		switch {
		case len(found) == 0:
			return fmt.Errorf("no other device %q on the tailnet; see `tailscale status`", arg)
		case len(found) > 1:
			return fmt.Errorf("%q matches more than one device; use its full name or address", arg)
		case slices.Contains(ids, found[0].ID):
			continue
		}
		p := found[0]
		owner := st.User[fmt.Sprint(p.UserID)].LoginName
		if owner == "" {
			owner = "unknown"
		}
		ids, names = append(ids, p.ID), append(names, p.name())
		lines = append(lines, fmt.Sprintf("  %s (owner: %s)", p.name(), owner))
	}
	i := slices.IndexFunc(c.servers, c.active)
	if i < 0 {
		return errors.New("no model server is running; run `subcult model start` first")
	}
	s := c.servers[i]
	host := st.Self.name()
	if host == "" {
		host = st.Self.TailscaleIPs[0]
	}
	fmt.Fprintf(c.stdout, `Share %s on the tailnet, at http://%s:%s, with only:
%s
Anyone using those devices can send it prompts, which take this machine's
memory, GPU and power. Other devices are refused, and it is never public.
It ends with `+"`subcult model unshare`"+` or `+"`subcult model stop`"+`, or when you log out.
`, s.name, host, sharePort, strings.Join(lines, "\n"))
	if c.ask("Type yes to share: ") != "yes" {
		return errCancelled
	}
	// A new list replaces the old one, and cuts off whoever is not on it.
	if _, err := c.endShare(); err != nil {
		return err
	}
	// ProtectHome=yes would hide systemd's own notify socket in /run/user.
	argv := []string{"systemd-run", "--user", "--quiet", "--collect", "--unit=" + shareUnit,
		"--description=" + shareDesc + strings.Join(names, ", "),
		"-p", "Type=notify", "-p", "TimeoutStopSec=5", "-p", "NoNewPrivileges=yes", "-p", "ProtectSystem=strict",
		"-p", "ProtectHome=read-only", "-p", "InaccessiblePaths=/home", "-p", "PrivateTmp=yes",
		"-p", "RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK",
		"--", c.self, gateWord, net.JoinHostPort(st.Self.TailscaleIPs[0], sharePort), s.url}
	if err := c.run(append(argv, ids...)...); err != nil {
		return fmt.Errorf("sharing did not start; see `journalctl --user -u %s`", shareUnit)
	}
	fmt.Fprintf(c.stdout, `
Shared. On each of those devices, add this to ~/.config/subcult/agent-models.toml
(with "schema = 1" as its first line):

[[model]]
name = "%s"
url = "http://%s:%s/v1"
model = "%s"
`, strings.Split(host, ".")[0], host, sharePort, s.model)
	return nil
}

func (c *cli) shared() bool {
	return c.quiet("systemctl", "--user", "is-active", "--quiet", shareUnit) == nil
}

// endShare reports whether there was sharing to end.
func (c *cli) endShare() (bool, error) {
	if !c.shared() {
		return false, nil
	}
	if err := c.run("systemctl", "--user", "stop", shareUnit); err != nil {
		return true, fmt.Errorf("the model is still shared: %w", err)
	}
	return true, nil
}

func (c *cli) unshare() error {
	ended, err := c.endShare()
	if err != nil {
		return err
	}
	if ended {
		fmt.Fprintln(c.stdout, "No longer shared; the model answers this machine only.")
	} else {
		fmt.Fprintln(c.stdout, "The model is not shared.")
	}
	return nil
}

// halt stops a server, and the sharing with it.
func (c *cli) halt(s server) error {
	if _, err := c.endShare(); err != nil {
		return err
	}
	return c.run(s.systemctl("stop", s.unit)...)
}

// gatePaths is what another device may ask for. Ollama's own API can also
// download and delete models, so only its model list is here; agents read it
// to tell cloud models apart.
var gatePaths = map[string]bool{
	"GET /v1/models": true, "GET /api/tags": true,
	"POST /v1/responses": true, "POST /v1/chat/completions": true,
}

// gate passes requests from the allowed devices on to the server. whois
// returns the stable ID of the device behind a tailnet address.
func gate(target *url.URL, allowed []string, whois func(context.Context, string) (string, error)) http.Handler {
	proxy := &httputil.ReverseProxy{
		Rewrite:       func(r *httputil.ProxyRequest) { r.SetURL(target) }, // also sets Host to loopback's
		Transport:     &http.Transport{Proxy: nil},
		FlushInterval: -1,
		ErrorHandler: func(w http.ResponseWriter, _ *http.Request, _ error) {
			http.Error(w, "the model server is not running", http.StatusBadGateway)
		},
	}
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		// Asked for every request, so a device taken off the tailnet is out.
		addr, err := netip.ParseAddrPort(r.RemoteAddr)
		if err == nil {
			var id string
			ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
			id, err = whois(ctx, addr.Addr().Unmap().String())
			cancel()
			if err == nil && (id == "" || !slices.Contains(allowed, id)) {
				err = errors.New("not allowed")
			}
		}
		switch {
		case err != nil:
			http.Error(w, "this model is not shared with this device", http.StatusForbidden)
		case r.Header.Get("Origin") != "": // a web page open on an allowed device
			http.Error(w, "web pages cannot use this model", http.StatusForbidden)
		case !gatePaths[r.Method+" "+r.URL.Path]:
			http.NotFound(w, r)
		default:
			proxy.ServeHTTP(w, r)
		}
	})
}

func whois(ctx context.Context, addr string) (string, error) {
	out, err := exec.CommandContext(ctx, "tailscale", "whois", "--json", addr).Output()
	if err != nil {
		return "", err
	}
	var w struct{ Node struct{ StableID string } }
	err = json.Unmarshal(out, &w)
	return w.Node.StableID, err
}

// runGate is the unit's main process: <listen address> <server URL> <id>...
func runGate(args []string) error {
	if len(args) < 3 {
		return errors.New("nothing to share")
	}
	target, err := url.Parse(strings.TrimSuffix(args[1], "/v1"))
	if err != nil {
		return err
	}
	l, err := net.Listen("tcp", args[0])
	if err != nil {
		return err
	}
	if socket := os.Getenv("NOTIFY_SOCKET"); socket != "" {
		// Go turns a leading @ into the abstract namespace itself.
		conn, err := net.Dial("unixgram", socket)
		if err != nil {
			return err
		}
		_, err = conn.Write([]byte("READY=1"))
		conn.Close()
		if err != nil {
			return err
		}
	}
	srv := http.Server{Handler: gate(target, args[2:], whois), ReadHeaderTimeout: 10 * time.Second}
	return srv.Serve(l)
}
