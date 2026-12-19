"""Bidirectional LLM Router supporting Google Gemini and Groq with LocalEngine failover."""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Any

GEMINI_STANDARD_MODEL = "gemini-2.5-flash"
GEMINI_FAST_MODEL = "gemini-2.5-flash-lite"
GROQ_STANDARD_MODEL = "openai/gpt-oss-120b"
GROQ_FAST_MODEL = "openai/gpt-oss-20b"


@dataclass
class LLMResult:
    """Structured result from a routed LLM invocation."""

    text: str
    provider: str
    model: str
    execution_mode: str
    latency_ms: int
    tokens_estimate: int
    fallback_chain: list[str] = field(default_factory=list)
    error: str = ""


def _estimate_tokens(*parts: str) -> int:
    total_chars = sum(len(p or "") for p in parts)
    return max(1, total_chars // 4)


def _select_gemini_models(tier: str) -> list[str]:
    std = (os.getenv("GEMINI_MODEL") or GEMINI_STANDARD_MODEL).strip() or GEMINI_STANDARD_MODEL
    fast = (os.getenv("GEMINI_FAST_MODEL") or GEMINI_FAST_MODEL).strip() or GEMINI_FAST_MODEL
    ordered = [fast, std] if (tier or "standard").lower() == "fast" else [std, fast]
    return list(dict.fromkeys(ordered))


def _select_groq_models(tier: str) -> list[str]:
    std = (os.getenv("GROQ_MODEL") or GROQ_STANDARD_MODEL).strip() or GROQ_STANDARD_MODEL
    fast = (os.getenv("GROQ_FAST_MODEL") or GROQ_FAST_MODEL).strip() or GROQ_FAST_MODEL
    # Safety migration guard: rewrite decommissioned llama-3.1-70b-versatile to supported models;
    # llama-3.1-70b-versatile is never passed to the Groq API.
    if std in ("llama-3.1-70b-versatile", "llama-3.3-70b-versatile", "llama-3.1-8b-instant"):
        std = GROQ_STANDARD_MODEL
    if fast in ("llama-3.1-70b-versatile", "llama-3.3-70b-versatile", "llama-3.1-8b-instant"):
        fast = GROQ_FAST_MODEL
    ordered = [fast, std] if (tier or "standard").lower() == "fast" else [std, fast]
    return list(dict.fromkeys(ordered))


def _call_gemini(
    model_name: str,
    prompt: str,
    system_prompt: str,
    temperature: float,
    json_mode: bool,
    timeout_sec: float,
) -> str:
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("missing_api_key")

    from google import genai
    from google.genai import types

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=max(1000, int(timeout_sec * 1000))),
    )
    config_kwargs: dict[str, Any] = {"temperature": temperature}
    if system_prompt:
        config_kwargs["system_instruction"] = system_prompt
    if json_mode:
        config_kwargs["response_mime_type"] = "application/json"

    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(**config_kwargs),
    )
    text = (getattr(response, "text", None) or "").strip()
    if not text:
        raise RuntimeError("empty_response")
    return text


def _call_groq(
    model_name: str,
    prompt: str,
    system_prompt: str,
    temperature: float,
    json_mode: bool,
    timeout_sec: float,
) -> str:
    api_key = (os.getenv("GROQ_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("missing_api_key")

    from groq import Groq

    client = Groq(api_key=api_key, timeout=timeout_sec)
    messages: list[dict[str, str]] = []
    effective_system = system_prompt or ""
    if json_mode and "json" not in (effective_system + " " + prompt).lower():
        effective_system = (effective_system + "\nRespond with a valid JSON object.").strip()
    if effective_system:
        messages.append({"role": "system", "content": effective_system})
    messages.append({"role": "user", "content": prompt})

    create_kwargs: dict[str, Any] = {
        "model": model_name,
        "messages": messages,
        "temperature": temperature,
    }
    if json_mode:
        create_kwargs["response_format"] = {"type": "json_object"}

    response = client.chat.completions.create(**create_kwargs)
    text = (response.choices[0].message.content or "").strip()
    if not text:
        raise RuntimeError("empty_response")
    return text


def _local_fallback(prompt: str, json_mode: bool) -> str:
    if json_mode:
        return json.dumps(
            {
                "status": "DEMO_FALLBACK_MODE",
                "provider": "LocalEngine",
                "summary": "Deterministic local engine response (no live LLM API key active).",
                "input_preview": (prompt or "")[:160],
            }
        )
    return "Deterministic local engine output (no live Gemini or Groq API key configured)."


def route_llm_call(
    prompt: str,
    system_prompt: str = "",
    temperature: float = 0.2,
    json_mode: bool = False,
    tier: str = "standard",
    timeout_sec: float = 25.0,
) -> LLMResult:
    """Route an LLM request between Gemini and Groq with deterministic fallback."""
    t0 = time.perf_counter()
    primary = (os.getenv("MODEL_PROVIDER") or "gemini").strip().lower()
    fallback_chain: list[str] = []

    if primary == "local":
        text = _local_fallback(prompt, json_mode)
        return LLMResult(
            text=text,
            provider="LocalEngine",
            model="deterministic-local",
            execution_mode="DEMO_FALLBACK_MODE",
            latency_ms=int((time.perf_counter() - t0) * 1000),
            tokens_estimate=_estimate_tokens(system_prompt, prompt, text),
            fallback_chain=["local:forced"],
        )

    provider_order = ["groq", "gemini"] if primary == "groq" else ["gemini", "groq"]
    last_error = ""

    for prov in provider_order:
        models = _select_gemini_models(tier) if prov == "gemini" else _select_groq_models(tier)
        for model_name in models:
            try:
                if prov == "gemini":
                    text = _call_gemini(model_name, prompt, system_prompt, temperature, json_mode, timeout_sec)
                    exec_mode = "LIVE_GEMINI"
                else:
                    text = _call_groq(model_name, prompt, system_prompt, temperature, json_mode, timeout_sec)
                    exec_mode = "LIVE_GROQ"
                fallback_chain.append(f"{prov}:{model_name}:ok")
                return LLMResult(
                    text=text,
                    provider=prov,
                    model=model_name,
                    execution_mode=exec_mode,
                    latency_ms=int((time.perf_counter() - t0) * 1000),
                    tokens_estimate=_estimate_tokens(system_prompt, prompt, text),
                    fallback_chain=fallback_chain,
                )
            except Exception as exc:
                err_tag = str(exc) if str(exc) == "missing_api_key" else type(exc).__name__
                fallback_chain.append(f"{prov}:{model_name}:{err_tag}")
                last_error = f"{prov}/{model_name}: {err_tag}"
                if err_tag == "missing_api_key":
                    break

    text = _local_fallback(prompt, json_mode)
    fallback_chain.append("LocalEngine:fallback")
    return LLMResult(
        text=text,
        provider="LocalEngine",
        model="deterministic-local",
        execution_mode="DEMO_FALLBACK_MODE",
        latency_ms=int((time.perf_counter() - t0) * 1000),
        tokens_estimate=_estimate_tokens(system_prompt, prompt, text),
        fallback_chain=fallback_chain,
        error=last_error,
    )


def get_router_status() -> dict[str, Any]:
    """Return safe, secret-free configuration status for the Gemini/Groq LLM router."""
    primary = (os.getenv("MODEL_PROVIDER") or "gemini").strip().lower()
    return {
        "primary_provider": primary,
        "gemini_configured": bool((os.getenv("GEMINI_API_KEY") or "").strip()),
        "groq_configured": bool((os.getenv("GROQ_API_KEY") or "").strip()),
        "models": {
            "gemini_standard": (os.getenv("GEMINI_MODEL") or GEMINI_STANDARD_MODEL).strip(),
            "gemini_fast": (os.getenv("GEMINI_FAST_MODEL") or GEMINI_FAST_MODEL).strip(),
            "groq_standard": (os.getenv("GROQ_MODEL") or GROQ_STANDARD_MODEL).strip(),
            "groq_fast": (os.getenv("GROQ_FAST_MODEL") or GROQ_FAST_MODEL).strip(),
        },
        "failover_enabled": primary != "local",
    }
