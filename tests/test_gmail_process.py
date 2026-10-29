import unittest

from vibecoding_project.entrypoints.composition import gmail_process

FULL = {"NEXT_PUBLIC_SUPABASE_URL": "https://x.supabase.co", "SUPABASE_SERVICE_ROLE_KEY": "sb_secret_T", "LLM_API_KEY": "k", "LLM_MODEL": "m"}


class GmailProcessTest(unittest.TestCase):
    def test_추출에_필요한_설정이_하나라도_없으면_None이라_접수만_한다(self):
        for missing in FULL:
            setting = {name: value for name, value in FULL.items() if name != missing}
            self.assertIsNone(gmail_process(setting.get), missing)
        self.assertIsNone(gmail_process({}.get))

    def test_설정이_모두_있으면_부르기_전에는_모델도_DB도_건드리지_않는_처리_단계를_준다(self):
        self.assertTrue(callable(gmail_process(FULL.get)))  # 만들기만 해서는 네트워크 호출이 없다


if __name__ == "__main__":
    unittest.main()
