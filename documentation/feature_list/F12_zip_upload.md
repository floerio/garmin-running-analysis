# F12 — ZIP file upload support

## Status
Not implemented.

## Dependencies
- F13 (Automatic CSV backup on upload) — both features together replace the current upload logic in `src/core.py` and `pages/config.py`.

## What this feature does

Currently the Config page only accepts `.csv` files via `st.file_uploader`. This feature extends the upload to also accept `.zip` files. A valid ZIP must contain exactly one `.csv` file inside it. The CSV is extracted and then processed exactly as a directly uploaded CSV.

Error cases handled:
- ZIP does not contain any CSV → error message
- ZIP contains more than one CSV → error message listing the found filenames
- File is not a valid ZIP → error message
- Extracted CSV does not match the column structure → existing validation catches this

## Implementation

### Changes to `src/core.py`

Replace or add the `validate_upload()` function. The current implementation only handles CSV. The new version handles both:

```python
import io
import zipfile

def validate_upload(file_bytes: bytes, filename: str) -> tuple[bytes, str]:
    """Extract and validate an uploaded CSV or ZIP file.

    Parameters
    ----------
    file_bytes : raw bytes from st.file_uploader
    filename   : original filename (used to detect zip)

    Returns
    -------
    (csv_bytes, error_message)
    csv_bytes is None if validation failed; error_message is empty string on success.
    """
    # ── Unzip if needed ───────────────────────────────────────────────────────
    if filename.lower().endswith(".zip"):
        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
                csv_names = [
                    n for n in zf.namelist()
                    if n.lower().endswith(".csv") and not os.path.basename(n).startswith("__")
                ]
                if not csv_names:
                    return None, "The ZIP file does not contain any CSV file."
                if len(csv_names) > 1:
                    return None, (
                        f"The ZIP file contains multiple CSV files: {csv_names}. "
                        "Please provide a ZIP with exactly one CSV."
                    )
                csv_bytes = zf.read(csv_names[0])
        except zipfile.BadZipFile:
            return None, "The uploaded file is not a valid ZIP file."
    else:
        csv_bytes = file_bytes

    # ── Validate column structure ─────────────────────────────────────────────
    try:
        new_columns = _get_csv_columns(csv_bytes)
    except Exception as e:
        return None, f"Could not read the uploaded CSV: {e}"

    try:
        with open(CSV_FILE, "rb") as f:
            existing_columns = _get_csv_columns(f.read())
    except Exception as e:
        return None, f"Could not read the existing data.csv for comparison: {e}"

    new_set = set(new_columns)
    existing_set = set(existing_columns)

    if new_set != existing_set:
        missing = sorted(existing_set - new_set)
        extra = sorted(new_set - existing_set)
        msg_parts = []
        if missing:
            msg_parts.append(f"Missing columns: {missing}")
        if extra:
            msg_parts.append(f"Extra columns: {extra}")
        return None, "Column structure does not match the current data.csv. " + " | ".join(msg_parts)

    return csv_bytes, ""


def _get_csv_columns(csv_bytes: bytes) -> list[str]:
    """Return the column names of a CSV given as raw bytes, using DuckDB."""
    tmp_path = CSV_FILE + ".upload_tmp.csv"
    with open(tmp_path, "wb") as f:
        f.write(csv_bytes)
    try:
        con = duckdb.connect()
        df = con.execute(
            f"DESCRIBE (SELECT * FROM read_csv_auto('{tmp_path}', sample_size=-1, ignore_errors=true))"
        ).df()
        return df["column_name"].tolist()
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
```

### Changes to `pages/config.py`

Update the file uploader to accept both `csv` and `zip`:

```python
uploaded_file = st.file_uploader(
    "Choose a CSV or ZIP file",
    type=["csv", "zip"],
    label_visibility="collapsed",
)

if uploaded_file is not None:
    file_bytes = uploaded_file.read()
    csv_bytes, error = core.validate_upload(file_bytes, uploaded_file.name)

    if error:
        st.error(f":material/error: {error}")
    else:
        col_info = core._get_csv_columns(csv_bytes)
        st.success(
            f":material/check_circle: File validated — {len(col_info)} columns match. "
            f"Ready to replace `data.csv`."
        )
        if st.button(":material/upload_file: Replace data.csv", type="primary"):
            backup_name = core.replace_csv(csv_bytes)
            core.ensure_parquet()
            st.cache_resource.clear()
            st.success(
                f":material/check_circle: Uploaded successfully. "
                f"Previous file backed up as `{backup_name}`."
            )
            st.info("The new data will be active on the next query. Reload the page to refresh the schema.")
```

Note: `replace_csv()` is part of F13 — implement that alongside this feature.

## Notes
- `zipfile` is part of the Python standard library — no new dependency needed.
- `io` is already imported in `src/core.py`.
- The `__` prefix filter (`not os.path.basename(n).startswith("__")`) excludes macOS metadata files like `__MACOSX/` that appear in ZIPs created on macOS.
