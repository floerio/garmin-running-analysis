"""Test that SQL generation considers splits table when appropriate."""

import os
import pytest
import pandas as pd
import tempfile
from src import core
from src import prompt_manager


class TestSplitSQLGeneration:
    """Test cases for SQL generation with splits table."""
    
    @pytest.fixture
    def temp_parquet_files(self):
        """Create temporary parquet files for testing."""
        # Create sample activities data
        activities_data = {
            'Activity Type': ['Running', 'Running', 'Cycling'],
            'Date': ['2026-09-03 16:10:21', '2026-09-02 11:50:24', '2026-09-01 10:00:00'],
            'Title': ['Test Run 1', 'Test Run 2', 'Test Ride'],
            'Distance': [10000.0, 15000.0, 20000.0],
            'Time': ['1:00:00', '1:30:00', '2:00:00'],
            'Avg HR': [145, 150, 130],
            'Max HR': [160, 165, 140],
            'Avg Pace': ['5:00', '5:30', 'N/A'],
            'Calories': [600, 800, 500],
            'Steps': [10000, 12000, 0],
            'Total Ascent': [50, 100, 200],
            'Total Descent': [50, 80, 150],
            'Avg Run Cadence': [170, 175, 0],
            'Max Run Cadence': [180, 185, 0],
            'Avg Stride Length': [95.0, 98.0, 0.0],
            'Training Stress Score': [80.0, 90.0, 60.0],
            'Body Battery Drain': [-15, -20, -10],
            'Moving Time': ['1:00:00', '1:30:00', '2:00:00'],
            'Elapsed Time': ['1:00:00', '1:30:00', '2:00:00'],
            'Min Elevation': [0, 0, 0],
            'Max Elevation': [100, 150, 200],
            'activity_id': [1, 2, 3]
        }
        
        # Create sample splits data
        splits_data = {
            'activity_id': [1, 1, 1, 2, 2, 2],
            'split_number': [1, 2, 3, 1, 2, 3],
            'split_distance_m': [5000.0, 5000.0, 0.0, 5000.0, 5000.0, 5000.0],
            'split_time_s': [1800.0, 1800.0, 0.0, 1800.0, 1800.0, 1800.0],
            'avg_hr': [145, 150, 0, 150, 155, 0],
            'max_hr': [160, 165, 0, 165, 170, 0],
            'start_time': ['2026-09-03T16:10:21', '2026-09-03T16:20:21', '', '2026-09-02T11:50:24', '2026-09-02T12:00:24', ''],
            'end_time': ['', '', '', '', '', ''],
            'avg_pace': [2.78, 2.78, 0.0, 2.78, 2.78, 2.78],
            'avg_cadence': [170, 175, 0, 175, 180, 0],
            'max_cadence': [180, 185, 0, 185, 190, 0],
            'avg_stride_length': [95.0, 96.0, 0.0, 98.0, 99.0, 0.0],
            'elevation_gain_m': [25.0, 25.0, 0.0, 50.0, 30.0, 0.0],
            'elevation_loss_m': [25.0, 25.0, 0.0, 40.0, 40.0, 0.0],
            'calories': [300, 300, 0, 400, 400, 0],
            'steps': [5000, 5000, 0, 5000, 5000, 5000],
            'lap_index': [1, 2, 3, 1, 2, 3],
            'intensity_type': ['ACTIVE', 'ACTIVE', 'COOLDOWN', 'ACTIVE', 'ACTIVE', 'COOLDOWN'],
            'message_index': [0, 1, 2, 0, 1, 2]
        }
        
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create parquet files
            activities_df = pd.DataFrame(activities_data)
            splits_df = pd.DataFrame(splits_data)
            
            activities_parquet = os.path.join(tmpdir, 'data.parquet')
            splits_parquet = os.path.join(tmpdir, 'splits.parquet')
            
            activities_df.to_parquet(activities_parquet)
            splits_df.to_parquet(splits_parquet)
            
            # Temporarily override the file paths
            original_parquet = core.PARQUET_FILE
            original_splits = core.SPLITS_PARQUET_FILE
            
            core.PARQUET_FILE = activities_parquet
            core.SPLITS_PARQUET_FILE = splits_parquet
            
            yield tmpdir
            
            # Restore original paths
            core.PARQUET_FILE = original_parquet
            core.SPLITS_PARQUET_FILE = original_splits
    
    def test_analyse_last_run_considers_splits(self, temp_parquet_files):
        """Test that 'analyse my last run' generates SQL that considers splits."""
        schema = core.get_schema()
        
        # Verify schema includes splits
        assert "Splits table" in schema, "Schema should include splits table"
        
        # Generate SQL for "analyse my last run"
        question = "analyse my last run"
        prompts = prompt_manager.load_all()
        sql = core.generate_sql(question, schema, prompts=prompts)
        
        # Check that SQL mentions splits table
        assert "splits" in sql.lower(), f"SQL should mention splits table. Got: {sql}"
        
        # Check that SQL uses JOIN
        assert "join" in sql.lower(), f"SQL should use JOIN. Got: {sql}"
        
        # Check that SQL links tables via activity_id
        assert "activity_id" in sql.lower(), f"SQL should use activity_id for JOIN. Got: {sql}"
    
    def test_show_my_splits_uses_splits_table(self, temp_parquet_files):
        """Test that 'show my splits' generates SQL that uses splits table."""
        schema = core.get_schema()
        
        question = "show my splits"
        prompts = prompt_manager.load_all()
        sql = core.generate_sql(question, schema, prompts=prompts)
        
        # Check that SQL mentions splits table
        assert "splits" in sql.lower(), f"SQL should mention splits table. Got: {sql}"
    
    def test_what_was_my_pace_per_split_uses_splits(self, temp_parquet_files):
        """Test that pace per split questions use splits table."""
        schema = core.get_schema()
        
        question = "what was my pace for each split in my last run"
        prompts = prompt_manager.load_all()
        sql = core.generate_sql(question, schema, prompts=prompts)
        
        # Check that SQL mentions splits table
        assert "splits" in sql.lower(), f"SQL should mention splits table for pace per split. Got: {sql}"
