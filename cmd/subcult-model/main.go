// Command subcult-model serves `subcult model ...` (ADR 0072): it installs,
// starts, stops and removes an optional server that runs a language model on
// this machine. Nothing is installed or started unless the user asks, the
// servers listen on loopback only, and removing one keeps its models.
package main

import (
	"bufio"
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"net/http"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"slices"
	"strconv"
	"strings"
	"time"

	"git.subcult.tv/subculture-collective/subarchy/internal/agentusage"
	"git.subcult.tv/subculture-collective/subarchy/internal/apps"
	"git.subcult.tv/subculture-collective/subarchy/internal/atomicfile"
	"git.subcult.tv/subculture-collective/subarchy/internal/dispatch"
)

var ids = []string{"ollama", "llama-cpp"}

var routes = []dispatch.Described{
	{Words: []string{"model", "install"}, Metadata: dispatch.Metadata{
		Values:  map[string][]string{"": ids},
		Summary: "Install a server that runs a language model on this machine; asks before the 3 GB download",
		Args:    "[ollama | llama-cpp]", RequiresSudo: true,
		Examples: []string{"subcult model install", "subcult model install llama-cpp"}}},
	{Words: []string{"model", "start"}, Metadata: dispatch.Metadata{
		Summary: "Start the default model server until you stop it or shut down", RequiresSudo: true,
		Examples: []string{"subcult model start"}}},
	{Words: []string{"model", "stop"}, Metadata: dispatch.Metadata{
		Summary: "Stop the model server and free its memory", RequiresSudo: true,
		Examples: []string{"subcult model stop"}}},
	{Words: []string{"model", "status"}, Metadata: dispatch.Metadata{
		Summary:  "Show the installed model servers, whether they run and how much their models take",
		Examples: []string{"subcult model status"}}},
	{Words: []string{"model", "share"}, Metadata: dispatch.Metadata{
		Summary:  "Let named devices on your tailnet use the running model, until you stop it or log out",
		Args:     "<device>...",
		Examples: []string{"subcult model share laptop"}}},
	{Words: []string{"model", "unshare"}, Metadata: dispatch.Metadata{
		Summary:  "Stop sharing the model; it answers this machine only again",
		Examples: []string{"subcult model unshare"}}},
	{Words: []string{"model", "remove"}, Metadata: dispatch.Metadata{
		Values:  map[string][]string{"": ids},
		Summary: "Remove a model server and Subarchy's settings for it; its models stay",
		Args:    "<ollama | llama-cpp>", RequiresSudo: true, Dangerous: true,
		Examples: []string{"subcult model remove ollama"}}},
	{Words: []string{"model", "delete"}, Metadata: dispatch.Metadata{
		Values:  map[string][]string{"": ids},
		Summary: "Delete a model server's downloaded models, after showing them",
		Args:    "<ollama | llama-cpp>", RequiresSudo: true, Dangerous: true,
		Examples: []string{"subcult model delete ollama"}}},
}

type cli struct {
	stdin          *bufio.Reader
	stdout, stderr io.Writer
	run            func(argv ...string) error // attached to the terminal
	quiet          func(argv ...string) error // only the exit code matters
	output         func(argv ...string) ([]byte, error)
	self           string // this program, for the sharing unit
	sleep          func(time.Duration)
	machine        machine
	paths          apps.Paths
	models         string // agent-models.toml
	defaults       string // the folder with the drop-ins
	servers        []server
}

func main() {
	if len(os.Args) > 1 && os.Args[1] == gateWord {
		fmt.Fprintf(os.Stderr, "subcult model: %v\n", runGate(os.Args[2:]))
		os.Exit(1)
	}
	paths, err := apps.DefaultPaths()
	if err != nil {
		fmt.Fprintf(os.Stderr, "subcult model: %v\n", err)
		os.Exit(1)
	}
	self, err := os.Executable()
	if err != nil {
		fmt.Fprintf(os.Stderr, "subcult model: %v\n", err)
		os.Exit(1)
	}
	config := filepath.Dir(filepath.Dir(paths.Defaults))
	c := &cli{
		stdin: bufio.NewReader(os.Stdin), stdout: os.Stdout, stderr: os.Stderr,
		run: func(argv ...string) error {
			// Ctrl+C ends the download or pacman, not this process, which
			// still has to stop the server it started.
			held := make(chan os.Signal, 1)
			signal.Notify(held, os.Interrupt)
			defer signal.Stop(held)
			cmd := exec.Command(argv[0], argv[1:]...)
			cmd.Stdin, cmd.Stdout, cmd.Stderr = os.Stdin, os.Stdout, os.Stderr
			return cmd.Run()
		},
		quiet:    func(argv ...string) error { return exec.Command(argv[0], argv[1:]...).Run() },
		output:   func(argv ...string) ([]byte, error) { return exec.Command(argv[0], argv[1:]...).Output() },
		self:     self,
		sleep:    time.Sleep,
		machine:  machine{free: diskFree},
		paths:    paths,
		models:   filepath.Join(config, "subcult", "agent-models.toml"),
		defaults: filepath.Join(filepath.Dir(paths.System), "model"),
		servers:  servers(config, filepath.Dir(paths.Applications)),
	}
	os.Exit(c.main(os.Args[1:]))
}

func (c *cli) main(args []string) int {
	if len(args) == 1 && args[0] == dispatch.MetadataFlag {
		if json.NewEncoder(c.stdout).Encode(routes) != nil {
			return 1
		}
		return 0
	}
	var err error
	switch {
	case len(args) == 1 && args[0] == "install":
		var s server
		if s, err = c.choose(); err == nil {
			err = c.install(s)
		}
	case len(args) == 1 && args[0] == "start":
		err = c.start()
	case len(args) == 1 && args[0] == "stop":
		err = c.stop()
	case len(args) == 1 && args[0] == "status":
		c.status()
	case len(args) >= 2 && args[0] == "share":
		err = c.share(args[1:])
	case len(args) == 1 && args[0] == "unshare":
		err = c.unshare()
	case len(args) == 2 && slices.Contains([]string{"install", "remove", "delete"}, args[0]):
		s, ok := c.server(args[1])
		if !ok {
			fmt.Fprintf(c.stderr, "subcult model: no model server %q; there are %s\n", args[1], strings.Join(ids, " and "))
			return 2
		}
		err = map[string]func(server) error{"install": c.install, "remove": c.remove, "delete": c.delete}[args[0]](s)
	default:
		fmt.Fprintln(c.stderr, "Usage: subcult model install [<server>] | start | stop | status | share <device>... | unshare | remove <server> | delete <server>")
		fmt.Fprintf(c.stderr, "Servers: %s\n", strings.Join(ids, ", "))
		return 2
	}
	if err != nil {
		fmt.Fprintf(c.stderr, "subcult model: %v\n", err)
		return 1
	}
	return 0
}

func (c *cli) server(id string) (server, bool) {
	i := slices.IndexFunc(c.servers, func(s server) bool { return s.id == id })
	if i < 0 {
		return server{}, false
	}
	return c.servers[i], true
}

func (c *cli) installed(s server) bool {
	return c.quiet(append([]string{"pacman", "-Q"}, s.packages...)...) == nil
}

func (c *cli) active(s server) bool {
	return c.quiet(s.systemctl("is-active", "--quiet", s.unit)...) == nil
}

// chosen returns the default for the role: the user's, else the catalogue's.
func (c *cli) chosen() (server, error) {
	cat, err := apps.Load(c.paths)
	if err != nil {
		return server{}, err
	}
	a, ok := cat.Default(role)
	if !ok {
		return server{}, fmt.Errorf("no default %s; set one with `subcult app default %s <id>`", role, role)
	}
	s, ok := c.server(a.ID)
	if !ok {
		return server{}, fmt.Errorf("%s is the default %s, but this command cannot run it", a.ID, role)
	}
	return s, nil
}

func (c *cli) ask(question string) string {
	fmt.Fprint(c.stdout, question)
	line, err := c.stdin.ReadString('\n')
	if err != nil { // no terminal, or closed: never a yes
		fmt.Fprintln(c.stdout)
		return ""
	}
	return strings.TrimSpace(line)
}

var errCancelled = errors.New("cancelled; nothing changed")

func (c *cli) choose() (server, error) {
	def, err := c.chosen()
	if err != nil {
		return server{}, err
	}
	fmt.Fprintln(c.stdout, "Which server should run the model?")
	for i, s := range c.servers {
		mark := ""
		if s.id == def.id {
			mark = " (default)"
		}
		fmt.Fprintf(c.stdout, "  %d  %s%s: %s\n", i+1, s.name, mark, s.about)
	}
	answer := c.ask("Number, or Enter to cancel: ")
	if n, err := strconv.Atoi(answer); err == nil && n >= 1 && n <= len(c.servers) {
		return c.servers[n-1], nil
	}
	return server{}, errCancelled
}

func (c *cli) install(s server) error {
	if problems := c.machine.problems(s.modelDir); len(problems) > 0 {
		return fmt.Errorf("this machine cannot run the model well:\n  - %s\nAgents can use one on another tailnet machine instead; see ~/.config/subcult/agent-models.toml", strings.Join(problems, "\n  - "))
	}
	packages := slices.Clone(s.packages)
	where := "the CPU only: expect a minute or more before an agent's first answer"
	switch card, integrated := c.machine.gpu(); {
	case card != "":
		packages = append(packages, s.vulkan)
		where = "the " + card + " graphics card as far as its memory goes, then the CPU"
	case integrated && s.igpu:
		packages = append(packages, s.vulkan)
		where = "the integrated GPU: expect half a minute or more before an agent's first answer"
	}
	fmt.Fprintf(c.stdout, `Server     %s: %s
Packages   %s, %s
Model      Qwen3.5 4B (Apache-2.0), a download of about 3.3 GB into %s
Runs on    %s
Limits     8 GB of memory, answers this machine only (%s)

It stays off until you start it. A model on a faster tailnet machine answers
sooner; agents can use one without any of this.
`, s.name, s.about, strings.Join(packages, " "), s.download, s.modelDir, where, s.url)
	if c.ask("Type yes to install and download: ") != "yes" {
		return errCancelled
	}

	if err := c.run(append([]string{"sudo", "pacman", "-S", "--needed", "--noconfirm"}, packages...)...); err != nil {
		return fmt.Errorf("installing the packages: %w", err)
	}
	if err := c.run(s.sudo("install", "-Dm644", filepath.Join(c.defaults, s.id+".conf"), s.dropin)...); err != nil {
		return fmt.Errorf("installing Subarchy's limits: %w", err)
	}
	if err := c.run(s.systemctl("daemon-reload")...); err != nil {
		return err
	}
	if err := c.fetch(s); err != nil {
		return fmt.Errorf("%w\n%s is installed without its model. Run `subcult model install %s` again to resume, or `subcult model remove %s`", err, s.name, s.id, s.id)
	}
	if err := c.register(s); err != nil {
		return err
	}
	if err := apps.SaveDefault(c.paths.Defaults, role, s.id); err != nil {
		return err
	}
	fmt.Fprintf(c.stdout, "\n%s is ready and is the default model server. Start it with `subcult model start`.\n", s.name)
	return nil
}

// fetch downloads the model. Ollama does that through its own server, which
// is stopped again afterwards.
func (c *cli) fetch(s server) (err error) {
	if s.id == "ollama" {
		// A restart, so a server that was already running gets the limits
		// before it is asked for anything.
		if err := c.run(s.systemctl("restart", s.unit)...); err != nil {
			return fmt.Errorf("starting Ollama: %w", err)
		}
		defer func() { err = errors.Join(err, c.run(s.systemctl("stop", s.unit)...)) }()
		if err := c.wait(s.url + "/models"); err != nil {
			return err
		}
		if err := c.run("env", "OLLAMA_HOST=127.0.0.1:11434", "ollama", "pull", s.model); err != nil {
			return fmt.Errorf("downloading the model: %w", err)
		}
		return nil
	}
	file := filepath.Join(s.modelDir, ggufFile)
	if _, err := os.Stat(file); err == nil {
		return nil
	}
	part := file + ".part"
	if sum(part) != ggufSum {
		if err := c.run("curl", "-fL", "--create-dirs", "-C", "-", "-o", part, ggufURL); err != nil {
			return fmt.Errorf("downloading the model: %w", err)
		}
		if sum(part) != ggufSum {
			return errors.Join(errors.New("the downloaded model is damaged and was deleted"), os.Remove(part))
		}
	}
	return os.Rename(part, file)
}

// sum returns a file's SHA-256, or "" when it cannot be read.
func sum(path string) string {
	f, err := os.Open(path)
	if err != nil {
		return ""
	}
	defer f.Close()
	h := sha256.New()
	if _, err := io.Copy(h, f); err != nil {
		return ""
	}
	return hex.EncodeToString(h.Sum(nil))
}

// register adds the model to agent-models.toml unless an entry already uses
// this server.
func (c *cli) register(s server) error {
	models, err := agentusage.LoadModels(c.models)
	if err != nil {
		return err
	}
	if slices.ContainsFunc(models, func(m agentusage.LocalModel) bool { return m.URL == s.url }) {
		return nil
	}
	raw, err := os.ReadFile(c.models)
	if errors.Is(err, fs.ErrNotExist) {
		raw, err = []byte("# Models for agents, on this machine or the tailnet.\nschema = 1\n"), nil
	}
	if err != nil {
		return err
	}
	if !bytes.HasSuffix(raw, []byte("\n")) {
		raw = append(raw, '\n')
	}
	return atomicfile.Write(c.models, append(raw, s.entry()...), 0o644)
}

func (c *cli) wait(url string) error {
	client := http.Client{Timeout: 2 * time.Second, Transport: &http.Transport{Proxy: nil}}
	for range 120 {
		if resp, err := client.Get(url); err == nil {
			resp.Body.Close()
			if resp.StatusCode == http.StatusOK {
				return nil
			}
		}
		c.sleep(500 * time.Millisecond)
	}
	return fmt.Errorf("%s does not answer", url)
}

func (c *cli) start() error {
	s, err := c.chosen()
	if err != nil {
		return err
	}
	if !c.installed(s) {
		return fmt.Errorf("%s is the default model server but is not installed; run `subcult model install`, or choose another with `subcult app default %s <id>`", s.name, role)
	}
	for _, other := range c.servers {
		if other.id != s.id && c.active(other) {
			if err := c.halt(other); err != nil {
				return err
			}
		}
	}
	if free := c.machine.memory("MemAvailable"); free < wantFree && !c.active(s) {
		fmt.Fprintf(c.stderr, "Only %s of memory is free; the model may be slow or fail to load. Closing some apps helps.\n", size(free))
	}
	if err := c.run(s.systemctl("start", s.unit)...); err != nil {
		return err
	}
	if err := c.wait(s.url + "/models"); err != nil {
		user := ""
		if s.user {
			user = "--user "
		}
		return fmt.Errorf("%w; see `journalctl %s-u %s`", err, user, s.unit)
	}
	fmt.Fprintf(c.stdout, "%s is running at %s. Stop it with `subcult model stop`.\n", s.name, s.url)
	return nil
}

func (c *cli) stop() error {
	// The server may have been stopped some other way while shared.
	if _, err := c.endShare(); err != nil {
		return err
	}
	stopped := false
	for _, s := range c.servers {
		if !c.active(s) {
			continue
		}
		if err := c.halt(s); err != nil {
			return err
		}
		stopped = true
		fmt.Fprintf(c.stdout, "%s stopped.\n", s.name)
	}
	if !stopped {
		fmt.Fprintln(c.stdout, "No model server is running.")
	}
	return nil
}

func (c *cli) status() {
	def, _ := c.chosen()
	any := false
	for _, s := range c.servers {
		models := used(s.modelDir)
		if !c.installed(s) {
			if models > 0 {
				any = true
				fmt.Fprintf(c.stdout, "%s: not installed; %s of files left in %s\n", s.name, size(models), s.modelDir)
			}
			continue
		}
		any = true
		state := "stopped"
		if c.active(s) {
			state = "running at " + s.url
		}
		if s.id == def.id {
			state += ", the default"
		}
		fmt.Fprintf(c.stdout, "%s: %s; %s in %s\n", s.name, state, size(models), s.modelDir)
	}
	if c.shared() {
		out, _ := c.output("systemctl", "--user", "show", "-P", "Description", shareUnit)
		fmt.Fprintf(c.stdout, "Shared on the tailnet, port %s, with %s\n", sharePort, strings.TrimPrefix(strings.TrimSpace(string(out)), shareDesc))
	}
	if !any {
		fmt.Fprintln(c.stdout, "No model server is installed. `subcult model install` offers one.")
	}
}

func (c *cli) remove(s server) error {
	var packages []string
	for _, p := range append(slices.Clone(s.packages), s.vulkan) {
		if c.quiet("pacman", "-Q", p) == nil {
			packages = append(packages, p)
		}
	}
	if c.active(s) {
		if err := c.halt(s); err != nil {
			return err
		}
	}
	if len(packages) > 0 {
		if err := c.run(append([]string{"sudo", "pacman", "-Rns"}, packages...)...); err != nil {
			return fmt.Errorf("removing the packages: %w", err)
		}
	}
	if _, err := os.Stat(c.machine.root + s.dropin); err == nil {
		if err := c.run(s.sudo("rm", "-f", s.dropin)...); err != nil {
			return err
		}
		if err := c.run(s.systemctl("daemon-reload")...); err != nil {
			return err
		}
	}
	if raw, err := os.ReadFile(c.models); err == nil && bytes.Contains(raw, []byte(s.entry())) {
		raw = bytes.Replace(raw, []byte(s.entry()), nil, 1)
		if err := atomicfile.Write(c.models, raw, 0o644); err != nil {
			return err
		}
	}
	fmt.Fprintf(c.stdout, "%s is removed.\n", s.name)
	if n := used(s.modelDir); n > 0 {
		fmt.Fprintf(c.stdout, "Its models stay: %s in %s. `subcult model delete %s` deletes them.\n", size(n), s.modelDir, s.id)
	}
	for _, other := range c.servers {
		if def, err := c.chosen(); err == nil && def.id == s.id && other.id != s.id && c.installed(other) {
			fmt.Fprintf(c.stdout, "%s is now the default model server.\n", other.name)
			return apps.SaveDefault(c.paths.Defaults, role, other.id)
		}
	}
	return nil
}

// delete removes downloaded models and nothing else while the server is
// installed. Once Ollama is gone its whole folder goes.
func (c *cli) delete(s server) error {
	var names, targets []string
	if s.id == "ollama" {
		manifests := filepath.Join(s.modelDir, "manifests")
		_ = filepath.Walk(manifests, func(path string, info os.FileInfo, err error) error {
			if err == nil && info.Mode().IsRegular() {
				rel, _ := filepath.Rel(manifests, path)
				name := strings.TrimPrefix(strings.TrimPrefix(rel, "registry.ollama.ai/"), "library/")
				if i := strings.LastIndexByte(name, '/'); i >= 0 {
					name = name[:i] + ":" + name[i+1:]
				}
				names = append(names, name)
			}
			return nil
		})
		// manifests-v2 links into blobs, so it has to go with them.
		targets = []string{filepath.Join(s.modelDir, "blobs"), manifests, manifests + "-v2"}
		if !c.installed(s) {
			targets = []string{s.modelDir}
		}
	} else {
		for _, name := range []string{ggufFile, ggufFile + ".part"} {
			path := filepath.Join(s.modelDir, name)
			if _, err := os.Stat(path); err == nil {
				names, targets = append(names, name), append(targets, path)
			}
		}
	}
	var total uint64
	for _, t := range targets {
		total += used(t)
	}
	if total == 0 {
		fmt.Fprintf(c.stdout, "%s has no downloaded models.\n", s.name)
		return nil
	}
	fmt.Fprintf(c.stdout, "This deletes %s:\n  %s\nModels: %s\n", size(total), strings.Join(targets, "\n  "), strings.Join(names, ", "))
	if c.ask("Type yes to delete: ") != "yes" {
		return errCancelled
	}
	if c.active(s) {
		if err := c.halt(s); err != nil {
			return err
		}
	}
	if err := c.run(s.sudo(append([]string{"rm", "-rf", "--"}, targets...)...)...); err != nil {
		return err
	}
	fmt.Fprintln(c.stdout, "Deleted.")
	return nil
}
