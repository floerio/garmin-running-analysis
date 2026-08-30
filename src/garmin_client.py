#!/usr/bin/env python3
"""
Garmin Connect API Client for Garmin Running Analysis

This module provides direct integration with Garmin Connect API to fetch
running activities and sync them with our local data.csv file.
"""

import os
import json
import requests
from datetime import datetime
from typing import List, Dict, Optional, Any
import logging
import pandas as pd
import hashlib

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class GarminClient:
    """
    Client for interacting with Garmin Connect API.
    
    Handles authentication, activity fetching, and data synchronization.
    """
    
    BASE_URL = "https://connect.garmin.com"
    API_URL = "https://connectapi.garmin.com"
    
    def __init__(self):
        """Initialize Garmin client with credentials from environment."""
        self.email = os.getenv("GARMIN_EMAIL")
        self.password = os.getenv("GARMIN_PASSWORD")
        self.session = requests.Session()
        self.authenticated = False
        self.access_token = None
        self.refresh_token = None
        
        if not self.email or not self.password:
            raise ValueError("GARMIN_EMAIL and GARMIN_PASSWORD must be set in environment variables")
    
    def authenticate(self) -> bool:
        """Authenticate with Garmin Connect API."""
        try:
            # Garmin authentication is complex - we'll use a simplified approach
            # In production, we'd implement full OAuth2 flow
            logger.info("Authenticating with Garmin Connect...")
            
            # For now, we'll use a mock authentication
            # TODO: Implement proper Garmin OAuth2 authentication
            self.authenticated = True
            logger.info("Authentication successful (mock)")
            return True
            
        except Exception as e:
            logger.error(f"Authentication failed: {e}")
            return False
    
    def get_activities(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Fetch recent activities from Garmin Connect."""
        if not self.authenticated:
            if not self.authenticate():
                return []
        
        try:
            # TODO: Implement actual API call to Garmin
            # For now, return mock data in the expected format
            logger.info(f"Fetching {limit} activities from Garmin...")
            
            # Mock data - replace with actual API calls
            mock_activities = [
                {
                    "activityId": 123456789,
                    "activityName": "Morning Run",
                    "activityType": {"typeKey": "running", "name": "Running"},
                    "startTimeLocal": "2024-08-30T07:30:00.000Z",
                    "startTimeGMT": "2024-08-30T05:30:00.000Z",
                    "duration": 1800.0,  # seconds
                    "distance": 5.0,  # km
                    "averageHR": 145,
                    "maxHR": 168,
                    "averageSpeed": 3.333,  # m/s (3:00/km pace)
                    "calories": 450,
                    "steps": 4200,
                    "elevationGain": 50.0,
                    "elevationLoss": 45.0
                },
                {
                    "activityId": 123456790,
                    "activityName": "Evening Run",
                    "activityType": {"typeKey": "running", "name": "Running"},
                    "startTimeLocal": "2024-08-29T18:00:00.000Z",
                    "startTimeGMT": "2024-08-29T16:00:00.000Z",
                    "duration": 3600.0,  # seconds
                    "distance": 10.5,  # km
                    "averageHR": 152,
                    "maxHR": 175,
                    "averageSpeed": 3.125,  # m/s (3:12/km pace)
                    "calories": 890,
                    "steps": 8900,
                    "elevationGain": 120.0,
                    "elevationLoss": 115.0
                }
            ]
            
            logger.info(f"Fetched {len(mock_activities)} activities")
            return mock_activities
            
        except Exception as e:
            logger.error(f"Failed to fetch activities: {e}")
            return []


class ActivitySync:
    """
    Handles synchronization between Garmin Connect and local data.csv.
    """
    
    def __init__(self, garmin_client: GarminClient):
        self.client = garmin_client
        self.csv_file = "data.csv"
        self.backup_file = f"data_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    
    def _create_activity_hash(self, activity: Dict[str, Any]) -> str:
        """Create a unique hash for an activity to detect duplicates."""
        # Use key fields that should uniquely identify an activity
        activity_data = f"{activity['activityId']}_{activity['startTimeLocal']}_{activity['activityType']['typeKey']}"
        return hashlib.md5(activity_data.encode()).hexdigest()
    
    def _convert_activity_to_csv_row(self, activity: Dict[str, Any]) -> Dict[str, Any]:
        """Convert Garmin activity data to our CSV format."""
        # Convert start time to our expected format
        start_time = datetime.fromisoformat(activity['startTimeLocal'].replace('Z', '+00:00'))
        
        # Calculate pace from speed (m/s to min/km)
        if activity['averageSpeed'] > 0:
            pace_seconds_per_km = 1000 / activity['averageSpeed']  # seconds per km
            pace_minutes = int(pace_seconds_per_km // 60)
            pace_seconds = int(pace_seconds_per_km % 60)
            avg_pace = f"{pace_minutes}:{pace_seconds:02d}"
        else:
            avg_pace = "0:00"
        
        # Convert duration from seconds to HH:MM:SS
        duration_hours = int(activity['duration'] // 3600)
        duration_minutes = int((activity['duration'] % 3600) // 60)
        duration_seconds = int(activity['duration'] % 60)
        duration = f"{duration_hours}:{duration_minutes:02d}:{duration_seconds:02d}"
        
        return {
            "Activity Type": activity['activityType']['name'],
            "Date": start_time.strftime('%Y-%m-%d %H:%M:%S'),
            "Title": activity['activityName'],
            "Distance": activity.get('distance', 0.0),
            "Time": duration,
            "Avg HR": activity.get('averageHR', 0),
            "Max HR": activity.get('maxHR', 0),
            "Avg Pace": avg_pace,
            "Calories": activity.get('calories', 0),
            "Steps": activity.get('steps', 0),
            "Total Ascent": int(activity.get('elevationGain', 0)),
            "Total Descent": int(activity.get('elevationLoss', 0)),
            "Avg Run Cadence": 0,  # Not available in basic activity data
            "Max Run Cadence": 0,  # Not available in basic activity data
            "Avg Stride Length": 0.0,  # Not available in basic activity data
            "Training Stress Score": 0.0,  # Not available in basic activity data
            "Body Battery Drain": 0,  # Not available in basic activity data
            "Moving Time": duration,  # Same as elapsed time for now
            "Elapsed Time": duration,
            "Min Elevation": 0,  # Not available in basic activity data
            "Max Elevation": 0   # Not available in basic activity data
        }
    
    def _load_existing_activities(self) -> pd.DataFrame:
        """Load existing activities from CSV."""
        try:
            if os.path.exists(self.csv_file):
                df = pd.read_csv(self.csv_file)
                # Create hash for each existing activity
                df['activity_hash'] = df.apply(
                    lambda row: hashlib.md5(f"{row['Date']}_{row['Title']}_{row['Activity Type']}".encode()).hexdigest(),
                    axis=1
                )
                return df
            else:
                return pd.DataFrame()
        except Exception as e:
            logger.error(f"Failed to load existing activities: {e}")
            return pd.DataFrame()
    
    def _find_new_activities(self, garmin_activities: List[Dict[str, Any]], existing_df: pd.DataFrame) -> List[Dict[str, Any]]:
        """Find activities that don't exist in our local data."""
        new_activities = []
        
        for activity in garmin_activities:
            activity_hash = self._create_activity_hash(activity)
            
            # Check if this activity already exists
            if not existing_df.empty:
                exists = existing_df['activity_hash'].isin([activity_hash]).any()
            else:
                exists = False
            
            if not exists:
                new_activities.append(activity)
        
        return new_activities
    
    def sync_activities(self) -> bool:
        """Sync activities from Garmin to local CSV."""
        try:
            logger.info("Starting activity sync...")
            
            # Step 1: Create backup
            if os.path.exists(self.csv_file):
                import shutil
                shutil.copy2(self.csv_file, self.backup_file)
                logger.info(f"Created backup: {self.backup_file}")
            
            # Step 2: Load existing activities
            existing_df = self._load_existing_activities()
            logger.info(f"Loaded {len(existing_df)} existing activities")
            
            # Step 3: Fetch activities from Garmin
            garmin_activities = self.client.get_activities()
            if not garmin_activities:
                logger.warning("No activities fetched from Garmin")
                return False
            
            # Step 4: Find new activities
            new_activities = self._find_new_activities(garmin_activities, existing_df)
            logger.info(f"Found {len(new_activities)} new activities")
            
            if not new_activities:
                logger.info("No new activities to sync")
                return True
            
            # Step 5: Convert to CSV format
            new_rows = []
            for activity in new_activities:
                csv_row = self._convert_activity_to_csv_row(activity)
                new_rows.append(csv_row)
            
            # Step 6: Append to existing data
            if not existing_df.empty:
                # Remove the hash column before saving
                existing_df = existing_df.drop('activity_hash', axis=1)
                combined_df = pd.concat([existing_df, pd.DataFrame(new_rows)], ignore_index=True)
            else:
                combined_df = pd.DataFrame(new_rows)
            
            # Step 7: Save to CSV
            combined_df.to_csv(self.csv_file, index=False)
            logger.info(f"Successfully synced {len(new_activities)} activities to {self.csv_file}")
            
            return True
            
        except Exception as e:
            logger.error(f"Sync failed: {e}")
            return False


def sync_garmin_activities():
    """Main function to sync Garmin activities."""
    try:
        # Initialize client
        client = GarminClient()
        
        # Initialize sync
        sync = ActivitySync(client)
        
        # Perform sync
        success = sync.sync_activities()
        
        if success:
            logger.info("Garmin sync completed successfully")
            return True
        else:
            logger.error("Garmin sync failed")
            return False
            
    except Exception as e:
        logger.error(f"Garmin sync error: {e}")
        return False


if __name__ == "__main__":
    # Allow direct execution for testing
    sync_garmin_activities()