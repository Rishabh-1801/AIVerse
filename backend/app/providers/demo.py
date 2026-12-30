from __future__ import annotations

import hashlib
import re
import time

from app.providers.base import BaseProviderAdapter, ProviderResponse, estimate_cost_usd, estimate_tokens


class DemoProviderAdapter(BaseProviderAdapter):
    """
    Deterministic Local Demo Mode adapter.
    Used ONLY when explicitly requested or when provider credentials are missing
    and demo fallback is enabled. Every response is clearly flagged is_demo=True.
    """

    provider_type = "demo"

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
        start = time.perf_counter()
        seed = int(hashlib.sha256(f"{model_id}:{prompt}".encode("utf-8")).hexdigest()[:8], 16)
        # Extract key content sentences if context is embedded inside prompt
        context_match = re.search(r"Context:\s*(.+?)(?:\n\s*Question:|\n\s*Answer:|$)", prompt, flags=re.IGNORECASE | re.DOTALL)
        question_match = re.search(r"Question:\s*(.+)$", prompt, flags=re.IGNORECASE | re.DOTALL)
        question = question_match.group(1).strip() if question_match else prompt.strip()
        context = context_match.group(1).strip() if context_match else ""

        q_words = [w for w in re.findall(r"[a-zA-Z0-9]+", question.lower()) if len(w) > 3]
        if context:
            sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", context) if len(s.strip()) > 12]
            scored = sorted(
                sentences,
                key=lambda s: sum(1 for w in q_words if w in s.lower()),
                reverse=True,
            )
            top = scored[:2] if scored else [context[:240]]
            body = " ".join(top)
            if "mini" in model_id or "flash" in model_id or "haiku" in model_id:
                text = f"[DEMO MODE · {model_id}] Based on the provided context: {body}"
            else:
                text = (
                    f"[DEMO MODE · {model_id}] Grounded answer from the provided reference context: {body} "
                    f"(Note: simulated response because no live API credential is configured for this model.)"
                )
        else:
            focus = question[:180].replace("\n", " ")
            style_idx = seed % 3
            if "gemini" in model_id:
                text = (
                    f"[DEMO MODE · {model_id}] Structured analysis for: \"{focus}\". "
                    "Key considerations include empirical grounding, latency-cost trade-offs, and reproducible "
                    "evaluation against verified ground-truth datasets rather than subjective impressions."
                )
            elif "gpt" in model_id:
                text = (
                    f"[DEMO MODE · {model_id}] Concise response to: \"{focus}\". "
                    "To assess this reliably, decompose the prompt into verifiable claims, compare outputs "
                    "against reference evidence, and record token consumption plus exact latency per run."
                )
            elif style_idx == 0:
                text = (
                    f"[DEMO MODE · {model_id}] Local simulated output for: \"{focus}\". "
                    "Configure provider API keys in Settings or .env to run live inference with real model outputs."
                )
            else:
                text = (
                    f"[DEMO MODE · {model_id}] Deterministic demo evaluation response covering: \"{focus}\". "
                    "Recommend verifying factual claims with the Hallucination Lab and grounding against source chunks."
                )

        if len(text) > max_tokens * 4:
            text = text[: max_tokens * 4]

        in_tok = estimate_tokens((system_prompt + "\n" + prompt).strip())
        out_tok = estimate_tokens(text)
        cost = estimate_cost_usd(in_tok, out_tok, input_cost_per_1m, output_cost_per_1m)
        latency_ms = max(0.5, round((time.perf_counter() - start) * 1000, 2))
        return ProviderResponse(
            text=text,
            model_id=model_id,
            provider_type="demo",
            latency_ms=latency_ms,
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_usd=cost,
            execution_mode="demo",
            is_demo=True,
            raw_metadata={"note": "Simulated local demo response; configure real provider credentials for live inference."},
        )
