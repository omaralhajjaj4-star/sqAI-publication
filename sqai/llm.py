from langchain.chat_models import init_chat_model
from dotenv import load_dotenv
import os
load_dotenv()

# Use a lightweight model for routing and schema selection.
llm_1 = init_chat_model(
    model_provider="groq",
    model="openai/gpt-oss-20b",
    temperature=0, max_retries=3)

# Use a stronger model to write and validate SQL.
llm_2 = init_chat_model(
    model_provider="google_genai",
    model="gemini-3.5-flash-lite",
    api_key=os.getenv("GOOGLE_API_KEY"),
    temperature=0, max_retries=3)

# Disable reasoning so the coding model returns valid tool calls.
llm_3 = init_chat_model(
    model_provider="groq",
    model="qwen/qwen3.6-27b",
    temperature=0, max_retries=3,
    reasoning_effort="none")
