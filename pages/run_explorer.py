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
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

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
# GPX download is now handled via DataSync from Garmin Personal API
# from src.garmin_client import download_gpx_for_activity

# Track management
TRACKS_FILE = f"{DATA_DIR}/tracks.parquet"


def load_tracks() -> pd.DataFrame:
    """Load tracks from parquet file."""
    if os.path.exists(TRACKS_FILE):
        return pd.read_parquet(TRACKS_FILE)
    else:
        return pd.DataFrame(columns=[
            "track_id", "name", "representative_activity_id", 
            "created_at", "num_activities", "min_lat", "max_lat", 
            "min_lon", "max_lon"
        ])


def save_tracks(tracks_df: pd.DataFrame) -> bool:
    """Save tracks to parquet file."""
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        tracks_df.to_parquet(TRACKS_FILE, index=False)
        return True
    except Exception as e:
        st.error(f"Failed to save tracks: {e}")
        return False


def get_next_track_id() -> int:
    """Get the next available track ID."""
    tracks = load_tracks()
    if tracks.empty:
        return 1
    return int(tracks["track_id"].max()) + 1


def create_track_from_activity(activity_id: int, name: str = "Unnamed Track") -> pd.DataFrame:
    """Create a new track from an activity's GPX data."""
    tracks = load_tracks()
    
    # Get GPX metadata for the activity
    metadata = load_gpx_metadata()
    activity_id_str = str(activity_id)
    activity_meta = metadata[metadata["activity_id"] == activity_id_str]
    
    if activity_meta.empty:
        # Don't use st.error here as this might be called from non-Streamlit context
        return tracks
    
    meta = activity_meta.iloc[0]
    
    new_track = pd.DataFrame([{
        "track_id": get_next_track_id(),
        "name": name,
        "representative_activity_id": activity_id,
        "created_at": pd.Timestamp.now(),
        "num_activities": 0,  # Will be incremented by assign_activity_to_track
        "min_lat": meta["min_lat"],
        "max_lat": meta["max_lat"],
        "min_lon": meta["min_lon"],
        "max_lon": meta["max_lon"]
    }])
    
    tracks = pd.concat([tracks, new_track], ignore_index=True)
    save_result = save_tracks(tracks)
    if save_result:
        print(f"✅ Track '{name}' created and saved successfully")
    else:
        print(f"❌ Failed to save track '{name}'")
    return tracks


def update_track_name(track_id: int, new_name: str) -> bool:
    """Update a track's name."""
    tracks = load_tracks()
    if tracks.empty:
        return False
    mask = tracks["track_id"] == track_id
    if not mask.any():
        return False
    tracks.loc[mask, "name"] = new_name
    return save_tracks(tracks)


def increment_track_activity_count(track_id: int) -> bool:
    """Increment the activity count for a track."""
    tracks = load_tracks()
    if tracks.empty:
        return False
    mask = tracks["track_id"] == track_id
    if not mask.any():
        return False
    tracks.loc[mask, "num_activities"] += 1
    return save_tracks(tracks)


def decrement_track_activity_count(track_id: int) -> bool:
    """Decrement the activity count for a track."""
    tracks = load_tracks()
    if tracks.empty:
        return False
    mask = tracks["track_id"] == track_id
    if not mask.any():
        return False
    tracks.loc[mask, "num_activities"] = tracks.loc[mask, "num_activities"] - 1
    return save_tracks(tracks)


def find_matching_track(activity_id: int) -> int:
    """Find a matching track for an activity using fuzzy matching.
    
    Returns track_id if match found, None otherwise.
    """
    tracks = load_tracks()
    if tracks.empty:
        return None
    
    # Get GPX metadata for the activity
    metadata = load_gpx_metadata()
    activity_id_str = str(activity_id)
    activity_meta = metadata[metadata["activity_id"] == activity_id_str]
    
    if activity_meta.empty:
        return None
    
    activity = activity_meta.iloc[0]
    
    # Simple matching: check if activity's bounding box overlaps with track's bounding box
    # This is a simple first approach - can be enhanced later
    for _, track in tracks.iterrows():
        # Check if bounding boxes overlap
        lat_overlap = not (activity["max_lat"] < track["min_lat"] or activity["min_lat"] > track["max_lat"])
        lon_overlap = not (activity["max_lon"] < track["min_lon"] or activity["min_lon"] > track["max_lon"])
        
        if lat_overlap and lon_overlap:
            # Bounding boxes overlap - this is a potential match
            # For now, return the first overlapping track
            # Later: add more sophisticated matching (e.g., percentage overlap)
            return int(track["track_id"])
    
    return None


def assign_activity_to_track(activity_id: int, track_id: int = None, create_new: bool = False, track_name: str = None) -> bool:
    """Assign an activity to a track.
    
    Args:
        activity_id: The activity ID
        track_id: Track ID to assign to (None to auto-detect or create new)
        create_new: If True, create a new track (bypasses auto-detection)
        track_name: Name for new track (if creating)
        
    Returns:
        True if assignment successful
    """
    # Load existing track assignments
    assignments_file = f"{DATA_DIR}/track_assignments.parquet"
    
    try:
        if os.path.exists(assignments_file):
            assignments = pd.read_parquet(assignments_file)
        else:
            assignments = pd.DataFrame(columns=["activity_id", "track_id", "assigned_at"])
        
        # Get existing assignment for this activity (before removing)
        existing_assignment = assignments[assignments["activity_id"] == activity_id]
        old_track_id = None
        if not existing_assignment.empty:
            old_track_id = existing_assignment.iloc[0]["track_id"]
        
        # Check if already assigned to the target track
        already_assigned_to_target = False
        if old_track_id == track_id:
            already_assigned_to_target = True
        
        # Remove existing assignment for this activity
        assignments = assignments[assignments["activity_id"] != activity_id]
        
        # Determine track_id and whether we created a new track
        track_created = False
        if track_id is None:
            if create_new:
                # User explicitly wants to create a new track - bypass auto-detection
                tracks_df = create_track_from_activity(activity_id, track_name or "Unnamed Track")
                if not tracks_df.empty:
                    # Get the track we just created (should be the last one)
                    new_track = tracks_df.iloc[-1]
                    track_id = int(new_track["track_id"])
                    track_created = True
            else:
                # Try auto-detect
                track_id = find_matching_track(activity_id)
        
        if track_id is not None:
            # Add new assignment
            new_assignment = pd.DataFrame([{
                "activity_id": activity_id,
                "track_id": track_id,
                "assigned_at": pd.Timestamp.now()
            }])
            assignments = pd.concat([assignments, new_assignment], ignore_index=True)
            
            # Save assignments
            os.makedirs(DATA_DIR, exist_ok=True)
            assignments.to_parquet(assignments_file, index=False)
            
            # Update track activity counts
            # If there was an old assignment to a different track, decrement it
            if old_track_id is not None and old_track_id != track_id:
                decrement_track_activity_count(old_track_id)
            
            # Increment new track (if not already assigned to it, or if newly created)
            if not already_assigned_to_target or track_created:
                increment_track_activity_count(track_id)
            
            return True
        
        return False
        
    except Exception as e:
        st.error(f"Failed to assign activity to track: {e}")
        return False


def get_activity_track(activity_id: int) -> int:
    """Get the track ID assigned to an activity, or None if not assigned."""
    assignments_file = f"{DATA_DIR}/track_assignments.parquet"
    
    if not os.path.exists(assignments_file):
        return None
    
    assignments = pd.read_parquet(assignments_file)
    match = assignments[assignments["activity_id"] == activity_id]
    
    if match.empty:
        return None
    
    return int(match.iloc[0]["track_id"])


def get_track_by_id(track_id: int) -> pd.Series:
    """Get a track by its ID."""
    tracks = load_tracks()
    if tracks.empty:
        return None
    
    match = tracks[tracks["track_id"] == track_id]
    if match.empty:
        return None
    
    return match.iloc[0]


def format_duration(value) -> str:
    """Format duration to HH:MM:SS. Handles both seconds (float) and already-formatted strings."""
    if pd.isna(value):
        return "0:00:00"
    
    # If it's a datetime/timestamp object, convert to string representation
    if hasattr(value, 'strftime') or isinstance(value, (pd.Timestamp, pd.Timedelta)):
        return str(value)
    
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
        try:
            seconds = float(value)
        except (ValueError, TypeError):
            return str(value)
    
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
        
        # Check if file exists
        if not os.path.exists(gpx_path):
            # Try to fix path if it points to old location
            if "gpx_files/" in gpx_path and not gpx_path.startswith(f"{DATA_DIR}/") and not gpx_path.startswith("data/data_files/"):
                # Replace the gpx_files/ part with the full path under DATA_DIR
                new_path = gpx_path.replace("gpx_files/", f"{DATA_DIR}/gpx_files/")
                if os.path.exists(new_path):
                    gpx_path = new_path
                else:
                    print(f"GPX file not found: {gpx_path}")
                    return None, None, None, None, None
            else:
                print(f"GPX file not found: {gpx_path}")
                return None, None, None, None, None
        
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
        
        # Try with namespace first
        for trkpt in root.findall('.//gpx:trkpt', ns):
            lat = float(trkpt.get('lat'))
            lon = float(trkpt.get('lon'))
            points.append((lat, lon))
            
            min_lat = min(min_lat, lat)
            max_lat = max(max_lat, lat)
            min_lon = min(min_lon, lon)
            max_lon = max(max_lon, lon)
        
        # If no points found, try without namespace (some GPX files might not use namespaces)
        if not points:
            for trkpt in root.findall('.//{http://www.topografix.com/GPX/1/1}trkpt'):
                lat = float(trkpt.get('lat'))
                lon = float(trkpt.get('lon'))
                points.append((lat, lon))
                
                min_lat = min(min_lat, lat)
                max_lat = max(max_lat, lat)
                min_lon = min(min_lon, lon)
                max_lon = max(max_lon, lon)
        
        # If still no points, try direct trkpt search without namespace
        if not points:
            for trkpt in root.findall('.//trkpt'):
                lat = float(trkpt.get('lat'))
                lon = float(trkpt.get('lon'))
                points.append((lat, lon))
                
                min_lat = min(min_lat, lat)
                max_lat = max(max_lat, lat)
                min_lon = min(min_lon, lon)
                max_lon = max(max_lon, lon)
        
        if not points:
            print(f"GPX file exists but contains no track points: {gpx_path}")
            return None, None, None, None, None
        
        return points, min_lat, max_lat, min_lon, max_lon
        
    except Exception as e:
        # Don't use st.error here as this might be called from non-Streamlit context
        print(f"Failed to parse GPX file: {e}")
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
    # Use a higher zoom level for sparse data to make points more visible
    zoom_start = 15 if len(points) <= 10 else 13
    m = folium.Map(location=[center_lat, center_lon], zoom_start=zoom_start)
    
    # Add title
    folium.map.Marker(
        [center_lat, center_lon],
        popup=title,
        icon=folium.Icon(color="blue", icon="info-sign")
    ).add_to(m)
    
    # Add track line if we have multiple points
    if len(points) > 1:
        folium.PolyLine(
            points,
            color="red",
            weight=3,
            opacity=0.8,
            popup=title
        ).add_to(m)
    
    # Add individual markers for each point to make sparse data more visible
    if len(points) <= 10:  # Only add markers for sparse data
        for i, (lat, lon) in enumerate(points):
            folium.CircleMarker(
                location=[lat, lon],
                radius=5,
                color='blue',
                fill=True,
                fill_color='blue',
                popup=f"Point {i+1}: ({lat:.6f}, {lon:.6f})"
            ).add_to(m)
    
    # Fit bounds - expand bounds slightly for single point to avoid zooming too close
    bounds_padding = 0.01 if len(points) <= 1 else 0.005
    m.fit_bounds([
        [min_lat - bounds_padding, min_lon - bounds_padding],
        [max_lat + bounds_padding, max_lon + bounds_padding]
    ])
    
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
        
        # Check if file exists
        if not os.path.exists(gpx_path):
            return None, None, None, None, None
        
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
        # Don't use st.error here as this might be called from non-Streamlit context
        print(f"Failed to parse GPX file: {e}")
        return None, None, None, None, None


def create_elevation_profile(points_with_elevation: list, title: str = "Elevation Profile") -> plt.Figure:
    """Create an elevation profile chart from GPX track points.
    
    Args:
        points_with_elevation: List of (lat, lon, ele, timestamp) tuples
        title: Chart title
        
    Returns:
        matplotlib Figure object
    """
    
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
                # Check if we have enough variation in elevation for a meaningful profile
                elevations = [p[2] for p in points]
                elevation_range = max(elevations) - min(elevations)
                
                if elevation_range < 1:  # Less than 1 meter variation
                    st.info(f"Elevation data shows minimal variation ({elevation_range:.1f}m). This may be a flat route or the elevation data may be incomplete.")
                
                fig = create_elevation_profile(points, title=f"Elevation: {activity_title}")
                if fig:
                    st.pyplot(fig)
                    return
            else:
                st.info("Not enough data for elevation profile (requires at least 2 track points with elevation data).")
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
    
    # Download GPX using Personal API
    with st.spinner(f"Downloading GPX for activity {activity_id}..."):
        try:
            from src.data_sync import DataSync
            sync = DataSync()
            # Download as ZIP first
            zip_path = f"{os.path.dirname(gpx_path)}/{activity_id}.zip"
            success = sync.api.download_activity_zip(activity_id, zip_path)
            if success:
                # Extract GPX from ZIP
                success = sync._extract_gpx_from_zip(zip_path, gpx_path)
                if success:
                    # Update metadata
                    sync._update_gpx_metadata(activity_id, gpx_path)
            sync.close()
        except Exception as e:
            st.error(f"Failed to download GPX for activity {activity_id}: {e}")
            logger.error(f"GPX download error: {e}")
            return False
    
    if not os.path.exists(gpx_path):
        st.error(f"GPX file not found at {gpx_path}")
        return False
    
    # Parse GPX to get bounds
    if not os.path.exists(gpx_path):
        st.error(f"GPX file not found at {gpx_path}")
        return False
    
    # Check file size
    file_size = os.path.getsize(gpx_path)
    if file_size == 0:
        st.error(f"GPX file is empty at {gpx_path}. This activity may not have GPS data (e.g., indoor treadmill run).")
        return False
    
    # Check if file is too small to be valid GPX
    if file_size < 100:  # Valid GPX files are typically > 100 bytes
        st.error(f"GPX file is too small ({file_size} bytes) at {gpx_path}. This activity may not have GPS data.")
        return False
    
    points, min_lat, max_lat, min_lon, max_lon = parse_gpx_file(gpx_path)
    
    if points is None:
        st.error(f"Failed to parse GPX file for activity {activity_id} at {gpx_path} (size: {file_size} bytes). The file may be corrupted or this activity may not have GPS data.")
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
            
            if points and len(points) > 0:
                # Check if we have enough points for a meaningful track
                if len(points) < 3:
                    st.warning(f"GPX file contains only {len(points)} track point(s). This may not provide a complete route visualization.")
                
                m = create_folium_map(
                    points, min_lat, max_lat, min_lon, max_lon,
                    title=activity_title
                )
                st_folium(m, width="stretch", height=400)
                
                # Display elevation profile only if we have enough data
                if len(points) >= 2:
                    st.markdown("---")
                    st.subheader("📈 Elevation Profile")
                    display_elevation_profile_for_activity(activity_id, activity_title)
                else:
                    st.info("Not enough data for elevation profile (requires at least 2 track points).")
            else:
                st.warning("GPX file exists but contains no usable track points. This activity may have been recorded without GPS or the GPS data may be incomplete.")
                
                # Show metadata info for debugging
                if metadata is not None:
                    st.info(f"GPX metadata: {metadata['num_points']} points recorded, file size: {metadata['file_size']} bytes")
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
    
    # Load data
    data_parquet = Path(DATA_DIR) / "data.parquet"
    splits_parquet = Path(DATA_DIR) / "splits.parquet"
    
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
    
    # Duration columns - exclude start_time and end_time as they are timestamps, not durations
    duration_cols = [col for col in display_cols if ("Time" in col or "Duration" in col or "time" in col.lower()) and col not in ["start_time", "end_time", "Date"]]
    for col in duration_cols:
        if col in formatted_activities.columns:
            formatted_activities[col] = formatted_activities[col].apply(format_duration)
    
    # Pace columns
    pace_cols = [col for col in display_cols if "Pace" in col or "pace" in col.lower()]
    for col in pace_cols:
        if col in formatted_activities.columns:
            formatted_activities[col] = formatted_activities[col].apply(format_pace)
    
    # Add Track column
    def get_track_name_for_activity(activity_id):
        track_id = get_activity_track(activity_id)
        if track_id is not None:
            track = get_track_by_id(track_id)
            if track is not None:
                return track["name"]
        return "n.a."
    
    if "activity_id" in formatted_activities.columns:
        formatted_activities["Track"] = formatted_activities["activity_id"].apply(get_track_name_for_activity)
    elif "Activity ID" in formatted_activities.columns:
        formatted_activities["Track"] = formatted_activities["Activity ID"].apply(get_track_name_for_activity)
    
    # Reorder columns to put Track after Title
    if "Track" in formatted_activities.columns and "Title" in formatted_activities.columns:
        cols = list(formatted_activities.columns)
        track_idx = cols.index("Track")
        title_idx = cols.index("Title")
        if track_idx > title_idx:
            # Move Track to right after Title
            cols.insert(title_idx + 1, cols.pop(track_idx))
            formatted_activities = formatted_activities[cols]
    
    # Pagination
    items_per_page = 15
    total_pages = max(1, (len(formatted_activities) + items_per_page - 1) // items_per_page)
    
    # Get current page from session state (will be set by widget if exists, otherwise default to 1)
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
            value=st.session_state.get("activities_page", 1),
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
                    
                    # Duration columns - exclude start_time and end_time as they are timestamps, not durations
                    duration_cols = [col for col in split_display_cols if ("time" in col.lower() or "duration" in col.lower()) and col not in ["start_time", "end_time"]]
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
                    
                    # --- Track Assignment Section ---
                    if has_gpx_data(activity_id):
                        st.markdown("---")
                        st.subheader("🏷️ Assign Track")
                        
                        # Check if already assigned
                        current_track_id = get_activity_track(activity_id)
                        
                        if current_track_id is not None:
                            track = get_track_by_id(current_track_id)
                            if track is not None:
                                st.info(f"This run is assigned to track: **{track['name']}** (ID: {track['track_id']})")
                                
                                # Option to change assignment
                                if st.button("Change Track Assignment"):
                                    display_track_assignment_ui(activity_id, selected_title)
                            else:
                                st.warning("Assigned to a track that no longer exists")
                                display_track_assignment_ui(activity_id, selected_title)
                        else:
                            # Not assigned yet
                            display_track_assignment_ui(activity_id, selected_title)
                
            else:
                st.warning("No activity_id found for this activity.")


def display_track_assignment_ui(activity_id: int, activity_title: str):
    """Display UI for assigning an activity to a track."""
    tracks = load_tracks()
    
    # Try auto-detect
    auto_track_id = find_matching_track(activity_id)
    
    col1, col2 = st.columns([2, 1])
    
    with col1:
        if not tracks.empty:
            # Auto-detect option
            if auto_track_id is not None:
                track = get_track_by_id(auto_track_id)
                st.info(f"Auto-detected track: **{track['name']}**")
                
                # Option to accept or override
                option = st.radio(
                    "Choose an option:",
                    ["Accept auto-detection", "Select different track", "Create new track"],
                    key=f"track_option_{activity_id}"
                )
                
                if option == "Accept auto-detection":
                    if st.button("Confirm Assignment", key=f"confirm_auto_{activity_id}"):
                        if assign_activity_to_track(activity_id, track_id=auto_track_id):
                            st.success("Run assigned to track!")
                            st.rerun()
                
                elif option == "Select different track":
                    track_names = tracks["name"].tolist()
                    selected_name = st.selectbox(
                        "Select track:",
                        track_names,
                        key=f"select_track_{activity_id}"
                    )
                    selected_track = tracks[tracks["name"] == selected_name].iloc[0]
                    
                    if st.button("Assign to Selected Track", key=f"assign_selected_{activity_id}"):
                        if assign_activity_to_track(activity_id, track_id=selected_track["track_id"]):
                            st.success("Run assigned to track!")
                            st.rerun()
                
                elif option == "Create new track":
                    track_name = st.text_input(
                        "New track name:",
                        value=f"{activity_title}",
                        key=f"new_track_name_{activity_id}"
                    )
                    if st.button("Create and Assign", key=f"create_assign_{activity_id}"):
                        result = assign_activity_to_track(
                            activity_id,
                            create_new=True,
                            track_name=track_name
                        )
                        if result:
                            st.success("New track created and run assigned!")
                        else:
                            st.error("Failed to create track. Check console for details.")
            else:
                # No auto-detection, show manual options
                st.info("No matching track found automatically.")
                
                if not tracks.empty:
                    option = st.radio(
                        "Choose an option:",
                        ["Select existing track", "Create new track"],
                        key=f"track_option_{activity_id}"
                    )
                    
                    if option == "Select existing track":
                        track_names = tracks["name"].tolist()
                        selected_name = st.selectbox(
                            "Select track:",
                            track_names,
                            key=f"select_track_{activity_id}"
                        )
                        selected_track = tracks[tracks["name"] == selected_name].iloc[0]
                        
                        if st.button("Assign to Selected Track", key=f"assign_selected_{activity_id}"):
                            if assign_activity_to_track(activity_id, track_id=selected_track["track_id"]):
                                st.success("Run assigned to track!")
                                st.rerun()
                    
                    elif option == "Create new track":
                        track_name = st.text_input(
                            "New track name:",
                            value=f"{activity_title}",
                            key=f"new_track_name_{activity_id}"
                        )
                        if st.button("Create and Assign", key=f"create_assign_{activity_id}"):
                            result = assign_activity_to_track(
                                activity_id,
                                create_new=True,
                                track_name=track_name
                            )
                            if result:
                                st.success("New track created and run assigned!")
                            else:
                                st.error("Failed to create track. Check console for details.")
                else:
                    # No tracks exist yet
                    track_name = st.text_input(
                        "New track name:",
                        value=f"{activity_title}",
                        key=f"new_track_name_{activity_id}"
                    )
                    if st.button("Create and Assign", key=f"create_assign_{activity_id}"):
                        result = assign_activity_to_track(
                            activity_id,
                            create_new=True,
                            track_name=track_name
                        )
                        if result:
                            st.success("New track created and run assigned!")
                        else:
                            st.error("Failed to create track. Check console for details.")
        
        else:
            # No tracks exist yet
            st.info("No tracks exist yet.")
            track_name = st.text_input(
                "New track name:",
                value=f"{activity_title}",
                key=f"new_track_name_{activity_id}"
            )
            if st.button("Create and Assign", key=f"create_assign_{activity_id}"):
                result = assign_activity_to_track(
                    activity_id,
                    create_new=True,
                    track_name=track_name
                )
                if result:
                    st.success("New track created and run assigned!")
                else:
                    st.error("Failed to create track. Check console for details.")
    
    with col2:
        # Show existing tracks for reference
        if not tracks.empty:
            st.markdown("**Existing Tracks:**")
            for _, track in tracks.iterrows():
                st.markdown(f"- {track['name']} ({track['num_activities']} runs)")


if __name__ == "__main__":
    main()
