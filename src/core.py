"""Shared logic for the AI Data Assistant.

Used by both the CLI (query_assistant.py) and the web app (app.py).
Keeps all OpenAI/DuckDB/matplotlib logic in one place.
"""
import os
import re
import io
import zipfile
import logging
import shutil
from typing import Optional
import duckdb
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
import numpy as np
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

# Import prompt_manager for prompt rendering
from . import prompt_manager

# ── Logging setup ─────────────────────────────────────────────────────────────
# Ensure logs directory exists
import os
import sys
import warnings
os.makedirs("logs", exist_ok=True)

# Configure logging to file
logging.basicConfig(
    filename="logs/app.log",
    level=logging.WARNING,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# Also add console handler to see warnings in Streamlit console
console_handler = logging.StreamHandler(sys.stdout)
console_handler.setLevel(logging.WARNING)
console_handler.setFormatter(logging.Formatter('%(asctime)s [%(levelname)s] %(message)s'))
logger.addHandler(console_handler)

# Redirect Python warnings to logging
warnings.filterwarnings("default")

# Custom warning handler
class WarningToLogHandler(logging.Handler):
    def emit(self, record):
        logger.warning(f"Python Warning: {record.getMessage()}")

# Set up warnings to use our logger
logging.captureWarnings(True)

client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)

DATA_DIR = "data_files"
CSV_FILE = f"{DATA_DIR}/data.csv"
PARQUET_FILE = f"{DATA_DIR}/data.parquet"
SPLITS_CSV_FILE = f"{DATA_DIR}/splits.csv"
SPLITS_PARQUET_FILE = f"{DATA_DIR}/splits.parquet"
GPX_DIR = "data_files/gpx_files"
GPX_METADATA_FILE = f"{DATA_DIR}/gpx_metadata.parquet"
MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")
MODEL_SELECTION_POSSIBLE = os.getenv("MODEL_SELECTION_POSSIBLE", "").strip().lower() == "true"

LLM_RESULT_ROW_LIMIT = 200

# Load prompts and data dictionary at module level (shared across all instances)
# This is loaded once when core.py is first imported
from . import data_dictionary_manager
from . import business_glossary_manager
PROMPTS = prompt_manager.load_all()
DATA_DICTIONARY = data_dictionary_manager.load()
BUSINESS_GLOSSARY = business_glossary_manager.load()

# Models that are NOT chat/completion models — excluded from the selector
_EXCLUDED_MODEL_KEYWORDS = [
    "embedding", "embed", "rerank", "tts", "whisper", "image", "vision",
    "bge", "ada", "realtime",
]


def get_available_models() -> list[str]:
    """Fetch available chat models from the provider, excluding non-chat models."""
    try:
        models = client.models.list()
        result = []
        for m in sorted(models, key=lambda x: x.id):
            mid = m.id.lower()
            if any(kw in mid for kw in _EXCLUDED_MODEL_KEYWORDS):
                continue
            result.append(m.id)
        return result
    except Exception:
        return [MODEL]  # fallback to env-configured model


# ── Step 0: Convert CSV to Parquet if needed ─────────────────────────────────
def ensure_parquet(csv_file: str = CSV_FILE, parquet_file: str = PARQUET_FILE) -> str:
    # Ensure data directory exists
    os.makedirs(DATA_DIR, exist_ok=True)
    
    csv_mtime = os.path.getmtime(csv_file)
    parquet_exists = os.path.exists(parquet_file)
    parquet_mtime = os.path.getmtime(parquet_file) if parquet_exists else 0

    if not parquet_exists or csv_mtime > parquet_mtime:
        con = duckdb.connect()
        con.execute(
            f"COPY (SELECT * FROM read_csv_auto('{csv_file}', sample_size=-1, ignore_errors=true)) "
            f"TO '{parquet_file}' (FORMAT PARQUET)"
        )
        
        # Also convert splits.csv if it exists
        if os.path.exists(SPLITS_CSV_FILE):
            splits_csv_mtime = os.path.getmtime(SPLITS_CSV_FILE)
            splits_parquet_exists = os.path.exists(SPLITS_PARQUET_FILE)
            splits_parquet_mtime = os.path.getmtime(SPLITS_PARQUET_FILE) if splits_parquet_exists else 0
            
            if not splits_parquet_exists or splits_csv_mtime > splits_parquet_mtime:
                con.execute(
                    f"COPY (SELECT * FROM read_csv_auto('{SPLITS_CSV_FILE}', sample_size=-1, ignore_errors=true)) "
                    f"TO '{SPLITS_PARQUET_FILE}' (FORMAT PARQUET)"
                )
                return f"Converted {csv_file} → {parquet_file} and {SPLITS_CSV_FILE} → {SPLITS_PARQUET_FILE}"
        
        return f"Converted {csv_file} → {parquet_file}"
    return f"Using existing {parquet_file}"


# ── Data Upload Functions ──────────────────────────────────────────────────
# Unique key columns for duplicate detection (Option A: Date + Title + Activity Type)
UNIQUE_KEY_COLS = ["Date", "Title", "Activity Type"]


def validate_csv_structure(uploaded_df: pd.DataFrame, existing_df: pd.DataFrame) -> tuple[bool, str]:
    """Validate that uploaded CSV has the same column structure as existing data.
    
    Args:
        uploaded_df: DataFrame from uploaded CSV
        existing_df: DataFrame from existing parquet
        
    Returns:
        Tuple of (is_valid: bool, error_message: str)
    """
    uploaded_cols = set(uploaded_df.columns)
    existing_cols = set(existing_df.columns)
    
    # Debug logging
    logger.info(f"Uploaded CSV columns: {sorted(uploaded_cols)}")
    logger.info(f"Existing data columns: {sorted(existing_cols)}")
    
    if uploaded_cols == existing_cols:
        return True, ""
    
    missing_in_upload = existing_cols - uploaded_cols
    extra_in_upload = uploaded_cols - existing_cols
    
    error_parts = []
    if missing_in_upload:
        error_parts.append(f"Missing columns: {sorted(missing_in_upload)}")
    if extra_in_upload:
        error_parts.append(f"Extra columns: {sorted(extra_in_upload)}")
    
    return False, " | ".join(error_parts)


def merge_data(new_csv_path: str, csv_file: str = CSV_FILE, parquet_file: str = PARQUET_FILE) -> tuple[int, str]:
    """Merge new CSV data with existing data, skipping duplicates.
    
    Uses UNIQUE_KEY_COLS (Date + Title + Activity Type) to identify duplicates.
    
    Args:
        new_csv_path: Path to uploaded CSV file
        csv_file: Path to existing CSV (will be updated)
        parquet_file: Path to parquet file (will be regenerated)
        
    Returns:
        Tuple of (rows_added: int, message: str)
    """
    # Load existing data
    if not os.path.exists(parquet_file):
        # If no existing data, just copy the new file
        import shutil
        shutil.copy(new_csv_path, csv_file)
        ensure_parquet(csv_file, parquet_file)
        # Count rows in new file
        try:
            new_df = pd.read_csv(new_csv_path, on_bad_lines='skip', decimal=',')
        except Exception:
            new_df = pd.read_csv(new_csv_path, on_bad_lines='skip')
        
        return len(new_df), f"✅ Created new dataset with {len(new_df)} activities"
    
    existing_df = pd.read_parquet(parquet_file)
    
    # Load new data with European decimal format handling
    # Use on_bad_lines='skip' to handle any problematic rows
    # Handle comma decimal separators (European format)
    try:
        # Try reading with comma as decimal separator
        new_df = pd.read_csv(new_csv_path, on_bad_lines='skip', decimal=',')
    except Exception:
        # Fallback to default if comma decimal fails
        new_df = pd.read_csv(new_csv_path, on_bad_lines='skip')
    

    
    # Validate structure
    is_valid, error_msg = validate_csv_structure(new_df, existing_df)
    if not is_valid:
        return 0, f"❌ Column structure mismatch: {error_msg}"
    
    # Check for required unique key columns
    for col in UNIQUE_KEY_COLS:
        if col not in new_df.columns:
            return 0, f"❌ Missing required column for duplicate detection: {col}"
    
    # Normalize string columns: strip whitespace and convert to string
    for col in UNIQUE_KEY_COLS:
        if col in existing_df.columns:
            existing_df[col] = existing_df[col].astype(str).str.strip()
        if col in new_df.columns:
            new_df[col] = new_df[col].astype(str).str.strip()
    
    # Normalize Date column to consistent format (YYYY-MM-DD HH:MM:SS)
    # Handle various Garmin date formats
    if "Date" in existing_df.columns:
        existing_df["Date"] = pd.to_datetime(existing_df["Date"], errors='coerce').dt.strftime('%Y-%m-%d %H:%M:%S')
    if "Date" in new_df.columns:
        new_df["Date"] = pd.to_datetime(new_df["Date"], errors='coerce').dt.strftime('%Y-%m-%d %H:%M:%S')
    
    # Create unique keys for both DataFrames
    existing_df["__merge_key__"] = existing_df[UNIQUE_KEY_COLS].astype(str).apply("|".join, axis=1)
    new_df["__merge_key__"] = new_df[UNIQUE_KEY_COLS].astype(str).apply("|".join, axis=1)
    
    # Find new rows (not in existing data)
    new_rows = new_df[~new_df["__merge_key__"].isin(existing_df["__merge_key__"])]
    
    if new_rows.empty:
        return 0, "ℹ️ No new activities found in uploaded file"
    
    # Merge: existing + new rows
    merged_df = pd.concat([existing_df, new_rows], ignore_index=True)
    
    # Remove temporary key column
    merged_df = merged_df.drop(columns=["__merge_key__"])
    new_df = new_df.drop(columns=["__merge_key__"])
    
    # Save merged data to CSV
    merged_df.to_csv(csv_file, index=False)
    
    # Regenerate parquet
    ensure_parquet(csv_file, parquet_file)
    
    return len(new_rows), f"✅ Added {len(new_rows)} new activities"


def save_uploaded_file(uploaded_file, save_path: str) -> str:
    """Save an uploaded Streamlit file to disk.
    
    Args:
        uploaded_file: Streamlit UploadedFile object
        save_path: Where to save the file
        
    Returns:
        Path to saved file
    """
    with open(save_path, "wb") as f:
        f.write(uploaded_file.getbuffer())
    return save_path


def save_uploaded_file_bytes(csv_bytes: bytes, save_path: str) -> None:
    """Write raw CSV bytes to disk."""
    with open(save_path, "wb") as f:
        f.write(csv_bytes)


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


# ── Result formatting for LLM prompts ───────────────────────────────────────
def format_result_for_prompt(df: pd.DataFrame) -> str:
    """Format a query result DataFrame as a text table for injection into LLM prompts.

    Truncates to LLM_RESULT_ROW_LIMIT rows and appends a note when the result
    is larger, so the LLM is aware it is seeing a partial result.
    """
    if df.empty:
        return "No results found."
    if len(df) <= LLM_RESULT_ROW_LIMIT:
        return df.to_string(index=False)
    truncated = df.head(LLM_RESULT_ROW_LIMIT).to_string(index=False)
    return (
        f"{truncated}\n\n"
        f"[Result truncated: showing {LLM_RESULT_ROW_LIMIT} of {len(df)} rows. "
        "The full result is available in the data table below.]"
    )


# ── Step 1: Inspect Parquet schema for the LLM ──────────────────────────────
def get_schema(parquet_file: str = PARQUET_FILE) -> str:
    con = duckdb.connect()
    con.execute(f"CREATE VIEW data AS SELECT * FROM read_parquet('{parquet_file}')")
    col_info_df = con.execute("DESCRIBE data").df()
    col_info = ", ".join(f"{row['column_name']} ({row['column_type']})" for _, row in col_info_df.iterrows())
    sample = con.execute("SELECT * FROM data LIMIT 5").df().to_string(index=False)
    
    # Check if splits table exists and add it to the schema
    splits_schema = ""
    if os.path.exists(SPLITS_PARQUET_FILE):
        try:
            con.execute(f"CREATE VIEW splits AS SELECT * FROM read_parquet('{SPLITS_PARQUET_FILE}')")
            splits_col_info_df = con.execute("DESCRIBE splits").df()
            splits_col_info = ", ".join(f"{row['column_name']} ({row['column_type']})" for _, row in splits_col_info_df.iterrows())
            splits_sample = con.execute("SELECT * FROM splits LIMIT 5").df().to_string(index=False)
            splits_schema = f"\n\nSplits table: {splits_col_info}\n\nSplits sample rows:\n{splits_sample}"
        except Exception as e:
            logger.debug(f"Could not load splits schema: {e}")
    
    return f"Columns: {col_info}\n\nSample rows:\n{sample}{splits_schema}"


def get_schema_df(parquet_file: str = PARQUET_FILE) -> pd.DataFrame:
    """Returns the schema as a clean DataFrame with columns: Column, Type, Table.
    
    Returns a DataFrame with schema information for both data and splits tables.
    """
    con = duckdb.connect()
    con.execute(f"CREATE VIEW data AS SELECT * FROM read_parquet('{parquet_file}')")
    df = con.execute("DESCRIBE data").df()[["column_name", "column_type"]]
    df.columns = ["Column", "Type"]
    df["Table"] = "data"
    
    # Add splits table schema if it exists
    if os.path.exists(SPLITS_PARQUET_FILE):
        con.execute(f"CREATE VIEW splits AS SELECT * FROM read_parquet('{SPLITS_PARQUET_FILE}')")
        splits_df = con.execute("DESCRIBE splits").df()[["column_name", "column_type"]]
        splits_df.columns = ["Column", "Type"]
        splits_df["Table"] = "splits"
        df = pd.concat([df, splits_df], ignore_index=True)
    
    return df


# ── Shared SQL writing guidelines to avoid common LLM mistakes ──────────────
# Now stored in prompts/sql_guidelines.md and loaded via prompt_manager
# Kept here for backward compatibility if needed, but no longer used
SQL_GUIDELINES = prompt_manager.original_text("sql_guidelines")


# ── Step 2: LLM generates SQL ────────────────────────────────────────────────
def _format_history_for_prompt(history: list[dict]) -> str:
    """Format conversation history into a readable context block for the LLM."""
    if not history:
        return ""
    lines = ["Previous questions and their SQL queries for context:"]
    for i, item in enumerate(history, 1):
        lines.append(f"\n[{i}] Question: {item['question']}")
        lines.append(f"    SQL: {item['final_sql']}")
        if not item['df'].empty:
            lines.append(f"    Result preview: {item['df'].head(3).to_string(index=False)}")
    return "\n".join(lines)


def call_llm(prompt: str, model: str = MODEL) -> str:
    """Call the LLM with a fully-rendered prompt string."""
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
    )
    return response.choices[0].message.content.strip()


def generate_sql(question: str, schema: str, history: Optional[list] = None, model: str = MODEL, prompts: Optional[dict] = None) -> str:
    """Generate DuckDB SQL query from a user question.
    
    Args:
        question: User's question in plain English
        schema: Database schema information
        history: Optional conversation history for context
        model: LLM model to use
        prompts: Optional prompts dict (defaults to module-level PROMPTS)
    """
    if prompts is None:
        prompts = PROMPTS
    
    history_block = _format_history_for_prompt(history or [])
    history_section = f"""
{history_block}

The user may refer to previous questions (e.g. "split that by month", "now filter by year").
Use the context above to resolve what "that" or "this" refers to.
""" if history_block else ""

    rendered_prompt = prompt_manager.render(
        "generate_sql",
        prompts,
        question=question,
        schema=schema,
        data_dictionary=DATA_DICTIONARY,
        sql_guidelines=prompts.get("sql_guidelines", ""),
        history_section=history_section,
    )
    
    result = call_llm(rendered_prompt, model=model)
    result = result.removeprefix("```sql").removeprefix("```").removesuffix("```").strip()
    return result


# ── Step 3: Run SQL with DuckDB ──────────────────────────────────────────────
def run_query(sql: str, parquet_file: str = PARQUET_FILE) -> pd.DataFrame:
    con = duckdb.connect()
    con.execute(f"CREATE VIEW data AS SELECT * FROM read_parquet('{parquet_file}')")
    # Also register splits table if it exists
    if os.path.exists(SPLITS_PARQUET_FILE):
        con.execute(f"CREATE VIEW splits AS SELECT * FROM read_parquet('{SPLITS_PARQUET_FILE}')")
    return con.execute(sql).df()


# ── Step 3b: LLM fixes broken SQL ────────────────────────────────────────────
def fix_sql(sql: str, error: str, schema: str, model: str = MODEL, prompts: Optional[dict] = None) -> str:
    """Fix a failed SQL query using the LLM.
    
    Args:
        sql: The failed SQL query
        error: The error message from DuckDB
        schema: Database schema information
        model: LLM model to use
        prompts: Optional prompts dict (defaults to module-level PROMPTS)
    """
    if prompts is None:
        prompts = PROMPTS
    
    rendered_prompt = prompt_manager.render(
        "fix_sql",
        prompts,
        sql=sql,
        error=error,
        schema=schema,
        data_dictionary=DATA_DICTIONARY,
        sql_guidelines=prompts.get("sql_guidelines", ""),
    )
    
    result = call_llm(rendered_prompt, model=model)
    result = result.removeprefix("```sql").removeprefix("```").removesuffix("```").strip()
    return result


def run_query_with_retries(sql: str, schema: str, parquet_file: str = PARQUET_FILE, max_retries: int = 3, model: str = MODEL, prompts: Optional[dict] = None):
    """Runs the SQL, asking the LLM to fix it on failure. Returns (df, final_sql, attempts_log).
    
    Args:
        sql: SQL query to execute
        schema: Database schema information
        parquet_file: Path to parquet file
        max_retries: Maximum number of retry attempts
        model: LLM model to use
        prompts: Optional prompts dict (defaults to module-level PROMPTS)
    """
    if prompts is None:
        prompts = PROMPTS
    
    attempts_log = []
    for attempt in range(1, max_retries + 1):
        try:
            df = run_query(sql, parquet_file)
            return df, sql, attempts_log
        except Exception as e:
            attempts_log.append(f"Attempt {attempt}/{max_retries} failed: {e}")
            logger.warning("SQL error (attempt %d/%d): %s\nSQL:\n%s", attempt, max_retries, e, sql)
            if attempt < max_retries:
                sql = fix_sql(sql, str(e), schema, model=model, prompts=prompts)
            else:
                logger.error("SQL failed after %d attempts: %s\nFinal SQL:\n%s", max_retries, e, sql)
                raise
    return None, sql, attempts_log


# ── Step 4: LLM generates chart code ─────────────────────────────────────────
def _safe_pace_to_seconds(val):
    """Convert a pace string like '6:30', '6:30.', '6.' to total seconds."""
    if pd.isna(val):
        return None
    s = str(val).strip().rstrip(".")
    parts = s.split(":")
    try:
        if len(parts) == 2:
            return int(parts[0]) * 60 + int(parts[1].rstrip("."))
        return int(float(parts[0])) * 60
    except (ValueError, IndexError):
        return None


def generate_chart_code(question: str, result_df: pd.DataFrame, model: str = MODEL, prompts: Optional[dict] = None) -> Optional[str]:
    """Ask the LLM if a chart makes sense. Returns cleaned Python code, or None.
    
    Args:
        question: User's question in plain English
        result_df: The query result DataFrame
        model: LLM model to use
        prompts: Optional prompts dict (defaults to module-level PROMPTS)
    """
    if prompts is None:
        prompts = PROMPTS
    
    result_str = format_result_for_prompt(result_df)
    rendered_prompt = prompt_manager.render(
        "generate_chart_code",
        prompts,
        question=question,
        result_str=result_str,
        data_dictionary=DATA_DICTIONARY,
    )
    
    result = call_llm(rendered_prompt, model=model)
    result = result.removeprefix("```python").removeprefix("```").removesuffix("```").strip()

    if result.upper() == "NO":
        return None
    return result


def render_chart(code: str, question: str, result_df: pd.DataFrame):
    """Executes LLM-generated chart code and returns the matplotlib Figure (does NOT call plt.show()).
    Returns None on error."""
    try:
        # Fix common LLM mistakes in generated matplotlib code

        # set_formatter → set_major_formatter (bare axes)
        code = code.replace(".set_formatter(", ".set_major_formatter(")

        # xaxis.set_formatter / yaxis.set_formatter → set_major_formatter
        code = re.sub(
            r"\.(x|y)axis\.set_formatter\(",
            lambda m: f".{m.group(1)}axis.set_major_formatter(",
            code,
        )

        # Fragile pace lambda → safe_pace_to_seconds
        code = re.sub(
            r"lambda x:\s*int\(x\.split\(':'\)\[0\]\)\s*\*\s*60\s*\+\s*int\(x\.split\(':'\)\[1\][^)]*\)",
            "safe_pace_to_seconds",
            code,
        )

        # Remove plt.show() — caller decides how/whether to display the figure
        code = code.replace("plt.show()", "")

        # Pre-process DataFrame before handing it to LLM code
        df_clean = result_df.copy()

        # Convert datetime columns to string so LLM .str accessor calls work
        dt_cols = df_clean.select_dtypes(include=["datetime64[ns]", "datetimetz"]).columns
        for col in dt_cols:
            df_clean[col] = df_clean[col].astype(str)

        # Strip emojis/non-ASCII from string columns to avoid matplotlib font warnings
        str_cols = df_clean.select_dtypes(include=["object", "string"]).columns
        for col in str_cols:
            df_clean[col] = (
                df_clean[col].astype(str).str.encode("ascii", errors="ignore").str.decode("ascii").str.strip()
            )

        question_escaped = question.replace('"', '\\"')
        code += (
            f"\nplt.gcf().suptitle('Q: \"{question_escaped}\"', fontsize=13, fontweight='bold', y=1.02)"
            f"\nplt.tight_layout()"
        )

        plt.close("all")
        exec(
            code,
            {
                "df": df_clean,
                "plt": plt,
                "pd": pd,
                "FuncFormatter": FuncFormatter,
                "np": np,
                "safe_pace_to_seconds": _safe_pace_to_seconds,
            },
        )
        return plt.gcf()
    except Exception as e:
        logger.error("Chart rendering failed: %s\nCode:\n%s", e, code)
        return None


def render_chart_with_retries(code: str, question: str, result_df: pd.DataFrame, max_retries: int = 3, model: str = MODEL, prompts: Optional[dict] = None) -> Optional[plt.Figure]:
    """Renders chart code with retry mechanism. If chart fails, asks LLM to fix the code and retries.
    
    Args:
        code: Chart code to execute
        question: User's question
        result_df: The query result DataFrame
        max_retries: Maximum number of retry attempts
        model: LLM model to use
        prompts: Optional prompts dict
    
    Returns:
        matplotlib Figure or None if all retries fail
    """
    if prompts is None:
        prompts = PROMPTS
    
    attempts_log = []
    for attempt in range(1, max_retries + 1):
        fig = render_chart(code, question, result_df)
        if fig is not None:
            return fig
        
        attempts_log.append(f"Chart rendering attempt {attempt}/{max_retries} failed")
        
        # Try to fix the chart code
        if attempt < max_retries:
            try:
                fixed_code = fix_chart_code(code, attempts_log[-1], model=model, prompts=prompts)
                if fixed_code and fixed_code != code:
                    code = fixed_code
                    logger.info(f"Fixed chart code on attempt {attempt}")
            except Exception as e:
                logger.warning(f"Failed to fix chart code: {e}")
                break
    
    logger.error(f"Chart rendering failed after {max_retries} attempts. Final code:\n{code}")
    return None


def fix_chart_code(code: str, error: str, model: str = MODEL, prompts: Optional[dict] = None) -> Optional[str]:
    """Fix broken chart code using the LLM.
    
    Args:
        code: The broken chart code
        error: The error message
        model: LLM model to use
        prompts: Optional prompts dict
    
    Returns:
        Fixed chart code or None
    """
    if prompts is None:
        prompts = PROMPTS
    
    try:
        rendered = prompt_manager.render(
            "fix_chart_code",
            prompts,
            code=code,
            error=error,
        )
        result = call_llm(rendered, model=model)
        # Extract code from response
        result = result.strip()
        if result.startswith("```python") or result.startswith("```"):
            result = result.split("```")[1].strip()
        if result.startswith("python"):
            result = result[6:].strip()
        return result if result else None
    except Exception as e:
        logger.error(f"Failed to fix chart code: {e}")
        return None


# ── Step 5: LLM formulates a nice answer ─────────────────────────────────────
def formulate_answer(question: str, result_df: pd.DataFrame, history: Optional[list] = None, model: str = MODEL, prompts: Optional[dict] = None) -> str:
    """Generate a plain-English answer from query results.
    
    Args:
        question: User's question in plain English
        result_df: The query result DataFrame
        history: Optional conversation history for context
        model: LLM model to use
        prompts: Optional prompts dict (defaults to module-level PROMPTS)
    """
    if prompts is None:
        prompts = PROMPTS
    
    result_str = format_result_for_prompt(result_df)
    history_block = _format_history_for_prompt(history or [])
    history_section = f"""
{history_block}

The user may refer to previous questions. Use the context above if needed.
""" if history_block else ""

    rendered_prompt = prompt_manager.render(
        "formulate_answer",
        prompts,
        question=question,
        result_str=result_str,
        data_dictionary=DATA_DICTIONARY,
        history_section=history_section,
    )
    
    return call_llm(rendered_prompt, model=model)


# ── Feature 10: Follow-up Suggestions ───────────────────────────────────────
def generate_followup_suggestions(question: str, result_df: pd.DataFrame, model: str = MODEL, prompts: Optional[dict] = None) -> list[str]:
    """Generate up to 5 follow-up question suggestions based on the answer.

    Returns a list of suggestion strings, or [] on any error.
    """
    if prompts is None:
        prompts = PROMPTS
    try:
        result_str = format_result_for_prompt(result_df)
        rendered_prompt = prompt_manager.render(
            "suggest_followups",
            prompts,
            question=question,
            result_str=result_str,
        )
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": rendered_prompt}],
            temperature=0.3,
        )
        raw = response.choices[0].message.content.strip()
        suggestions = []
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            # Strip leading numbering ("1. ", "- ", "* ")
            line = re.sub(r"^[\d]+\.\s*", "", line)
            line = re.sub(r"^[-*]\s*", "", line)
            if line:
                suggestions.append(line)
        return suggestions[:5]
    except Exception as e:
        logger.warning("generate_followup_suggestions failed: %s", e)
        return []


# ── Feature 11: Chat Mode ─────────────────────────────────────────────────────
def classify_intent(question: str, last_question: str, last_result_preview: str, history: Optional[list] = None, model: str = MODEL, prompts: Optional[dict] = None) -> str:
    """Classify user intent as NEW_QUERY, FOLLOWUP, or UNCLEAR.

    Always returns a valid value — never raises.
    """
    if prompts is None:
        prompts = PROMPTS
    try:
        history_section = _format_history_for_prompt(history or [])
        rendered_prompt = prompt_manager.render(
            "chat_intent",
            prompts,
            question=question,
            last_question=last_question,
            last_result_preview=last_result_preview,
            history_section=history_section,
        )
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": rendered_prompt}],
            temperature=0,
        )
        intent = response.choices[0].message.content.strip().upper()
        if intent not in ("NEW_QUERY", "FOLLOWUP", "UNCLEAR"):
            return "NEW_QUERY"
        return intent
    except Exception as e:
        logger.warning("classify_intent failed: %s", e)
        return "NEW_QUERY"


def formulate_followup_answer(question: str, last_question: str, last_result: str, history: Optional[list] = None, model: str = MODEL, prompts: Optional[dict] = None) -> str:
    """Generate a conversational answer for a FOLLOWUP question (no SQL)."""
    if prompts is None:
        prompts = PROMPTS
    history_section = _format_history_for_prompt(history or [])
    rendered_prompt = prompt_manager.render(
        "chat_followup",
        prompts,
        question=question,
        last_question=last_question,
        last_result=last_result,
        history_section=history_section,
    )
    return call_llm(rendered_prompt, model=model)


def formulate_general_answer(question: str, history: Optional[list] = None, model: str = MODEL, prompts: Optional[dict] = None) -> str:
    """Generate a conversational answer for UNCLEAR questions (no SQL)."""
    if prompts is None:
        prompts = PROMPTS
    history_section = _format_history_for_prompt(history or [])
    rendered_prompt = prompt_manager.render(
        "chat_general",
        prompts,
        question=question,
        history_section=history_section,
    )
    return call_llm(rendered_prompt, model=model)


def answer_question(question: str, schema: str, history: Optional[list] = None, max_retries: int = 3, model: str = MODEL, prompts: Optional[dict] = None):
    """High-level orchestration: SQL -> query -> answer -> chart.
    Returns a dict with keys: sql, df, answer, chart_code, fig (fig may be None).
    
    Args:
        question: User's question in plain English
        schema: Database schema information
        history: Optional conversation history for context
        max_retries: Maximum number of retry attempts for SQL
        model: LLM model to use
        prompts: Optional prompts dict (defaults to module-level PROMPTS)
    """
    if prompts is None:
        prompts = PROMPTS
    
    sql = generate_sql(question, schema, history=history, model=model, prompts=prompts)
    df, final_sql, attempts_log = run_query_with_retries(sql, schema, max_retries=max_retries, model=model, prompts=prompts)
    answer = formulate_answer(question, df, history=history, model=model, prompts=prompts)
    chart_code = generate_chart_code(question, df, model=model, prompts=prompts)
    fig = render_chart_with_retries(chart_code, question, df) if chart_code else None
    return {
        "sql": sql,
        "final_sql": final_sql,
        "attempts_log": attempts_log,
        "df": df,
        "answer": answer,
        "chart_code": chart_code,
        "fig": fig,
    }


# ── Garmin Sync Integration ─────────────────────────────────────────────────
def sync_garmin_activities():
    """Sync activities from Garmin Connect to local CSV."""
    from .garmin_client import sync_garmin_activities as _sync_garmin_activities
    return _sync_garmin_activities()


# ── GPX Utilities ────────────────────────────────────────────────────────────

def get_gpx_metadata_path() -> str:
    """Get the path to the GPX metadata parquet file."""
    return GPX_METADATA_FILE


def get_gpx_file_path(activity_id: int) -> str:
    """Get the path to the GPX file for an activity."""
    return f"{GPX_DIR}/{activity_id}.gpx"


def ensure_gpx_dir():
    """Ensure the GPX directory exists and migrate from old location if needed."""
    os.makedirs(GPX_DIR, exist_ok=True)
    
    # Migrate from old location (gpx_files/) to new location (data_files/gpx_files/)
    old_gpx_dir = "gpx_files"
    if os.path.exists(old_gpx_dir) and os.path.isdir(old_gpx_dir):
        # Check if there are any GPX files in the old directory
        old_gpx_files = [f for f in os.listdir(old_gpx_dir) if f.endswith('.gpx')]
        if old_gpx_files:
            logger.info(f"Found {len(old_gpx_files)} GPX files in old location {old_gpx_dir}, migrating to {GPX_DIR}")
            
            # Ensure new directory exists
            os.makedirs(GPX_DIR, exist_ok=True)
            
            # Move each GPX file
            for gpx_file in old_gpx_files:
                old_path = os.path.join(old_gpx_dir, gpx_file)
                new_path = os.path.join(GPX_DIR, gpx_file)
                
                if not os.path.exists(new_path):  # Don't overwrite existing files
                    shutil.move(old_path, new_path)
                    logger.info(f"Migrated {gpx_file} from {old_path} to {new_path}")
            
            # Update gpx_metadata.parquet if it exists and has old paths
            if os.path.exists(GPX_METADATA_FILE):
                try:
                    metadata_df = pd.read_parquet(GPX_METADATA_FILE)
                    if not metadata_df.empty and 'file_path' in metadata_df.columns:
                        # Update file paths from old to new location
                        old_prefix = old_gpx_dir + "/"
                        new_prefix = GPX_DIR + "/"
                        
                        metadata_df['file_path'] = metadata_df['file_path'].str.replace(
                            old_prefix, new_prefix, regex=False
                        )
                        
                        # Save updated metadata
                        metadata_df.to_parquet(GPX_METADATA_FILE, index=False)
                        logger.info(f"Updated {len(metadata_df)} GPX metadata entries with new paths")
                except Exception as e:
                    logger.error(f"Failed to update GPX metadata paths: {e}")
            
            # Remove old directory if it's now empty
            if not os.listdir(old_gpx_dir):
                os.rmdir(old_gpx_dir)
                logger.info(f"Removed empty old directory {old_gpx_dir}")


def load_gpx_metadata() -> pd.DataFrame:
    """Load GPX metadata from parquet file. Returns empty DataFrame if file doesn't exist."""
    ensure_gpx_dir()
    
    # Check if metadata exists in new location
    if os.path.exists(GPX_METADATA_FILE):
        return pd.read_parquet(GPX_METADATA_FILE)
    
    # Check if metadata exists in old location (root level)
    old_metadata_file = "gpx_metadata.parquet"
    if os.path.exists(old_metadata_file):
        logger.info(f"Found GPX metadata in old location {old_metadata_file}, migrating to {GPX_METADATA_FILE}")
        try:
            metadata_df = pd.read_parquet(old_metadata_file)
            # Update file paths if they reference old location
            old_gpx_dir = "gpx_files"
            old_prefix = old_gpx_dir + "/"
            new_prefix = GPX_DIR + "/"
            
            if not metadata_df.empty and 'file_path' in metadata_df.columns:
                metadata_df['file_path'] = metadata_df['file_path'].str.replace(
                    old_prefix, new_prefix, regex=False
                )
            
            # Save to new location
            metadata_df.to_parquet(GPX_METADATA_FILE, index=False)
            # Remove old file
            os.remove(old_metadata_file)
            logger.info(f"Migrated GPX metadata from {old_metadata_file} to {GPX_METADATA_FILE}")
            return metadata_df
        except Exception as e:
            logger.error(f"Failed to migrate GPX metadata: {e}")
    
    return pd.DataFrame(columns=["activity_id", "file_path", "min_lat", "max_lat", 
                                   "min_lon", "max_lon", "num_points", "file_size", 
                                   "downloaded_at"])


def save_gpx_metadata(metadata_df: pd.DataFrame) -> bool:
    """Save GPX metadata to parquet file."""
    ensure_gpx_dir()
    try:
        metadata_df.to_parquet(GPX_METADATA_FILE, index=False)
        return True
    except Exception as e:
        logger.error(f"Failed to save GPX metadata: {e}")
        return False


def has_gpx_data(activity_id: int) -> bool:
    """Check if GPX data exists for an activity."""
    metadata = load_gpx_metadata()
    if metadata.empty or activity_id not in metadata["activity_id"].values:
        return False
    
    # Check if the file actually exists at the stored path
    meta = metadata[metadata["activity_id"] == activity_id].iloc[0]
    file_path = str(meta["file_path"])
    
    # Fix path if it points to old location
    if "gpx_files/" in file_path and not file_path.startswith("data_files/"):
        old_path = file_path
        new_path = f"data_files/{old_path}"
        if os.path.exists(new_path):
            # Update the file_path in the metadata
            metadata.loc[metadata["activity_id"] == activity_id, "file_path"] = new_path
            save_gpx_metadata(metadata)
            return True
        else:
            return os.path.exists(old_path)
    else:
        return os.path.exists(file_path)


def get_gpx_metadata_for_activity(activity_id: int) -> Optional[pd.Series]:
    """Get GPX metadata for a specific activity. Returns None if not found."""
    metadata = load_gpx_metadata()
    if metadata.empty:
        return None
    result = metadata[metadata["activity_id"] == activity_id]
    if result.empty:
        return None
    
    # Fix file path if it points to old location
    meta = result.iloc[0]
    if "gpx_files/" in str(meta["file_path"]) and not str(meta["file_path"]).startswith("data_files/"):
        old_path = meta["file_path"]
        new_path = f"data_files/{old_path}"
        if os.path.exists(new_path):
            # Update the file_path in the metadata
            metadata.loc[metadata["activity_id"] == activity_id, "file_path"] = new_path
            save_gpx_metadata(metadata)
            meta["file_path"] = new_path
    
    return meta


def add_gpx_metadata(activity_id: int, file_path: str, min_lat: float, max_lat: float,
                     min_lon: float, max_lon: float, num_points: int, file_size: int) -> bool:
    """Add or update GPX metadata for an activity."""
    metadata = load_gpx_metadata()
    
    # Remove existing entry if it exists
    if not metadata.empty:
        metadata = metadata[metadata["activity_id"] != activity_id]
    
    # Add new entry
    new_entry = pd.DataFrame([{
        "activity_id": activity_id,
        "file_path": file_path,
        "min_lat": min_lat,
        "max_lat": max_lat,
        "min_lon": min_lon,
        "max_lon": max_lon,
        "num_points": num_points,
        "file_size": file_size,
        "downloaded_at": pd.Timestamp.now()
    }])
    
    metadata = pd.concat([metadata, new_entry], ignore_index=True)
    return save_gpx_metadata(metadata)
