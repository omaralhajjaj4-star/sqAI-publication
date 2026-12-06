"""Check that each API key in .env still works, without printing any key.

Each key is sent only to its own provider, using the cheapest
authenticated request available (mostly a model-list call).

Run from the repo root: python -m evaluation.check_api_keys
"""

import json
import os
import urllib.error
import urllib.request

from dotenv import load_dotenv

load_dotenv()

TIMEOUT_SECONDS = 20


def build_checks():
    """Return (variable, provider, url, headers, body) for each key."""
    langsmith_url = os.getenv(
        "LANGSMITH_ENDPOINT", "https://api.smith.langchain.com")
    return [
        ("GROQ_API_KEY", "Groq",
         "https://api.groq.com/openai/v1/models",
         {"Authorization": "Bearer {key}"}, None),
        ("GOOGLE_API_KEY", "Google Gemini",
         "https://generativelanguage.googleapis.com/v1beta/models",
         {"x-goog-api-key": "{key}"}, None),
        ("DEEPSEEK_API_KEY", "DeepSeek",
         "https://api.deepseek.com/models",
         {"Authorization": "Bearer {key}"}, None),
        ("OPENROUTER_API_KEY", "OpenRouter",
         "https://openrouter.ai/api/v1/key",
         {"Authorization": "Bearer {key}"}, None),
        # A 1-token request to the cheapest model sqAI uses proves the
        # key works and costs a fraction of a cent.
        ("NOVITA_API_KEY", "Novita",
         "https://api.novita.ai/openai/v1/chat/completions",
         {"Authorization": "Bearer {key}",
          "Content-Type": "application/json"},
         {"model": "openai/gpt-oss-20b", "max_tokens": 1,
          "messages": [{"role": "user", "content": "hi"}]}),
        # Z.ai has no documented model-list call, so send a 1-token
        # request to the free GLM flash model instead.
        ("ZAI_API_KEY", "Z.ai (GLM)",
         "https://api.z.ai/api/paas/v4/chat/completions",
         {"Authorization": "Bearer {key}",
          "Content-Type": "application/json"},
         {"model": "glm-4.5-flash", "max_tokens": 1,
          "messages": [{"role": "user", "content": "hi"}]}),
        ("LANGSMITH_API_KEY", "LangSmith",
         langsmith_url.rstrip("/") + "/api/v1/sessions?limit=1",
         {"x-api-key": "{key}"}, None),
    ]


def describe_status(code, detail):
    """Turn an HTTP status code into a plain verdict."""
    if code == 200:
        return "valid"
    # Google answers a bad or expired key with 400, not 401.
    if code in (401, 403) or (code == 400 and "api key" in detail.lower()):
        return "invalid or expired"
    if code == 429:
        return "valid but rate-limited"
    if code == 402:
        return "valid but no credit left"
    return f"unknown (HTTP {code}: {detail[:80]})"


def check_key(variable, url, headers, body):
    """Send one request with the key and return a verdict string."""
    key = os.getenv(variable, "").strip()
    if not key:
        return "missing from .env"
    filled = {name: value.format(key=key) for name, value in headers.items()}
    data = json.dumps(body).encode() if body else None
    request = urllib.request.Request(url, data=data, headers=filled)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as reply:
            return describe_status(reply.status, "")
    except urllib.error.HTTPError as error:
        # Keep only the error body, which never echoes the key back.
        detail = error.read().decode(errors="ignore").replace("\n", " ")
        return describe_status(error.code, detail)
    except urllib.error.URLError as error:
        return f"unknown (network error: {error.reason})"


def main():
    """Print one line per key: variable, provider and verdict."""
    for variable, provider, url, headers, body in build_checks():
        verdict = check_key(variable, url, headers, body)
        print(f"{variable:<20} {provider:<15} {verdict}")


if __name__ == "__main__":
    main()
