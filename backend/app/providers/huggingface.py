from __future__ import annotations

import asyncio
import time
from typing import Optional

import httpx

from app.providers.base import BaseProviderAdapter, ProviderError, ProviderResponse, estimate_cost_usd, estimate_tokens


class HuggingFaceProviderAdapter(BaseProviderAdapter):
    """Supports Hugging Face Inference API (when token configured) or local Transformers pipeline."""

    provider_type = "huggingface"

    def __init__(self, api_key: str = "", base_url: Optional[str] = None):
        self.api_key = api_key
        self.base_url = (base_url or "https://api-inference.huggingface.co/models").rstrip("/")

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
        full_prompt = f"{system_prompt}\n\n{prompt}".strip() if system_prompt else prompt
        if self.api_key:
            return await self._call_inference_api(
                model_id=model_id,
                prompt=full_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
                input_cost_per_1m=input_cost_per_1m,
                output_cost_per_1m=output_cost_per_1m,
            )

        # Fallback to local transformers if installed
        try:
            import transformers  # noqa: F401
        except ImportError as exc:
            raise ProviderError(
                "Hugging Face API token is missing and local 'transformers' is not installed. "
                "Set HUGGINGFACE_API_TOKEN or install backend/requirements-ml.txt.",
                code="missing_dependency",
                status_code=400,
            ) from exc

        return await asyncio.to_thread(
            self._run_local_pipeline,
            model_id,
            full_prompt,
            temperature,
            max_tokens,
            input_cost_per_1m,
            output_cost_per_1m,
        )

    async def _call_inference_api(
        self,
        *,
        model_id: str,
        prompt: str,
        temperature: float,
        max_tokens: int,
        input_cost_per_1m: float,
        output_cost_per_1m: float,
    ) -> ProviderResponse:
        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.post(
                    f"{self.base_url}/{model_id}",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json={
                        "inputs": prompt,
                        "parameters": {
                            "max_new_tokens": max_tokens,
                            "temperature": max(0.01, temperature),
                            "return_full_text": False,
                        },
                    },
                )
        except httpx.HTTPError as exc:
            raise ProviderError(f"Hugging Face API error: {exc}", code="network_error", status_code=502) from exc

        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        if resp.status_code == 429:
            raise ProviderError("Hugging Face rate limit exceeded (HTTP 429).", code="rate_limit", status_code=429)
        if resp.status_code >= 400:
            raise ProviderError(f"Hugging Face error ({resp.status_code}): {resp.text[:300]}", code="api_error", status_code=resp.status_code)

        data = resp.json()
        if isinstance(data, list) and data:
            text = (data[0].get("generated_text") or "").strip()
        elif isinstance(data, dict):
            text = (data.get("generated_text") or "").strip()
        else:
            text = str(data)

        in_tok = estimate_tokens(prompt)
        out_tok = estimate_tokens(text)
        cost = estimate_cost_usd(in_tok, out_tok, input_cost_per_1m, output_cost_per_1m)
        return ProviderResponse(
            text=text or "(Empty response)",
            model_id=model_id,
            provider_type="huggingface",
            latency_ms=latency_ms,
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_usd=cost,
            execution_mode="live",
            is_demo=False,
            raw_metadata={"runtime": "hf_inference_api"},
        )

    def _run_local_pipeline(
        self,
        model_id: str,
        prompt: str,
        temperature: float,
        max_tokens: int,
        input_cost_per_1m: float,
        output_cost_per_1m: float,
    ) -> ProviderResponse:
        from transformers import pipeline

        start = time.perf_counter()
        generator = pipeline("text-generation", model=model_id)
        output = generator(prompt, max_new_tokens=max_tokens, do_sample=temperature > 0, temperature=max(0.01, temperature))
        raw_text = output[0]["generated_text"]
        text = raw_text[len(prompt) :].strip() if raw_text.startswith(prompt) else raw_text.strip()
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        in_tok = estimate_tokens(prompt)
        out_tok = estimate_tokens(text)
        cost = estimate_cost_usd(in_tok, out_tok, input_cost_per_1m, output_cost_per_1m)
        return ProviderResponse(
            text=text,
            model_id=model_id,
            provider_type="huggingface",
            latency_ms=latency_ms,
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_usd=cost,
            execution_mode="live",
            is_demo=False,
            raw_metadata={"runtime": "local_transformers"},
        )
