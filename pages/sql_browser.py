"""SQL Browser page for Garmin Running Analysis.

Run SQL directly against data.parquet and splits.parquet. Tables are registered as `data` and `splits`.
"""
import streamlit as st
import os

from src import core

st.title(":material/manage_search: SQL Browser")
st.caption("Run SQL directly against `data.parquet` and `splits.parquet`. Tables are registered as `data` and `splits`.")

# ── Sidebar: schema + sample queries ─────────────────────────────────────────
with st.sidebar:
    st.markdown("### :material/table: Schema")
    schema_df = st.session_state.get("schema_df")
    if schema_df is not None:
        # Check if schema_df has Table column (new format with splits)
        if "Table" in schema_df.columns:
            # Group by table and display each in its own collapsible expander
            for table_name in schema_df["Table"].unique():
                with st.expander(f"📊 {table_name.capitalize()} Table ({len(schema_df[schema_df['Table'] == table_name])} columns)"):
                    table_schema = schema_df[schema_df["Table"] == table_name][["Column", "Type"]]
                    st.dataframe(
                        table_schema,
                        hide_index=True,
                        width='stretch',
                        column_config={
                            "Column": st.column_config.TextColumn("Column", width="medium"),
                            "Type":   st.column_config.TextColumn("Type",   width="small"),
                        },
                    )
        else:
            # Old format - just display as before
            st.dataframe(
                schema_df,
                hide_index=True,
                width='stretch',
                column_config={
                    "Column": st.column_config.TextColumn("Column", width="medium"),
                    "Type":   st.column_config.TextColumn("Type",   width="small"),
                },
            )
    else:
        st.caption("Schema not loaded — open the main page first.")

    st.markdown("---")
    st.markdown("### :material/lightbulb: Sample queries")

    SAMPLES = [
        "SELECT * FROM data LIMIT 100",
        "DESCRIBE data",
        "DESCRIBE splits",
        "SELECT COUNT(*) AS total_rows FROM data",
        "SELECT COUNT(*) AS total_splits FROM splits",
        "SELECT \"Activity Type\", COUNT(*) AS cnt FROM data GROUP BY 1 ORDER BY cnt DESC",
        "SELECT strftime(Date, '%Y-%m') AS month, COUNT(*) AS runs FROM data GROUP BY 1 ORDER BY 1",
        "SELECT Title, Date, Distance, \"Avg HR\", \"Avg Pace\" FROM data ORDER BY Date DESC LIMIT 20",
        "SELECT d.Title, s.split_number, s.split_distance_m/1000 AS km, s.split_time_s FROM data d JOIN splits s ON d.activity_id = s.activity_id LIMIT 100",
    ]

    for sample in SAMPLES:
        if st.button(sample, width="stretch", key=f"sample_{hash(sample)}"):
            st.session_state["sql_browser_query"] = sample
            st.rerun()

# ── Session state default ─────────────────────────────────────────────────────
st.session_state.setdefault("sql_browser_query", "SELECT * FROM data LIMIT 100")

# ── SQL editor ────────────────────────────────────────────────────────────────
sql = st.text_area(
    "SQL query",
    value=st.session_state["sql_browser_query"],
    height=150,
    placeholder="SELECT * FROM data LIMIT 100",
    label_visibility="collapsed",
)

col_run, col_clear, _ = st.columns([1, 1, 5])
with col_run:
    run = st.button(":material/play_arrow: Run", type="primary", width="stretch")
with col_clear:
    if st.button(":material/close: Clear", width="stretch"):
        st.session_state["sql_browser_query"] = ""
        st.rerun()

# ── Execute & display ─────────────────────────────────────────────────────────
if run and sql.strip():
    st.session_state["sql_browser_query"] = sql
    try:
        with st.spinner("Running query..."):
            df = core.run_query(sql.strip())

        row_count = len(df)
        col_count = len(df.columns)
        st.success(
            f"{row_count:,} row{'s' if row_count != 1 else ''} "
            f"× {col_count} column{'s' if col_count != 1 else ''}"
        )

        st.dataframe(df, width='stretch', hide_index=True)

        csv_bytes = df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label=":material/download: Download as CSV",
            data=csv_bytes,
            file_name="query_result.csv",
            mime="text/csv",
        )

    except Exception as e:
        st.error(f"**Query error:** {e}")
