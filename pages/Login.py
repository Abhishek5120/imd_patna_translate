import streamlit as st
from auth import require_login

st.set_page_config(
    page_title="Sign in | IMD Multi Language Translator",
    page_icon="🌧️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Display login page if not authenticated; once authenticated, route to main app
require_login()
st.switch_page("app.py")
