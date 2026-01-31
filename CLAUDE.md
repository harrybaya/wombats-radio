# CLAUDE.md - Wombats & Music Radio Tools

## Project Overview

Tools to support Harry Baya's "Wombats & Music" radio show on WEHC FM 90.7.

**Live URL:** https://player.streamguys.com/wehc/sgplayer3/player.php
**Stream URL:** http://wehc.streamguys1.com/live

## Key Files

- `record_wombats.sh` - Records live show using ffmpeg
- `radio_helper.py` - Song selection helper using playlist history
- `new_music_scout.py` - Weekly YouTube scan for new releases
- `playlist-data/` - Harry's playlist history (artists.txt, etc.)
- `.env` - Configuration (not in git)

## Dependencies

- `/home/harry/bin/ffmpeg` - Audio recording/conversion
- `/home/harry/bin/yt-dlp` - YouTube searching
- Python 3 standard library

## Directory Structure

```
wombats-radio/
├── record_wombats.sh      # Show recorder
├── radio_helper.py        # Playlist helper
├── new_music_scout.py     # New music finder
├── playlist-data/         # Harry's play history
│   ├── artists.txt        # All plays (with duplicates)
│   ├── artists2.txt       # Unique artists
│   └── playlists-alphabet/
├── new_music_finds/       # Scout output (gitignored)
├── .env                   # Config (gitignored)
└── *.log                  # Logs (gitignored)
```

## Cron Schedule

| Time | Day | Script | Purpose |
|------|-----|--------|---------|
| 59 18 * * 1 | Monday 6:59 PM | record_wombats.sh | Record live show |
| 0 6 * * 0 | Sunday 6 AM | new_music_scout.py | Find new music |

## Show Details

- **Show:** Wombats & Music
- **Host:** Harry Baya
- **Station:** WEHC FM 90.7, Emory & Henry College, Emory VA
- **Schedule:** Mondays 7 PM, Saturdays 1 PM (rebroadcast)
- **Archives:** /home/harry/www/wombats/archives/

## Playlist Statistics

- **Total plays:** 7,820
- **Unique artists:** 2,145
- **Data source:** Harry's playlist spreadsheet (mid-2025)

### Top 10 Artists
1. John Hartford (58 plays)
2. Johnny Cash (53)
3. Willie Nelson (53)
4. Joan Baez (50)
5. Paul Simon (50)
6. Alan Jackson (48)
7. Jon Stewart (47)
8. Harry Belafonte (42)
9. The Petersons (42)
10. Guy Clark (39)

## Common Tasks

### Test Stream Recording
```bash
ffmpeg -y -i "http://wehc.streamguys1.com/live" -t 10 -acodec copy test.mp3
```

### Check Stream Status
```bash
curl -I http://wehc.streamguys1.com/live
```

### Run Manual Recording
```bash
./record_wombats.sh
```

### Get Song Suggestions
```bash
python3 radio_helper.py suggest --count 15
```

## Notes

- Stream URL changed from old `ss1.futuremediaworld.com` to `wehc.streamguys1.com`
- Old ripper used `streamripper` (not installed); new uses `ffmpeg`
- Recordings saved as `Wombats-YYYY-MM-DD.mp3`
