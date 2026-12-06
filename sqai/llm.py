"""Build one chat model per pipeline role from settings in .env.

No model name is written in code. Each role reads a variable of the
form provider:model, for example
SQAI_WRITER_MODEL=deepseek:deepseek-flash
"""

import os

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

load_dotenv()

# Sampling settings shared by every role, logged in each run manifest.
TEMPERATURE = 0
# Caps runaway answers (one pilot call ran to 16,384 tokens).
MAX_TOKENS = 2048

# All providers speak the OpenAI API: an address, a key, and extra
# fields sent with every request.
PROVIDERS = {
    # Writers run with thinking off.
    "novita": ("https://api.novita.ai/openai", "NOVITA_API_KEY",
               {"enable_thinking": False}),
    "deepseek": ("https://api.deepseek.com", "DEEPSEEK_API_KEY",
                 {"thinking": {"type": "disabled"}}),
    # Pin one host and precision so the paper can report them; fail
    # rather than fall back to another host or drop a parameter.
    # shortcut: assumes the OpenRouter model is the gpt-oss-20b helper
    # (DeepInfra, bf16, low reasoning); change this if another is used.
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY",
                   {"provider": {"order": ["deepinfra"],
                                 "quantizations": ["bf16"],
                                 "allow_fallbacks": False,
                                 "require_parameters": True},
                    "reasoning": {"effort": "low"}}),
    # Same pin for the Gemma 4 31B writer: DeepInfra's standard fp8
    # endpoint (not its fp4 "turbo" one), thinking off like the others.
    "openrouter_writer": ("https://openrouter.ai/api/v1",
                          "OPENROUTER_API_KEY",
                          {"provider": {"order": ["deepinfra"],
                                        "quantizations": ["fp8"],
                                        "allow_fallbacks": False,
                                        "require_parameters": True},
                           "reasoning": {"effort": "none"}}),
}


def read_setting(name: str) -> str:
    """Return a required .env value, or stop with a clear message."""
    value = os.getenv(name)
    if not value:
        raise SystemExit(f"{name} is not set; copy it from .env.example "
                         "into .env.")
    return value


# Requested model per role, kept so run logs can record the configuration.
MODELS = {
    "selector": read_setting("SQAI_SELECTOR_MODEL"),
    "writer": read_setting("SQAI_WRITER_MODEL"),
    "validator": read_setting("SQAI_VALIDATOR_MODEL"),
}


def make_llm(setting: str):
    """Return a chat model for a provider:model string."""
    provider, _, model = setting.partition(":")
    if provider not in PROVIDERS or not model:
        raise SystemExit(f"Bad model setting '{setting}'; expected "
                         f"provider:model with provider in {list(PROVIDERS)}")
    base_url, key_name, extra_body = PROVIDERS[provider]
    return init_chat_model(
        model=model,
        model_provider="openai",
        base_url=base_url,
        api_key=read_setting(key_name),
        temperature=TEMPERATURE,
        max_retries=3,
        # Sent raw: LangChain renames max_tokens to max_completion_tokens,
        # which DeepInfra does not list, so pinned calls would fail.
        extra_body={**extra_body, "max_tokens": MAX_TOKENS},
        # LangChain sends parallel_tool_calls with structured output, but
        # DeepInfra does not list it, so pinned OpenRouter calls fail.
        disabled_params={"parallel_tool_calls": None})


# Schema selector: picks the tables the writer sees.
selector_llm = make_llm(MODELS["selector"])

# SQL writer: the model the evaluation compares.
writer_llm = make_llm(MODELS["writer"])

# SQL validator: kept separate so it never checks its own SQL.
validator_llm = make_llm(MODELS["validator"])
