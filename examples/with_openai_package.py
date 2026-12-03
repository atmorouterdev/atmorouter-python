"""The official `openai` package works too: just point base_url at AtmoRouter."""
import os

from openai import OpenAI

client = OpenAI(base_url="https://atmorouter.dev/v1", api_key=os.environ["ATMOROUTER_API_KEY"])
r = client.chat.completions.create(
    model="zai/glm-5.4",
    messages=[{"role": "user", "content": "Say hi."}],
    max_tokens=200,
)
print(r.choices[0].message.content)
