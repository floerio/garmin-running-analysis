# Garmin Connect Integration

The Garmin Running Analysis app now includes direct integration with Garmin Connect, allowing you to automatically sync your latest activities without manual CSV exports.

## Features

- **Automatic Activity Sync**: Fetch your latest runs directly from Garmin Connect
- **Duplicate Detection**: Intelligent detection prevents duplicate activities
- **Data Mapping**: All Garmin metrics properly mapped to our analysis format
- **Backup System**: Automatic backups before every sync
- **CLI & UI Support**: Sync via command line or web interface

## Setup

### Requirements

1. **Garmin Connect Account**: You need a valid Garmin Connect account
2. **Credentials**: Your Garmin email and password
3. **Python Dependencies**: `garminconnect` package (included in requirements.txt)

### Configuration

Add your Garmin credentials to `.env`:

```env
GARMIN_EMAIL=your@email.com
GARMIN_PASSWORD=yourpassword
```

## Usage

### CLI Sync

```bash
# Sync latest activities from Garmin Connect
python -m src.garmin_sync
```

This will:
1. Authenticate with Garmin Connect
2. Fetch your latest 100 activities
3. Detect and skip duplicates
4. Update your `data.csv` file
5. Create a backup in `backups/` folder

### Web UI Sync

1. Navigate to the **Config** page
2. Scroll to the **Garmin Connect Sync** section
3. Click **"Check for new activities"** to see what's available
4. Click **"Import new activities"** to sync them

## Data Mapping

Garmin Connect fields → Our CSV format:

| Garmin Field | CSV Field | Notes |
|--------------|-----------|-------|
| `activityName` | `Title` | Activity name |
| `activityType.name` | `Activity Type` | Running, Cycling, etc. |
| `startTimeLocal` | `Date` | Local start time |
| `duration` | `Time` | Converted from seconds |
| `distance` | `Distance` | In kilometers |
| `averageHR` | `Avg HR` | Average heart rate |
| `maxHR` | `Max HR` | Maximum heart rate |
| `averageSpeed` | `Avg Pace` | Calculated from speed |
| `calories` | `Calories` | Calories burned |
| `steps` | `Steps` | Total steps |
| `elevationGain` | `Total Ascent` | Elevation gain |
| `elevationLoss` | `Total Descent` | Elevation loss |
| `avgRunCadence` | `Avg Run Cadence` | Steps per minute |
| `maxRunCadence` | `Max Run Cadence` | Maximum cadence |
| `avgStrideLength` | `Avg Stride Length` | In meters |
| `trainingStressScore` | `Training Stress Score` | TSS score |
| `bodyBatteryDrain` | `Body Battery Drain` | Energy impact |

## Technical Details

### Authentication

The integration uses the official `garminconnect` Python library which implements:
- OAuth2 authentication flow
- Token management and refresh
- Secure API communication

### Duplicate Detection

Activities are considered duplicates if they have the same:
- **Date** (including time)
- **Title** (activity name)
- **Activity Type**

This ensures you don't get duplicate entries while allowing the same activity name on different days.

### Backup System

Before every sync, a backup is created in the `backups/` folder with timestamp:
```
backups/data_backup_YYYYMMDD_HHMMSS.csv
```

### Error Handling

The system includes robust error handling for:
- Authentication failures
- API rate limiting
- Network issues
- Data parsing errors

## Troubleshooting

### Common Issues

**"IP rate limited by Garmin"**
- Garmin has strict rate limits
- Wait a few minutes and try again
- This is normal and expected

**Authentication failures**
- Check your credentials in `.env`
- Ensure your Garmin account is active
- If using MFA, you may need to approve the login

**No new activities found**
- Your data is already up to date
- Check that your Garmin Connect has recent activities
- Verify your system clock is correct

## Security

- **Credentials**: Stored only in `.env` (gitignored)
- **Tokens**: Managed by `garminconnect` library
- **Data**: Only reads your activity data, never writes
- **API Access**: Read-only access to your activities

## Limitations

- Requires internet connection
- Subject to Garmin API rate limits
- Only syncs activities (not other Garmin data)
- Does not modify your Garmin Connect data

## Future Enhancements

Potential future features:
- Scheduled automatic sync
- Detailed activity metrics (heart rate zones, splits)
- Activity type filtering
- Date range selection
- Progress tracking and statistics