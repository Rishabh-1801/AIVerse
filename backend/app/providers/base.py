from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional


def estimate_tokens(text: str) -> int:
    """Fast deterministic token approximation (~4 chars/token) when provider omits usage."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


def estimate_cost_usd(
    input_tokens: int,
    output_tokens: int,
    input_cost_per_1m: float,
    output_cost_per_1m: float,
) -> float:
    return round((input_tokens / 1_000_000.0) * input_cost_per_1m + (output_tokens / 1_000_000.0) * output_cost_per_1m, 8)


@dataclass
class ProviderResponse:
    text: str
    model_id: str
    provider_type: str
    latency_ms: float
    input_tokens: int
    output_tokens: int
    cost_usd: float
    execution_mode: str  # "live" | "demo"
    is_demo: bool = False
    raw_metadata: dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None


class ProviderError(RuntimeError):
    """Structured error raised when a real provider cannot be invoked."""

    def __init__(self, message: str, code: str = "provider_error", status_code: int = 502):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


class BaseProviderAdapter(ABC):
    provider_type: str

    @abstractmethod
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
        raise NotImplementedError
