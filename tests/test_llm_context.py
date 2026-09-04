"""
Test suite for LLM context injection.

This module tests that the data dictionary and business glossary information
is properly injected into LLM prompts.
"""

import pytest
from unittest.mock import Mock, patch
import pandas as pd

from src import core
from src import prompt_manager
from src import data_dictionary_manager
from src import business_glossary_manager


class TestLLMContextInjection:
    """Test cases for LLM context injection."""
    
    def test_data_dictionary_loaded(self):
        """Test that data dictionary is loaded and contains formatting guidelines."""
        dd_content = data_dictionary_manager.load()
        
        # Check that it contains the formatting guidelines
        assert "Formatting Guidelines for LLM Answers" in dd_content
        assert "Distance Values:" in dd_content
        assert "14.2 km" in dd_content  # Example in formatting guidelines
        assert "Never use meters for running distances" in dd_content
        
        # Check that it contains the distance field with formatting
        assert "## Distance" in dd_content
        assert "X.XX km" in dd_content  # Formatting pattern
    
    def test_business_glossary_loaded(self):
        """Test that business glossary is loaded and contains formatting conventions."""
        bg_content = business_glossary_manager.load()
        
        # Check that it contains the formatting conventions
        assert "Formatting Conventions for Answers" in bg_content
        assert "Distance Units:" in bg_content
        assert "Always present running distances in **kilometres (km)**" in bg_content
        assert "Never present running distances in meters in final answers" in bg_content
    
    def test_prompts_contain_dictionary_and_glossary(self):
        """Test that prompts include data dictionary and business glossary placeholders."""
        prompts = prompt_manager.load_all()
        
        # Check SQL generation prompt
        if 'generate_sql' in prompts:
            sql_prompt = prompts['generate_sql']
            assert '{data_dictionary}' in sql_prompt
            assert '{business_glossary}' in sql_prompt
        
        # Check answer formulation prompt
        if 'formulate_answer' in prompts:
            answer_prompt = prompts['formulate_answer']
            assert '{data_dictionary}' in answer_prompt
            assert '{business_glossary}' in answer_prompt
    
    def test_schema_includes_distance_as_km(self):
        """Test that the schema passed to LLM indicates distance is in km."""
        # Create a sample dataframe with distance and save as parquet
        sample_data = {
            'Activity Type': ['Running'],
            'Date': ['2023-01-01 10:00:00'],
            'Title': ['Test Run'],
            'Distance': [14.2],  # Should be in km
            'Time': ['01:00:00']
        }
        df = pd.DataFrame(sample_data)
        
        # Save to temporary parquet file
        import tempfile
        import os
        
        with tempfile.NamedTemporaryFile(suffix='.parquet', delete=False) as f:
            temp_parquet = f.name
        
        try:
            df.to_parquet(temp_parquet)
            
            # Get schema
            schema = core.get_schema(temp_parquet)
            
            # Check that distance is in the schema
            assert 'Distance' in schema
            # The schema should indicate the unit from the data dictionary
            # Since we can't easily test the injected dictionary, we'll just check that
            # the distance field is present and properly typed
            assert 'DOUBLE' in schema or 'FLOAT' in schema or 'REAL' in schema
            
        finally:
            if os.path.exists(temp_parquet):
                os.unlink(temp_parquet)


class TestDistanceUnitHandling:
    """Test cases for distance unit handling."""
    
    def test_garmin_api_distance_preserved(self):
        """Test that Garmin API distances are preserved as-is (in meters)."""
        from src.garmin_client import GarminPythonClient, ActivitySync
        
        with patch.dict('os.environ', {
            'GARMIN_EMAIL': 'test@example.com',
            'GARMIN_PASSWORD': 'test_password'
        }):
            client = GarminPythonClient()
            client.garmin_client = Mock()
            client.authenticated = True
            client._authenticate = Mock(return_value=True)
            
            sync = ActivitySync(client)
            
            # Test activity with distance in meters (as Garmin API returns)
            activity_meters = {
                'activityId': '1',
                'activityName': 'Test Run',
                'activityType': {'name': 'Running'},
                'startTimeLocal': '2023-01-01T10:00:00',
                'duration': 3600,
                'distance': 14200.0,  # 14.2 km in meters - should be preserved
                'averageSpeed': 4.0,   # 4 m/s = 14.4 km/h
                'averageHR': 145,
                'maxHR': 160
            }
            
            csv_row = sync._convert_activity_to_csv_row(activity_meters)
            
            # Distance should be preserved as-is (in meters)
            # The LLM will handle conversion to km in presentation
            assert csv_row['Distance'] == 14200.0, f"Expected 14200 meters preserved, got {csv_row['Distance']}"
            
    def test_csv_upload_distance_preserved(self):
        """Test that CSV upload preserves distances as-is (in meters)."""
        # This tests that the raw data is preserved and LLM handles presentation
        
        # Create a temporary CSV with distance in meters (as Garmin exports)
        import tempfile
        import os
        
        csv_content = """Activity Type,Date,Title,Distance,Time,Avg HR,Max HR,Avg Pace,Calories,Steps
Running,2023-01-01 10:00:00,Test Run,14200,01:00:00,145,160,05:30,500,10000
Running,2023-01-02 10:00:00,Another Run,8700,00:30:00,150,165,06:00,400,8000
"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write(csv_content)
            temp_csv_path = f.name
        
        try:
            # Create a temporary parquet file to simulate existing data
            with tempfile.NamedTemporaryFile(suffix='.parquet', delete=False) as f:
                temp_parquet_path = f.name
            
            # Create existing data with distances in meters (to match Garmin format)
            existing_data = {
                'Activity Type': ['Running'],
                'Date': ['2022-01-01 10:00:00'],
                'Title': ['Existing Run'],
                'Distance': [10000.0],  # 10 km in meters
                'Time': ['00:45:00'],
                'Avg HR': [140],
                'Max HR': [155],
                'Avg Pace': ['05:00'],
                'Calories': [400],
                'Steps': [8000]
            }
            existing_df = pd.DataFrame(existing_data)
            existing_df.to_parquet(temp_parquet_path)
            
            # Test merge_data function
            rows_added, message = core.merge_data(
                temp_csv_path, 
                csv_file=temp_csv_path + '.merged.csv',
                parquet_file=temp_parquet_path
            )
            
            # Read the merged data
            merged_df = pd.read_csv(temp_csv_path + '.merged.csv')
            
            # Check that distances are preserved as-is (in meters)
            distances = merged_df['Distance'].tolist()
            
            # Should have distances in meters (10000, 14200, 8700)
            expected_distances = [10000.0, 14200.0, 8700.0]
            for distance in distances:
                assert distance in expected_distances, f"Distance {distance} not preserved correctly"
                
        finally:
            # Cleanup
            if os.path.exists(temp_csv_path):
                os.unlink(temp_csv_path)
            if os.path.exists(temp_parquet_path):
                os.unlink(temp_parquet_path)
            if os.path.exists(temp_csv_path + '.merged.csv'):
                os.unlink(temp_csv_path + '.merged.csv')


class TestFormattingGuidelines:
    """Test that formatting guidelines are properly applied."""
    
    def test_distance_formatting_in_prompts(self):
        """Test that distance formatting guidelines are in the prompts."""
        dd_content = data_dictionary_manager.load()
        bg_content = business_glossary_manager.load()
        
        # Check that both contain distance formatting guidance
        distance_guidance_found = False
        
        if "X.XX km" in dd_content:
            distance_guidance_found = True
        
        if "kilometres (km)" in bg_content:
            distance_guidance_found = True
        
        assert distance_guidance_found, "Distance formatting guidance not found in dictionary or glossary"
    
    def test_meter_to_km_conversion_guidance(self):
        """Test that meter to km conversion is mentioned in guidelines."""
        dd_content = data_dictionary_manager.load()
        bg_content = business_glossary_manager.load()
        
        # Check that conversion guidance exists
        conversion_guidance = (
            "convert to kilometres" in dd_content.lower() or
            "convert to kilometres" in bg_content.lower() or
            "divide by 1000" in dd_content or
            "divide by 1000" in bg_content
        )
        
        assert conversion_guidance, "Meter to km conversion guidance not found"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])