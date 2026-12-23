---
title: "ADR 0072: Optional local inference runtime"
type: decision
status: accepted
adr: 72
created: 2026-12-19
updated: 2026-12-19
tags: [decision, adr, ai, packages]
aliases: [ADR 0072, Local inference runtime]
---

# ADR 0072: Optional local inference runtime

Accepted 2026-12-19 (issue #382). The owner agreed to the suggestions below
and asked for `llama-cpp` as a choice beside Ollama, the way Subarchy offers
other browsers, editors and terminals. It decides what #383 may offer to
install; nothing is installed by default.

## Context

Codex can already use a model served on this machine or the tailnet
([[agent-local-models]]), but Subarchy offers no way to run one.
[[0054-lightweight-battery-first|ADR 0054]] requires no idle cost for people
who do not use it. The numbers below come from
[[inference-runtime-measurements]].

## Decision

1. **Runtime: the user chooses, and Ollama is the default.** `ollama` and
   `llama-cpp` (both MIT, from Arch's `extra`) fill a `model-server` role in
   the app catalogue ([[0044-default-apps|ADR 0044]]). Installing one makes
   it the default; `subcult app default model-server <id>` switches.
2. **GPU support: Vulkan** when a supported GPU is present: `ollama-vulkan`
   for a card with its own memory, and `ggml-vulkan` for `llama-cpp`, which
   also uses integrated GPUs. Each is about 5 MiB, for any vendor. CUDA
   (about 3.1 GiB) and ROCm (about 760 MiB) stay a manual choice.
3. **Default model: Qwen3.5 4B**, Apache-2.0, a download of about 3 GB,
   made only after the user agrees to the size. Ollama pulls `qwen3.5:4b`.
   `llama-cpp` gets ggml-org's Q4_K_M file, pinned by commit and SHA-256.
4. **Service: the packaged unit, never enabled.** The user starts and stops
   it. A drop-in sets the limits below. Ollama's is a system service;
   `llama-cpp` uses its user service, which needs no sudo.
5. **Prefer a tailnet endpoint** where the user has one. The offer should
   say that a laptop CPU is slow for this.

### Hardware requirements

| | Minimum | Basis |
|---|---|---|
| CPU | AVX2 | Without it, reading took 7 tokens/s |
| RAM | 16 GB, with 8 GiB free at start | 4.6 GiB measured for the model; the rest is judgement |
| GPU memory | 6 GB to hold the whole model; optional | 4.0 GiB measured at 32k context, plus headroom |
| Disk | 5 GB free | 3.3 GB model, packages and headroom |

Below the CPU, RAM or disk minimum, #383 should refuse and say why. With
less GPU memory the model runs partly or wholly on the CPU.

### Limits

| Setting | Value | Reason |
|---|---|---|
| `OLLAMA_HOST` | `127.0.0.1:11434` | States the loopback default explicitly |
| `OLLAMA_NO_CLOUD` | `1` | Otherwise `:cloud` models send prompts to ollama.com |
| `OLLAMA_MAX_LOADED_MODELS` | `1` | Two stayed loaded by default |
| `OLLAMA_NUM_PARALLEL` | `1` | One user, one session |
| `OLLAMA_CONTEXT_LENGTH` | `32768` | Codex starts at 5,000 to 7,000 tokens |
| `OLLAMA_KEEP_ALIVE` | `5m` | Frees the memory after a session |
| `MemoryMax` | `8G` | The tests ran inside 8 GiB |
| `CPUWeight` | `20` | The desktop goes first |

`llama-cpp` gets the same limits through its own settings, plus three that
its defaults make necessary:

| Setting | Value | Reason |
|---|---|---|
| `LLAMA_ARG_CORS_ORIGINS` | `localhost` | The default lets any web page you visit use the model |
| `LLAMA_ARG_CACHE_RAM` | `1024` | The default prompt cache may grow to 8 GiB, the whole limit |
| `LLAMA_ARG_CHAT_TEMPLATE_FILE` | `default/model/qwen3.5.jinja` | The model's own template rejects Codex's second system message. Subarchy ships a copy with that one line changed |

`CPUWeight` counts only against units in the same slice. In `system.slice`,
Ollama would share the CPU with the whole desktop one to one, so its drop-in
also sets `Slice=-.slice`, which puts it beside `user.slice`.

### Removal

Two separate actions, so removing the program never deletes a large
download by surprise:

- **Remove the runtime:** stop the service, then remove the packages and
  Subarchy's drop-in. Models stay in `/var/lib/ollama`; show their size and
  how to delete them.
- **Delete the models:** a separate confirmation that names the models and
  their size. Use `ollama rm` while the runtime is installed. Afterwards,
  delete `/var/lib/ollama`, which also holds anything the user pulled.

The package leaves the `ollama` system user behind. Keep it while the
models remain, because it owns them.

## Options considered

| Option | Why not chosen |
|---|---|
| `llama-cpp` as the default | Offered, but not the default. It has tighter sandboxing, a user service, API keys and no cloud models. But Subarchy has to maintain a chat template for it, and it read prompts more slowly on the CPU. |
| Ollama only | Proposed first; the owner wants the choice. |
| `lemonade-server`, `ramalama` | A further layer over the same engines; not tested. |
| A container image | Needs the Docker daemon and `sudo` ([[0055-containers\|ADR 0055]]), plus GPU passthrough. |
| No local runtime | Reasonable: a tailnet endpoint already works without one. The owner chose to offer one. |

## Consequences

- Ollama has no API key option, so authenticated sharing (#404) has to come
  from Tailscale, not from the runtime.
- Any local program can use the model while the service runs.
- Ollama's packaged unit is barely sandboxed, so the drop-in tightens it.
- Subarchy maintains a chat template for `llama-cpp`. A new default model
  needs a new look at it.
- `:cloud` models on an Ollama that Subarchy did not configure are refused
  when an agent starts ([[agent-local-models]], #440).
- A 4B model handles small, well-described edits. One bug fix passed; that
  is not evidence for larger work.

## The owner's answers (2026-12-19)

| Question | Answer |
|---|---|
| Offer a local runtime at all? | Yes, opt-in, with the tailnet recommended first |
| Ollama or `llama-cpp`? | Both: Ollama by default, `llama-cpp` as a choice |
| Qwen3.5 4B as the default model? | Yes |
| Refuse without AVX2 and below 16 GB RAM? | Yes |
| Vulkan only, with CUDA and ROCm manual? | Yes |
| Test on the Linux workstation? | Yes; done on 2026-12-19 except for battery drain |

On the Linux workstation, the 4 GB RTX 3050 Ti cut the wait for a first answer from over
a minute to about 4 s, with only part of the model on the card. Vulkan is
therefore worth its size below the 6 GB in the table.

## Progress note: sharing on the tailnet (2026-12-19, #404)

Both servers stay on loopback. `subcult model share <device>...` starts a
gate on this machine's Tailscale address, port 9932. For every request the
gate asks `tailscale whois` which device sent it, and admits only the stable
device IDs named at the start.

- **Why not Tailscale Serve:** it admits every device the tailnet's policy
  allows, changing it needs root or the operator ([[0062-privilege-policy|ADR
  0062]]), and its entries outlive the model. One more command turns a Serve
  entry into a public Funnel.
- **Why not an API key:** Ollama has none, and a key can be copied off the
  device it was given to.
- **What passes:** the model list, `/v1/responses` and
  `/v1/chat/completions`. Ollama's download and delete calls do not, nor does
  any request from a web page.
- **How it ends:** the gate is a transient user unit with no saved state, so
  stopping it, logging out or restarting leaves the model on loopback only.

## Open

- Battery drain, which needs the laptop unplugged (#382).

Related: [[decisions-index|Decisions]] · [[inference-runtime-measurements]] · [[0047-ai-agents|ADR 0047]] · [[0055-containers|ADR 0055]]
