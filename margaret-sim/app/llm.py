"""Call a local or hosted LLM using an optional API token."""

from __future__ import annotations

from dataclasses import dataclass

import httpx

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
DEFAULT_MODELS = {
    "ollama": "llama3:latest",
    "openai": "gpt-4o-mini",
    "groq": "llama-3.1-8b-instant",
    "anthropic": "claude-3-5-haiku-latest",
    "openrouter": "openai/gpt-4o-mini",
    "xai": "grok-2-latest",
    "gemini": "gemini-2.0-flash",
    "custom": "gpt-4o-mini",
}
OPENAI_COMPATIBLE = {
    "openai": "https://api.openai.com/v1/chat/completions",
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "openrouter": "https://openrouter.ai/api/v1/chat/completions",
    "xai": "https://api.x.ai/v1/chat/completions",
}


@dataclass
class LLMConfig:
    provider: str = "ollama"
    api_key: str | None = None
    model: str | None = None
    base_url: str | None = None

    def resolved_provider(self) -> str:
        provider = (self.provider or "ollama").strip().lower()
        if provider == "auto":
            return detect_provider(self.api_key)
        return provider or "ollama"

    def resolved_model(self) -> str:
        if self.model and self.model.strip():
            return self.model.strip()
        return DEFAULT_MODELS.get(self.resolved_provider(), "llama3:latest")


def detect_provider(api_key: str | None) -> str:
    key = (api_key or "").strip()
    if not key:
        return "ollama"
    if key.startswith("sk-ant-"):
        return "anthropic"
    if key.startswith("gsk_"):
        return "groq"
    if key.startswith("sk-or-"):
        return "openrouter"
    if key.startswith("xai-"):
        return "xai"
    if key.startswith("AIza"):
        return "gemini"
    if key.startswith("sk-"):
        return "openai"
    return "custom"


def config_from_payload(payload: dict | None) -> LLMConfig:
    data = payload or {}
    return LLMConfig(
        provider=str(data.get("provider") or "ollama"),
        api_key=(str(data.get("api_key")).strip() if data.get("api_key") else None),
        model=(str(data.get("model")).strip() if data.get("model") else None),
        base_url=(str(data.get("base_url")).strip() if data.get("base_url") else None),
    )


async def chat(
    messages: list[dict[str, str]],
    config: LLMConfig | None = None,
    *,
    temperature: float = 0.6,
    num_predict: int = 90,
) -> str:
    llm = config or LLMConfig()
    provider = llm.resolved_provider()
    if provider == "ollama" or not llm.api_key:
        return await _ollama_chat(messages, llm, temperature=temperature, num_predict=num_predict)
    if provider == "anthropic":
        return await _anthropic_chat(messages, llm, temperature=temperature, num_predict=num_predict)
    if provider == "gemini":
        return await _gemini_chat(messages, llm, temperature=temperature, num_predict=num_predict)
    return await _openai_compatible_chat(messages, llm, temperature=temperature, num_predict=num_predict)


async def _ollama_chat(
    messages: list[dict[str, str]],
    config: LLMConfig,
    *,
    temperature: float,
    num_predict: int,
) -> str:
    payload = {
        "model": config.resolved_model() if config.resolved_provider() == "ollama" else DEFAULT_MODELS["ollama"],
        "messages": messages,
        "stream": False,
        "keep_alive": "30m",
        "options": {"temperature": temperature, "num_predict": num_predict},
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(OLLAMA_URL, json=payload)
        response.raise_for_status()
        data = response.json()
    return ((data.get("message") or {}).get("content") or "").strip()


async def _openai_compatible_chat(
    messages: list[dict[str, str]],
    config: LLMConfig,
    *,
    temperature: float,
    num_predict: int,
) -> str:
    provider = config.resolved_provider()
    url = config.base_url or OPENAI_COMPATIBLE.get(provider)
    if not url:
        raise ValueError("Add a base URL for a custom OpenAI-compatible LLM.")
    if not url.endswith("/chat/completions"):
        url = url.rstrip("/") + "/chat/completions"
    headers = {
        "Authorization": f"Bearer {config.api_key}",
        "Content-Type": "application/json",
    }
    if provider == "openrouter":
        headers["HTTP-Referer"] = "http://127.0.0.1:8000"
        headers["X-Title"] = "Margaret practice conversation"
    payload = {
        "model": config.resolved_model(),
        "messages": messages,
        "temperature": temperature,
        "max_tokens": num_predict,
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
    choices = data.get("choices") or []
    if not choices:
        return ""
    return ((choices[0].get("message") or {}).get("content") or "").strip()


async def _anthropic_chat(
    messages: list[dict[str, str]],
    config: LLMConfig,
    *,
    temperature: float,
    num_predict: int,
) -> str:
    system = ""
    converted = []
    for message in messages:
        if message["role"] == "system":
            system = message["content"]
        else:
            converted.append({"role": message["role"], "content": message["content"]})
    headers = {
        "x-api-key": config.api_key or "",
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json",
    }
    payload = {
        "model": config.resolved_model(),
        "system": system,
        "messages": converted,
        "temperature": temperature,
        "max_tokens": num_predict,
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post("https://api.anthropic.com/v1/messages", headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
    parts = data.get("content") or []
    return "".join(part.get("text", "") for part in parts if part.get("type") == "text").strip()


async def _gemini_chat(
    messages: list[dict[str, str]],
    config: LLMConfig,
    *,
    temperature: float,
    num_predict: int,
) -> str:
    system = ""
    contents = []
    for message in messages:
        if message["role"] == "system":
            system = message["content"]
            continue
        role = "user" if message["role"] == "user" else "model"
        contents.append({"role": role, "parts": [{"text": message["content"]}]})
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{config.resolved_model()}:generateContent?key={config.api_key}"
    )
    payload = {
        "systemInstruction": {"parts": [{"text": system}]} if system else None,
        "contents": contents,
        "generationConfig": {"temperature": temperature, "maxOutputTokens": num_predict},
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(url, json=payload)
        response.raise_for_status()
        data = response.json()
    candidates = data.get("candidates") or []
    if not candidates:
        return ""
    parts = ((candidates[0].get("content") or {}).get("parts") or [])
    return "".join(part.get("text", "") for part in parts).strip()
