package main

import (
	"path/filepath"
	"strings"
)

// role is the catalogue role the model servers fill.
const role = "model-server"

// server is one of the programs that can run the model (ADR 0072). Which
// ones are offered, and which is the default, is in default/apps.toml.
type server struct {
	id, name string
	packages []string
	vulkan   string // the package that adds GPU support
	igpu     bool   // it uses an integrated GPU too; Ollama skips them
	download string // what the packages come to
	about    string
	unit     string
	user     bool // a user service; a system one needs sudo
	dropin   string
	url      string // the API base
	model    string // as the API lists it
	modelDir string
}

const (
	ggufFile = "Qwen3.5-4B-Q4_K_M.gguf"
	ggufURL  = "https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/resolve/8d43d974efc48399cb58957ad49c8b26bf5a109c/" + ggufFile
	ggufSum  = "217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14"
)

func servers(config, data string) []server {
	return []server{
		{
			id: "ollama", name: "Ollama",
			packages: []string{"ollama"}, vulkan: "ollama-vulkan", download: "about 25 MB",
			about: "a system service, started with sudo; downloads other models by name",
			unit:  "ollama.service", dropin: "/etc/systemd/system/ollama.service.d/50-subarchy.conf",
			url: "http://127.0.0.1:11434/v1", model: "qwen3.5:4b", modelDir: "/var/lib/ollama",
		},
		{
			id: "llama-cpp", name: "llama.cpp",
			packages: []string{"llama-cpp"}, vulkan: "ggml-vulkan", igpu: true, download: "about 15 MB",
			about: "a sandboxed user service, no sudo to start; has no cloud models",
			unit:  "llama-server.service", user: true,
			dropin: filepath.Join(config, "systemd/user/llama-server.service.d/50-subarchy.conf"),
			url:    "http://127.0.0.1:9931/v1", model: "qwen3.5-4b", modelDir: filepath.Join(data, "subcult/models"),
		},
	}
}

// systemctl returns the command for the server's service manager. Asking for
// the state never needs sudo.
func (s server) systemctl(args ...string) []string {
	switch {
	case s.user:
		return append([]string{"systemctl", "--user"}, args...)
	case args[0] == "is-active":
		return append([]string{"systemctl"}, args...)
	}
	return append([]string{"sudo", "systemctl"}, args...)
}

// sudo prefixes a command that changes the server's files.
func (s server) sudo(argv ...string) []string {
	if s.user {
		return argv
	}
	return append([]string{"sudo"}, argv...)
}

// entry is the server's block in agent-models.toml, which puts it in the
// Agents panel. Removing the server deletes exactly this text.
func (s server) entry() string {
	return strings.Join([]string{
		"", "# Added by `subcult model install " + s.id + "`.", "[[model]]",
		`name = "` + s.name + ` (this machine)"`, `url = "` + s.url + `"`, `model = "` + s.model + `"`, "",
	}, "\n")
}
