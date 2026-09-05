"""
Run Explorer Page

Allows users to browse activities and view split details without using the LLM.
"""

import streamlit as st
import duckdb
import pandas as pd
import folium
from streamlit_folium import st_folium
from pathlib import Path
from datetime import datetime
import os
import sys

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))
from src.core import (
    DATA_DIR,
    GPX_DIR,
    GPX_METADATA_FILE,
    load_gpx_metadata,
    save_gpx_metadata,
    has_gpx_data,
    get_gpx_metadata_for_activity,
    get_gpx_file_path,
    ensure_gpx_dir,
    add_gpx_metadata,
)
from src.garmin_client import download_gpx_for_activity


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


def parse_gpx_file(gpx_path: str):
    """Parse a GPX file and extract track points and bounds.
    
    Returns:
        tuple: (list of (lat, lon) tuples, min_lat, max_lat, min_lon, max_lon) or (None, None, None, None, None) on error
    """
    try:
        import xml.etree.ElementTree as ET
        
        tree = ET.parse(gpx_path)
        root = tree.getroot()
        
        # Namespace handling for GPX
        ns = {
            'gpx': 'http://www.topografix.com/GPX/1/1',
            'gpxtpx': 'http://www.garmin.com/xmlschemas/TrackPointExtension/v1',
        }
        
        points = []
        min_lat = float('inf')
        max_lat = float('-inf')
        min_lon = float('inf')
        max_lon = float('-inf')
        
        # Find all track points
        for trkpt in root.findall('.//gpx:trkpt', ns):
            lat = float(trkpt.get('lat'))
            lon = float(trkpt.get('lon'))
            points.append((lat, lon))
            
            min_lat = min(min_lat, lat)
            max_lat = max(max_lat, lat)
            min_lon = min(min_lon, lon)
            max_lon = max(max_lon, lon)
        
        if not points:
            return None, None, None, None, None
        
        return points, min_lat, max_lat, min_lon, max_lon
        
    except Exception as e:
        st.error(f"Failed to parse GPX file: {e}")
        return None, None, None, None, None


def create_folium_map(points: list, min_lat: float, max_lat: float, 
                      min_lon: float, max_lon: float, title: str = "Run Map") -> folium.Map:
    """Create a Folium map with the run track.
    
    Args:
        points: List of (lat, lon) tuples
        min_lat, max_lat, min_lon, max_lon: Bounding box for map centering
        title: Map title
        
    Returns:
        folium.Map object
    """
    # Calculate center
    center_lat = (min_lat + max_lat) / 2
    center_lon = (min_lon + max_lon) / 2
    
    # Create map centered on the run
    m = folium.Map(location=[center_lat, center_lon], zoom_start=13)
    
    # Add title
    folium.map.Marker(
        [center_lat, center_lon],
        popup=title,
        icon=folium.Icon(color="blue", icon="info-sign")
    ).add_to(m)
    
    # Add track line
    folium.PolyLine(
        points,
        color="red",
        weight=3,
        opacity=0.8,
        popup=title
    ).add_to(m)
    
    # Fit bounds
    m.fit_bounds([[min_lat, min_lon], [max_lat, max_lon]])
    
    return m


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate distance between two points in meters using haversine formula."""
    from math import radians, sin, cos, sqrt, atan2
    
    R = 6371000  # Earth radius in meters
    
    lat1_rad = radians(lat1)
    lon1_rad = radians(lon1)
    lat2_rad = radians(lat2)
    lon2_rad = radians(lon2)
    
    dlat = lat2_rad - lat1_rad
    dlon = lon2_rad - lon1_rad
    
    a = sin(dlat / 2)**2 + cos(lat1_rad) * cos(lat2_rad) * sin(dlon / 2)**2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    
    return R * c


def parse_gpx_with_elevation(gpx_path: str):
    """Parse a GPX file and extract track points with elevation and timestamps.
    
    Returns:
        tuple: (list of (lat, lon, ele, timestamp) tuples, min_lat, max_lat, min_lon, max_lon) 
        or (None, None, None, None, None) on error
    """
    try:
        import xml.etree.ElementTree as ET
        from datetime import datetime
        
        tree = ET.parse(gpx_path)
        root = tree.getroot()
        
        # Namespace handling for GPX
        ns = {
            'gpx': 'http://www.topografix.com/GPX/1/1',
            'gpxtpx': 'http://www.garmin.com/xmlschemas/TrackPointExtension/v1',
        }
        
        points = []
        min_lat = float('inf')
        max_lat = float('-inf')
        min_lon = float('inf')
        max_lon = float('-inf')
        
        # Find all track points
        for trkpt in root.findall('.//gpx:trkpt', ns):
            lat = float(trkpt.get('lat'))
            lon = float(trkpt.get('lon'))
            
            # Get elevation
            ele_elem = trkpt.find('gpx:ele', ns)
            ele = float(ele_elem.text) if ele_elem is not None else 0.0
            
            # Get timestamp
            time_elem = trkpt.find('gpx:time', ns)
            timestamp = time_elem.text if time_elem is not None else None
            
            points.append((lat, lon, ele, timestamp))
            
            min_lat = min(min_lat, lat)
            max_lat = max(max_lat, lat)
            min_lon = min(min_lon, lon)
            max_lon = max(max_lon, lon)
        
        if not points:
            return None, None, None, None, None
        
        return points, min_lat, max_lat, min_lon, max_lon
        
    except Exception as e:
        st.error(f"Failed to parse GPX file: {e}")
        return None, None, None, None, None


def create_elevation_profile(points_with_elevation: list, title: str = "Elevation Profile") -> plt.Figure:
    """Create an elevation profile chart from GPX track points.
    
    Args:
        points_with_elevation: List of (lat, lon, ele, timestamp) tuples
        title: Chart title
        
    Returns:
        matplotlib Figure object
    """
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter
    
    if not points_with_elevation or len(points_with_elevation) < 2:
        return None
    
    # Calculate cumulative distance
    distances = [0.0]
    elevations = [points_with_elevation[0][2]]
    
    for i in range(1, len(points_with_elevation)):
        lat1, lon1, ele1, _ = points_with_elevation[i-1]
        lat2, lon2, ele2, _ = points_with_elevation[i]
        
        # Distance between previous and current point
        dist = haversine(lat1, lon1, lat2, lon2)
        distances.append(distances[-1] + dist)
        elevations.append(ele2)
    
    # Convert meters to kilometers
    distances_km = [d / 1000 for d in distances]
    
    # Create figure
    fig, ax = plt.subplots(figsize=(10, 4))
    
    # Plot elevation
    ax.plot(distances_km, elevations, color='blue', linewidth=2)
    
    # Fill area under the curve
    ax.fill_between(distances_km, elevations, alpha=0.3, color='blue')
    
    # Formatting
    ax.set_title(title, fontsize=14, fontweight='bold')
    ax.set_xlabel('Distance (km)', fontsize=12)
    ax.set_ylabel('Elevation (m)', fontsize=12)
    ax.grid(True, alpha=0.3)
    
    # Format x-axis to show km with 1 decimal
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f'{x:.1f}'))
    
    # Format y-axis to show meters as integers
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f'{int(x)}'))
    
    # Calculate and display stats
    if len(elevations) > 0:
        total_distance = distances_km[-1]
        min_elev = min(elevations)
        max_elev = max(elevations)
        elevation_gain = max(0, max_elev - min_elev)
        
        stats_text = f"Distance: {total_distance:.2f} km\nElevation: {min_elev:.0f} - {max_elev:.0f} m\nGain: +{elevation_gain:.0f} m"
        ax.text(0.98, 0.98, stats_text, transform=ax.transAxes,
                ha='right', va='top', bbox=dict(facecolor='white', alpha=0.8))
    
    plt.tight_layout()
    return fig


def display_elevation_profile_for_activity(activity_id: int, activity_title: str):
    """Display elevation profile for an activity if GPX data exists.
    
    Args:
        activity_id: The Garmin activity ID
        activity_title: The activity title for display
    """
    if has_gpx_data(activity_id):
        metadata = get_gpx_metadata_for_activity(activity_id)
        if metadata is not None:
            gpx_path = metadata["file_path"]
            points, min_lat, max_lat, min_lon, max_lon = parse_gpx_with_elevation(gpx_path)
            
            if points and len(points) >= 2:
                fig = create_elevation_profile(points, title=f"Elevation: {activity_title}")
                if fig:
                    st.pyplot(fig)
                    return
            else:
                st.warning("GPX file exists but contains insufficient data for elevation profile.")
        else:
            st.warning("GPX metadata exists but cannot be loaded.")
    else:
        st.info("No GPX data available for elevation profile.")


def download_and_store_gpx(activity_id: int) -> bool:
    """Download GPX for an activity and store it with metadata.
    
    Args:
        activity_id: The Garmin activity ID
        
    Returns:
        True if successful, False otherwise
    """
    ensure_gpx_dir()
    
    # Define file path
    gpx_path = get_gpx_file_path(activity_id)
    
    # Download GPX
    with st.spinner(f"Downloading GPX for activity {activity_id}..."):
        success = download_gpx_for_activity(activity_id, gpx_path)
    
    if not success:
        st.error(f"Failed to download GPX for activity {activity_id}. "
                 f"Make sure GARMIN_EMAIL and GARMIN_PASSWORD are set in your environment.")
        return False
    
    # Parse GPX to get bounds
    points, min_lat, max_lat, min_lon, max_lon = parse_gpx_file(gpx_path)
    
    if points is None:
        st.error(f"Failed to parse GPX file for activity {activity_id}")
        return False
    
    # Store metadata
    file_size = os.path.getsize(gpx_path)
    num_points = len(points)
    
    add_gpx_metadata(
        activity_id=activity_id,
        file_path=gpx_path,
        min_lat=min_lat,
        max_lat=max_lat,
        min_lon=min_lon,
        max_lon=max_lon,
        num_points=num_points,
        file_size=file_size
    )
    
    return True


def display_map_for_activity(activity_id: int, activity_title: str):
    """Display map and elevation profile for an activity if GPX data exists, otherwise show download button.
    
    Args:
        activity_id: The Garmin activity ID
        activity_title: The activity title for display
    """
    if has_gpx_data(activity_id):
        # GPX data exists, display map and elevation profile
        metadata = get_gpx_metadata_for_activity(activity_id)
        if metadata is not None:
            gpx_path = metadata["file_path"]
            
            # Display map
            points, min_lat, max_lat, min_lon, max_lon = parse_gpx_file(gpx_path)
            
            if points:
                m = create_folium_map(
                    points, min_lat, max_lat, min_lon, max_lon,
                    title=activity_title
                )
                st_folium(m, width="stretch", height=400)
                
                # Display elevation profile
                st.markdown("---")
                st.subheader("📈 Elevation Profile")
                display_elevation_profile_for_activity(activity_id, activity_title)
            else:
                st.warning("GPX file exists but contains no track points.")
        else:
            st.warning("GPX metadata exists but cannot be loaded.")
    else:
        # GPX data doesn't exist, show download button
        st.info("No map data available for this activity.")
        if st.button(f"📥 Load Map Data for {activity_title}"):
            if download_and_store_gpx(activity_id):
                st.success("✅ Map data loaded! Refresh the page to see the map.")
                st.rerun()
            else:
                st.error("Failed to load map data.")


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
        width="stretch",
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
                        width="stretch",
                        height=300,
                        hide_index=True,
                        key="splits_table"
                    )
                    
                    st.caption(f"Total splits: {len(activity_splits)}")
                    
                    # --- Map Section ---
                    st.markdown("---")
                    st.subheader("🗺️ Map")
                    display_map_for_activity(activity_id, selected_title)
                
            else:
                st.warning("No activity_id found for this activity.")


if __name__ == "__main__":
    main()
