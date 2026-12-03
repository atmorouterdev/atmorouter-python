from atmorouter import AtmoRouter, estimate_cost

with AtmoRouter() as client:
    models = client.list_models()
    print(f"{len(models)} models live right now")
    for m in models:
        if m["id"] in ("zai/glm-5.4", "ds/deepseek-flash", "grok/grok-4.6"):
            c = estimate_cost(m, input_tokens=2000, output_tokens=500)
            print(f'{m["id"]}: ~${c:.6f} for 2000 in / 500 out')
