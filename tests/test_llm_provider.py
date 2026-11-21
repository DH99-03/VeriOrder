import unittest

from vibecoding_project.adapters.anthropic_order_model import AnthropicOrderModel
from vibecoding_project.adapters.gemini_order_model import GeminiOrderModel
from vibecoding_project.adapters.llm_provider import UnknownProviderError, build_order_model, provider_name


class LlmProviderTest(unittest.TestCase):
    def test_default_provider_is_anthropic(self):
        self.assertEqual(provider_name(None), "anthropic")
        self.assertEqual(provider_name(""), "anthropic")

    def test_provider_name_is_case_and_space_insensitive(self):
        self.assertEqual(provider_name(" Gemini "), "gemini")

    def test_unknown_provider_is_rejected_with_hint(self):
        with self.assertRaises(UnknownProviderError) as caught:
            provider_name("openai")
        self.assertIn("LLM_PROVIDER", str(caught.exception))
        self.assertIn("gemini", str(caught.exception))

    def test_builds_order_model_for_each_provider(self):
        self.assertIsInstance(build_order_model("gemini", "KEY", "gemini-3.5-flash-lite"), GeminiOrderModel)
        self.assertIsInstance(build_order_model("anthropic", "KEY", "claude-haiku-5-5"), AnthropicOrderModel)


if __name__ == "__main__":
    unittest.main()
