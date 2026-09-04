# Business Glossary

This glossary defines running-specific terms, Garmin metric names, and common
user phrasings. The LLM uses this context to correctly interpret informal or
ambiguous questions and map them to the right columns in the data.

---

## Formatting Conventions for Answers

**Distance Units:** Always present running distances in **kilometres (km)**. **IMPORTANT:** The raw Garmin data contains distances in meters (e.g., 14200 = 14.2 km). Always convert to kilometres by dividing by 1000 before presenting in answers. Never present running distances in meters in final answers. Format with 1-2 decimal places (e.g., "14.2 km", "8.76 km").

**Pace Format:** Present pace as **MM:SS per km** (e.g., "5:30/km", "4:45/km"). This is the standard format runners understand.

**Heart Rate Format:** Present as whole numbers with "bpm" suffix (e.g., "145 bpm", "172 bpm").

**Elevation Format:** Present in **meters (m)** as whole numbers (e.g., "50 m ascent", "100 m descent").

**Duration Format:** Use **HH:MM:SS** for long activities (e.g., "1:38:25") or **MM:SS** for shorter ones (e.g., "45:30").

**Decimal Separator:** Always use **dot (.)** as decimal separator in numeric presentations (e.g., "14.2 km" not "14,2 km").

**Unit Clarity:** Always include units in answers (km, bpm, m, etc.) to avoid ambiguity.

---

## Activity Types and Locations

## Easy Run / Recovery Run / Zone 2
**Refers to:** A low-intensity aerobic run.
**Maps to:** Activities where `Avg HR` is below approximately 145 bpm, or pace is slower than 6:00 min/km.
**Notes:** Users may say "easy runs", "recovery runs", or "Z2 runs". These are interchangeable.

## Hard Run / Tempo Run / Threshold Run / Speed Work
**Refers to:** A high-intensity run.
**Maps to:** Activities where `Avg HR` is above approximately 165 bpm, or `Training Stress Score®` is high (above 80).
**Notes:** Users may say "hard sessions", "tempo", "intervals", or "quality runs".

## Long Run
**Refers to:** A run with distance above approximately 15 km.
**Maps to:** Activities where `Distance` > 15.0 (after converting comma decimal separator with REPLACE("Distance", ',', '.')).
**Notes:** Users may say "long runs" or "LR". Present distances in answers as "X.XX km" format.

## Race / Competition
**Refers to:** A race or competitive event.
**Maps to:** Activities where `Title` contains words like "Race", "Marathon", "HM", "10K", "5K", or similar race-distance keywords.
**Notes:** Users may say "race", "competition", "event", or refer to specific distances like "my last marathon".

## Trail Run
**Refers to:** An off-road running activity.
**Maps to:** `Activity Type` = 'Trail Running', or `Title` containing "Trail".

## Indoor Run / Treadmill
**Refers to:** A run performed on a treadmill or indoor track.
**Maps to:** `Activity Type` = 'Indoor Running'.

## Hamburg / Home
**Refers to:** Runs performed in Hamburg — the primary training location.
**Maps to:** The majority of activities (no explicit location column; Hamburg is the default location when not otherwise specified).

## Gremersdorf
**Refers to:** Runs performed in Gremersdorf — a secondary training location.
**Maps to:** Activities with `Title` containing "Gremersdorf", or runs from known Gremersdorf dates.

## Kungälv
**Refers to:** Runs performed in Kungälv, Sweden.
**Maps to:** Activities with `Title` containing "Kungälv" or "Kungalv".

## TSS / Training Stress Score
**Refers to:** The overall training load of a session.
**Maps to:** `Training Stress Score®`
**Notes:** Higher values mean more physiological stress. A hard marathon effort might score 250+; an easy hour around 50.

## NP / Normalized Power
**Refers to:** The effort-adjusted power output.
**Maps to:** `Normalized Power® (NP®)`

## HR / Heart Rate
**Refers to:** Heart rate during a run.
**Maps to:** `Avg HR` (average) and `Max HR` (peak). Users may ask about "average heart rate", "HR", "bpm", "pulse".

## Cadence / Steps Per Minute / SPM
**Refers to:** Running cadence.
**Maps to:** `Avg Run Cadence` (average steps per minute) and `Max Run Cadence`.

## Pace
**Refers to:** Speed expressed as time per kilometre (MM:SS format).
**Maps to:** `Avg Pace` (average), `Best Pace` (fastest). Users may say "how fast", "what pace", "speed".
**Notes:** Pace values use a comma decimal separator in the raw CSV and are stored as strings in MM:SS format. Use safe_pace_to_seconds() for numeric comparisons.

## Vertical Oscillation / Bounce
**Refers to:** The vertical movement of the runner's torso per step.
**Maps to:** `Avg Vertical Oscillation` (in centimetres).

## Ground Contact Time / GCT
**Refers to:** Time the foot spends on the ground per step.
**Maps to:** `Avg Ground Contact Time` (in milliseconds).

## GAP / Grade-Adjusted Pace
**Refers to:** Pace adjusted for elevation gradient.
**Maps to:** `Avg GAP`

## Aerobic TE / Training Effect
**Refers to:** Garmin's measure of the cardiovascular benefit of a session.
**Maps to:** `Aerobic TE` (scale 0–5).

## Body Battery
**Refers to:** Garmin's energy reserve metric.
**Maps to:** `Body Battery Drain` — how much energy was consumed during the activity (negative values mean drain).

## Split / Lap / Interval
**Refers to:** A segment or portion of an activity, typically 500m or 1km for running.
**Maps to:** Data in the `splits.csv` or `splits.parquet` table. Each activity can have multiple splits.
**Notes:** Users may ask about "splits", "laps", "intervals", or "kilometre splits". Use the splits table to analyze performance within an activity.

## Split Pace / Lap Pace
**Refers to:** The pace for a specific split or lap of an activity.
**Maps to:** `split_distance_m` and `split_time_s` in the splits table. Calculate pace as (split_time_s / split_distance_m) * 1000 to get seconds per km, then convert to MM:SS/km format.
**Notes:** Split pace allows analysis of pace variation within a single activity.

## Split Heart Rate / Lap Heart Rate
**Refers to:** Heart rate during a specific split or lap.
**Maps to:** `avg_hr` and `max_hr` in the splits table.

## Split Analysis / Lap Analysis
**Refers to:** Analysis of performance across different segments of an activity.
**Maps to:** Queries joining the activities table with the splits table using `activity_id`.
**Notes:** Use splits to identify where an athlete slowed down, sped up, or had heart rate changes during a run.

## Negative Splits / Positive Splits
**Refers to:** Running strategy where splits get faster (negative) or slower (positive) over time.
**Maps to:** Compare `split_time_s` values across splits for the same activity. Negative splits mean each subsequent split is faster than the previous.
**Notes:** A negative split race strategy means running the second half faster than the first half.

## Elevation / Ascent / Climb
**Refers to:** Total height gained during a run.
**Maps to:** `Total Ascent` (metres gained). Users may also ask about `Total Descent` for descent.
