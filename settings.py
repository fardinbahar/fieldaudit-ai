"""Read only named settings. Streamlit Secrets take priority over local .env."""
from pathlib import Path

import streamlit as st
from dotenv import dotenv_values
from streamlit.errors import StreamlitSecretNotFoundError

ENV = Path(__file__).with_name(".env")


def setting(name, default=""):
    try:
        if name in st.secrets:
            value = st.secrets[name]
            return value.strip() if isinstance(value, str) else ""
    except StreamlitSecretNotFoundError:
        pass
    return (dotenv_values(ENV, interpolate=False).get(name) or default).strip()
