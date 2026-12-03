"""Cost helpers based on the per-model pricing returned by ``/v1/models``.

Prices are USD per 1,000,000 tokens. The amount actually charged for a request is
always the one reported by the API (``X-Atmorouter-Cost`` header or the final
``usage.cost`` of a stream); ``estimate_cost`` is only a quick estimate from the
listed rates.
"""
from __future__ import annotations

from typing import Any, Mapping, Optional

PER_MILLION = 1_000_000


def get_pricing(model: Mapping[str, Any]) -> Optional[Mapping[str, float]]:
    """Return the ``pricing`` object of a model entry, or ``None`` if absent."""
    pricing = model.get("pricing")
    return pricing if isinstance(pricing, Mapping) else None


def estimate_cost(model: Mapping[str, Any], input_tokens: int, output_tokens: int,
                  cached_input_tokens: int = 0) -> Optional[float]:
    """Estimate USD cost for a call from a model entry returned by ``list_models``.

    ``cached_input_tokens`` is the part of ``input_tokens`` billed at the cached rate.
    Returns ``None`` when the model entry has no pricing.
    """
    p = get_pricing(model)
    if p is None:
        return None
    if cached_input_tokens < 0 or cached_input_tokens > input_tokens:
        raise ValueError("cached_input_tokens must be between 0 and input_tokens")
    inp = float(p.get("input", 0.0))
    out = float(p.get("output", 0.0))
    cached = float(p.get("cached_input", inp))
    total = ((input_tokens - cached_input_tokens) * inp
             + cached_input_tokens * cached
             + output_tokens * out)
    return total / PER_MILLION
