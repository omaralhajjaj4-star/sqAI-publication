"""Build one chat model per pipeline role from settings in .env.

No model name is written in code. Each role reads a variable of the
form provider:model, for example
SQAI_WRITER_MODEL=novita:meta-llama/llama-3.3-70b-instruct
"""

import os

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

load_dotenv()

# All providers speak the OpenAI API: an address, a key, and the
# provider's own switch that turns thinking off (writers run without it).
PROVIDERS = {
    "novita": ("https://api.novita.ai/openai", "NOVITA_API_KEY",
               {"enable_thinking": False}),
    "deepseek": ("https://api.deepseek.com", "DEEPSEEK_API_KEY",
                 {"thinking": {"type": "disabled"}}),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY", None),
}

# Requested model per role, kept so run logs can record the configuration.
MODELS = {
    "router": os.environ["SQAI_ROUTER_MODEL"],
    "writer": os.environ["SQAI_WRITER_MODEL"],
    "validator": os.environ["SQAI_VALIDATOR_MODEL"],
    "coder": os.environ["SQAI_CODER_MODEL"],
}


def make_llm(setting: str, **extra):
    """Return a temperature-0 chat model for a provider:model string."""
    provider, model = setting.split(":", 1)
    if provider not in PROVIDERS:
        raise ValueError(f"Unknown provider '{provider}' in '{setting}'")
    base_url, key_name, thinking_off = PROVIDERS[provider]
    if thinking_off:
        extra["extra_body"] = thinking_off
    return init_chat_model(
        model=model,
        model_provider="openai",
        base_url=base_url,
        api_key=os.environ[key_name],
        temperature=0,
        max_retries=3,
        **extra)


# Supervisor and schema selector: small, cheap routing jobs.
# shortcut: low effort assumes a reasoning model (gpt-oss); drop it for others.
router_llm = make_llm(MODELS["router"], reasoning_effort="low")

# SQL writer: the model the evaluation compares.
writer_llm = make_llm(MODELS["writer"])

# SQL validator: kept separate so it never checks its own SQL.
validator_llm = make_llm(MODELS["validator"], reasoning_effort="low")

# EDA and dashboard agents (GUI only, not part of the BIRD runs).
coder_llm = make_llm(MODELS["coder"])
