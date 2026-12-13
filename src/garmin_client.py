#!/usr/bin/env python3
"""
Pure Python Garmin Connect API Client.

This module implements Garmin Connect integration using Python libraries.
"""

import os
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
import pandas as pd
import hashlib
import shutil
from garminconnect import (
    Garmin,
    GarminConnectAuthenticationError,
    GarminConnectTooManyRequestsError,
    GarminConnectConnectionError,
)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class GarminPythonClient:
    """
    Pure Python client for Garmin Connect using garminconnect library.
    """
    
    def __init__(self):
        """Initialize client with credentials from environment."""
        self.email = os.getenv("GARMIN_EMAIL")
        self.password = os.getenv("GARMIN_PASSWORD")
        
        if not self.email or not self.password:
            raise ValueError("GARMIN_EMAIL and GARMIN_PASSWORD must be set in environment variables")
        
        self.garmin_client = None
        self.authenticated = False
        
        logger.info("Garmin Python client initialized")
    
    def _authenticate(self) -> bool:
        """Authenticate with Garmin Connect."""
        if self.authenticated:
            return True
            
        try:
            logger.info("Authenticating with Garmin Connect...")
            
            # Initialize Garmin client
            self.garmin_client = Garmin(self.email, self.password)
            
            # Login
            self.garmin_client.login()
            self.authenticated = True
            
            logger.info("✅ Authentication successful")
            return True
            
        except GarminConnectAuthenticationError as e:
            logger.error(f"Authentication failed: {e}")
            return False
        except GarminConnectTooManyRequestsError as e:
            logger.error(f"Too many requests: {e}")
            return False
        except GarminConnectConnectionError as e:
            logger.error(f"Connection error: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected authentication error: {e}")
            return False
    
    def get_activities(self, limit: int = 10000) -> List[Dict[str, Any]]:
        """Fetch activities from Garmin Connect with pagination.
        
        Note: Garmin Connect API returns activities in reverse chronological order
        (newest first). We need to fetch enough to get all historical activities.
        """
        logger.info(f"Fetching up to {limit} activities from Garmin...")
        
        # Authenticate if needed
        if not self._authenticate():
            logger.error("Failed to authenticate with Garmin")
            return []
        
        try:
            # Fetch activities with pagination
            all_activities = []
            batch_size = 100  # Garmin API seems to work best with 100
            start = 0
            consecutive_empty_batches = 0
            max_consecutive_empty = 3  # Safety limit for empty batches
            
            while start < limit and consecutive_empty_batches < max_consecutive_empty:
                logger.debug(f"Fetching batch: start={start}, batch_size={batch_size}")
                batch = self.garmin_client.get_activities(start, batch_size)
                
                if not batch or len(batch) == 0:
                    consecutive_empty_batches += 1
                    logger.debug(f"Empty batch received, consecutive empty: {consecutive_empty_batches}")
                    # Try a larger batch size in case there's an issue
                    if consecutive_empty_batches == 1:
                        batch_size = 200  # Try larger batch
                        continue
                    break
                
                consecutive_empty_batches = 0  # Reset counter on successful fetch
                all_activities.extend(batch)
                start += batch_size
                
                # Log progress every 10 batches
                if start % (batch_size * 10) == 0:
                    logger.info(f"Progress: fetched {len(all_activities)} activities so far...")
                
                # Stop if we got fewer activities than requested (likely end of results)
                # But continue for a few more batches to be sure we have all activities
                if len(batch) < batch_size:
                    # Continue for a few more batches to ensure we get all activities
                    # This handles cases where there are gaps in activity IDs
                    consecutive_empty_batches += 1
                    if consecutive_empty_batches >= 2:
                        break
            
            logger.info(f"Fetched {len(all_activities)} activities from Garmin")
            
            # Log date range and debug info for fetched activities
            if all_activities:
                dates = []
                sep_2026_activities = []
                parsing_errors = []
                
                for i, activity in enumerate(all_activities[:10]):  # Check first 10 for debugging
                    start_time_local = activity.get('startTimeLocal')
                    start_time_gmt = activity.get('startTimeGMT')
                    activity_name = activity.get('activityName', 'Unknown')
                    
                    try:
                        # Try to parse the date
                        date_str = None
                        if start_time_local:
                            if 'T' in start_time_local:
                                date_str = start_time_local.split('T')[0]
                            elif ' ' in start_time_local:
                                date_str = start_time_local.split(' ')[0]
                            else:
                                date_str = start_time_local
                        elif start_time_gmt:
                            if 'T' in start_time_gmt:
                                date_str = start_time_gmt.split('T')[0]
                            elif ' ' in start_time_gmt:
                                date_str = start_time_gmt.split(' ')[0]
                            else:
                                date_str = start_time_gmt
                        
                        if date_str:
                            dates.append(date_str)
                            # Check for September 2026
                            if date_str.startswith('2026-09'):
                                sep_2026_activities.append(f"Activity {i}: {activity_name} at {start_time_local}")
                            
                    except Exception as e:
                        parsing_errors.append(f"Activity {i} ({activity_name}): {str(e)}")
                
                if dates:
                    dates.sort()
                    logger.info(f"Activity date range: {dates[0]} to {dates[-1]}")
                    logger.info(f"Total unique dates: {len(set(dates))}")
                    
                    # Check for 2026 activities
                    recent_dates = [d for d in dates if d.startswith('2026')]
                    if recent_dates:
                        logger.info(f"Found {len(recent_dates)} activities from 2026")
                        sep_2026_count = len([d for d in recent_dates if d.startswith('2026-09')])
                        logger.info(f"Found {sep_2026_count} activities from September 2026")
                    else:
                        logger.warning("⚠️ No activities from 2026 found in date parsing")
                
                if sep_2026_activities:
                    logger.info(f"September 2026 activities found: {len(sep_2026_activities)}")
                    for activity in sep_2026_activities[:3]:  # Log first 3
                        logger.info(f"  {activity}")
                else:
                    logger.warning("⚠️ No September 2026 activities found - checking if they exist in raw data...")
                    # Check raw activity data for September 2026
                    for i, activity in enumerate(all_activities):
                        start_time_local = activity.get('startTimeLocal', '')
                        start_time_gmt = activity.get('startTimeGMT', '')
                        activity_name = activity.get('activityName', 'Unknown')
                        
                        if '2026' in str(start_time_local) or '2026' in str(start_time_gmt):
                            logger.info(f"Found 2026 activity at index {i}: {activity_name} - Local: {start_time_local}, GMT: {start_time_gmt}")
                
                if parsing_errors:
                    logger.warning(f"Date parsing errors: {len(parsing_errors)}")
                    for error in parsing_errors[:3]:  # Log first 3 errors
                        logger.warning(f"  {error}")
                
                # Log total activities by year
                years = {}
                for date_str in dates:
                    if '-' in date_str:
                        year = date_str.split('-')[0]
                        years[year] = years.get(year, 0) + 1
                if years:
                    logger.info(f"Activities by year: {dict(sorted(years.items()))}")
            
            # Convert to our expected format
            formatted_activities = []
            for activity in all_activities:
                formatted_activity = {
                    "activityId": activity.get('activityId', ''),
                    "activityName": activity.get('activityName', 'Unknown Activity'),
                    "activityType": {
                        "typeKey": activity.get('activityType', {}).get('typeKey', 'running'),
                        "name": activity.get('activityType', {}).get('type', 'Running')
                    },
                    "startTimeLocal": activity.get('startTimeLocal', ''),
                    "startTimeGMT": activity.get('startTimeGMT', ''),
                    "duration": activity.get('duration', 0.0),
                    "distance": activity.get('distance', 0.0),
                    "averageHR": activity.get('averageHR', 0),
                    "maxHR": activity.get('maxHR', 0),
                    "averageSpeed": activity.get('averageSpeed', 0.0),
                    "calories": activity.get('calories', 0),
                    "steps": activity.get('steps', 0),
                    "elevationGain": activity.get('elevationGain', 0.0),
                    "elevationLoss": activity.get('elevationLoss', 0.0),
                    "avgRunCadence": activity.get('avgRunCadence', 0),
                    "maxRunCadence": activity.get('maxRunCadence', 0),
                    "avgStrideLength": activity.get('avgStrideLength', 0.0),
                    "trainingStressScore": activity.get('trainingStressScore', 0.0),
                    "bodyBatteryDrain": activity.get('bodyBatteryDrain', 0),
                    "minElevation": activity.get('minElevation', 0),
                    "maxElevation": activity.get('maxElevation', 0)
                }
                formatted_activities.append(formatted_activity)
            
            logger.info(f"✅ Formatted {len(formatted_activities)} activities")
            return formatted_activities
            
        except Exception as e:
            logger.error(f"Failed to fetch activities: {e}")
            return []
    
    def get_activity_counts_by_type(self, max_total: int = 10000) -> Dict[str, int]:
        """Get count of activities grouped by type from Garmin Connect."""
        logger.info(f"Fetching activity counts by type from Garmin...")
        
        # Authenticate if needed
        if not self._authenticate():
            logger.error("Failed to authenticate with Garmin")
            return {}
        
        try:
            # Fetch raw activities from Garmin API (not formatted yet)
            # We need the raw data for counting by type
            all_activities = []
            batch_size = 100
            start = 0
            consecutive_empty_batches = 0
            max_consecutive_empty = 3
            
            while start < max_total and consecutive_empty_batches < max_consecutive_empty:
                batch = self.garmin_client.get_activities(start, batch_size)
                if not batch or len(batch) == 0:
                    consecutive_empty_batches += 1
                    if consecutive_empty_batches >= max_consecutive_empty:
                        break
                    continue
                
                consecutive_empty_batches = 0
                all_activities.extend(batch)
                start += batch_size
                
                if len(batch) < batch_size:
                    consecutive_empty_batches += 1
            
            logger.info(f"Fetched {len(all_activities)} total activities from Garmin")
            
            if not all_activities:
                logger.warning("No activities fetched from Garmin")
                return {}
            
            # Count activities by type from raw data
            type_counts = {}
            for activity in all_activities:
                # Extract activity type - handle different possible structures
                activity_type = self._extract_activity_type(activity)
                type_counts[activity_type] = type_counts.get(activity_type, 0) + 1
            
            logger.info(f"✅ Activity counts by type: {type_counts}")
            return type_counts
            
        except Exception as e:
            logger.error(f"Failed to fetch activity counts: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return {}
    
    def _extract_activity_type(self, activity: Dict[str, Any]) -> str:
        """Extract activity type from Garmin activity data."""
        # Method 1: activityType as dict with 'type' key
        if isinstance(activity.get('activityType'), dict):
            activity_type = activity['activityType'].get('type')
            if activity_type:
                return activity_type
            # Try typeKey as fallback
            activity_type = activity['activityType'].get('typeKey')
            if activity_type:
                return activity_type
        
        # Method 2: activityType as string
        if isinstance(activity.get('activityType'), str):
            return activity['activityType']
        
        # Method 3: direct type field
        if activity.get('type'):
            return activity.get('type')
        
        # Method 4: Try to infer from activity name
        activity_name = activity.get('activityName', '').lower()
        if 'run' in activity_name:
            return 'Running'
        elif 'cycle' in activity_name or 'bike' in activity_name:
            return 'Cycling'
        elif 'walk' in activity_name:
            return 'Walking'
        elif 'swim' in activity_name:
            return 'Swimming'
        elif 'hike' in activity_name:
            return 'Hiking'
        
        # Default fallback
        return 'Unknown'
    
    def _fix_numeric_value(self, value) -> float:
        """Fix numeric values that might have comma decimal separators."""
        if value is None:
            return 0.0
        value_str = str(value)
        if ',' in value_str and '.' not in value_str:
            value_str = value_str.replace(',', '.')
        try:
            return float(value_str)
        except (ValueError, TypeError):
            return 0.0
    
    def _fix_integer_value(self, value) -> int:
        """Fix integer values that might be strings or have formatting issues."""
        if value is None:
            return 0
        value_str = str(value)
        value_str = value_str.replace(',', '')
        try:
            return int(float(value_str))
        except (ValueError, TypeError):
            return 0
    
    def get_splits_for_activity(self, activity_id: str) -> List[Dict[str, Any]]:
        """Fetch split data for a specific activity from Garmin Connect.
        
        Returns a list of split dictionaries with detailed information.
        """
        if not self._authenticate():
            logger.error("Failed to authenticate with Garmin")
            return []
        
        try:
            # Get splits from Garmin
            splits_data = self.garmin_client.get_activity_splits(activity_id)
            
            if not splits_data:
                logger.debug(f"No splits found for activity {activity_id}")
                return []
            
            # Handle the response format from Garmin API
            # The API returns a dict with 'lapDTOs' containing the actual splits
            if isinstance(splits_data, dict):
                # Extract the actual splits from lapDTOs
                raw_splits = splits_data.get('lapDTOs', [])
                if not raw_splits:
                    logger.debug(f"No lapDTOs found in splits data for activity {activity_id}")
                    return []
            elif isinstance(splits_data, list):
                # Fallback for if the API returns a list directly
                raw_splits = splits_data
            else:
                logger.warning(f"Unexpected splits data type: {type(splits_data)}")
                return []
            
            # Format splits into our expected structure
            formatted_splits = []
            
            for i, split in enumerate(raw_splits):
                # Handle case where split is a string (shouldn't happen, but just in case)
                if isinstance(split, str):
                    logger.warning(f"Split {i} is a string, not a dict: {split[:100]}")
                    continue
                
                # Handle case where split is a dict (expected)
                if isinstance(split, dict):
                    # Calculate end_time from start_time + duration
                    start_time_gmt = split.get('startTimeGMT', '')
                    duration_s = self._fix_numeric_value(split.get('duration', 0.0))
                    
                    # Try to use endTimeGMT if available, otherwise calculate
                    end_time_gmt = split.get('endTimeGMT', '')
                    if end_time_gmt:
                        # Use the provided end time
                        end_time = end_time_gmt
                    elif start_time_gmt and duration_s > 0:
                        # Calculate end_time from start_time + duration
                        try:
                            # Parse startTimeGMT (milliseconds since epoch)
                            start_dt = datetime.fromtimestamp(float(start_time_gmt) / 1000)
                            end_dt = start_dt + timedelta(seconds=duration_s)
                            end_time = end_dt.strftime("%Y-%m-%dT%H:%M:%S.0")
                        except (ValueError, TypeError):
                            end_time = ""
                    else:
                        end_time = ""
                    
                    formatted_split = {
                        "split_number": i + 1,
                        "split_distance_m": self._fix_numeric_value(split.get('distance', 0.0)),
                        "split_time_s": duration_s,
                        "avg_hr": self._fix_integer_value(split.get('averageHR', 0)),
                        "max_hr": self._fix_integer_value(split.get('maxHR', 0)),
                        "start_time": start_time_gmt,
                        "end_time": end_time,
                        "avg_pace": self._fix_numeric_value(split.get('averageSpeed', 0.0)),
                        "avg_cadence": self._fix_integer_value(split.get('averageRunCadence', 0)),
                        "max_cadence": self._fix_integer_value(split.get('maxRunCadence', 0)),
                        "avg_stride_length": self._fix_numeric_value(split.get('strideLength', 0.0)),
                        "elevation_gain_m": self._fix_numeric_value(split.get('elevationGain', 0.0)),
                        "elevation_loss_m": self._fix_numeric_value(split.get('elevationLoss', 0.0)),
                        "calories": self._fix_integer_value(split.get('calories', 0)),
                        "steps": self._fix_integer_value(split.get('steps', 0)),
                        "lap_index": split.get('lapIndex', i),
                        "intensity_type": split.get('intensityType', ''),
                        "message_index": split.get('messageIndex', i)
                    }
                    formatted_splits.append(formatted_split)
                else:
                    logger.warning(f"Split {i} has unexpected type: {type(split)}")
                    continue
            
            logger.debug(f"Formatted {len(formatted_splits)} splits for activity {activity_id}")
            return formatted_splits
            
        except Exception as e:
            logger.error(f"Failed to fetch splits for activity {activity_id}: {e}")
            return []
    
    def get_activity_details(self, activity_id: str) -> Dict[str, Any]:
        """Fetch detailed activity information including splits and other metrics."""
        if not self._authenticate():
            logger.error("Failed to authenticate with Garmin")
            return {}
        
        try:
            # Get detailed activity data
            details = self.garmin_client.get_activity_details(activity_id)
            return details if details else {}
        except Exception as e:
            logger.error(f"Failed to fetch details for activity {activity_id}: {e}")
            return {}

    def download_gpx(self, activity_id: int, output_path: str) -> bool:
        """Download GPX file for a specific activity.
        
        Args:
            activity_id: The Garmin activity ID
            output_path: Path where to save the GPX file
            
        Returns:
            True if download succeeded, False otherwise
        """
        if not self._authenticate():
            logger.error("Failed to authenticate with Garmin Connect. Check GARMIN_EMAIL and GARMIN_PASSWORD environment variables.")
            return False
        
        try:
            logger.info(f"Downloading GPX for activity {activity_id}...")
            
            # Download GPX file using download_activity with GPX format
            gpx_data = self.garmin_client.download_activity(
                str(activity_id),
                self.garmin_client.ActivityDownloadFormat.GPX
            )
            
            if not gpx_data:
                logger.error(f"No GPX data returned for activity {activity_id}. Activity may not have GPS data.")
                return False
            
            # Ensure output directory exists
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            
            # Save to file
            with open(output_path, 'wb') as f:
                f.write(gpx_data)
            
            logger.info(f"✅ GPX saved to {output_path}")
            return True
            
        except GarminConnectAuthenticationError as e:
            logger.error(f"Garmin authentication error for activity {activity_id}: {e}")
            return False
        except GarminConnectTooManyRequestsError as e:
            logger.error(f"Garmin rate limit exceeded for activity {activity_id}: {e}")
            return False
        except Exception as e:
            logger.error(f"Failed to download GPX for activity {activity_id}: {type(e).__name__}: {e}")
            return False


class ActivitySync:
    """Same ActivitySync class as before - handles CSV synchronization"""
    
    def __init__(self, garmin_client: GarminPythonClient):
        self.client = garmin_client
        self.data_dir = "data/data_files"
        self.csv_file = f"{self.data_dir}/data.csv"
        self.splits_file = f"{self.data_dir}/splits.csv"
        self.backup_file = f"backups/data_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        self.gpx_dir = "data/data_files/gpx_files"
        self.gpx_metadata_file = f"{self.data_dir}/gpx_metadata.parquet"
    
    def _create_activity_hash(self, activity: Dict[str, Any]) -> str:
        """Create a unique hash for an activity to detect duplicates."""
        # Use Date+Title+Activity Type to match what we can create from CSV data
        # This ensures consistent hash creation for both new and existing activities
        start_time_str = activity.get('startTimeLocal', '')
        if start_time_str:
            try:
                # Convert to the same format as in CSV
                start_time = datetime.fromisoformat(start_time_str.replace('Z', '+00:00'))
                date_str = start_time.strftime('%Y-%m-%d %H:%M:%S')
            except (ValueError, TypeError):
                # Fallback for problematic date formats
                date_str = start_time_str.replace('T', ' ').replace('Z', '').split('.')[0]
        else:
            date_str = ''
        
        activity_name = activity.get('activityName', '')
        activity_type = activity.get('activityType', {}).get('name', '') if isinstance(activity.get('activityType'), dict) else activity.get('activityType', '')
        
        activity_data = f"{date_str}_{activity_name}_{activity_type}"
        return hashlib.md5(activity_data.encode()).hexdigest()
    
    def _fix_numeric_value(self, value) -> float:
        """Fix numeric values that might have comma decimal separators."""
        if value is None:
            return 0.0
        
        # Convert to string if it's not already
        value_str = str(value)
        
        # Replace comma with dot for decimal separator
        if ',' in value_str and '.' not in value_str:
            # This looks like a European decimal format (e.g., "14,2" -> 14.2)
            value_str = value_str.replace(',', '.')
        
        try:
            return float(value_str)
        except (ValueError, TypeError):
            return 0.0
    
    def _fix_integer_value(self, value) -> int:
        """Fix integer values that might be strings or have formatting issues."""
        if value is None:
            return 0
        
        # Convert to string if it's not already
        value_str = str(value)
        
        # Remove any comma decimal separators (shouldn't be in integers, but just in case)
        value_str = value_str.replace(',', '')
        
        try:
            return int(float(value_str))  # Convert via float to handle decimal strings
        except (ValueError, TypeError):
            return 0
    
    def _convert_activity_to_csv_row(self, activity: Dict[str, Any]) -> Dict[str, Any]:
        """Convert Garmin activity data to our CSV format."""
        start_time_str = activity.get('startTimeLocal', '')
        if start_time_str:
            start_time = datetime.fromisoformat(start_time_str.replace('Z', '+00:00'))
        else:
            start_time = datetime.now()
        
        # Calculate pace from speed
        avg_pace = "0:00"
        average_speed = self._fix_numeric_value(activity.get('averageSpeed', 0))
        if average_speed > 0:
            pace_seconds_per_km = 1000 / average_speed
            pace_minutes = int(pace_seconds_per_km // 60)
            pace_seconds = int(pace_seconds_per_km % 60)
            avg_pace = f"{pace_minutes}:{pace_seconds:02d}"
        
        # Convert duration
        duration_seconds = self._fix_numeric_value(activity.get('duration', 0))
        duration_hours = int(duration_seconds // 3600)
        duration_minutes = int((duration_seconds % 3600) // 60)
        duration_seconds_remainder = int(duration_seconds % 60)
        duration = f"{duration_hours}:{duration_minutes:02d}:{duration_seconds_remainder:02d}"
        
        return {
            "Activity Type": activity.get('activityType', {}).get('name', 'Running'),
            "Date": start_time.strftime('%Y-%m-%d %H:%M:%S'),
            "Title": activity.get('activityName', 'Unknown Activity'),
            "Distance": self._fix_numeric_value(activity.get('distance', 0.0)),
            "Time": duration,
            "Avg HR": self._fix_integer_value(activity.get('averageHR', 0)),
            "Max HR": self._fix_integer_value(activity.get('maxHR', 0)),
            "Avg Pace": avg_pace,
            "Calories": self._fix_integer_value(activity.get('calories', 0)),
            "Steps": self._fix_integer_value(activity.get('steps', 0)),
            "Total Ascent": self._fix_integer_value(activity.get('elevationGain', 0)),
            "Total Descent": self._fix_integer_value(activity.get('elevationLoss', 0)),
            "Avg Run Cadence": self._fix_integer_value(activity.get('avgRunCadence', 0)),
            "Max Run Cadence": self._fix_integer_value(activity.get('maxRunCadence', 0)),
            "Avg Stride Length": self._fix_numeric_value(activity.get('avgStrideLength', 0.0)),
            "Training Stress Score": self._fix_numeric_value(activity.get('trainingStressScore', 0.0)),
            "Body Battery Drain": self._fix_integer_value(activity.get('bodyBatteryDrain', 0)),
            "Moving Time": duration,
            "Elapsed Time": duration,
            "Min Elevation": self._fix_integer_value(activity.get('minElevation', 0)),
            "Max Elevation": self._fix_integer_value(activity.get('maxElevation', 0))
        }
    
    def _load_existing_activities(self) -> pd.DataFrame:
        """Load existing activities from CSV."""
        try:
            # Ensure data directory exists
            os.makedirs(self.data_dir, exist_ok=True)
            
            if os.path.exists(self.csv_file):
                # Read CSV - use default decimal separator (dot)
                # The CSV is saved with dot separator, so read with default
                df = pd.read_csv(self.csv_file)
                
                # Create hash using the same logic as for new activities
                # Since we don't have activityId in CSV, we'll use Date+Title+Activity Type
                # This should be unique enough for duplicate detection
                df['activity_hash'] = df.apply(
                    lambda row: hashlib.md5(f"{row['Date']}_{row['Title']}_{row['Activity Type']}".encode()).hexdigest(),
                    axis=1
                )
                return df
            return pd.DataFrame()
        except Exception as e:
            logger.error(f"Failed to load existing activities: {e}")
            return pd.DataFrame()
    
    def _find_new_activities(self, garmin_activities: List[Dict[str, Any]], existing_df: pd.DataFrame) -> List[Dict[str, Any]]:
        """Find activities that don't exist in our local data."""
        new_activities = []
        sep_2026_skipped = 0
        sep_2026_added = 0
        
        for activity in garmin_activities:
            activity_hash = self._create_activity_hash(activity)
            exists = existing_df['activity_hash'].isin([activity_hash]).any() if not existing_df.empty else False
            
            # Debug: Check for September 2026 activities
            start_time = activity.get('startTimeLocal', '') or activity.get('startTimeGMT', '')
            if '2026-09' in str(start_time):
                if exists:
                    sep_2026_skipped += 1
                    logger.debug(f"Skipped Sep 2026 activity as duplicate: {activity.get('activityName')} at {start_time}")
                else:
                    sep_2026_added += 1
                    logger.debug(f"Added Sep 2026 activity: {activity.get('activityName')} at {start_time}")
            
            if not exists:
                new_activities.append(activity)
        
        if sep_2026_skipped > 0:
            logger.warning(f"⚠️ Skipped {sep_2026_skipped} September 2026 activities as duplicates")
        if sep_2026_added > 0:
            logger.info(f"✅ Added {sep_2026_added} September 2026 activities")
        
        return new_activities
    
    def sync_activities(self, progress_callback=None) -> bool:
        """Sync activities from Garmin to local CSV.
        
        Args:
            progress_callback: Optional function to call with progress updates.
                              Function should accept (current, total, message) parameters.
        """
        try:
            logger.info("Starting activity sync...")
            
            # Backup
            if os.path.exists(self.csv_file):
                # Create backups directory if it doesn't exist
                os.makedirs(os.path.dirname(self.backup_file), exist_ok=True)
                shutil.copy2(self.csv_file, self.backup_file)
                logger.info(f"Created backup: {self.backup_file}")
                if progress_callback:
                    progress_callback(10, 100, "Backup created")
            
            # Load existing
            existing_df = self._load_existing_activities()
            logger.info(f"Loaded {len(existing_df)} existing activities")
            if progress_callback:
                progress_callback(20, 100, f"Loaded {len(existing_df)} existing activities")
            
            # Fetch ALL activities from Garmin (not just the default 20)
            if progress_callback:
                progress_callback(30, 100, "Fetching activities from Garmin...")
            garmin_activities = self.client.get_activities(limit=10000)
            if not garmin_activities:
                logger.warning("No activities fetched from Garmin")
                if progress_callback:
                    progress_callback(0, 100, "No activities fetched from Garmin")
                return False
            
            if progress_callback:
                progress_callback(50, 100, f"Fetched {len(garmin_activities)} activities from Garmin")
            
            # Find new
            new_activities = self._find_new_activities(garmin_activities, existing_df)
            logger.info(f"Found {len(new_activities)} new activities")
            
            if progress_callback:
                progress_callback(60, 100, f"Found {len(new_activities)} new activities")
            
            if not new_activities:
                logger.info("No new activities to sync")
                if progress_callback:
                    progress_callback(100, 100, "No new activities to sync")
                return True
            
            # Convert and save
            if progress_callback:
                progress_callback(70, 100, f"Converting {len(new_activities)} new activities...")
            new_rows = [self._convert_activity_to_csv_row(activity) for activity in new_activities]
            
            if not existing_df.empty:
                existing_df = existing_df.drop('activity_hash', axis=1)
                combined_df = pd.concat([existing_df, pd.DataFrame(new_rows)], ignore_index=True)
            else:
                combined_df = pd.DataFrame(new_rows)
            
            combined_df.to_csv(self.csv_file, index=False)
            logger.info(f"Successfully synced {len(new_activities)} activities to {self.csv_file}")
            
            if progress_callback:
                progress_callback(100, 100, f"Successfully synced {len(new_activities)} activities")
            
            return True
            
        except Exception as e:
            logger.error(f"Sync failed: {e}")
            return False
    
    def sync_activities_with_splits(self, progress_callback=None, rebuild: bool = False, sync_gpx: bool = False, gpx_delay: float = 1.0) -> bool:
        """Sync activities from Garmin to local CSV including split data.
        
        This method creates two files:
        - activities.csv: Main activity data with activity_id column
        - splits.csv: Split data for each activity
        Optionally downloads GPX files for all activities.
        
        Args:
            progress_callback: Optional function to call with progress updates.
            rebuild: If True, delete existing data and do complete refresh.
                    If False, only sync new activities that don't exist.
            sync_gpx: If True, also download GPX files for all activities (default: False).
            gpx_delay: Delay in seconds between GPX downloads to avoid rate limiting (default: 1.0).
        """
        try:
            logger.info(f"Starting activity sync with splits (rebuild={rebuild})...")
            
            # Ensure data directory exists
            os.makedirs(self.data_dir, exist_ok=True)
            
            # If rebuild, delete existing files
            if rebuild:
                for file_path in [self.csv_file, self.splits_file, "data/data_files/data.parquet", "data/data_files/splits.parquet"]:
                    if os.path.exists(file_path):
                        os.remove(file_path)
                        logger.info(f"Deleted {file_path} for rebuild")
            
            # Load existing activities (for incremental sync)
            existing_df = self._load_existing_activities() if not rebuild else pd.DataFrame()
            logger.info(f"Loaded {len(existing_df)} existing activities")
            
            # Fetch ALL activities from Garmin
            if progress_callback:
                progress_callback("Fetching activities from Garmin...")
            garmin_activities = self.client.get_activities(limit=10000)
            
            if not garmin_activities:
                logger.warning("No activities fetched from Garmin")
                if progress_callback:
                    progress_callback("No activities fetched from Garmin")
                return False
            
            total_activities = len(garmin_activities)
            if progress_callback:
                progress_callback(f"Fetched {total_activities} activities from Garmin")
            
            # Check if split files exist - if not, we need to fetch splits for all activities
            splits_exist = (
                os.path.exists(self.splits_file) or 
                os.path.exists("data/data_files/splits.parquet")
            )
            
            # Filter out existing activities for incremental sync
            if not rebuild and not existing_df.empty:
                new_activities = []
                # Get existing activity IDs, handling both 'activity_id' and 'activityId' columns
                existing_activity_ids = set()
                if 'activity_id' in existing_df.columns:
                    existing_activity_ids = set(existing_df['activity_id'].dropna().astype(str).tolist())
                elif 'activityId' in existing_df.columns:
                    existing_activity_ids = set(existing_df['activityId'].dropna().astype(str).tolist())
                
                for activity in garmin_activities:
                    activity_id = activity.get('activityId', '')
                    if activity_id and str(activity_id) not in existing_activity_ids:
                        new_activities.append(activity)
                
                # If split files don't exist, we need to fetch splits for ALL activities, not just new ones
                if not splits_exist:
                    logger.info("Split files don't exist - will fetch splits for all activities")
                    garmin_activities = garmin_activities  # Keep all activities
                    activities_to_sync = total_activities
                    if progress_callback:
                        progress_callback(f"Split files missing - fetching splits for all {activities_to_sync} activities")
                else:
                    garmin_activities = new_activities
                    activities_to_sync = len(garmin_activities)
                    if progress_callback:
                        progress_callback(f"Found {activities_to_sync} new activities to sync")
            else:
                activities_to_sync = total_activities
            
            # If no activities to sync and not rebuilding, nothing to do
            if not garmin_activities:
                logger.info("No new activities to sync")
                if progress_callback:
                    progress_callback("No new activities to sync")
                return True
            
            # Fetch splits for each activity
            if progress_callback:
                progress_callback(f"Importing splits for {activities_to_sync} activities...")
            
            all_splits = []
            for i, activity in enumerate(garmin_activities):
                activity_id = activity.get('activityId')
                if activity_id:
                    try:
                        splits = self.client.get_splits_for_activity(activity_id)
                        # Add activity_id to each split for reference
                        for split in splits:
                            split['activity_id'] = activity_id
                        all_splits.extend(splits)
                        if progress_callback:
                            progress_callback(f"Importing splits: {i + 1}/{activities_to_sync} activities")
                    except Exception as e:
                        logger.warning(f"Failed to fetch splits for activity {activity_id}: {e}")
            
            if progress_callback:
                progress_callback(f"Fetched {len(all_splits)} total splits")
            
            # Convert activities to CSV format
            if progress_callback:
                progress_callback("Saving data...")
            
            activity_rows = []
            for activity in garmin_activities:
                csv_row = self._convert_activity_to_csv_row(activity)
                # Add activity_id to the row
                csv_row['activity_id'] = activity.get('activityId', '')
                activity_rows.append(csv_row)
            
            # Create activities dataframe
            new_activities_df = pd.DataFrame(activity_rows)
            
            # For incremental sync, merge with existing
            if not rebuild and not existing_df.empty:
                # Remove hash column from existing if present
                existing_df = existing_df.drop('activity_hash', axis=1, errors='ignore')
                combined_df = pd.concat([existing_df, new_activities_df], ignore_index=True)
            else:
                combined_df = new_activities_df
            
            # Save activities to CSV
            combined_df.to_csv(self.csv_file, index=False)
            logger.info(f"Saved {len(combined_df)} activities to {self.csv_file}")
            
            # For incremental sync, merge splits with existing
            if not rebuild and os.path.exists(self.splits_file):
                existing_splits_df = pd.read_csv(self.splits_file)
                new_splits_df = pd.DataFrame(all_splits)
                combined_splits_df = pd.concat([existing_splits_df, new_splits_df], ignore_index=True)
            else:
                combined_splits_df = pd.DataFrame(all_splits) if all_splits else pd.DataFrame()
            
            # Save splits to CSV if we have any
            if not combined_splits_df.empty:
                if progress_callback:
                    progress_callback("Saving splits...")
                
                combined_splits_df.to_csv(self.splits_file, index=False)
                logger.info(f"Saved {len(combined_splits_df)} splits to {self.splits_file}")
            
            # Regenerate parquet files
            if progress_callback:
                progress_callback("Saving to parquet...")
            
            # Convert to parquet
            combined_df.to_parquet(f"{self.data_dir}/data.parquet")
            logger.info(f"Saved {len(combined_df)} activities to data.parquet")
            if not combined_splits_df.empty:
                combined_splits_df.to_parquet(f"{self.data_dir}/splits.parquet")
                logger.info(f"Saved {len(combined_splits_df)} splits to splits.parquet")
            else:
                logger.warning("No splits to save to parquet - combined_splits_df is empty")
            
            if progress_callback:
                if rebuild:
                    progress_callback(f"✅ Rebuilt database: {len(combined_df)} activities, {len(combined_splits_df)} splits")
                else:
                    progress_callback(f"✅ Synced {len(new_activities_df)} new activities, {len(all_splits)} splits")
            
            # Optionally sync GPX files
            if sync_gpx:
                if progress_callback:
                    progress_callback("Starting GPX sync...")
                
                # Get all activities from the combined dataframe
                all_activities_list = []
                for _, row in combined_df.iterrows():
                    all_activities_list.append({
                        'activityId': row.get('activity_id', row.get('Activity ID'))
                    })
                
                gpx_count = self.sync_all_gpx(
                    all_activities_list,
                    progress_callback=progress_callback,
                    delay_seconds=gpx_delay
                )
                
                if progress_callback:
                    progress_callback(f"✅ Synced GPX for {gpx_count} activities")
            
            return True
            
        except Exception as e:
            logger.error(f"Sync with splits failed: {e}")
            return False

    def _ensure_gpx_dir(self):
        """Ensure GPX directory exists."""
        os.makedirs(self.gpx_dir, exist_ok=True)

    def _parse_gpx_bounds(self, gpx_path: str):
        """Parse GPX file to extract bounds and point count."""
        try:
            import xml.etree.ElementTree as ET
            
            tree = ET.parse(gpx_path)
            root = tree.getroot()
            
            ns = {
                'gpx': 'http://www.topografix.com/GPX/1/1',
            }
            
            min_lat = float('inf')
            max_lat = float('-inf')
            min_lon = float('inf')
            max_lon = float('-inf')
            num_points = 0
            
            for trkpt in root.findall('.//gpx:trkpt', ns):
                lat = float(trkpt.get('lat'))
                lon = float(trkpt.get('lon'))
                
                min_lat = min(min_lat, lat)
                max_lat = max(max_lat, lat)
                min_lon = min(min_lon, lon)
                max_lon = max(max_lon, lon)
                num_points += 1
            
            return min_lat, max_lat, min_lon, max_lon, num_points
            
        except Exception as e:
            logger.error(f"Failed to parse GPX bounds: {e}")
            return None, None, None, None, 0

    def _save_gpx_metadata(self, metadata_df):
        """Save GPX metadata to parquet."""
        try:
            import pandas as pd
            metadata_df.to_parquet(self.gpx_metadata_file, index=False)
            return True
        except Exception as e:
            logger.error(f"Failed to save GPX metadata: {e}")
            return False

    def _load_gpx_metadata(self):
        """Load GPX metadata from parquet."""
        try:
            import pandas as pd
            if os.path.exists(self.gpx_metadata_file):
                return pd.read_parquet(self.gpx_metadata_file)
            else:
                return pd.DataFrame(columns=["activity_id", "file_path", "min_lat", "max_lat", 
                                               "min_lon", "max_lon", "num_points", "file_size", 
                                               "downloaded_at"])
        except Exception as e:
            logger.error(f"Failed to load GPX metadata: {e}")
            return pd.DataFrame(columns=["activity_id", "file_path", "min_lat", "max_lat", 
                                           "min_lon", "max_lon", "num_points", "file_size", 
                                           "downloaded_at"])

    def sync_gpx_for_activity(self, activity_id: int, progress_callback=None) -> bool:
        """Download and store GPX for a single activity.
        
        Args:
            activity_id: The Garmin activity ID
            progress_callback: Optional progress callback
            
        Returns:
            True if successful, False otherwise
        """
        self._ensure_gpx_dir()
        
        gpx_path = f"{self.gpx_dir}/{activity_id}.gpx"
        
        # Skip if already exists
        if os.path.exists(gpx_path):
            if progress_callback:
                progress_callback(0, 0, f"GPX for activity {activity_id} already exists")
            return True
        
        # Download GPX
        try:
            if progress_callback:
                progress_callback(0, 0, f"Downloading GPX for activity {activity_id}...")
            
            success = self.client.download_gpx(activity_id, gpx_path)
            
            if not success:
                if progress_callback:
                    progress_callback(0, 0, f"Failed to download GPX for activity {activity_id}")
                return False
            
            # Parse bounds
            min_lat, max_lat, min_lon, max_lon, num_points = self._parse_gpx_bounds(gpx_path)
            
            if min_lat is None:
                if progress_callback:
                    progress_callback(0, 0, f"Failed to parse GPX for activity {activity_id}")
                return False
            
            # Update metadata
            metadata = self._load_gpx_metadata()
            
            # Remove existing entry if it exists
            if not metadata.empty:
                activity_id_str = str(activity_id)
                metadata = metadata[metadata["activity_id"] != activity_id_str]
            
            # Add new entry
            import pandas as pd
            new_entry = pd.DataFrame([{
                "activity_id": activity_id_str,
                "file_path": gpx_path,
                "min_lat": min_lat,
                "max_lat": max_lat,
                "min_lon": min_lon,
                "max_lon": max_lon,
                "num_points": num_points,
                "file_size": os.path.getsize(gpx_path),
                "downloaded_at": pd.Timestamp.now()
            }])
            
            metadata = pd.concat([metadata, new_entry], ignore_index=True)
            self._save_gpx_metadata(metadata)
            
            if progress_callback:
                progress_callback(0, 0, f"✅ GPX synced for activity {activity_id}")
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to sync GPX for activity {activity_id}: {e}")
            if progress_callback:
                progress_callback(0, 0, f"❌ GPX sync failed for activity {activity_id}: {e}")
            return False

    def sync_all_gpx(self, activities: list, progress_callback=None, max_workers: int = 1, delay_seconds: float = 1.0) -> int:
        """Sync GPX files for all activities.
        
        Args:
            activities: List of activity dicts with 'activityId' field
            progress_callback: Optional progress callback
            max_workers: Maximum concurrent downloads (default 1 to avoid rate limiting)
            delay_seconds: Delay between downloads in seconds (default 1.0)
            
        Returns:
            Number of successfully synced GPX files
        """
        self._ensure_gpx_dir()
        
        import time
        
        synced_count = 0
        total = len(activities)
        
        for i, activity in enumerate(activities):
            activity_id = activity.get('activityId')
            
            if activity_id:
                if self.sync_gpx_for_activity(int(activity_id), progress_callback):
                    synced_count += 1
                
                # Delay between downloads to avoid rate limiting
                if i < total - 1:
                    time.sleep(delay_seconds)
                
                # Update progress
                if progress_callback:
                    progress_callback(i + 1, total, f"Synced GPX: {synced_count}/{total}")
            
            # Check if we should stop (e.g., user cancelled)
            if progress_callback and i > 0 and i % 10 == 0:
                # Give a chance to check for cancellation
                time.sleep(0.1)
        
        return synced_count


def sync_garmin_activities(progress_callback=None):
    """Main sync function.
    
    Args:
        progress_callback: Optional function to call with progress updates.
                          Function should accept (current, total, message) parameters.
    """
    try:
        client = GarminPythonClient()
        sync = ActivitySync(client)
        return sync.sync_activities(progress_callback=progress_callback)
    except Exception as e:
        logger.error(f"Garmin sync error: {e}")
        return False


def sync_garmin_activities_with_splits(progress_callback=None, rebuild: bool = False, sync_gpx: bool = None, gpx_delay: float = None):
    """Sync activities from Garmin including split data.

    This function fetches activities and their associated splits,
    then saves them to separate CSV files: activities.csv and splits.csv.
    Optionally downloads GPX files for all activities.

    Args:
        progress_callback: Optional function to call with progress updates.
                          Function should accept (current, total, message) parameters.
        rebuild: If True, delete existing data and do complete refresh.
                 If False, only sync new activities that don't exist.
        sync_gpx: If True, also download GPX files for all activities (default: from GPX_SYNC_ENABLED env var or False).
        gpx_delay: Delay in seconds between GPX downloads to avoid rate limiting (default: from GPX_DOWNLOAD_DELAY env var or 1.0).
    """
    try:
        # Read from environment if not provided
        if sync_gpx is None:
            sync_gpx = os.getenv("GPX_SYNC_ENABLED", "false").strip().lower() == "true"
        if gpx_delay is None:
            gpx_delay = float(os.getenv("GPX_DOWNLOAD_DELAY", "1.0"))
        
        client = GarminPythonClient()
        sync = ActivitySync(client)
        return sync.sync_activities_with_splits(
            progress_callback=progress_callback,
            rebuild=rebuild,
            sync_gpx=sync_gpx,
            gpx_delay=gpx_delay
        )
    except Exception as e:
        logger.error(f"Garmin sync with splits error: {e}")
        return False


def download_gpx_for_activity(activity_id: int, output_path: str) -> bool:
    """Convenience function to download GPX for an activity.
    
    Args:
        activity_id: The Garmin activity ID
        output_path: Path where to save the GPX file
        
    Returns:
        True if download succeeded, False otherwise
    """
    try:
        client = GarminPythonClient()
        return client.download_gpx(activity_id, output_path)
    except Exception as e:
        logger.error(f"GPX download error: {e}")
        return False


if __name__ == "__main__":
    sync_garmin_activities()