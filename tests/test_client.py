import json

import httpx
import pytest

from atmorouter import (APIConnectionError, AsyncAtmoRouter, AtmoRouter, AtmoRouterError,
                        AuthenticationError, RateLimitError, estimate_cost)

MODELS = {"data": [{"id": "zai/glm-5.4", "pricing": {"input": 2.0, "output": 4.0, "cached_input": 0.5}},
                   {"id": "x/nopricing"}]}
CHAT = {"id": "c1", "choices": [{"message": {"role": "assistant", "content": "hi"}}],
        "usage": {"prompt_tokens": 3, "completion_tokens": 1}}
SSE = ('data: {"choices":[{"delta":{"content":"he"}}]}\n\n'
       ': keepalive\n\n'
       'data: {"choices":[{"delta":{"content":"llo"}}]}\n\n'
       'data: {"choices":[],"usage":{"cost":0.001}}\n\n'
       'data: [DONE]\n\n')
MSGS = [{"role": "user", "content": "hello"}]


def make(handler, **kw):
    return AtmoRouter("k", http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kw)


def test_requires_key(monkeypatch):
    monkeypatch.delenv("ATMOROUTER_API_KEY", raising=False)
    with pytest.raises(AtmoRouterError):
        AtmoRouter()


def test_env_key_and_default_base(monkeypatch):
    monkeypatch.setenv("ATMOROUTER_API_KEY", "envkey")
    c = AtmoRouter()
    assert c.base_url == "https://atmorouter.dev/v1" and c.api_key == "envkey"


def test_chat_and_cost_header():
    seen = {}

    def h(req):
        seen["url"] = str(req.url)
        seen["auth"] = req.headers["authorization"]
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json=CHAT, headers={"X-Atmorouter-Cost": "0.0004"})

    r = make(h).chat.completions.create(model="zai/glm-5.4", messages=MSGS, temperature=0.2)
    assert seen["url"] == "https://atmorouter.dev/v1/chat/completions"
    assert seen["auth"] == "Bearer k"
    assert seen["body"]["temperature"] == 0.2 and "max_tokens" not in seen["body"]
    assert r["choices"][0]["message"]["content"] == "hi"
    assert r["atmorouter_cost"] == pytest.approx(0.0004)


def test_stream():
    def h(req):
        body = json.loads(req.content)
        assert body["stream"] is True and body["stream_options"] == {"include_usage": True}
        return httpx.Response(200, text=SSE, headers={"content-type": "text/event-stream"})

    chunks = list(make(h).chat.completions.create(model="m", messages=MSGS, stream=True))
    text = "".join(c["choices"][0]["delta"].get("content", "") for c in chunks if c["choices"])
    assert text == "hello" and chunks[-1]["usage"]["cost"] == 0.001


def test_list_and_get_model():
    c = make(lambda r: httpx.Response(200, json=MODELS))
    assert [m["id"] for m in c.list_models()] == ["zai/glm-5.4", "x/nopricing"]
    assert c.get_model("zai/glm-5.4")["id"] == "zai/glm-5.4"
    assert c.get_model("nope") is None


def test_errors_mapping():
    c = make(lambda r: httpx.Response(401, json={"error": {"message": "bad key"}}))
    with pytest.raises(AuthenticationError) as e:
        c.chat.completions.create(model="m", messages=MSGS)
    assert e.value.status_code == 401 and "bad key" in str(e.value)


def test_stream_error_status():
    c = make(lambda r: httpx.Response(401, json={"error": {"message": "nope"}}))
    with pytest.raises(AuthenticationError):
        c.chat.completions.create(model="m", messages=MSGS, stream=True)


def test_retry_then_success(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    calls = []

    def h(req):
        calls.append(1)
        return httpx.Response(429, json={"error": "slow"}) if len(calls) < 3 else httpx.Response(200, json=CHAT)

    assert make(h).chat.completions.create(model="m", messages=MSGS)["id"] == "c1"
    assert len(calls) == 3


def test_retry_exhausted(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    c = make(lambda r: httpx.Response(429, json={"error": "slow"}), max_retries=1)
    with pytest.raises(RateLimitError):
        c.chat.completions.create(model="m", messages=MSGS)


def test_connection_error(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)

    def h(req):
        raise httpx.ConnectError("boom")

    with pytest.raises(APIConnectionError):
        make(h, max_retries=1).chat.completions.create(model="m", messages=MSGS)


def test_estimate_cost():
    m = MODELS["data"][0]
    assert estimate_cost(m, 1_000_000, 1_000_000) == pytest.approx(6.0)
    assert estimate_cost(m, 1_000_000, 0, cached_input_tokens=500_000) == pytest.approx(1.25)
    assert estimate_cost(MODELS["data"][1], 10, 10) is None
    with pytest.raises(ValueError):
        estimate_cost(m, 10, 10, cached_input_tokens=11)


async def test_async_chat_and_stream():
    def h(req):
        if json.loads(req.content).get("stream"):
            return httpx.Response(200, text=SSE)
        return httpx.Response(200, json=CHAT)

    async with AsyncAtmoRouter("k", http_client=httpx.AsyncClient(transport=httpx.MockTransport(h))) as c:
        assert (await c.chat.completions.create(model="m", messages=MSGS))["id"] == "c1"
        s = await c.chat.completions.create(model="m", messages=MSGS, stream=True)
        out = [x async for x in s]
        assert len(out) == 3


async def test_async_models_and_error():
    def h(req):
        if req.url.path.endswith("/models"):
            return httpx.Response(200, json=MODELS)
        return httpx.Response(401, json={"error": {"message": "x"}})

    c = AsyncAtmoRouter("k", http_client=httpx.AsyncClient(transport=httpx.MockTransport(h)))
    assert len(await c.list_models()) == 2
    with pytest.raises(AuthenticationError):
        await c.chat.completions.create(model="m", messages=MSGS)
    await c.aclose()
