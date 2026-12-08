# Builds the three chat models (selector, writer, validator) from .env.
# Each role is set as provider:model, e.g. deepseek:deepseek-flash.

import os

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

load_dotenv()

# Same settings for every model, and they get saved in each run's manifest.
temperature = 0
# Stops a model from rambling on forever (one pilot answer hit 16k tokens).
max_tokens = 2048

# Every provider uses the OpenAI-style API, so each one is just an address,
# the name of its key in .env, and some extra fields sent with each call.
providers = {
    # Writers have thinking turned off.
    "novita": ("https://api.novita.ai/openai", "NOVITA_API_KEY",
               {"enable_thinking": False}),
    "deepseek": ("https://api.deepseek.com", "DEEPSEEK_API_KEY",
                 {"thinking": {"type": "disabled"}}),
    # The helper always runs on DeepInfra at bf16 with low reasoning, and
    # fails instead of quietly moving to another host, so the paper can
    # say exactly what ran.
    # shortcut: assumes the only OpenRouter helper is gpt-oss-20b; change
    # this block if another helper model is used.
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY",
                   {"provider": {"order": ["deepinfra"],
                                 "quantizations": ["bf16"],
                                 "allow_fallbacks": False,
                                 "require_parameters": True},
                    "reasoning": {"effort": "low"}}),
    # Same idea for the Gemma writer: DeepInfra's normal fp8 version (not
    # the fp4 "turbo" one), with thinking off like the other writers.
    "openrouter_writer": ("https://openrouter.ai/api/v1",
                          "OPENROUTER_API_KEY",
                          {"provider": {"order": ["deepinfra"],
                                        "quantizations": ["fp8"],
                                        "allow_fallbacks": False,
                                        "require_parameters": True},
                           "reasoning": {"effort": "none"}}),
}


def read_setting(name: str) -> str:
    """Get a value from .env, or stop and say which one is missing."""
    value = os.getenv(name)
    if not value:
        raise SystemExit(f"{name} is not set; copy it from .env.example "
                         "into .env.")
    return value


# The model asked for in each role, kept so every run can log it.
models = {
    "selector": read_setting("SQAI_SELECTOR_MODEL"),
    "writer": read_setting("SQAI_WRITER_MODEL"),
    "validator": read_setting("SQAI_VALIDATOR_MODEL"),
}


def make_llm(setting: str):
    """Turn a provider:model setting into a ready-to-use chat model."""
    provider, _, model = setting.partition(":")
    if provider not in providers or not model:
        raise SystemExit(f"Bad model setting '{setting}'; expected "
                         f"provider:model with provider in {list(providers)}")
    base_url, key_name, extra_body = providers[provider]
    return init_chat_model(
        model=model,
        model_provider="openai",
        base_url=base_url,
        api_key=read_setting(key_name),
        temperature=temperature,
        max_retries=3,
        # Sent as-is because LangChain would rename it to
        # max_completion_tokens, which DeepInfra does not accept.
        extra_body={**extra_body, "max_tokens": max_tokens},
        # LangChain adds this flag on its own, and DeepInfra rejects it.
        disabled_params={"parallel_tool_calls": None})


# Picks the tables the writer gets to see.
selector_llm = make_llm(models["selector"])

# Writes the SQL; this is the model the paper compares.
writer_llm = make_llm(models["writer"])

# Checks the SQL; a different model so the writer never marks its own work.
validator_llm = make_llm(models["validator"])
