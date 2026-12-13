"""Sign in via the real Streamlit UI with isolated synthetic secrets."""
from secrets import token_urlsafe
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from access import Limits


def signed_in_app(case):
    case.enterContext(patch("access.limits", Limits()))
    password = token_urlsafe(24)
    app = AppTest.from_file("app.py", default_timeout=15)
    app.secrets.update(APP_PASSWORD=password, GEMINI_API_KEY="test", GOOGLE_MAPS_API_KEY="test")
    app.run()
    app.text_input[0].set_value(password)
    app.button[0].click().run()
    case.assertFalse(app.exception)
    return app
