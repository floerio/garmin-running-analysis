# F02 — Dedicated Login page

## Status
Not implemented.

## Dependencies
- F01 (Multi-page navigation) — the login page is served via `st.navigation(position="hidden")` from `app.py`.

## What this feature does

Currently the password gate is an inline `check_password()` function duplicated in both `app.py` and `pages/config.py`. It renders a title and form inline, mixed with app startup code.

This feature extracts the login UI into a clean, standalone `pages/login.py` that is the only page served when the user is not yet authenticated.

## Implementation

Create `pages/login.py` with the following content:

```python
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
```

## Changes to existing files

- In `app.py`: remove the `check_password()` function entirely. Auth is now handled by the `authenticated` flag in `app.py`'s nav logic (see F01).
- In `pages/config.py`: remove the `check_password()` function and its call. Auth is guaranteed by `app.py` before any page is served.

## Behaviour

- If `APP_PASSWORD` env var is not set: `authenticated` is `True` by default, login page is never shown.
- If `APP_PASSWORD` is set: unauthenticated users see only the login page (nav bar hidden). On correct password, `st.session_state.authenticated = True` and `st.rerun()` causes `app.py` to re-evaluate and serve the full navigation.
- Wrong password shows `st.error("Wrong password")`.
