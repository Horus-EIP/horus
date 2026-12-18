from __future__ import annotations

import sys
from dataclasses import dataclass, field

from common import EXIT_PROFILE_UNKNOWN, InstallError
from images import IMAGE_ENV_KEYS, flavor_for
from model_manager import MODEL_ENV_KEYS

MEASURED = "measured"

DERIVED = "derived"

LOW_RAM_ADR = "docs/adr/ADR-006-low-ram-machines.md"

THRESHOLDS_BASIS = (
    f"measured by B-91; see {LOW_RAM_ADR}"
)

CPU_STANDARD_MIN_GIB = 8.5

CPU_LEAN_MIN_GIB = 8.5

CPU_LEAN_SUPPORTED = False

NOT_SUPPORTED = "not-supported"

DOCKER_BASIS = "docker"

RAM_BASIS = "ram"

UNKNOWN_BASIS = "unknown"

MIN_USABLE_VRAM_GIB = 6.0

MIN_VLLM_COMPUTE_CAPABILITY = (7, 5)

MIN_FLASH_ATTENTION_COMPUTE_CAPABILITY = (8, 0)

ATTENTION_BACKEND_KEY = "VLLM_ATTENTION_CONFIG_BACKEND"

TRITON_ATTENTION = "TRITON_ATTN"

AUTOMATIC_ATTENTION = "auto"

VRAM_BANDS: tuple[tuple[float, float, str], ...] = (
    (6.0, 10.0, "gpu-8g"),
    (10.0, 17.0, "gpu-16g"),
    (17.0, 25.0, "gpu-24g"),
    (25.0, float("inf"), "gpu-large"),
)

VRAM_HEADROOM_NOTE = (
    "The VRAM band is wider than the card class it is named for on purpose: a "
    "card reports a little less than the number on its box, so each band runs "
    "up to the sticker size of the next class."
)


def _vram_trigger(profile_name: str) -> str:
    for low, high, name in VRAM_BANDS:
        if name != profile_name:
            continue
        if high == float("inf"):
            return f"CUDA usable from Docker, {low:.1f} GiB of VRAM or more."
        return f"CUDA usable from Docker, at least {low:.1f} GiB and under {high:.1f} GiB of VRAM."
    return "CUDA usable from Docker."


@dataclass(frozen=True)
class Setting:
    value: str
    provenance: str
    why: str


@dataclass(frozen=True)
class Profile:
    name: str
    trigger: str
    runs_vllm: bool
    summary: str
    settings: dict[str, Setting]
    notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def confidence(self) -> str:
        provs = {s.provenance for s in self.settings.values()}
        return MEASURED if provs == {MEASURED} else DERIVED


_ROUTER_MODEL = "Qwen/Qwen2.5-1.5B-Instruct"
_WORKER_MODEL = "Qwen/Qwen3-4B-Instruct-2507"

_N_RESULTS = Setting(
    "10",
    MEASURED,
    "Retrieval breadth. Raising 4 -> 10 is what stopped the worker inventing "
    "figures on the demo corpus; it quoted the real number instead. That was "
    "measured with whole documents; results are now passages of at most 1,000 "
    "characters, and ten of them, about 10,600 characters with their source "
    "lines, fit whole under the agent's 12,000-character context cap.",
)

_SERVED_NAME = "qwen3-4b"

GPU_MODEL_SERVER = "vllm"

CPU_MODEL_SERVER = "llm"

CPU_MODEL_SERVER_PORT = 8080

CPU_MODEL_SERVER_URL = f"http://{CPU_MODEL_SERVER}:{CPU_MODEL_SERVER_PORT}/v1"

CPU_CONTEXT_TOKENS = 8192

LEAN_CONTEXT_TOKENS = 4096

GGUF_BYTES = 2_497_281_120

_KNOWLEDGE_STORE_MEMORY = "6g"

_CPU_MAS_MEMORY = "3g"

_CPU_AGENT_MEMORY = "4g"

_CPU_MODEL_SERVER_MEMORY = "6g"

_LEAN_MODEL_SERVER_MEMORY = "5g"


def _no_swap_why(swap_key: str) -> str:
    return (
        f"Compose gives the swap limit the same value unless {swap_key} is "
        "set, so the container never swaps: past its limit it is killed and "
        "restarted instead of pushing the whole host into swap."
    )


def _memory_settings() -> dict[str, Setting]:
    return {
        "MAS_MEM_LIMIT": Setting(
            _CPU_MAS_MEMORY,
            DERIVED,
            "MAS holds no model on the CPU: routing and aggregation run in "
            "llama-server, and a CPU MAS image has no torch or transformers. "
            "What is left is Python and the 90 MB MiniLM embedder on ONNX "
            "Runtime. 3g is about twice the 1 to 1.5 GB estimated when the "
            "image still had torch, so it is on the generous side now. MAS "
            "logs its peak RSS on every 'Completed task' line; read it before "
            "going lower. " + _no_swap_why("MAS_MEMSWAP_LIMIT"),
        ),
        "AGENT_MEM_LIMIT": Setting(
            _CPU_AGENT_MEMORY,
            DERIVED,
            "The agent holds no decision model on the CPU: it calls "
            "llama-server, and a CPU agent image has no torch or transformers. "
            "What is left is Python, LangChain and spaCy en_core_web_sm. 4g was "
            "sized for torch, transformers and the ReAct summarize tool's "
            "distilbart-cnn-12-6 (about 1.2 GB in fp32), which a CPU image can "
            "no longer load, so it is generous now. The agent logs its peak RSS "
            "on every 'Task processed' line. " + _no_swap_why("AGENT_MEMSWAP_LIMIT"),
        ),
        "KNOWLEDGE_STORE_MEM_LIMIT": Setting(
            _KNOWLEDGE_STORE_MEMORY,
            DERIVED,
            "On the CPU the knowledge store holds the BGE base embedder on ONNX "
            "Runtime (about 110 million parameters, 0.44 GB in fp32), spaCy "
            "en_core_web_sm, Chroma and the working set of an ingestion. 6g was "
            "sized for the GPU image's extras too, en_core_web_trf, t5-small "
            "and distilbart-cnn-6-6 with torch, about 2.1 GB of weights, which "
            "a CPU image does not install. Not measured. "
            + _no_swap_why("KNOWLEDGE_STORE_MEMSWAP_LIMIT"),
        ),
        "LLM_SERVER_MEM_LIMIT": Setting(
            _CPU_MODEL_SERVER_MEMORY,
            DERIVED,
            f"llama-server holds the Q4_K_M weights ({GGUF_BYTES:,} bytes, "
            "2.3 GiB, memory-mapped), the KV cache of 8,192 tokens in f16 (36 "
            "layers x 8 KV heads x 128 x 2 for K and V x 2 bytes x 8,192 = "
            "1.1 GiB) and a few hundred MB of compute buffers: about 4 GiB. "
            "--cache-ram lets its prompt cache take up to 1 GiB more, which "
            "leaves about 1 GiB of margin under 6g. Arithmetic, not a "
            "measurement. " + _no_swap_why("LLM_SERVER_MEMSWAP_LIMIT"),
        ),
    }


THREAD_KEYS: tuple[str, ...] = (
    "LLM_SERVER_THREADS",
    "LLM_TORCH_INTRAOP_THREADS",
    "AGENT_TORCH_INTRAOP_THREADS",
)

TORCH_THREADS_WITHOUT_A_MODEL = 1

PHYSICAL_CORES_FALLBACK = 4


def physical_cores(probe: dict | None) -> tuple[int, str]:
    cpu = (probe or {}).get("cpu") or {}
    count = cpu.get("physical_cores")
    if not isinstance(count, int) or isinstance(count, bool) or count < 1:
        return PHYSICAL_CORES_FALLBACK, (
            f"the core count could not be read, so {PHYSICAL_CORES_FALLBACK} "
            "physical cores are assumed"
        )
    if cpu.get("count_is_logical_fallback"):
        return max(1, count // 2), (
            f"only the logical count ({count}) could be read, so half of it is "
            "assumed to be physical"
        )
    return count, f"{count} physical cores detected"


def _thread_settings(probe: dict | None) -> dict[str, Setting]:
    cores, basis = physical_cores(probe)
    return {
        "LLM_SERVER_THREADS": Setting(
            str(cores),
            DERIVED,
            f"llama-server's generation threads: all {cores} physical cores "
            f"({basis}). It is the only process that generates on this "
            "machine: MAS and the agent wait on its HTTP answer, and the "
            "knowledge store embeds the question before generation starts. "
            "Generation is bound by memory bandwidth, so hyperthreads add "
            "nothing to it and stay free for the MAS event loop, the knowledge "
            "store and the databases. llama.cpp's own default is the physical "
            "core count too. Not benchmarked; B-91 compares thread counts.",
        ),
        "LLM_TORCH_INTRAOP_THREADS": Setting(
            str(TORCH_THREADS_WITHOUT_A_MODEL),
            DERIVED,
            "MAS loads no model in-process on the CPU, and a CPU MAS image has "
            "no torch. The name is historical: MAS's MiniLM embedder, which "
            "runs on ONNX Runtime for the router and skill matching, takes this "
            "as its thread count unless MAS_EMBED_THREADS is set. It embeds "
            "short texts outside generation, so one thread is enough and never "
            "competes with llama-server.",
        ),
        "AGENT_TORCH_INTRAOP_THREADS": Setting(
            str(TORCH_THREADS_WITHOUT_A_MODEL),
            DERIVED,
            "The agent loads no decision model on the CPU and a CPU agent image "
            "has no torch, so nothing reads this today: every answer comes "
            "from llama-server. One thread, so an agent image that brings "
            "torch back still never competes with llama-server.",
        ),
    }


SERVER_KEYS: tuple[str, ...] = (
    "LLM_SERVER_CACHE_TYPE_K",
    "LLM_SERVER_CACHE_TYPE_V",
    "LLM_SERVER_FLASH_ATTN",
    "LLM_SERVER_CACHE_RAM_MIB",
)


def _standard_server_settings() -> dict[str, Setting]:
    return {
        "LLM_SERVER_CACHE_TYPE_K": Setting(
            "f16",
            DERIVED,
            "llama-server keeps the keys of its KV cache in f16, its own default "
            "and the plan's first choice: 1.13 GiB for 8,192 tokens. q8_0 would "
            "halve that at a cost in answer quality the test set has not measured.",
        ),
        "LLM_SERVER_CACHE_TYPE_V": Setting(
            "f16",
            DERIVED,
            "The values of the KV cache, in f16 like the keys.",
        ),
        "LLM_SERVER_FLASH_ATTN": Setting(
            "auto",
            DERIVED,
            "llama-server's default: flash attention wherever the CPU backend "
            "supports it. An f16 cache does not need it.",
        ),
        "LLM_SERVER_CACHE_RAM_MIB": Setting(
            "1024",
            DERIVED,
            "Caps llama-server's prompt cache at 1 GiB instead of its 8 GiB "
            "default. The cache lets a request that starts like an earlier one "
            "skip re-reading that start.",
        ),
    }


def _lean_server_settings() -> dict[str, Setting]:
    return {
        "LLM_VLLM_MAX_MODEL_LEN": Setting(
            str(LEAN_CONTEXT_TOKENS),
            DERIVED,
            "Half the cpu-standard context (ADR-006 option B), so the KV cache "
            "halves too. It still holds the 6,000-character retrieval cap, about "
            "2,000 tokens, with room for the answer: both clients size the answer "
            "to the room left. Compose passes the same value to llama-server's "
            "--ctx-size.",
        ),
        "LLM_SERVER_CACHE_TYPE_K": Setting(
            "q8_0",
            DERIVED,
            "q8_0 stores 32 values in 34 bytes instead of 64. With the 4,096 "
            "context the KV cache is 36 layers x 8 KV heads x 128 x 2 x 1.0625 "
            "bytes x 4,096 = 0.30 GiB, against 1.13 GiB for cpu-standard. What "
            "it costs in answer quality is what the ADR-006 decision rule "
            "measures on the test set.",
        ),
        "LLM_SERVER_CACHE_TYPE_V": Setting(
            "q8_0",
            DERIVED,
            "The values of the KV cache, in q8_0 like the keys.",
        ),
        "LLM_SERVER_FLASH_ATTN": Setting(
            "on",
            DERIVED,
            "llama-server needs flash attention to quantize the V cache, so it is "
            "asked for explicitly instead of left to 'auto'.",
        ),
        "LLM_SERVER_CACHE_RAM_MIB": Setting(
            "256",
            DERIVED,
            "A 256 MiB prompt cache instead of 1 GiB: 0.75 GiB less, at the cost "
            "of re-reading more prompt starts.",
        ),
        "LLM_SERVER_MEM_LIMIT": Setting(
            _LEAN_MODEL_SERVER_MEMORY,
            DERIVED,
            f"llama-server holds the Q4_K_M weights ({GGUF_BYTES:,} bytes, 2.33 "
            "GiB, memory-mapped), the 0.30 GiB q8_0 KV cache, about 0.5 GiB of "
            "compute buffers and up to 0.25 GiB of prompt cache: 3.38 GiB, which "
            "leaves about 1.6 GiB of margin under 5g. Arithmetic, not a "
            "measurement. " + _no_swap_why("LLM_SERVER_MEMSWAP_LIMIT"),
        ),
    }


def _vllm_common() -> dict[str, Setting]:
    return {
        "LLM_BACKEND": Setting(
            "vllm",
            MEASURED,
            "Generation goes to the vllm container's OpenAI API. There is no "
            "fallback: if vllm is down, chat returns HTTP 500.",
        ),
        "LLM_VLLM_URL": Setting(
            "http://vllm:8000/v1",
            MEASURED,
            "In-network address of the vllm service. The code default points at "
            "the host instead, which is wrong inside Compose.",
        ),
        "LLM_VLLM_MODEL": Setting(
            _SERVED_NAME,
            MEASURED,
            "Must equal VLLM_SERVED_MODEL_NAME or MAS requests a model the server does not host.",
        ),
        "VLLM_SERVED_MODEL_NAME": Setting(
            _SERVED_NAME,
            MEASURED,
            "The --served-model-name the vllm container advertises.",
        ),
        "LLM_FORCE_CPU": Setting(
            "0",
            MEASURED,
            "Let the MAS router use CUDA when the container sees a card.",
        ),
        "MODEL_DEVICE": Setting(
            "auto",
            MEASURED,
            "Agent picks CUDA inside the container when it is visible.",
        ),
        "LLM_MODEL_ID": Setting(
            _ROUTER_MODEL,
            MEASURED,
            "MAS only routes and decomposes, so it keeps the 1.5B model.",
        ),
        "MODEL_NAME": Setting(
            _WORKER_MODEL,
            MEASURED,
            "Agent worker model. With LLM_BACKEND=vllm this is the in-process "
            "fallback identity; generation itself happens in vllm.",
        ),
        "TASK_TIMEOUT": Setting(
            "1800",
            MEASURED,
            "Wall-clock cap on a RUNNING task in MAS. Generous; the binding "
            "limit on a single answer is REACT_TIMEOUT_SECONDS below.",
        ),
        "REACT_TIMEOUT_SECONDS": Setting(
            "120",
            MEASURED,
            "What actually bounds one chat answer. 120s is the code's GPU "
            "default and the value the shipping stack runs with.",
        ),
        "KNOWLEDGE_STORE_N_RESULTS": _N_RESULTS,
    }


def compute_capability(probe: dict | None) -> tuple[int, int] | None:
    """Read the compute capability of the chosen GPU from a hardware probe.

    Args:
        probe: The hardware probe, or None when there is none.

    Returns:
        ``(major, minor)``, or None when the probe has no readable value.
    """
    value = ((probe or {}).get("gpu") or {}).get("compute_capability")
    if not isinstance(value, str):
        return None
    major, dot, minor = value.strip().partition(".")
    if not (dot and major.isdigit() and minor.isdigit()):
        return None
    return int(major), int(minor)


def capability_label(capability: tuple[int, int]) -> str:
    """Format a compute capability the way nvidia-smi prints it.

    Args:
        capability: ``(major, minor)``, for example ``(7, 5)``.

    Returns:
        The label, for example ``"7.5"``.
    """
    return f"{capability[0]}.{capability[1]}"


def gpu_too_old_for_vllm(probe: dict | None) -> bool:
    """Tell whether the GPU is older than the vLLM image supports.

    Args:
        probe: The hardware probe, or None when there is none.

    Returns:
        True when the compute capability is known and under 7.5.
    """
    capability = compute_capability(probe)
    return capability is not None and capability < MIN_VLLM_COMPUTE_CAPABILITY


def _attention_settings(probe: dict | None) -> dict[str, Setting]:
    """Choose the vLLM attention backend for the GPU in the probe.

    Args:
        probe: The hardware probe, or None when there is none.

    Returns:
        The ``VLLM_ATTENTION_CONFIG_BACKEND`` setting: ``TRITON_ATTN`` under
        compute capability 8.0, ``auto`` otherwise or when it is unknown.
    """
    capability = compute_capability(probe)
    if capability is not None and capability < MIN_FLASH_ATTENTION_COMPUTE_CAPABILITY:
        return {
            ATTENTION_BACKEND_KEY: Setting(
                TRITON_ATTENTION,
                DERIVED,
                f"The card reports compute capability {capability_label(capability)}. "
                "FlashAttention 2 needs "
                f"{capability_label(MIN_FLASH_ATTENTION_COMPUTE_CAPABILITY)} or newer, "
                "so vLLM would fall back to FlashInfer, whose prefill kernel fails on "
                "this card: every request then gets an HTTP 500. The Triton backend "
                "answers on an RTX 2080 Ti (7.5). Not benchmarked.",
            )
        }
    unknown = " The compute capability of the card could not be read." if capability is None else ""
    return {
        ATTENTION_BACKEND_KEY: Setting(
            AUTOMATIC_ATTENTION,
            MEASURED,
            "vLLM chooses the attention backend itself. On compute capability "
            f"{capability_label(MIN_FLASH_ATTENTION_COMPUTE_CAPABILITY)} or newer "
            "it picks FlashAttention, which is what the measured gpu-8g run used." + unknown,
        )
    }


def _cpu_common() -> dict[str, Setting]:
    return {
        "LLM_BACKEND": Setting(
            "vllm",
            DERIVED,
            "The OpenAI-compatible client mode of MAS and the agent; 'vllm' is "
            "its historical name. On the CPU the server behind it is "
            "llama-server in the llm container, one process for the router "
            "and every agent, so neither service loads or downloads a model "
            "of its own. There is no fallback: if llm is down, chat fails.",
        ),
        "LLM_VLLM_URL": Setting(
            CPU_MODEL_SERVER_URL,
            DERIVED,
            "In-network address of the llm service. Its port is not published "
            "to the host: only the containers on horus-net reach it, which is "
            "why it runs without an API key.",
        ),
        "LLM_VLLM_MODEL": Setting(
            _SERVED_NAME,
            DERIVED,
            "The name llama-server answers to. Compose passes this same value "
            "to its --alias, so the two cannot drift apart.",
        ),
        "LLM_VLLM_MAX_MODEL_LEN": Setting(
            str(CPU_CONTEXT_TOKENS),
            DERIVED,
            "The context both clients fit their prompt and answer into. "
            "Compose passes the same value to llama-server's --ctx-size, which "
            "otherwise takes the model's own 262,144 tokens and a KV cache far "
            "larger than this machine's RAM.",
        ),
        "LLM_VLLM_TIMEOUT": Setting(
            "900",
            DERIVED,
            "Seconds MAS and the agent wait on one call to llama-server. It "
            "answers one request at a time and queues the others, so a call "
            "can wait behind a whole answer before its own prompt is read. The "
            "GPU profiles keep the code default of 120. Not timed on a "
            "CPU-only host.",
        ),
        "LLM_FORCE_CPU": Setting(
            "1",
            MEASURED,
            "No CUDA to find; say so instead of letting an image with torch "
            "probe for it and fail. A CPU MAS image has no torch at all.",
        ),
        "MODEL_DEVICE": Setting("cpu", MEASURED, "Same, for the agent worker."),
        "KNOWLEDGE_STORE_EMBED_DEVICE": Setting(
            "cpu",
            MEASURED,
            "There is no GPU for the BGE embedder either.",
        ),
        "TASK_TIMEOUT": Setting(
            "3600",
            DERIVED,
            "CPU generation is roughly an order of magnitude slower. At the GPU "
            "default MAS cancels the task mid-answer and chat hangs on 'loading'. "
            "The doubling of the 1800s GPU value is reasoning, not fitted to a "
            "measured CPU run.",
        ),
        "REACT_TIMEOUT_SECONDS": Setting(
            "1800",
            DERIVED,
            "The real per-answer limit. On expiry the user gets 'The model took "
            "too long to respond.' as a COMPLETED task, so a low value looks "
            "like a bad answer rather than a timeout. 1800s is a guess with a "
            "wide margin: the code's own device-aware CPU default is 900s, and "
            "neither number has been timed on a CPU-only host.",
        ),
        "KNOWLEDGE_STORE_N_RESULTS": Setting(
            "5",
            DERIVED,
            "Each result is a passage of at most 1,000 characters, shown with a "
            "source line of its document title: about 1,060 characters each. "
            "Five is the most that fit whole under AGENT_MAX_CONTEXT_CHARS=6000 "
            "(about 5,300 characters), so the prompt keeps the size B-89 chose "
            "while it draws on up to five places, often in different documents, "
            "instead of the first two whole documents. Six would have the cap cut "
            "the last one. Check answer quality on the test set before trusting "
            "this value.",
        ),
        "AGENT_MAX_CONTEXT_CHARS": Setting(
            "6000",
            DERIVED,
            "Half the 12,000-character default: about 1,500 to 2,000 tokens of "
            "retrieved text instead of 3,000 to 4,000. On a CPU the whole "
            "prompt is read before the first word of the answer, so this "
            "halves the retrieved part of that wait. It holds the five passages "
            "of KNOWLEDGE_STORE_N_RESULTS whole and only cuts when long titles "
            "make their source lines longer. Not measured yet.",
        ),
        "AGENT_STREAM_TOKENS": Setting(
            "1",
            DERIVED,
            "Shows the answer in the chat while it is written, so a CPU answer "
            "that takes minutes shows text long before it ends. The first 500 "
            "characters are held back and checked for a self-correction "
            "spiral before anything is shown. The chat's live preview has "
            "unit tests but has not been watched in a browser on a CPU host.",
        ),
        **_memory_settings(),
        **_standard_server_settings(),
    }


PROFILES: dict[str, Profile] = {}


def _add(p: Profile) -> None:
    PROFILES[p.name] = p


def _cpu_memory_note(llm_ceiling: str, llm_use: str) -> str:
    return (
        f"The memory ceilings (MAS 3g, agent 4g, knowledge store 6g, llm "
        f"{llm_ceiling}) are ceilings, not a budget: they add up to more than "
        "the machine has. They stop one runaway container from pushing the "
        f"host into swap. Expected use is lower: about {llm_use} for llm, 2 to "
        "3 GB for the knowledge store and 1 to 1.5 GB each for MAS and the "
        "agent, by estimates made when those three images still had torch, "
        "which the CPU images no longer install."
    )


def cpu_floor_gib() -> float:
    return CPU_LEAN_MIN_GIB if CPU_LEAN_SUPPORTED else CPU_STANDARD_MIN_GIB


def _lean_trigger() -> str:
    if not CPU_LEAN_SUPPORTED:
        return (
            f"Never chosen by the installer: CPU_LEAN_SUPPORTED is off, so a "
            f"machine under {CPU_STANDARD_MIN_GIB:.1f} GiB of memory for Docker "
            "is not supported. --profile cpu-lean still forces it."
        )
    return (
        f"No CUDA usable from Docker, at least {CPU_LEAN_MIN_GIB:.1f} and under "
        f"{CPU_STANDARD_MIN_GIB:.1f} GiB of memory for Docker."
    )


_add(
    Profile(
        name="cpu-lean",
        trigger=_lean_trigger(),
        runs_vllm=False,
        summary="Experimental q8_0 variant. Not selected automatically: B-91 measured "
        "generation speed below the supported margin.",
        settings={**_cpu_common(), **_lean_server_settings()},
        notes=(
            "ADR-006 option B: the same llama-server and Qwen3-4B-Instruct-2507 "
            "Q4_K_M as cpu-standard, with --ctx-size 4096, a q8_0 KV cache, flash "
            "attention on and a 256 MiB prompt cache. llm needs about 3.4 GiB "
            "instead of about 5, and answers come from the same model.",
            f"The thresholds are {THRESHOLDS_BASIS}. B-91 found that option B "
            "delivered only 82% of the lean run's generation speed at its threshold, "
            "below the required 90%; this profile is not supported and is available "
            "only when explicitly forced for experiments.",
            f"Under {cpu_floor_gib():.1f} GiB of memory for Docker the installer "
            "stops before any large download and says why: no profile fits.",
            "A first run of the CPU profiles is recorded in "
            f"benchmarks/cpu-laptop-2026-10-06.json and {LOW_RAM_ADR}: a "
            "development laptop with 64 GB of RAM, on its CPU. The whole stack "
            "peaked at 8.34 GiB on cpu-standard and 6.21 GiB on cpu-lean, which "
            "the ADR's decision rule turns into 10.5 and 8.5 GiB. On the first 30 "
            "questions of that run cpu-lean answered in a median of 33.2 s, 1.87 times "
            "cpu-standard, and failed the ADR's timing condition. The B-91 reference "
            "run confirmed the timing failure at the 8.0 GiB threshold; cpu-lean is "
            "therefore unsupported. The measured cpu-standard floor is "
            f"{CPU_STANDARD_MIN_GIB:.1f} GiB. The timeouts and thread counts are still "
            "reasoned, not fitted - if this profile behaves oddly, suspect those "
            "numbers before you suspect a bug.",
            _cpu_memory_note(_LEAN_MODEL_SERVER_MEMORY, "3.4 GiB"),
        ),
    )
)

_add(
    Profile(
        name="cpu-standard",
        trigger=f"No CUDA usable from Docker, {CPU_STANDARD_MIN_GIB:.1f} GiB of memory "
        "for Docker or more.",
        runs_vllm=False,
        summary="Qwen3-4B Q4_K_M on llama-server: one model for MAS and every agent.",
        settings=_cpu_common(),
        notes=(
            "One llama-server process (the llm service) serves "
            "Qwen3-4B-Instruct-2507 Q4_K_M to MAS and every agent. MAS and the "
            "agent load no model in-process and download none.",
            "Before llama-server, this profile ran a 1.5B router in MAS and the 4B "
            "worker in bf16 in the agent, both with Transformers. MEASURED "
            "2026-09-01 that way, on a 12-core laptop CPU with 64 GB of RAM: one "
            "grounded question took 14m 14s end to end and the answer was WRONG - "
            "the anti-spiral guard fired instead of an answer. Retrieval was fine "
            "and everything else passed. The same machine answers in about 4 "
            "seconds on its GPU.",
            "llama-server was first timed on the CPU of a development laptop on "
            f"2026-10-06 ({LOW_RAM_ADR}): a median of 18.2 s per answer over "
            "the 100-question test set, 93 of 100 answers correct. On the B-91 "
            "reference laptop, cpu-standard measured a 21.239 s median and 13.96 "
            "tokens/s generation speed; see the reports in benchmarks/ and ADR-006.",
            "The timeouts are still DERIVED, not fitted - but the 1800s ReAct "
            "budget was at least shown to be generous rather than tight: the slow "
            "run finished well inside it and was not truncated.",
            _cpu_memory_note(_CPU_MODEL_SERVER_MEMORY, "4 GiB"),
        ),
    )
)

_add(
    Profile(
        name="gpu-8g",
        trigger=_vram_trigger("gpu-8g"),
        runs_vllm=True,
        summary="The tuned 8 GB laptop configuration. The one that has actually been run.",
        settings={
            **_vllm_common(),
            "VLLM_MAX_MODEL_LEN": Setting(
                "8192",
                MEASURED,
                "Longest context that leaves room for a KV cache on an 8 GB card.",
            ),
            "VLLM_GPU_MEMORY_UTILIZATION": Setting(
                "0.70",
                MEASURED,
                "0.70, not higher: the other three services also request the card, "
                "and vLLM reserving more triggers OOM at load time.",
            ),
            "KNOWLEDGE_STORE_EMBED_DEVICE": Setting(
                "cpu",
                MEASURED,
                "Keeps the BGE embedder OFF the shared card. When it ran on torch "
                "on the GPU, its ingestion bursts paged out the 4B model and "
                "generation stalled afterwards - this was measured, not assumed. "
                "It now runs on FastEmbed, whose onnxruntime in the knowledge-store "
                "image has no CUDA provider, so it embeds on the CPU anyway; cpu "
                "keeps it there if a CUDA onnxruntime is ever installed.",
            ),
        },
        notes=(
            "Every number here reproduces the configuration the project ships and "
            "runs today. Nothing in this profile is a guess.",
            VRAM_HEADROOM_NOTE,
        ),
    )
)

_add(
    Profile(
        name="gpu-16g",
        trigger=_vram_trigger("gpu-16g"),
        runs_vllm=True,
        summary="Longer context.",
        settings={
            **_vllm_common(),
            "VLLM_MAX_MODEL_LEN": Setting(
                "16384",
                DERIVED,
                "Doubled from the 8 GB value because roughly twice the VRAM is free "
                "for the KV cache. Not benchmarked.",
            ),
            "VLLM_GPU_MEMORY_UTILIZATION": Setting(
                "0.80",
                DERIVED,
                "The card has headroom the 8 GB one does not, so vLLM can claim more "
                "and still leave room for the other three services that request "
                "the card. Not benchmarked.",
            ),
        },
        notes=(
            "Scaled from the 8 GB configuration, not benchmarked. If it misbehaves, "
            "the fastest test is to re-run with --profile gpu-8g.",
            VRAM_HEADROOM_NOTE,
        ),
    )
)

_add(
    Profile(
        name="gpu-24g",
        trigger=_vram_trigger("gpu-24g"),
        runs_vllm=True,
        summary="Full 32k context.",
        settings={
            **_vllm_common(),
            "VLLM_MAX_MODEL_LEN": Setting(
                "32768",
                DERIVED,
                "The model's full trained context. Room for it exists at this VRAM "
                "size on paper. Not benchmarked.",
            ),
            "VLLM_GPU_MEMORY_UTILIZATION": Setting(
                "0.85",
                DERIVED,
                "Higher still, leaving ~15% for the other three GPU services. Not benchmarked.",
            ),
        },
        notes=(
            "Scaled from the 8 GB configuration, not benchmarked.",
            "A 32k context does not make answers better on its own - it mostly "
            "raises the ceiling for long documents.",
            VRAM_HEADROOM_NOTE,
        ),
    )
)

_add(
    Profile(
        name="gpu-large",
        trigger=_vram_trigger("gpu-large"),
        runs_vllm=True,
        summary="Same as gpu-24g. The card is bigger than anything we have tuned for.",
        settings={
            **_vllm_common(),
            "VLLM_MAX_MODEL_LEN": Setting(
                "32768",
                DERIVED,
                "Full trained context of the 4B model; more is not useful.",
            ),
            "VLLM_GPU_MEMORY_UTILIZATION": Setting(
                "0.85",
                DERIVED,
                "Deliberately NOT raised further: on a large card 0.85 already "
                "reserves far more than the 4B model needs.",
            ),
        },
        notes=(
            "This card is under-used. The bottleneck is the model, not the GPU: "
            "the stack serves a 4B AWQ model that fits in 8 GB.",
            "To use the card properly, serve something bigger by hand in "
            "src/infra/.env - for example VLLM_MODEL=Qwen/Qwen3-14B-Instruct or a "
            "larger AWQ build. THREE values must change together or chat 404s:",
            "    VLLM_MODEL, VLLM_SERVED_MODEL_NAME, LLM_VLLM_MODEL",
            "The installer does not do this for you because we have not run it, and "
            "a beta that half-works is worse than one that is merely modest.",
            VRAM_HEADROOM_NOTE,
        ),
    )
)

MOCK_PROFILE = "mock"
MOCK_OVERLAY = "docker-compose.mock.yml"
MOCK_MODEL_SERVER = "llm-mock"
MOCK_MODEL_NAME = "horus-mock"
MOCK_DOC = "docs/mock-ai.md"
MONITORING_OVERLAY = "docker-compose.monitoring-off.yml"
MONITORING_KEY = "HORUS_MONITORING"
MONITORING_SERVICES = ("loki", "alloy", "tempo", "prometheus")
MONITORING_ON = frozenset({"on", "1", "true", "yes"})
MONITORING_OFF = frozenset({"off", "0", "false", "no"})
SIMULATED_ANSWERS = (
    "Mock AI mode: no AI model runs. llm-mock answers in place of the language model "
    "with sentences taken from your documents, with their sources, or says it does "
    "not have the information, and it computes the embeddings from the words of each "
    "text, so search is word matching. spaCy is off, and so is monitoring unless "
    f"{MONITORING_KEY}=on. The answers and the search are simulated: use this mode to "
    f"test Horus, not to judge its answers ({MOCK_DOC})."
)
MOCK_MIN_GIB = 3.0
MOCK_FREE_GIB = 12.0
MOCK_SOURCE_FREE_GIB = 23.0
MOCK_MEASURED = (
    "measured on 09/10/2026: a fresh mock install with the demo corpus, then a --restart "
    "that turned monitoring on, peaked at 0.94 GiB of memory (the sum of each container's "
    "own peak), plus the 2 GiB of headroom of ADR-006, rounded up to half a GiB "
    "(benchmarks/README.md, Mock AI mode)"
)
MOCK_OFFER = (
    f"Mock AI mode still fits this machine: it needs no model and {MOCK_MIN_GIB:.1f} GiB of "
    f"memory for Docker. {SIMULATED_ANSWERS} An interactive install offers it; --profile mock "
    "installs it without asking."
)
MOCK_TOO_SMALL = (
    f"Mock AI mode does not fit either: it runs no model, but the rest of Horus still needs "
    f"{MOCK_MIN_GIB:.1f} GiB of memory for Docker ({MOCK_MEASURED})."
)


def _mock_settings() -> dict[str, Setting]:
    return {
        **_cpu_common(),
        "HORUS_AI_MODE": Setting(
            "mock",
            DERIVED,
            "Says that this install runs without a language model. The installer "
            "keeps it in step with COMPOSE_FILE: --ai local sets it back to local "
            "and --ai status warns when the two disagree. The services do not "
            "read it from here; docker-compose.mock.yml tells them.",
        ),
        "LLM_BACKEND": Setting(
            "vllm",
            DERIVED,
            "The OpenAI-compatible client mode of MAS and the agent, as on the "
            "CPU profiles: they send their model calls over HTTP and load no "
            "model of their own. In mock mode those calls go to llm-mock.",
        ),
        "LLM_VLLM_URL": Setting(
            CPU_MODEL_SERVER_URL,
            DERIVED,
            "The llm address of the CPU profiles, kept so that --ai local needs "
            "no change here. docker-compose.mock.yml overrides it for MAS and the "
            f"agent with http://{MOCK_MODEL_SERVER}:8080/v1; that port is not "
            "published to the host.",
        ),
        "LLM_VLLM_MODEL": Setting(
            _SERVED_NAME,
            DERIVED,
            "The CPU profiles' model name, kept for --ai local. In mock mode the "
            f"overlay sets {MOCK_MODEL_NAME} instead, so the agent's answer cache, "
            "whose key includes the model, never serves a simulated answer to a "
            "real model or the reverse.",
        ),
        "LLM_VLLM_TIMEOUT": Setting(
            "120",
            DERIVED,
            "llm-mock answers in HORUS_MOCK_LATENCY_MS (300 ms by default), and in "
            "40 s at most with HORUS_MOCK_SCENARIO=slow, so the code default is "
            "plenty.",
        ),
    }


_add(
    Profile(
        name=MOCK_PROFILE,
        trigger=(
            f"Offered when no CPU profile fits ({cpu_floor_gib():.1f} GiB of memory "
            f"for Docker and no usable NVIDIA GPU) and Docker can use {MOCK_MIN_GIB:.1f} GiB "
            "or more; forced with --profile mock."
        ),
        runs_vllm=False,
        summary="No language model: llm-mock answers from your documents. The answers are simulated.",
        settings=_mock_settings(),
        notes=(
            SIMULATED_ANSWERS,
            "It runs the CPU images with docker-compose.mock.yml on top of the CPU "
            "overlay: llm-mock replaces llm and llm-model, and no model is downloaded. "
            "No model runs: MAS and the knowledge store take their embeddings from "
            "llm-mock (word matching, so a synonym finds nothing), the knowledge store and "
            "the agent extract with regular expressions instead of spaCy, and switching "
            "modes re-embeds the stored documents.",
            "The web client shows a banner on every page and a Simulated badge on "
            "each answer, and the desktop app shows AI: Mock.",
            "Switch an install with --ai local or --ai mock; --ai status says which mode is on.",
            f"It needs {MOCK_MIN_GIB:.1f} GiB of memory for Docker ({MOCK_MEASURED}), "
            f"{MOCK_FREE_GIB:.0f} GiB of free disk with the prebuilt images and "
            f"{MOCK_SOURCE_FREE_GIB:.0f} GiB with --build-from-source.",
        ),
    )
)

MANAGED_KEYS: tuple[str, ...] = tuple(
    sorted(
        {
            "COMPOSE_FILE",
            ATTENTION_BACKEND_KEY,
            *THREAD_KEYS,
            *SERVER_KEYS,
            *MODEL_ENV_KEYS,
            *IMAGE_ENV_KEYS,
        }
        | {k for p in PROFILES.values() for k in p.settings}
    )
)

PROFILE_ORDER: tuple[str, ...] = (
    "cpu-lean",
    "cpu-standard",
    "gpu-8g",
    "gpu-16g",
    "gpu-24g",
    "gpu-large",
)


def is_cpu_profile(name: str) -> bool:
    return str(name).startswith("cpu")


def is_mock_profile(name: str) -> bool:
    return name == MOCK_PROFILE


def model_server(name: str) -> str:
    if is_mock_profile(get(name).name):
        return MOCK_MODEL_SERVER
    return GPU_MODEL_SERVER if get(name).runs_vllm else CPU_MODEL_SERVER


def image_flavor(name: str) -> str:
    profile = get(name).name
    return flavor_for(is_cpu_profile(profile) or is_mock_profile(profile))


def compose_file_runs_mock(compose_file: str) -> bool:
    return MOCK_OVERLAY in compose_file


def compose_file_runs_monitoring(compose_file: str) -> bool:
    return MONITORING_OVERLAY not in compose_file


def monitoring_choice(setting: str | None) -> bool | None:
    value = (setting or "").split("#", 1)[0].strip().lower()
    if value in MONITORING_ON:
        return True
    if value in MONITORING_OFF:
        return False
    return None


def monitoring_wanted(setting: str | None, mock: bool) -> bool:
    choice = monitoring_choice(setting)
    return not mock if choice is None else choice


def model_server_for_compose_file(compose_file: str) -> str:
    if compose_file_runs_mock(compose_file):
        return MOCK_MODEL_SERVER
    return CPU_MODEL_SERVER if CPU_OVERLAY in compose_file else GPU_MODEL_SERVER


CPU_OVERLAY = "docker-compose.cpu.yml"
BASE_COMPOSE = "docker-compose.yml"


def get(profile_name: str) -> Profile:
    try:
        return PROFILES[profile_name]
    except KeyError:
        raise InstallError(
            EXIT_PROFILE_UNKNOWN,
            f"Unknown hardware profile: {profile_name!r}",
            "Valid profiles are:\n  "
            + "\n  ".join(f"{n:<13} {PROFILES[n].trigger}" for n in (*PROFILE_ORDER, MOCK_PROFILE)),
            "Drop --profile to let the installer detect your hardware, or pass\n"
            "one of the names above exactly as written.",
        ) from None


def _gib(n: int | float | None) -> float | None:
    if isinstance(n, bool) or not isinstance(n, (int, float)) or n <= 0:
        return None
    return float(n) / (1024.0**3)


def memory_for_docker(probe: dict | None) -> tuple[float | None, str]:
    docker = _gib(((probe or {}).get("docker") or {}).get("mem_total_bytes"))
    if docker is not None:
        return docker, DOCKER_BASIS
    ram = _gib(((probe or {}).get("memory") or {}).get("total_bytes"))
    if ram is not None:
        return ram, RAM_BASIS
    return None, UNKNOWN_BASIS


def describe_memory(gib: float, basis: str) -> str:
    if basis == DOCKER_BASIS:
        return f"Docker can use {gib:.1f} GiB of memory"
    return f"This machine has {gib:.1f} GiB of RAM"


def memory_decision(probe: dict | None) -> dict:
    gib, basis = memory_for_docker(probe)
    return {
        "memory_gib": None if gib is None else round(gib, 2),
        "basis": basis,
        "cpu_standard_min_gib": CPU_STANDARD_MIN_GIB,
        "cpu_lean_min_gib": CPU_LEAN_MIN_GIB,
        "cpu_lean_supported": CPU_LEAN_SUPPORTED,
        "mock_min_gib": MOCK_MIN_GIB,
        "thresholds": THRESHOLDS_BASIS,
    }


def supported_floor_gib(profile_name: str) -> float | None:
    if profile_name == "cpu-standard":
        return CPU_STANDARD_MIN_GIB
    if profile_name == "cpu-lean":
        return cpu_floor_gib()
    if is_mock_profile(profile_name):
        return MOCK_MIN_GIB
    return None


def floor_basis(profile_name: str) -> str:
    return MOCK_MEASURED if is_mock_profile(profile_name) else THRESHOLDS_BASIS


def mock_fits(probe: dict | None) -> bool:
    gib, _ = memory_for_docker(probe)
    return gib is None or gib >= MOCK_MIN_GIB


def free_disk_gib(profile_name: str, from_source: bool) -> float | None:
    if not is_mock_profile(profile_name):
        return None
    return MOCK_SOURCE_FREE_GIB if from_source else MOCK_FREE_GIB


def _cpu_profile_for_memory(probe: dict) -> tuple[str, list[str]]:
    gib, basis = memory_for_docker(probe)
    reasons: list[str] = []
    if basis == RAM_BASIS:
        reasons.append(
            "Docker did not say how much memory it can use, so the RAM of this "
            "machine decides. On Windows and macOS Docker runs in a virtual "
            "machine that gets less than that."
        )
    if gib is None:
        reasons.append(
            "Neither the memory Docker can use nor the RAM could be read, so "
            "the installer cannot tell whether this machine meets the supported "
            "CPU memory floor."
        )
        if CPU_LEAN_SUPPORTED:
            reasons.append("The smaller CPU profile is chosen; no profile is refused.")
            return "cpu-lean", reasons
        reasons.append(
            "cpu-lean is not supported, so cpu-standard is selected as the only "
            "supported CPU profile. The machine may still be below its memory floor."
        )
        return "cpu-standard", reasons
    have = describe_memory(gib, basis)
    if gib >= CPU_STANDARD_MIN_GIB:
        reasons.append(
            f"{have}: at least the {CPU_STANDARD_MIN_GIB:.1f} GiB cpu-standard "
            f"needs ({THRESHOLDS_BASIS}). llama-server runs the 4B model with "
            f"an {CPU_CONTEXT_TOKENS:,}-token context next to the rest of the stack."
        )
        return "cpu-standard", reasons
    if CPU_LEAN_SUPPORTED and gib >= CPU_LEAN_MIN_GIB:
        reasons.append(
            f"{have}: under the {CPU_STANDARD_MIN_GIB:.1f} GiB of cpu-standard and "
            f"at least the {CPU_LEAN_MIN_GIB:.1f} GiB of cpu-lean "
            f"({THRESHOLDS_BASIS}). The same 4B model, with a "
            f"{LEAN_CONTEXT_TOKENS:,}-token context and a q8_0 KV cache."
        )
        return "cpu-lean", reasons
    reasons.append(
        f"{have}: under the {cpu_floor_gib():.1f} GiB the smallest CPU profile "
        f"needs ({THRESHOLDS_BASIS}). No CPU profile fits this machine."
    )
    reasons.append(MOCK_OFFER if mock_fits(probe) else MOCK_TOO_SMALL)
    return NOT_SUPPORTED, reasons


def forced_profile_warning(profile_name: str, probe: dict | None) -> str | None:
    floor = supported_floor_gib(profile_name)
    gib, basis = memory_for_docker(probe)
    if profile_name == "cpu-lean" and not CPU_LEAN_SUPPORTED:
        memory = f" {describe_memory(gib, basis)}." if gib is not None else ""
        return (
            "--profile cpu-lean forces a profile this machine is not supported for: "
            "B-91 found its generation speed below the required 90% margin."
            f"{memory} It is not "
            "selected automatically; use it only for experiments."
        )
    if floor is None or gib is None or gib >= floor:
        return None
    slower = "" if is_mock_profile(profile_name) else ", or answers that take far longer"
    return (
        f"--profile {profile_name} forces a profile this machine is not supported "
        f"for. {describe_memory(gib, basis)}; {profile_name} needs "
        f"{floor:.1f} GiB ({floor_basis(profile_name)}). Expect containers stopped for "
        f"lack of memory{slower}."
    )


def avx2_warning(probe: dict | None) -> str | None:
    if ((probe or {}).get("cpu") or {}).get("avx2") is not False:
        return None
    return (
        "This processor has no AVX2. llama-server still runs: the official "
        "llama.cpp build picks the code this processor supports when it starts. "
        "Answers will be much slower than on a processor with AVX2; how much "
        "slower has not been measured."
    )


def select_profile(probe: dict) -> tuple[str, list[str]]:
    reasons: list[str] = []
    gpu = probe.get("gpu") or {}
    osinfo = probe.get("os") or {}
    gpu_test = probe.get("docker_gpu_test") or {}

    vram_gib = _gib(gpu.get("vram_bytes"))
    usable = probe.get("cuda_usable_in_docker") is True
    outcome = gpu_test.get("usable")

    vendor = (gpu.get("vendor") or "unknown").lower()
    name = gpu.get("name") or "no GPU detected"

    if not usable:
        if osinfo.get("system") == "Darwin":
            reasons.append(
                "macOS: Docker Desktop cannot pass a GPU through to a Linux "
                "container, and the vLLM image is CUDA-only with no ARM build. "
                "Every Mac runs Horus on the CPU."
            )
        elif vendor in ("amd", "intel"):
            reasons.append(
                f"GPU is {name} ({vendor.upper()}). The stack's pinned vLLM image "
                "is CUDA-only; ROCm and oneAPI are out of scope for the beta, so "
                "this card cannot be used."
            )
        elif outcome is False:
            reasons.append(
                "The Docker GPU test failed: a container could not open a CUDA "
                "device. Whatever the host reports, the stack has no GPU."
            )
            if vram_gib is not None and vendor == "nvidia":
                reasons.append(
                    f"The host does have {name} with {vram_gib:.1f} GiB VRAM, so "
                    "this is worth fixing - see the advice in install-log.txt, "
                    "then re-run the installer."
                )
        else:
            skipped = gpu_test.get("skipped_reason") or "it was not attempted"
            reasons.append(
                f"The Docker GPU test did not run ({skipped}), so a working GPU "
                "cannot be assumed. The CPU profile is the only safe answer."
            )
            if vram_gib is not None and vendor == "nvidia":
                reasons.append(
                    f"The host reports {name} with {vram_gib:.1f} GiB VRAM. That "
                    "is a hint, not a verdict: re-run without skipping the GPU "
                    "test to find out whether Docker can actually use it."
                )

        name_cpu, why = _cpu_profile_for_memory(probe)
        return name_cpu, reasons + why

    reasons.append(
        "A Docker container successfully ran nvidia-smi and saw a CUDA device. "
        "This is the test that decides, and it passed."
    )
    if gpu_test.get("reused_from"):
        reasons.append(
            f"It passed on {gpu_test['reused_from']}, and the RAM, the Docker memory "
            "and the GPUs are the same as then, so it was not run again. --profile "
            "still chooses another profile."
        )
    capability = compute_capability(probe)
    if capability is not None and capability < MIN_VLLM_COMPUTE_CAPABILITY:
        oldest = capability_label(MIN_VLLM_COMPUTE_CAPABILITY)
        reasons.append(
            f"{name} has compute capability {capability_label(capability)}. The pinned "
            f"vLLM image is built for {oldest} (RTX 20-series) and newer, so it has no kernels for "
            "this card. CUDA works, but the model cannot run on it, so this card "
            "will not be used."
        )
        name_cpu, why = _cpu_profile_for_memory(probe)
        return name_cpu, reasons + why

    if vram_gib is None:
        reasons.append(
            f"VRAM on {name} could not be read, so the most conservative GPU "
            "profile is used. It is the one that is known to fit in 8 GB."
        )
        return "gpu-8g", reasons

    if vram_gib < MIN_USABLE_VRAM_GIB:
        reasons.append(
            f"{name} has {vram_gib:.1f} GiB of VRAM, under the "
            f"{MIN_USABLE_VRAM_GIB:.0f} GiB the 4B AWQ weights plus a usable KV "
            "cache need. CUDA works, but the model would not fit, so the CPU "
            "profile is safer than a card that OOMs on every request."
        )
        name_cpu, why = _cpu_profile_for_memory(probe)
        return name_cpu, reasons + why

    for low, high, pname in VRAM_BANDS:
        if low <= vram_gib < high:
            reasons.append(f"{name} reports {vram_gib:.1f} GiB VRAM -> {pname}.")
            if pname == "gpu-8g":
                reasons.append(
                    "This is the configuration the project actually runs on. "
                    "Every number in it is measured."
                )
            else:
                reasons.append(
                    "The tuning numbers for this profile are scaled from the "
                    "measured 8 GB configuration and have NOT been benchmarked. "
                    "If something looks wrong, re-run with --profile gpu-8g."
                )
            return pname, reasons

    reasons.append(
        f"{vram_gib:.1f} GiB VRAM did not match any band; falling back to the "
        "profile that is known to work."
    )
    return "gpu-8g", reasons


def compose_file_separator(probe: dict | None) -> str:
    platform = ""
    if probe:
        platform = str((probe.get("os") or {}).get("platform") or "")
    platform = platform or sys.platform
    return ";" if platform.startswith("win") else ":"


def _compose_file_value(runs_vllm: bool, probe: dict | None, mock: bool = False) -> str:
    sep = compose_file_separator(probe)
    if mock:
        return sep.join((BASE_COMPOSE, CPU_OVERLAY, MOCK_OVERLAY, MONITORING_OVERLAY))
    if runs_vllm:
        return BASE_COMPOSE
    return sep.join((BASE_COMPOSE, CPU_OVERLAY))


def with_mock_overlay(compose_file: str, sep: str) -> str:
    files = [name for name in compose_file.replace(";", ":").split(":") if name]
    files = [name for name in files if name != MOCK_OVERLAY] or [BASE_COMPOSE]
    if CPU_OVERLAY not in files:
        files.insert(files.index(BASE_COMPOSE) + 1 if BASE_COMPOSE in files else 0, CPU_OVERLAY)
    files.insert(files.index(CPU_OVERLAY) + 1, MOCK_OVERLAY)
    return sep.join(files)


def with_monitoring(compose_file: str, sep: str, on: bool) -> str:
    files = [name for name in compose_file.split(sep) if name]
    if files and (MONITORING_OVERLAY not in files) == on:
        return compose_file
    kept = [name for name in files if name != MONITORING_OVERLAY] or [BASE_COMPOSE]
    return sep.join(kept if on else [*kept, MONITORING_OVERLAY])


def without_mock_overlay(compose_file: str, sep: str) -> str:
    files = [
        name for name in compose_file.replace(";", ":").split(":") if name and name != MOCK_OVERLAY
    ]
    return sep.join(files or [BASE_COMPOSE])


def settings_for(profile_name: str, probe: dict | None = None) -> dict[str, Setting]:
    profile = get(profile_name)
    settings = dict(profile.settings)
    if is_cpu_profile(profile.name):
        settings.update(_thread_settings(probe))
    if profile.runs_vllm:
        settings.update(_attention_settings(probe))
    return settings


def env_for(profile_name: str, probe: dict | None = None) -> dict[str, str]:
    profile = get(profile_name)
    env = {k: s.value for k, s in settings_for(profile_name, probe).items()}
    env["COMPOSE_FILE"] = _compose_file_value(
        profile.runs_vllm, probe, is_mock_profile(profile.name)
    )
    return env


def provenance_for(profile_name: str, probe: dict | None = None) -> dict[str, dict[str, str]]:
    profile = get(profile_name)
    out: dict[str, dict[str, str]] = {
        key: {"value": s.value, "provenance": s.provenance, "why": s.why}
        for key, s in settings_for(profile_name, probe).items()
    }
    mock = is_mock_profile(profile.name)
    out["COMPOSE_FILE"] = {
        "value": _compose_file_value(profile.runs_vllm, None, mock),
        "provenance": DERIVED if mock else MEASURED,
        "why": (
            "The CPU overlay, then docker-compose.mock.yml: it adds llm-mock, turns "
            "off llm and llm-model, and points MAS and the agent at llm-mock. Then "
            f"{MONITORING_OVERLAY}: Prometheus, Loki, Tempo and Alloy do not run "
            f"unless {MONITORING_KEY}=on is in src/infra/.env."
            if mock
            else "Selects the CPU overlay. `gpus: []` and `gpus: null` do not work - "
            "Compose appends sequences - so the overlay uses `!reset`."
        ),
    }
    return out


def _model_server_line(p: Profile) -> str:
    if is_mock_profile(p.name):
        return f"{MOCK_MODEL_SERVER} (simulated answers, no language model)"
    return "vllm (GPU inference)" if p.runs_vllm else "llm (llama-server on the CPU)"


def describe(profile_name: str, probe: dict | None = None) -> str:
    p = get(profile_name)
    env = env_for(profile_name, probe)
    settings = settings_for(profile_name, probe)

    lines = [
        f"Profile: {p.name}",
        f"  {p.summary}",
        "",
        f"  Selected when:  {p.trigger}",
        f"  Model server:   {_model_server_line(p)}",
        f"  Confidence:     {'measured - this exact config has been run' if p.confidence == MEASURED else 'derived - reasoned from the measured gpu-8g config, NOT benchmarked'}",
        "",
        "  Writes to src/infra/.env:",
    ]

    width = max(len(k) for k in env)
    for key, value in env.items():
        setting = settings.get(key)
        tag = f"[{setting.provenance}]" if setting else f"[{MEASURED}]"
        lines.append(f"    {key:<{width}} = {value}   {tag}")

    lines.append("")
    lines.append("  Why those numbers:")
    for key in env:
        setting = settings.get(key)
        why = (
            setting.why
            if setting
            else (
                provenance_for(profile_name)["COMPOSE_FILE"]["why"]
                if is_mock_profile(p.name)
                else "Activates the CPU Compose overlay (or clears it on a GPU machine)."
            )
        )
        lines.append(f"    {key}:")
        for chunk in _wrap(why, 66):
            lines.append(f"      {chunk}")

    if p.notes:
        lines.append("")
        lines.append("  Notes:")
        for note in p.notes:
            wrapped = _wrap(note, 66)
            lines.append(f"    - {wrapped[0]}")
            lines.extend(f"      {c}" for c in wrapped[1:])

    return "\n".join(lines)


def _wrap(text: str, width: int) -> list[str]:
    if text.startswith("    "):
        return [text]
    out, line = [], ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > width:
            out.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    if line:
        out.append(line)
    return out or [""]


def describe_all() -> str:
    return "\n\n".join(describe(n) for n in PROFILE_ORDER)
