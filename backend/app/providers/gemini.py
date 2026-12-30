from __future__ import annotations

import time
from typing import Optional

import httpx

from app.providers.base import BaseProviderAdapter, ProviderError, ProviderResponse, estimate_cost_usd, estimate_tokens


class GeminiProviderAdapter(BaseProviderAdapter):
    provider_type = "gemini"

    def __init__(self, api_key: str, base_url: Optional[str] = None):
        self.api_key = api_key
        self.base_url = (base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")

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
                "Google Gemini API key is missing. Configure GEMINI_API_KEY in .env or Settings → Providers.",
                code="missing_api_key",
                status_code=400,
            )

        url = f"{self.base_url}/models/{model_id}:generateContent"
        payload: dict = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
        }
        if system_prompt:
            payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}

        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                # Pass API key in header (never query string) so it cannot leak into HTTP access/debug logs
                resp = await client.post(url, headers={"x-goog-api-key": self.api_key}, json=payload)
        except httpx.TimeoutException as exc:
            raise ProviderError(f"Gemini API request timed out: {exc}", code="timeout", status_code=504) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Gemini network error: {exc}", code="network_error", status_code=502) from exc

        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        if resp.status_code == 429:
            err_msg = ""
            try:
                err_msg = (resp.json().get("error") or {}).get("message") or ""
            except Exception:
                err_msg = resp.text[:250]
            raise ProviderError(
                f"Gemini HTTP 429: {err_msg or 'Rate limit or quota exceeded.'}",
                code="rate_limit",
                status_code=429,
            )
        if resp.status_code >= 400:
            raise ProviderError(f"Gemini API error ({resp.status_code}): {resp.text[:300]}", code="api_error", status_code=resp.status_code)

        data = resp.json()
        candidates = data.get("candidates") or []
        parts = (candidates[0].get("content") or {}).get("parts") or [] if candidates else []
        text = "".join(p.get("text", "") for p in parts).strip() or "(Empty response)"
        usage = data.get("usageMetadata") or {}
        in_tok = int(usage.get("promptTokenCount") or estimate_tokens(prompt))
        out_tok = int(usage.get("candidatesTokenCount") or estimate_tokens(text))
        cost = estimate_cost_usd(in_tok, out_tok, input_cost_per_1m, output_cost_per_1m)

        return ProviderResponse(
            text=text,
            model_id=model_id,
            provider_type="gemini",
            latency_ms=latency_ms,
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_usd=cost,
            execution_mode="live",
            is_demo=False,
            raw_metadata={"finish_reason": candidates[0].get("finishReason") if candidates else None},
        )
