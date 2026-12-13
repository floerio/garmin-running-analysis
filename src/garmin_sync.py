#!/usr/bin/env python3
"""
CLI interface for Garmin activity synchronization using Personal API.

Usage:
    python -m src.garmin_sync
    
    Optional arguments:
    --rebuild        Delete existing data and reimport everything
    --no-gpx         Skip GPX file downloads
    --limit N        Import only the N most recent activities (use with --rebuild for clean start)
    
This will fetch activities from Garmin Personal API and save directly to Parquet.
"""

import sys
import argparse
import logging
import os
from dotenv import load_dotenv
from src.data_sync import DataSync

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description='Sync activities from Garmin Personal API'
    )
    parser.add_argument(
        '--rebuild',
        action='store_true',
        help='Delete existing data and reimport everything'
    )
    parser.add_argument(
        '--no-gpx',
        action='store_true',
        help='Skip GPX file downloads'
    )
    parser.add_argument(
        '--limit',
        type=int,
        default=None,
        help='Maximum number of activities to import (default: all)'
    )
    args = parser.parse_args()

    print("🏃 Garmin Running Analysis - Activity Sync (Personal API)")
    print("=" * 60)
    
    try:
        sync = DataSync()
        
        def progress_callback(current, total, message):
            print(f"  [{current}/{total}] {message}")
        
        # Perform sync
        success = sync.sync(
            progress_callback=progress_callback,
            rebuild=args.rebuild,
            sync_gpx=not args.no_gpx,
            limit=args.limit
        )
        sync.close()
        
        if success:
            print("\n✅ Sync completed successfully!")
            return 0
        else:
            print("\n❌ Sync failed. Check logs for details.")
            return 1
            
    except Exception as e:
        logger.error(f"Error during sync: {e}", exc_info=True)
        print(f"\n❌ Error during sync: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
