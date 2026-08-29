# F12 — ZIP file upload support

## Status
Not implemented.

## Dependencies
- None. (F13 has been dropped — this project keeps the existing `merge_data()` approach.)

## What this feature does

Currently the Config page only accepts `.csv` files via `st.file_uploader`. This feature extends
the upload to also accept `.zip` files. A valid ZIP must contain exactly one `.csv` file inside it.
The CSV is extracted to a temp file and then passed to the existing `merge_data()` flow — exactly
as if a plain CSV had been uploaded.

Error cases handled:
- ZIP does not contain any CSV → error message
- ZIP contains more than one CSV → error message listing the filenames
- File is not a valid ZIP → error message
- Extracted CSV column structure doesn't match → existing `validate_csv_structure()` catches this

## Implementation

### 1. Add ZIP extraction to `src/core.py`

Add `import io` and `import zipfile` at the top of `src/core.py` (both are stdlib — no new deps).

Add a new helper function:

```python
def extract_csv_from_zip(file_bytes: bytes) -> tuple[bytes | None, str]:
    """Extract a single CSV from a ZIP file given as raw bytes.

    Returns (csv_bytes, error_message).
    csv_bytes is None on error; error_message is empty string on success.
    """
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
            return zf.read(csv_names[0]), ""
    except zipfile.BadZipFile:
        return None, "The uploaded file is not a valid ZIP file."
```

### 2. Update `pages/config.py` — file uploader

Change `type=["csv"]` to `type=["csv", "zip"]` and add ZIP extraction before saving to temp:

```python
uploaded_file = st.file_uploader(
    "Upload CSV or ZIP",
    type=["csv", "zip"],
    help="Upload a Garmin CSV (or ZIP containing one CSV) to merge new activities (duplicates skipped)",
    key="data_upload",
)

if uploaded_file is not None:
    with st.spinner("Processing upload..."):
        try:
            file_bytes = uploaded_file.read()

            # Extract CSV from ZIP if needed
            if uploaded_file.name.lower().endswith(".zip"):
                csv_bytes, error = core.extract_csv_from_zip(file_bytes)
                if error:
                    st.error(f"❌ {error}")
                    st.stop()
            else:
                csv_bytes = file_bytes

            # Save extracted/raw CSV to temp file
            temp_path = "temp_upload.csv"
            core.save_uploaded_file_bytes(csv_bytes, temp_path)

            # Merge data (existing logic — dedup by Date + Title + Activity Type)
            rows_added, message = core.merge_data(temp_path)

            if os.path.exists(temp_path):
                os.remove(temp_path)

            st.success(message)
            st.rerun()
        except Exception as e:
            st.error(f"❌ Error processing upload: {e}")
```

### 3. Add `save_uploaded_file_bytes()` to `src/core.py`

The existing `save_uploaded_file()` takes a Streamlit `UploadedFile` object. We need a variant
that takes raw `bytes` (since after ZIP extraction we have bytes, not an UploadedFile):

```python
def save_uploaded_file_bytes(csv_bytes: bytes, save_path: str) -> None:
    """Write raw CSV bytes to disk."""
    with open(save_path, "wb") as f:
        f.write(csv_bytes)
```

## Notes
- `zipfile` and `io` are Python stdlib — no new dependency in `requirements.txt`.
- The `__` prefix filter excludes macOS metadata entries (`__MACOSX/`) from ZIP listings.
- The rest of the upload pipeline (`merge_data()`, duplicate detection, parquet regeneration)
  is unchanged — ZIP support is purely an extraction step before the existing flow.
- If F16 (material icons) has been implemented, update the error/success messages to use
  `:material/error:` and `:material/check_circle:` instead of emoji.
