"""Configuration page for Garmin Running Analysis."""
import os
import logging
import streamlit as st
from datetime import datetime
import pandas as pd

from src import core
from src import prompt_manager
from src import query_manager
from src import data_dictionary_manager
from src import business_glossary_manager
from src.searchable_text import searchable_text
from src.garmin_client import GarminPythonClient, ActivitySync

logger = logging.getLogger(__name__)


# ── Load prompts, queries, and data dictionary at startup ──────────────────
if "prompts" not in st.session_state:
    _prompts = prompt_manager.load_all()
    _prompts["data_dictionary"] = data_dictionary_manager.load()
    _prompts["business_glossary"] = business_glossary_manager.load()
    st.session_state["prompts"] = _prompts
if "queries" not in st.session_state:
    st.session_state["queries"] = query_manager.load_all()


def get_prompts():
    """Helper to get current prompts."""
    return st.session_state.get("prompts", prompt_manager.load_all())


def get_queries():
    """Helper to get current queries."""
    return st.session_state.get("queries", query_manager.load_all())




st.title(":material/settings: Configuration")
st.markdown("Configure the AI model and edit prompts used by the assistant.")

# ── Model selector ───────────────────────────────────────────────────────────
@st.cache_data(show_spinner=False)
def fetch_models():
    return core.get_available_models()

if "selected_model" not in st.session_state:
    st.session_state.selected_model = core.MODEL

if core.MODEL_SELECTION_POSSIBLE:
    st.subheader("Model")
    available_models = fetch_models()
    default_idx = available_models.index(st.session_state.selected_model) if st.session_state.selected_model in available_models else 0
    st.session_state.selected_model = st.selectbox(
        "Select the LLM to use for SQL generation and answering.",
        options=available_models,
        index=default_idx,
        label_visibility="collapsed",
    )

    st.markdown("---")

# ── Chart generation ────────────────────────────────────────────────────
st.subheader("Chart Generation")
st.caption(
    "When enabled, a chart is automatically generated after each answer. "
    "When disabled, a ':material/bar_chart: Generate chart' button appears on the chat page so you can trigger it on demand."
)
st.session_state.setdefault("generate_chart", False)
st.session_state.generate_chart = st.toggle(
    "Auto-generate charts",
    value=st.session_state.generate_chart,
)

st.markdown("---")

# ── Follow-up Suggestions ────────────────────────────────────────
st.subheader("Follow-up Suggestions")
st.caption(
    "When enabled, the AI generates 5 clickable follow-up questions after each answer. "
    "Click any suggestion to pre-fill the chat input."
)
st.session_state.setdefault("show_suggestions", True)
st.session_state.show_suggestions = st.toggle(
    "Enable follow-up suggestions",
    value=st.session_state.show_suggestions,
)

st.markdown("---")

# ── Chat Mode ───────────────────────────────────────────────────
st.subheader("Chat Mode")
st.caption(
    "When enabled, the AI classifies each question as a new data query or a follow-up. "
    'Follow-up questions (e.g. "why is that?", "explain this") are answered conversationally '
    "without running a new SQL query."
)
st.session_state.setdefault("chat_mode", False)
st.session_state.chat_mode = st.toggle(
    "Enable Chat Mode",
    value=st.session_state.chat_mode,
)
if st.session_state.chat_mode:
    st.success(":material/chat: Chat Mode is **ON** — follow-up questions skip the SQL pipeline")
else:
    st.info(":material/chat: Chat Mode is **OFF** — every question runs a full SQL query")

st.markdown("---")

# ── Garmin Connect Sync ──────────────────────────────────────────────────
st.subheader(":material/cloud_sync: Garmin Connect Sync")
st.markdown("""
Automatically sync your latest activities from Garmin Connect.
This eliminates the need for manual CSV exports from the Garmin website.
""")

# Show current activity counts by type
if st.button(":material/analytics: Show current Garmin activities", width="stretch"):
    with st.spinner("Fetching activity counts from Garmin Connect..."):
        try:
            garmin_client = GarminPythonClient()
            activity_counts = garmin_client.get_activity_counts_by_type(5000)  # Increased limit
            
            if activity_counts:
                total_activities = sum(activity_counts.values())
                st.success(f"📊 **Total activities on Garmin: {total_activities}**")
                
                # Display counts by type in a nice format
                if activity_counts:
                    st.markdown("**Activities by type:**")
                    
                    # Create a dataframe for display
                    import pandas as pd
                    df_counts = pd.DataFrame(
                        list(activity_counts.items()), 
                        columns=["Activity Type", "Count"]
                    )
                    df_counts = df_counts.sort_values("Count", ascending=False)
                    
                    # Display as a table
                    st.dataframe(df_counts, hide_index=True, use_container_width=True)
                    
                    # Also show as badges
                    st.markdown("**Quick overview:**")
                    cols = st.columns(3)
                    for i, (activity_type, count) in enumerate(activity_counts.items()):
                        with cols[i % 3]:
                            st.metric(activity_type, count)
            else:
                st.warning("Could not fetch activity counts from Garmin Connect")
                
        except Exception as e:
            st.error(f"❌ Error fetching activity counts: {e}")
            logger.error(f"Garmin activity counts error: {e}")
            
            # Show debugging info
            with st.expander("Debugging Information"):
                st.text(f"Error details: {str(e)}")
                st.text("This might be due to:")
                st.text("- Missing GARMIN_EMAIL or GARMIN_PASSWORD in .env")
                st.text("- Authentication issues with Garmin Connect")
                st.text("- API rate limiting")
                st.text("Check the logs for more details")

st.markdown("---")

# Check for missing activities
if st.button(":material/search: Check for new activities", width="stretch"):
    with st.spinner("Checking Garmin Connect for new activities..."):
        try:
            # Initialize Garmin client
            garmin_client = GarminPythonClient()
            activity_sync = ActivitySync(garmin_client)
            
            # Load existing activities
            existing_df = activity_sync._load_existing_activities()
            
            # Fetch ALL activities from Garmin (not just 100)
            garmin_activities = garmin_client.get_activities(limit=10000)
            
            if garmin_activities:
                # Find new activities
                new_activities = activity_sync._find_new_activities(garmin_activities, existing_df)
                
                if new_activities:
                    st.success(f"🎉 Found {len(new_activities)} new activities ready to import!")
                    st.markdown(f"**{len(garmin_activities)}** total activities on Garmin, **{len(existing_df)}** already in your data")
                    
                    # Show preview of new activities
                    with st.expander(f"Preview new activities ({len(new_activities)} total)"):
                        preview_activities = new_activities[:5]  # Show first 5
                        for i, activity in enumerate(preview_activities, 1):
                            activity_name = activity.get('activityName', 'Unknown')
                            activity_date = activity.get('startTimeLocal', 'No date')
                            distance = activity.get('distance', 0)
                            st.markdown(f"{i}. **{activity_name}** - {activity_date} - {distance:.1f} km")
                        if len(new_activities) > 5:
                            st.markdown(f"... and {len(new_activities) - 5} more")
                else:
                    st.info("✅ No new activities found. Your data is up to date!")
            else:
                st.warning("Could not fetch activities from Garmin Connect")
                
        except Exception as e:
            st.error(f"❌ Error checking for new activities: {e}")
            logger.error(f"Garmin sync check error: {e}")

# Sync Activities from Garmin
st.markdown("""
Sync your running data from Garmin Connect. This includes both activity summaries and detailed split data (1km intervals).
""")

col_sync, col_rebuild = st.columns(2)

with col_sync:
    if st.button(":material/cloud_download: Sync New Activities", width="stretch"):
        # Create a status text area (no progress bar, just text updates)
        status_text = st.empty()
        
        def update_progress(message):
            """Update status text with message."""
            status_text.text(message)
        
        try:
            with st.spinner("Syncing new activities from Garmin Connect..."):
                # Import the split sync function
                from src.garmin_client import sync_garmin_activities_with_splits
                
                # Perform the sync - this will only add new activities and their splits
                success = sync_garmin_activities_with_splits(progress_callback=update_progress, rebuild=False)
                
                if success:
                    progress_bar.progress(100)
                    status_text.text("✅ Sync completed!")
                    st.success("🎉 New activities and splits synced successfully!")
                    
                    # Show sync info
                    if os.path.exists("data_files/data.csv"):
                        activities_df = pd.read_csv("data_files/data.csv")
                        st.info(f"📊 Total activities: {len(activities_df)}")
                    if os.path.exists("data_files/splits.csv"):
                        splits_df = pd.read_csv("data_files/splits.csv")
                        st.info(f"📊 Total splits: {len(splits_df)}")
                    
                    # Rerun to refresh the page with new data
                    st.rerun()
                else:
                    st.error("❌ Failed to sync activities. Check logs for details.")
                    
        except Exception as e:
            st.error(f"❌ Error syncing activities: {e}")
            logger.error(f"Garmin sync error: {e}")
            
            # Show debugging info
            with st.expander("Debugging Information"):
                st.text(f"Error details: {str(e)}")
                st.text("Check the logs for more details")
        finally:
            # Clean up status text
            status_text.empty()

with col_rebuild:
    if st.button(":material/refresh: Rebuild Database", width="stretch"):
        # Create a status text area (no progress bar, just text updates)
        status_text = st.empty()
        
        def update_progress(message):
            """Update status text with message."""
            status_text.text(message)
        
        try:
            with st.spinner("Rebuilding database from Garmin Connect..."):
                # Import the split sync function
                from src.garmin_client import sync_garmin_activities_with_splits
                
                # Delete existing data files
                for file_path in ["data.csv", "splits.csv", "data.parquet", "splits.parquet"]:
                    if os.path.exists(file_path):
                        os.remove(file_path)
                        logger.info(f"Deleted {file_path}")
                
                st.info("🗑️ Deleted existing data files")
                
                # Perform the sync - this will create fresh files
                success = sync_garmin_activities_with_splits(progress_callback=update_progress, rebuild=True)
                
                if success:
                    progress_bar.progress(100)
                    status_text.text("✅ Rebuild completed!")
                    st.success("🎉 Database rebuilt successfully!")
                    
                    # Show rebuild info
                    if os.path.exists("data_files/data.csv"):
                        activities_df = pd.read_csv("data_files/data.csv")
                        st.info(f"📊 Total activities: {len(activities_df)}")
                    if os.path.exists("data_files/splits.csv"):
                        splits_df = pd.read_csv("data_files/splits.csv")
                        st.info(f"📊 Total splits: {len(splits_df)}")
                    
                    # Rerun to refresh the page with new data
                    st.rerun()
                else:
                    st.error("❌ Failed to rebuild database. Check logs for details.")
                    
        except Exception as e:
            st.error(f"❌ Error rebuilding database: {e}")
            logger.error(f"Garmin rebuild error: {e}")
            
            # Show debugging info
            with st.expander("Debugging Information"):
                st.text(f"Error details: {str(e)}")
                st.text("Check the logs for more details")
        finally:
            # Clean up status text
            status_text.empty()

st.markdown("---")

# ── Data Management ───────────────────────────────────────────────────────
st.subheader("Data Upload")

col_upload, col_download = st.columns(2)

with col_upload:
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

                # Save to temp file
                temp_path = "temp_upload.csv"
                core.save_uploaded_file_bytes(csv_bytes, temp_path)
                
                # Merge data
                rows_added, message = core.merge_data(temp_path)
                
                # Clean up temp file
                if os.path.exists(temp_path):
                    os.remove(temp_path)

                # Store message in session state so it survives the rerun
                st.session_state["upload_message"] = (rows_added, message)

                if rows_added > 0:
                    # Rerun to reload fresh schema/data only when data actually changed
                    st.rerun()
                else:
                    st.info(message)

            except Exception as e:
                st.error(f"❌ Error processing upload: {e}")

    # Show upload result message after rerun (when rows were added)
    if "upload_message" in st.session_state:
        rows_added, message = st.session_state.pop("upload_message")
        if rows_added > 0:
            st.success(message)

with col_download:
    if st.button(":material/download: Download current data", width="stretch"):
        with open(core.CSV_FILE, "rb") as f:
            st.download_button(
                label="Download data.csv",
                data=f,
                file_name="running_data.csv",
                mime="text/csv",
            )

st.markdown("---")

# ── Prompt editor ────────────────────────────────────────────────────────────
st.subheader("Prompts")
st.caption(
    "Edit the prompts used by the AI. Changes take effect immediately and are saved to "
    "`prompts/user/`. The original files in `prompts/` are never modified. "
    "Revert restores the original at any time."
)

prompts = get_prompts()

for name in prompt_manager.PROMPT_NAMES:
    meta = prompt_manager.PROMPT_META[name]
    modified = prompt_manager.is_modified(name)

    badge = ":material/edit: **Modified**" if modified else ":material/check_circle: Original"
    with st.expander(f"**{meta['title']}** — {badge}", expanded=False):
        st.caption(meta["description"])

        if meta["placeholders"]:
            st.markdown("**Available placeholders:**")
            rows_html = "".join(
                f"""
                <tr style='background:{'#f9f9f9' if i % 2 == 0 else 'transparent'}'>
                  <td style='padding:5px 10px;font-family:monospace;font-size:0.85em;
                             white-space:nowrap;vertical-align:top;width:200px'>{ph}</td>
                  <td style='padding:5px 10px;font-size:0.85em;vertical-align:top'>{desc}</td>
                </tr>"""
                for i, (ph, desc) in enumerate(meta["placeholders"])
            )
            st.markdown(
                f"""<table style='border-collapse:collapse;width:100%;margin-bottom:8px'>
                <thead><tr style='border-bottom:2px solid #ddd'>
                  <th style='text-align:left;padding:5px 10px;font-size:0.85em;width:200px'>Placeholder</th>
                  <th style='text-align:left;padding:5px 10px;font-size:0.85em'>Description</th>
                </tr></thead>
                <tbody>{rows_html}</tbody></table>""",
                unsafe_allow_html=True,
            )
        else:
            st.caption("ℹ️ This is a shared block injected into other prompts. It has no placeholders of its own.")

        current_text = prompts.get(name, prompt_manager.get(name))
        edited_text = st.text_area(
            "Prompt text",
            value=current_text,
            height=300,
            key=f"prompt_editor_{name}",
            label_visibility="collapsed",
        )

        col_save, col_revert, _ = st.columns([1, 1, 4])

        with col_save:
            if st.button(":material/save: Save", key=f"save_{name}", width="stretch"):
                prompt_manager.save_user(name, edited_text)
                st.session_state["prompts"] = prompt_manager.load_all()
                st.success("Saved.")
                st.rerun()

        with col_revert:
            if modified:
                if st.button(
                    ":material/restart_alt: Revert to original",
                    key=f"revert_{name}",
                    width="stretch",
                ):
                    prompt_manager.revert(name)
                    st.session_state["prompts"] = prompt_manager.load_all()
                    st.success("Reverted to original.")
                    st.rerun()

st.markdown("---")

# ── Query editor ─────────────────────────────────────────────────────────────
st.subheader("Pre-defined Queries")
st.caption(
    "Edit the pre-defined queries. Changes take effect immediately and are saved to "
    "`queries/user/`. The original files in `queries/default_queries/` are never modified. "
    "Revert restores the original at any time."
)

queries = get_queries()

for name in query_manager.QUERY_NAMES:
    meta = query_manager.QUERY_META[name]
    modified = query_manager.is_modified(name)

    badge = ":material/edit: **Modified**" if modified else ":material/check_circle: Original"
    with st.expander(f"**{meta['title']}** — {badge}", expanded=False):
        st.caption(meta["description"])

        current_text = queries.get(name, query_manager.get(name))
        edited_text = st.text_area(
            "Query text",
            value=current_text,
            height=100,
            key=f"query_editor_{name}",
            label_visibility="collapsed",
        )

        col_save, col_revert, _ = st.columns([1, 1, 4])

        with col_save:
            if st.button(":material/save: Save", key=f"save_query_{name}", width="stretch"):
                query_manager.save_user(name, edited_text)
                st.session_state["queries"] = query_manager.load_all()
                st.success("Saved.")
                st.rerun()

        with col_revert:
            if modified:
                if st.button(
                    ":material/restart_alt: Revert to original",
                    key=f"revert_query_{name}",
                    width="stretch",
                ):
                    query_manager.revert(name)
                    st.session_state["queries"] = query_manager.load_all()
                    st.success("Reverted to original.")
                    st.rerun()

st.markdown("---")

# ── Data Dictionary editor ───────────────────────────────────────────────────
dd_modified = data_dictionary_manager.is_modified()
dd_badge = ":material/edit: **Modified**" if dd_modified else ":material/check_circle: Original"

st.subheader("Data Dictionary")
st.caption(
    "Describes each column in plain English. Injected into all LLM prompts as `{data_dictionary}` "
    "so the AI understands ambiguous column names, units, and quirks. "
    "Changes take effect immediately. The original `data_dictionary/default.md` is never modified."
)

dd_modified = data_dictionary_manager.is_modified()
dd_badge = ":material/edit: **Modified**" if dd_modified else ":material/check_circle: Original"

with st.expander(f"**Data dictionary** — {dd_badge}", expanded=False):
    current_dd = st.session_state.get("prompts", {}).get("data_dictionary", data_dictionary_manager.load())

    tab_view, tab_edit = st.tabs([":material/search: View & Search", ":material/edit: Edit"])

    with tab_view:
        searchable_text(current_dd, height=460, key="dd_viewer")

    with tab_edit:
        edited_dd = st.text_area(
            "Data dictionary text",
            value=current_dd,
            height=460,
            key="dd_editor",
            label_visibility="collapsed",
        )

        col_save, col_revert, _ = st.columns([1, 1, 4])

        with col_save:
            if st.button(":material/save: Save", key="save_data_dict", width="stretch"):
                data_dictionary_manager.save_user(edited_dd)
                prompts = get_prompts()
                prompts["data_dictionary"] = data_dictionary_manager.load()
                st.session_state["prompts"] = prompts
                st.success("Saved.")
                st.rerun()

        with col_revert:
            if dd_modified:
                if st.button(":material/restart_alt: Revert to original", key="revert_data_dict", width="stretch"):
                    data_dictionary_manager.revert()
                    prompts = get_prompts()
                    prompts["data_dictionary"] = data_dictionary_manager.load()
                    st.session_state["prompts"] = prompts
                    st.success("Reverted to original.")
                    st.rerun()
st.markdown("---")

# ── Business Glossary editor ─────────────────────────────────────────────────
bg_modified = business_glossary_manager.is_modified()
bg_badge = ":material/edit: **Modified**" if bg_modified else ":material/check_circle: Original"

st.subheader("Business Glossary")
st.caption(
    "Defines running-specific terms, Garmin metric names, and common phrasings. "
    "Injected into SQL generation and answer formulation prompts as `{business_glossary}` "
    "so the AI correctly maps informal questions to the right columns. "
    "Changes take effect immediately. The original `business_glossary/default.md` is never modified."
)

bg_modified = business_glossary_manager.is_modified()
bg_badge = ":material/edit: **Modified**" if bg_modified else ":material/check_circle: Original"

with st.expander(f"**Business glossary** — {bg_badge}", expanded=False):
    current_bg = st.session_state.get("prompts", {}).get("business_glossary", business_glossary_manager.load())

    tab_view, tab_edit = st.tabs([":material/search: View & Search", ":material/edit: Edit"])

    with tab_view:
        searchable_text(current_bg, height=460, key="bg_viewer")

    with tab_edit:
        edited_bg = st.text_area(
            "Business glossary text",
            value=current_bg,
            height=460,
            key="bg_editor",
            label_visibility="collapsed",
        )

        col_save, col_revert, _ = st.columns([1, 1, 4])

        with col_save:
            if st.button(":material/save: Save", key="save_business_glossary", width="stretch"):
                business_glossary_manager.save_user(edited_bg)
                prompts = get_prompts()
                prompts["business_glossary"] = business_glossary_manager.load()
                st.session_state["prompts"] = prompts
                st.success("Saved.")
                st.rerun()

        with col_revert:
            if bg_modified:
                if st.button(":material/restart_alt: Revert to original", key="revert_business_glossary", width="stretch"):
                    business_glossary_manager.revert()
                    prompts = get_prompts()
                    prompts["business_glossary"] = business_glossary_manager.load()
                    st.session_state["prompts"] = prompts
                    st.success("Reverted to original.")
                    st.rerun()
