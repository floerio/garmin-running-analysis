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

# Import new activities
if st.button(":material/cloud_download: Import new activities", width="stretch"):
    # Create a progress bar
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    def update_progress(current, total, message):
        """Update progress bar and status text."""
        progress_percent = int((current / total) * 100)
        progress_bar.progress(progress_percent / 100)
        status_text.text(f"{message} ({current}/{total})")
    
    try:
        with st.spinner("Syncing activities from Garmin Connect..."):
            # Perform the sync with progress updates
            success = core.sync_garmin_activities(progress_callback=update_progress)
            
            if success:
                progress_bar.progress(100)
                status_text.text("✅ Sync completed!")
                st.success("🎉 Activities synced successfully!")
                st.markdown("Your data has been updated with the latest activities from Garmin Connect")
                
                # Rerun to refresh the page with new data
                st.rerun()
            else:
                st.error("❌ Failed to sync activities. Check logs for details.")
            
    except Exception as e:
        st.error(f"❌ Error importing activities: {e}")
        logger.error(f"Garmin sync import error: {e}")
    finally:
        # Clean up progress bar
        progress_bar.empty()
        status_text.empty()

st.markdown("---")

# Sync activities WITH splits (detailed data)
st.subheader(":material/analytics: Sync Activities with Splits")
st.markdown("""
Fetch all activities from Garmin Connect including detailed split data (1km intervals).
This provides more granular analysis capabilities but creates a separate splits table.
""")

if st.button(":material/track_changes: Sync activities WITH splits", width="stretch"):
    # Create a progress bar for split sync
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    def update_progress(current, total, message):
        """Update progress bar and status text."""
        progress_percent = int((current / total) * 100)
        progress_bar.progress(progress_percent / 100)
        status_text.text(f"{message} ({current}/{total})")
    
    try:
        with st.spinner("Syncing activities with splits from Garmin Connect..."):
            # Import the split sync function
            from src.garmin_client import sync_garmin_activities_with_splits
            
            # Perform the sync with splits
            success = sync_garmin_activities_with_splits(progress_callback=update_progress)
            
            if success:
                progress_bar.progress(100)
                status_text.text("✅ Split sync completed!")
                st.success("🎉 Activities and splits synced successfully!")
                st.markdown("Your data now includes detailed split information for each activity")
                
                # Show split info
                if os.path.exists("splits.csv"):
                    splits_df = pd.read_csv("splits.csv")
                    st.info(f"📊 Synced {len(splits_df)} total splits across all activities")
                
                # Rerun to refresh the page with new data
                st.rerun()
            else:
                st.error("❌ Failed to sync activities with splits. Check logs for details.")
                
    except Exception as e:
        st.error(f"❌ Error syncing activities with splits: {e}")
        logger.error(f"Garmin split sync error: {e}")
        
        # Show debugging info
        with st.expander("Debugging Information"):
            st.text(f"Error details: {str(e)}")
            st.text("Check the logs for more details")
    finally:
        # Clean up progress bar
        progress_bar.empty()
        status_text.empty()

st.markdown("---")

# Reload ALL data from Garmin (complete refresh)
st.subheader(":material/refresh: Reload All Data from Garmin")
st.markdown("""
Completely replace your current data with a fresh download from Garmin Connect.
This will backup your current data and then fetch ALL activities from Garmin.
Use this if you suspect data corruption or formatting issues.
""")

if st.button(":material/download: Reload ALL activities from Garmin", width="stretch"):
    # Create a progress bar for the full reload
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    try:
        with st.spinner("Reloading ALL activities from Garmin Connect..."):
            # Initialize Garmin client
            garmin_client = GarminPythonClient()
            activity_sync = ActivitySync(garmin_client)
            
            # Update progress: Backup
            progress_bar.progress(10)
            status_text.text("📦 Creating backup of current data...")
            
            # Create backup of current data
            if os.path.exists(core.CSV_FILE):
                backup_dir = "backups"
                os.makedirs(backup_dir, exist_ok=True)
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                backup_file = f"{backup_dir}/data_backup_before_reload_{timestamp}.csv"
                import shutil
                shutil.copy2(core.CSV_FILE, backup_file)
                st.info(f"✅ Created backup: {backup_file}")
            
            # Update progress: Fetching
            progress_bar.progress(20)
            status_text.text("🔄 Fetching all activities from Garmin...")
            
            # Fetch ALL activities from Garmin
            garmin_activities = garmin_client.get_activities(limit=10000)
            
            if garmin_activities:
                # Update progress: Fetched
                progress_bar.progress(50)
                status_text.text(f"✅ Fetched {len(garmin_activities)} activities from Garmin")
                
                # Convert all activities to CSV format
                progress_bar.progress(60)
                status_text.text("📝 Converting activities to CSV format...")
                
                all_rows = []
                total_activities = len(garmin_activities)
                
                # Update progress during conversion
                for i, activity in enumerate(garmin_activities):
                    csv_row = activity_sync._convert_activity_to_csv_row(activity)
                    all_rows.append(csv_row)
                    
                    # Update progress every 10% or for every 100 activities
                    if i % max(1, total_activities // 10) == 0:
                        progress_percent = 60 + int((i / total_activities) * 30)
                        progress_bar.progress(progress_percent)
                        status_text.text(f"📝 Converting activities... ({i+1}/{total_activities})")
                
                if all_rows:
                    # Update progress: Saving
                    progress_bar.progress(90)
                    status_text.text("💾 Saving to CSV file...")
                    
                    # Create new dataframe with all activities
                    new_df = pd.DataFrame(all_rows)
                    
                    # Save to CSV
                    new_df.to_csv(core.CSV_FILE, index=False)
                    
                    # Update progress: Parquet
                    progress_bar.progress(95)
                    status_text.text("📊 Regenerating parquet file...")
                    
                    # Regenerate parquet file
                    core.ensure_parquet(core.CSV_FILE, core.PARQUET_FILE)
                    
                    # Complete
                    progress_bar.progress(100)
                    status_text.text("✅ Reload completed!")
                    
                    st.success(f"🎉 Successfully reloaded {len(all_rows)} activities from Garmin!")
                    st.info("Your data has been completely refreshed from Garmin Connect")
                    
                    # Rerun to refresh the page with new data
                    st.rerun()
                else:
                    st.error("❌ No activities could be converted to CSV format")
            else:
                st.error("❌ No activities fetched from Garmin Connect")
                
    except Exception as e:
        st.error(f"❌ Error reloading all activities: {e}")
        logger.error(f"Garmin reload error: {e}")
        
        # Show debugging info
        with st.expander("Debugging Information"):
            st.text(f"Error details: {str(e)}")
            st.text("Check the logs for more details")
    finally:
        # Clean up progress bar
        progress_bar.empty()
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
