"""Shared presentation helpers. User-provided values are displayed as text."""
from html import escape
import streamlit as st


def heading(title, subtitle="", tag=""):
    label = f'<span class="tag">{escape(tag)}</span>' if tag else ""
    note = f'<p>{escape(subtitle)}</p>' if subtitle else ""
    st.html(f'<div class="page-heading"><div><h2>{escape(title)}</h2>{note}</div>{label}</div>')


def empty_state(icon, title, guidance):
    with st.container(border=True, horizontal=True, vertical_alignment="center"):
        st.markdown(f"### :material/{icon}:")
        with st.container(gap=None):
            st.markdown(f"**{title}**")
            st.caption(guidance)


def metrics(entries):
    with st.container(horizontal=True, gap="small"):
        for label, value in entries:
            st.metric(label, value, border=True)
