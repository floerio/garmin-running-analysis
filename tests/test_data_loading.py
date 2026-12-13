#!/usr/bin/env python3
"""
Simple test script to verify data loading works without starting Streamlit.
Run this after sync to verify the data is in the correct location.

Usage:
    python tests/test_data_loading.py
"""

import sys
import os

# Add src to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from src import core
from src.core import load_gpx_metadata

import duckdb

print("=" * 60)
print("Testing Data Loading")
print("=" * 60)

# Test 1: Check paths
print(f"\n✓ DATA_DIR: {core.DATA_DIR}")
print(f"✓ PARQUET_FILE: {core.PARQUET_FILE}")
print(f"✓ SPLITS_PARQUET_FILE: {core.SPLITS_PARQUET_FILE}")
print(f"✓ GPX_DIR: {core.GPX_DIR}")

# Test 2: Check files exist
print("\n--- Checking Files ---")
if os.path.exists(core.PARQUET_FILE):
    print(f"✓ data.parquet exists")
else:
    print(f"✗ data.parquet NOT FOUND at {core.PARQUET_FILE}")
    sys.exit(1)

if os.path.exists(core.SPLITS_PARQUET_FILE):
    print(f"✓ splits.parquet exists")
else:
    print(f"✗ splits.parquet NOT FOUND at {core.SPLITS_PARQUET_FILE}")
    sys.exit(1)

# Test 3: Load data with DuckDB (same as Run Explorer does)
print("\n--- Testing DuckDB Query (Run Explorer logic) ---")
try:
    conn = duckdb.connect()
    
    # This is exactly what Run Explorer does
    data_parquet = core.PARQUET_FILE
    splits_parquet = core.SPLITS_PARQUET_FILE
    
    conn.execute(f"CREATE VIEW data AS SELECT * FROM read_parquet('{data_parquet}')")
    conn.execute(f"CREATE VIEW splits AS SELECT * FROM read_parquet('{splits_parquet}')")
    
    activities_df = conn.execute("SELECT COUNT(*) as count FROM data").df()
    splits_df = conn.execute("SELECT COUNT(*) as count FROM splits").df()
    
    print(f"✓ Activities loaded: {activities_df['count'].iloc[0]}")
    print(f"✓ Splits loaded: {splits_df['count'].iloc[0]}")
    
    # Test a sample query
    sample = conn.execute("SELECT activity_id, Date, Title, Distance FROM data LIMIT 3").df()
    print(f"\n✓ Sample activities:")
    for _, row in sample.iterrows():
        print(f"  - {row['activity_id']}: {row['Title']} ({row['Date']})")
    
    conn.close()
except Exception as e:
    print(f"✗ DuckDB query failed: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# Test 4: Check GPX metadata
print("\n--- Checking GPX Metadata ---")
try:
    metadata = load_gpx_metadata()
    print(f"✓ GPX metadata loaded: {len(metadata)} entries")
    if len(metadata) > 0:
        print(f"  First entry: {metadata.iloc[0]['activity_id']}")
except Exception as e:
    print(f"✗ GPX metadata load failed: {e}")
    sys.exit(1)

print("\n" + "=" * 60)
print("✅ All tests passed!")
print("Your data is correctly loaded and accessible.")
print("=" * 60)
