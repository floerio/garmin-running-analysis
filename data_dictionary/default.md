# Data Dictionary

## Formatting Guidelines for LLM Answers

**Distance Values:** Always present running/cycling distances in kilometres with 1-2 decimal places (e.g., "14.2 km", "8.76 km"). Never use meters for running distances unless explicitly requested. If source data contains meters, convert to kilometres by dividing by 1000.

**Pace Values:** Present in MM:SS per km format (e.g., "5:30/km", "4:45/km").

**Heart Rate:** Present as whole numbers with "bpm" suffix (e.g., "145 bpm").

**Elevation:** Present in meters with whole numbers (e.g., "50 m ascent", "100 m descent").

**Duration:** Present in HH:MM:SS format for long durations, or MM:SS for shorter ones.

**Decimal Formatting:** Use dot (.) as decimal separator in all numeric presentations (e.g., "14.2 km" not "14,2 km").

---

## Activities Table (data.csv / data.parquet)

The main activities table contains one row per activity with summary metrics.

### Activity Type
**Label:** Activity Type
**Description:** The type of physical activity (e.g. Running, Trail Running, Indoor Running, Cycling, Walking). Use exact values in WHERE clauses — they are case-sensitive.

### Date
**Label:** Date
**Description:** Date and time when the activity started, format YYYY-MM-DD HH:MM:SS. Use strftime or date_trunc for grouping by day, month, or year.

### Title
**Label:** Title
**Description:** User-given name or description of the activity (e.g. "Hamburg Morning Run", "Race"). Free text — use ILIKE for fuzzy matching.

### Distance
**Label:** Distance (meters in raw data, present as km in answers)
**Description:** Total distance covered. **IMPORTANT:** The raw data from Garmin Connect API contains distances in **meters** (e.g., 14200 for 14.2 km). When presenting distances in answers, **ALWAYS convert to kilometres** by dividing by 1000 and format as "X.XX km" (e.g., "14.2 km", "8.76 km") with 1-2 decimal places. Never present running distances in meters in final answers — always convert to kilometres for user readability.

### Time
**Label:** Duration (HH:MM:SS)
**Description:** Total duration of the activity in HH:MM:SS format. Use epoch/interval functions to compare durations numerically.

### Avg HR
**Label:** Average Heart Rate (bpm)
**Description:** Average heart rate in beats per minute. Useful for intensity analysis; typical easy-run range is 130–150 bpm.

### Max HR
**Label:** Maximum Heart Rate (bpm)
**Description:** Peak heart rate in beats per minute recorded during the activity.

### Calories
**Label:** Calories (kcal)
**Description:** Total calories burned during the activity.

### Steps
**Label:** Total Steps
**Description:** Total number of steps taken during the activity.

### Total Ascent
**Label:** Total Ascent (m)
**Description:** Total elevation gain in metres. Relevant for hilly or trail runs.

### Total Descent
**Label:** Total Descent (m)
**Description:** Total elevation loss in metres.

### Avg Run Cadence
**Label:** Average Cadence (spm)
**Description:** Average running cadence in steps per minute. Optimal range is generally 170–180 spm.

### Max Run Cadence
**Label:** Maximum Cadence (spm)
**Description:** Maximum running cadence in steps per minute during the activity.

### Avg Stride Length
**Label:** Average Stride Length (m)
**Description:** Average stride length in metres. Longer strides at lower cadence can indicate fatigue.

### Training Stress Score
**Label:** Training Stress Score (TSS)
**Description:** Garmin Training Stress Score — measures workout intensity and volume. Higher TSS means more physiological stress.

### Body Battery Drain
**Label:** Body Battery Drain
**Description:** Change in Garmin Body Battery energy reserves. Negative values (e.g. -15) indicate energy drained. Raw values in the CSV may include a leading quote (e.g. `'-15`) — handled by ignore_errors=true on CSV load.

### Moving Time
**Label:** Moving Time (HH:MM:SS)
**Description:** Total time spent actively moving, excluding pauses, in HH:MM:SS format.

### Elapsed Time
**Label:** Elapsed Time (HH:MM:SS)
**Description:** Total wall-clock time from start to finish including pauses, in HH:MM:SS format.

### Min Elevation
**Label:** Minimum Elevation (m)
**Description:** Lowest elevation point reached during the activity, in metres above sea level.

### Max Elevation
**Label:** Maximum Elevation (m)
**Description:** Highest elevation point reached during the activity, in metres above sea level.

### activity_id
**Label:** Activity ID
**Description:** Unique identifier for the activity. Used as a foreign key to link to the splits table.

---

## Splits Table (splits.csv / splits.parquet)

The splits table contains detailed lap/split data for each activity. Each split represents a segment of an activity (typically 500m or 1km for running).

### activity_id
**Label:** Activity ID
**Description:** Unique identifier linking splits to their parent activity in the main activities table. Use this for JOIN operations between activities and splits tables.

### split_number
**Label:** Split Number
**Description:** Sequential number of the split within the activity (1, 2, 3, ...).

### split_distance_m
**Label:** Split Distance (meters in raw data, present as km in answers)
**Description:** Distance covered in this split. **IMPORTANT:** Raw data is in meters. When presenting in answers, **ALWAYS convert to kilometres** by dividing by 1000 and format as "X.XX km".

### split_time_s
**Label:** Split Time (seconds)
**Description:** Duration of this split in seconds. Convert to MM:SS or HH:MM:SS format for presentation.

### avg_hr
**Label:** Average Heart Rate (bpm)
**Description:** Average heart rate during this split in beats per minute.

### max_hr
**Label:** Maximum Heart Rate (bpm)
**Description:** Peak heart rate during this split in beats per minute.

### start_time
**Label:** Split Start Time
**Description:** Timestamp when this split started (ISO format from Garmin).

### end_time
**Label:** Split End Time
**Description:** Timestamp when this split ended. May be empty if not provided by Garmin.

### avg_pace
**Label:** Average Pace (m/s)
**Description:** Average speed in meters per second during this split. Convert to MM:SS/km format for presentation using pace conversion functions.

### avg_cadence
**Label:** Average Cadence (spm)
**Description:** Average running cadence (steps per minute) during this split.

### max_cadence
**Label:** Maximum Cadence (spm)
**Description:** Peak cadence during this split.

### avg_stride_length
**Label:** Average Stride Length (m)
**Description:** Average stride length in meters during this split.

### elevation_gain_m
**Label:** Split Elevation Gain (m)
**Description:** Elevation gained during this split in meters.

### elevation_loss_m
**Label:** Split Elevation Loss (m)
**Description:** Elevation lost during this split in meters.

### calories
**Label:** Split Calories (kcal)
**Description:** Calories burned during this split.

### steps
**Label:** Split Steps
**Description:** Number of steps taken during this split.

### lap_index
**Label:** Lap Index
**Description:** Lap number from Garmin (may differ from split_number).

### intensity_type
**Label:** Intensity Type
**Description:** Garmin's classification of the split intensity (e.g., "INTERVAL", "ACTIVE", "WARMUP", "COOLDOWN").

### message_index
**Label:** Message Index
**Description:** Index from Garmin's message system for this split.
