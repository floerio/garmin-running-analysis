# F13 — Automatic CSV backup on upload

## Status
Not implemented.

## Dependencies
- F12 (ZIP upload) — both features together replace the current upload logic. Implement together.

## What this feature does

Currently when the user uploads a new CSV, the existing `data.csv` is overwritten directly (via the merge logic). This feature replaces that approach with a **replace + backup** strategy:

1. Before replacing `data.csv`, the current file is copied to `data_<timestamp>.csv` (e.g. `data_20260901143022.csv`) in the project root.
2. The new CSV bytes are written to `data.csv`.
3. The stale `data.parquet` is deleted so it is regenerated on the next query.
4. The backup filename is returned and shown to the user in a success message.

This means uploads are always non-destructive — the previous dataset is always recoverable.

## Implementation

### Add `replace_csv()` to `src/core.py`

```python
import shutil
import datetime

def replace_csv(csv_bytes: bytes) -> str:
    """Back up the current data.csv with a timestamp and replace it with new bytes.

    Returns the backup filename.
    """
    timestamp = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    backup_name = f"data_{timestamp}.csv"
    shutil.copy2(CSV_FILE, backup_name)
    logger.info("Backed up existing data.csv to %s", backup_name)

    with open(CSV_FILE, "wb") as f:
        f.write(csv_bytes)
    logger.info("Replaced data.csv with uploaded file (%d bytes)", len(csv_bytes))

    # Remove stale parquet so ensure_parquet() regenerates it on next query
    if os.path.exists(PARQUET_FILE):
        os.remove(PARQUET_FILE)
        logger.info("Removed stale %s — will be regenerated on next query", PARQUET_FILE)

    return backup_name
```

`shutil` and `datetime` are standard library modules. Add them to the imports at the top of `src/core.py` if not already present.

### Update `pages/config.py` — use `replace_csv()`

The upload button handler calls `replace_csv()` instead of the previous merge logic:

```python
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

### Remove old merge/upload logic from `src/core.py`

The current `src/core.py` contains `save_uploaded_file()` and `merge_data()` functions used by the old upload approach. Once `replace_csv()` and `validate_upload()` (F12) are in place, the old functions can be removed:
- `save_uploaded_file()`
- `merge_data()`

Also remove any import of `csv` or related modules that were only used by those functions.

## Notes
- Backup files (`data_*.csv`) accumulate in the project root. This is intentional — they serve as a simple recovery mechanism. They are not auto-cleaned.
- Add `data_*.csv` (excluding `data.csv` itself) to `.gitignore` to prevent backups from being committed:
  ```
  data_2*.csv
  ```
- `st.cache_resource.clear()` is called after the upload so the schema cache is invalidated and refreshed on the next page load.
