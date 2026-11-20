from __future__ import annotations

import os
import threading
from enum import Enum
from pathlib import Path

try:
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
except ImportError:
    torch = None
    AutoModelForCausalLM = None
    AutoTokenizer = None
    BitsAndBytesConfig = None

from core.config import settings
from core.logger import get_logger
from core.metrics import observe_prompt_tokens

logger = get_logger("llm_setup")

DEFAULT_PROMPT_TOKEN_BUDGET = 4096
CONSERVATIVE_CHARS_PER_TOKEN = 3
UNLABELLED_CALL = "other"
PURPOSE_HEADER = "X-Horus-Purpose"


class PromptTokenSource(str, Enum):
    USAGE = "usage"
    TOKENIZER = "tokenizer"
    ESTIMATE = "estimate"


def prompt_token_budget() -> int:
    raw = os.getenv("LLM_PROMPT_TOKEN_BUDGET", "").strip()
    try:
        budget = int(raw)
    except ValueError:
        return DEFAULT_PROMPT_TOKEN_BUDGET
    return budget if budget > 0 else DEFAULT_PROMPT_TOKEN_BUDGET


def estimate_prompt_tokens(messages: list) -> int:
    characters = sum(len(str(message.get("content", ""))) for message in messages)
    return -(-characters // CONSERVATIVE_CHARS_PER_TOKEN)


def record_prompt_tokens(call: str, tokens: int, source: PromptTokenSource) -> None:
    budget = prompt_token_budget()
    over_budget = observe_prompt_tokens(call, source.value, tokens, budget)
    logger.info(
        "LLM prompt tokens", call=call, prompt_tokens=tokens, source=source.value, budget=budget
    )
    if over_budget:
        logger.warning(
            "LLM prompt over its token budget",
            call=call,
            prompt_tokens=tokens,
            budget=budget,
        )


def _served_prompt_tokens(data: dict, messages: list) -> tuple[int, PromptTokenSource]:
    usage = data.get("usage") if isinstance(data, dict) else None
    tokens = usage.get("prompt_tokens") if isinstance(usage, dict) else None
    if isinstance(tokens, int) and not isinstance(tokens, bool):
        return tokens, PromptTokenSource.USAGE
    return estimate_prompt_tokens(messages), PromptTokenSource.ESTIMATE


IN_PROCESS_STACK_MISSING = (
    "The in-process router LLM needs torch and transformers, which this image does not "
    "ship: CPU images leave them out. Set LLM_BACKEND=vllm and LLM_VLLM_URL to use "
    "llama-server or vLLM, or run the GPU image."
)

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
if torch is not None:
    os.environ.setdefault(
        "PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True,max_split_size_mb:64"
    )
    torch.backends.cuda.matmul.allow_tf32 = True
    raw = os.getenv("LLM_TORCH_INTRAOP_THREADS", "").strip()
    if raw:
        try:
            n = max(1, int(raw))
        except ValueError:
            n = max(1, min(8, (os.cpu_count() or 4)))
    else:
        n = max(1, min(8, (os.cpu_count() or 4)))
    os.environ.setdefault("OMP_NUM_THREADS", str(n))
    torch.set_num_threads(n)
    logger.info("LLM CPU thread budget: OMP/torch intra-op=%s", n)


def _require_in_process_stack() -> None:
    if torch is None or AutoModelForCausalLM is None or AutoTokenizer is None:
        raise RuntimeError(IN_PROCESS_STACK_MISSING)


def _cpu_dtype() -> torch.dtype:
    """Weight dtype for a CPU load.

    float16 is the wrong default on CPU: many PyTorch CPU kernels have no fp16
    path, so generation is either pathologically slow or raises outright. Prefer
    bfloat16 (same 2 bytes per weight, widely supported) and fall back to
    float32, which always works but doubles resident memory. Override with
    LLM_CPU_DTYPE=bfloat16|float32|float16.
    """
    aliases = {
        "bfloat16": torch.bfloat16,
        "bf16": torch.bfloat16,
        "float32": torch.float32,
        "fp32": torch.float32,
        "float16": torch.float16,
        "fp16": torch.float16,
    }
    override = os.getenv("LLM_CPU_DTYPE", "").strip().lower()
    if override:
        if override in aliases:
            return aliases[override]
        logger.warning("Ignoring unknown LLM_CPU_DTYPE=%r", override)
    try:
        probe = torch.zeros(2, 2, dtype=torch.bfloat16)
        _ = probe @ probe
        return torch.bfloat16
    except Exception:
        return torch.float32

BASE_DIR = Path(__file__).resolve().parent.parent
# MAS is a thin router/classifier — it picks an agent, sometimes decomposes a
# task into subtasks, and otherwise gets out of the way. That work doesn't
# need a big model, so we default to Qwen2.5-1.5B-Instruct (~3 GB, Apache 2.0,
# no Hub gating). The agent worker keeps the full 4B model for actual task
# execution (RAG synthesis, answer generation). Override LLM_MODEL_ID if you
# want a different MAS-side model (e.g. bump to 4B if decomposition quality
# matters more than orchestrator latency).
MODEL_ID = os.environ.get("LLM_MODEL_ID", "Qwen/Qwen2.5-1.5B-Instruct").strip()

def _llm_backend() -> str:
    """Orchestrator LLM backend (Phase 4 Lever #3): 'transformers' (in-process
    1.5B router, CPU-only) or 'vllm' (call the external vLLM server, default for GPU).
    Under 'vllm' MAS does NOT load a local model and every ask_llm goes to vLLM."""
    return os.getenv("LLM_BACKEND", "vllm").strip().lower()


def _vllm_base_url() -> str:
    return os.getenv("LLM_VLLM_URL", "http://host.docker.internal:18000/v1")


def _vllm_model_name() -> str:
    return os.getenv("LLM_VLLM_MODEL", "qwen3-4b")


def _vllm_timeout() -> float:
    try:
        return float(os.getenv("LLM_VLLM_TIMEOUT", "120"))
    except ValueError:
        return 120.0


def llm_server_backend() -> bool:
    return _llm_backend() == "vllm"


def _post_chat_completion(body: dict, call: str) -> str:
    import json
    import urllib.request

    url = _vllm_base_url().rstrip("/") + "/chat/completions"
    req = urllib.request.Request(
        url,
        json.dumps(body).encode("utf-8"),
        {"Content-Type": "application/json", PURPOSE_HEADER: call},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=_vllm_timeout()) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    content = (data["choices"][0]["message"].get("content") or "").strip()
    record_prompt_tokens(call, *_served_prompt_tokens(data, body["messages"]))
    return content


def ask_llm_with_json_schema(
    messages: list, schema_name: str, schema: dict, max_tokens: int
) -> str:
    if not llm_server_backend():
        raise RuntimeError(
            "Constrained JSON output needs the OpenAI-compatible server backend (LLM_BACKEND=vllm)."
        )
    return _post_chat_completion(
        {
            "model": _vllm_model_name(),
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": 0.0,
            "stream": False,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": schema_name, "strict": True, "schema": schema},
            },
        },
        schema_name,
    )


def _ask_vllm(messages: list, max_new_tokens: int, call: str) -> str:
    """Run an orchestration LLM call against the external vLLM server. Greedy to
    match the in-process path; vLLM applies the chat template server-side. Uses
    stdlib urllib so no new MAS dependency / image rebuild is needed for deps."""
    # Budget max_tokens to the room left under max_model_len so a big prompt
    # (e.g. the aggregation step's full chain history) neither 400s nor silently
    # truncates. Estimate prompt tokens from chars (~chars/3, conservative).
    try:
        max_model_len = max(512, int(os.getenv("LLM_VLLM_MAX_MODEL_LEN", "8192")))
    except ValueError:
        max_model_len = 8192
    est_prompt = estimate_prompt_tokens(messages)
    safe_max = max(256, min(int(max_new_tokens), max_model_len - est_prompt - 256))
    return _post_chat_completion(
        {
            "model": _vllm_model_name(),
            "messages": messages,
            "max_tokens": safe_max,
            "temperature": 0.0,
            "stream": False,
        },
        call,
    )


def ask_llm(messages: list, max_new_tokens: int = 256, call: str = UNLABELLED_CALL):
    if _llm_backend() == "vllm":
        return _ask_vllm(messages, max_new_tokens, call)
    _require_in_process_stack()
    logger.info("Entering ask_llm, checking model...")
    _ensure_llm_loaded()
    if tokenizer is None or model is None:
        raise RuntimeError(
            "LLM is not loaded. Set LLM_AUTOINIT=1, ensure the model is available "
            "(local files under models/ or Hugging Face download), and check container "
            "memory / logs."
        )

    logger.info("Tokenizing prompt...")
    prompt = tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
    )

    enc = tokenizer(
        prompt,
        return_tensors="pt",
        truncation=True,
        max_length=4096,
        add_special_tokens=True,
    )
    device = _model_device(model)
    input_ids = enc["input_ids"].to(device)
    attn_mask = enc.get("attention_mask")
    if attn_mask is not None:
        attn_mask = attn_mask.to(device)

    logger.info(f"Starting generation with max_new_tokens={max_new_tokens}...")
    import time

    queued_at = time.time()
    with _generation_lock:
        start_time = time.time()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        with torch.no_grad():
            out = model.generate(
                input_ids=input_ids,
                attention_mask=attn_mask,
                max_new_tokens=max_new_tokens,
                do_sample=False,
                repetition_penalty=1.3,
                return_dict_in_generate=True,
                pad_token_id=tokenizer.eos_token_id,
                eos_token_id=tokenizer.eos_token_id,
            )
    logger.info(
        f"Generation finished in {time.time() - start_time:.2f}s "
        f"after waiting {start_time - queued_at:.2f}s for the previous one"
    )

    prompt_length = input_ids.size(1)
    record_prompt_tokens(call, int(prompt_length), PromptTokenSource.TOKENIZER)
    seq = out.sequences[0]
    gen_only = seq[prompt_length:]
    text = tokenizer.decode(
        gen_only, skip_special_tokens=True, clean_up_tokenization_spaces=False
    ).strip()

    return text
