# Wombats & Music Radio Show Tools

Tools to support Harry Baya's **"Wombats & Music"** radio show on WEHC FM 90.7 (Emory, VA).

## About the Show

- **Host:** Harry Baya
- **Station:** WEHC FM 90.7, Emory & Henry College
- **Schedule:** Mondays 7 PM, Saturdays 1 PM (EST)
- **Website:** https://www.emoryhenry.edu/wehc/
- **Listen Live:** https://player.streamguys.com/wehc/sgplayer3/player.php

## Tools

### record_wombats.sh
Records the live show from WEHC's stream using ffmpeg.

```bash
./record_wombats.sh
```

- **Duration:** 62 minutes (1 hour + 2 min overlap)
- **Output:** `/home/harry/www/wombats/archives/Wombats-YYYY-MM-DD.mp3`
- **Cron:** Mondays at 6:59 PM EST

### radio_helper.py
Helps with song selection based on Harry's playlist history.

```bash
# Show stats
python3 radio_helper.py stats

# Harry's most-played artists
python3 radio_helper.py top --count 20

# Get artist suggestions for next show
python3 radio_helper.py suggest --count 12

# Search playlist history
python3 radio_helper.py search --query "Johnny Cash"

# Search YouTube for artist
python3 radio_helper.py youtube --artist "John Hartford"
```

### new_music_scout.py
Weekly scan for new YouTube uploads by Harry's favorite artists.

```bash
# Run full scan (top 50 artists)
python3 new_music_scout.py scan

# Show latest results
python3 new_music_scout.py latest

# Test with 3 artists
python3 new_music_scout.py test
```

- **Cron:** Sundays at 6 AM (before Monday show)
- **Output:** `new_music_finds/latest_report.txt`

## Playlist Data

Harry's playlist history is in `playlist-data/`:
- `artists.txt` - All plays (7,820 entries, duplicates = play count)
- `artists2.txt` - Unique artists (2,145)
- `playlists-alphabet/` - Verified track metadata

### Top Artists (by play count)
1. John Hartford (58)
2. Johnny Cash (53)
3. Willie Nelson (53)
4. Joan Baez (50)
5. Paul Simon (50)

## Configuration

Copy `.env.example` to `.env` and adjust paths if needed:
```
WEHC_STREAM_URL=http://wehc.streamguys1.com/live
FFMPEG_PATH=/home/harry/bin/ffmpeg
OUTPUT_DIR=/home/harry/www/wombats/archives
```

## Cron Jobs

```cron
# Record show - Mondays 6:59 PM EST
59 18 * * 1 /home/harry/scripts/wombats-radio/record_wombats.sh

# New music scout - Sundays 6 AM
0 6 * * 0 python3 /home/harry/scripts/wombats-radio/new_music_scout.py scan
```

## License

Tools created for Harry Baya's personal use.
