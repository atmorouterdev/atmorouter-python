from atmorouter import AtmoRouter

client = AtmoRouter()
for chunk in client.chat.completions.create(
    model="zai/glm-5.4",
    messages=[{"role": "user", "content": "Count from 1 to 5."}],
    max_tokens=300,
    stream=True,
):
    if chunk.get("choices"):
        print(chunk["choices"][0]["delta"].get("content") or "", end="", flush=True)
    elif chunk.get("usage"):
        print("\ncost (USD):", chunk["usage"].get("cost"))
