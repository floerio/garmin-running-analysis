"""
Track Management Page

Allows users to view, edit, and manage running tracks/routes.
"""

import streamlit as st
import pandas as pd
import folium
from streamlit_folium import st_folium
from pathlib import Path
import os
import sys

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))
from src.core import (
    DATA_DIR,
    GPX_DIR,
    GPX_METADATA_FILE,
    load_gpx_metadata,
    get_gpx_file_path,
)

TRACKS_FILE = f"{DATA_DIR}/tracks.parquet"


def load_tracks() -> pd.DataFrame:
    """Load tracks from parquet file. Returns empty DataFrame if file doesn't exist."""
    if os.path.exists(TRACKS_FILE):
        return pd.read_parquet(TRACKS_FILE)
    else:
        return pd.DataFrame(columns=[
            "track_id",
            "name",
            "representative_activity_id",
            "created_at",
            "num_activities",
            "min_lat",
            "max_lat",
            "min_lon",
            "max_lon"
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
        st.error(f"No GPX metadata found for activity {activity_id}")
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
    save_tracks(tracks)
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


def delete_track(track_id: int) -> bool:
    """Delete a track and all its activity assignments."""
    # Delete from tracks
    tracks = load_tracks()
    if tracks.empty:
        return False
    
    tracks = tracks[tracks["track_id"] != track_id]
    save_tracks(tracks)
    
    # Delete all assignments to this track
    assignments_file = f"{DATA_DIR}/track_assignments.parquet"
    if os.path.exists(assignments_file):
        assignments = pd.read_parquet(assignments_file)
        assignments = assignments[assignments["track_id"] != track_id]
        assignments.to_parquet(assignments_file, index=False)
    
    return True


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


def get_track_gpx_path(track: pd.Series) -> str:
    """Get the GPX path for a track's representative activity."""
    return get_gpx_file_path(int(track["representative_activity_id"]))


def create_track_map(track: pd.Series, title: str = None) -> folium.Map:
    """Create a Folium map for a track."""
    gpx_path = get_track_gpx_path(track)
    
    if not os.path.exists(gpx_path):
        print(f"GPX file not found: {gpx_path}")
        return None
    
    # Parse GPX to get points
    try:
        import xml.etree.ElementTree as ET
        
        tree = ET.parse(gpx_path)
        root = tree.getroot()
        
        ns = {'gpx': 'http://www.topografix.com/GPX/1/1'}
        
        points = []
        min_lat = float('inf')
        max_lat = float('-inf')
        min_lon = float('inf')
        max_lon = float('-inf')
        
        for trkpt in root.findall('.//gpx:trkpt', ns):
            lat = float(trkpt.get('lat'))
            lon = float(trkpt.get('lon'))
            points.append((lat, lon))
            
            min_lat = min(min_lat, lat)
            max_lat = max(max_lat, lat)
            min_lon = min(min_lon, lon)
            max_lon = max(max_lon, lon)
        
        if not points:
            return None
        
        # Create map centered on the track
        center_lat = (min_lat + max_lat) / 2
        center_lon = (min_lon + max_lon) / 2
        
        m = folium.Map(location=[center_lat, center_lon], zoom_start=13)
        
        # Add track line
        folium.PolyLine(
            points,
            color="blue",
            weight=3,
            opacity=0.8,
            popup=title or track["name"]
        ).add_to(m)
        
        # Fit bounds to the actual track points
        m.fit_bounds([[min_lat, min_lon], [max_lat, max_lon]])
        
        return m
        
    except Exception as e:
        print(f"Failed to create track map: {e}")
        st.error(f"Failed to create track map. GPX path: {gpx_path}")
        return None


def main():
    # Page configuration
    st.set_page_config(
        page_title="Track Management",
        page_icon="🗺️",
        layout="wide"
    )
    
    st.title("🗺️ Track Management")
    st.markdown("Manage your running routes and view statistics.")
    
    # Refresh button
    if st.button("🔄 Refresh Tracks"):
        st.rerun()
    
    # Load tracks
    tracks = load_tracks()
    
    if tracks.empty:
        st.info("No tracks yet. Assign tracks to your runs in the Run Explorer to create them.")
        return
    
    # Display tracks in a grid or list
    st.markdown("---")
    
    # Sort by name
    tracks = tracks.sort_values("name")
    
    # Display each track
    for _, track in tracks.iterrows():
        with st.expander(f"📍 {track['name']} (ID: {track['track_id']})", expanded=True):
            col1, col2 = st.columns([2, 1])
            
            with col1:
                # Track name with edit and delete
                col_name, col_actions = st.columns([3, 1])
                with col_name:
                    new_name = st.text_input(
                        "Name",
                        value=track["name"],
                        key=f"track_name_{track['track_id']}",
                        label_visibility="collapsed"
                    )
                with col_actions:
                    if st.button("🗑️", key=f"delete_{track['track_id']}", help="Delete track"):
                        # Safety confirmation
                        st.warning(f"⚠️ Are you sure you want to delete track '{track['name']}'? "
                                  f"This will also remove all {track['num_activities']} activity assignments!")
                        if st.button(f"✅ Yes, Delete Track {track['track_id']}", key=f"confirm_delete_{track['track_id']}"):
                            if delete_track(track["track_id"]):
                                st.success("Track deleted!")
                                st.rerun()
                    
                    if new_name != track["name"]:
                        if st.button("💾", key=f"save_{track['track_id']}", help="Save name"):
                            if update_track_name(track["track_id"], new_name):
                                st.success("✅ Name updated!")
                                st.rerun()
            
            with col2:
                # Map preview
                m = create_track_map(track, title=track["name"])
                if m:
                    st_folium(m, width="100%", height=300)
                else:
                    st.warning("No map available")
            
            # Track statistics
            st.markdown(f"**Activities:** {track['num_activities']} | **Created:** {track['created_at'].strftime('%Y-%m-%d')}")
        
        st.markdown("---")
    
    st.markdown("---")
    st.caption(f"Total tracks: {len(tracks)}")


if __name__ == "__main__":
    main()
