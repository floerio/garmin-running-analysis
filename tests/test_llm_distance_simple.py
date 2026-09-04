"""
Simple test for LLM distance formatting.

This test verifies that the LLM receives the correct prompt with formatting instructions
when given data with meter distances.
"""

import pytest
import pandas as pd
import tempfile
import os

from src import core
from src import prompt_manager


class TestLLMDistanceFormatting:
    """Test that LLM prompts contain proper distance formatting instructions."""
    
    def test_formulate_answer_prompt_with_meter_distances(self):
        """Test that the formulate_answer prompt contains both meter data and formatting rules."""
        
        # Create sample data with distances in meters (as Garmin API returns)
        sample_data = {
            'Activity Type': ['Running'],
            'Date': ['2026-09-03 16:10:21'],
            'Title': ['Gremersdorf Running'],
            'Distance': [14209.8701171875],  # In meters
            'Avg HR': [145],
            'Max HR': [160]
        }
        sample_df = pd.DataFrame(sample_data)
        
        # Render the prompt exactly as the LLM would see it
        prompts = prompt_manager.load_all()
        rendered_prompt = prompt_manager.render(
            "formulate_answer",
            prompts,
            question="show my last 10 runs",
            result_str=sample_df.to_string(index=False),
            data_dictionary=core.DATA_DICTIONARY,
            business_glossary=core.BUSINESS_GLOSSARY,
            history_section=""
        )
        
        print("=== RENDERED PROMPT ===")
        print(rendered_prompt)
        print("=== END PROMPT ===")
        
        # Verify the prompt contains the raw meter data (may be formatted by pandas)
        assert "14209" in rendered_prompt, "Raw meter distance should be in prompt"
        
        # Verify the prompt contains explicit formatting rules
        assert "IMPORTANT FORMATTING RULES" in rendered_prompt, "Formatting rules section missing"
        assert "Distance values in the raw data are in METERS" in rendered_prompt, "Meter warning missing"
        assert "Always convert to KILOMETERS by dividing by 1000" in rendered_prompt, "Conversion instruction missing"
        assert "present as \"X.XX km\"" in rendered_prompt, "Presentation format missing"
        assert "14200 → \"14.2 km\"" in rendered_prompt, "Conversion example missing"
        
        print("✅ Prompt contains both raw meter data and explicit formatting instructions")
    
    def test_sql_generation_prompt_preserves_meters(self):
        """Test that SQL generation prompt preserves meter units for queries."""
        
        # Create sample data with distances in meters
        sample_data = {
            'Activity Type': ['Running'],
            'Date': ['2026-09-03 16:10:21'],
            'Title': ['Gremersdorf Running'],
            'Distance': [14209.8701171875],  # In meters
        }
        sample_df = pd.DataFrame(sample_data)
        
        # Create a temporary parquet file
        with tempfile.NamedTemporaryFile(suffix='.parquet', delete=False) as f:
            temp_parquet_path = f.name
        
        try:
            sample_df.to_parquet(temp_parquet_path)
            schema = core.get_schema(temp_parquet_path)
            
            # Render the SQL generation prompt
            prompts = prompt_manager.load_all()
            rendered_prompt = prompt_manager.render(
                "generate_sql",
                prompts,
                question="show my last 10 runs",
                schema=schema,
                data_dictionary=core.DATA_DICTIONARY,
                business_glossary=core.BUSINESS_GLOSSARY,
                sql_guidelines=core.SQL_GUIDELINES,
                history_section=""
            )
            
            print("=== SQL PROMPT ===")
            print(rendered_prompt)
            print("=== END SQL PROMPT ===")
            
            # For SQL generation, we don't need formatting rules
            # The SQL should work with the raw meter data
            # The schema description should mention Distance
            assert "Distance" in rendered_prompt or "distance" in rendered_prompt.lower(), "Distance column should be mentioned in SQL prompt"
            
            print("✅ SQL prompt preserves raw data structure")
            
        finally:
            if os.path.exists(temp_parquet_path):
                os.unlink(temp_parquet_path)
    
    def test_data_dictionary_explicitly_states_meters(self):
        """Test that data dictionary explicitly states distances are in meters."""
        data_dict = core.DATA_DICTIONARY
        
        # Check that data dictionary mentions meters
        assert "meters" in data_dict.lower() or "meter" in data_dict.lower(), "Data dictionary should mention meters"
        assert "14200 for 14.2 km" in data_dict, "Data dictionary should have meter-to-km example"
        assert "ALWAYS convert to kilometres" in data_dict, "Data dictionary should instruct conversion"
        
        print("✅ Data dictionary explicitly states distances are in meters")
    
    def test_business_glossary_explicitly_states_meters(self):
        """Test that business glossary explicitly states distances are in meters."""
        business_glossary = core.BUSINESS_GLOSSARY
        
        # Check that business glossary mentions meters
        assert "meters" in business_glossary.lower() or "meter" in business_glossary.lower(), "Business glossary should mention meters"
        assert "14200 = 14.2 km" in business_glossary, "Business glossary should have meter-to-km example"
        assert "Always convert to kilometres" in business_glossary, "Business glossary should instruct conversion"
        
        print("✅ Business glossary explicitly states distances are in meters")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])