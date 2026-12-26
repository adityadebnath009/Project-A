from __future__ import annotations

import json
from collections.abc import Sequence

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, ValidationError

from pr_intelligence.config import Settings


class LLMError(Exception):
    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


def build_chat_model(settings: Settings) -> BaseChatModel:
    provider = settings.llm_provider.strip()
    model = settings.llm_model.strip()

    if not model:
        raise LLMError("LLM_MODEL must be configured.")
    if provider == "openai":
        if settings.openai_api_key is None:
            raise LLMError("OpenAI api key is not configured")
        return ChatOpenAI(
            model=model,
            api_key=settings.openai_api_key,
            temperature=0,
            timeout=settings.llm_timeout_seconds,
        )

    if provider == "gemini":
        if settings.gemini_api_key is None:
            raise LLMError("Gemini API Key is not configured")
        return ChatGoogleGenerativeAI(
            model=model,
            google_api_key=settings.gemini_api_key,
            temperature=0,
            timeout=settings.llm_timeout_seconds,
        )

    if settings.groq_api_key is None:
        raise LLMError("Groq API Key is not configured")
    return ChatGroq(
        model=model,
        api_key=settings.groq_api_key,
        temperature=0,
        timeout=settings.llm_timeout_seconds,
    )
def _coerce_schema[T: BaseModel](result: object, schema: type[T]) -> T:
    if isinstance(result, schema):
        return result
    if isinstance(result, dict):
        return schema.model_validate(result)
    raise ValueError(
        f"Expected {schema.__name__} or dict, got {type(result).__name__}"
    )


async def invoke_structured[T: BaseModel](
    model: BaseChatModel,
    messages: Sequence[BaseMessage],
    schema: type[T],
) -> T:
    """Invoke a LangChain chat model with Pydantic output and 1 bounded retry."""
    structured = model.with_structured_output(schema)
    attempt_messages = list(messages)
    last_error: Exception | None = None

    for attempt in range(2):
        try:
            raw = await structured.ainvoke(attempt_messages)
            return _coerce_schema(raw, schema)
        except (ValidationError, ValueError, TypeError) as exc:
            last_error = exc
            if attempt == 0:
                schema_json = json.dumps(schema.model_json_schema())
                attempt_messages.append(
                    HumanMessage(
                        content=(
                            f"Your previous response did not match the required schema ({exc}). "
                            f"Return ONLY valid output matching this JSON schema:\n{schema_json}"
                        )
                    )
                )
        except Exception as exc:
            raise LLMError(f"LLM invocation failed: {exc}") from exc

    raise LLMError(
        f"LLM returned invalid {schema.__name__} after 2 attempts: {last_error}"
    ) from last_error