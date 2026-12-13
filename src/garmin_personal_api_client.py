#!/usr/bin/env python3
"""
Garmin Personal API Client - Official API integration
Returns data ready for direct Parquet storage.

This module provides a clean wrapper around Garmin's official Personal API,
handling authentication and providing methods to fetch activities, splits, and GPX data.
"""

import os
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime

from garmin_personal_api import (
    PersonalApiAuthenticator,
    GarminPersonalApiClient,
    resolve_api_key,
)

logger = logging.getLogger(__name__)


class GarminPersonalApiWrapper:
    """
    Wrapper for Garmin Personal API.
    All methods return data ready for DataFrame conversion.
    
    Usage:
        api = GarminPersonalApiWrapper()
        activities = api.get_activities(limit=100)
        detail = api.get_activity_detail(activity_id)
        api.download_activity_zip(activity_id, "output.zip")
        api.close()
    """

    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize with API key.
        If not provided, reads from GARMIN_PERSONAL_API_KEY env var.
        
        Args:
            api_key: Personal API key. If None, reads from environment.
            
        Raises:
            ValueError: If no API key is provided or found in environment.
        """
        self.api_key = api_key or os.getenv("GARMIN_PERSONAL_API_KEY")
        if not self.api_key:
            raise ValueError(
                "GARMIN_PERSONAL_API_KEY must be set in environment variables "
                "or passed to the constructor. "
                "Create your key at: https://connect.garmin.com/app/settings/personalApiToken"
            )
        self._client = None
        self._token = None

    def _get_client(self) -> GarminPersonalApiClient:
        """Lazy initialization of authenticated client."""
        if self._client is not None:
            return self._client

        # Authenticate and create client
        with PersonalApiAuthenticator() as authenticator:
            self._token = authenticator.obtain_token(self.api_key)
            self._client = GarminPersonalApiClient(self._token.access_token)
        
        logger.info("Personal API client initialized")
        return self._client

    def get_activities(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 10000,
        activity_type: str = "running"
    ) -> List[Dict[str, Any]]:
        """
        Fetch activity summaries from Garmin Personal API with pagination.
        
        Args:
            start_date: Start date in YYYY-MM-DD format (inclusive)
            end_date: End date in YYYY-MM-DD format (inclusive)
            limit: Maximum number of activities to fetch
            activity_type: Filter by activity type (default: "running")
            
        Returns:
            List of activity dictionaries with summary information.
            Each dict contains: activityId, activityName, startTimeLocal, 
            distance, duration, averageHR, maxHR, etc.
        """
        client = self._get_client()
        all_activities = []
        start = 0
        batch_size = 50  # API limit observed at 50

        while True:
            # Check if we've already reached the limit before fetching more
            if len(all_activities) >= limit:
                logger.info(f"Reached limit of {limit} activities")
                break
                
            batch = client.search_activities(
                start=start,
                limit=batch_size,
                start_date=start_date,
                end_date=end_date,
                activity_type=activity_type
            )
            
            if not batch or len(batch) == 0:
                break
                
            # Only add activities up to the limit
            remaining = limit - len(all_activities)
            if remaining > 0:
                all_activities.extend(batch[:remaining])
            else:
                all_activities.extend(batch)
            
            start += batch_size
            
            # Stop if we got fewer than requested (end of results)
            if len(batch) < batch_size:
                break
                
            # Stop if we reached the limit
            if len(all_activities) >= limit:
                logger.info(f"Reached limit of {limit} activities")
                break

        logger.info(f"Fetched {len(all_activities)} activities from Personal API")
        return all_activities

    def get_activity_detail(self, activity_id: str) -> Dict[str, Any]:
        """
        Fetch full activity detail including splitDTOs and lapDTOs.
        
        Args:
            activity_id: The Garmin activity ID (string or int)
            
        Returns:
            Dictionary containing full activity data including:
            - summaryDTO: Activity summary
            - splitDTOs: List of detailed splits
            - lapDTOs: List of detailed laps
            - metadataDTO: Activity metadata
            - And many other fields
        """
        client = self._get_client()
        logger.debug(f"Fetching detail for activity {activity_id}")
        return client.get_activity(activity_id)

    def download_activity_zip(self, activity_id: str, output_path: str) -> bool:
        """
        Download activity as ZIP file (contains GPX and possibly other formats).
        
        Note: The Personal API returns activities as ZIP files containing the GPX.
        You need to extract the GPX from the ZIP after download.
        
        Args:
            activity_id: The Garmin activity ID
            output_path: Path where to save the ZIP file
            
        Returns:
            True if download succeeded, False otherwise
        """
        client = self._get_client()
        try:
            logger.debug(f"Downloading activity {activity_id} to {output_path}")
            zip_data = client.download_activity(activity_id)
            
            with open(output_path, 'wb') as f:
                f.write(zip_data)
            
            logger.info(f"Downloaded activity {activity_id} to {output_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to download activity {activity_id}: {e}")
            return False

    def close(self):
        """Clean up client resources."""
        if self._client is not None:
            self._client.close()
            self._client = None
            self._token = None
            logger.debug("Personal API client closed")

    def __enter__(self):
        """Context manager support."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager support."""
        self.close()
        return False
