import os
import streamlit as st

st.title(":material/lock: Garmin Running Analysis")

pwd = st.text_input("Password", type="password")
if st.button("Log in"):
    if pwd == os.getenv("APP_PASSWORD", ""):
        st.session_state.authenticated = True
        st.rerun()
    else:
        st.error("Wrong password")
