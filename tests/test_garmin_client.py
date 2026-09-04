"""
Test suite for Garmin client functionality.

This module tests the Garmin Connect integration without requiring actual API calls.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime
import pandas as pd
import hashlib

from src.garmin_client import GarminPythonClient, ActivitySync


class TestGarminPythonClient:
    """Test cases for GarminPythonClient class."""
    
    def test_init_without_credentials(self):
        """Test that client raises error without credentials."""
        with patch.dict('os.environ', {}, clear=True):
            with pytest.raises(ValueError, match="GARMIN_EMAIL and GARMIN_PASSWORD must be set"):
                GarminPythonClient()
    
    def test_init_with_credentials(self):
        """Test that client initializes with credentials."""
        with patch.dict('os.environ', {
            'GARMIN_EMAIL': 'test@example.com',
            'GARMIN_PASSWORD': 'test_password'
        }):
            client = GarminPythonClient()
            assert client.email == 'test@example.com'
            assert client.password == 'test_password'
            assert client.authenticated is False
            assert client.garmin_client is None
    
    @patch('src.garmin_client.Garmin')
    def test_authenticate_success(self, mock_garmin_class):
        """Test successful authentication."""
        mock_garmin_instance = Mock()
        mock_garmin_class.return_value = mock_garmin_instance
        
        with patch.dict('os.environ', {
            'GARMIN_EMAIL': 'test@example.com',
            'GARMIN_PASSWORD': 'test_password'
        }):
            client = GarminPythonClient()
            result = client._authenticate()
            
            assert result is True
            assert client.authenticated is True
            assert client.garmin_client == mock_garmin_instance
            mock_garmin_instance.login.assert_called_once()
    
    @patch('src.garmin_client.Garmin')
    def test_authenticate_failure(self, mock_garmin_class):
        """Test authentication failure."""
        from garminconnect import GarminConnectAuthenticationError
        mock_garmin_instance = Mock()
        mock_garmin_instance.login.side_effect = GarminConnectAuthenticationError("Auth failed")
        mock_garmin_class.return_value = mock_garmin_instance
        
        with patch.dict('os.environ', {
            'GARMIN_EMAIL': 'test@example.com',
            'GARMIN_PASSWORD': 'test_password'
        }):
            client = GarminPythonClient()
            result = client._authenticate()
            
            assert result is False
            assert client.authenticated is False
    
    def test_get_activities_basic_functionality(self):
        """Test basic get_activities functionality."""
        with patch.dict('os.environ', {
            'GARMIN_EMAIL': 'test@example.com',
            'GARMIN_PASSWORD': 'test_password'
        }):
            client = GarminPythonClient()
            
            # Mock the garmin client instance
            mock_garmin_instance = Mock()
            client.garmin_client = mock_garmin_instance
            client.authenticated = True
            
            # Mock _authenticate to return True
            client._authenticate = Mock(return_value=True)
            
            # Create mock activity data
            mock_activities = [
                {'activityId': '1', 'activityName': 'Run 1', 'activityType': {'type': 'running'}},
                {'activityId': '2', 'activityName': 'Run 2', 'activityType': {'type': 'running'}}
            ]
            
            mock_garmin_instance.get_activities.return_value = mock_activities
            
            activities = client.get_activities(limit=100)
            
            # Should have fetched and formatted the activities
            assert len(activities) == 2
            assert activities[0]['activityName'] == 'Run 1'
            assert activities[1]['activityName'] == 'Run 2'
            assert activities[0]['activityType']['typeKey'] == 'running'
            assert activities[0]['activityType']['name'] == 'running'
            
            # Check that Garmin API was called
            mock_garmin_instance.get_activities.assert_called_once_with(0, 100)
    
    def test_get_activity_counts_by_type(self):
        """Test activity counting by type."""
        with patch.dict('os.environ', {
            'GARMIN_EMAIL': 'test@example.com',
            'GARMIN_PASSWORD': 'test_password'
        }):
            client = GarminPythonClient()
            
            # Mock the garmin client instance
            mock_garmin_instance = Mock()
            client.garmin_client = mock_garmin_instance
            client.authenticated = True
            
            # Create mock activity data with different types
            mock_activities = [
                {'activityId': '1', 'activityName': 'Morning Run', 'activityType': {'type': 'running'}},
                {'activityId': '2', 'activityName': 'Afternoon Run', 'activityType': {'type': 'running'}},
                {'activityId': '3', 'activityName': 'Bike Ride', 'activityType': {'type': 'cycling'}},
                {'activityId': '4', 'activityName': 'Evening Walk', 'activityType': {'type': 'walking'}},
                {'activityId': '5', 'activityName': 'Swim Session', 'activityType': {'type': 'swimming'}},
                {'activityId': '6', 'activityName': 'Another Run', 'activityType': {'type': 'running'}},
            ]
            
            # Mock get_activities to return our data on first call, then empty to stop pagination
            # The method will call get_activities(0, 100) first, then get_activities(100, 100) which should return empty
            def mock_get_activities(start, limit):
                if start == 0:
                    return mock_activities  # First call returns our data
                else:
                    return []  # Subsequent calls return empty to stop pagination
            
            mock_garmin_instance.get_activities.side_effect = mock_get_activities
            
            counts = client.get_activity_counts_by_type()
            
            # Should count correctly: 3 running, 1 cycling, 1 walking, 1 swimming
            assert counts == {
                'running': 3,
                'cycling': 1,
                'walking': 1,
                'swimming': 1
            }
    
    @patch('src.garmin_client.Garmin')
    def test_extract_activity_type_various_formats(self, mock_garmin_class):
        """Test activity type extraction with different response formats."""
        with patch.dict('os.environ', {
            'GARMIN_EMAIL': 'test@example.com',
            'GARMIN_PASSWORD': 'test_password'
        }):
            client = GarminPythonClient()
            client._authenticate = Mock(return_value=True)
            
            # Test different formats
            # Format 1: activityType as dict with 'type'
            activity1 = {'activityType': {'type': 'running'}}
            assert client._extract_activity_type(activity1) == 'running'
            
            # Format 2: activityType as dict with 'typeKey'
            activity2 = {'activityType': {'typeKey': 'cycling'}}
            assert client._extract_activity_type(activity2) == 'cycling'
            
            # Format 3: activityType as string
            activity3 = {'activityType': 'walking'}
            assert client._extract_activity_type(activity3) == 'walking'
            
            # Format 4: direct type field
            activity4 = {'type': 'swimming'}
            assert client._extract_activity_type(activity4) == 'swimming'
            
            # Format 5: infer from name
            activity5 = {'activityName': 'My Morning Run'}
            assert client._extract_activity_type(activity5) == 'Running'
            
            # Format 6: infer cycling from name
            activity6 = {'activityName': 'Bike Ride'}
            assert client._extract_activity_type(activity6) == 'Cycling'
            
            # Format 7: unknown
            activity7 = {'activityName': 'Some Activity'}
            assert client._extract_activity_type(activity7) == 'Unknown'
            
            # Format 8: empty activity
            activity8 = {}
            assert client._extract_activity_type(activity8) == 'Unknown'


class TestActivitySync:
    """Test cases for ActivitySync class."""
    
    def test_create_activity_hash(self):
        """Test activity hash creation."""
        with patch.dict('os.environ', {
            'GARMIN_EMAIL': 'test@example.com',
            'GARMIN_PASSWORD': 'test_password'
        }):
            client = GarminPythonClient()
            client._authenticate = Mock(return_value=True)
            sync = ActivitySync(client)
            
            activity = {
                'startTimeLocal': '2023-01-01T10:00:00',
                'activityName': 'Test Run',
                'activityType': {'name': 'Running'}
            }
            
            hash1 = sync._create_activity_hash(activity)
            hash2 = sync._create_activity_hash(activity)
            
            # Same activity should produce same hash
            assert hash1 == hash2
            
            # Different activity should produce different hash
            activity['activityName'] = 'Different Run'
            hash3 = sync._create_activity_hash(activity)
            assert hash1 != hash3
    
    def test_convert_activity_to_csv_row(self):
        """Test activity conversion to CSV format."""
        with patch.dict('os.environ', {
            'GARMIN_EMAIL': 'test@example.com',
            'GARMIN_PASSWORD': 'test_password'
        }):
            client = GarminPythonClient()
            client._authenticate = Mock(return_value=True)
            sync = ActivitySync(client)
            
            activity = {
                'activityId': '123',
                'activityName': 'Test Run',
                'activityType': {'name': 'Running'},
                'startTimeLocal': '2023-01-01T10:00:00',
                'duration': 3600,  # 1 hour in seconds
                'distance': 10.0,  # 10 km
                'averageSpeed': 2.777,  # 10 km/h = 2.777 m/s
                'averageHR': 140,
                'maxHR': 160,
                'calories': 500,
                'steps': 10000,
                'elevationGain': 50.0,
                'elevationLoss': 25.0,
                'avgRunCadence': 85,
                'maxRunCadence': 95,
                'avgStrideLength': 1.2,
                'trainingStressScore': 45.0,
                'bodyBatteryDrain': -15,
                'minElevation': 100,
                'maxElevation': 150
            }
            
            csv_row = sync._convert_activity_to_csv_row(activity)
            
            assert csv_row['Activity Type'] == 'Running'
            assert csv_row['Title'] == 'Test Run'
            assert csv_row['Distance'] == 10.0
            assert csv_row['Avg HR'] == 140
            assert csv_row['Max HR'] == 160
            assert csv_row['Calories'] == 500
            assert csv_row['Total Ascent'] == 50
            assert csv_row['Total Descent'] == 25
    
    def test_find_new_activities(self):
        """Test finding new activities."""
        with patch.dict('os.environ', {
            'GARMIN_EMAIL': 'test@example.com',
            'GARMIN_PASSWORD': 'test_password'
        }):
            client = GarminPythonClient()
            client._authenticate = Mock(return_value=True)
            sync = ActivitySync(client)
            
            # Create existing activities dataframe
            existing_data = {
                'Date': ['2023-01-01 10:00:00', '2023-01-02 10:00:00'],
                'Title': ['Existing Run 1', 'Existing Run 2'],
                'Activity Type': ['Running', 'Running']
            }
            existing_df = pd.DataFrame(existing_data)
            
            # Add hash column (simulate what _load_existing_activities does)
            existing_df['activity_hash'] = existing_df.apply(
                lambda row: hashlib.md5(f"{row['Date']}_{row['Title']}_{row['Activity Type']}".encode()).hexdigest(),
                axis=1
            )
            
            # Create mock Garmin activities
            garmin_activities = [
                {
                    'startTimeLocal': '2023-01-01T10:00:00',
                    'activityName': 'Existing Run 1',
                    'activityType': {'name': 'Running'}
                },
                {
                    'startTimeLocal': '2023-01-03T10:00:00',
                    'activityName': 'New Run',
                    'activityType': {'name': 'Running'}
                }
            ]
            
            new_activities = sync._find_new_activities(garmin_activities, existing_df)
            
            # Should find 1 new activity (New Run)
            assert len(new_activities) == 1
            assert new_activities[0]['activityName'] == 'New Run'


class TestCoreIntegration:
    """Integration tests for core functionality."""
    
    @patch('src.garmin_client.Garmin')
    def test_sync_activities_integration(self, mock_garmin_class):
        """Test the complete sync workflow."""
        # Mock the garmin client
        mock_garmin_instance = Mock()
        mock_activities = [
            {
                'activityId': '1',
                'activityName': 'New Activity',
                'activityType': {'name': 'Running'},
                'startTimeLocal': '2023-01-01T10:00:00',
                'duration': 3600,
                'distance': 10.0,
                'averageSpeed': 2.777,
                'averageHR': 140,
                'maxHR': 160
            }
        ]
        mock_garmin_instance.get_activities.return_value = mock_activities
        mock_garmin_class.return_value = mock_garmin_instance
        
        with patch.dict('os.environ', {
            'GARMIN_EMAIL': 'test@example.com',
            'GARMIN_PASSWORD': 'test_password'
        }):
            # Mock file operations
            with patch('os.path.exists', return_value=True), \
                 patch('shutil.copy2') as mock_copy, \
                 patch('builtins.open', create=True) as mock_open, \
                 patch('pandas.read_csv') as mock_read_csv:
                
                # Mock existing CSV with no activities
                mock_read_csv.return_value = pd.DataFrame()
                
                # Mock file writing
                mock_file = MagicMock()
                mock_open.return_value.__enter__.return_value = mock_file
                
                # Test the sync
                from src.garmin_client import sync_garmin_activities
                result = sync_garmin_activities()
                
                assert result is True
                mock_copy.assert_called_once()  # Backup was created
                mock_garmin_instance.login.assert_called_once()  # Authentication happened


if __name__ == "__main__":
    pytest.main([__file__, "-v"])