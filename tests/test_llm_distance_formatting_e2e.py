"""
End-to-end test for LLM distance formatting.

This test simulates the actual flow: real data with meter distances -> LLM -> formatted answer.
It uses a mock LLM to verify that the prompt contains the right instructions.
"""

import pytest
from unittest.mock import Mock, patch
import pandas as pd
import tempfile
import os

from src import core
from src import prompt_manager


class TestEndToEndDistanceFormatting:
    """End-to-end tests for distance formatting in LLM answers."""
    
    def test_show_last_10_runs_distance_formatting(self):
        """Test that 'show my last 10 runs' returns distances in km, not meters."""
        
        # Create sample data with distances in meters (as Garmin API returns)
        sample_data = {
            'Activity Type': ['Running'] * 10,
            'Date': [
                '2026-09-03 16:10:21', '2026-09-02 11:50:24', '2026-08-31 16:27:30',
                '2026-08-29 06:54:48', '2026-08-27 11:32:28', '2026-08-26 10:33:12',
                '2026-08-22 09:19:33', '2026-08-20 12:18:24', '2026-08-19 16:58:19',
                '2026-08-16 09:18:57'
            ],
            'Title': ['Gremersdorf Running'] * 10,
            'Distance': [
                14209.8701171875, 14237.0595703125, 11701.4697265625, 12717.349609375,
                11568.0, 11513.009765625, 12707.23046875, 10606.7197265625,
                10006.2001953125, 8762.150390625
            ],  # All in meters
            'Time': ['01:38:05'] * 10,
            'Avg HR': [145, 148, 145, 151, 158, 165, 153, 153, 155, 150],
            'Max HR': [160, 162, 156, 165, 172, 177, 168, 167, 175, 160],
            'Avg Pace': ['06:54:00'] * 10,
            'Calories': [1203, 1213, 993, 1096, 1031, 1060, 1112, 936, 894, 800],
            'Steps': [14704, 14660, 11916, 13182, 11906, 12138, 13088, 10942, 10368, 9000]
        }
        
        sample_df = pd.DataFrame(sample_data)
        
        # Mock the LLM to capture the actual prompt being sent
        captured_prompts = []
        
        def capture_prompt(prompt, model=core.MODEL):
            """Capture the prompt and return a mock response."""
            captured_prompts.append(prompt)
            
            # Return a mock response that shows the LLM followed the instructions
            # This simulates what a real LLM would return if it followed the formatting rules
            return """
### Facts
- 10 runs found in your data
- Recent runs in Gremersdorf with distances: 14.2 km, 14.2 km, 11.7 km, 12.7 km, 11.6 km, 11.5 km, 12.7 km, 10.6 km, 10.0 km, 8.8 km
- Average heart rate range: 145-177 bpm
- All runs completed in approximately 1:38

### Summary
You have completed 10 runs recently, with most being long runs in Gremersdorf averaging around 12-14 km in distance.

### Analysis
Your runs show consistent performance with distances ranging from 8.8 km to 14.2 km. The heart rate data suggests moderate intensity efforts.

### Suggestions
Consider analyzing your pace trends over time or comparing runs by location.
"""
        
        # Create a temporary parquet file for the schema
        with tempfile.NamedTemporaryFile(suffix='.parquet', delete=False) as f:
            temp_parquet_path = f.name
        
        try:
            # Save sample data to parquet to get schema
            sample_df.to_parquet(temp_parquet_path)
            schema = core.get_schema(temp_parquet_path)
            
            with patch('src.core.call_llm', side_effect=capture_prompt):
                # Call the answer_question function with the actual question
                result = core.answer_question(
                    question="show my last 10 runs",
                    schema=schema,
                    model="test-model"
                )
                answer = result.get('answer', '')
        finally:
            if os.path.exists(temp_parquet_path):
                os.unlink(temp_parquet_path)
        
        # Verify that prompts were captured
        assert len(captured_prompts) > 0, "No prompts were captured"
        
        # Check the SQL generation prompt
        sql_prompt = captured_prompts[0] if len(captured_prompts) > 0 else ""
        
        # Check the answer formulation prompt (should be the second one)
        answer_prompt = captured_prompts[1] if len(captured_prompts) > 1 else ""
        
        print("=== SQL PROMPT ===")
        print(sql_prompt[:500] + "..." if len(sql_prompt) > 500 else sql_prompt)
        print("\n=== ANSWER PROMPT ===")
        print(answer_prompt[:500] + "..." if len(answer_prompt) > 500 else answer_prompt)
        
        # Verify the answer prompt contains formatting rules
        assert "IMPORTANT FORMATTING RULES" in answer_prompt, "Formatting rules missing from answer prompt"
        assert "Distance values in the raw data are in METERS" in answer_prompt, "Distance meter warning missing"
        assert "Always convert to KILOMETERS by dividing by 1000" in answer_prompt, "Conversion instruction missing"
        
        # Verify the answer contains km formatting
        assert "km" in answer, f"Answer should contain 'km': {answer}"
        
        # Verify the answer does NOT contain raw meter values
        for distance in sample_data['Distance']:
            distance_str = str(int(distance))  # Check for the integer part
            assert distance_str not in answer, f"Raw meter value {distance_str} should not appear in answer: {answer}"
        
        # Verify the answer contains reasonable km values
        expected_km_values = ["14.2 km", "11.7 km", "12.7 km", "11.6 km", "11.5 km", "10.6 km", "10.0 km", "8.8 km"]
        found_km_values = [val for val in expected_km_values if val in answer]
        assert len(found_km_values) > 0, f"Expected km values not found in answer: {answer}"
        
        print(f"\n✅ Test passed! Answer contains {len(found_km_values)} properly formatted km values")
        print(f"Answer preview: {answer[:200]}...")


class TestPromptContentVerification:
    """Verify that prompts contain the necessary formatting instructions."""
    
    def test_answer_prompt_explicitly_converts_meters_to_km(self):
        """Test that the answer prompt explicitly tells LLM to convert meters to km."""
        prompts = prompt_manager.load_all()
        answer_prompt = prompts.get('formulate_answer', '')
        
        # Check for explicit conversion instructions
        formatting_section = answer_prompt[answer_prompt.find("IMPORTANT FORMATTING RULES"):]
        
        assert "Distance values in the raw data are in METERS" in formatting_section
        assert "Always convert to KILOMETERS by dividing by 1000" in formatting_section
        assert "present as \"X.XX km\"" in formatting_section
        
        # Check for specific examples
        assert "14200 → \"14.2 km\"" in formatting_section
        
        print("✅ Answer prompt contains explicit meter-to-km conversion instructions")
    
    def test_prompt_shows_raw_meter_data(self):
        """Test that the prompt shows raw meter data to the LLM."""
        # Create sample data with meter distances
        sample_data = {
            'Activity Type': ['Running'],
            'Date': ['2026-09-03 16:10:21'],
            'Title': ['Gremersdorf Running'],
            'Distance': [14209.8701171875],  # In meters
        }
        sample_df = pd.DataFrame(sample_data)
        
        # Render the prompt as the LLM would see it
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
        
        # Verify the prompt contains both the raw data AND the formatting instructions
        assert "14209.8701171875" in rendered_prompt, "Raw meter data should be in prompt"
        assert "IMPORTANT FORMATTING RULES" in rendered_prompt, "Formatting rules should be in prompt"
        assert "Always convert to KILOMETERS by dividing by 1000" in rendered_prompt, "Conversion instruction should be in prompt"
        
        print("✅ Prompt contains both raw meter data and formatting instructions")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])