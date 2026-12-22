"""Phase 0 check: which models can this key call?

    python -m app.llm.check_models

Lists the models, then makes one tiny request to each configured one, because a
listed model can still have no free-tier quota. Sends no journal text.
"""

import sys

from google import genai
from google.genai import types

from app.config import Settings


def main() -> int:
    settings = Settings()
    key = settings.gemini_api_key.get_secret_value()
    if not key:
        print("GEMINI_API_KEY is empty in server/.env")
        return 1
    client = genai.Client(api_key=key)

    print("Models this key can list:")
    for name in sorted(m.name.removeprefix("models/") for m in client.models.list()):
        print("  ", name)

    def generate(model: str, level: str) -> None:
        client.models.generate_content(
            model=model,
            contents="Reply with the word ok.",
            config=types.GenerateContentConfig(
                thinking_config=types.ThinkingConfig(thinking_level=level)
            ),
        )

    def embed(model: str) -> None:
        result = client.models.embed_content(
            model=model,
            contents="hello",
            config=types.EmbedContentConfig(output_dimensionality=768),
        )
        size = len(result.embeddings[0].values)
        if size != 768:
            raise ValueError(f"expected 768 dimensions, got {size}")

    checks = [
        ("LLM_MODEL_FAST", settings.llm_model_fast, lambda m: generate(m, "minimal")),
        ("LLM_MODEL_ANSWER", settings.llm_model_answer, lambda m: generate(m, "low")),
        ("EMBED_MODEL", settings.embed_model, embed),
    ]
    print("\nConfigured models:")
    ok = True
    for var, model, call in checks:
        try:
            call(model)
            print(f"   OK      {var}={model}")
        except Exception as exc:  # report every model, whatever goes wrong
            ok = False
            print(f"   FAILED  {var}={model}: {type(exc).__name__}: {str(exc)[:200]}")

    print("\nQuotas are not in the API: read them at https://aistudio.google.com/rate-limit")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
