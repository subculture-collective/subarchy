package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"
	"time"

	"git.subcult.tv/subculture-collective/subarchy/internal/agentusage"
	"git.subcult.tv/subculture-collective/subarchy/internal/apps"
	"git.subcult.tv/subculture-collective/subarchy/internal/dispatch"
)

type harness struct {
	*cli
	t           *testing.T
	root        string
	out, errOut bytes.Buffer
	ran         []string
	packages    map[string]bool
	running     map[string]bool
	fail        string // a command starting with this fails
	free        uint64
}

func write(t *testing.T, path, text string) {
	t.Helper()
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, []byte(text), 0o644); err != nil {
		t.Fatal(err)
	}
}

// newHarness is a machine that meets the requirements and has no GPU. Every
// command is recorded; pacman and systemctl act on the maps.
func newHarness(t *testing.T) *harness {
	root := t.TempDir()
	h := &harness{t: t, root: root, packages: map[string]bool{}, running: map[string]bool{}, free: 100e9}
	write(t, root+"/proc/cpuinfo", "processor\t: 0\nflags\t\t: fpu avx avx2 fma\n")
	write(t, root+"/proc/meminfo", "MemTotal:       32000000 kB\nMemAvailable:   20000000 kB\n")
	api := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/v1/models" {
			w.WriteHeader(http.StatusNotFound)
		}
	}))
	t.Cleanup(api.Close)
	config, data := root+"/config", root+"/data"
	h.cli = &cli{
		stdout: &h.out, stderr: &h.errOut,
		run:     h.record,
		quiet:   h.record,
		sleep:   func(time.Duration) {},
		machine: machine{root: root, free: func(string) (uint64, error) { return h.free, nil }},
		paths: apps.Paths{System: "../../default/apps.toml", User: config + "/subcult/apps.toml",
			Defaults: config + "/subcult/defaults.toml"},
		models:   config + "/subcult/agent-models.toml",
		defaults: "../../default/model",
		servers:  servers(config, data),
	}
	for i := range h.servers {
		h.servers[i].url = api.URL + "/v1"
	}
	h.servers[0].modelDir = root + "/var/lib/ollama"
	return h
}

func (h *harness) record(argv ...string) error {
	line := strings.Join(argv, " ")
	words := slices.DeleteFunc(slices.Clone(argv), func(s string) bool { return s == "sudo" || s == "--user" })
	if h.fail != "" && strings.HasPrefix(line, h.fail) {
		h.ran = append(h.ran, line)
		return errors.New("exit status 1")
	}
	if words[0] == "systemd-run" {
		h.running[shareUnit] = true
	}
	switch words[0] + " " + words[1] {
	case "pacman -Q":
		for _, p := range words[2:] {
			if !h.packages[p] {
				return errors.New("missing")
			}
		}
		return nil
	case "systemctl is-active":
		if !h.running[words[len(words)-1]] {
			return errors.New("inactive")
		}
		return nil
	case "systemctl start", "systemctl restart":
		h.running[words[2]] = true
	case "systemctl stop":
		delete(h.running, words[2])
	case "pacman -S", "pacman -Rns":
		for _, p := range words[2:] {
			if !strings.HasPrefix(p, "--") {
				h.packages[p] = words[1] == "-S"
			}
		}
	}
	h.ran = append(h.ran, line)
	return nil
}

func (h *harness) do(stdin string, args ...string) int {
	h.out.Reset()
	h.errOut.Reset()
	h.ran = nil
	h.stdin = bufio.NewReader(strings.NewReader(stdin))
	return h.main(args)
}

// want runs a command that must exit 0 and checks the commands it ran.
func (h *harness) want(stdin string, args []string, ran ...string) {
	h.t.Helper()
	if code := h.do(stdin, args...); code != 0 {
		h.t.Fatalf("%v: exit %d: %s", args, code, h.errOut.String())
	}
	if !slices.Equal(h.ran, ran) {
		h.t.Errorf("%v ran:\n  %s\nwant:\n  %s", args, strings.Join(h.ran, "\n  "), strings.Join(ran, "\n  "))
	}
}

func TestMetadata(t *testing.T) {
	h := newHarness(t)
	h.do("", dispatch.MetadataFlag)
	var got []dispatch.Described
	if err := json.Unmarshal(h.out.Bytes(), &got); err != nil || len(got) != len(routes) {
		t.Fatalf("%d routes, %v", len(got), err)
	}
}

// The servers here and the catalogue's model-server entries must agree, and
// every one must have its settings file.
func TestCatalogue(t *testing.T) {
	h := newHarness(t)
	cat, err := apps.Load(h.paths)
	if err != nil {
		t.Fatal(err)
	}
	var offered []string
	for _, a := range cat.ForRole(role) {
		offered = append(offered, a.ID)
		s, ok := h.server(a.ID)
		if !ok || !slices.Equal(a.Packages, s.packages) || !slices.Equal(a.Setup, []string{"subcult-model"}) || a.Preinstalled {
			t.Errorf("catalogue entry %+v does not match %+v", a, s)
		}
		if _, err := os.Stat(filepath.Join(h.defaults, a.ID+".conf")); err != nil {
			t.Error(err)
		}
	}
	if !slices.Equal(offered, ids) {
		t.Errorf("offered %v, want %v", offered, ids)
	}
	// The drop-in and the code name the same address, model and file.
	raw, _ := os.ReadFile(h.defaults + "/llama-cpp.conf")
	for _, want := range []string{"LLAMA_ARG_HOST=127.0.0.1\n", "LLAMA_ARG_PORT=9931\n", "LLAMA_ARG_ALIAS=qwen3.5-4b\n", "subcult/models/" + ggufFile + "\n", "LLAMA_ARG_CORS_ORIGINS=localhost\n"} {
		if !strings.Contains(string(raw), want) {
			t.Errorf("llama-cpp.conf lacks %q", want)
		}
	}
}

func TestOllama(t *testing.T) {
	h := newHarness(t)
	dropin := "/etc/systemd/system/ollama.service.d/50-subarchy.conf"
	h.want("yes\n", []string{"install", "ollama"},
		"sudo pacman -S --needed --noconfirm ollama",
		"sudo install -Dm644 ../../default/model/ollama.conf "+dropin,
		"sudo systemctl daemon-reload",
		"sudo systemctl restart ollama.service",
		"env OLLAMA_HOST=127.0.0.1:11434 ollama pull qwen3.5:4b",
		"sudo systemctl stop ollama.service")
	for _, want := range []string{"3.3 GB", "Apache-2.0", "CPU only", "8 GB", "this machine only"} {
		if !strings.Contains(h.out.String(), want) {
			t.Errorf("consent text lacks %q:\n%s", want, h.out.String())
		}
	}
	models, err := agentusage.LoadModels(h.models)
	if err != nil || len(models) != 1 || models[0].Model != "qwen3.5:4b" {
		t.Errorf("agent models = %+v, %v", models, err)
	}

	h.want("", []string{"start"}, "sudo systemctl start ollama.service")
	h.want("", []string{"status"})
	if !strings.Contains(h.out.String(), "Ollama: running at") {
		t.Errorf("status: %s", h.out.String())
	}

	write(t, h.root+"/var/lib/ollama/blobs/sha256-1", "weights")
	write(t, h.root+"/var/lib/ollama/manifests/registry.ollama.ai/library/qwen3.5/4b", "{}")
	write(t, h.root+dropin, "")
	h.want("", []string{"remove", "ollama"},
		"sudo systemctl stop ollama.service",
		"sudo pacman -Rns ollama",
		"sudo rm -f "+dropin,
		"sudo systemctl daemon-reload")
	if !strings.Contains(h.out.String(), "Its models stay") {
		t.Errorf("remove said nothing about the models: %s", h.out.String())
	}
	if models, err := agentusage.LoadModels(h.models); err != nil || len(models) != 0 {
		t.Errorf("agent models after removal = %+v, %v", models, err)
	}

	// With the program gone, deleting the models takes its whole folder.
	if h.do("no\n", "delete", "ollama") != 1 || len(h.ran) != 0 {
		t.Errorf("delete without a yes ran %v", h.ran)
	}
	h.want("yes\n", []string{"delete", "ollama"}, "sudo rm -rf -- "+h.root+"/var/lib/ollama")
	if !strings.Contains(h.out.String(), "Models: qwen3.5:4b") {
		t.Errorf("delete did not name the model: %s", h.out.String())
	}
}

func TestDeleteKeepsInstalledOllama(t *testing.T) {
	h := newHarness(t)
	h.packages["ollama"], h.running["ollama.service"] = true, true
	dir := h.root + "/var/lib/ollama"
	write(t, dir+"/blobs/sha256-1", "weights")
	write(t, dir+"/manifests/hf.co/someone/other/q4", "{}")
	h.want("yes\n", []string{"delete", "ollama"},
		"sudo systemctl stop ollama.service", "sudo rm -rf -- "+dir+"/blobs "+dir+"/manifests "+dir+"/manifests-v2")
	if !strings.Contains(h.out.String(), "hf.co/someone/other:q4") {
		t.Errorf("delete did not name the user's model: %s", h.out.String())
	}
}

// llama.cpp is picked from the menu, becomes the default, resumes nothing it
// cannot verify and never needs sudo to start.
func TestLlamaCpp(t *testing.T) {
	h := newHarness(t)
	s, _ := h.server("llama-cpp")
	file := filepath.Join(s.modelDir, ggufFile)
	curl := "curl -fL --create-dirs -C - -o " + file + ".part " + ggufURL

	write(t, file+".part", "damaged")
	if h.do("2\nyes\n", "install") != 1 || !strings.Contains(h.errOut.String(), "damaged") {
		t.Fatalf("a damaged model was accepted: %s", h.errOut.String())
	}
	if _, err := os.Stat(file + ".part"); err == nil {
		t.Error("the damaged download was kept")
	}
	if models, _ := agentusage.LoadModels(h.models); len(models) != 0 {
		t.Errorf("a failed install registered %+v", models)
	}

	write(t, file, "model")
	h.want("2\nyes\n", []string{"install"},
		"sudo pacman -S --needed --noconfirm llama-cpp",
		"install -Dm644 ../../default/model/llama-cpp.conf "+s.dropin,
		"systemctl --user daemon-reload")
	if slices.Contains(h.ran, curl) {
		t.Error("downloaded a model that was there")
	}
	h.running["ollama.service"] = true
	h.want("", []string{"start"}, "sudo systemctl stop ollama.service", "systemctl --user start llama-server.service")
	h.want("", []string{"stop"}, "systemctl --user stop llama-server.service")
	h.want("yes\n", []string{"delete", "llama-cpp"}, "rm -rf -- "+file)

	// Removing the default hands the role to the other installed server.
	h.packages["ollama"] = true
	h.want("", []string{"remove", "llama-cpp"}, "sudo pacman -Rns llama-cpp")
	if def, err := h.chosen(); err != nil || def.id != "ollama" {
		t.Errorf("default = %s, %v", def.id, err)
	}
}

func TestCancelAndFailure(t *testing.T) {
	for _, stdin := range []string{"", "\n", "3\n", "1\n", "1\nno\n", "1\ny\n"} {
		h := newHarness(t)
		if code := h.do(stdin, "install"); code != 1 || len(h.ran) != 0 {
			t.Errorf("answers %q: exit %d, ran %v", stdin, code, h.ran)
		}
	}
	h := newHarness(t)
	h.fail = "env OLLAMA_HOST"
	if h.do("yes\n", "install", "ollama") != 1 || h.running["ollama.service"] {
		t.Errorf("a failed download left Ollama running: %v", h.ran)
	}
	if _, err := os.Stat(h.models); err == nil {
		t.Error("a failed download registered the model")
	}
	h = newHarness(t)
	if h.do("", "start") != 1 || len(h.ran) != 0 || !strings.Contains(h.errOut.String(), "not installed") {
		t.Errorf("start without a server: %v, %s", h.ran, h.errOut.String())
	}
}

func TestRequirements(t *testing.T) {
	for name, tt := range map[string]struct {
		set  func(*harness)
		want string
	}{
		"old CPU": {func(h *harness) { write(t, h.root+"/proc/cpuinfo", "flags : fpu avx\n") }, "AVX2"},
		"memory":  {func(h *harness) { write(t, h.root+"/proc/meminfo", "MemTotal: 8000000 kB\n") }, "16 GB"},
		"disk":    {func(h *harness) { h.free = 4e9 }, "5.0 GB free"},
	} {
		h := newHarness(t)
		tt.set(h)
		if h.do("yes\n", "install", "ollama") != 1 || len(h.ran) != 0 || !strings.Contains(h.errOut.String(), tt.want) {
			t.Errorf("%s: ran %v, said %s", name, h.ran, h.errOut.String())
		}
	}
}

func TestGPU(t *testing.T) {
	for name, tt := range map[string]struct {
		vendor, class, driver, vram string
		ollama, llama               bool // gets its Vulkan package
	}{
		"NVIDIA":         {"0x10de", "0x030200", "nvidia", "", true, true},
		"nouveau":        {"0x10de", "0x030000", "nouveau", "", false, false},
		"NVIDIA audio":   {"0x10de", "0x040300", "nvidia", "", false, false},
		"AMD card":       {"0x1002", "0x030000", "amdgpu", "8589934592", true, true},
		"AMD integrated": {"0x1002", "0x030000", "amdgpu", "536870912", false, true},
		"Intel":          {"0x8086", "0x030000", "i915", "", false, true},
	} {
		h := newHarness(t)
		dir := h.root + "/sys/bus/pci/devices/0000:01:00.0"
		write(t, dir+"/vendor", tt.vendor+"\n")
		write(t, dir+"/class", tt.class+"\n")
		write(t, dir+"/mem_info_vram_total", tt.vram+"\n")
		if err := os.Symlink("../../../bus/pci/drivers/"+tt.driver, dir+"/driver"); err != nil {
			t.Fatal(err)
		}
		h.do("yes\n", "install", "ollama")
		if got := strings.Contains(h.ran[0], "ollama-vulkan"); got != tt.ollama {
			t.Errorf("%s: installed %s", name, h.ran[0])
		}
		h.do("yes\n", "install", "llama-cpp")
		if got := strings.Contains(h.ran[0], "ggml-vulkan"); got != tt.llama {
			t.Errorf("%s: installed %s", name, h.ran[0])
		}
	}
}

// An entry the user wrote for the same server is left alone.
func TestRegisterKeepsUserEntry(t *testing.T) {
	h := newHarness(t)
	mine := "schema = 1\n\n[[model]]\nname = \"mine\"\nurl = \"" + h.servers[0].url + "\"\nmodel = \"x\""
	write(t, h.models, mine)
	if err := h.register(h.servers[0]); err != nil {
		t.Fatal(err)
	}
	if raw, _ := os.ReadFile(h.models); string(raw) != mine {
		t.Errorf("changed the user's file:\n%s", raw)
	}
}
