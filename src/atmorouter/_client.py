from __future__ import annotations

import asyncio
import os
import time
from typing import Any, Dict, Iterable, List, Mapping, Optional, Union

import httpx

from . import __version__
from ._streaming import AsyncStream, Stream
from .errors import APIConnectionError, AtmoRouterError, make_status_error

DEFAULT_BASE_URL = "https://atmorouter.dev/v1"
DEFAULT_TIMEOUT = 600.0
DEFAULT_MAX_RETRIES = 2
_RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504}

Message = Mapping[str, Any]


def _resolve(api_key: Optional[str], base_url: Optional[str]) -> "tuple[str, str]":
    key = api_key or os.environ.get("ATMOROUTER_API_KEY")
    if not key:
        raise AtmoRouterError(
            "No API key. Pass api_key=... or set the ATMOROUTER_API_KEY environment variable.")
    url = (base_url or os.environ.get("ATMOROUTER_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    return key, url


def _headers(key: str, extra: Optional[Mapping[str, str]]) -> Dict[str, str]:
    h = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": f"atmorouter-python/{__version__}",
    }
    if extra:
        h.update(extra)
    return h


def _body(model: str, messages: Iterable[Message], stream: bool,
          extra: Dict[str, Any]) -> Dict[str, Any]:
    body: Dict[str, Any] = {"model": model, "messages": list(messages)}
    body.update({k: v for k, v in extra.items() if v is not None})
    if stream:
        body["stream"] = True
        body.setdefault("stream_options", {"include_usage": True})
    return body


def _parse_error(resp: httpx.Response) -> Exception:
    try:
        data: Any = resp.json()
    except ValueError:
        data = resp.text
    return make_status_error(resp.status_code, data, resp.headers.get("x-request-id"))


def _retry_delay(attempt: int, resp: Optional[httpx.Response]) -> float:
    if resp is not None:
        ra = resp.headers.get("retry-after")
        if ra:
            try:
                return min(float(ra), 30.0)
            except ValueError:
                pass
    return min(0.5 * (2 ** attempt), 8.0)


def _finish(resp: httpx.Response) -> Dict[str, Any]:
    data = resp.json()
    cost = resp.headers.get("x-atmorouter-cost")
    if cost is not None and isinstance(data, dict):
        try:
            data["atmorouter_cost"] = float(cost)
        except ValueError:
            pass
    return data


class _Base:
    def __init__(self, api_key: Optional[str], base_url: Optional[str], timeout: float,
                 max_retries: int, default_headers: Optional[Mapping[str, str]]) -> None:
        self.api_key, self.base_url = _resolve(api_key, base_url)
        self.timeout = timeout
        self.max_retries = max_retries
        self._headers = _headers(self.api_key, default_headers)


class _Completions:
    def __init__(self, client: "AtmoRouter") -> None:
        self._c = client

    def create(self, *, model: str, messages: Iterable[Message], stream: bool = False,
               temperature: Optional[float] = None, max_tokens: Optional[int] = None,
               top_p: Optional[float] = None, stop: Union[str, List[str], None] = None,
               tools: Optional[List[Mapping[str, Any]]] = None,
               tool_choice: Any = None, response_format: Optional[Mapping[str, Any]] = None,
               **extra: Any) -> Union[Dict[str, Any], Stream]:
        """Create a chat completion. With ``stream=True`` returns an iterator of chunks."""
        extra.update(temperature=temperature, max_tokens=max_tokens, top_p=top_p, stop=stop,
                     tools=tools, tool_choice=tool_choice, response_format=response_format)
        body = _body(model, messages, stream, extra)
        if stream:
            return Stream(self._c._send("POST", "/chat/completions", json=body, stream=True))
        return _finish(self._c._send("POST", "/chat/completions", json=body))


class _Chat:
    def __init__(self, client: "AtmoRouter") -> None:
        self.completions = _Completions(client)


class AtmoRouter(_Base):
    """Synchronous client.

    >>> client = AtmoRouter()  # reads ATMOROUTER_API_KEY
    >>> r = client.chat.completions.create(model="zai/glm-5.4",
    ...     messages=[{"role": "user", "content": "Hello"}])
    """

    def __init__(self, api_key: Optional[str] = None, *, base_url: Optional[str] = None,
                 timeout: float = DEFAULT_TIMEOUT, max_retries: int = DEFAULT_MAX_RETRIES,
                 default_headers: Optional[Mapping[str, str]] = None,
                 http_client: Optional[httpx.Client] = None) -> None:
        super().__init__(api_key, base_url, timeout, max_retries, default_headers)
        self._http = http_client or httpx.Client(timeout=timeout)
        self.chat = _Chat(self)

    def _send(self, method: str, path: str, *, json: Any = None,
              stream: bool = False) -> httpx.Response:
        url = self.base_url + path
        attempt = 0
        while True:
            resp: Optional[httpx.Response] = None
            try:
                req = self._http.build_request(method, url, json=json, headers=self._headers,
                                               timeout=self.timeout)
                resp = self._http.send(req, stream=stream)
            except httpx.TransportError as exc:
                if attempt >= self.max_retries:
                    raise APIConnectionError(str(exc)) from exc
                time.sleep(_retry_delay(attempt, None))
                attempt += 1
                continue
            if resp.status_code < 400:
                return resp
            if stream:
                resp.read()
            if resp.status_code in _RETRY_STATUS and attempt < self.max_retries:
                delay = _retry_delay(attempt, resp)
                resp.close()
                time.sleep(delay)
                attempt += 1
                continue
            err = _parse_error(resp)
            resp.close()
            raise err

    def list_models(self) -> List[Dict[str, Any]]:
        """Return the live model catalog (``data`` of ``GET /v1/models``)."""
        return list(self._send("GET", "/models").json().get("data", []))

    def get_model(self, model_id: str) -> Optional[Dict[str, Any]]:
        """Return one model entry by id, or ``None``."""
        return next((m for m in self.list_models() if m.get("id") == model_id), None)

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "AtmoRouter":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


class _AsyncCompletions:
    def __init__(self, client: "AsyncAtmoRouter") -> None:
        self._c = client

    async def create(self, *, model: str, messages: Iterable[Message], stream: bool = False,
                     temperature: Optional[float] = None, max_tokens: Optional[int] = None,
                     top_p: Optional[float] = None, stop: Union[str, List[str], None] = None,
                     tools: Optional[List[Mapping[str, Any]]] = None,
                     tool_choice: Any = None,
                     response_format: Optional[Mapping[str, Any]] = None,
                     **extra: Any) -> Union[Dict[str, Any], AsyncStream]:
        """Async version of ``AtmoRouter.chat.completions.create``."""
        extra.update(temperature=temperature, max_tokens=max_tokens, top_p=top_p, stop=stop,
                     tools=tools, tool_choice=tool_choice, response_format=response_format)
        body = _body(model, messages, stream, extra)
        if stream:
            return AsyncStream(await self._c._send("POST", "/chat/completions", json=body,
                                                   stream=True))
        return _finish(await self._c._send("POST", "/chat/completions", json=body))


class _AsyncChat:
    def __init__(self, client: "AsyncAtmoRouter") -> None:
        self.completions = _AsyncCompletions(client)


class AsyncAtmoRouter(_Base):
    """Asynchronous client with the same surface as :class:`AtmoRouter`."""

    def __init__(self, api_key: Optional[str] = None, *, base_url: Optional[str] = None,
                 timeout: float = DEFAULT_TIMEOUT, max_retries: int = DEFAULT_MAX_RETRIES,
                 default_headers: Optional[Mapping[str, str]] = None,
                 http_client: Optional[httpx.AsyncClient] = None) -> None:
        super().__init__(api_key, base_url, timeout, max_retries, default_headers)
        self._http = http_client or httpx.AsyncClient(timeout=timeout)
        self.chat = _AsyncChat(self)

    async def _send(self, method: str, path: str, *, json: Any = None,
                    stream: bool = False) -> httpx.Response:
        url = self.base_url + path
        attempt = 0
        while True:
            resp: Optional[httpx.Response] = None
            try:
                req = self._http.build_request(method, url, json=json, headers=self._headers,
                                               timeout=self.timeout)
                resp = await self._http.send(req, stream=stream)
            except httpx.TransportError as exc:
                if attempt >= self.max_retries:
                    raise APIConnectionError(str(exc)) from exc
                await asyncio.sleep(_retry_delay(attempt, None))
                attempt += 1
                continue
            if resp.status_code < 400:
                return resp
            if stream:
                await resp.aread()
            if resp.status_code in _RETRY_STATUS and attempt < self.max_retries:
                delay = _retry_delay(attempt, resp)
                await resp.aclose()
                await asyncio.sleep(delay)
                attempt += 1
                continue
            err = _parse_error(resp)
            await resp.aclose()
            raise err

    async def list_models(self) -> List[Dict[str, Any]]:
        """Return the live model catalog (``data`` of ``GET /v1/models``)."""
        return list((await self._send("GET", "/models")).json().get("data", []))

    async def get_model(self, model_id: str) -> Optional[Dict[str, Any]]:
        return next((m for m in await self.list_models() if m.get("id") == model_id), None)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> "AsyncAtmoRouter":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()
