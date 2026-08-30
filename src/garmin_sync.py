#!/usr/bin/env python3
"""
CLI interface for Garmin activity synchronization.

Usage:
    python -m src.garmin_sync
    
This will fetch new activities from Garmin Connect and update data.csv.
"""

import sys
import logging
import os
from dotenv import load_dotenv
from src.garmin_client import sync_garmin_activities

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

def main():
    """Main CLI entry point."""
    print("🏃 Garmin Running Analysis - Activity Sync")
    print("=" * 50)
    
    try:
        # Perform sync
        success = sync_garmin_activities()
        
        if success:
            print("✅ Sync completed successfully!")
            return 0
        else:
            print("❌ Sync failed. Check logs for details.")
            return 1
            
    except Exception as e:
        print(f"❌ Error during sync: {e}")
        return 1

if __name__ == "__main__":
    sys.exit(main())