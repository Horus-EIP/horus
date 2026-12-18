# ADR-006: What Horus does on machines with less than 16 GB of RAM

**Date:** 2026-10-05
**Renumbered:** this ADR was ADR-005 on the branch until 07/10/2026; it became ADR-006 because ADR-005 is the quality-debt ADR.
**Status:** Accepted (2026-12-18). The B-91 measurements set the `cpu-standard` threshold to 8.5 GiB and reject option B (`cpu-lean`) under the timing rule below.
**Deciders:** Loup Marquez-Luttringer, Noah Gibelli, Matheus Lopez
**Related:**

- Dev plan B-91 (benchmark and this decision), B-100 (implements it in the installer), B-95 (model manifest), B-96 (embeddings without torch)
- `installer/profiles.py` (`cpu-lean`, `cpu-standard`, `CPU_STANDARD_MIN_GIB`, `CPU_LEAN_MIN_GIB`, `CPU_LEAN_SUPPORTED`)
- `src/infra/docker-compose.cpu.yml` (the `llm` service)
- `scripts/models/README.md` (model, build and memory of the CPU model server)
- `benchmarks/README.md` (how the numbers below get measured)

---

## Context

Since B-90 the CPU profiles run one llama-server (the `llm` service, build b11382) with Qwen3-4B-Instruct-2507 Q4_K_M for MAS and every agent. B-91 measured the stack on the CPU reference laptop and at the proposed lean threshold. The supported CPU floor is now 8.5 GiB of memory available to Docker; option B (`cpu-lean`) is not supported because it failed the measured timing condition.

Two facts shape the decision:

1. **The model is no longer most of the memory.** Before B-90 the CPU stack held about 12 GB of models in-process. Now llama-server needs about 5 GiB at most, and the rest of the stack (knowledge store, MAS, agent, databases, broker, web client, observability) needs more than that: about 8 GiB in the planning figures below.
2. **The memory that counts is the memory Docker can use, not the RAM on the box.** On Linux they are the same. On Windows, Docker Desktop runs the containers in the WSL 2 virtual machine, which gets **50% of the Windows RAM by default** (Microsoft's `.wslconfig` documentation). A 16 GB Windows laptop therefore gives the whole stack about 7.8 GiB unless the user raises the WSL memory. The installer reads the host RAM today (`Win32_ComputerSystem.TotalPhysicalMemory`), so it cannot see this.

The baseline to beat, measured on 2026-09-01 with the old CPU profile (1.5B router and 4B worker in bf16, both with Transformers) on a 12-core laptop with 64 GB of RAM: one grounded question took **14 min 14 s** and the answer was wrong (the anti-spiral guard fired). It is recorded in `benchmarks/cpu-transformers-2026-09-01.json`.

## Memory budget of the CPU stack today

Sizes in GiB (1024³ bytes). "Arithmetic" is computed from file sizes and the model configuration; "estimate" comes from the profile notes in `installer/profiles.py`; "allowance" is a planning figure that nothing measures yet. The planning figure takes the top of each estimate.

| Part | Planning figure | Basis | Ceiling (`mem_limit`) |
|---|---:|---|---:|
| llama-server weights, Q4_K_M | 2.33 | arithmetic: 2,497,281,120 bytes, memory-mapped | |
| llama-server KV cache, 8,192 tokens, f16 | 1.13 | arithmetic: 36 layers × 8 KV heads × 128 × 2 (K and V) × 2 bytes × 8,192 | |
| llama-server compute buffers | 0.50 | allowance; llama-server prints `CPU compute buffer size` at start | |
| llama-server prompt cache, `--cache-ram 1024` | 1.00 | the configured cap | |
| **llm container** | **4.96** | | 6g |
| Knowledge store: BGE base, spaCy `en_core_web_trf`, t5-small, distilbart-cnn-6-6 in fp32, torch, Chroma | 3.00 | estimate: 2.1 GB of weights, 2 to 3 GB in use | 6g |
| MAS: Python, torch, MiniLM skill embedder | 1.50 | estimate: 1 to 1.5 GB | 3g |
| Agent: Python, torch, spaCy `en_core_web_sm` | 1.50 | estimate: 1 to 1.5 GB | 4g |
| postgres, redis, rabbitmq, web client, loki, promtail, tempo, prometheus | 2.00 | allowance | none |
| **All containers** | **12.96** | | |
| Kernel, Docker itself, page cache the containers are not actively using (model files read at start, database files), and on a Linux desktop the session and browser | 2.00 | allowance (headroom) | |
| **Memory Docker must see** | **14.96** | | |

The ceilings add up to 19 GiB: they stop one runaway container, they are not a budget. The 14.96 GiB planning estimate motivated the original 15.0 GiB split; the measured thresholds below supersede that estimate.

The model weights are file-backed. When memory runs short the kernel can drop those pages and read them again from disk: answers get slower (bearable on an SSD, not on a hard disk), nothing is killed. The KV cache, the compute buffers and the Python services are anonymous memory: a shortfall there means swap or an out-of-memory kill. The budget counts the weights in full anyway, because an answer that re-reads 2.3 GiB from disk for every token is not usable. `docker stats` can leave those pages out, so the measurement adds them back (see the [decision rule](#decision-rule)).

## Options

All three keep one llama-server for MAS and every agent.

| | A. Smaller GGUF | B. The 4B with a 4,096 context and a q8_0 KV cache | C. Not supported |
|---|---|---|---|
| Model | Qwen3-1.7B Q4_K_M (1,107,409,472 bytes, Apache 2.0) or Qwen2.5-1.5B-Instruct Q4_K_M (1,117,320,736 bytes, Apache 2.0) | the same Qwen3-4B-Instruct-2507 Q4_K_M | none |
| llama-server | weights 1.03 or 1.04, KV at 4,096 q8_0 0.23 or 0.06, buffers 0.50, `--cache-ram 256` 0.25: about **2.0** | weights 2.33, KV at 4,096 q8_0 0.30, buffers 0.50, `--cache-ram 256` 0.25: **3.38** | |
| Memory Docker must see | 12.0 (1.5B) to 12.5 (1.7B) | **13.5** (13.38 rounded up) | |
| Answers | a different, weaker model. In the clean-install round of 2026-09-05, the 1.5B router of the old CPU profile produced invalid routing JSON and sent questions to the wrong agent. Qwen3-1.7B is a hybrid thinking model and needs thinking turned off. | the same model as `cpu-standard`. The q8_0 KV cache may cost some quality, which the test set measures. A 4,096-token context holds the 6,000-character retrieval cap of the CPU profiles: both clients size the answer to the room left. | the installer stops before any large download and says why |
| Cost | a second model to host, hash, evaluate (100 questions, two reviewers) and keep working with the B-98 answer contract | configuration only: five values on the `llm` command line and the context size of the clients | a screen and a threshold |

The per-token KV sizes come from the model configurations on Hugging Face: Qwen3-1.7B has 28 layers and 8 KV heads, Qwen2.5-1.5B 28 layers and 2 KV heads, both with 128-wide heads. q8_0 stores 32 values in 34 bytes.

What the measurements say:

- **An 8 GiB Docker budget is below the supported floor.** The measured `cpu-standard` threshold is 8.5 GiB.
- **A 12 GB Linux machine can run `cpu-standard`** if Docker reports at least 8.5 GiB. A 16 GB Windows machine with WSL's default half-memory limit remains below that floor.
- **Option B is not supported.** Although the q8_0 run used less memory and passed the OOM, restart and swap checks at 8.0 GiB, it did not retain enough generation speed.

## Decision

The thresholds apply to the memory Docker can use, `docker info --format '{{.MemTotal}}'`, in GiB.

| Docker memory | Profile | llama-server |
|---|---|---|
| 8.5 GiB or more | `cpu-standard` | Qwen3-4B Q4_K_M, `--ctx-size 8192`, f16 KV cache, `--cache-ram 1024` |
| under 8.5 GiB | **not supported** | none: the installer stops before pulling images or downloading the model |

Option B is rejected: at the measured 8.0 GiB Docker limit it delivered only 82% of the lean run's generation speed, below the required 90%. The `cpu-lean` profile remains forceable with a warning for experiments, but the installer never selects it. Option A is rejected for now: it does not bring a new class of machine into reach and it costs answer quality and a second model to maintain. It is reconsidered only under the trigger in the protocol below.

On Windows the "not supported" screen must say that Docker gets half of the RAM by default and how to change it (WSL Settings → Memory and processor, or `memory=` in `%UserProfile%\.wslconfig`, then `wsl --shutdown`). The installer must not change that setting itself. A 16 GB Windows machine with default WSL settings remains below the measured 8.5 GiB Docker floor.

### What B-100 implements

1. Read the Docker memory with `docker info` once Docker is reachable, and decide on it, within the first minute. Keep the host RAM in `horus-profile.json` next to it.
2. `docker-compose.cpu.yml`: take the KV cache types and the prompt cache from the environment, for example `--cache-type-k ${LLM_SERVER_CACHE_TYPE_K:-f16}`, `--cache-type-v ${LLM_SERVER_CACHE_TYPE_V:-f16}`, `--flash-attn ${LLM_SERVER_FLASH_ATTN:-auto}` and `--cache-ram ${LLM_SERVER_CACHE_RAM_MIB:-1024}`. `--ctx-size` already follows `LLM_VLLM_MAX_MODEL_LEN`.
3. `installer/profiles.py`: the experimental, explicitly forced `cpu-lean` profile sets `LLM_VLLM_MAX_MODEL_LEN=4096`, the two cache types to `q8_0`, flash attention `on` (a quantized V cache needs it), `LLM_SERVER_CACHE_RAM_MIB=256` and `LLM_SERVER_MEM_LIMIT=5g`. B-91 found it too slow, so the installer does not select it automatically.
4. Under 8.5 GiB: show the "not supported" screen with the Docker memory found, the 8.5 GiB needed, and on Windows the WSL advice above. `--profile cpu-lean` or `--profile cpu-standard` still overrides it with a warning for experiments.
5. The thresholds live in one place in `installer/profiles.py`: `CPU_STANDARD_MIN_GIB = 8.5`, `CPU_LEAN_MIN_GIB = 8.5`, and `CPU_LEAN_SUPPORTED = False`. The Q4_K_M entry in `models/manifest.json` remains model metadata; the installer's measured Docker-memory thresholds decide whether a CPU profile is selected.

## Measurement protocol

Reference machine: 16 GB of RAM, CPU only, AVX2 (dev plan §10). Linux gives Docker the whole RAM. If the reference machine runs Windows, set the WSL memory explicitly and put it in the run label. Turn the response cache off for every timed run (`AGENT_RESPONSE_CACHE=0`).

1. **Model speed.** With the stack stopped:
   `python scripts/benchmarks/run-llama-bench.py --models-dir <folder> --fetch`
   writes `benchmarks/cpu16-<date>.json` (the plan's llama-bench matrix, enriched with the build, the GGUF hashes and the machine).
2. **`cpu-standard`, 100 questions.** Install with `--profile cpu-standard`, then
   `python scripts/eval/run-eval.py --label eval-cpu16-standard --reference cpu16 --sample-resources`.
   The report records the llama-server arguments, the build, the model hash, the Docker memory, and the peak memory of all containers at once and of each container from `docker stats`. With every sample it also reads llama-server's resident mapped pages (`RssFile`) and the `llm` page cache. Just before the first scored question and again at the end it reads each container's `memory.peak`, page cache (`memory.stat`) and OOM kills. At the end it also reads each container's restart count. It records the swap of the Docker host when the questions start and its peak during them.
3. **Option B, 100 questions, same machine.** Install with `--profile cpu-lean`, which B-100 gives option B's values (see [What B-100 implements](#what-b-100-implements), point 3), then
   `python scripts/eval/run-eval.py --label eval-cpu16-lean --reference cpu16 --sample-resources`.
4. **The threshold itself.** Give Docker exactly the lean threshold the decision rule computes from step 3 (8.0 GiB for these measurements), with WSL `memory=` or a Linux VM of that size, and repeat step 3 with the label `eval-cpu16-lean-at-threshold`.
5. **Compare.**
   `python scripts/benchmarks/compare-benchmarks.py benchmarks/eval-cpu16-standard-<date>.json benchmarks/eval-cpu16-lean-<date>.json`
   prints the §10 table; the KV cache row marks it as the q8_0 quality check. Compare `cpu-standard` with the 2026-09-01 baseline the same way.

### Decision rule

- `P` = the run's `resources.stack_peak_mem_bytes`: the largest total, over the samples, of two figures read in the same sample:
  - the `docker stats` total of all containers, that is the memory they used at the same moment. `docker stats` reports each cgroup's memory minus its inactive page cache (`inactive_file` in `memory.stat`), so files read once (the knowledge store's model files at start, database files) do not count.
  - the model pages llama-server maps that `docker stats` left out in that sample. They are page cache too, and two things can hide them. Mapped pages often stay on the inactive list while memory is plentiful, because the kernel usually moves them to the active list only when it scans for memory to free. And a page is charged to the cgroup that first read it: on the first start after an install, that is the `llm-model` container that downloaded and hashed the GGUF and then exited, so those pages are in no running container's figure. The figure is llama-server's `RssFile` (`/proc/1/status` in the `llm` container), minus the most of it `docker stats` can have counted: the smaller of the `llm` cgroup's `file_mapped` and `active_file`. The weights are then counted in full, as in the budget above. `run-eval.py` reads `RssFile` and the `llm` cgroup's `memory.stat` with every sample, because the pages move between the lists during a run: when memory runs short, reclaim moves pages llama-server keeps reading to the active list, so pages left out at the peak can be counted at the end, and the reverse. A figure read at the end would then miss them or count them twice. The report keeps the figure of the sample that gave `P` in `llm_mapped_outside_docker_stats_bytes`, and the largest `docker stats` total alone, which can come from another sample, in `containers_sum_peak_mem_bytes`.

  Threshold = `P` + 2.0 GiB of headroom, rounded **up** to the next 0.5 GiB. This replaces 15.0 for `cpu-standard` (step 2) and 13.5 for `cpu-lean` (step 3). It is the only field the B-100 constants are computed from. When it is `null` (cgroup v1, or the `llm` container's `/proc/1/status` or `memory.stat` could not be read in any sample), the run cannot set a threshold: fix the read and run again. `resources.samples_without_llm_pages` counts the samples where those reads failed while `llm` ran: `P` leaves them out, like a peak between two samples, and the comparison warns.
- The cgroup `memory.peak` values are **not** added to `P`. Each one is the maximum since its container started (the knowledge store loading its four models and indexing the corpus included), the maxima of different containers happen at different moments, and they count all page cache: their sum overstates what the stack ever used at once and would push both thresholds up. They check the sampling instead. `run-eval.py` reads them, with each container's `memory.stat`, just before the first scored question and again at the end. For each container whose `memory.peak` rose during the questions, `resources.unsampled_peak_excess_bytes` holds how far that `memory.peak`, less the container's inactive page cache at the end, went above its `docker stats` peak. That is the accounting `docker stats` uses, so page cache that stays put cancels out and what is left is a spike that fell between two samples. It takes the page cache at the end for the page cache at the peak, so a container that reads many new files after its peak can hide a spike of up to that size, and one whose page cache shrinks after its peak (memory pressure drops it first) shows an excess that is no spike. If one value is above 0.5 GiB (the comparison prints a warning), repeat the run with `--sample-interval 2`. If the excess stays, compare that container's `inactive_file` at the first question (`resources.at_questions_start.container_memory_stat`) with the one at the end: an excess no larger than the drop may be page cache the kernel let go; otherwise add it to `P`. A `null` value means the check was not made for that container: its `memory.peak` at the first question or at the end, or its `memory.stat`, could not be read (cgroup v1, a kernel older than 5.19, which has no `memory.peak`, or a container that was not running). The comparison names those containers.
- Starting the stack is not in `P`, since sampling starts with the run. Step 4 covers it: the stack starts with exactly the threshold, and `resources.container_oom_kills` and `resources.container_restarts` must both add up to 0 at the end. A `null` entry is a read that failed: it fails the check, and the comparison leaves the row empty and names the container. Restarts count because a container restarted after an out-of-memory kill gets a new cgroup, whose `oom_kill` counter starts from 0 again.
- Option B stays only if, against the `cpu-standard` run on the same machine and test set version, all of the following hold:
  - the two-reviewer answer-correct rate and the source-correct rate are each within 5 points;
  - every question ends with an answer;
  - the run at the threshold (step 4) has no OOM kill, no container restart and less than 256 MiB of swap growth (`resources.docker_host_swap_growth_bytes`: the swap peak from the first scored question on, minus the swap in use at that moment);
  - the run at the threshold keeps at least 90% of step 3's generation speed in the stack (`summary.llm.generation_tps`), and its median total time (`summary.total_s.median`) is at most 115% of step 3's. This catches what the other checks cannot: when memory runs short, the kernel drops model pages and reads them again from disk, which kills nothing and swaps nothing but makes every answer slower. Both margins are planning values, to revisit after the first runs.

  Otherwise `cpu-lean` becomes "not supported" too (`CPU_LEAN_SUPPORTED = False`), and the single threshold is the `cpu-standard` one.
- Option A comes back only if the containers other than `llm` need 3.5 GiB or less: their `docker stats` peaks (`resources.container_peak_mem_bytes`) added up, which can only overstate what they used at once. That is plausible after B-96 removes torch from MAS and the knowledge store. Then an 8 GB machine (about 7.6 GiB for Docker) could hold a 2 GiB model server, and the 1.7B model must pass the same quality rule against the 4B.
- When the rule moves a threshold, update this ADR (status Accepted, with the measured numbers and the files in `benchmarks/`) and the constants in `installer/profiles.py` (`CPU_STANDARD_MIN_GIB`, `CPU_LEAN_MIN_GIB`, `CPU_LEAN_SUPPORTED`) in the same change.

### First measurements (development laptop, not the reference machine)

Run on 2026-10-06 on the development laptop: AMD Ryzen AI 9 HX 370 (12 cores, AVX2), 64 GB LPDDR5-7500, Docker Desktop on WSL2 with 31 GiB, llama-server b11382, Qwen3-4B-Instruct-2507 Q4_K_M. Docker had far more memory than the thresholds, so no step ran under memory pressure, and step 4 was not run: giving Docker exactly the threshold means changing the WSL memory setting of the machine. These numbers do not replace the reference-machine run; they show where it is likely to land.

| | Step 2: `cpu-standard`, 100 questions | Step 3: `cpu-lean` (option B), first 30 questions |
|---|---|---|
| Report | `benchmarks/eval-laptop-cpu-standard-2026-10-06.json` | `benchmarks/eval-laptop-cpu-lean-2026-10-06.json` |
| Answers correct (automatic) | 93 / 100 (on the same 30 questions: 28) | 29 / 30 |
| Median total time | 18.2 s (same 30 questions: 17.7 s) | 33.2 s, 1.87 times step 2 |
| llama-server prompt / generation speed | 109 / 11.4 tokens/s | 48 / 9.0 tokens/s |
| `P` (`resources.stack_peak_mem_bytes`) | 8.34 GiB | 6.21 GiB |
| Threshold from the decision rule (`P` + 2.0 GiB, rounded up) | **10.5 GiB** | 8.5 GiB |
| OOM kills, restarts, swap growth | 0, 0, 0 | 0, 0, 0 |
| Largest unsampled spike | 6.3 MiB | 5.3 MiB |

`llama-bench` on the same machine (`benchmarks/cpu-laptop-2026-10-06.json`, 12 threads) explains step 3: with a q8_0 V cache, prompt processing at 2,048 tokens falls from 141 to 53 tokens/s, and from 80 to 13 tokens/s with 4,096 tokens already in the context. Prompt processing is most of each answer's time on the CPU, so option B cannot meet the step-4 timing condition (at least 90% of step 3's generation speed and a median time within 115%) against `cpu-standard`.

On the development laptop, the rule gave 10.5 GiB for `cpu-standard` and option B failed the timing condition. The B-91 reference-machine run below also rejects option B; the laptop figures remain historical and are not used for the final thresholds.

The same `llama-bench` run measured Q5_K_M reading prompts faster than Q4_K_M on this processor (201 against 141 tokens/s at 2,048 tokens) and writing slightly slower (20.6 against 24.1 tokens/s); since prompt reading dominates, Q5_K_M may be both faster and more accurate here, and deserves a step-2 run of its own (B-102).

### B-91 reference-machine measurements (2026-12-17–18)

The CPU was an AMD Ryzen 5 7535HS (6 physical cores, AVX2) on Fedora 44. The host had 14.93 GiB available to Docker, so `cpu-standard` was explicitly forced; this is a 16 GB-class laptop, not a host with a full 16 GiB available to Docker. The GGUF SHA-256 was `3605803b982c…`, llama.cpp build `b11382`, and all evals used the same 100-question test set (version 1.0.0). Automatic scores are not the required two-reviewer answer review; all manual reviews remain pending.

| Run and report | Docker memory | Results | `P` and derived threshold | Median / generation | Swap growth; OOMs / restarts |
|---|---:|---|---:|---:|---|
| `cpu-standard`, [eval-cpu16-standard-2026-12-18.json](../../benchmarks/eval-cpu16-standard-2026-12-18.json) | 14.93 GiB | 100/100; automatic answer 96%, source 98.9% | 6.224 / **8.5 GiB** | 21.239 s / 13.96 t/s | 5.47 GiB; 0 / 0 |
| Option B `cpu-lean`, [eval-cpu16-lean-2026-12-18.json](../../benchmarks/eval-cpu16-lean-2026-12-18.json) | 14.93 GiB | 100/100; automatic answer 94%, source 100% | 5.698 / **8.0 GiB** | 33.465 s / 13.04 t/s | 51 MiB; 0 / 0 |
| Option B at threshold, [eval-cpu16-lean-at-threshold-rerun-2026-12-18.json](../../benchmarks/eval-cpu16-lean-at-threshold-rerun-2026-12-18.json) | 7.999992 GiB (Linux VM) | 100/100; automatic answer 95%, source 100% | 6.454 / 8.5 GiB | 35.475 s / 10.69 t/s (82% of step 3); median is 106% of step 3 | 107 MiB; 0 / 0 |

The threshold run passed the no-OOM, no-restart and under-256-MiB swap checks, and its median time was within 115% of step 3. It failed the generation-speed requirement (at least 90%). The decision rule therefore rejects option B, independent of the pending human review; `CPU_LEAN_SUPPORTED` is false and the single supported floor is the `cpu-standard` threshold, 8.5 GiB. The threshold run was inside a Fedora VM on the same physical CPU; its virtual disk was reported as HDD, though the qcow2 file was stored on the host NVMe. The host's swap was full at the end of the run; the eval report measures guest swap, so host-side pressure may have reduced throughput. Keep option B disabled unless a clean repeat at the threshold meets the timing rule.

The full llama-bench matrix is in [cpu16-2026-12-17.json](../../benchmarks/cpu16-2026-12-17.json): 96/96 rows across two models. It used the resumable per-case runner, so each row ran in its own container; it is not one uninterrupted matrix run. The GPU comparison report [eval-laptop-gpu-8g-2026-10-06.json](../../benchmarks/eval-laptop-gpu-8g-2026-10-06.json) records 1.96 GiB of swap in use at peak (about 2 GiB).

## Consequences

**Pros**

- One model on every CPU profile: the test set, the B-98 answer contract and the reviewers' work cover every CPU user.
- The supported CPU floor is based on measured concurrent stack use plus the specified 2 GiB headroom.
- Small machines learn they are not supported before a 25 GB download, not after.
- The decision follows the memory Docker really has, which also catches Windows machines whose WSL limit is too low.

**Cons / accepted risks**

- 8 GiB Docker budgets and 16 GB Windows machines with default WSL settings are not supported.
- Option B is not selected automatically: its measured generation speed missed the required margin, and two-reviewer answer review is still pending.
- A 4,096-token context leaves less room for the answer and for MAS aggregation of several agents; the clients shrink the answer budget instead of failing.
- The development laptop and threshold VM differ in available RAM and virtual-disk presentation; the threshold speed result may include host-side swap pressure.

## Alternatives considered

- **Option A, a 1.5B to 1.7B model:** rejected for now, see above.
- **A 4,096 context with an f16 KV cache:** saves 0.56 GiB instead of 0.83 GiB. Kept as the fallback if q8_0 fails the quality rule but the memory rule passes with f16; it needs its own run.
- **Swap as the safety net:** rejected. The containers have `memswap_limit` equal to `mem_limit` on purpose (B-88): a container that swaps makes every answer crawl instead of failing clearly.
- **Dropping loki, promtail, tempo and prometheus on `cpu-lean`:** possible extra saving, not measured. The admin logs, metrics and traces pages would be empty. To weigh once the per-container peaks exist.

## References

- llama.cpp server options (`--cache-type-k`, `--cache-type-v`, `--flash-attn`, `--cache-ram`, `--ctx-size`): https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md
- llama-bench: https://github.com/ggml-org/llama.cpp/blob/master/tools/llama-bench/README.md
- WSL memory default (50% of the Windows RAM) and `.wslconfig`: https://learn.microsoft.com/en-us/windows/wsl/wsl-config
- Model files and sizes: https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF, https://huggingface.co/unsloth/Qwen3-1.7B-GGUF, https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF
