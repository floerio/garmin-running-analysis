#!/usr/bin/env python3
"""
Pure Python Garmin Connect API Client.

This module implements Garmin Connect integration using Python libraries.
"""

import os
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime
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
            
            # Format splits into our expected structure
            formatted_splits = []
            for i, split in enumerate(splits_data):
                formatted_split = {
                    "split_number": i + 1,
                    "split_distance_m": split.get('distance', 0.0),  # In meters
                    "split_time_s": split.get('duration', 0.0),     # In seconds
                    "avg_hr": split.get('averageHR', 0),
                    "max_hr": split.get('maxHR', 0),
                    "start_time": split.get('startTimeLocal', ''),
                    "end_time": split.get('endTimeLocal', ''),
                    # Additional split-level metrics if available
                    "avg_pace": split.get('averageSpeed', 0.0),   # Speed in m/s, can convert to pace
                    "avg_cadence": split.get('avgRunCadence', 0),
                    "max_cadence": split.get('maxRunCadence', 0),
                    "avg_stride_length": split.get('avgStrideLength', 0.0),
                    "elevation_gain_m": split.get('elevationGain', 0.0),
                    "elevation_loss_m": split.get('elevationLoss', 0.0),
                    "calories": split.get('calories', 0),
                    "steps": split.get('steps', 0)
                }
                formatted_splits.append(formatted_split)
            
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


class ActivitySync:
    """Same ActivitySync class as before - handles CSV synchronization"""
    
    def __init__(self, garmin_client: GarminPythonClient):
        self.client = garmin_client
        self.csv_file = "data.csv"
        self.backup_file = f"backups/data_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    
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
            if os.path.exists(self.csv_file):
                # Read CSV with European decimal format handling
                try:
                    df = pd.read_csv(self.csv_file, decimal=',')
                except Exception:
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
    
    def sync_activities_with_splits(self, progress_callback=None) -> bool:
        """Sync activities from Garmin to local CSV including split data.
        
        This method creates two files:
        - activities.csv: Main activity data with activity_id column
        - splits.csv: Split data for each activity
        """
        try:
            logger.info("Starting activity sync with splits...")
            
            # Backup existing files
            backup_suffix = datetime.now().strftime('%Y%m%d_%H%M%S')
            
            for file_path in [self.csv_file, "splits.csv"]:
                if os.path.exists(file_path):
                    backup_path = f"backups/{os.path.basename(file_path)}_backup_{backup_suffix}"
                    os.makedirs(os.path.dirname(backup_path), exist_ok=True)
                    shutil.copy2(file_path, backup_path)
                    logger.info(f"Created backup: {backup_path}")
            
            # Load existing activities
            existing_df = self._load_existing_activities()
            logger.info(f"Loaded {len(existing_df)} existing activities")
            
            # Fetch ALL activities from Garmin with splits
            if progress_callback:
                progress_callback(20, 100, "Fetching activities from Garmin...")
            garmin_activities = self.client.get_activities(limit=10000)
            
            if not garmin_activities:
                logger.warning("No activities fetched from Garmin")
                if progress_callback:
                    progress_callback(0, 100, "No activities fetched from Garmin")
                return False
            
            if progress_callback:
                progress_callback(40, 100, f"Fetched {len(garmin_activities)} activities from Garmin")
            
            # Fetch splits for each activity
            if progress_callback:
                progress_callback(50, 100, "Fetching split data...")
            
            all_splits = []
            for i, activity in enumerate(garmin_activities):
                activity_id = activity.get('activityId')
                if activity_id:
                    try:
                        splits = self.client.get_splits_for_activity(activity_id)
                        all_splits.extend(splits)
                        if progress_callback and (i + 1) % 10 == 0:
                            progress_callback(50 + int((i + 1) / len(garmin_activities) * 30), 
                                           100, f"Fetched splits for {i + 1}/{len(garmin_activities)} activities")
                    except Exception as e:
                        logger.warning(f"Failed to fetch splits for activity {activity_id}: {e}")
            
            if progress_callback:
                progress_callback(80, 100, f"Fetched {len(all_splits)} total splits")
            
            # Convert activities to CSV format
            if progress_callback:
                progress_callback(85, 100, "Converting activities...")
            
            activity_rows = []
            for activity in garmin_activities:
                csv_row = self._convert_activity_to_csv_row(activity)
                # Add activity_id to the row
                csv_row['activity_id'] = activity.get('activityId', '')
                activity_rows.append(csv_row)
            
            # Create activities dataframe
            activities_df = pd.DataFrame(activity_rows)
            
            # Save activities to CSV
            activities_df.to_csv(self.csv_file, index=False)
            logger.info(f"Saved {len(activities_df)} activities to {self.csv_file}")
            
            # Save splits to CSV if we have any
            if all_splits:
                if progress_callback:
                    progress_callback(90, 100, "Saving splits...")
                
                splits_df = pd.DataFrame(all_splits)
                splits_df.to_csv("splits.csv", index=False)
                logger.info(f"Saved {len(splits_df)} splits to splits.csv")
            
            # Regenerate parquet files
            if progress_callback:
                progress_callback(95, 100, "Regenerating parquet files...")
            
            # Convert to parquet
            activities_df.to_parquet("data.parquet")
            if all_splits:
                splits_df.to_parquet("splits.parquet")
            
            if progress_callback:
                progress_callback(100, 100, f"Successfully synced {len(activities_df)} activities and {len(all_splits)} splits")
            
            return True
            
        except Exception as e:
            logger.error(f"Sync with splits failed: {e}")
            return False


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


def sync_garmin_activities_with_splits(progress_callback=None):
    """Sync activities from Garmin including split data.
    
    This function fetches all activities and their associated splits,
    then saves them to separate CSV files: activities.csv and splits.csv.
    
    Args:
        progress_callback: Optional function to call with progress updates.
                          Function should accept (current, total, message) parameters.
    """
    try:
        client = GarminPythonClient()
        sync = ActivitySync(client)
        return sync.sync_activities_with_splits(progress_callback=progress_callback)
    except Exception as e:
        logger.error(f"Garmin sync with splits error: {e}")
        return False


if __name__ == "__main__":
    sync_garmin_activities()