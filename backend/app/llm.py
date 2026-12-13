"""LLM client: Gemini -> Groq -> Ollama fallback chain with retries, timeouts, JSON validation and usage tracking.

All three providers are called over plain HTTPS (httpx), so there are no vendor SDKs to pin.
"""
import json
import re
import time
from typing import Type, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from .config import settings
from .tracing import record_generation

T = TypeVar("T", bound=BaseModel)

# USD per 1M tokens (in, out). Free tiers bill $0; these are list-price equivalents so cost/run is still comparable.
LIST_PRICES = {"gemini": (0.30, 2.50), "groq": (0.59, 0.79), "ollama": (0.0, 0.0)}


class ProviderError(Exception):
    def __init__(self, msg: str, retryable: bool = True):
        super().__init__(msg)
        self.retryable = retryable


class LLMUnavailable(Exception):
    """Every provider in the chain failed."""


def _extract_json(text: str) -> str:
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    a, b = text.find("{"), text.rfind("}")
    if a == -1 or b == -1:
        raise ValueError("no JSON object in model output")
    return text[a:b + 1]


def _check(resp: httpx.Response, provider: str) -> dict:
    if resp.status_code == 429 or resp.status_code >= 500:
        raise ProviderError(f"{provider} {resp.status_code}: {resp.text[:160]}")
    if resp.status_code >= 400:
        raise ProviderError(f"{provider} {resp.status_code}: {resp.text[:160]}", retryable=False)
    return resp.json()


class LLMClient:
    def configured(self, provider: str) -> bool:
        s = settings()
        return {"gemini": bool(s.gemini_api_key), "groq": bool(s.groq_api_key), "ollama": bool(s.ollama_url)}.get(provider, False)

    def _call(self, provider: str, system: str, user: str) -> tuple[str, str, int, int]:
        s = settings()
        if provider == "gemini":
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{s.gemini_model}:generateContent"
            body = {"systemInstruction": {"parts": [{"text": system}]},
                    "contents": [{"role": "user", "parts": [{"text": user}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}}
            d = _check(httpx.post(url, json=body, headers={"x-goog-api-key": s.gemini_api_key}, timeout=s.llm_timeout), provider)
            try:
                text = d["candidates"][0]["content"]["parts"][0]["text"]
            except (KeyError, IndexError):
                raise ProviderError("gemini returned no candidates (possibly blocked)")
            u = d.get("usageMetadata", {})
            return text, s.gemini_model, u.get("promptTokenCount", 0), u.get("candidatesTokenCount", 0)
        if provider == "groq":
            body = {"model": s.groq_model, "temperature": 0.1, "response_format": {"type": "json_object"},
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
            d = _check(httpx.post("https://api.groq.com/openai/v1/chat/completions", json=body,
                                  headers={"Authorization": f"Bearer {s.groq_api_key}"}, timeout=s.llm_timeout), provider)
            u = d.get("usage", {})
            return d["choices"][0]["message"]["content"], s.groq_model, u.get("prompt_tokens", 0), u.get("completion_tokens", 0)
        if provider == "ollama":
            body = {"model": s.ollama_model, "stream": False, "format": "json", "options": {"temperature": 0.1},
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
            d = _check(httpx.post(f"{s.ollama_url.rstrip('/')}/api/chat", json=body, timeout=max(s.llm_timeout, 120)), provider)
            return d["message"]["content"], s.ollama_model, d.get("prompt_eval_count", 0), d.get("eval_count", 0)
        raise ProviderError(f"unknown provider {provider}", retryable=False)

    def generate_json(self, node: str, system: str, user: str, schema: Type[T]) -> T:
        s = settings()
        system = f"{system}\n\nReturn ONLY a JSON object matching this JSON Schema:\n{json.dumps(schema.model_json_schema())}"
        errors: list[str] = []
        for provider in s.llm_providers:
            if not self.configured(provider):
                continue
            prompt = user
            for attempt in range(s.llm_retries):
                t0 = time.time()
                try:
                    text, model, i, o = self._call(provider, system, prompt)
                    price = LIST_PRICES.get(provider, (0, 0))
                    record_generation(provider, model, i, o, (i * price[0] + o * price[1]) / 1e6, time.time() - t0, True)
                    try:
                        return schema.model_validate_json(_extract_json(text))
                    except (ValidationError, ValueError) as e:
                        # one in-place repair attempt with the validation error, then retry loop continues
                        prompt = f"{user}\n\nYour previous reply was invalid ({str(e)[:300]}). Reply with valid JSON only."
                        errors.append(f"{provider}: invalid output ({type(e).__name__})")
                except (ProviderError, httpx.TimeoutException, httpx.TransportError) as e:
                    record_generation(provider, "", 0, 0, 0.0, time.time() - t0, False)
                    errors.append(f"{provider}: {e}")
                    if isinstance(e, ProviderError) and not e.retryable:
                        break
                    time.sleep(min(2 ** attempt, 8))
        raise LLMUnavailable("All LLM providers failed. " + " | ".join(errors[-4:]) if errors else
                             "No LLM provider is configured. Set GEMINI_API_KEY, GROQ_API_KEY or OLLAMA_URL.")

    def embed(self, text: str) -> list[float] | None:
        s = settings()
        if not s.gemini_api_key:
            return None
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{s.embedding_model}:embedContent"
            body = {"content": {"parts": [{"text": text[:8000]}]}, "outputDimensionality": 768}
            d = _check(httpx.post(url, json=body, headers={"x-goog-api-key": s.gemini_api_key}, timeout=20), "gemini")
            return d["embedding"]["values"]
        except Exception:
            return None


_llm = LLMClient()


def get_llm():
    return _llm


def set_llm(client) -> None:
    """Swap the client (tests and the offline eval use a deterministic fake)."""
    global _llm
    _llm = client
