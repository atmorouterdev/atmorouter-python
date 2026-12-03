"""AtmoRouter: small Python client for https://atmorouter.dev (OpenAI-compatible API)."""
__version__ = "0.1.0"

from ._client import DEFAULT_BASE_URL, AsyncAtmoRouter, AtmoRouter  # noqa: E402
from .errors import (  # noqa: E402
    APIConnectionError,
    APIStatusError,
    AtmoRouterError,
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    RateLimitError,
)
from .pricing import estimate_cost, get_pricing  # noqa: E402

__all__ = [
    "AtmoRouter", "AsyncAtmoRouter", "DEFAULT_BASE_URL", "estimate_cost", "get_pricing",
    "AtmoRouterError", "APIConnectionError", "APIStatusError", "AuthenticationError",
    "BadRequestError", "InternalServerError", "RateLimitError", "__version__",
]
