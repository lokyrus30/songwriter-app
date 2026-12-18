import os
import unittest
from types import SimpleNamespace
from unittest import mock

from providers import (
    build_provider_chain,
    generate_with_fallback,
    get_secret,
    mask_key,
)


def _response(content):
    return SimpleNamespace(
        choices=[
            SimpleNamespace(message=SimpleNamespace(content=content))
        ]
    )


def _make_fake_openai(behavior):
    class FakeOpenAI:
        calls = []
        requests = []

        def __init__(
            self,
            base_url=None,
            api_key=None,
            timeout=None,
            default_headers=None,
        ):
            self.base_url = base_url
            self.api_key = api_key
            self.timeout = timeout
            self.default_headers = default_headers
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(create=self._create)
            )
            FakeOpenAI.calls.append(self)

        def _create(self, **kwargs):
            FakeOpenAI.requests.append(kwargs)
            return behavior(self, kwargs)

    return FakeOpenAI


class ProviderTests(unittest.TestCase):
    def test_get_secret_env_priority(self):
        with mock.patch.dict(
            os.environ, {"DEEPSEEK_API_KEY": "env-key"}, clear=False
        ), mock.patch(
            "streamlit.secrets",
            {"DEEPSEEK_API_KEY": "secret-key"},
        ):
            self.assertEqual(get_secret("DEEPSEEK_API_KEY"), "env-key")

    def test_get_secret_falls_back_to_streamlit_secrets(self):
        with mock.patch.dict(
            os.environ, {"DEEPSEEK_API_KEY": ""}, clear=False
        ), mock.patch(
            "streamlit.secrets",
            {"DEEPSEEK_API_KEY": "secret-key"},
        ):
            self.assertEqual(
                get_secret("DEEPSEEK_API_KEY"), "secret-key"
            )

    def test_get_secret_missing_returns_none(self):
        class BrokenSecrets:
            def get(self, name):
                raise RuntimeError("secrets.toml not found")

        with mock.patch.dict(
            os.environ, {"DEEPSEEK_API_KEY": ""}, clear=False
        ), mock.patch("streamlit.secrets", BrokenSecrets()):
            self.assertIsNone(get_secret("DEEPSEEK_API_KEY"))

    def test_build_provider_chain_uses_streamlit_secrets(self):
        secrets = {
            "DEEPSEEK_API_KEY": "ds-secret",
            "DEEPSEEK_MODEL": "custom-ds-model",
        }
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch(
            "streamlit.secrets", secrets
        ):
            chain = build_provider_chain()
        self.assertEqual(chain[0]["name"], "deepseek")
        self.assertEqual(chain[0]["api_key"], "ds-secret")
        self.assertEqual(chain[0]["model"], "custom-ds-model")

    def test_mask_key(self):
        self.assertEqual(mask_key("abcdefgh"), "****efgh")
        self.assertEqual(mask_key(""), "")
        self.assertEqual(mask_key("abc"), "****")

    def test_chain_order_and_defaults(self):
        env = {
            "DEEPSEEK_API_KEY": "ds-secret",
            "OPENROUTER_API_KEY": "or-secret",
            "GEMINI_API_KEY": "gem-secret",
            "GROQ_API_KEY": "groq-secret",
        }
        with mock.patch.dict(os.environ, env, clear=True):
            chain = build_provider_chain()

        self.assertEqual(
            [provider["name"] for provider in chain],
            ["deepseek", "openrouter", "gemini", "groq"],
        )
        self.assertEqual(chain[0]["base_url"], "https://api.deepseek.com")
        self.assertEqual(
            chain[1]["base_url"],
            "https://openrouter.ai/api/v1",
        )
        self.assertEqual(
            chain[2]["base_url"],
            "https://generativelanguage.googleapis.com/v1beta/openai/",
        )
        self.assertEqual(
            chain[3]["base_url"], "https://api.groq.com/openai/v1"
        )
        self.assertEqual(chain[0]["model"], "deepseek-flash")
        self.assertEqual(chain[1]["model"], "deepseek/deepseek-r1:free")
        self.assertEqual(chain[2]["model"], "gemini-2.0-flash")
        self.assertEqual(chain[3]["model"], "llama-3.3-70b-versatile")
        self.assertEqual(
            chain[1]["default_headers"],
            {
                "HTTP-Referer": "https://songwriter-app.streamlit.app",
                "X-Title": "Songwriter App",
            },
        )

    def test_chain_skips_providers_without_keys(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(build_provider_chain(), [])

    def test_ui_keys_take_priority_over_env(self):
        env = {
            "DEEPSEEK_API_KEY": "env-deepseek",
            "GEMINI_API_KEY": "env-gemini",
            "GROQ_API_KEY": "env-groq",
        }
        with mock.patch.dict(os.environ, env, clear=True):
            chain = build_provider_chain({"deepseek": "ui-deepseek"})

        self.assertEqual(chain[0]["api_key"], "ui-deepseek")
        self.assertEqual(chain[0]["masked_key"], "****seek")
        self.assertEqual(chain[1]["api_key"], "env-gemini")

    def test_only_openrouter_key_selects_openrouter(self):
        env = {"OPENROUTER_API_KEY": "or-secret"}
        with mock.patch.dict(os.environ, env, clear=True):
            chain = build_provider_chain()
        self.assertEqual(
            [provider["name"] for provider in chain], ["openrouter"]
        )
        self.assertEqual(
            chain[0]["base_url"], "https://openrouter.ai/api/v1"
        )
        self.assertEqual(
            chain[0]["model"], "deepseek/deepseek-r1:free"
        )
        self.assertEqual(chain[0]["masked_key"], "****cret")

    def test_openrouter_uses_streamlit_secrets(self):
        secrets = {
            "OPENROUTER_API_KEY": "or-secret",
            "OPENROUTER_MODEL": "custom/model:free",
        }
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch(
            "streamlit.secrets", secrets
        ):
            chain = build_provider_chain()
        self.assertEqual(chain[0]["name"], "openrouter")
        self.assertEqual(chain[0]["api_key"], "or-secret")
        self.assertEqual(chain[0]["model"], "custom/model:free")

    def test_model_env_override(self):
        env = {
            "DEEPSEEK_API_KEY": "ds-secret",
            "DEEPSEEK_MODEL": "custom-deepseek-model",
        }
        with mock.patch.dict(os.environ, env, clear=True):
            chain = build_provider_chain()
        self.assertEqual(chain[0]["model"], "custom-deepseek-model")

    def test_generate_success_on_first_provider(self):
        def behavior(client, kwargs):
            return _response("готовый текст")

        fake_openai = _make_fake_openai(behavior)
        env = {
            "DEEPSEEK_API_KEY": "ds-secret",
            "GEMINI_API_KEY": "gem-secret",
            "GROQ_API_KEY": "groq-secret",
        }
        with mock.patch.dict(os.environ, env, clear=True), mock.patch(
            "providers.OpenAI", fake_openai
        ):
            result = generate_with_fallback(
                "system prompt", "user prompt", temperature=0.7
            )

        self.assertEqual(result, "готовый текст")
        self.assertEqual(len(fake_openai.calls), 1)
        call = fake_openai.calls[0]
        self.assertEqual(call.api_key, "ds-secret")
        self.assertEqual(call.base_url, "https://api.deepseek.com")
        self.assertEqual(call.timeout, 60)
        request = fake_openai.requests[0]
        self.assertEqual(request["model"], "deepseek-flash")
        self.assertEqual(request["temperature"], 0.7)
        self.assertEqual(
            request["messages"],
            [
                {"role": "system", "content": "system prompt"},
                {"role": "user", "content": "user prompt"},
            ],
        )

    def test_generate_falls_back_on_first_provider_error(self):
        seen_keys = []

        def behavior(client, kwargs):
            seen_keys.append(client.api_key)
            if client.api_key == "ds-secret":
                raise RuntimeError("401 unauthorized")
            return _response("ответ openrouter")

        fake_openai = _make_fake_openai(behavior)
        env = {
            "DEEPSEEK_API_KEY": "ds-secret",
            "OPENROUTER_API_KEY": "or-secret",
            "GEMINI_API_KEY": "gem-secret",
            "GROQ_API_KEY": "groq-secret",
        }
        with mock.patch.dict(os.environ, env, clear=True), mock.patch(
            "providers.OpenAI", fake_openai
        ):
            result = generate_with_fallback("sys", "usr")

        self.assertEqual(result, "ответ openrouter")
        self.assertEqual(seen_keys, ["ds-secret", "or-secret"])
        self.assertEqual(len(fake_openai.calls), 2)

    def test_openrouter_headers_passed_to_client(self):
        fake_openai = _make_fake_openai(
            lambda client, kwargs: _response("ответ openrouter")
        )
        env = {"OPENROUTER_API_KEY": "or-secret"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch(
            "providers.OpenAI", fake_openai
        ):
            result = generate_with_fallback("sys", "usr")

        self.assertEqual(result, "ответ openrouter")
        self.assertEqual(len(fake_openai.calls), 1)
        call = fake_openai.calls[0]
        self.assertEqual(call.base_url, "https://openrouter.ai/api/v1")
        self.assertEqual(call.api_key, "or-secret")
        self.assertEqual(
            call.default_headers,
            {
                "HTTP-Referer": "https://songwriter-app.streamlit.app",
                "X-Title": "Songwriter App",
            },
        )
        self.assertEqual(
            fake_openai.requests[0]["model"],
            "deepseek/deepseek-r1:free",
        )

    def test_total_failure_lists_reasons_and_hides_keys(self):
        keys = {
            "DEEPSEEK_API_KEY": "SECRET_DS_123",
            "OPENROUTER_API_KEY": "SECRET_OR_456",
            "GEMINI_API_KEY": "SECRET_GEMINI_456",
            "GROQ_API_KEY": "SECRET_GROQ_789",
        }

        def behavior(client, kwargs):
            raise RuntimeError(f"bad credentials: {client.api_key}")

        fake_openai = _make_fake_openai(behavior)
        with mock.patch.dict(os.environ, keys, clear=True), mock.patch(
            "providers.OpenAI", fake_openai
        ):
            with self.assertRaises(RuntimeError) as ctx:
                generate_with_fallback("sys", "usr")

        message = str(ctx.exception)
        self.assertIn("Не удалось получить ответ ни от одного провайдера", message)
        self.assertIn("DeepSeek:", message)
        self.assertIn("OpenRouter:", message)
        self.assertIn("Gemini:", message)
        self.assertIn("Groq:", message)
        for key in keys.values():
            self.assertNotIn(key, message)
        self.assertEqual(len(fake_openai.calls), 4)

    def test_no_keys_raises_clear_error(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError) as ctx:
                generate_with_fallback("sys", "usr")
        self.assertEqual(
            str(ctx.exception),
            "Ключи API не заданы ни для одного провайдера",
        )


if __name__ == "__main__":
    unittest.main()
