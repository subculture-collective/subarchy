---
title: "Inference runtime measurements"
type: review
status: active
review: pending
created: 2026-12-19
updated: 2026-12-19
tags: [review, ai, packages]
aliases: [Local model measurements, Ollama and llama.cpp comparison]
---

# Inference runtime measurements

Evidence for [[0072-inference-runtime|ADR 0072]] (issue #382), taken on
2026-12-19. Nothing was added to Subarchy's images or package lists.

## Result

- Ollama and llama.cpp are both in Arch's `extra`, MIT licensed, and listen
  on loopback by default.
- Both answer the Responses API. A real Codex session worked out of the box
  only with Ollama's own `qwen3.5:4b`. The plain GGUF of the same model
  failed on both runtimes until its chat template was changed.
- On the Linux workstation, the 4 GB RTX 3050 Ti cut the first output from 68–109 s on
  the CPU to about 4 s. Both runtimes use it through Vulkan.
- On four desktop CPU cores the first Codex answer took 43 s or more to
  start. On a 2011 CPU without AVX2 it would take over ten minutes.
- Ollama's default settings can send prompts to ollama.com from a loopback
  address. `OLLAMA_NO_CLOUD=1` stops that.

## Hardware

| Host | Used for | Details |
|---|---|---|
| The development host | Test container; existing Ollama service | Ryzen 9 9900X, 60 GiB RAM, Debian 13. The only GPU is the CPU's integrated Radeon with 2 GiB of dedicated memory. There is no NVIDIA card. |
| The CI runner | Client for the Codex and tailnet runs; slow-CPU run | Core i5-2310 (4 threads, no AVX2), 11 GiB RAM, Debian 13 |
| The Linux workstation | Laptop run on mains power | Core i7-12700H, 31 GiB RAM, Iris Xe, RTX 3050 Ti with 4 GB, Omarchy |

The container on the development host ran Arch with 4 pinned cores, 8 GiB RAM and no
swap. The host was busy (load average 11 to 23 on 24 threads), so treat
differences under about 15% as noise.

## Packages

From the `extra` database on 2026-12-19. "Download" includes dependencies
missing from a `base` install.

| Choice | Version | Download | Notes |
|---|---|---|---|
| `llama-cpp` with `ggml` (CPU) | 1.1.1, 1.3.0 | 11 MiB | |
| add `ggml-vulkan` | 1.3.0 | 3.4 MiB, plus the GPU's Vulkan driver | Any vendor |
| add `ggml-cuda` | 1.3.0 | about 3.0 GiB | Needs `cuda`: 2.58 GiB download, 5.95 GiB installed, proprietary licence |
| add `ggml-hip` (AMD) | 1.3.0 | about 760 MiB | ROCm; `ggml-hip` and `rocblas` alone install to 2.5 GiB |
| `ollama` (CPU) | 0.40.24 | 21 MiB | 82 MiB installed |
| add `ollama-vulkan` | 0.40.24 | 3.5 MiB, plus the GPU's Vulkan driver | Any vendor |
| add `ollama-cuda` | 0.40.24 | about 3.1 GiB | Needs `cuda` |
| add `ollama-rocm` | 0.40.24 | about 760 MiB | 1.2 GiB installed, plus ROCm |

`ggml-sycl` and `ggml-openvino` also exist. Both runtimes ship CPU builds
from plain x86-64 up to AVX-512 and pick one at start.

Not tested: `lemonade-server` (Apache-2.0, a manager over other runtimes)
and `ramalama` (MIT, runs models in containers). Each adds a layer over the
same engines, and [[0055-containers|ADR 0055]] keeps containers behind
`sudo`. No package matched `vllm`.

## Behaviour

| | `ollama` | `llama-cpp` |
|---|---|---|
| Default listener | `127.0.0.1:11434` | `127.0.0.1`; the port defaults to 9931 |
| API key | No option in `ollama serve --help` | `--api-key-file`; without the key both endpoints returned 401 |
| Units shipped | System service, not enabled by the package | System and user services, not enabled by the package, with much tighter sandboxing |
| Socket activation | No socket unit | No socket unit |
| Load on demand | Yes | Yes, when started without a model |
| Unload when idle | Default 5 minutes; checked with 1 minute | Off by default; `--sleep-idle-seconds` checked with 20 s |
| RAM with no model | 39 MiB | 73 MiB; 267 MiB asleep after use |
| CPU over 30 s, no model | 0 ticks, about 1 wakeup/s | 0 ticks, under 1 wakeup/s |
| CPU over 30 s, model loaded | 0.25 s | 0 ticks |
| Models stored in | `/var/lib/ollama` | System unit: `/usr/share/llama/models` (from its `%D` path, not run). User unit: `~/.cache/huggingface/hub` |
| Prompts can leave the machine | Yes, for `:cloud` models, unless `OLLAMA_NO_CLOUD=1` | No such model type found |
| Package removal | Leaves `/var/lib/ollama` and the `ollama` user | Not checked |

**Cloud models.** With default settings, asking the local Ollama for
`gemini-3-flash-preview:cloud` opened a connection to ollama.com's address
and returned 401, because no account was signed in. With
`OLLAMA_NO_CLOUD=1` it returned 403, "ollama cloud is disabled". An Ollama
that has such models lists them in `/models` beside the local ones; the
service on the development host does. The endpoint check in [[agent-local-models]] looks
at the address and the list, so it would accept one.

**Several models.** By default Ollama kept two models loaded together.

## Responses API

| Check | Ollama | llama.cpp |
|---|---|---|
| `GET /v1/models` | Works | Works |
| Streamed `POST /v1/responses` | Works | Works |
| Status when `max_output_tokens` cuts the answer | Not compared through its API | `completed` |
| Codex 0.179.0, plain GGUF | Failed, HTTP 500 | Failed, HTTP 500 |
| Codex, Ollama's `qwen3.5:4b` | **Passed in 142 s** | Not applicable |
| Codex, GGUF with a changed template | Not tested | **Passed in 203 s** |

Codex ran on the CI runner with an empty home, the provider overrides from
PR #431 and an SSH tunnel to the container. It had to fix an off-by-one
error in a small Go package. Both passing sessions ran commands, edited
only `sum.go`, and left the test passing.

The failure was "System message must be at the beginning". Codex sends a
second system-level message, and the template in the GGUF rejects it. Codex
showed this as "We're currently experiencing high demand". Ollama's library
model uses Ollama's own prompt renderer instead. For llama.cpp, replacing
the template's error line with one that prints the message was enough.

## Speed and memory

Workload: a 3,100-token prompt holding `internal/display/display.go` and a
request for a table-driven test, with up to 256 tokens of output. The model
is Qwen3.5-4B Q4_K_M (3.03 GB, SHA-256 `217002fa…9c14`) unless stated. First
output is the time from request to first token.

| Run | Load | First output | Reading | Writing | Memory |
|---|---|---|---|---|---|
| llama.cpp, 4 cores, 16k context | 1.5–4.2 s | 39–49 s | 63–77 tok/s | 10–13 tok/s | 5.3 GiB RAM |
| Ollama, 4 cores, same file | in the next column | 27–32 s | 108–114 tok/s | 11–13 tok/s | 4.4 GiB RAM |
| Ollama, 4 cores, `qwen3.5:4b`, 32k context | in the next column | 31 s | not logged | 11–12 tok/s | 4.6 GiB RAM |
| llama.cpp, integrated GPU (Vulkan), 16k context | 2.4 s | 43 s | 72 tok/s | 7.3 tok/s | 3.8 GiB GPU memory, mostly shared RAM |
| Either, same prompt again | – | 0.2–0.3 s | cached | unchanged | unchanged |
| Existing endpoint over the tailnet | in the next column | 17–24 s | not logged | 7–10 tok/s | 3.6 GB, as it reports |
| llama.cpp on the CI runner, 2 cores, 889-token prompt, 8k context | 2.3 s | 123 s | 7 tok/s | 3.2 tok/s | 3.5 GiB RAM |

- **Ollama read prompts about 1.4 times faster on the CPU.** In three
  alternating rounds, the `llama-server` bundled with Ollama took 32–34 s
  and Arch's took 47–48 s with the same file and options. Arch's build uses
  OpenMP and the bundled one does not; whether that is the cause was not
  tested.
- **The remote run is not a like-for-like test.** The existing service
  (Ollama 0.40.7, CPU only, up to 12 threads) has no Qwen3.5-4B, so
  `qwen3-vl:4b-instruct` answered a 2,848-token version of the prompt.
- **The network was not the cost.** With the prompt cached, first output
  took 0.12 s over the tailnet and 0.15 s on the development host itself.
- **Codex sends more than this workload.** Its first request was 4,914
  tokens on Ollama (43 s to read) and 6,675 on llama.cpp (98 s). At
  the CI runner's speed the smaller one would take about 11 minutes.
- **Loads came from cached files**, except one 3.0 s load after the file
  was dropped from the cache.

**GPU memory.** llama.cpp's Vulkan buffers came to 3.5 GiB with a 16k
context and 4.0 GiB with 32k.

**Disk.** The GGUF is 3.03 GB. `qwen3.5:4b` downloads 3.3 GB, including
image support. Importing a GGUF into Ollama stores a second copy. `ollama
rm` freed the space at once.

## Laptop: the Linux workstation

Measured on 2026-12-19 on mains power, with the owner's session in use.
Arch's signed packages (`ollama` 0.40.19, `llama-cpp` and `ggml` 1.0.0) ran
from a scratch folder; nothing was installed. Each server was a user service
with `MemoryMax=8G` and `CPUWeight=20`. The prompt was the workload above at
3,233 tokens, with a 32k context and 256 tokens of output.

| Run | First output | Reading | Writing | Peak RAM | GPU memory | GPU power, peak |
|---|---|---|---|---|---|---|
| Ollama, RTX 3050 Ti | 4.1 s | 797 tok/s | 10.5 tok/s | 1.7 GiB | 3.1 GiB | 38 W |
| llama.cpp, RTX 3050 Ti | 3.5–4.3 s | 750–921 tok/s | 5–13 tok/s | 1.1–4.1 GiB | 2.7 GiB | 38–43 W |
| llama.cpp, Iris Xe | 29 s | 111 tok/s | 8.2 tok/s | 5.1 GiB | shared | – |
| Ollama, CPU | 68 s | 48 tok/s | 8.4 tok/s | 4.8 GiB | – | – |
| llama.cpp, CPU | 109 s | 30 tok/s | 8.3 tok/s | 3.2 GiB | – | – |

- Ollama put 13 of 33 layers on the card. A card that holds part of the
  model still speeds up reading, which is most of the wait.
- llama.cpp picked the RTX by itself; naming it changed nothing. Its writing
  speed varied between 5 and 9 tok/s within one run, so treat differences in
  that column as noise.
- Ollama skips integrated GPUs. llama.cpp on Iris Xe read about four times
  faster than on the CPU. The development host's integrated Radeon gave no such gain.
- Peak RAM varies with how much of the model file the kernel keeps cached.

## Real systemd units

On 2026-12-19 both servers were installed, used and removed through #383's
`subcult model` in an Arch container with systemd on the development host (4 cores, no
GPU; `ollama` 0.40.24, `llama-cpp` 1.1.1).

- Neither started by itself. Running, each listened on 127.0.0.1 only;
  stopped, its port was closed.
- Both refused a request that named another website as its origin (403).
  Ollama refused a `:cloud` model (403).
- Ollama answered under the tightened sandbox. `systemd-analyze security`
  rated it 3.3.
- Codex fixed the off-by-one test on llama.cpp with the shipped template in
  189 s.
- Removing each server kept its models; deleting them was a separate step.

On the Linux workstation, both servers also ran as user services with the same sandbox
settings and answered using the RTX 3050 Ti. The packages themselves have not
been installed on a machine with a GPU.

## Not measured

- **Battery drain.** The Linux workstation was on mains power.
- **CUDA and ROCm**, and any card that holds the whole model.
- **Answer quality** beyond one small bug fix per runtime.
- **The same model locally and remotely.**

## Clean-up

The containers, models and tunnel were removed from both hosts. Downloads
came to about 9.9 GB. The Ollama service on the development host was not restarted or
reconfigured; it answered five short requests and unloaded the model itself.

Related: [[0072-inference-runtime|ADR 0072]] · [[agent-local-models]] · [[omarchy-461-desktop]]
