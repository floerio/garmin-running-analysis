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
    activity_meta = metadata[metadata["activity_id"] == activity_id]
    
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
        return None
    
    # Parse GPX to get points
    try:
        import xml.etree.ElementTree as ET
        
        tree = ET.parse(gpx_path)
        root = tree.getroot()
        
        ns = {'gpx': 'http://www.topografix.com/GPX/1/1'}
        
        points = []
        for trkpt in root.findall('.//gpx:trkpt', ns):
            lat = float(trkpt.get('lat'))
            lon = float(trkpt.get('lon'))
            points.append((lat, lon))
        
        if not points:
            return None
        
        # Create map
        center_lat = (track["min_lat"] + track["max_lat"]) / 2
        center_lon = (track["min_lon"] + track["max_lon"]) / 2
        
        m = folium.Map(location=[center_lat, center_lon], zoom_start=13)
        
        # Add track line
        folium.PolyLine(
            points,
            color="blue",
            weight=3,
            opacity=0.8,
            popup=title or track["name"]
        ).add_to(m)
        
        # Fit bounds
        m.fit_bounds([[track["min_lat"], track["min_lon"]], [track["max_lat"], track["max_lon"]]])
        
        return m
        
    except Exception as e:
        st.error(f"Failed to create track map: {e}")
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
        with st.expander(f"📍 {track['name']} (ID: {track['track_id']})", expanded=False):
            col1, col2 = st.columns([2, 1])
            
            with col1:
                # Track statistics
                st.markdown(f"**Activities:** {track['num_activities']}")
                st.markdown(f"**Created:** {track['created_at'].strftime('%Y-%m-%d')}")
                st.markdown(f"**Representative Activity:** {track['representative_activity_id']}")
                
                # Edit name
                new_name = st.text_input(
                    "Track name",
                    value=track["name"],
                    key=f"track_name_{track['track_id']}",
                    label_visibility="collapsed"
                )
                
                if new_name != track["name"]:
                    if st.button(f"Save", key=f"save_{track['track_id']}"):
                        if update_track_name(track["track_id"], new_name):
                            st.success("Track name updated!")
                            st.rerun()
                        else:
                            st.error("Failed to update track name")
            
            with col2:
                # Map preview
                m = create_track_map(track, title=track["name"])
                if m:
                    st_folium(m, width="100%", height=200)
                else:
                    st.warning("No map available")
    
    st.markdown("---")
    st.caption(f"Total tracks: {len(tracks)}")


if __name__ == "__main__":
    main()
