"""Exercise the access boundary with fake settings and mocked HTTP calls."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from access import Limits
from app_test_utils import signed_in_app
from gemini_client import GeminiError, generate
from assessment import Review
from settings import setting


class ProtectionTests(TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.database = Path(folder) / "demo.db"
        self.enterContext(patch("report_store.DB", self.database))
        self.limits = self.enterContext(patch("access.limits", Limits()))
        self.enterContext(patch("settings.ENV", Path(folder) / ".env"))
        self.get = self.enterContext(patch("requests.get"))
        self.post = self.enterContext(patch("requests.post"))

    def test_locked_and_throttled(self):
        app = AppTest.from_file("app.py", default_timeout=15)
        app.secrets["APP_PASSWORD"] = ""
        app.run()
        self.assertTrue(app.error)
        self.assertFalse(app.tabs)
        self.assertFalse(self.database.exists())
        app.secrets["APP_PASSWORD"] = token_urlsafe(24)
        app.run()
        for _ in range(11):
            app.text_input[0].set_value("incorrect")
            app.button[0].click().run()
        self.assertIn("Too many", app.warning[0].value)
        self.assertFalse(app.tabs)
        self.assertFalse(self.database.exists())
        self.get.assert_not_called()
        self.post.assert_not_called()

    def test_sign_out(self):
        app = signed_in_app(self)
        app.text_input[0].set_value("Example").run()
        next(b for b in app.button if b.label == "Sign out").click().run()
        self.assertFalse(app.tabs)
        self.assertEqual(app.text_input[0].label, "Access password")
        self.assertFalse(app.text_input[0].value)
        self.assertNotIn("audit", app.session_state)
        self.get.assert_not_called()
        self.post.assert_not_called()

    def test_local_and_cloud(self):
        import settings
        settings.ENV.write_text("GEMINI_API_KEY=local\nGEMINI_MODEL=testmodel\n")
        with patch("settings.st.secrets", {}):
            self.assertEqual(setting("GEMINI_API_KEY"), "local")
        with patch("settings.st.secrets", {"GEMINI_API_KEY": "cloud"}):
            self.assertEqual(setting("GEMINI_API_KEY"), "cloud")
            self.assertEqual(setting("GEMINI_MODEL"), "testmodel")

    def test_rate_limits(self):
        with patch("access.monotonic", return_value=10):
            with ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(lambda _: self.limits.allow("test", 3, 60), range(25)))
            self.assertEqual(sum(results), 3)
            self.assertTrue(self.limits.allow("other", 3, 60))
        with patch("access.monotonic", return_value=70):
            self.assertTrue(self.limits.allow("test", 3, 60))

    def test_cloud_key_and_attempt_cap(self):
        app = signed_in_app(self)
        self.get.return_value.status_code = 403
        for _ in range(6):
            next(b for b in app.button if b.label == "Load Google Maps reviews").click().run()
        self.assertEqual(self.get.call_count, 5)
        self.assertEqual(self.get.call_args.kwargs["headers"]["X-Goog-Api-Key"], "test")
        self.assertTrue(any("limit reached" in s for s in app.warning.values))
        self.post.assert_not_called()

    def test_shared_and_payload_limit(self):
        with patch("gemini_client.setting", return_value="test"), patch.dict("access.DAILY", {"Gemini": 1}):
            self.post.return_value.status_code = 429
            with self.assertRaisesRegex(GeminiError, "Input exceeds"):
                generate("test", {"text":"a"*24001}, Review)
            with self.assertRaisesRegex(GeminiError, "quota"):
                generate("test", {}, Review)
            with self.assertRaisesRegex(GeminiError, "shared"):
                generate("test", {}, Review)
            self.post.assert_called_once()
