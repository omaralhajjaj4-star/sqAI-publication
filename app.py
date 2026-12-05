# dependencies
import streamlit as st

st.set_page_config(
    page_title="sqAI",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Define the app's page navigation.
navigation = st.navigation(
    [
        st.Page("views/home.py", title="Home", icon="🏠", default=True),
        st.Page("views/chat.py", title="Chat", icon="💬"),
    ]
)
navigation.run()
