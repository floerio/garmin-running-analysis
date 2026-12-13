#!/usr/bin/env python3
"""
Data Sync Module - Fetches from Garmin Personal API and saves directly to Parquet.

This module handles all data synchronization from Garmin's Personal API to local
Parquet files. It supports both full rebuild and incremental sync modes.

Data types managed:
- Activities (main activity data)
- Splits (detailed split/lap data from splitDTOs)
- GPX files (downloaded and extracted from ZIP)
- GPX metadata (bounds, point count, etc.)
"""

import os
import logging
import hashlib
import time
import zipfile
import xml.etree.ElementTree as ET
import io
from datetime import datetime
from typing import List, Dict, Any, Optional, Callable
import pandas as pd

from src.garmin_personal_api_client import GarminPersonalApiWrapper

# Lazy import fitdecode to avoid dependency issues if not installed
try:
    import fitdecode
    FITDECODE_AVAILABLE = True
except ImportError:
    FITDECODE_AVAILABLE = False
    logger = logging.getLogger(__name__)
    logger.warning("fitdecode not available - split/lap data and GPX conversion will not work")

logger = logging.getLogger(__name__)


class DataSync:
    """
    Handles syncing all data types from Garmin Personal API to Parquet.
    
    The sync process:
    1. Fetches activity list from Personal API
    2. For each activity, fetches full detail (including splits)
    3. Transforms data to our standard format
    4. Saves directly to Parquet (primary storage)
    5. Optionally downloads and extracts GPX files
    
    Usage:
        sync = DataSync()
        sync.sync(rebuild=True)  # Full rebuild
        sync.sync(rebuild=False) # Incremental sync
        sync.close()
    """

    def __init__(self):
        """Initialize DataSync with default paths."""
        import os
        self.data_dir = os.getenv("DATA_DIR", "data/data_files")
        self.parquet_file = f"{self.data_dir}/data.parquet"
        self.splits_parquet_file = f"{self.data_dir}/splits.parquet"
        self.gpx_dir = f"{self.data_dir}/gpx_files"
        self.gpx_metadata_file = f"{self.data_dir}/gpx_metadata.parquet"

        self.api = GarminPersonalApiWrapper()

    # ==================== TRANSFORMATION FUNCTIONS ====================

    def _transform_activity(self, activity: Dict) -> Dict:
        """
        Transform Personal API activity to our standard format.
        
        Converts field names, units, and formats to match our existing schema.
        Handles both formats: direct from get_activities() or from get_activity_detail() with summaryDTO.
        
        Args:
            activity: Raw activity dictionary from Personal API
            
        Returns:
            Dictionary with standardized field names and units
        """
        # Extract summaryDTO if present (from get_activity_detail)
        summary = activity.get('summaryDTO', {})
        
        # Try to get startTimeLocal from summary first, then from top level
        start_time_str = summary.get('startTimeLocal', activity.get('startTimeLocal', ''))
        if start_time_str:
            try:
                start_time = datetime.fromisoformat(start_time_str.replace('Z', '+00:00'))
            except (ValueError, TypeError):
                start_time = datetime.now()
        else:
            start_time = datetime.now()

        # Calculate pace from speed (m/s)
        avg_speed = float(summary.get('averageSpeed', activity.get('averageSpeed', 0)))
        if avg_speed > 0:
            pace_sec_per_km = 1000 / avg_speed
            pace_min = int(pace_sec_per_km // 60)
            pace_sec = int(pace_sec_per_km % 60)
            avg_pace = f"{pace_min}:{pace_sec:02d}"
        else:
            avg_pace = "0:00"

        # Convert duration to HH:MM:SS
        duration_sec = float(summary.get('duration', activity.get('duration', 0)))
        hours = int(duration_sec // 3600)
        minutes = int((duration_sec % 3600) // 60)
        seconds = int(duration_sec % 60)
        duration = f"{hours}:{minutes:02d}:{seconds:02d}"

        # Stride length: cm -> m (Personal API returns centimeters)
        stride_length = float(summary.get('strideLength', activity.get('avgStrideLength', 0))) / 100

        # Handle activity type - can be dict or string
        activity_type_obj = activity.get('activityType', {})
        if isinstance(activity_type_obj, dict):
            activity_type_name = activity_type_obj.get('name', 'Running')
        else:
            activity_type_name = str(activity_type_obj) if activity_type_obj else 'Running'

        return {
            "activity_id": str(activity.get('activityId', '')),
            "Activity Type": activity_type_name,
            "Date": start_time.strftime('%Y-%m-%d %H:%M:%S'),
            "Title": str(activity.get('activityName', summary.get('activityName', 'Unknown'))),
            "Distance": float(summary.get('distance', activity.get('distance', 0.0))),  # meters
            "Time": duration,
            "Moving Time": duration,
            "Elapsed Time": duration,
            "Avg HR": int(summary.get('averageHR', activity.get('averageHR', 0))),
            "Max HR": int(summary.get('maxHR', activity.get('maxHR', 0))),
            "Avg Pace": avg_pace,
            "Avg Speed": avg_speed,  # m/s
            "Calories": int(summary.get('calories', activity.get('calories', 0))),
            "Steps": int(summary.get('steps', activity.get('steps', 0))),
            "Total Ascent": int(summary.get('elevationGain', activity.get('elevationGain', 0))),
            "Total Descent": int(summary.get('elevationLoss', activity.get('elevationLoss', 0))),
            "Avg Run Cadence": int(summary.get('averageRunCadence', activity.get('averageRunCadence', 0))),
            "Max Run Cadence": int(summary.get('maxRunCadence', activity.get('maxRunCadence', 0))),
            "Avg Stride Length": float(stride_length),
            "Min Elevation": int(summary.get('minElevation', activity.get('minElevation', 0))),
            "Max Elevation": int(summary.get('maxElevation', activity.get('maxElevation', 0))),
            "Training Stress Score": float(activity.get('trainingStressScore', summary.get('trainingEffect', 0))),
            "Body Battery Drain": int(summary.get('differenceBodyBattery', activity.get('differenceBodyBattery', 0))),
        }

    def _transform_split(self, split: Dict, activity_id: str) -> Dict:
        """
        Transform Personal API splitDTO to our standard format.
        
        Args:
            split: Raw splitDTO from Personal API
            activity_id: The parent activity ID
            
        Returns:
            Dictionary with standardized field names and units
        """
        return {
            "activity_id": str(activity_id),
            "split_number": int(split.get('splitNumber', 0)),
            "split_distance_m": float(split.get('distance', 0.0)),  # meters
            "split_time_s": float(split.get('duration', 0.0)),  # seconds
            "avg_hr": int(split.get('averageHR', 0)),
            "max_hr": int(split.get('maxHR', 0)),
            "start_time": str(split.get('startTimeGMT', '')),
            "end_time": str(split.get('endTimeGMT', '')),
            "avg_pace": float(split.get('averageSpeed', 0.0)),  # m/s
            "avg_cadence": int(split.get('avgRunCadence', 0)),
            "max_cadence": int(split.get('maxRunCadence', 0)),
            "avg_stride_length": float(split.get('avgStrideLength', 0) / 100),  # cm -> m
            "elevation_gain_m": float(split.get('elevationGain', 0.0)),
            "elevation_loss_m": float(split.get('elevationLoss', 0.0)),
            "calories": int(split.get('calories', 0)),
            "steps": int(split.get('steps', 0)),
            "lap_index": int(split.get('lapIndex', 0)),
            "intensity_type": str(split.get('intensityType', '')),
            "message_index": int(split.get('messageIndex', 0))
        }

    # ==================== HELPER FUNCTIONS ====================

    def _create_activity_hash(self, activity: Dict) -> str:
        """
        Create a unique hash for an activity to detect duplicates.
        Uses Date + Title + Activity Type to match the existing CSV-based logic.
        
        Args:
            activity: Activity dictionary from Personal API
            
        Returns:
            MD5 hash string
        """
        date_str = activity.get('startTimeLocal', '')
        if date_str:
            try:
                dt = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
                date_str = dt.strftime('%Y-%m-%d %H:%M:%S')
            except (ValueError, TypeError):
                date_str = date_str.replace('T', ' ').split('.')[0]

        name = activity.get('activityName', '')
        activity_type_obj = activity.get('activityType', {})
        if isinstance(activity_type_obj, dict):
            type_key = activity_type_obj.get('typeKey', '')
        else:
            type_key = str(activity_type_obj) if activity_type_obj else ''

        activity_data = f"{date_str}_{name}_{type_key}"
        return hashlib.md5(activity_data.encode()).hexdigest()

    def _find_missing_activities(self, garmin_activities: List[Dict]) -> List[Dict]:
        """
        Identify activities not already in local Parquet database.
        
        Args:
            garmin_activities: List of activities from Personal API
            
        Returns:
            List of activities that are not in local database
        """
        # If no existing data, all activities are missing
        if not os.path.exists(self.parquet_file):
            return garmin_activities

        # Load existing activities
        existing = pd.read_parquet(self.parquet_file)
        if existing.empty:
            return garmin_activities

        # Create set of existing hashes
        existing_hashes = set()
        for _, row in existing.iterrows():
            date = row.get('Date', '')
            title = row.get('Title', '')
            activity_type = row.get('Activity Type', '')
            existing_hashes.add(hashlib.md5(f"{date}_{title}_{activity_type}".encode()).hexdigest())

        # Filter to only missing activities
        return [a for a in garmin_activities if self._create_activity_hash(a) not in existing_hashes]

    def _convert_fit_to_gpx(self, fit_data: bytes) -> Optional[bytes]:
        """
        Convert FIT file data to GPX format.
        
        The Personal API only provides FIT files in ZIP archives, not GPX.
        This method converts the FIT data to GPX bytes using fitdecode.
        
        Args:
            fit_data: Raw bytes of the FIT file
            
        Returns:
            GPX data as bytes, or None if conversion fails
        """
        if not FITDECODE_AVAILABLE:
            logger.warning("fitdecode not available - cannot convert FIT to GPX")
            return None
        
        try:
            import io
            from datetime import datetime
            
            # Parse FIT file
            with fitdecode.FitReader(io.BytesIO(fit_data)) as fit:
                track_points = []
                
                for frame in fit:
                    if isinstance(frame, fitdecode.FitDataMessage):
                        if frame.name == 'record':
                            # Extract record data
                            record = {f.name: f.value for f in frame.fields}
                            
                            # Get position (in semicircles, convert to degrees)
                            lat = record.get('position_lat')
                            lon = record.get('position_long')
                            
                            if lat is not None and lon is not None:
                                lat_deg = float(lat) * 180.0 / (2**31)
                                lon_deg = float(lon) * 180.0 / (2**31)
                                
                                # Get timestamp
                                timestamp = record.get('timestamp')
                                if isinstance(timestamp, datetime):
                                    time_str = timestamp.strftime('%Y-%m-%dT%H:%M:%SZ')
                                else:
                                    time_str = None
                                
                                # Get elevation (meters) - try both enhanced_altitude and altitude
                                altitude = record.get('enhanced_altitude') or record.get('altitude')
                                
                                # Get heart rate
                                heart_rate = record.get('heart_rate')
                                
                                # Get cadence
                                cadence = record.get('cadence')
                                
                                # Get speed (m/s)
                                speed = record.get('speed')
                                
                                track_points.append({
                                    'lat': lat_deg,
                                    'lon': lon_deg,
                                    'time': time_str,
                                    'elevation': altitude,
                                    'heart_rate': heart_rate,
                                    'cadence': cadence,
                                    'speed': speed
                                })
            
            # Generate GPX XML
            if not track_points:
                logger.warning("No track points found in FIT file")
                return None
            
            gpx_xml = self._generate_gpx_xml(track_points)
            return gpx_xml.encode('utf-8')
            
        except Exception as e:
            logger.error(f"Failed to convert FIT to GPX: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return None

    def _generate_gpx_xml(self, track_points: List[Dict]) -> str:
        """
        Generate GPX XML from track points.
        
        Args:
            track_points: List of dicts with lat, lon, time, elevation, etc.
            
        Returns:
            GPX XML as string
        """
        xml_parts = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<gpx version="1.1" creator="garmin-running-analysis"',
            'xmlns="http://www.topografix.com/GPX/1/1"',
            'xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1"',
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"',
            'xsi:schemaLocation="http://www.topografix.com/GPX/1/1 http://www.topografix.com/GPX/1/1/gpx.xsd">',
            '<trk>',
            '<name>Activity Track</name>',
            '<trkseg>'
        ]
        
        for point in track_points:
            xml_parts.append(f'  <trkpt lat="{point["lat"]}" lon="{point["lon"]}">')
            
            if point.get('time'):
                xml_parts.append(f'    <time>{point["time"]}</time>')
            
            if point.get('elevation') is not None:
                xml_parts.append(f'    <ele>{point["elevation"]}</ele>')
            
            # Add Garmin extensions for heart rate, cadence, speed
            extensions = []
            if point.get('heart_rate') is not None:
                extensions.append(f'<gpxtpx:hr>{int(point["heart_rate"])}</gpxtpx:hr>')
            if point.get('cadence') is not None:
                extensions.append(f'<gpxtpx:cad>{int(point["cadence"])}</gpxtpx:cad>')
            if point.get('speed') is not None:
                extensions.append(f'<gpxtpx:speed>{point["speed"]}</gpxtpx:speed>')
            
            if extensions:
                xml_parts.append('    <extensions>')
                xml_parts.append('      <gpxtpx:TrackPointExtension>')
                for ext in extensions:
                    xml_parts.append(f'        {ext}')
                xml_parts.append('      </gpxtpx:TrackPointExtension>')
                xml_parts.append('    </extensions>')
            
            xml_parts.append('  </trkpt>')
        
        xml_parts.extend([
            '</trkseg>',
            '</trk>',
            '</gpx>'
        ])
        
        return '\n'.join(xml_parts)

    def _extract_splits_from_fit(self, fit_data: bytes, activity_id: str) -> List[Dict]:
        """
        Extract split data from FIT file bytes.
        
        The Personal API returns activities as ZIP files containing FIT files.
        FIT files contain detailed lap and split records that we need to extract.
        
        Args:
            fit_data: Raw bytes of the FIT file
            activity_id: The Garmin activity ID (for reference)
            
        Returns:
            List of split dictionaries in our standard format
        """
        if not FITDECODE_AVAILABLE:
            logger.warning("fitdecode not available - cannot extract splits from FIT")
            return []
            
        splits = []
        try:
            with fitdecode.FitReader(io.BytesIO(fit_data)) as fit:
                for frame in fit:
                    if isinstance(frame, fitdecode.FitDataMessage):
                        # We want both 'lap' and 'split' messages
                        if frame.name in ('lap', 'split'):
                            split_dict = {f.name: f.value for f in frame.fields}
                            splits.append(split_dict)
            
            logger.debug(f"Extracted {len(splits)} splits/laps from FIT for activity {activity_id}")
        except Exception as e:
            logger.error(f"Failed to parse FIT file for activity {activity_id}: {e}")
            import traceback
            logger.error(traceback.format_exc())
        
        return splits

    def _transform_fit_split(self, split: Dict, activity_id: str) -> Dict:
        """
        Transform a split from FIT format to our standard format.
        
        FIT files use different field names and units than our standard format.
        This method maps FIT fields to our expected columns.
        
        Args:
            split: Split dictionary from FIT file
            activity_id: The parent activity ID
            
        Returns:
            Dictionary with standardized field names and units
        """
        # Map FIT field names to our field names
        field_mapping = {
            'start_time': 'start_time',
            'end_time': 'end_time',
            'start_position_lat': 'start_lat',
            'start_position_long': 'start_lon',
            'end_position_lat': 'end_lat',
            'end_position_long': 'end_lon',
            'total_distance': 'split_distance_m',
            'total_elapsed_time': 'split_time_s',
            'total_timer_time': 'timer_time_s',
            'total_moving_time': 'moving_time_s',
            'avg_speed': 'avg_pace',  # m/s
            'max_speed': 'max_speed',
            'avg_heart_rate': 'avg_hr',
            'max_heart_rate': 'max_hr',
            'avg_running_cadence': 'avg_cadence',
            'max_running_cadence': 'max_cadence',
            'avg_stroke_distance': 'avg_stride_length',
            'avg_step_length': 'avg_stride_length',  # FIT uses avg_step_length (in mm)
            'total_ascent': 'elevation_gain_m',
            'total_descent': 'elevation_loss_m',
            'total_calories': 'calories',
            'total_strides': 'steps',
            'start_elevation': 'start_elevation',
            'message_index': 'message_index',
            'lap_trigger': 'lap_trigger',
            'intensity': 'intensity_type',
            'sport': 'sport',
            'sub_sport': 'sub_sport',
        }
        
        # Build result dictionary
        result = {"activity_id": str(activity_id)}
        
        # Add split number if available
        split_number = split.get('message_index')
        if split_number is not None:
            result["split_number"] = int(split_number) + 1  # 1-based index
        else:
            result["split_number"] = 0
        
        # Map fields
        for fit_name, our_name in field_mapping.items():
            value = split.get(fit_name)
            if value is not None:
                # Convert datetime to string
                if isinstance(value, datetime):
                    result[our_name] = value.strftime('%Y-%m-%dT%H:%M:%S')
                # Convert semicircles to degrees for lat/lon
                elif fit_name in ('start_position_lat', 'start_position_long', 
                                  'end_position_lat', 'end_position_long'):
                    # FIT stores lat/lon in semicircles (2^31 = 180 degrees)
                    result[our_name] = float(value) * 180.0 / (2**31)
                # Convert avg_step_length from mm to m
                elif fit_name == 'avg_step_length' and our_name == 'avg_stride_length':
                    # FIT stores step length in mm, we want meters
                    result[our_name] = float(value) / 1000.0
                elif isinstance(value, (int, float)):
                    result[our_name] = float(value) if our_name in ('split_distance_m', 'split_time_s', 
                                                                     'elevation_gain_m', 'elevation_loss_m', 'avg_stride_length') else int(value)
                else:
                    result[our_name] = str(value)
        
        # Add lap_index if not present (use message_index)
        if 'lap_index' not in result and 'message_index' in result:
            result['lap_index'] = result['split_number'] - 1
        
        # Calculate avg_pace in min/km if we have avg_speed in m/s
        if 'avg_pace' in result and result['avg_pace'] > 0:
            speed_mps = result['avg_pace']
            pace_min_per_km = 1000 / (speed_mps * 60)  # (m/s) -> (min/km)
            result['avg_pace'] = round(pace_min_per_km, 4)
        
        return result

    def _extract_gpx_from_zip(self, zip_path: str, gpx_path: str) -> bool:
        """
        Extract GPX file from downloaded ZIP archive.
        
        The Personal API returns activities as ZIP files containing FIT files (not GPX).
        This method:
        1. Extracts the FIT file from the ZIP
        2. Converts FIT to GPX using fit2gpx
        3. Saves the GPX file
        4. Cleans up the ZIP
        
        Args:
            zip_path: Path to the downloaded ZIP file
            gpx_path: Desired output path for the GPX file
            
        Returns:
            True if extraction and conversion succeeded, False otherwise
        """
        try:
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                # Find FIT file in the zip (Personal API only provides FIT, not GPX)
                fit_files = [f for f in zip_ref.namelist() if f.lower().endswith('.fit')]
                gpx_files = [f for f in zip_ref.namelist() if f.lower().endswith('.gpx')]
                
                if gpx_files:
                    # If there's a GPX file, use it directly
                    gpx_file_in_zip = gpx_files[0]
                    zip_ref.extract(gpx_file_in_zip, os.path.dirname(gpx_path))
                    extracted_path = os.path.join(os.path.dirname(gpx_path), gpx_file_in_zip)
                    if extracted_path != gpx_path:
                        os.rename(extracted_path, gpx_path)
                    logger.info(f"Extracted GPX directly from {zip_path}")
                    os.remove(zip_path)
                    return True
                elif fit_files:
                    # Personal API: Convert FIT to GPX
                    fit_file_in_zip = fit_files[0]
                    with zip_ref.open(fit_file_in_zip) as fit_file:
                        fit_data = fit_file.read()
                    
                    # Convert FIT to GPX
                    gpx_data = self._convert_fit_to_gpx(fit_data)
                    if gpx_data is None:
                        logger.error(f"Failed to convert FIT to GPX for {zip_path}")
                        return False
                    
                    # Save GPX
                    with open(gpx_path, 'wb') as gpx_file:
                        gpx_file.write(gpx_data)
                    
                    logger.info(f"Converted FIT to GPX and saved to {gpx_path}")
                    os.remove(zip_path)
                    return True
                else:
                    logger.warning(f"No GPX or FIT file found in {zip_path}")
                    return False
        except Exception as e:
            logger.error(f"Failed to extract GPX from {zip_path}: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return False

    def _update_gpx_metadata(self, activity_id: str, gpx_path: str):
        """
        Update GPX metadata Parquet file with bounds and stats.
        
        Args:
            activity_id: The Garmin activity ID
            gpx_path: Path to the GPX file
        """
        try:
            # Define XML namespace for GPX
            ns = {'gpx': 'http://www.topografix.com/GPX/1/1'}
            
            tree = ET.parse(gpx_path)
            root = tree.getroot()

            # Initialize bounds
            min_lat = min_lon = float('inf')
            max_lat = max_lon = float('-inf')
            num_points = 0

            # Find all track points
            for trkpt in root.findall('.//gpx:trkpt', ns):
                lat = float(trkpt.get('lat'))
                lon = float(trkpt.get('lon'))
                min_lat = min(min_lat, lat)
                max_lat = max(max_lat, lat)
                min_lon = min(min_lon, lon)
                max_lon = max(max_lon, lon)
                num_points += 1

            file_size = os.path.getsize(gpx_path)

            # Load existing metadata
            if os.path.exists(self.gpx_metadata_file):
                metadata_df = pd.read_parquet(self.gpx_metadata_file)
                # Remove existing entry for this activity
                metadata_df = metadata_df[metadata_df['activity_id'] != activity_id]
            else:
                metadata_df = pd.DataFrame(columns=[
                    "activity_id", "file_path", "min_lat", "max_lat",
                    "min_lon", "max_lon", "num_points", "file_size", "downloaded_at"
                ])

            # Add new entry
            new_entry = pd.DataFrame([{
                "activity_id": str(activity_id),
                "file_path": str(gpx_path),
                "min_lat": min_lat if min_lat != float('inf') else None,
                "max_lat": max_lat if max_lat != float('-inf') else None,
                "min_lon": min_lon if min_lon != float('inf') else None,
                "max_lon": max_lon if max_lon != float('-inf') else None,
                "num_points": num_points,
                "file_size": file_size,
                "downloaded_at": pd.Timestamp.now()
            }])

            # Combine and save
            metadata_df = pd.concat([metadata_df, new_entry], ignore_index=True)
            metadata_df.to_parquet(self.gpx_metadata_file, index=False)
            
            logger.debug(f"Updated GPX metadata for activity {activity_id}")

        except Exception as e:
            logger.error(f"Failed to update GPX metadata for {activity_id}: {e}")

    # ==================== MAIN SYNC METHOD ====================

    def sync(
        self,
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
        rebuild: bool = False,
        sync_gpx: bool = True,
        gpx_delay: float = 0.5,
        limit: Optional[int] = None
    ) -> bool:
        """
        Main sync method - fetches data from Personal API and saves to Parquet.
        
        This is the primary method for syncing data. It:
        1. Fetches all activities from Garmin
        2. For each activity, fetches full detail (including splits)
        3. Transforms data to our standard format
        4. Saves directly to Parquet files
        5. Optionally downloads and extracts GPX files
        
        Args:
            progress_callback: Optional function(current, total, message) for progress updates
            rebuild: If True, deletes existing data and reimports everything
            sync_gpx: If True, downloads GPX files for all activities
            gpx_delay: Delay in seconds between GPX downloads (to avoid rate limiting)
            
        Returns:
            True if sync succeeded, False otherwise
        """
        try:
            # Define total steps for progress reporting
            # Steps: 1=delete, 2=fetch, 3=determine, 4=process, 5=save, 6=gpx_download, 7=ensure_metadata
            total_steps = 7
            if rebuild:
                total_steps = 8  # Include delete step
            if not sync_gpx:
                total_steps -= 1  # Skip ensure_metadata step
            
            current_step = 0
            
            # Ensure directories exist
            os.makedirs(self.data_dir, exist_ok=True)
            os.makedirs(self.gpx_dir, exist_ok=True)

            # Step 1: Delete existing files if rebuilding
            if rebuild:
                current_step += 1
                for f in [self.parquet_file, self.splits_parquet_file, self.gpx_metadata_file]:
                    if os.path.exists(f):
                        os.remove(f)
                        logger.info(f"Deleted {f} for rebuild")
                
                # Also delete all GPX and ZIP files for a clean rebuild
                if os.path.exists(self.gpx_dir):
                    for filename in os.listdir(self.gpx_dir):
                        if filename.endswith('.gpx') or filename.endswith('.zip'):
                            file_path = os.path.join(self.gpx_dir, filename)
                            os.remove(file_path)
                            logger.info(f"Deleted {file_path} for rebuild")
                
                if progress_callback:
                    progress_callback(1, 1, f"Step {current_step}/{total_steps}: Deleted all existing data for clean rebuild")

            # Step 2: Fetch all activities
            current_step += 1
            if progress_callback:
                progress_callback(1, 1, f"Step {current_step}/{total_steps}: Fetching activities from Garmin Personal API...")

            # Use the provided limit, or default to 10000 (max)
            fetch_limit = limit if limit is not None else 10000
            garmin_activities = self.api.get_activities(limit=fetch_limit)
            total_activities = len(garmin_activities)

            if progress_callback:
                progress_callback(total_activities, total_activities, f"Step {current_step}/{total_steps}: Fetched {total_activities}/{total_activities} activities")

            # Step 3: Determine which activities to process
            current_step += 1
            if rebuild:
                activities_to_process = garmin_activities
            else:
                activities_to_process = self._find_missing_activities(garmin_activities)

            if not activities_to_process:
                if progress_callback:
                    progress_callback(1, 1, f"Step {current_step}/{total_steps}: No new activities to sync")
                return True

            if progress_callback:
                progress_callback(1, 1, f"Step {current_step}/{total_steps}: Found {len(activities_to_process)} activities to process")

            # Step 4: Process each activity
            current_step += 1
            activity_rows = []
            split_rows = []
            total_to_process = len(activities_to_process)

            for i, activity in enumerate(activities_to_process):
                activity_id = activity.get('activityId')
                if not activity_id:
                    logger.warning(f"Activity missing activityId: {activity}")
                    continue

                try:
                    # Get full activity detail
                    detail = self.api.get_activity_detail(activity_id)
                    
                    # Transform and collect activity data
                    activity_rows.append(self._transform_activity(detail))
                    
                    # Try to get splits from Personal API first
                    split_dtos = detail.get('splitDTOs', [])
                    if split_dtos:
                        # Use API splits if available
                        for split in split_dtos:
                            split_rows.append(self._transform_split(split, activity_id))
                    else:
                        # Extract splits from FIT file immediately
                        try:
                            zip_path = f"{self.gpx_dir}/{activity_id}.zip"
                            self.api.download_activity_zip(activity_id, zip_path)
                            
                            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                                fit_files = [f for f in zip_ref.namelist() if f.lower().endswith('.fit')]
                                if fit_files:
                                    with zip_ref.open(fit_files[0]) as fit_file:
                                        fit_data = fit_file.read()
                                    
                                    fit_splits = self._extract_splits_from_fit(fit_data, activity_id)
                                    for split in fit_splits:
                                        split_rows.append(self._transform_fit_split(split, activity_id))
                                    
                                    logger.debug(f"Extracted {len(fit_splits)} splits from FIT for {activity_id}")
                            
                            # Clean up
                            if os.path.exists(zip_path):
                                os.remove(zip_path)
                        except Exception as e:
                            logger.warning(f"Failed to extract splits from FIT for {activity_id}: {e}")

                except Exception as e:
                    logger.error(f"Failed to process activity {activity_id}: {e}")
                    import traceback
                    logger.error(traceback.format_exc())
                    continue
                
                # Update progress for activity processing
                if progress_callback and (i + 1) % 5 == 0:
                    progress_callback(i + 1, total_to_process, f"Step {current_step}/{total_steps}: Processing activities: {i + 1}/{total_to_process}")
                
                # Rate limiting delay
                if i < len(activities_to_process) - 1 and gpx_delay > 0:
                    time.sleep(gpx_delay)
            
            # Complete activity processing step
            if progress_callback:
                progress_callback(total_to_process, total_to_process, f"Step {current_step}/{total_steps}: Processing activities: {total_to_process}/{total_to_process}")

            # Step 4: Create DataFrames
            new_activities_df = pd.DataFrame(activity_rows)
            new_splits_df = pd.DataFrame(split_rows)

            if new_activities_df.empty:
                logger.warning("No activities to save")
                return False

            # Step 5: Merge with existing data for incremental sync
            if not rebuild:
                if os.path.exists(self.parquet_file):
                    existing_activities = pd.read_parquet(self.parquet_file)
                    # Remove duplicates based on activity_id
                    existing_ids = set(existing_activities['activity_id'].dropna().astype(str))
                    new_ids = set(new_activities_df['activity_id'].dropna().astype(str))
                    duplicates = new_ids & existing_ids
                    if duplicates:
                        new_activities_df = new_activities_df[
                            ~new_activities_df['activity_id'].astype(str).isin(duplicates)
                        ]
                    combined_activities = pd.concat([existing_activities, new_activities_df])
                else:
                    combined_activities = new_activities_df

                if os.path.exists(self.splits_parquet_file):
                    existing_splits = pd.read_parquet(self.splits_parquet_file)
                    combined_splits = pd.concat([existing_splits, new_splits_df])
                else:
                    combined_splits = new_splits_df
            else:
                combined_activities = new_activities_df
                combined_splits = new_splits_df

            # Step 5: Save to Parquet (PRIMARY STORAGE)
            current_step += 1
            combined_activities.to_parquet(self.parquet_file, index=False)
            logger.info(f"Saved {len(combined_activities)} activities to {self.parquet_file}")

            if not combined_splits.empty:
                combined_splits.to_parquet(self.splits_parquet_file, index=False)
                logger.info(f"Saved {len(combined_splits)} splits to {self.splits_parquet_file}")

            if progress_callback:
                progress_callback(1, 1, f"Step {current_step}/{total_steps}: Saved {len(combined_activities)} activities, {len(combined_splits)} splits")

            # Step 6: Download GPX files if needed
            # Splits are already extracted in the main loop above
            current_step += 1
            activities_to_download = set()
            activities_with_gpx = 0
            if sync_gpx:
                for activity in activities_to_process:
                    activity_id = activity.get('activityId')
                    if activity_id and not os.path.exists(f"{self.gpx_dir}/{activity_id}.gpx"):
                        activities_to_download.add(activity_id)
                    elif activity_id and os.path.exists(f"{self.gpx_dir}/{activity_id}.gpx"):
                        activities_with_gpx += 1
            
            if activities_to_download:
                total_gpx = len(activities_to_download)
                if progress_callback:
                    progress_callback(1, total_gpx, f"Step {current_step}/{total_steps}: Downloading ZIP files for {total_gpx} activities ({activities_with_gpx} already have GPX)")

                for i, activity_id in enumerate(activities_to_download):
                    gpx_path = f"{self.gpx_dir}/{activity_id}.gpx"
                    zip_path = f"{self.gpx_dir}/{activity_id}.zip"
                    
                    need_gpx = sync_gpx and not os.path.exists(gpx_path)
                    
                    if need_gpx:
                        try:
                            # Download as ZIP
                            self.api.download_activity_zip(activity_id, zip_path)
                            
                            # Process the ZIP: convert to GPX
                            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                                fit_files = [f for f in zip_ref.namelist() if f.lower().endswith('.fit')]
                                gpx_files = [f for f in zip_ref.namelist() if f.lower().endswith('.gpx')]
                                
                                # Extract or convert GPX if needed
                                if need_gpx:
                                    if gpx_files:
                                        # Direct GPX file available
                                        gpx_file_in_zip = gpx_files[0]
                                        zip_ref.extract(gpx_file_in_zip, self.gpx_dir)
                                        extracted_path = os.path.join(self.gpx_dir, gpx_file_in_zip)
                                        if extracted_path != gpx_path:
                                            os.rename(extracted_path, gpx_path)
                                    elif fit_files:
                                        # Convert FIT to GPX
                                        with zip_ref.open(fit_files[0]) as fit_file:
                                            fit_data = fit_file.read()
                                        gpx_data = self._convert_fit_to_gpx(fit_data)
                                        if gpx_data:
                                            with open(gpx_path, 'wb') as gpx_file:
                                                gpx_file.write(gpx_data)
                                            logger.info(f"Converted FIT to GPX for activity {activity_id}")
                                        else:
                                            logger.error(f"Failed to convert FIT to GPX for activity {activity_id}")
                                    
                                    # Update metadata
                                    if os.path.exists(gpx_path):
                                        self._update_gpx_metadata(activity_id, gpx_path)
                            
                            # Clean up ZIP
                            if os.path.exists(zip_path):
                                os.remove(zip_path)
                                
                        except Exception as e:
                            logger.error(f"Failed to process ZIP for {activity_id}: {e}")
                            import traceback
                            logger.error(traceback.format_exc())
                    
                    # Update progress
                    if progress_callback and (i + 1) % 5 == 0:
                        progress_callback(i + 1, total_gpx, f"Step {current_step}/{total_steps}: Downloading GPX: {i + 1}/{total_gpx}")
                
                # Complete GPX download step
                if progress_callback:
                    progress_callback(total_gpx, total_gpx, f"Step {current_step}/{total_steps}: Downloaded GPX for {total_gpx}/{total_gpx} activities")
            else:
                # No GPX files to download
                if progress_callback:
                    if activities_with_gpx > 0:
                        progress_callback(1, 1, f"Step {current_step}/{total_steps}: All {activities_with_gpx} activities already have GPX files")
                    else:
                        progress_callback(1, 1, f"Step {current_step}/{total_steps}: No activities to process for GPX")

            # Step 7/8: Ensure all GPX files have metadata entries
            # This handles cases where GPX files exist but metadata is missing
            if sync_gpx:
                current_step += 1
                if progress_callback:
                    progress_callback(1, 1, f"Step {current_step}/{total_steps}: Ensuring all GPX files have metadata")
                self._ensure_all_gpx_have_metadata()

            # Final completion step
            current_step += 1
            if progress_callback:
                progress_callback(1, 1, f"Step {current_step}/{total_steps}: Sync completed successfully")

            logger.info(f"Sync completed: {len(combined_activities)} activities, {len(combined_splits)} splits")
            return True

        except Exception as e:
            logger.error(f"Sync failed: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return False

    def _ensure_all_gpx_have_metadata(self):
        """
        Scan the GPX directory and ensure all GPX files have metadata entries.
        This handles cases where GPX files exist but metadata is missing (e.g., from previous syncs).
        """
        import os
        import xml.etree.ElementTree as ET
        
        if not os.path.exists(self.gpx_dir):
            return
        
        # Load existing metadata
        if os.path.exists(self.gpx_metadata_file):
            metadata_df = pd.read_parquet(self.gpx_metadata_file)
        else:
            metadata_df = pd.DataFrame(columns=[
                "activity_id", "file_path", "min_lat", "max_lat",
                "min_lon", "max_lon", "num_points", "file_size", "downloaded_at"
            ])
        
        existing_ids = set(metadata_df["activity_id"].astype(str)) if not metadata_df.empty else set()
        
        # Scan all GPX files
        for filename in os.listdir(self.gpx_dir):
            if filename.endswith('.gpx'):
                activity_id = filename.replace('.gpx', '')
                if activity_id not in existing_ids:
                    gpx_path = os.path.join(self.gpx_dir, filename)
                    try:
                        tree = ET.parse(gpx_path)
                        root = tree.getroot()
                        ns = {'gpx': 'http://www.topografix.com/GPX/1/1'}
                        
                        min_lat = min_lon = float('inf')
                        max_lat = max_lon = float('-inf')
                        num_points = 0
                        
                        for trkpt in root.findall('.//gpx:trkpt', ns):
                            lat = float(trkpt.get('lat'))
                            lon = float(trkpt.get('lon'))
                            min_lat = min(min_lat, lat)
                            max_lat = max(max_lat, lat)
                            min_lon = min(min_lon, lon)
                            max_lon = max(max_lon, lon)
                            num_points += 1
                        
                        if num_points > 0:
                            file_size = os.path.getsize(gpx_path)
                            
                            new_entry = pd.DataFrame([{
                                "activity_id": activity_id,
                                "file_path": gpx_path,
                                "min_lat": min_lat,
                                "max_lat": max_lat,
                                "min_lon": min_lon,
                                "max_lon": max_lon,
                                "num_points": num_points,
                                "file_size": file_size,
                                "downloaded_at": pd.Timestamp.now()
                            }])
                            
                            metadata_df = pd.concat([metadata_df, new_entry], ignore_index=True)
                            logger.info(f"Added missing metadata for activity {activity_id}")
                        else:
                            logger.warning(f"GPX file {filename} has no track points")
                            
                    except Exception as e:
                        logger.error(f"Failed to parse GPX file {filename} for metadata: {e}")
        
        # Save updated metadata
        if not metadata_df.empty:
            metadata_df.to_parquet(self.gpx_metadata_file, index=False)
            logger.info(f"Saved metadata for {len(metadata_df)} GPX files")

    def close(self):
        """Clean up API client resources."""
        self.api.close()

    def __enter__(self):
        """Context manager support."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager support."""
        self.close()
        return False
