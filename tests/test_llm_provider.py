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

    def test_gemini_path_does_not_load_anthropic_library(self):
        import subprocess
        import sys

        code = ("import sys\n"
                "from vibecoding_project.adapters.llm_provider import build_order_model\n"
                "build_order_model('gemini', 'KEY', 'm')\n"
                "sys.exit(1 if 'anthropic' in sys.modules else 0)\n")
        self.assertEqual(subprocess.run([sys.executable, "-c", code], capture_output=True).returncode, 0)


if __name__ == "__main__":
    unittest.main()
