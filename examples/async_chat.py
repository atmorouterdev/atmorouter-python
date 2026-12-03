import asyncio

from atmorouter import AsyncAtmoRouter


async def main() -> None:
    async with AsyncAtmoRouter() as client:
        r = await client.chat.completions.create(
            model="grok/grok-4.6",
            messages=[{"role": "user", "content": "Name one prime number."}],
            max_tokens=200,
        )
        print(r["choices"][0]["message"]["content"])


asyncio.run(main())
