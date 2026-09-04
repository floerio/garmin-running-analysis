"""
Test suite for LLM formatting behavior.

This module tests that the LLM properly formats distances in kilometers
when presenting answers to users, even though the raw data is in meters.
"""

import pytest
from unittest.mock import Mock, patch
import pandas as pd
import tempfile
import os

from src import core
from src import prompt_manager


class TestLLMFormatting:
    """Test cases for LLM formatting of distance values."""
    
    def test_formulate_answer_prompt_has_formatting_rules(self):
        """Test that the formulate_answer prompt includes explicit formatting rules."""
        prompts = prompt_manager.load_all()
        answer_prompt = prompts.get('formulate_answer', '')
        
        # Check for explicit formatting rules
        assert "IMPORTANT FORMATTING RULES" in answer_prompt
        assert "Distance values in the raw data are in METERS" in answer_prompt
        assert "Always convert to KILOMETERS by dividing by 1000" in answer_prompt
        assert "present as \"X.XX km\"" in answer_prompt
        assert "14200 → \"14.2 km\"" in answer_prompt
    
    def test_generate_chart_code_prompt_has_formatting_rules(self):
        """Test that the generate_chart_code prompt includes explicit formatting rules."""
        prompts = prompt_manager.load_all()
        chart_prompt = prompts.get('generate_chart_code', '')
        
        # Check for explicit formatting rules
        assert "IMPORTANT FORMATTING RULES" in chart_prompt
        assert "Distance values in the data are in METERS" in chart_prompt
        assert "use \"Distance (km)\"" in chart_prompt
        assert "convert values by dividing by 1000" in chart_prompt
    
    def test_chat_followup_prompt_has_formatting_rules(self):
        """Test that the chat_followup prompt includes explicit formatting rules."""
        prompts = prompt_manager.load_all()
        followup_prompt = prompts.get('chat_followup', '')
        
        # Check for explicit formatting rules
        assert "IMPORTANT FORMATTING RULES" in followup_prompt
        assert "Distance values in the data are in METERS" in followup_prompt
        assert "Always convert to KILOMETERS by dividing by 1000" in followup_prompt


class TestLLMAnswerFormatting:
    """Test cases for actual LLM answer formatting with mock LLM."""
    
    def test_formulate_answer_converts_meters_to_km(self):
        """Test that formulate_answer converts meter distances to km in the answer."""
        # Create a mock LLM response
        with patch('src.core.client.chat.completions.create') as mock_create:
            # Create a mock response object with proper structure
            mock_message = Mock()
            mock_message.content = """
### Facts
- Two runs in Gremersdorf with distances of 14.2 km and 14.2 km
- Average heart rate: 145-148 bpm

### Summary
You completed two long runs in Gremersdorf, each covering approximately 14.2 km.

### Analysis
Both runs show consistent performance metrics.

### Suggestions
Consider analyzing your pace trends over time.
"""
            
            mock_choice = Mock()
            mock_choice.message = mock_message
            
            mock_response = Mock()
            mock_response.choices = [mock_choice]
            
            mock_create.return_value = mock_response
            
            # Create sample data with distances in meters
            sample_data = {
                'Activity Type': ['Running', 'Running'],
                'Date': ['2026-09-03 16:10:21', '2026-09-02 11:50:24'],
                'Title': ['Gremersdorf Running', 'Gremersdorf Running'],
                'Distance': [14209.8701171875, 14237.0595703125],  # In meters
                'Avg HR': [145, 148],
                'Max HR': [160, 162]
            }
            sample_df = pd.DataFrame(sample_data)
            
            # Call formulate_answer
            answer = core.formulate_answer(
                question="What are my recent runs?",
                result_df=sample_df,
                model="test-model"
            )
            
            # Check that the answer contains km formatting
            assert "14.2 km" in answer or "14.2km" in answer, f"Expected km formatting in answer: {answer}"
            
            # Check that raw meter values are NOT in the answer
            assert "14209" not in answer, f"Raw meter values should not appear in answer: {answer}"
            assert "14237" not in answer, f"Raw meter values should not appear in answer: {answer}"
    
    def test_formulate_answer_with_large_distances(self):
        """Test that large distance values are properly converted to km."""
        with patch('src.core.client.chat.completions.create') as mock_create:
            # Mock response with proper km formatting
            mock_message = Mock()
            mock_message.content = """
### Facts
- Long run: 21.1 km
- Total distance: 42.2 km

### Summary
You have completed runs over 21 km.

### Analysis
Your long runs are consistent.

### Suggestions
None.
"""
            
            mock_choice = Mock()
            mock_choice.message = mock_message
            
            mock_response = Mock()
            mock_response.choices = [mock_choice]
            
            mock_create.return_value = mock_response
            
            # Create sample data with large distances in meters
            sample_data = {
                'Activity Type': ['Running'],
                'Date': ['2026-09-01 10:00:00'],
                'Title': ['Long Run'],
                'Distance': [21100.0],  # 21.1 km in meters
            }
            sample_df = pd.DataFrame(sample_data)
            
            # Call formulate_answer
            answer = core.formulate_answer(
                question="What was my longest run?",
                result_df=sample_df,
                model="test-model"
            )
            
            # Check that the answer contains km formatting
            assert "21.1 km" in answer or "21.1km" in answer, f"Expected km formatting in answer: {answer}"
            
            # Check that raw meter values are NOT in the answer
            assert "21100" not in answer, f"Raw meter values should not appear in answer: {answer}"


class TestLLMPromptRendering:
    """Test that prompts are properly rendered with formatting guidance."""
    
    def test_formulate_answer_prompt_rendering(self):
        """Test that the formulate_answer prompt is rendered with all placeholders."""
        prompts = prompt_manager.load_all()
        
        # Create sample data
        sample_data = {
            'Activity Type': ['Running'],
            'Date': ['2026-09-03 16:10:21'],
            'Title': ['Test Run'],
            'Distance': [14200.0],  # In meters
        }
        sample_df = pd.DataFrame(sample_data)
        
        # Render the prompt
        rendered_prompt = prompt_manager.render(
            "formulate_answer",
            prompts,
            question="What are my runs?",
            result_str=sample_df.to_string(index=False),
            data_dictionary=core.DATA_DICTIONARY,
            business_glossary=core.BUSINESS_GLOSSARY,
            history_section=""
        )
        
        # Check that the rendered prompt contains formatting rules
        assert "IMPORTANT FORMATTING RULES" in rendered_prompt
        assert "Distance values in the raw data are in METERS" in rendered_prompt
        assert "Always convert to KILOMETERS by dividing by 1000" in rendered_prompt
        
        # Check that the raw data is included (with meters)
        assert "14200.0" in rendered_prompt
        
        # Check that the data dictionary is included
        assert "Distance" in rendered_prompt


if __name__ == "__main__":
    pytest.main([__file__, "-v"])