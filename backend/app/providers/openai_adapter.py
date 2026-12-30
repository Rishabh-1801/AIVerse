from __future__ import annotations

import time
from typing import Optional

import httpx

from app.providers.base import BaseProviderAdapter, ProviderError, ProviderResponse, estimate_cost_usd, estimate_tokens


class OpenAIProviderAdapter(BaseProviderAdapter):
    provider_type = "openai"

    def __init__(self, api_key: str, base_url: Optional[str] = None):
        self.api_key = api_key
        self.base_url = (base_url or "https://api.openai.com/v1").rstrip("/")

    async def generate(
        self,
        *,
        model_id: str,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.2,
        max_tokens: int = 512,
        input_cost_per_1m: float = 0.0,
        output_cost_per_1m: float = 0.0,
    ) -> ProviderResponse:
        if not self.api_key:
            raise ProviderError(
                "OpenAI API key is missing. Configure OPENAI_API_KEY in .env or Settings → Providers.",
                code="missing_api_key",
                status_code=400,
            )

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                resp = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                    json={
                        "model": model_id,
                        "messages": messages,
                        "temperature": temperature,
                        "max_tokens": max_tokens,
                    },
                )
        except httpx.TimeoutException as exc:
            raise ProviderError(f"OpenAI API request timed out: {exc}", code="timeout", status_code=504) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"OpenAI network error: {exc}", code="network_error", status_code=502) from exc

        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        if resp.status_code == 429:
            err_msg = ""
            try:
                err_msg = (resp.json().get("error") or {}).get("message") or ""
            except Exception:
                err_msg = resp.text[:250]
            raise ProviderError(
                f"OpenAI HTTP 429: {err_msg or 'Rate limit or quota exceeded.'}",
                code="rate_limit",
                status_code=429,
            )
        if resp.status_code >= 400:
            raise ProviderError(f"OpenAI API error ({resp.status_code}): {resp.text[:300]}", code="api_error", status_code=resp.status_code)

        data = resp.json()
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        text = (msg.get("content") or "").strip()
        if not text and msg.get("reasoning"):
            text = str(msg.get("reasoning")).strip()
        if not text:
            text = "(Model used all max_tokens for internal reasoning — increase Max Tokens and retry.)"
        usage = data.get("usage") or {}
        in_tok = int(usage.get("prompt_tokens") or estimate_tokens(prompt))
        out_tok = int(usage.get("completion_tokens") or estimate_tokens(text))
        cost = estimate_cost_usd(in_tok, out_tok, input_cost_per_1m, output_cost_per_1m)

        return ProviderResponse(
            text=text,
            model_id=model_id,
            provider_type="openai",
            latency_ms=latency_ms,
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_usd=cost,
            execution_mode="live",
            is_demo=False,
            raw_metadata={"finish_reason": choice.get("finish_reason")},
        )
