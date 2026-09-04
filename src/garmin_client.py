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
    
    def get_activities(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Fetch activities from Garmin Connect with pagination."""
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
            
            while start < limit:
                batch = self.garmin_client.get_activities(start, batch_size)
                if not batch or len(batch) == 0:
                    break
                all_activities.extend(batch)
                start += batch_size
                
                # Stop if we got fewer activities than requested (end of results)
                if len(batch) < batch_size:
                    break
            
            logger.info(f"Fetched {len(all_activities)} activities from Garmin")
            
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
    
    def get_activity_counts_by_type(self, max_total: int = 5000) -> Dict[str, int]:
        """Get count of activities grouped by type from Garmin Connect."""
        logger.info(f"Fetching activity counts by type from Garmin...")
        
        # Authenticate if needed
        if not self._authenticate():
            logger.error("Failed to authenticate with Garmin")
            return {}
        
        try:
            # Get activities from Garmin with proper pagination
            # The garminconnect library's get_activities has a default limit of 20
            # and we need to paginate to get all activities
            activities = []
            batch_size = 100  # Use a reasonable batch size
            start = 0
            
            while start < max_total:
                batch = self.garmin_client.get_activities(start, batch_size)
                if not batch or len(batch) == 0:
                    break
                activities.extend(batch)
                start += batch_size
                
                # Stop if we got fewer activities than requested (end of results)
                if len(batch) < batch_size:
                    break
            
            logger.info(f"Fetched {len(activities)} total activities from Garmin")
            
            # Count activities by type
            type_counts = {}
            for activity in activities:
                # Debug: log the structure of the first activity
                if len(type_counts) == 0:
                    logger.debug(f"First activity keys: {list(activity.keys())}")
                    if 'activityType' in activity:
                        logger.debug(f"First activityType: {activity['activityType']}")
                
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
            # Convert to the same format as in CSV
            start_time = datetime.fromisoformat(start_time_str.replace('Z', '+00:00'))
            date_str = start_time.strftime('%Y-%m-%d %H:%M:%S')
        else:
            date_str = ''
        
        activity_data = f"{date_str}_{activity.get('activityName', '')}_{activity.get('activityType', {}).get('name', '')}"
        return hashlib.md5(activity_data.encode()).hexdigest()
    
    def _convert_activity_to_csv_row(self, activity: Dict[str, Any]) -> Dict[str, Any]:
        """Convert Garmin activity data to our CSV format."""
        start_time_str = activity.get('startTimeLocal', '')
        if start_time_str:
            start_time = datetime.fromisoformat(start_time_str.replace('Z', '+00:00'))
        else:
            start_time = datetime.now()
        
        # Calculate pace from speed
        avg_pace = "0:00"
        if activity.get('averageSpeed', 0) > 0:
            pace_seconds_per_km = 1000 / activity['averageSpeed']
            pace_minutes = int(pace_seconds_per_km // 60)
            pace_seconds = int(pace_seconds_per_km % 60)
            avg_pace = f"{pace_minutes}:{pace_seconds:02d}"
        
        # Convert duration
        duration_seconds = activity.get('duration', 0)
        duration_hours = int(duration_seconds // 3600)
        duration_minutes = int((duration_seconds % 3600) // 60)
        duration_seconds = int(duration_seconds % 60)
        duration = f"{duration_hours}:{duration_minutes:02d}:{duration_seconds:02d}"
        
        return {
            "Activity Type": activity.get('activityType', {}).get('name', 'Running'),
            "Date": start_time.strftime('%Y-%m-%d %H:%M:%S'),
            "Title": activity.get('activityName', 'Unknown Activity'),
            "Distance": activity.get('distance', 0.0),
            "Time": duration,
            "Avg HR": activity.get('averageHR', 0),
            "Max HR": activity.get('maxHR', 0),
            "Avg Pace": avg_pace,
            "Calories": activity.get('calories', 0),
            "Steps": activity.get('steps', 0),
            "Total Ascent": int(activity.get('elevationGain', 0)),
            "Total Descent": int(activity.get('elevationLoss', 0)),
            "Avg Run Cadence": activity.get('avgRunCadence', 0),
            "Max Run Cadence": activity.get('maxRunCadence', 0),
            "Avg Stride Length": activity.get('avgStrideLength', 0.0),
            "Training Stress Score": activity.get('trainingStressScore', 0.0),
            "Body Battery Drain": activity.get('bodyBatteryDrain', 0),
            "Moving Time": duration,
            "Elapsed Time": duration,
            "Min Elevation": int(activity.get('minElevation', 0)),
            "Max Elevation": int(activity.get('maxElevation', 0))
        }
    
    def _load_existing_activities(self) -> pd.DataFrame:
        """Load existing activities from CSV."""
        try:
            if os.path.exists(self.csv_file):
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
        for activity in garmin_activities:
            activity_hash = self._create_activity_hash(activity)
            exists = existing_df['activity_hash'].isin([activity_hash]).any() if not existing_df.empty else False
            if not exists:
                new_activities.append(activity)
        return new_activities
    
    def sync_activities(self) -> bool:
        """Sync activities from Garmin to local CSV."""
        try:
            logger.info("Starting activity sync...")
            
            # Backup
            if os.path.exists(self.csv_file):
                # Create backups directory if it doesn't exist
                os.makedirs(os.path.dirname(self.backup_file), exist_ok=True)
                shutil.copy2(self.csv_file, self.backup_file)
                logger.info(f"Created backup: {self.backup_file}")
            
            # Load existing
            existing_df = self._load_existing_activities()
            logger.info(f"Loaded {len(existing_df)} existing activities")
            
            # Fetch ALL activities from Garmin (not just the default 20)
            garmin_activities = self.client.get_activities(limit=5000)
            if not garmin_activities:
                logger.warning("No activities fetched from Garmin")
                return False
            
            # Find new
            new_activities = self._find_new_activities(garmin_activities, existing_df)
            logger.info(f"Found {len(new_activities)} new activities")
            
            if not new_activities:
                logger.info("No new activities to sync")
                return True
            
            # Convert and save
            new_rows = [self._convert_activity_to_csv_row(activity) for activity in new_activities]
            
            if not existing_df.empty:
                existing_df = existing_df.drop('activity_hash', axis=1)
                combined_df = pd.concat([existing_df, pd.DataFrame(new_rows)], ignore_index=True)
            else:
                combined_df = pd.DataFrame(new_rows)
            
            combined_df.to_csv(self.csv_file, index=False)
            logger.info(f"Successfully synced {len(new_activities)} activities to {self.csv_file}")
            return True
            
        except Exception as e:
            logger.error(f"Sync failed: {e}")
            return False


def sync_garmin_activities():
    """Main sync function."""
    try:
        client = GarminPythonClient()
        sync = ActivitySync(client)
        return sync.sync_activities()
    except Exception as e:
        logger.error(f"Garmin sync error: {e}")
        return False


if __name__ == "__main__":
    sync_garmin_activities()