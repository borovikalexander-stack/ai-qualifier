"""Синхронный клиент OpenAI-compatible LLM API."""
import logging
import time
from typing import Any

import httpx

from app.core.config import settings


REQUEST_TIMEOUT_FALLBACK = 60.0  # если в конфиге не задано

logger = logging.getLogger(__name__)


class LLMServiceError(Exception):
    """Базовая ошибка LLM-сервиса."""


class LLMConfigError(LLMServiceError):
    """Ошибка конфигурации LLM-провайдера."""


class LLMRequestError(LLMServiceError):
    """Ошибка запроса к LLM-провайдеру."""


class LLMResponseError(LLMServiceError):
    """Ответ LLM-провайдера имеет неожиданную структуру."""


class LLMRateLimitError(LLMRequestError):
    """LLM-провайдер вернул rate limit."""


def call_chat_completion(
    messages: list[dict[str, str]],
    *,
    temperature: float | None = None,
    max_tokens: int | None = None,
    json_mode: bool | None = None,
) -> str:
    """Вызывает OpenAI-compatible chat completions API."""
    if not settings.LLM_API_KEY:
        raise LLMConfigError("LLM_API_KEY не задан. Укажите ключ в .env.")
    if not settings.LLM_BASE_URL:
        raise LLMConfigError("LLM_BASE_URL не задан. Укажите адрес LLM API в .env.")

    payload: dict[str, Any] = {
        "model": settings.LLM_MODEL,
        "messages": messages,
        "temperature": settings.LLM_TEMPERATURE
        if temperature is None
        else temperature,
        "max_tokens": settings.LLM_MAX_TOKENS if max_tokens is None else max_tokens,
    }
    use_json_mode = settings.LLM_JSON_MODE if json_mode is None else json_mode
    if use_json_mode:
        payload["response_format"] = {"type": "json_object"}

    base_url = settings.LLM_BASE_URL.rstrip("/")
    url = f"{base_url}/chat/completions"
    timeout = settings.LLM_TIMEOUT_SECONDS or REQUEST_TIMEOUT_FALLBACK
    prompt_chars = _messages_char_count(messages)
    started_at = time.perf_counter()

    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(
                url,
                headers={
                    "Authorization": f"Bearer {settings.LLM_API_KEY}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
    except httpx.HTTPError as exc:
        latency_ms = _elapsed_ms(started_at)
        logger.exception(
            "LLM network error: status_code=%s prompt_chars=%s latency_ms=%s",
            None,
            prompt_chars,
            latency_ms,
        )
        raise LLMRequestError("Не удалось подключиться к LLM API.") from exc

    latency_ms = _elapsed_ms(started_at)
    if response.status_code == 429:
        logger.error(
            "LLM rate limit: status_code=%s prompt_chars=%s latency_ms=%s",
            response.status_code,
            prompt_chars,
            latency_ms,
        )
        raise LLMRateLimitError("LLM API временно ограничил количество запросов.")
    if response.status_code < 200 or response.status_code >= 300:
        logger.error(
            "LLM request failed: status_code=%s prompt_chars=%s latency_ms=%s",
            response.status_code,
            prompt_chars,
            latency_ms,
        )
        raise LLMRequestError("LLM API вернул ошибку.")

    try:
        data = response.json()
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        logger.error(
            "LLM response invalid: status_code=%s prompt_chars=%s latency_ms=%s",
            response.status_code,
            prompt_chars,
            latency_ms,
        )
        raise LLMResponseError("LLM API вернул ответ в неожиданном формате.") from exc

    if not isinstance(content, str):
        raise LLMResponseError("LLM API вернул пустой или некорректный текст ответа.")
    return content


def _messages_char_count(messages: list[dict[str, str]]) -> int:
    return sum(len(message.get("content", "")) for message in messages)


def _elapsed_ms(started_at: float) -> int:
    return int((time.perf_counter() - started_at) * 1000)
