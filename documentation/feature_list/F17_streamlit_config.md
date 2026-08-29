# F17 — `.streamlit/config.toml` with increased upload size

## Status
Not implemented.

## Dependencies
- None.

## What this feature does

Streamlit's default maximum file upload size is 200 MB. Garmin CSV exports can be large, and ZIP files containing them may also be substantial. This feature creates a `.streamlit/config.toml` file that raises the limit to 2048 MB (2 GB).

## Implementation

Create the file `.streamlit/config.toml` in the project root:

```toml
[server]
maxUploadSize = 2048
```

That's the entire file. No other configuration is needed.

## Notes
- The `.streamlit/` directory must be in the project root (same level as `app.py`).
- This setting applies to all `st.file_uploader` widgets in the app.
- The file is safe to commit to git — it contains no secrets.
- 2048 MB (2 GB) matches the value used in the reference project. It is intentionally generous to avoid silent upload failures on large datasets.
