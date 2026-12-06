"""Build one chat model per pipeline role from settings in .env.

No model name is written in code. Each role reads a variable of the
form provider:model, for example
SQAI_WRITER_MODEL=novita:meta-llama/llama-3.3-70b-instruct
"""

import os

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

load_dotenv()

# All providers speak the OpenAI API: an address, a key, and extra
# fields sent with every request.
PROVIDERS = {
    # Writers run with thinking off.
    "novita": ("https://api.novita.ai/openai", "NOVITA_API_KEY",
               {"enable_thinking": False}),
    "deepseek": ("https://api.deepseek.com", "DEEPSEEK_API_KEY",
                 {"thinking": {"type": "disabled"}}),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY", None),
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

# Requested model per role, kept so run logs can record the configuration.
MODELS = {
    "router": os.environ["SQAI_ROUTER_MODEL"],
    "selector": os.environ["SQAI_SELECTOR_MODEL"],
    "writer": os.environ["SQAI_WRITER_MODEL"],
    "validator": os.environ["SQAI_VALIDATOR_MODEL"],
    "coder": os.environ["SQAI_CODER_MODEL"],
}


def make_llm(setting: str):
    """Return a temperature-0 chat model for a provider:model string."""
    provider, model = setting.split(":", 1)
    if provider not in PROVIDERS:
        raise ValueError(f"Unknown provider '{provider}' in '{setting}'")
    base_url, key_name, extra_body = PROVIDERS[provider]
    return init_chat_model(
        model=model,
        model_provider="openai",
        base_url=base_url,
        api_key=os.environ[key_name],
        temperature=0,
        max_retries=3,
        extra_body=extra_body,
        # LangChain sends parallel_tool_calls with structured output, but
        # DeepInfra does not list it, so pinned OpenRouter calls fail.
        disabled_params={"parallel_tool_calls": None})


# Supervisor: routes GUI requests (not used in the BIRD runs).
router_llm = make_llm(MODELS["router"])

# Schema selector: picks the tables the writer sees.
selector_llm = make_llm(MODELS["selector"])

# SQL writer: the model the evaluation compares.
writer_llm = make_llm(MODELS["writer"])

# SQL validator: kept separate so it never checks its own SQL.
validator_llm = make_llm(MODELS["validator"])

# EDA and dashboard agents (GUI only, not part of the BIRD runs).
coder_llm = make_llm(MODELS["coder"])
