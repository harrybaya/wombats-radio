# TODO - Wombats & Music Radio Tools

## High Priority

- [ ] Request updated playlist spreadsheet from Harry
  - Current data is from mid-2025
  - Need recent plays to avoid suggesting songs he just played

- [ ] Verify Monday recording works on next show (Feb 3, 2026)
  - Check logs after 8 PM
  - Verify file created in archives

## Medium Priority

- [ ] Add playlist history tracking
  - Track which songs were played when
  - Avoid suggesting recently-played songs

- [ ] Improve new music scout
  - Better filtering for truly "new" releases
  - Filter out compilations and re-releases
  - Add artist channel subscriptions

- [ ] Create web interface for song suggestions
  - Simple page Harry can access
  - Show suggestions with play counts
  - Link to YouTube for previews

## Low Priority

- [ ] Auto-upload recordings to S3/wombatsandmusic bucket
  - Match existing naming convention
  - Update radio index page

- [ ] Add show number tracking
  - Parse existing archives for last show number
  - Auto-increment for new recordings

- [ ] Email Harry weekly playlist suggestions
  - Send Saturday before Monday show
  - Include new music finds

## Completed

- [x] Create recording script using ffmpeg
- [x] Find new WEHC stream URL (wehc.streamguys1.com)
- [x] Set up Monday recording cron job
- [x] Create radio_helper.py for song suggestions
- [x] Create new_music_scout.py for YouTube scanning
- [x] Set up Sunday new music scan cron job
- [x] Import Harry's playlist history
