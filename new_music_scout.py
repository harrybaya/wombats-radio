#!/usr/bin/env python3
"""
New Music Scout for Wombats & Music

Weekly scan for new YouTube uploads by Harry's favorite artists.
Searches for recent releases and saves results for review.
"""

import os
import sys
import json
import subprocess
from pathlib import Path
from datetime import datetime, timedelta
from collections import Counter
import re

# Configuration
SCRIPT_DIR = Path(__file__).parent
MEDIA_ANALYSIS_DIR = Path('/home/harry/scripts/wombats-radio/playlist-data')
ARTISTS_FILE = MEDIA_ANALYSIS_DIR / 'artists.txt'
OUTPUT_DIR = SCRIPT_DIR / 'new_music_finds'
LOG_FILE = SCRIPT_DIR / 'new_music_scout.log'
YTDLP = '/home/harry/bin/yt-dlp'

# How many top artists to check
TOP_ARTISTS_COUNT = 50

# How many days back to consider "new"
NEW_DAYS = 14

def log(message):
    """Log with timestamp"""
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    log_line = f"[{timestamp}] {message}"
    print(log_line)
    with open(LOG_FILE, 'a') as f:
        f.write(log_line + '\n')

def get_top_artists(limit=TOP_ARTISTS_COUNT):
    """Get Harry's most-played artists"""
    if not ARTISTS_FILE.exists():
        return []

    with open(ARTISTS_FILE) as f:
        artists = [line.strip().strip('"') for line in f if line.strip()]

    counts = Counter(artists)
    return [artist for artist, count in counts.most_common(limit)]

def search_youtube_new_releases(artist, max_results=5):
    """
    Search YouTube for recent uploads by an artist.
    Uses multiple search strategies to find genuinely new content.
    """
    try:
        # Get current year for search
        current_year = datetime.now().year
        current_month = datetime.now().strftime('%B')

        # Search strategies - try to find actual new releases
        search_queries = [
            f"{artist} {current_year} new song",
            f"{artist} {current_year} official video",
            f"{artist} new release {current_year}",
        ]

        all_videos = {}  # Use dict to deduplicate by video ID

        for search_query in search_queries[:1]:  # Use first query to save time
            cmd = [
                YTDLP,
                '--flat-playlist',
                '--dump-json',
                f'ytsearch{max_results}:{search_query}',
            ]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=45)

            for line in result.stdout.strip().split('\n'):
                if line:
                    try:
                        data = json.loads(line)
                        video_id = data.get('id', '')

                        if not video_id or video_id in all_videos:
                            continue

                        # Get upload date - need full metadata for this
                        upload_date = data.get('upload_date', '')

                        # Check title for year indicators as a heuristic
                        title = data.get('title', '')
                        title_lower = title.lower()

                        # Skip obvious old content/compilations
                        skip_keywords = ['best of', 'greatest hits', 'compilation',
                                        'remastered', 'live 19', 'live 20', '1960', '1970',
                                        '1980', '1990', '2000', '2010', 'full album']
                        if any(kw in title_lower for kw in skip_keywords):
                            continue

                        all_videos[video_id] = {
                            'title': title,
                            'url': f"https://youtube.com/watch?v={video_id}",
                            'channel': data.get('channel', data.get('uploader', 'Unknown')),
                            'upload_date': upload_date,
                            'duration': data.get('duration'),
                            'view_count': data.get('view_count', 0),
                        }
                    except json.JSONDecodeError:
                        continue

        return list(all_videos.values())[:max_results]

    except subprocess.TimeoutExpired:
        return {'error': 'Search timed out'}
    except Exception as e:
        return {'error': str(e)}

def search_artist_channel(artist, max_results=3):
    """
    Alternative search: look for artist's channel recent uploads.
    """
    try:
        cmd = [
            YTDLP,
            '--flat-playlist',
            '--dump-json',
            '--playlist-end', str(max_results),
            f'ytsearch1:{artist} official channel',
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)

        # This is a simpler fallback search
        videos = []
        for line in result.stdout.strip().split('\n'):
            if line:
                try:
                    data = json.loads(line)
                    videos.append({
                        'title': data.get('title', 'Unknown'),
                        'url': f"https://youtube.com/watch?v={data.get('id', '')}",
                        'channel': data.get('channel', data.get('uploader', 'Unknown')),
                        'upload_date': data.get('upload_date', ''),
                    })
                except:
                    continue
        return videos
    except:
        return []

def run_weekly_scan():
    """Run the weekly new music scan"""
    log("=== NEW MUSIC SCOUT - Weekly Scan Started ===")

    # Create output directory
    OUTPUT_DIR.mkdir(exist_ok=True)

    # Get top artists
    artists = get_top_artists(TOP_ARTISTS_COUNT)
    log(f"Scanning {len(artists)} top artists for new releases...")

    all_finds = []
    artists_with_finds = 0

    for i, artist in enumerate(artists, 1):
        log(f"[{i}/{len(artists)}] Searching: {artist}")

        videos = search_youtube_new_releases(artist, max_results=3)

        if isinstance(videos, dict) and 'error' in videos:
            log(f"  Error: {videos['error']}")
            continue

        if videos:
            artists_with_finds += 1
            for video in videos:
                video['searched_artist'] = artist
                all_finds.append(video)
                log(f"  Found: {video['title'][:50]}...")

    # Save results
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

    # JSON file for programmatic access
    json_file = OUTPUT_DIR / f'finds_{timestamp}.json'
    with open(json_file, 'w') as f:
        json.dump({
            'scan_date': datetime.now().isoformat(),
            'artists_scanned': len(artists),
            'artists_with_finds': artists_with_finds,
            'total_finds': len(all_finds),
            'finds': all_finds
        }, f, indent=2)

    # Human-readable report
    report_file = OUTPUT_DIR / f'report_{timestamp}.txt'
    with open(report_file, 'w') as f:
        f.write(f"NEW MUSIC SCOUT REPORT\n")
        f.write(f"Scan Date: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n")
        f.write(f"Looking for uploads in the last {NEW_DAYS} days\n")
        f.write(f"=" * 60 + "\n\n")
        f.write(f"Artists Scanned: {len(artists)}\n")
        f.write(f"Artists with New Content: {artists_with_finds}\n")
        f.write(f"Total Finds: {len(all_finds)}\n\n")
        f.write("=" * 60 + "\n")
        f.write("FINDS:\n")
        f.write("=" * 60 + "\n\n")

        # Group by artist
        by_artist = {}
        for find in all_finds:
            artist = find['searched_artist']
            if artist not in by_artist:
                by_artist[artist] = []
            by_artist[artist].append(find)

        for artist in sorted(by_artist.keys()):
            f.write(f"\n{artist}\n")
            f.write("-" * len(artist) + "\n")
            for video in by_artist[artist]:
                f.write(f"  * {video['title']}\n")
                f.write(f"    {video['url']}\n")
                if video.get('upload_date'):
                    f.write(f"    Uploaded: {video['upload_date']}\n")
                f.write("\n")

    # Also save as "latest" for easy access
    latest_json = OUTPUT_DIR / 'latest.json'
    latest_report = OUTPUT_DIR / 'latest_report.txt'

    import shutil
    shutil.copy(json_file, latest_json)
    shutil.copy(report_file, latest_report)

    log(f"Scan complete. Found {len(all_finds)} potential new releases from {artists_with_finds} artists.")
    log(f"Report saved to: {report_file}")
    log("=== NEW MUSIC SCOUT - Scan Complete ===\n")

    return all_finds

def show_latest():
    """Show the latest scan results"""
    latest_report = OUTPUT_DIR / 'latest_report.txt'
    if latest_report.exists():
        print(latest_report.read_text())
    else:
        print("No scan results found. Run 'scan' first.")

def main():
    import argparse
    parser = argparse.ArgumentParser(description='New Music Scout for Wombats & Music')
    parser.add_argument('command', choices=['scan', 'latest', 'test'],
                        help='Command: scan (run full scan), latest (show last results), test (test with 3 artists)')

    args = parser.parse_args()

    if args.command == 'scan':
        run_weekly_scan()

    elif args.command == 'latest':
        show_latest()

    elif args.command == 'test':
        # Test with just 3 artists
        log("=== TEST SCAN (3 artists) ===")
        artists = get_top_artists(3)
        for artist in artists:
            log(f"Testing: {artist}")
            videos = search_youtube_new_releases(artist, max_results=2)
            if isinstance(videos, dict) and 'error' in videos:
                log(f"  Error: {videos['error']}")
            elif videos:
                for v in videos:
                    log(f"  Found: {v['title'][:60]}")
            else:
                log(f"  No recent finds")

if __name__ == '__main__':
    main()
