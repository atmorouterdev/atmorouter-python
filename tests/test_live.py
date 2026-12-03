"""Live tests against the real API. Run with: ATMOROUTER_API_KEY=... pytest -m live"""
import os

import pytest

from atmorouter import AsyncAtmoRouter, AtmoRouter, estimate_cost

pytestmark = [pytest.mark.live,
              pytest.mark.skipif(not os.environ.get("ATMOROUTER_API_KEY"), reason="no key")]
MSGS = [{"role": "user", "content": "Reply with the single word: pong"}]
MODEL = os.environ.get("ATMOROUTER_TEST_MODEL", "zai/glm-5.4")


def test_models_and_pricing():
    with AtmoRouter() as c:
        models = c.list_models()
        ids = {m["id"] for m in models}
        assert len(models) > 0 and MODEL in ids
        assert estimate_cost(next(m for m in models if m["id"] == MODEL), 1000, 1000) is not None


def test_chat_and_stream():
    with AtmoRouter() as c:
        r = c.chat.completions.create(model=MODEL, messages=MSGS, max_tokens=200)
        assert r["choices"][0]["message"]
        got = [x for x in c.chat.completions.create(model=MODEL, messages=MSGS, max_tokens=200, stream=True)]
        assert got


async def test_async_chat():
    async with AsyncAtmoRouter() as c:
        r = await c.chat.completions.create(model=MODEL, messages=MSGS, max_tokens=200)
        assert r["choices"]


def test_openai_package_compat():
    openai = pytest.importorskip("openai")
    c = openai.OpenAI(base_url="https://atmorouter.dev/v1", api_key=os.environ["ATMOROUTER_API_KEY"])
    r = c.chat.completions.create(model=MODEL, messages=MSGS, max_tokens=200)
    assert r.choices
