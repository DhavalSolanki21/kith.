"""Configurable LLM client supporting Groq and Google Gemini with strict Pydantic parsing."""

import json
import logging
import re
from typing import TypeVar

import httpx
from groq import Groq
from pydantic import BaseModel, ValidationError

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    """Raised when an upstream LLM call fails or returns invalid output."""


def _strip_json_fences(raw_text: str) -> str:
    """Remove optional Markdown code fences around JSON payloads."""
    text = raw_text.strip()
    fence_match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()
    return text


class LLMClient:
    """Provider-agnostic LLM client for Groq and Google Gemini."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def is_configured(self) -> bool:
        """Return True if at least one LLM provider has a non-empty API key."""
        return self._has_groq_key() or self._has_gemini_key()

    def _has_groq_key(self) -> bool:
        return bool(self.settings.groq_api_key and self.settings.groq_api_key.strip())

    def _has_gemini_key(self) -> bool:
        return bool(self.settings.gemini_api_key and self.settings.gemini_api_key.strip())

    def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        history: list[dict[str, str]] | None = None,
        temperature: float = 0.2,
        json_mode: bool = False,
        timeout: float = 30.0,
    ) -> str:
        """Send a chat completion request to the configured provider, falling back to the alternate if configured."""
        if not self.is_configured():
            raise LLMError(
                f"LLM provider '{self.settings.llm_provider}' is not configured with an API key."
            )

        order: list[str] = [self.settings.llm_provider]
        alternate = "groq" if self.settings.llm_provider == "gemini" else "gemini"
        if (alternate == "groq" and self._has_groq_key()) or (
            alternate == "gemini" and self._has_gemini_key()
        ):
            order.append(alternate)

        last_err: LLMError | None = None
        for provider in order:
            try:
                if provider == "groq" and self._has_groq_key():
                    return self._call_groq(
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        history=history,
                        temperature=temperature,
                        json_mode=json_mode,
                        timeout=timeout,
                    )
                if provider == "gemini" and self._has_gemini_key():
                    return self._call_gemini(
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        history=history,
                        temperature=temperature,
                        json_mode=json_mode,
                        timeout=timeout,
                    )
            except LLMError as exc:
                logger.warning("Provider '%s' failed (%s); trying next if available.", provider, exc)
                last_err = exc

        raise last_err or LLMError(f"Unsupported or unconfigured LLM provider: {self.settings.llm_provider}")

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
        *,
        temperature: float = 0.1,
    ) -> T:
        """Request JSON output from the LLM and validate it with a Pydantic v2 model."""
        raw = self.generate_text(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            json_mode=True,
        )
        cleaned = _strip_json_fences(raw)
        try:
            payload = json.loads(cleaned)
            return schema.model_validate(payload)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise LLMError(f"Failed to validate structured output against {schema.__name__}: {exc}") from exc

    def _call_groq(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        history: list[dict[str, str]] | None = None,
        temperature: float,
        json_mode: bool,
        timeout: float,
    ) -> str:
        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        if history:
            for turn in history[-8:]:
                role = turn.get("role", "user")
                content = (turn.get("content") or "").strip()
                if role in {"user", "assistant"} and content:
                    messages.append({"role": role, "content": content})
        messages.append({"role": "user", "content": user_prompt})

        models_to_try = [self.settings.groq_model]
        for fallback_model in ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"):
            if fallback_model not in models_to_try:
                models_to_try.append(fallback_model)

        last_exc: Exception | None = None
        try:
            with httpx.Client(timeout=timeout) as http_client:
                client = Groq(
                    api_key=self.settings.groq_api_key,
                    http_client=http_client,
                    timeout=timeout,
                )
                for model_name in models_to_try:
                    try:
                        kwargs: dict = {
                            "model": model_name,
                            "messages": messages,
                            "temperature": temperature,
                        }
                        if json_mode:
                            kwargs["response_format"] = {"type": "json_object"}
                        completion = client.chat.completions.create(**kwargs)
                        content = completion.choices[0].message.content
                        if not content:
                            raise LLMError(f"Groq model '{model_name}' returned an empty completion.")
                        return content.strip()
                    except Exception as exc:
                        logger.warning("Groq model '%s' failed: %s", model_name, exc)
                        last_exc = exc
        except LLMError:
            raise
        except Exception as exc:
            last_exc = exc

        raise LLMError(f"Groq API request failed: {last_exc}") from last_exc

    def _call_gemini(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        history: list[dict[str, str]] | None = None,
        temperature: float,
        json_mode: bool,
        timeout: float,
    ) -> str:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.settings.gemini_model}:generateContent"
        )
        generation_config: dict = {"temperature": temperature}
        if json_mode:
            generation_config["responseMimeType"] = "application/json"

        contents: list[dict] = []
        if history:
            for turn in history[-8:]:
                role = "model" if turn.get("role") == "assistant" else "user"
                content = (turn.get("content") or "").strip()
                if content:
                    contents.append({"role": role, "parts": [{"text": content}]})
        contents.append({"role": "user", "parts": [{"text": user_prompt}]})

        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": generation_config,
        }
        try:
            with httpx.Client(timeout=timeout) as client:
                response = client.post(
                    url,
                    headers={"x-goog-api-key": self.settings.gemini_api_key or ""},
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
            candidates = data.get("candidates") or []
            if not candidates:
                raise LLMError("Gemini returned no candidates.")
            parts = candidates[0].get("content", {}).get("parts", [])
            text = "".join(part.get("text", "") for part in parts).strip()
            if not text:
                raise LLMError("Gemini returned an empty response.")
            return text
        except LLMError:
            raise
        except httpx.HTTPStatusError as exc:
            raise LLMError(
                f"Gemini API request failed with HTTP {exc.response.status_code}."
            ) from exc
        except Exception as exc:
            raise LLMError(f"Gemini API request failed: {type(exc).__name__}") from exc
