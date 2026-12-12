# Garmin Personal API Implementation Summary

## 🎯 Overview

This document summarizes the implementation of **Garmin Personal API** integration for the Garmin Running Analysis project, replacing the old CSV-based import workflow with direct API-based data ingestion.

**Key Change:** The app now uses Garmin's **official Personal API** instead of manual CSV uploads or the unofficial `garminconnect` library.

---

## ✅ Changes Made

### 1. **New Files Created**

| File | Purpose | Status |
|------|---------|--------|
| `src/garmin_personal_api_client.py` | Wrapper for Garmin Personal API authentication and data fetching | ✅ Created |
| `src/data_sync.py` | Main sync logic - fetches from Personal API, saves directly to Parquet | ✅ Created |

### 2. **Files Modified**

| File | Changes | Status |
|------|---------|--------|
| `requirements.txt` | Added `garmin-connect-personal-api-python`, removed `garminconnect` | ✅ Modified |
| `src/core.py` | Removed CSV constants, `ensure_parquet()`, CSV upload functions | ✅ Modified |
| `pages/config.py` | Updated to use Personal API, removed old Garmin sync code | ✅ Modified |
| `app.py` | Removed `ensure_parquet()` call, added data existence check | ✅ Modified |
| `src/garmin_sync.py` | Updated CLI to use new DataSync class | ✅ Modified |
| `pages/run_explorer.py` | Updated GPX download to use Personal API | ✅ Modified |

### 3. **Files Deprecated (Kept for Compatibility)**

| File | Status | Notes |
|------|--------|-------|
| `src/garmin_client.py` | ⚠️ Deprecated | Old `garminconnect` library wrapper. Can be removed after testing. |

---

## 📋 Architecture Changes

### **Old Architecture (CSV-Based)**
```
User Upload CSV → Save to data.csv → CSV→Parquet Conversion → Query Parquet
                       ↓
                 (Manual process, error-prone)
```

### **New Architecture (API-Based)**
```
Garmin Personal API → Fetch Activities → Transform → Save to Parquet → Query Parquet
                              ↓
                        (Automatic, efficient)
                              ↓
                       Includes: Activities, Splits, GPX
```

### **Key Improvements**

1. **No CSV Intermediate**: Data flows directly from API to Parquet
2. **Official API**: Uses Garmin's supported Personal API
3. **All Data Types**: Activities, splits (from FIT files), laps (from FIT files), GPX (converted from FIT)
4. **Simpler Code**: Fewer conversion steps, less error-prone
5. **Better Performance**: Direct DataFrame → Parquet is faster
6. **No External Dependencies**: FIT-to-GPX conversion uses only `fitdecode` (no `fit2gpx`)

---

## 🔧 Configuration Changes

### **Environment Variables**

**Remove:**
```bash
GARMIN_EMAIL=<email>
GARMIN_PASSWORD=<password>
```

**Add:**
```bash
GARMIN_PERSONAL_API_KEY=<your-personal-api-key>
```

**Get your Personal API key:**
1. Go to: https://connect.garmin.com/app/settings/personalApiToken
2. Click "Create Personal API Key"
3. Copy the key and add to your `.env` file

### **requirements.txt**
```diff
- garminconnect
+ garmin-connect-personal-api-python>=1.0.0
+ fitdecode
```

**New dependency:** `fitdecode` is used for:
- Parsing FIT files to extract splits/laps
- Converting FIT files to GPX format

---

## 📊 Data Flow

### **Activity Data**
1. `GarminPersonalApiWrapper.get_activities()` → Fetches activity list
2. For each activity:
   - `get_activity_detail()` → Fetches full detail including `splitDTOs` and `lapDTOs`
   - `_transform_activity()` → Converts to our standard format
   - `_transform_split()` → Converts splits to our standard format
3. DataFrames created and saved directly to Parquet

### **GPX Files**
1. `download_activity_zip()` → Downloads activity as ZIP (contains FIT file)
2. `_convert_fit_to_gpx()` → Converts FIT to GPX (Personal API only provides FIT, not GPX)
3. `_extract_gpx_from_zip()` → Extracts/converts GPX from ZIP
4. `_update_gpx_metadata()` → Updates metadata Parquet file

**Note:** The Personal API only returns FIT files in ZIP archives, not GPX. We auto-convert FIT → GPX.

### **File Outputs**
- `data_files/data.parquet` → Main activities data
- `data_files/splits.parquet` → Split/lap data
- `data_files/gpx_files/{activity_id}.gpx` → GPX files
- `data_files/gpx_metadata.parquet` → GPX metadata

---

## 🎯 API Endpoints Used

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/activitylist-service/activities/search/activities` | GET | Fetch activity list |
| `/activity-service/activity/{activityId}` | GET | Fetch activity detail (includes splitDTOs, lapDTOs) |
| `/download-service/files/activity/{activityId}` | GET | Download activity ZIP (contains FIT file, converted to GPX) |

---

## 🔄 Sync Modes

### **1. Incremental Sync** (`rebuild=False`)
- Fetches all activities from Garmin
- Identifies new activities not in local Parquet
- Only processes and saves new activities
- Preserves existing data

### **2. Full Rebuild** (`rebuild=True`)
- Deletes existing Parquet files
- Fetches all activities from Garmin
- Processes and saves all activities
- Creates fresh dataset

### **Usage**
```python
from src.data_sync import DataSync

sync = DataSync()

# Incremental sync
sync.sync(rebuild=False, sync_gpx=True)

# Full rebuild
sync.sync(rebuild=True, sync_gpx=True)

sync.close()
```

---

## 🧪 Testing

### **Test 1: API Client**
```bash
cd /Users/oliver/Projects/garmin-running-analysis
.venv/bin/python -c "
from src.garmin_personal_api_client import GarminPersonalApiWrapper
api = GarminPersonalApiWrapper()
activities = api.get_activities(limit=5)
print(f'Fetched {len(activities)} activities')
if activities:
    detail = api.get_activity_detail(activities[0]['activityId'])
    print(f'Has splitDTOs: {\"splitDTOs\" in detail}')
    print(f'Has lapDTOs: {\"lapDTOs\" in detail}')
api.close()
"
```

### **Test 2: Data Sync**
```bash
.venv/bin/python -c "
from src.data_sync import DataSync
sync = DataSync()
success = sync.sync(rebuild=False, sync_gpx=False)
print(f'Sync successful: {success}')
sync.close()
"
```

### **Test 3: Full Rebuild**
```bash
.venv/bin/python -c "
from src.data_sync import DataSync
sync = DataSync()
success = sync.sync(rebuild=True, sync_gpx=False)
print(f'Rebuild successful: {success}')
sync.close()
"
```

### **Test 4: CLI Sync**
```bash
.venv/bin/python -m src.garmin_sync
# Or with rebuild:
.venv/bin/python -m src.garmin_sync --rebuild
# Or without GPX:
.venv/bin/python -m src.garmin_sync --no-gpx
```

---

## 📁 File Structure Changes

### **Before**
```
data_files/
├── data.csv          # CSV (intermediate)
├── data.parquet      # Parquet (from CSV)
├── splits.csv        # CSV (intermediate)
├── splits.parquet    # Parquet (from CSV)
└── gpx_files/
    └── *.gpx        # GPX files
```

### **After**
```
data_files/
├── data.parquet      # Parquet (direct from API)
├── splits.parquet    # Parquet (direct from API)
├── gpx_files/
    └── *.gpx        # GPX files (from API ZIPs)
└── gpx_metadata.parquet  # GPX metadata
```

**Note:** CSV files are no longer created by default. They can be generated from Parquet if needed for debugging.

---

## ⚠️ Important Notes

### **1. Personal API Key Required**
- You **must** create a Personal API key at https://connect.garmin.com/app/settings/personalApiToken

### **2. Personal API Limitations**
The Personal API has some differences from the old Connect API:
- **No direct split endpoint**: Individual splits are only available in FIT files (not via API)
- **No direct GPX download**: GPX must be converted from FIT files in ZIP archives
- **Rate limiting**: 100 requests per minute (we handle this with delays)

Our implementation works around these limitations by:
- Parsing FIT files to extract splits/laps
- Converting FIT → GPX automatically
- Adding rate limiting delays between requests
- The old `GARMIN_EMAIL`/`GARMIN_PASSWORD` credentials are **no longer used**

### **2. GPX Files are ZIPs**
- The Personal API returns activities as ZIP files containing the GPX
- The sync process automatically extracts the GPX from the ZIP
- The ZIP file is deleted after extraction

### **3. Rate Limiting**
- Add delays between requests (default: 0.5 seconds)
- The Personal API has rate limits
- Too many rapid requests may result in 429 errors

### **4. Token Caching**
- The Personal API client caches tokens at `~/.config/garmin/connect-personal-api-bearer-token.json`
- Ensure this directory is writable in Docker containers
- Tokens are valid for ~1 year but may be revoked earlier

### **5. Field Units**
The Personal API uses these units:
- **Distances**: meters
- **Stride length**: centimeters (divided by 100 in our code)
- **Speed**: meters/second
- **Duration**: seconds
- **Heart rate**: bpm

---

## 📝 Migration Checklist

### **For Users**
- [ ] Create Personal API key at Garmin Connect
- [ ] Add `GARMIN_PERSONAL_API_KEY` to `.env`
- [ ] Remove `GARMIN_EMAIL` and `GARMIN_PASSWORD` from `.env` (optional)
- [ ] Run `pip install garmin-connect-personal-api-python`
- [ ] Test sync with "Sync New Activities" button
- [ ] Verify data appears in app

### **For Developers**
- [ ] All new files created
- [ ] All existing files updated
- [ ] Old CSV-related code removed
- [ ] Tests passing
- [ ] Documentation updated

---

## 🔍 Verification Checklist

| Task | Command | Expected Result |
|------|---------|-----------------|
| API client imports | `.venv/bin/python -c "from src.garmin_personal_api_client import GarminPersonalApiWrapper"` | ✅ No errors |
| Data sync imports | `.venv/bin/python -c "from src.data_sync import DataSync"` | ✅ No errors |
| Core imports | `.venv/bin/python -c "from src import core"` | ✅ No errors |
| Config imports | `.venv/bin/python -c "from pages import config"` | ✅ No errors |
| App imports | `.venv/bin/python -c "import app"` | ✅ No errors |
| API fetch test | `.venv/bin/python -c "from src.garmin_personal_api_client import GarminPersonalApiWrapper; a=GarminPersonalApiWrapper(); print(a.get_activities(limit=1))"` | ✅ Returns activities |
| Sync test | `.venv/bin/python -m src.garmin_sync --no-gpx` | ✅ Sync completes |

---

## 🚀 Next Steps

1. **Test the implementation** with your Personal API key
2. **Verify data integrity** - check that all activities, splits, and GPX files are imported correctly
3. **Update documentation** - update `documentation/PROJECT.md` and `README.md`
4. **Monitor for issues** - watch for any errors in the first few days of use
5. **Consider removing** `src/garmin_client.py` after confirming the new implementation works

---

## 📞 Support

If you encounter issues:

1. **Check the logs** - `logs/app.log`
2. **Verify API key** - Ensure `GARMIN_PERSONAL_API_KEY` is set correctly
3. **Test API access** - Use `gc-personal` CLI to verify your key works:
   ```bash
   .venv/bin/python -m garmin_personal_api.cli profile-settings --api-key <your-key>
   ```
4. **Check rate limits** - If you get 429 errors, increase the `gpx_delay` parameter

---

## 📚 References

- **Garmin Personal API Docs**: https://developer.garmin.com/gc-developer-program/personal/swagger-docs/
- **Official Python Client**: https://github.com/garmin/connect-personal-api-python
- **Create API Key**: https://connect.garmin.com/app/settings/personalApiToken

---

**Implementation Date:** 2026-12-12  
**Status:** ✅ Complete (awaiting testing)
