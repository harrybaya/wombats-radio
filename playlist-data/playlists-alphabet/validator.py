import os
import requests
import json
import datetime
import shutil
import re
import argparse
import time
import ast # For ast.literal_eval
from urllib.parse import urlparse, parse_qs # For URL validation and query parsing
from bs4 import BeautifulSoup # For HTML parsing in verify_url_content_in_script

# --- Configuration ---
PROMPT_FILE_NAME = 'prompt.txt'
API_KEY_FILE = 'key.txt' # File containing your Gemini API Key
FAILURES_FILE_NAME = 'failures.txt' # New file for logging unverified entries

# --- IMPORTANT: Ensure this matches your Gemini API endpoint structure ---
GEMINI_API_BASE_ENDPOINT = 'https://generativelanguage.googleapis.com' 
# Using gemini-2.5-pro as requested
GEMINI_API_MODEL_PATH = '/v1beta/models/gemini-2.5-pro:generateContent'

# MusicBrainz API Base URL and User-Agent
# This User-Agent is REQUIRED by MusicBrainz's API guidelines.
MUSICBRAINZ_API_BASE = "https://musicbrainz.org/ws/2/"
MUSICBRAINZ_USER_AGENT = "PlaylistValidator/1.0 (matt@baya.net)" # User-provided contact info

# Discogs API specific User-Agent (also required) and Base URL
DISCOGS_API_USER_AGENT = "PlaylistValidator/1.0 (matt@baya.net)" # User-provided contact info
DISCOGS_API_BASE = "https://api.discogs.com/"
DISCOGS_WEB_BASE = "https://www.discogs.com/" # For recognizing Discogs web URLs

# Deezer API Base URL
DEEZER_API_BASE = "https://api.deezer.com/"

# --- Global variable for API Key (will be loaded from file) ---
GEMINI_API_KEY = None

# --- Helper Functions (All defined within this single file, callable by main and each other) ---

def read_file_content(file_name):
    """Reads the content of a specified file."""
    try:
        with open(file_name, 'r', encoding='utf-8') as f:
            content = f.read().strip() # .strip() to remove potential trailing newlines
            print(f"DEBUG: Successfully read {len(content)} characters from '{file_name}'.")
            return content
    except FileNotFoundError:
        print(f"Error: {file_name} not found. Please ensure it exists.")
        return None
    except Exception as e:
        print(f"Error reading {file_name}: {e}")
        return None

def write_file_content(file_name, content):
    """Writes content to a specified file."""
    try:
        with open(file_name, 'w', encoding='utf-8') as f:
            f.write(content)
        return True
    except Exception as e:
        print(f"Error writing to {file_name}: {e}")
        return False

def archive_file(original_file_name, content_to_archive):
    """Archives a file with a timestamp."""
    try:
        timestamp = datetime.datetime.now().strftime('%Y%m%d%H%M%S')
        archive_file_name = f"{original_file_name}.{timestamp}"
        write_file_content(archive_file_name, content_to_archive)
        print(f"Archived old '{original_file_name}' as '{archive_file_name}'")
        return True
    except Exception as e:
        print(f"Error archiving {original_file_name}: {e}")
        return False

def call_gemini_api(prompt_text, max_retries=3, backoff_factor=1.0):
    """Makes a call to the Gemini API with retry logic."""
    if GEMINI_API_KEY is None:
        print("Error: Gemini API Key not loaded.")
        return None

    headers = {
        'Content-Type': 'application/json',
    }
    url = f"{GEMINI_API_BASE_ENDPOINT}{GEMINI_API_MODEL_PATH}?key={GEMINI_API_KEY}"
    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt_text}]}]
    })

    for attempt in range(max_retries):
        try:
            print(f"DEBUG: Calling Gemini API (Attempt {attempt+1}/{max_retries})...")
            response = requests.post(url, headers=headers, data=payload, timeout=90) # Increased timeout for Gemini
            response.raise_for_status() # Raises HTTPError for bad responses (4xx or 5xx)
            
            parsed_response = response.json()
            if 'candidates' in parsed_response and parsed_response['candidates']:
                # Ensure the 'text' part exists within the candidate's content
                if 'text' in parsed_response['candidates'][0]['content']['parts'][0]:
                    print(f"DEBUG: Gemini API call successful (Attempt {attempt+1}).")
                    return parsed_response['candidates'][0]['content']['parts'][0]['text']
                else:
                    print(f"Gemini API: 'text' part not found in candidate response for attempt {attempt+1}. Response: {parsed_response}")
                    if attempt < max_retries - 1:
                        time.sleep(backoff_factor * (2 ** attempt))
                    continue
            else:
                print(f"Gemini API: No candidates found in response for attempt {attempt+1}. Response: {parsed_response}")
                if attempt < max_retries - 1:
                    time.sleep(backoff_factor * (2 ** attempt))
                continue
        except requests.exceptions.HTTPError as http_err:
            print(f"HTTP error occurred: {http_err} for attempt {attempt+1}")
            print(f"Response body: {response.text}")
            if attempt < max_retries - 1:
                time.sleep(backoff_factor * (2 ** attempt))
        except requests.exceptions.ConnectionError as conn_err:
            print(f"Connection error occurred: {conn_err} for attempt {attempt+1}")
            if attempt < max_retries - 1:
                time.sleep(backoff_factor * (2 ** attempt))
        except requests.exceptions.Timeout as timeout_err:
            print(f"Timeout error occurred: {timeout_err} for attempt {attempt+1}")
            if attempt < max_retries - 1:
                time.sleep(backoff_factor * (2 ** attempt))
        except requests.exceptions.RequestException as req_err:
            print(f"An unknown request error occurred: {req_err} for attempt {attempt+1}")
            if attempt < max_retries - 1:
                time.sleep(backoff_factor * (2 ** attempt))
        except json.JSONDecodeError as json_err:
            print(f"JSON decode error: {json_err}. Response was: {response.text} for attempt {attempt+1}")
            if attempt < max_retries - 1:
                time.sleep(backoff_factor * (2 ** attempt))
        except Exception as e: # Catch any other unexpected errors
            print(f"An unexpected error occurred during API call: {e} for attempt {attempt+1}")
            if attempt < max_retries - 1:
                time.sleep(backoff_factor * (2 ** attempt))
    print("Max retries reached. Failing API call.")
    return None # Return None if all retries fail

def parse_gemini_output(gemini_output_text):
    """Parses Gemini's key-value output into a dictionary."""
    result = {}
    if not gemini_output_text:
        return result
    
    # Use regex to robustly parse key-value pairs
    pattern = re.compile(r'([A-Z_]+):\s*(.*?)(?=\n[A-Z_]+:|\Z)', re.DOTALL)
    
    for match in pattern.finditer(gemini_output_text):
        key = match.group(1).strip()
        value = match.group(2).strip()
        result[key] = value
    
    return result

def get_current_data_from_tsv(file_path, expected_headers=None, overwrite_mode=False):
    """
    Reads TSV data. If overwrite_mode is True, it ensures the file starts with expected_headers,
    effectively preparing for a fresh write.
    """
    data = []
    if not os.path.exists(file_path) or overwrite_mode:
        print(f"DEBUG: '{file_path}' not found or overwrite_mode is True. {'Creating new file.' if not os.path.exists(file_path) else 'Overwriting existing file.'}")
        if expected_headers:
            print(f"DEBUG: Returning expected headers for new/overwritten file: {expected_headers}")
            return [expected_headers] 
        return []

    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            lines = [line.strip() for line in f if line.strip()] 
        
        if not lines:
            print(f"DEBUG: '{file_path}' is empty.")
            if expected_headers:
                return [expected_headers]
            return []

        current_data = [line.split('\t') for line in lines]
        
        # Check if the first line is the expected header
        if expected_headers and current_data[0] != expected_headers:
            print(f"Warning: '{file_path}' exists but its header does not match the expected format ({len(current_data[0])} vs {len(expected_headers)} cols). {'Overwriting with correct headers.' if overwrite_mode else 'Returning current data with a warning.'}")
            if overwrite_mode:
                return [expected_headers] 
        
        print(f"DEBUG: Successfully read {len(current_data)} rows from '{file_path}'.")
        return current_data
    except Exception as e:
        print(f"Error reading {file_path}: {e}. {'Returning default headers for overwrite.' if overwrite_mode else 'Returning empty data.'}")
        if expected_headers:
            return [expected_headers]
        return []

def write_tsv_data(file_path, data):
    """Writes the data back to a TSV file."""
    try:
        with open(file_path, 'w', encoding='utf-8') as f:
            for row in data:
                f.write('\t'.join(row) + '\n')
        print(f"DEBUG: Wrote {len(data)} rows to '{file_path}'.")
    except Exception as e:
        print(f"Error writing to '{file_path}': {e}")

def add_tsv_entry(target_data_list, new_row_values):
    """
    Simply appends a new row to the target TSV data list.
    `target_data_list` is the list of lists that holds the TSV data in memory.
    """
    target_data_list.append(new_row_values)
    return target_data_list

# --- MusicBrainz API Interaction Functions ---
def musicbrainz_api_call(entity_type, query_params, max_retries=3, backoff_factor=1.0):
    """Makes a call to the MusicBrainz API."""
    url = f"{MUSICBRAINZ_API_BASE}{entity_type}/"
    headers = {"User-Agent": MUSICBRAINZ_USER_AGENT, "Accept": "application/json"}
    
    # Ensure rate limiting (configurable via environment)
    time.sleep(MUSICBRAINZ_RATE_LIMIT) 

    for attempt in range(max_retries):
        try:
            print(f"DEBUG: Calling MusicBrainz API for {entity_type} (Attempt {attempt+1}/{max_retries})... Query: {query_params}")
            response = requests.get(url, headers=headers, params=query_params, timeout=30)
            response.raise_for_status() # Raises HTTPError for bad responses
            
            return response.json()
        except requests.exceptions.HTTPError as http_err:
            print(f"MusicBrainz API HTTP error ({entity_type}): {http_err} for attempt {attempt+1}. Response: {response.text}")
            if response.status_code == 503 and attempt < max_retries -1: # Service Unavailable (rate limit)
                time.sleep(backoff_factor * (2 ** (attempt + 1))) # Longer backoff for rate limits
                continue
            if attempt < max_retries - 1:
                time.sleep(backoff_factor * (2 ** attempt))
        except requests.exceptions.RequestException as req_err:
            print(f"MusicBrainz API Request error ({entity_type}): {req_err} for attempt {attempt+1}")
            if attempt < max_retries - 1:
                time.sleep(backoff_factor * (2 ** attempt))
        except Exception as e:
            print(f"Unexpected error during MusicBrainz API call ({entity_type}): {e} for attempt {attempt+1}")
            if attempt < max_retries - 1:
                time.sleep(backoff_factor * (2 ** attempt))
    print(f"MusicBrainz API: Max retries reached for {entity_type} query.")
    return None

def lookup_artist_in_musicbrainz(artist_name):
    """Searches MusicBrainz for an artist, returns canonical name and MBID."""
    query_params = {"query": artist_name, "fmt": "json"}
    results = musicbrainz_api_call("artist", query_params)
    
    if results and 'artists' in results and results['artists']:
        # Sort by score (higher is better) and then by begin-date (oldest first)
        # MusicBrainz score is heuristic, so taking top score.
        # Prioritize artists with an official disambiguation or type if available
        sorted_artists = sorted(results['artists'], key=lambda x: (x.get('score', 0), x.get('disambiguation', ''), x.get('type', '')), reverse=True)
        best_artist = sorted_artists[0]
        
        return best_artist.get('name'), best_artist.get('id')
    return None, None

def lookup_release_and_track_in_musicbrainz(artist_mbid, song_title, max_retries=3, backoff_factor=1.0):
    """
    Searches for a track by an artist's MBID, returns canonical track title, album, and release URL.
    Applies logic for oldest/alphabetical album selection.
    """
    query_params = {
        "query": f"artistid:{artist_mbid} AND recording:{song_title}",
        "fmt": "json",
        "inc": "releases+artist-credits"
    }

    results = musicbrainz_api_call("recording", query_params, max_retries=max_retries, backoff_factor=backoff_factor)

    if not results or 'recordings' not in results or not results['recordings']:
        return None, None, None, "No direct match for song by artist in MusicBrainz."

    relevant_recordings = [
        rec for rec in results['recordings']
        if rec.get('releases')
    ]

    if not relevant_recordings:
        return None, None, None, "No releases found for song by artist in MusicBrainz."

    best_match_track_name = None
    best_match_album_name = None
    best_match_url = None
    
    sorted_recordings = sorted(relevant_recordings, key=lambda x: x.get('score', 0), reverse=True)

    for recording in sorted_recordings:
        canonical_track_name_exact = recording.get('title')
        if not canonical_track_name_exact:
            continue

        releases_for_current_recording = []
        for rel_entry in recording.get('releases', []):
            album_title = rel_entry.get('title')
            release_date = rel_entry.get('date', '9999-01-01')
            release_mbid = rel_entry.get('id')
            release_url = f"https://musicbrainz.org/release/{release_mbid}" if release_mbid else ""
            release_type = rel_entry.get('release-group', {}).get('type', '')

            if album_title:
                releases_for_current_recording.append({
                    'date': release_date,
                    'title': album_title,
                    'url': release_url,
                    'type_priority': 0 if release_type == 'Album' else (1 if release_type == 'Single' else 2)
                })
        
        if releases_for_current_recording:
            releases_for_current_recording.sort(key=lambda x: (x['type_priority'], x['date'], x['title']))
            
            best_release = releases_for_current_recording[0]
            best_match_track_name = canonical_track_name_exact
            best_match_album_name = best_release['title']
            best_match_url = best_release['url']
            
            return best_match_track_name, best_match_album_name, best_match_url, "Verified via MusicBrainz."

    return None, None, None, "Could not find verifiable song and album in MusicBrainz for given artist/song."

# --- Deezer API Integration ---

def deezer_api_call(endpoint, query_params, max_retries=3, backoff_factor=1.0):
    """Makes a call to the Deezer API."""
    url = f"{DEEZER_API_BASE}{endpoint}"
    headers = {"User-Agent": MUSICBRAINZ_USER_AGENT} # Use a generic user agent for Deezer too
    
    time.sleep(DEEZER_RATE_LIMIT)  # Configurable Deezer rate limit

    for attempt in range(max_retries):
        try:
            print(f"DEBUG: Calling Deezer API for {endpoint} (Attempt {attempt+1}/{max_retries})... Query: {query_params}")
            response = requests.get(url, headers=headers, params=query_params, timeout=15)
            response.raise_for_status() 
            
            return response.json()
        except requests.exceptions.HTTPError as http_err:
            print(f"Deezer API HTTP error ({endpoint}): {http_err} for attempt {attempt+1}. Response: {response.text}")
            if response.status_code == 503 and attempt < max_retries -1: 
                time.sleep(backoff_factor * (2 ** (attempt + 1))) 
                continue
            if attempt < max_retries - 1:
                time.sleep(backoff_factor * (2 ** attempt))
        except requests.exceptions.RequestException as req_err:
            print(f"Deezer API Request error ({endpoint}): {req_err} for attempt {attempt+1}")
            if attempt < max_retries - 1:
                time.sleep(backoff_factor * (2 ** attempt))
        except Exception as e:
            print(f"Unexpected error during Deezer API call ({endpoint}): {e} for attempt {attempt+1}")
            if attempt < max_retries - 1:
                time.sleep(backoff_factor * (2 ** attempt))
    print(f"Deezer API: Max retries reached for {endpoint} query.")
    return None

def lookup_deezer_artist_and_track(artist_name, song_title):
    """Searches Deezer for artist and track, returns canonical names and URL."""
    # Deezer's search endpoint: /search/track
    query_params = {"q": f"artist:\"{artist_name}\" track:\"{song_title}\"", "strict": "on"} # Strict search for accuracy

    results = deezer_api_call("search/track", query_params)

    if not results or 'data' not in results or not results['data']:
        return None, None, None, None, "No direct match for song by artist in Deezer."
    
    # Sort by relevance (Deezer's default) and then pick the first one
    # Deezer results are usually sorted by relevance automatically
    best_match = results['data'][0]

    track_title = best_match.get('title')
    artist_name_deezer = best_match.get('artist', {}).get('name')
    album_name_deezer = best_match.get('album', {}).get('title')
    track_url_deezer = best_match.get('link')

    if track_title and artist_name_deezer and album_name_deezer and track_url_deezer:
        return artist_name_deezer, track_title, album_name_deezer, track_url_deezer, "Verified via Deezer."
    
    return None, None, None, None, "Could not extract full verifiable info from Deezer."

# --- Functions that interact with Gemini and perform validation logic ---

def call_gemini_for_validation(prompt_content, original_artist, original_song):
    """
    Calls Gemini to suggest corrected artist and song candidates.
    Returns a dictionary with 'PROPOSED_ARTIST_CANDIDATE' and 'PROPOSED_SONG_CANDIDATE'.
    """
    full_prompt_text = f"""
{prompt_content}

ARTIST_TO_VALIDATE: {original_artist}
SONG_TO_VALIDATE: {original_song}
"""
    raw_output = call_gemini_api(full_prompt_text)
    parsed_output = parse_gemini_output(raw_output) if raw_output else {}

    # Ensure required fields are present, defaulting to original if not provided by AI
    parsed_output.setdefault('PROPOSED_ARTIST_CANDIDATE', original_artist)
    parsed_output.setdefault('PROPOSED_SONG_CANDIDATE', original_song)

    print(f"DEBUG: Gemini Candidate Suggestion:\n{json.dumps(parsed_output, indent=2)}")
    return parsed_output

def call_gemini_for_prompt_update(current_prompt, original_artist, original_song, validation_result, user_explanation):
    """
    Calls Gemini to generate a new prompt based on user feedback.
    Returns the new prompt content as a string, or None on API failure.
    """
    prompt_correction_request_text = f"""
You are an AI prompt engineer specializing in Python scripts that call APIs.
I am providing you with the current version of a prompt designed for an AI music data validator.
This validator recently made an incorrect correction, and the user has provided feedback.

Your task is to analyze the user's feedback, the original prompt, and the problematic validation result, then propose an improved version of the prompt that prevents similar mistakes in the future.
The goal is to make the validator more accurate and reliable based on the user's specific complaint.

---
Current Prompt:
\"\"\"
{current_prompt}
\"\"\"

---
Problematic Validation Input:
ARTIST_TO_VALIDATE: {original_artist}
SONG_TO_VALIDATE: {original_song}

---
Problematic Validation Output (from previous Gemini run):
PROPOSED_ARTIST_CANDIDATE: {validation_result.get('PROPOSED_ARTIST_CANDIDATE', original_artist)}
PROPOSED_SONG_CANDIDATE: {validation_result.get('PROPOSED_SONG_CANDIDATE', original_song)}

---
User's Explanation for Rejection:
{user_explanation}

---
Based on this, provide ONLY the full, corrected version of the prompt. Do not add any other text or explanation.
"""
    raw_output = call_gemini_api(prompt_correction_request_text)
    return raw_output # This function returns raw text (the new prompt), not parsed dict

def call_gemini_for_url_verification(prompt_content, artist, song, album, previous_note_context, last_bad_url_reason=""):
    """
    Calls Gemini to find and verify a URL for an entry that MusicBrainz/Deezer could not verify.
    The prompt is made extremely strict about factual, independently verifiable URLs.
    Returns a dict with 'VERIFIED', 'NOTE', 'VERIFICATION_URL'.
    """
    attempt_message = ""
    if last_bad_url_reason:
        attempt_message = f"WARNING: Your previous URL failed script-side content verification ({last_bad_url_reason}). You MUST NOT provide that URL again. "

    full_prompt_text = f"""
{prompt_content}

{attempt_message}Our primary music databases (MusicBrainz, Deezer) could not verify the existence of the song "{song}" by the artist "{artist}" (album: "{album}" if provided). Previous verification notes: "{previous_note_context}".

Your task is to find a single, highly reliable, third-party URL that **explicitly and unequivocally verifies** the existence of this exact song by this exact artist.
**You MUST NOT invent a URL or fabricate any information or claims.**
**The URL MUST directly link to a page that clearly displays the song "{song}" by "{artist}".**
**If you cannot find such a verifiable URL after exhaustive search, you MUST set VERIFIED to NO and explain why.**
**Prioritize:**
1. Official artist websites or pages directly listing discography.
2. Official artist YouTube channels (verify by video title/channel text).
3. Major music databases (AllMusic, Discogs) if you can guarantee the specific entry is valid and accurate and does not redirect to an unrelated entry.
4. Other highly reputable music encyclopedias/streaming platforms that show discography.
Use search terms like "{artist} discography", "{artist} music", "{artist} official website", "{artist} {song} YouTube official" to find relevant pages.

### OUTPUT FORMAT:
You MUST return the information in the following key-value format. Do not add any other text or explanation.

VERIFIED: [YES or NO]
NOTE: [A brief, factual note explaining whether verification was successful and via which source. If NO, state why you could not find a verifiable URL. This note will be combined with previous notes.]
VERIFICATION_URL: [The direct URL if VERIFIED is YES. If NO, leave blank.]
"""
    raw_output = call_gemini_api(full_prompt_text)
    parsed_output = parse_gemini_output(raw_output) if raw_output else {}

    parsed_output.setdefault('VERIFIED', 'NO')
    parsed_output.setdefault('NOTE', 'Gemini could not find a verifiable URL.')
    parsed_output.setdefault('VERIFICATION_URL', '')

    print(f"DEBUG: Gemini URL Verification Suggestion:\n{json.dumps(parsed_output, indent=2)}")
    return parsed_output

def verify_url_content_in_script(url, artist, song, album_name, max_retries=2):
    """
    Attempts to fetch URL content and verify if artist/song/album text is present.
    Performs specific checks for Discogs and YouTube, general HTML parsing otherwise.
    Returns (True, "Note") if verified, (False, "Reason for failure").
    Requires 'bs4' (BeautifulSoup4) to be installed.
    """
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        return False, "BeautifulSoup4 not installed. Cannot perform content verification. Please run: pip install beautifulsoup4"

    if not url:
        return False, "URL is empty."
    
    parsed_url_obj = urlparse(url)
    if not all([parsed_url_obj.scheme, parsed_url_obj.netloc]):
        return False, f"URL '{url}' is malformed or invalid."

    # Normalize artist/song/album for robust case-insensitive searching
    # Remove non-alphanumeric characters for cleaner comparison
    clean_artist_orig = artist.lower()
    clean_artist_no_punct = re.sub(r'\W+', '', clean_artist_orig)
    clean_song_orig = song.lower()
    clean_song_no_punct = re.sub(r'\W+', '', clean_song_orig)
    clean_album_orig = album_name.lower() if album_name and album_name != 'N/A' else ''
    clean_album_no_punct = re.sub(r'\W+', '', clean_album_orig) if clean_album_orig else ''

    artist_search_terms = {clean_artist_orig, clean_artist_no_punct, artist.replace(' and ', ' & ').lower(), artist.replace(' featuring ', ' ft. ').lower()}
    song_search_terms = {clean_song_orig, clean_song_no_punct, song.replace(' and ', ' & ').lower()}
    album_search_terms = {clean_album_orig, clean_album_no_punct} if clean_album_orig else set()


    for attempt in range(max_retries):
        try:
            print(f"DEBUG: Fetching URL content for '{url}' (Attempt {attempt+1}/{max_retries})...")
            response = requests.get(url, headers={"User-Agent": MUSICBRAINZ_USER_AGENT}, timeout=15, allow_redirects=True) 
            response.raise_for_status() 

            final_url = response.url # Get the URL after any redirects

            # --- Specific handling for Discogs URLs ---
            if "discogs.com" in parsed_url_obj.netloc.lower():
                # Check for redirection to a different release ID or a redirect flag
                if "?redirected=true" in final_url.lower():
                    # This implies Gemini gave a non-canonical/bad URL initially
                    return False, f"Discogs URL '{url}' redirected to canonical '{final_url}' but included '?redirected=true', indicating the original URL was not directly verifiable."
                
                # Extract Release ID from the FINAL URL
                match = re.search(r'/release/(\d+)', urlparse(final_url).path)
                if match:
                    release_id = match.group(1)
                    discogs_api_url = f"{DISCOGS_API_BASE}releases/{release_id}"
                    headers_discogs_api = {"User-Agent": DISCOGS_API_USER_AGENT, "Accept": "application/json"}
                    time.sleep(1.2) # Respect Discogs API rate limit
                    
                    try:
                        discogs_api_response = requests.get(discogs_api_url, headers=headers_discogs_api, timeout=10)
                        discogs_api_response.raise_for_status()
                        discogs_data = discogs_api_response.json()

                        # Extract and normalize data from Discogs API for robust comparison
                        api_artists_names = [a.get('name', '').lower() for a in discogs_data.get('artists', [])]
                        if 'extraartists' in discogs_data:
                            api_artists_names.extend([ea.get('name', '').lower() for ea in discogs_data.get('extraartists', [])])
                        cleaned_api_artists = [re.sub(r'\W+', '', name) for name in api_artists_names]

                        api_tracks_titles = []
                        for track in discogs_data.get('tracklist', []):
                            api_tracks_titles.append(track.get('title', '').lower())
                            if track.get('artists'): # Track-specific artists (features)
                                api_artists_names.extend([a.get('name', '').lower() for a in track.get('artists', [])])
                                cleaned_api_artists.extend([re.sub(r'\W+', '', a.get('name', '').lower()) for a in track.get('artists', [])])
                        cleaned_api_tracks = [re.sub(r'\W+', '', title) for title in api_tracks_titles]

                        api_album_title = discogs_data.get('title', '').lower()
                        cleaned_api_album = re.sub(r'\W+', '', api_album_title)

                        # Verify: Is ANY of our search terms for artist/song found in MB's data?
                        artist_api_found = any(s_term in mb_artist_clean for s_term in artist_search_terms for mb_artist_clean in cleaned_api_artists)
                        song_api_found = any(s_term in mb_track_clean for s_term in song_search_terms for mb_track_clean in cleaned_api_tracks)
                        album_api_found = True # Assume true if no album to check or not found yet
                        if clean_album:
                            album_api_found = (clean_album in cleaned_api_album)

                        if artist_api_found and song_api_found and album_api_found:
                            return True, "Content verified via Discogs API (direct lookup)."
                        else:
                            return False, f"Discogs API content mismatch: Artist found: {artist_api_found}, Song found: {song_api_found}, Album found: {album_api_found}. (API Artists: {api_artists_names}, Tracks: {api_tracks_titles}, Album: {api_album_title})."
                    except requests.exceptions.RequestException as discogs_api_err:
                        print(f"DEBUG: Discogs API call failed for content verification: {discogs_api_err}")
                        # Fall through to general HTML text search if API call fails (e.g., rate limit, non-existent ID)
                        pass 
            
            # --- Specific handling for YouTube.com URLs ---
            if "youtube.com" in parsed_url_obj.netloc.lower() or "youtu.be" in parsed_url_obj.netloc.lower():
                print(f"DEBUG: Attempting YouTube content verification for '{final_url}'.")
                # Use a specific user-agent for YouTube to get better HTML
                yt_response = requests.get(final_url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"}, timeout=15)
                yt_response.raise_for_status()
                yt_soup = BeautifulSoup(yt_response.text, 'html.parser')
                
                # Extracting video title from common meta tags
                video_title_tag = yt_soup.find('meta', property='og:title')
                video_title = video_title_tag['content'].lower() if video_title_tag else ""
                
                # Extracting channel name/uploader
                channel_name_tag = yt_soup.find('link', itemprop='name')
                channel_name = channel_name_tag['content'].lower() if channel_name_tag else ""

                # Fallback to full page text if meta tags are insufficient
                page_text_for_yt = yt_soup.get_text().lower()
                
                # Verify Artist and Song in title/channel/page text
                artist_found_yt = any(term in video_title or term in channel_name or term in page_text_for_yt for term in artist_search_terms if term)
                song_found_yt = any(term in video_title or term in page_text_for_yt for term in song_search_terms if term)

                if artist_found_yt and song_found_yt:
                    return True, "Content verified via YouTube video title/channel."
                else:
                    return False, f"YouTube content mismatch: Artist found: {artist_found_yt}, Song found: {song_found_yt}. Page URL: {final_url}"

            # --- Fallback to general HTML parsing for other domains or failed domain-specific checks ---
            soup = BeautifulSoup(response.text, 'html.parser')
            page_text_lower = soup.get_text().lower() 
            
            artist_found = any(term in page_text_lower for term in artist_search_terms if term)
            song_found = any(term in page_text_lower for term in song_search_terms if term)
            album_found = any(term in page_text_lower for term in album_search_terms if term) if album_search_terms else True

            if artist_found and song_found and album_found:
                return True, "Content verified by script-side text search (general HTML)."
            else:
                return False, f"Text not found in URL content. Artist found: {artist_found}, Song found: {song_found}, Album found: {album_found}. Page URL: {final_url}"

        except requests.exceptions.HTTPError as http_err:
            print(f"DEBUG: HTTP error during content fetch: {http_err}. Status: {response.status_code}. URL: {url}")
            return False, f"HTTP error during content fetch: {http_err}. Status: {response.status_code}."
        except requests.exceptions.ConnectionError as conn_err:
            print(f"DEBUG: Connection error during content fetch: {conn_err}. URL: {url}")
            return False, f"Connection error during content fetch: {conn_err}."
        except requests.exceptions.Timeout as timeout_err:
            print(f"DEBUG: Timeout during content fetch: {timeout_err}. URL: {url}")
            return False, f"Timeout during content fetch: {timeout_err}."
        except requests.exceptions.RequestException as req_err:
            print(f"DEBUG: Request error during content fetch: {req_err}. URL: {url}")
            return False, f"Request error during content fetch: {req_err}."
        except Exception as e:
            print(f"DEBUG: Unexpected error during URL content verification: {e}. URL: {url}")
            return False, f"Unexpected error during URL content verification: {e}."
    
    return False, f"Max retries ({max_retries}) reached for URL content verification. URL: {url}"


# --- Main Logic ---

def main():
    global GEMINI_API_KEY # Declare that we are modifying the global variable

    parser = argparse.ArgumentParser(description="AI-powered music data validator for TSV files.")
    parser.add_argument("input_tsv_file", help="Path to the input TSV file to analyze.")
    parser.add_argument("--interactive", action="store_true", help="Enable interactive mode for human review.")
    
    args = parser.parse_args()

    input_tsv_path = args.input_tsv_file
    interactive_mode = args.interactive

    # --- Validate MusicBrainz User-Agent ---
    if MUSICBRAINZ_USER_AGENT == "PlaylistValidator/1.0 (your_email@example.com)":
        print("\nCRITICAL ERROR: Please update MUSICBRAINZ_USER_AGENT in the script!")
        print("MusicBrainz requires a User-Agent string with your contact info for API access.")
        print("E.g., MUSICBRAINZ_USER_AGENT = 'MyPlaylistTool/1.0 (matt@baya.net)'")
        return

    # Determine output file paths
    base, ext = os.path.splitext(input_tsv_path)
    fixed_tsv_file_path = f"{base}-fixed{ext}"
    summary_tsv_file_path = f"{base}-summary.tsv" # Simplified to always be .summary.tsv
    cache_file_path = f"{base}.cache" # New cache file path
    failures_file_path = f"{base}-failures.txt" # New file for logging unverified entries

    # --- Load API Key ---
    api_key_content = read_file_content(API_KEY_FILE)
    if not api_key_content:
        return
    GEMINI_API_KEY = api_key_content
    print("DEBUG: API Key loaded successfully.")

    print(f"Running in {'interactive' if interactive_mode else 'non-interactive'} mode.")
    print(f"Fixed output will be saved to: '{fixed_tsv_file_path}' (replaces previous content).")
    print(f"Validation summary will be saved to: '{summary_tsv_file_path}'.")
    print(f"Cache will be saved/loaded from: '{cache_file_path}'.")
    print(f"Failures will be logged to: '{failures_file_path}'.")

    # Clear previous failures log at the start of a new run
    try:
        if os.path.exists(failures_file_path):
            os.remove(failures_file_path)
            print(f"DEBUG: Cleared old failures log: '{failures_file_path}'.")
    except Exception as e:
        print(f"WARNING: Could not clear old failures log '{failures_file_path}': {e}")


    prompt_content = read_file_content(PROMPT_FILE_NAME)
    if not prompt_content:
        return
    print(f"DEBUG: Prompt content loaded successfully.")

    # Read input TSV
    input_records = []
    input_headers = [] 
    try:
        with open(input_tsv_path, 'r', encoding='utf-8') as f:
            input_lines = [line.strip() for line in f if line.strip()]
        
        if not input_lines:
            print(f"Input TSV file '{input_tsv_path}' is empty or only contains whitespace lines.")
            return
        
        input_headers = input_lines[0].split('\t')
        
        for line in input_lines[1:]:
            parts = line.split('\t')
            while len(parts) < len(input_headers):
                parts.append('')
            input_records.append(parts)
            
        print(f"DEBUG: Read {len(input_headers)} headers and {len(input_records)} records from '{input_tsv_path}'.")
        
    except FileNotFoundError:
        print(f"Error: Input TSV file '{input_tsv_path}' not found. Please create it.")
        return
    except Exception as e:
        print(f"Error reading input TSV file '{input_tsv_path}': {e}")
        return

    # --- Determine column indices and final fixed file headers ---
    original_date_col_idx = 0
    original_artist_col_idx = 1 
    original_song_col_idx = 2   
    
    if len(input_headers) < 4: 
        print(f"Error: Input TSV headers are too short. Expected at least 4 columns (e.g., Date, Artist, Song, Comment). Found {len(input_headers)}.")
        return

    final_fixed_file_headers = [
        input_headers[original_date_col_idx],   
        input_headers[original_artist_col_idx], 
        input_headers[original_song_col_idx],   
        "Album_Name",                           
        input_headers[3]                        
    ]
    print(f"DEBUG: Final fixed file headers: {final_fixed_file_headers}")
    
    original_comment_col_idx_in_input = 3 


    output_fixed_data_rows = get_current_data_from_tsv(fixed_tsv_file_path, final_fixed_file_headers, overwrite_mode=True) 
    print(f"DEBUG: Initial output_fixed_data_rows has {len(output_fixed_data_rows)} rows (including header).")
    
    summary_headers = ["Original_Artist", "Corrected_Artist", "Original_Song", "Corrected_Song", "ALBUM_NAME", "Verified", "Note", "Verification_URL"]
    output_summary_data_rows = get_current_data_from_tsv(summary_tsv_file_path, summary_headers, overwrite_mode=True)
    print(f"DEBUG: Initial output_summary_data_rows has {len(output_summary_data_rows)} rows (including header).")


    original_prompt_content_for_update = prompt_content 

    # --- Load Cache ---
    processed_cache = {} 
    if os.path.exists(cache_file_path):
        try:
            with open(cache_file_path, 'r', encoding='utf-8') as f:
                temp_cache_loaded_dict = json.load(f)
                for k_loaded_str, v in temp_cache_loaded_dict.items():
                    processed_cache[k_loaded_str] = v 
            print(f"DEBUG: Loaded {len(processed_cache)} entries from cache '{cache_file_path}'.")
        except json.JSONDecodeError as e:
            print(f"WARNING: Cache file '{cache_file_path}' is corrupted or invalid JSON: {e}. Deleting and starting with empty cache.")
            processed_cache = {}
            try:
                os.remove(cache_file_path)
                print(f"DEBUG: Removed corrupted cache file: '{cache_file_path}'.")
            except Exception as remove_e:
                print(f"WARNING: Failed to remove corrupted cache file '{cache_file_path}': {remove_e}")
        except Exception as e:
            print(f"WARNING: Error loading cache file '{cache_file_path}': {e}. Starting with empty cache.")
            processed_cache = {}
            try:
                os.remove(cache_file_path)
                print(f"DEBUG: Removed problematic cache file: '{cache_file_path}'.")
            except Exception as remove_e:
                print(f"WARNING: Failed to remove problematic cache file '{cache_file_path}': {remove_e}")
    else:
        print(f"DEBUG: Cache file '{cache_file_path}' not found. Starting with empty cache.")

    cache_updated_in_this_run = False 

    for i, record_orig_from_file in enumerate(input_records):
        record = record_orig_from_file[:] 
        while len(record) < len(input_headers):
            record.append('') 

        if len(record) <= original_song_col_idx: 
            print(f"WARNING: Skipping row {i+2} in input TSV: Core columns (Date/Artist/Song) are missing or record too short after padding. Found {len(record)} columns, expected at least {original_song_col_idx + 1}.")
            
            fixed_record_for_malformed = [
                record[original_date_col_idx] if len(record) > original_date_col_idx else '', 
                record[original_artist_col_idx] if len(record) > original_artist_col_idx else '', 
                record[original_song_col_idx] if len(record) > original_song_col_idx else '',   
                'N/A', 
                'Input row malformed (column count mismatch). No validation.'
            ]
            while len(fixed_record_for_malformed) < len(final_fixed_file_headers):
                fixed_record_for_malformed.append('')
            summary_entry = [
                record[original_artist_col_idx] if len(record) > original_artist_col_idx else 'N/A',
                record[original_artist_col_idx] if len(record) > original_artist_col_idx else 'N/A',
                record[original_song_col_idx] if len(record) > original_song_col_idx else 'N/A',
                record[original_song_col_idx] if len(record) > original_song_col_idx else 'N/A',
                'N/A', 
                'NO',
                'Input row malformed (column count mismatch). No validation performed.',
                ''
            ]
            
            output_fixed_data_rows.append(fixed_record_for_malformed)
            output_summary_data_rows.append(summary_entry)
            write_tsv_data(fixed_tsv_file_path, output_fixed_data_rows)
            write_tsv_data(summary_tsv_file_path, output_summary_data_rows)
            continue
            
        original_date = record[original_date_col_idx] 
        
        original_artist = record[original_artist_col_idx].strip() 
        original_song = record[original_song_col_idx].strip() 

        original_comment_content = record[original_comment_col_idx_in_input] 
        original_comment_content = ' '.join(original_comment_content.split()).strip() 
        
        if not original_comment_content:
            original_comment_content = ""

        print(f"\n--- Processing Entry {i+1}/{len(input_records)}: '{original_artist}' - '{original_song}' ---")

        final_fixed_artist = original_artist
        final_fixed_song = original_song
        final_fixed_album_name = 'N/A' 
        final_summary_artist = original_artist
        final_summary_song = original_song
        final_summary_album_name = 'N/A' 
        final_summary_verified = 'NO' 
        final_summary_note = "Processing initiated."
        final_summary_url = ''

        cache_key_str = f"{original_artist}::{original_song}" 
        
        if cache_key_str in processed_cache: 
            print(f"DEBUG: Duplicate entry found in cache for '{original_artist}' - '{original_song}'. Using cached result. Skipping all API calls.")
            cached_result = processed_cache[cache_key_str] 
            
            final_fixed_artist = cached_result['CORRECTED_ARTIST']
            final_fixed_song = cached_result['CORRECTED_SONG']
            final_fixed_album_name = cached_result['ALBUM_NAME'] 
            final_summary_artist = cached_result['CORRECTED_ARTIST']
            final_summary_song = cached_result['CORRECTED_SONG']
            final_summary_album_name = cached_result['ALBUM_NAME'] 
            final_summary_verified = cached_result['VERIFIED']
            final_summary_note = cached_result['NOTE']
            final_summary_url = cached_result['VERIFICATION_URL']
            
        else: # Not in cache, proceed with API calls and full validation
            cache_updated_in_this_run = True # This will trigger a cache save.

            # --- Attempt 1: MusicBrainz Lookup for Original Artist/Song ---
            mb_artist_name_1, mb_artist_mbid_1 = lookup_artist_in_musicbrainz(original_artist)
            
            mb_verified_in_first_pass = False # Flag to track if MB verified in first pass

            if mb_artist_name_1 and mb_artist_mbid_1:
                mb_song_title_1, mb_album_name_1, mb_url_1, mb_note_1 = lookup_release_and_track_in_musicbrainz(mb_artist_mbid_1, original_song)
                if mb_song_title_1 and mb_album_name_1 and mb_url_1:
                    # Original artist and song verified directly by MB. This is the "correct as is" path.
                    final_fixed_artist = mb_artist_name_1
                    final_fixed_song = mb_song_title_1
                    final_fixed_album_name = mb_album_name_1
                    final_summary_artist = mb_artist_name_1
                    final_summary_song = mb_song_title_1
                    final_summary_album_name = mb_album_name_1
                    final_summary_verified = 'YES'
                    final_summary_note = f"Verified artist, song, and album via MusicBrainz. {mb_note_1}"
                    final_summary_url = mb_url_1
                    mb_verified_in_first_pass = True # Set flag that MB found it in first pass
                    print(f"VERIFIED (MB Original): '{original_artist}' - '{original_song}' --> '{final_summary_artist}' - '{final_summary_song}' ({final_summary_album_name})") # Explicit success message

                else:
                    # Original artist found, but song not verified by MB.
                    final_summary_note = f"MusicBrainz found artist '{mb_artist_name_1}' but not song '{original_song}'. {mb_note_1}. "
            else:
                # Original artist not found in MusicBrainz.
                final_summary_note = f"MusicBrainz did not find artist '{original_artist}'. "

            # --- Attempt 2: If MB did NOT verify original, call Gemini for candidate corrections ---
            # This is where the primary Gemini call is conditional.
            # Only call Gemini if MusicBrainz couldn't verify the original entry.
            if not mb_verified_in_first_pass:
                print("DEBUG: MusicBrainz did not directly verify original. Consulting Gemini for candidates...")
                gemini_candidates = call_gemini_for_validation( 
                    prompt_content, original_artist, original_song
                )
                
                proposed_artist_candidate = gemini_candidates.get('PROPOSED_ARTIST_CANDIDATE', original_artist)
                proposed_song_candidate = gemini_candidates.get('PROPOSED_SONG_CANDIDATE', original_song)

                # --- Attempt 3: MusicBrainz Lookup Attempt 2: Gemini Proposed Candidates ---
                # This runs ONLY if the original was NOT verified by MB AND Gemini proposed something different.
                if proposed_artist_candidate != original_artist or proposed_song_candidate != original_song:
                    print(f"DEBUG: Retrying MusicBrainz with Gemini candidates: '{proposed_artist_candidate}' - '{proposed_song_candidate}'")
                    
                    mb_artist_name_2, mb_artist_mbid_2 = lookup_artist_in_musicbrainz(proposed_artist_candidate)
                    
                    if mb_artist_name_2 and mb_artist_mbid_2:
                        mb_song_title_2, mb_album_name_2, mb_url_2, mb_note_2 = lookup_release_and_track_in_musicbrainz(mb_artist_mbid_2, proposed_song_candidate)
                        
                        if mb_song_title_2 and mb_album_name_2 and mb_url_2:
                            final_fixed_artist = mb_artist_name_2
                            final_fixed_song = mb_song_title_2
                            final_fixed_album_name = mb_album_name_2
                            final_summary_artist = mb_artist_name_2
                            final_summary_song = mb_song_title_2
                            final_summary_album_name = mb_album_name_2
                            final_summary_verified = 'YES'
                            final_summary_note = f"Corrected based on Gemini suggestion and verified via MusicBrainz. {mb_note_2}"
                            final_summary_url = mb_url_2
                            print(f"VERIFIED (MB Candidate): '{original_artist}' - '{original_song}' --> '{final_summary_artist}' - '{final_summary_song}' ({final_summary_album_name})") # Explicit success message
                        else:
                            # Gemini's artist candidate found, but song not.
                            final_summary_note += f"MusicBrainz found candidate artist '{mb_artist_name_2}' but not song '{proposed_song_candidate}'. {mb_note_2}. "
                    else:
                        # Gemini's artist candidate not found.
                        final_summary_note += f"MusicBrainz did not find candidate artist '{proposed_artist_candidate}'. "
                else: # Gemini found no beneficial corrections
                    final_summary_note += "Gemini found no beneficial corrections. "

            # --- Final Summary Note Adjustment if still unverified ---
            if final_summary_verified == 'NO' and final_summary_note == "Processing initiated.":
                final_summary_note = "Could not verify via MusicBrainz (original or Gemini candidates). No corrections applied."
            elif final_summary_verified == 'NO' and ("MusicBrainz found artist" in final_summary_note or "MusicBrainz did not find artist" in final_summary_note):
                 final_summary_note += "Still unverified after attempting Gemini candidates."

            # --- Step 4: Manual / Gemini URL Verification (Only if still unverified) ---
            if final_summary_verified == 'NO': # Only if MusicBrainz verification (both attempts) failed
                # This is where we attempt to get a direct URL from Gemini and verify its content.
                gemini_url_attempts = 0
                max_gemini_url_attempts = 2 # Limit Gemini's attempts to provide a verifiable URL

                while final_summary_verified == 'NO' and gemini_url_attempts < max_gemini_url_attempts:
                    gemini_url_attempts += 1
                    print(f"DEBUG: MusicBrainz failed to verify. Asking Gemini for verification URL (Attempt {gemini_url_attempts}/{max_gemini_url_attempts})...")
                    
                    # Call Gemini for URL suggestion
                    gemini_url_result = call_gemini_for_url_verification( 
                        prompt_content, 
                        final_summary_artist, # Use current best artist guess (may be original or Gemini's candidate)
                        final_summary_song,   # Use current best song guess (may be original or Gemini's candidate)
                        final_summary_album_name, # Pass the album if available (N/A otherwise)
                        final_summary_note, # Pass previous MB note for context
                        last_bad_url_reason=f"Previous attempt failed content verification for URL: {gemini_url_result.get('VERIFICATION_URL', 'N/A')}." if gemini_url_attempts > 1 else "" 
                    )

                    if gemini_url_result.get('VERIFIED') == 'YES' and gemini_url_result.get('VERIFICATION_URL'):
                        proposed_gemini_url = gemini_url_result.get('VERIFICATION_URL')
                        proposed_gemini_note = gemini_url_result.get('NOTE')
                        
                        print(f"DEBUG: Gemini suggested URL: {proposed_gemini_url}. Attempting script-side content verification...")

                        # --- Script-side content verification ---
                        url_content_verified, content_check_note = verify_url_content_in_script(
                            proposed_gemini_url, 
                            final_summary_artist, 
                            final_summary_song,   
                            final_summary_album_name 
                        )

                        if url_content_verified:
                            final_fixed_artist = final_summary_artist 
                            final_fixed_song = final_summary_song     
                            final_fixed_album_name = final_summary_album_name 
                            final_summary_verified = 'YES'
                            final_summary_note = f"Verified via Gemini URL and script content check. {proposed_gemini_note}. Details: {content_check_note}"
                            final_summary_url = proposed_gemini_url
                            print(f"VERIFIED (Gemini URL & Content Check): '{original_artist}' - '{original_song}' --> '{final_summary_artist}' - '{final_summary_song}' ({final_summary_album_name}) via {final_summary_url}")
                            break # Exit while loop, successfully verified
                        else:
                            # Gemini URL failed content check, loop for another attempt (if max_attempts not reached)
                            final_summary_note = f"Gemini suggested URL '{proposed_gemini_url}' failed content check: {content_check_note}. Asking Gemini for another URL."
                            print(f"DEBUG: Script-side content verification FAILED for URL: {proposed_gemini_url}. Reason: {content_check_note}.")
                    else:
                        # Gemini did not provide a usable URL or verified it as NO, break out of loop
                        final_summary_note = f"Verification failed after {gemini_url_attempts} Gemini URL lookup attempts: {gemini_url_result.get('NOTE', 'No specific reason given by AI.')}"
                        break # Exit while loop, no more URLs from Gemini

            # --- Store final result in cache (after all attempts and decisions) ---
            processed_cache[cache_key_str] = { 
                'ORIGINAL_ARTIST': original_artist, 
                'ORIGINAL_SONG': original_song, 
                'CORRECTED_ARTIST': final_summary_artist, 
                'CORRECTED_SONG': final_summary_song,
                'ALBUM_NAME': final_summary_album_name, 
                'VERIFIED': final_summary_verified, 
                'NOTE': final_summary_note, 
                'VERIFICATION_URL': final_summary_url
            }

        # --- Update fixed_data.tsv (in-place modification) ---
        fixed_entry_values = [
            original_date, 
            final_fixed_artist, 
            final_fixed_song,   
            final_fixed_album_name, 
            original_comment_content 
        ]
        
        output_fixed_data_rows.append(fixed_entry_values)
        write_tsv_data(fixed_tsv_file_path, output_fixed_data_rows) 

        # --- Update summary.tsv (new file with all details) ---
        summary_entry_values = [
            original_artist,           
            final_summary_artist,      
            original_song,             
            final_summary_song,        
            final_summary_album_name,  
            final_summary_verified,    
            final_summary_note,        
            final_summary_url          
        ]
        output_summary_data_rows.append(summary_entry_values)
        write_tsv_data(summary_tsv_file_path, output_summary_data_rows)

        # --- Save Cache Incrementally ---
        if cache_updated_in_this_run: 
            try:
                with open(cache_file_path, 'w', encoding='utf-8') as f:
                    json.dump(processed_cache, f, indent=2)
                print(f"DEBUG: Cache saved incrementally to '{cache_file_path}'.")
            except Exception as e:
                print(f"WARNING: Failed to save cache to '{cache_file_path}' incrementally: {e}")


    print("\n--- Script Finished ---")
    print(f"Number of entries in source file: {len(input_records)}") 
    print(f"Number of entries in fixed file: {len(output_fixed_data_rows) - 1}") 
    print(f"Corrected data (in original format) saved to '{fixed_tsv_file_path}'.")
    print(f"Validation summary saved to '{summary_tsv_file_path}'.")
    if not interactive_mode:
        print("Remember to review the '-fixed.tsv' and '-summary.tsv' files for accuracy.")
    
    # --- Final Save Cache ---
    if cache_updated_in_this_run:
        try:
            with open(cache_file_path, 'w', encoding='utf-8') as f:
                json.dump(processed_cache, f, indent=2)
            print(f"DEBUG: Final cache saved to '{cache_file_path}'.")
        except Exception as e:
            print(f"WARNING: Failed to save cache to '{cache_file_path}' during final save: {e}")


if __name__ == "__main__":
    main()
