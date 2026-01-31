#!/usr/bin/env python3
"""
Radio Helper for Wombats & Music

Assists Harry Baya with song selection for his weekly radio show.
Uses Harry's actual playlist history from media-analysis data.
"""

import os
import sys
import json
import subprocess
from pathlib import Path
from collections import Counter
import random

# Configuration
SCRIPT_DIR = Path(__file__).parent
MEDIA_ANALYSIS_DIR = Path('/home/harry/scripts/wombats-radio/playlist-data')
ARTISTS_FILE = MEDIA_ANALYSIS_DIR / 'artists.txt'
ARTISTS_UNIQUE_FILE = MEDIA_ANALYSIS_DIR / 'artists2.txt'
YTDLP = '/home/harry/bin/yt-dlp'

def load_play_history():
    """Load Harry's play history from artists.txt"""
    if not ARTISTS_FILE.exists():
        return []

    with open(ARTISTS_FILE) as f:
        # Each line is an artist name (with quotes), duplicates = multiple plays
        artists = [line.strip().strip('"') for line in f if line.strip()]
    return artists

def get_artist_play_counts():
    """Get play counts per artist"""
    artists = load_play_history()
    return Counter(artists)

def get_top_artists(limit=30):
    """Get Harry's most-played artists"""
    counts = get_artist_play_counts()
    return counts.most_common(limit)

def suggest_artists_for_show(count=10):
    """
    Suggest artists for the next show.
    Weights toward frequently-played artists (Harry's favorites)
    but adds variety with some less-common picks.
    """
    counts = get_artist_play_counts()

    # Get artists with at least 3 plays (Harry likes them)
    regulars = [a for a, c in counts.items() if c >= 3]

    # Weight by play count for selection
    weighted_pool = []
    for artist, play_count in counts.items():
        if play_count >= 2:
            # Add artist multiple times based on play count (sqrt for balance)
            weight = int(play_count ** 0.5)
            weighted_pool.extend([artist] * weight)

    if not weighted_pool:
        return list(counts.keys())[:count]

    # Select unique artists
    selected = set()
    attempts = 0
    while len(selected) < count and attempts < count * 10:
        choice = random.choice(weighted_pool)
        selected.add(choice)
        attempts += 1

    return list(selected)

def search_youtube_for_artist(artist, max_results=5):
    """Search YouTube for music by an artist"""
    try:
        cmd = [
            YTDLP,
            '--flat-playlist',
            '--dump-json',
            f'ytsearch{max_results}:{artist} music',
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)

        videos = []
        for line in result.stdout.strip().split('\n'):
            if line:
                try:
                    data = json.loads(line)
                    videos.append({
                        'title': data.get('title', 'Unknown'),
                        'url': f"https://youtube.com/watch?v={data.get('id', '')}",
                        'duration': data.get('duration'),
                    })
                except json.JSONDecodeError:
                    continue
        return videos
    except Exception as e:
        return {'error': str(e)}

def find_artists_like(query):
    """Find artists in Harry's history matching a query"""
    counts = get_artist_play_counts()
    query_lower = query.lower()
    matches = [(a, c) for a, c in counts.items() if query_lower in a.lower()]
    return sorted(matches, key=lambda x: -x[1])

def main():
    """Main entry point"""
    import argparse
    parser = argparse.ArgumentParser(description="Radio Helper for Wombats & Music")
    parser.add_argument('command', choices=['suggest', 'top', 'search', 'youtube', 'stats'],
                        help='Command to run')
    parser.add_argument('--query', help='Search query')
    parser.add_argument('--artist', help='Artist name for YouTube search')
    parser.add_argument('--count', type=int, default=15, help='Number of results')

    args = parser.parse_args()

    if args.command == 'stats':
        counts = get_artist_play_counts()
        total_plays = sum(counts.values())
        unique_artists = len(counts)
        print(f"\n=== Wombats & Music Stats ===")
        print(f"Total song plays: {total_plays:,}")
        print(f"Unique artists: {unique_artists:,}")
        print(f"Average plays per artist: {total_plays/unique_artists:.1f}")
        print()

    elif args.command == 'top':
        print(f"\n=== Harry's Most-Played Artists ===\n")
        top = get_top_artists(args.count)
        for i, (artist, count) in enumerate(top, 1):
            print(f"{i:2}. {artist:40} ({count} plays)")
        print()

    elif args.command == 'suggest':
        print(f"\n=== Artist Suggestions for Next Show ===")
        print("(Based on Harry's listening history)\n")
        artists = suggest_artists_for_show(args.count)
        for i, artist in enumerate(artists, 1):
            counts = get_artist_play_counts()
            play_count = counts.get(artist, 0)
            print(f"{i:2}. {artist} ({play_count} previous plays)")
        print()

    elif args.command == 'search' and args.query:
        print(f"\n=== Artists matching '{args.query}' ===\n")
        matches = find_artists_like(args.query)[:args.count]
        if not matches:
            print("No matches found in Harry's playlist history.")
        else:
            for artist, count in matches:
                print(f"  {artist:40} ({count} plays)")
        print()

    elif args.command == 'youtube' and args.artist:
        print(f"\n=== YouTube Search: {args.artist} ===\n")
        videos = search_youtube_for_artist(args.artist, args.count)
        if isinstance(videos, dict) and 'error' in videos:
            print(f"Error: {videos['error']}")
        else:
            for i, video in enumerate(videos, 1):
                print(f"{i}. {video['title']}")
                print(f"   {video['url']}")
        print()

    else:
        parser.print_help()

if __name__ == '__main__':
    main()
