from __future__ import annotations

import json
from typing import Any, AsyncIterator, Dict, Iterator, Optional

from .errors import APIConnectionError, make_status_error


def parse_sse_line(line: str) -> Optional[Dict[str, Any]]:
    """Parse one SSE line. Returns a chunk dict, ``{}`` for [DONE], ``None`` to skip."""
    if not line or line.startswith(":") or not line.startswith("data:"):
        return None
    data = line[5:].strip()
    if data == "[DONE]":
        return {}
    try:
        return json.loads(data)
    except json.JSONDecodeError:
        return None


def _check(resp: Any, body: Any) -> None:
    raise make_status_error(resp.status_code, body, resp.headers.get("x-request-id"))


class Stream:
    """Iterator over streamed chat completion chunks (dicts)."""

    def __init__(self, response: Any) -> None:
        self._response = response

    def __iter__(self) -> Iterator[Dict[str, Any]]:
        import httpx
        try:
            for line in self._response.iter_lines():
                chunk = parse_sse_line(line)
                if chunk is None:
                    continue
                if chunk == {}:
                    break
                if "error" in chunk and "choices" not in chunk:
                    _check(self._response, chunk)
                yield chunk
        except httpx.TransportError as exc:
            raise APIConnectionError(str(exc)) from exc
        finally:
            self.close()

    def close(self) -> None:
        self._response.close()

    def __enter__(self) -> "Stream":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


class AsyncStream:
    """Async iterator over streamed chat completion chunks (dicts)."""

    def __init__(self, response: Any) -> None:
        self._response = response

    async def __aiter__(self) -> AsyncIterator[Dict[str, Any]]:
        import httpx
        try:
            async for line in self._response.aiter_lines():
                chunk = parse_sse_line(line)
                if chunk is None:
                    continue
                if chunk == {}:
                    break
                if "error" in chunk and "choices" not in chunk:
                    _check(self._response, chunk)
                yield chunk
        except httpx.TransportError as exc:
            raise APIConnectionError(str(exc)) from exc
        finally:
            await self.aclose()

    async def aclose(self) -> None:
        await self._response.aclose()

    async def __aenter__(self) -> "AsyncStream":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()
