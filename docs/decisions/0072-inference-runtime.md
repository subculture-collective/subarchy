---
title: "ADR 0072: Optional local inference runtime"
type: decision
status: proposed
adr: 72
created: 2026-12-19
updated: 2026-12-19
tags: [decision, adr, ai, packages]
aliases: [ADR 0072, Local inference runtime]
---

# ADR 0072: Optional local inference runtime

Proposed 2026-12-19 for issue #382. The owner has not accepted it. It
decides what #383 may offer to install; nothing is installed by default.

## Context

Codex can already use a model served on this machine or the tailnet
([[agent-local-models]]), but Subarchy offers no way to run one.
[[0054-lightweight-battery-first|ADR 0054]] requires no idle cost for people
who do not use it. The numbers below come from
[[inference-runtime-measurements]].

## Proposed decision

1. **Runtime: Ollama**, from Arch's `extra` (`ollama`, MIT).
2. **GPU support: `ollama-vulkan`** when a supported GPU is present. It is a
   3.5 MiB download for any vendor. `ollama-cuda` (about 3.1 GiB) and
   `ollama-rocm` (about 760 MiB) stay a manual choice until a test shows
   they are worth the size.
3. **Default model: `qwen3.5:4b`**, Apache-2.0, a 3.3 GB download. It is
   downloaded only after the user agrees to the size.
4. **Service: the packaged system unit, never enabled.** The user starts and
   stops it. A drop-in sets the limits below.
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

The environment settings ran in a container, with a 1-minute keep-alive.
The two systemd limits have not been tested.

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

| Option | Why not proposed |
|---|---|
| `llama-cpp` | The closest alternative: tighter sandboxing, a user service, API keys and no cloud models. But the Qwen3.5 GGUF failed with Codex until its chat template was edited, so Subarchy would have to maintain templates. It also read prompts about 30% slower on the CPU. |
| `lemonade-server`, `ramalama` | A further layer over the same engines; not tested. |
| A container image | Needs the Docker daemon and `sudo` ([[0055-containers\|ADR 0055]]), plus GPU passthrough. |
| No local runtime | Reasonable: a tailnet endpoint already works without one. See question 1 below. |

## Consequences

- Ollama has no API key option, so authenticated sharing (#404) has to come
  from Tailscale, not from the runtime.
- Any local program can use the model while the service runs.
- The packaged unit is less sandboxed than `llama-cpp`'s. #383 should
  consider tightening it.
- The address check for local models accepts a `:cloud` model on an Ollama
  that Subarchy did not configure. Refusing those names needs its own
  issue.
- A 4B model handles small, well-described edits. One bug fix passed; that
  is not evidence for larger work.

## For the owner to decide

1. **Offer a local runtime at all?** Suggested: yes, opt-in, with the
   tailnet recommended first. The case against is speed: 43 s before the
   first Codex answer on four fast desktop cores.
2. **Ollama or `llama-cpp`?** Suggested: Ollama, because Codex works
   without template edits. Choose `llama-cpp` if sandboxing and having no
   cloud feature matter more.
3. **`qwen3.5:4b` as the default model?** Suggested: yes.
4. **The minimums:** refuse without AVX2 and below 16 GB RAM?
   Suggested: yes.
5. **Vulkan only, with CUDA and ROCm left manual?** Suggested: yes, until
   `sputnik` is measured.
6. **Test on `sputnik` before accepting?** Suggested: yes. Battery drain
   and a discrete GPU are unmeasured, and #382 asks for battery.

Related: [[decisions-index|Decisions]] · [[inference-runtime-measurements]] · [[0047-ai-agents|ADR 0047]] · [[0055-containers|ADR 0055]]
