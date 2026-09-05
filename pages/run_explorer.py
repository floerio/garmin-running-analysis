"""
Run Explorer Page

Allows users to browse activities and view split details without using the LLM.
"""

import streamlit as st
import duckdb
import pandas as pd
from pathlib import Path
from datetime import datetime


def format_duration(value) -> str:
    """Format duration to HH:MM:SS. Handles both seconds (float) and already-formatted strings."""
    if pd.isna(value):
        return "0:00:00"
    
    # If it's already a string in HH:MM:SS format, return as-is
    if isinstance(value, str):
        # Check if it looks like a duration string
        if ':' in value:
            return value
        # Otherwise try to parse as float
        try:
            seconds = float(value)
        except ValueError:
            return str(value)
    else:
        seconds = float(value)
    
    if seconds == 0:
        return "0:00:00"
    
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    return f"{hours}:{minutes:02d}:{secs:02d}"


def format_pace(pace_value) -> str:
    """Format pace from various formats to MM:SS/km."""
    if pd.isna(pace_value):
        return "0:00"
    
    # If it's a string like "5:30" or "5.5", parse it
    if isinstance(pace_value, str):
        pace_str = str(pace_value).strip().rstrip(".")
        parts = pace_str.split(":")
        try:
            if len(parts) == 2:
                return f"{parts[0]}:{parts[1]:02d}"
            return f"{int(float(parts[0]))}:00"
        except (ValueError, IndexError):
            return str(pace_value)
    
    # If it's a float (speed in m/s), convert to pace
    if isinstance(pace_value, (int, float)) and pace_value > 0:
        pace_seconds_per_km = 1000 / pace_value
        minutes = int(pace_seconds_per_km // 60)
        seconds = int(pace_seconds_per_km % 60)
        return f"{minutes}:{seconds:02d}"
    
    return str(pace_value)


def format_distance(meters: float) -> float:
    """Convert meters to kilometers."""
    if pd.isna(meters):
        return None
    return round(meters / 1000, 2)


def format_pace_from_speed(speed_mps: float) -> str:
    """Convert speed in m/s to MM:SS/km pace."""
    if pd.isna(speed_mps) or speed_mps == 0:
        return "0:00"
    pace_seconds_per_km = 1000 / speed_mps
    minutes = int(pace_seconds_per_km // 60)
    seconds = int(pace_seconds_per_km % 60)
    return f"{minutes}:{seconds:02d}"


def main():
    # Page configuration
    st.set_page_config(
        page_title="Run Explorer",
        page_icon="🏃",
        layout="wide"
    )
    
    st.title(":material/directions_run: Run Explorer")
    st.caption("Browse your activities and view split details")
    
    # Initialize session state
    if "selected_activity_id" not in st.session_state:
        st.session_state.selected_activity_id = None
    if "selected_activity_title" not in st.session_state:
        st.session_state.selected_activity_title = None
    if "activities_page" not in st.session_state:
        st.session_state.activities_page = 1
    
    # Load data
    DATA_DIR = Path("data_files")
    data_parquet = DATA_DIR / "data.parquet"
    splits_parquet = DATA_DIR / "splits.parquet"
    
    try:
        conn = duckdb.connect()
        
        # Create views from parquet files
        conn.execute(f"CREATE VIEW data AS SELECT * FROM read_parquet('{data_parquet}')")
        conn.execute(f"CREATE VIEW splits AS SELECT * FROM read_parquet('{splits_parquet}')")
        
        # Load activities
        activities_df = conn.execute("SELECT * FROM data ORDER BY Date DESC").df()
        
        # Load splits
        splits_df = conn.execute("SELECT * FROM splits").df()
        
    except Exception as e:
        st.error(f"Failed to load data: {e}")
        return
    finally:
        if 'conn' in locals():
            conn.close()
    
    if activities_df.empty:
        st.warning("No activities found. Please upload data or sync with Garmin Connect.")
        return
    
    # --- Activities Table ---
    st.subheader("📋 Activities")
    
    # Format columns for display
    display_cols = list(activities_df.columns)
    
    # Apply formatting to specific columns
    formatted_activities = activities_df.copy()
    if "Distance" in display_cols:
        formatted_activities["Distance"] = formatted_activities["Distance"].apply(format_distance)
    if "split_distance_m" in display_cols:
        formatted_activities["split_distance_m"] = formatted_activities["split_distance_m"].apply(format_distance)
    
    # Duration columns
    duration_cols = [col for col in display_cols if "Time" in col or "Duration" in col or "time" in col.lower()]
    for col in duration_cols:
        if col in formatted_activities.columns:
            formatted_activities[col] = formatted_activities[col].apply(format_duration)
    
    # Pace columns
    pace_cols = [col for col in display_cols if "Pace" in col or "pace" in col.lower()]
    for col in pace_cols:
        if col in formatted_activities.columns:
            formatted_activities[col] = formatted_activities[col].apply(format_pace)
    
    # Pagination
    items_per_page = 15
    total_pages = max(1, (len(formatted_activities) + items_per_page - 1) // items_per_page)
    
    # Get current page from session state
    page = st.session_state.get("activities_page", 1)
    
    # Calculate page slice
    start_idx = (page - 1) * items_per_page
    end_idx = start_idx + items_per_page
    page_activities = formatted_activities.iloc[start_idx:end_idx]
    
    # Display table with horizontal scrolling and row selection
    selected_rows = st.dataframe(
        page_activities,
        use_container_width=True,
        height=400,
        hide_index=True,  # Hide row numbers
        selection_mode=["single-row"],
        on_select="rerun",
        key="activities_table"
    )
    
    # Pagination controls under the table
    col_page, col_count = st.columns([1, 3])
    with col_page:
        page = st.number_input(
            "Page",
            min_value=1,
            max_value=total_pages,
            value=page,
            key="activities_page"
        )
    with col_count:
        st.caption(f"Total: {len(formatted_activities)} activities | {total_pages} pages")
    
    st.markdown("---")
    
    # --- Activity Selection ---
    
    # Get selected row (relative to page)
    if selected_rows and "selection" in selected_rows:
        selected_page_indices = selected_rows["selection"]["rows"]
        if selected_page_indices:
            # Convert page-relative index to global index
            selected_page_idx = selected_page_indices[0]
            selected_global_idx = start_idx + selected_page_idx
            selected_activity = formatted_activities.iloc[selected_global_idx]
            activity_id = selected_activity.get("activity_id") or selected_activity.get("Activity ID")
            selected_title = selected_activity["Title"]
            
            # Store in session state
            st.session_state.selected_activity_id = activity_id
            st.session_state.selected_activity_title = selected_title
            
            # --- Splits Table ---
            st.subheader(f"📊 Splits for: {selected_title}")
            
            if activity_id:
                # Filter splits for this activity
                activity_splits = splits_df[splits_df["activity_id"] == activity_id].copy()
                
                if activity_splits.empty:
                    st.info("No splits found for this activity.")
                else:
                    # Format splits columns
                    split_display_cols = list(activity_splits.columns)
                    
                    if "split_distance_m" in split_display_cols:
                        activity_splits["split_distance_m"] = activity_splits["split_distance_m"].apply(format_distance)
                    
                    duration_cols = [col for col in split_display_cols if "time" in col.lower() or "duration" in col.lower()]
                    for col in duration_cols:
                        if col in activity_splits.columns:
                            activity_splits[col] = activity_splits[col].apply(format_duration)
                    
                    pace_cols = [col for col in split_display_cols if "pace" in col.lower()]
                    for col in pace_cols:
                        if col in activity_splits.columns:
                            activity_splits[col] = activity_splits[col].apply(format_pace)
                    
                    # Display splits table
                    st.dataframe(
                        activity_splits,
                        use_container_width=True,
                        height=300,
                        hide_index=True,
                        key="splits_table"
                    )
                    
                    st.caption(f"Total splits: {len(activity_splits)}")
            else:
                st.warning("No activity_id found for this activity.")


if __name__ == "__main__":
    main()
