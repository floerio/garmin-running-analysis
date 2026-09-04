"""Chat page — main AI query interface for Garmin Running Analysis."""
import matplotlib

matplotlib.use("Agg")  # must be set before importing core (which imports pyplot)

import pandas as pd
import streamlit as st

from src import core
from src import prompt_manager
from src import query_manager
from src import ui_utils


st.title(":material/analytics: Garmin Running Analysis")
st.caption("Ask questions about the running data in plain English.")

# ── Session state defaults ────────────────────────────────────────────────────
st.session_state.setdefault("history", [])
st.session_state.setdefault("generate_chart", False)
st.session_state.setdefault("chat_mode", False)
st.session_state.setdefault("show_suggestions", True)
st.session_state.setdefault("suggestions", [])
st.session_state.setdefault("_chat_input_prefill", None)
st.session_state.setdefault("prompt_history", ui_utils.load_prompt_history())
st.session_state.setdefault("queries", query_manager.load_all())
st.session_state.setdefault("selected_model", core.MODEL)


def get_prompts():
    return st.session_state.get("prompts", prompt_manager.load_all())


schema = st.session_state.get("schema", "")
schema_df = st.session_state.get("schema_df")

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("Settings")

    if core.MODEL_SELECTION_POSSIBLE:
        st.markdown(f"**Model:** `{st.session_state.selected_model}`")

    if st.session_state.chat_mode:
        st.markdown(":material/chat: **Chat Mode** `ON`")
    else:
        st.markdown(":material/chat: **Chat Mode** `OFF`")

    st.markdown("---")

    if st.button(":material/delete_sweep: Clear conversation"):
        st.session_state.history = []
        st.session_state.suggestions = []
        st.rerun()

    queries = st.session_state.queries
    with st.expander(":material/star: Pre-defined queries", expanded=False):
        for name in query_manager.QUERY_NAMES:
            query_text = queries.get(name, query_manager.get(name))
            if st.button(query_text, key=f"query_{name}", width="stretch"):
                st.session_state._chat_input_prefill = query_text
                st.rerun()

    prompt_history = st.session_state.prompt_history
    with st.expander(f":material/history: Prompt history ({len(prompt_history)})", expanded=False):
        if not prompt_history:
            st.caption("No prompts yet.")
        else:
            if st.button(":material/delete_sweep: Clear history", width="stretch"):
                ui_utils.save_prompt_history([])
                st.session_state.prompt_history = []
                st.rerun()
            with st.container(height=300):
                for i, p in enumerate(prompt_history):
                    if st.button(p, key=f"ph_{i}", width="stretch"):
                        st.session_state._chat_input_prefill = p
                        st.rerun()

    with st.expander(":material/table: Schema"):
        if schema_df is not None:
            # Check if schema_df has Table column (includes both data and splits)
            if "Table" in schema_df.columns:
                # Group by table and display each in its own collapsible expander
                for table_name in schema_df["Table"].unique():
                    with st.expander(f"📊 {table_name.capitalize()} Table ({len(schema_df[schema_df['Table'] == table_name])} columns)"):
                        table_schema = schema_df[schema_df["Table"] == table_name][["Column", "Type"]]
                        st.dataframe(
                            table_schema,
                            hide_index=True,
                            column_config={
                                "Column": st.column_config.TextColumn("Column", width="medium"),
                                "Type": st.column_config.TextColumn("Type", width="small"),
                            },
                        )
            else:
                # Old format - just display as before
                st.dataframe(
                    schema_df,
                    hide_index=True,
                    column_config={
                        "Column": st.column_config.TextColumn("Column", width="medium"),
                        "Type": st.column_config.TextColumn("Type", width="small"),
                    },
                )


# ── Per-history-item chart button ─────────────────────────────────────────────
def _render_chart_button(idx: int):
    item = st.session_state.history[idx]
    if item["fig"] is not None:
        st.pyplot(item["fig"])
    elif item.get("chart_on_demand"):
        col_btn, col_hint = st.columns([2, 5])
        with col_btn:
            clicked = st.button(":material/bar_chart: Generate chart", key=f"chart_btn_{idx}", width="stretch")
        with col_hint:
            st.caption("Auto-selects chart type · bar charts include a trend line for time series")
        if clicked:
            with st.spinner("Generating chart..."):
                chart_code = core.generate_chart_code(
                    item["question"], item["df"],
                    model=st.session_state.selected_model,
                    prompts=get_prompts(),
                )
                if chart_code:
                    fig = core.render_chart_with_retries(chart_code, item["question"], item["df"])
                    st.session_state.history[idx]["fig"] = fig
                    st.session_state.history[idx]["chart_on_demand"] = False
                    if fig is not None:
                        st.pyplot(fig)
                    else:
                        st.warning("Chart generation failed (see app.log)")
                else:
                    st.info("The data doesn't lend itself to a chart.")
                    st.session_state.history[idx]["chart_on_demand"] = False


# ── Render conversation history ───────────────────────────────────────────────
is_last_idx = len(st.session_state.history) - 1
for i, item in enumerate(st.session_state.history):
    with st.chat_message("user"):
        st.write(item["question"])
    with st.chat_message("assistant"):
        st.write(item["answer"])
        if not item.get("is_followup"):
            if not item["df"].empty:
                st.dataframe(item["df"], width="stretch")
            _render_chart_button(i)
            with st.expander(":material/code: SQL", expanded=False):
                st.code(item["final_sql"], language="sql")
            try:
                filename, content_pdf = ui_utils.build_pdf_export(item)
                st.download_button(
                    label=":material/picture_as_pdf: Export as PDF",
                    data=content_pdf,
                    file_name=filename,
                    mime="application/pdf",
                    key=f"dl_{i}",
                )
            except Exception as _pdf_err:
                import logging as _logging
                _logging.getLogger(__name__).error(
                    "PDF export failed for history item %d (question: %r): %s",
                    i, item.get("question", "")[:80], _pdf_err,
                )

    # Follow-up suggestion pills below the last answer
    if i == is_last_idx and st.session_state.suggestions:
        st.markdown("**:material/lightbulb: Suggested follow-up questions:**")
        for j, suggestion in enumerate(st.session_state.suggestions):
            if st.button(suggestion, key=f"suggestion_{i}_{j}"):
                st.session_state._chat_input_prefill = suggestion
                st.session_state.suggestions = []
                st.rerun()


# ── New question ──────────────────────────────────────────────────────────────
_prefill = st.session_state.pop("_chat_input_prefill", None)
if _prefill:
    st.session_state["chat_input_widget"] = _prefill

question = st.chat_input("Ask a question about your running data...", key="chat_input_widget")

if question:
    st.session_state.suggestions = []

    with st.chat_message("user"):
        st.write(question)

    # ── Chat Mode intent classification ──────────────────────────────────────
    intent = "NEW_QUERY"
    if st.session_state.chat_mode and st.session_state.history:
        last_item = st.session_state.history[-1]
        last_question = last_item.get("question", "")
        last_result_preview = (
            last_item["df"].head(5).to_string(index=False)
            if not last_item.get("is_followup") and not last_item["df"].empty
            else last_item.get("answer", "")[:300]
        )
        with st.spinner("Classifying intent..."):
            intent = core.classify_intent(
                question,
                last_question=last_question,
                last_result_preview=last_result_preview,
                history=st.session_state.history,
                model=st.session_state.selected_model,
                prompts=get_prompts(),
            )

    # ── FOLLOWUP: conversational answer, no SQL ───────────────────────────────
    if intent == "FOLLOWUP":
        last_item = st.session_state.history[-1]
        last_question = last_item.get("question", "")
        last_result = (
            last_item["df"].to_string(index=False)
            if not last_item.get("is_followup") and not last_item["df"].empty
            else last_item.get("answer", "")
        )
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                answer = core.formulate_followup_answer(
                    question,
                    last_question=last_question,
                    last_result=last_result,
                    history=st.session_state.history,
                    model=st.session_state.selected_model,
                    prompts=get_prompts(),
                )
            st.write(answer)
        ui_utils.add_to_prompt_history(question)
        st.session_state.history.append({
            "question": question,
            "answer": answer,
            "is_followup": True,
            "df": pd.DataFrame(),
            "fig": None,
            "final_sql": "",
            "chart_on_demand": False,
        })
        st.rerun()

    # ── UNCLEAR: general conversational answer ────────────────────────────────
    elif intent == "UNCLEAR":
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                answer = core.formulate_general_answer(
                    question,
                    history=st.session_state.history,
                    model=st.session_state.selected_model,
                    prompts=get_prompts(),
                )
            st.write(answer)
        ui_utils.add_to_prompt_history(question)
        st.session_state.history.append({
            "question": question,
            "answer": answer,
            "is_followup": True,
            "df": pd.DataFrame(),
            "fig": None,
            "final_sql": "",
            "chart_on_demand": False,
        })
        st.rerun()

    # ── NEW_QUERY: full SQL pipeline ──────────────────────────────────────────
    else:
        with st.chat_message("assistant"):
            with st.spinner("Generating SQL..."):
                sql = core.generate_sql(
                    question, schema,
                    history=st.session_state.history,
                    model=st.session_state.selected_model,
                    prompts=get_prompts(),
                )

            with st.spinner("Querying data..."):
                try:
                    df, final_sql, attempts_log = core.run_query_with_retries(
                        sql, schema,
                        model=st.session_state.selected_model,
                        prompts=get_prompts(),
                    )
                    for line in attempts_log:
                        st.warning(line)
                except Exception as e:
                    st.error(f"Failed after retries: {e}")
                    st.stop()

            with st.spinner("Formulating answer..."):
                answer = core.formulate_answer(
                    question, df,
                    history=st.session_state.history,
                    model=st.session_state.selected_model,
                    prompts=get_prompts(),
                )
            st.write(answer)

            if not df.empty:
                st.dataframe(df, width="stretch")

            fig = None
            chart_on_demand = False
            if st.session_state.generate_chart:
                with st.spinner("Checking if a chart makes sense..."):
                    chart_code = core.generate_chart_code(
                        question, df,
                        model=st.session_state.selected_model,
                        prompts=get_prompts(),
                    )
                    if chart_code:
                        fig = core.render_chart_with_retries(chart_code, question, df)
                        if fig is not None:
                            st.pyplot(fig)
                        else:
                            st.warning("Chart generation failed (see app.log)")
            else:
                chart_on_demand = True
                new_idx = len(st.session_state.history)
                col_btn, col_hint = st.columns([2, 5])
                with col_btn:
                    clicked = st.button(":material/bar_chart: Generate chart", key=f"chart_btn_{new_idx}", width="stretch")
                with col_hint:
                    st.caption("Auto-selects chart type · bar charts include a trend line for time series")
                if clicked:
                    with st.spinner("Generating chart..."):
                        chart_code = core.generate_chart_code(
                            question, df,
                            model=st.session_state.selected_model,
                            prompts=get_prompts(),
                        )
                        if chart_code:
                            fig = core.render_chart_with_retries(chart_code, question, df)
                            chart_on_demand = False
                            if fig is not None:
                                st.pyplot(fig)
                            else:
                                st.warning("Chart generation failed (see app.log)")
                        else:
                            st.info("The data doesn't lend itself to a chart.")
                            chart_on_demand = False

            with st.expander(":material/code: SQL", expanded=False):
                st.code(final_sql, language="sql")

        ui_utils.add_to_prompt_history(question)
        st.session_state.history.append({
            "question": question,
            "final_sql": final_sql,
            "answer": answer,
            "df": df,
            "fig": fig,
            "chart_on_demand": chart_on_demand,
        })

        if st.session_state.show_suggestions:
            st.session_state.suggestions = core.generate_followup_suggestions(
                question, df,
                model=st.session_state.selected_model,
                prompts=get_prompts(),
            )

        st.rerun()
