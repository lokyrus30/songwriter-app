import os
import re

from openai import OpenAI

PROVIDER_CONFIG = (
    {
        "name": "deepseek",
        "display_name": "DeepSeek",
        "env_key": "DEEPSEEK_API_KEY",
        "model_env": "DEEPSEEK_MODEL",
        "default_model": "deepseek-flash",
        "base_url": "https://api.deepseek.com",
    },
    {
        "name": "openrouter",
        "display_name": "OpenRouter",
        "env_key": "OPENROUTER_API_KEY",
        "model_env": "OPENROUTER_MODEL",
        "default_model": "deepseek/deepseek-r1:free",
        "base_url": "https://openrouter.ai/api/v1",
        "default_headers": {
            "HTTP-Referer": "https://songwriter-app.streamlit.app",
            "X-Title": "Songwriter App",
        },
    },
    {
        "name": "gemini",
        "display_name": "Gemini",
        "env_key": "GEMINI_API_KEY",
        "model_env": "GEMINI_MODEL",
        "default_model": "gemini-2.0-flash",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
    },
    {
        "name": "groq",
        "display_name": "Groq",
        "env_key": "GROQ_API_KEY",
        "model_env": "GROQ_MODEL",
        "default_model": "llama-3.3-70b-versatile",
        "base_url": "https://api.groq.com/openai/v1",
    },
)


def mask_key(key: str) -> str:
    key = str(key or "")
    if not key:
        return ""
    if len(key) <= 4:
        return "****"
    return "****" + key[-4:]


def get_secret(name: str) -> str | None:
    """Берёт значение из окружения, затем из st.secrets."""
    value = os.environ.get(name)
    if value and str(value).strip():
        return str(value).strip()

    try:
        import streamlit as st

        secret_value = st.secrets.get(name)
    except Exception:
        return None

    if secret_value is None:
        return None
    text = str(secret_value).strip()
    return text or None


def _get_ui_key(ui_keys, *names: str) -> str:
    if not ui_keys:
        return ""
    for name in names:
        value = ui_keys.get(name)
        if value:
            return str(value).strip()
    return ""


def build_provider_chain(ui_keys: dict | None = None) -> list[dict]:
    """Возвращает доступные провайдеры в порядке fallback."""
    chain = []
    for config in PROVIDER_CONFIG:
        name = config["name"]
        env_key = config["env_key"]
        ui_key = _get_ui_key(ui_keys, name, env_key, env_key.lower())
        api_key = ui_key or get_secret(env_key) or ""
        if not api_key:
            continue

        model = get_secret(config["model_env"]) or config["default_model"]
        chain.append(
            {
                "name": name,
                "display_name": config["display_name"],
                "api_key": api_key,
                "masked_key": mask_key(api_key),
                "base_url": config["base_url"],
                "model": model,
                "default_headers": config.get("default_headers", {}),
            }
        )
    return chain


def _brief_error(exc: Exception, api_key: str = "") -> str:
    status = getattr(exc, "status_code", None)
    name = type(exc).__name__
    message = str(exc).strip()
    if api_key:
        message = message.replace(api_key, "***")
    message = re.sub(r"\s+", " ", message)
    if len(message) > 120:
        message = message[:117] + "..."

    head = f"{name} (HTTP {status})" if status is not None else name
    return f"{head}: {message}" if message else head


def generate_with_fallback(
    system_prompt: str,
    user_prompt: str,
    ui_keys: dict | None = None,
    temperature: float = 0.8,
) -> str:
    """Вызывает провайдеров по очереди до первого успешного ответа."""
    chain = build_provider_chain(ui_keys)
    if not chain:
        raise RuntimeError("Ключи API не заданы ни для одного провайдера")

    failures = []
    for provider in chain:
        try:
            client_kwargs = {
                "base_url": provider["base_url"],
                "api_key": provider["api_key"],
                "timeout": 60,
            }
            if provider.get("default_headers"):
                client_kwargs["default_headers"] = provider["default_headers"]
            client = OpenAI(**client_kwargs)
            response = client.chat.completions.create(
                model=provider["model"],
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=temperature,
            )
            content = response.choices[0].message.content or ""
            if content.strip():
                return content
            failures.append(f"{provider['display_name']}: пустой ответ")
        except Exception as exc:
            failures.append(
                f"{provider['display_name']}: "
                f"{_brief_error(exc, provider['api_key'])}"
            )

    raise RuntimeError(
        "Не удалось получить ответ ни от одного провайдера: "
        + "; ".join(failures)
    )
