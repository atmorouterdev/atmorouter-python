from atmorouter import AtmoRouter

client = AtmoRouter()  # reads ATMOROUTER_API_KEY
r = client.chat.completions.create(
    model="zai/glm-5.4",
    messages=[{"role": "user", "content": "Say hello in one short sentence."}],
    max_tokens=200,
)
print(r["choices"][0]["message"]["content"])
print("cost (USD):", r.get("atmorouter_cost"))
