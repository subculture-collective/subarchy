package main

import (
	"context"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"testing"
	"time"
)

const testTailnet = `{"BackendState":"Running",
 "Self":{"ID":"nSelf","DNSName":"desk.tail.ts.net.","TailscaleIPs":["100.64.0.1","fd7a:115c:a1e0::1"],"UserID":1},
 "Peer":{"a":{"ID":"nLaptop","DNSName":"laptop.tail.ts.net.","TailscaleIPs":["100.64.0.2"],"UserID":1},
  "b":{"ID":"nTwin","DNSName":"twin.tail.ts.net.","TailscaleIPs":["100.64.0.3"],"UserID":1},
  "c":{"ID":"nOther","DNSName":"twin.other.ts.net.","TailscaleIPs":["100.64.0.4"],"UserID":2}},
 "User":{"1":{"LoginName":"me@example.com"},"2":{"LoginName":"them@example.com"}}}`

func shareHarness(t *testing.T, status string) *harness {
	h := newHarness(t)
	h.self = "/usr/lib/subcult/subcult-model"
	h.output = func(argv ...string) ([]byte, error) {
		if argv[0] == "systemctl" {
			return []byte(shareDesc + "laptop.tail.ts.net\n"), nil
		}
		return []byte(status), nil
	}
	return h
}

func TestShare(t *testing.T) {
	h := shareHarness(t, testTailnet)
	if h.do("yes\n", "share", "laptop") != 1 || len(h.ran) != 0 || !strings.Contains(h.errOut.String(), "model start") {
		t.Errorf("shared with no server running: %v %s", h.ran, h.errOut.String())
	}
	h.running["ollama.service"] = true
	for _, args := range [][]string{{"share", "nobody"}, {"share", "twin"}, {"share", "desk"}, {"share", ""}, {"share", "laptop", "nobody"}} {
		if h.do("yes\n", args...) != 1 || len(h.ran) != 0 {
			t.Errorf("%v ran %v", args, h.ran)
		}
	}
	for _, answer := range []string{"", "y\n", "no\n"} {
		if h.do(answer, "share", "laptop") != 1 || len(h.ran) != 0 {
			t.Errorf("answer %q ran %v", answer, h.ran)
		}
	}
	if h.do("yes\n", "share", "Laptop", "100.64.0.2", "twin.other.ts.net") != 0 {
		t.Fatal(h.errOut.String())
	}
	if end := "-- " + h.self + " share-gate 100.64.0.1:9932 " + h.servers[0].url + " nLaptop nOther"; len(h.ran) != 1 || !strings.HasSuffix(h.ran[0], end) {
		t.Errorf("ran %v, want ... %s", h.ran, end)
	}
	for _, want := range []string{"them@example.com", `url = "http://desk.tail.ts.net:9932/v1"`, `model = "qwen3.5:4b"`} {
		if !strings.Contains(h.out.String(), want) {
			t.Errorf("did not say %s:\n%s", want, h.out.String())
		}
	}
	if h.do("", "status") != 0 || !strings.Contains(h.out.String(), "port 9932, with laptop.tail.ts.net\n") {
		t.Errorf("status: %s", h.out.String())
	}
	// A new list cuts the old one off first.
	if h.do("yes\n", "share", "laptop") != 0 || len(h.ran) != 2 || h.ran[0] != "systemctl --user stop "+shareUnit {
		t.Errorf("sharing again ran %v", h.ran)
	}
	h.want("", []string{"unshare"}, "systemctl --user stop "+shareUnit)
	h.want("", []string{"unshare"})
	if h.do("yes\n", "share", "laptop") != 0 {
		t.Fatal(h.errOut.String())
	}
	h.want("", []string{"stop"}, "systemctl --user stop "+shareUnit, "sudo systemctl stop ollama.service")
	// A server stopped some other way leaves the gate; stop still ends it.
	h.running[shareUnit] = true
	h.want("", []string{"stop"}, "systemctl --user stop "+shareUnit)

	h.running["ollama.service"], h.running[shareUnit] = true, true
	h.fail = "systemctl --user stop"
	if h.do("", "unshare") != 1 || !strings.Contains(h.errOut.String(), "still shared") {
		t.Errorf("a failed unshare said %s", h.errOut.String())
	}

	h = shareHarness(t, `{"BackendState":"Stopped"}`)
	h.running["ollama.service"] = true
	if h.do("yes\n", "share", "laptop") != 1 || len(h.ran) != 0 {
		t.Errorf("shared without a tailnet: %v", h.ran)
	}
}

func TestGate(t *testing.T) {
	gone := make(chan struct{})
	var seen []string
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		seen = append(seen, r.Method+" "+r.Host+r.URL.Path)
		if r.URL.Path == "/v1/responses" {
			_, _ = io.WriteString(w, "data: first\n\n")
			w.(http.Flusher).Flush()
			<-r.Context().Done()
			close(gone)
		}
	}))
	defer backend.Close()
	target, _ := url.Parse(backend.URL)
	id, whoisErr := "nLaptop", error(nil)
	front := httptest.NewServer(gate(target, []string{"nLaptop"}, func(_ context.Context, addr string) (string, error) {
		if addr != "127.0.0.1" {
			t.Errorf("asked about %q", addr)
		}
		return id, whoisErr
	}))
	defer front.Close()
	do := func(method, path, origin string) int {
		t.Helper()
		req, _ := http.NewRequest(method, front.URL+path, nil)
		req.Header.Set("X-Forwarded-For", "100.64.0.2")
		if origin != "" {
			req.Header.Set("Origin", origin)
		}
		resp, err := http.DefaultClient.Do(req)
		if err != nil {
			t.Fatal(err)
		}
		resp.Body.Close()
		return resp.StatusCode
	}
	if got := do("GET", "/v1/models", ""); got != 200 || len(seen) != 1 || seen[0] != "GET "+target.Host+"/v1/models" {
		t.Errorf("allowed device: %d, server saw %v", got, seen)
	}
	seen = nil
	for _, path := range []string{"/api/pull", "/api/generate", "/v1/../api/pull", "/v1/models", "/"} {
		if got := do("POST", path, ""); got != 404 {
			t.Errorf("POST %s: %d", path, got)
		}
	}
	if got := do("DELETE", "/api/delete", ""); got != 404 {
		t.Errorf("delete: %d", got)
	}
	if got := do("POST", "/v1/chat/completions", "https://example.com"); got != 403 {
		t.Errorf("a web page: %d", got)
	}
	for _, other := range []string{"nOther", ""} {
		if id = other; do("GET", "/v1/models", "") != 403 {
			t.Errorf("device %q got in", other)
		}
	}
	if id, whoisErr = "nLaptop", errors.New("tailscaled is gone"); do("GET", "/v1/models", "") != 403 {
		t.Error("let a request in without knowing the device")
	}
	if len(seen) != 0 {
		t.Errorf("refused requests reached the server: %v", seen)
	}

	// Answers stream, and a client that leaves frees the server.
	whoisErr = nil
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	req, _ := http.NewRequestWithContext(ctx, "POST", front.URL+"/v1/responses", strings.NewReader("{}"))
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	defer resp.Body.Close()
	first := make([]byte, 11)
	if _, err := io.ReadFull(resp.Body, first); err != nil || string(first) != "data: first" {
		t.Errorf("stream: %q %v", first, err)
	}
	cancel()
	select {
	case <-gone:
	case <-time.After(5 * time.Second):
		t.Error("the server kept working for a client that left")
	}
	backend.Close()
	if got := do("GET", "/v1/models", ""); got != 502 {
		t.Errorf("no server: %d", got)
	}
}
