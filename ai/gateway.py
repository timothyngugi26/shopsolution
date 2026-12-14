
import os

from openai import OpenAI, OpenAIError


DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "openai/gpt-oss-20b"

_client = None
_client_api_key = None
_client_base_url = None


def get_ai_client():
    global _client
    global _client_api_key
    global _client_base_url

    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GROQ_API_KEY is missing. "
            "Please configure your Groq API key."
        )

    base_url = os.getenv(
        "GROQ_BASE_URL",
        DEFAULT_BASE_URL
    )

    if (
        _client is None
        or _client_api_key != api_key
        or _client_base_url != base_url
    ):
        _client = OpenAI(
            base_url=base_url,
            api_key=api_key,
            timeout=60.0,
            max_retries=2
        )

        _client_api_key = api_key
        _client_base_url = base_url

    return _client


def generate_ai_response(
    messages,
    model=None,
    temperature=0.2,
    max_tokens=1000
):
    if not isinstance(messages, list) or not messages:
        raise ValueError(
            "Messages must be a non-empty list."
        )

    selected_model = (
        model
        or os.getenv("SHOPSTOCK_AI_MODEL")
        or DEFAULT_MODEL
    )

    client = get_ai_client()

    try:
        response = client.chat.completions.create(
            model=selected_model,
            messages=messages,
            temperature=temperature,
            max_completion_tokens=max_tokens
        )

        answer = response.choices[0].message.content

        if not answer:
            raise RuntimeError(
                "The AI model returned an empty response."
            )

        return {
            "success": True,
            "model": response.model,
            "answer": answer,
            "usage": (
                response.usage.model_dump()
                if response.usage else None
            )
        }

    except OpenAIError as error:
        raise RuntimeError(
            f"Groq API request failed: {error}"
        ) from error
