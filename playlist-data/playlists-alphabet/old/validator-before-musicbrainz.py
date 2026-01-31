import os
import requests
import json
import datetime
import shutil
import re
import argparse
import time
import ast # For ast.literal_eval

# --- Configuration ---
PROMPT_FILE_NAME = 'prompt.txt'
API_KEY_FILE = 'key.txt' # File containing your Gemini API Key

# --- IMPORTANT: Ensure this matches your Gemini API endpoint structure ---
GEMINI_API_BASE_ENDPOINT = 'https://generativelanguage.googleapis.com' 
# Using gemini-2.5-pro as requested
GEMINI_API_MODEL_PATH = '/v1beta/models/gemini-2.5-pro:generateContent'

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
    # This regex handles multiline values (like NOTE) by capturing everything until the start of the next key or end of string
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

# This function is now simplified to always append, as `get_current_data_from_tsv` with overwrite_mode
# handles the initial state (headers only) for each run.
def add_tsv_entry(target_data_list, new_row_values):
    """
    Simply appends a new row to the target TSV data list.
    `target_data_list` is the list of lists that holds the TSV data in memory.
    """
    target_data_list.append(new_row_values)
    return target_data_list

# --- Functions that interact with Gemini and perform validation logic ---

def call_gemini_for_validation(prompt_content, original_artist, original_song):
    """
    Runs the primary AI validation for a single artist-song pair.
    Returns a dictionary of the validation result (parsed Gemini output).
    """
    # Construct the full prompt text including the specific input
    full_prompt_text = f"""
{prompt_content}

ARTIST_TO_VALIDATE: {original_artist}
SONG_TO_VALIDATE: {original_song}
"""
    raw_validation_output = call_gemini_api(full_prompt_text) # Pass the constructed full prompt_text
    
    if not raw_validation_output:
        print(f"API call failed for initial validation for: {original_artist} - {original_song}")
        # Return default unverified state on API call failure
        validation_result = {
            'ORIGINAL_ARTIST': original_artist, 'CORRECTED_ARTIST': original_artist,
            'ORIGINAL_SONG': original_song, 'CORRECTED_SONG': original_song,
            'ALBUM_NAME': 'N/A', # Default for new album field
            'VERIFIED': 'NO', 'NOTE': 'API call failed during primary validation. No verification.', 'VERIFICATION_URL': ''
        }
    else:
        validation_result = parse_gemini_output(raw_validation_output)
        
        # Ensure all expected keys are present with defaults
        validation_result.setdefault('ORIGINAL_ARTIST', original_artist)
        validation_result.setdefault('CORRECTED_ARTIST', original_artist)
        validation_result.setdefault('ORIGINAL_SONG', original_song)
        validation_result.setdefault('CORRECTED_SONG', original_song)
        validation_result.setdefault('ALBUM_NAME', 'N/A') # Default for new album field
        validation_result.setdefault('VERIFIED', 'NO')
        validation_result.setdefault('NOTE', 'Validation process issue or missing data.')
        validation_result.setdefault('VERIFICATION_URL', '')

        print(f"Initial AI Suggestion:\n{json.dumps(validation_result, indent=2)}")
    
    return validation_result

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
ORIGINAL_ARTIST: {validation_result.get('ORIGINAL_ARTIST', original_artist)}
CORRECTED_ARTIST: {validation_result.get('CORRECTED_ARTIST', original_artist)}
ORIGINAL_SONG: {validation_result.get('ORIGINAL_SONG', original_song)}
CORRECTED_SONG: {validation_result.get('CORRECTED_SONG', original_song)}
ALBUM_NAME: {validation_result.get('ALBUM_NAME', 'N/A')}
VERIFIED: {validation_result.get('VERIFIED', 'NO')}
NOTE: {validation_result.get('NOTE', 'No note from previous validation.')}
VERIFICATION_URL: {validation_result.get('VERIFICATION_URL', 'N/A')}

---
User's Explanation for Rejection:
{user_explanation}

---
Based on this, provide ONLY the full, corrected version of the prompt. Do not include any other text or explanation.
"""
    raw_output = call_gemini_api(prompt_correction_request_text)
    return raw_output # This function returns raw text (the new prompt), not parsed dict

def call_gemini_for_self_verification(prompt_content, original_artist, original_song, primary_validation_result):
    """
    Runs the secondary AI self-verification for a primary validation result.
    Returns a dictionary with 'VERIFIED' (YES/NO) and 'NOTE' from the secondary AI, or defaults on API failure.
    """
    self_verification_request_text = f"""
You are an AI validator for music data. Your task is to verify the accuracy of a previously generated correction for an artist and song.
You must rigorously check the provided VERIFICATION_URL to ensure it. explicitly and unequivocally supports the corrected artist and song combination.
If the URL is invalid, broken, or does not contain the claimed information, the verification fails.

---
Current Validation Rules (for context, do not modify these directly):
\"\"\"
{prompt_content}
\"\"\"

---
Original Input:
ARTIST_TO_VALIDATE: {original_artist}
SONG_TO_VALIDATE: {original_song}

---
Proposed Correction (from primary validator):
ORIGINAL_ARTIST: {primary_validation_result.get('ORIGINAL_ARTIST', original_artist)}
CORRECTED_ARTIST: {primary_validation_result.get('CORRECTED_ARTIST', original_artist)}
ORIGINAL_SONG: {primary_validation_result.get('ORIGINAL_SONG', original_song)}
CORRECTED_SONG: {primary_validation_result.get('CORRECTED_SONG', original_song)}
ALBUM_NAME: {primary_validation_result.get('ALBUM_NAME', 'N/A')}
VERIFIED: {primary_validation_result.get('VERIFIED', 'NO')}
NOTE: {primary_validation_result.get('NOTE', 'No note from primary validation.')}
VERIFICATION_URL: {primary_validation_result.get('VERIFICATION_URL', 'N/A')}

---
Based on the provided Proposed Correction, especially critically examining the VERIFICATION_URL and its content, determine if the proposed correction is valid and truly verified.
You MUST return your decision in the following key-value format. Do not add any other text.

VERIFIED: [YES or NO]
NOTE: [A brief note explaining your verification decision. If NO, state why the verification failed (e.g., URL invalid, URL content does not match claim, information is ambiguous, original artist/song was correct and should not have been changed).]
"""
    raw_output = call_gemini_api(self_verification_request_text)
    
    if not raw_output:
        print("API call failed for AI self-verification. Defaulting to NO verification.")
        return {'VERIFIED': 'NO', 'NOTE': 'AI self-verification API call failed.'}
    
    ai_verification_result = parse_gemini_output(raw_output)
    
    ai_verification_result.setdefault('VERIFIED', 'NO')
    ai_verification_result.setdefault('NOTE', 'Could not parse verification note.')

    print(f"AI Self-Verification Result: {ai_verification_result.get('VERIFIED')}")
    print(f"AI Self-Verification Note: {ai_verification_result.get('NOTE')}")

    return ai_verification_result


# --- Main Logic ---

def main():
    global GEMINI_API_KEY # Declare that we are modifying the global variable

    parser = argparse.ArgumentParser(description="AI-powered music data validator for TSV files.")
    parser.add_argument("input_tsv_file", help="Path to the input TSV file to analyze.")
    parser.add_argument("--interactive", action="store_true", help="Enable interactive mode for human review.")
    
    args = parser.parse_args()

    input_tsv_path = args.input_tsv_file
    interactive_mode = args.interactive

    # Determine output file paths
    base, ext = os.path.splitext(input_tsv_path)
    fixed_tsv_file_path = f"{base}-fixed{ext}"
    summary_tsv_file_path = f"{base}-summary.tsv" # Simplified to always be .summary.tsv
    cache_file_path = f"{base}.cache" # New cache file path

    # --- Load API Key ---
    api_key_content = read_file_content(API_KEY_FILE)
    if not api_key_content:
        # Error message already printed by read_file_content
        return
    GEMINI_API_KEY = api_key_content
    print("DEBUG: API Key loaded successfully.")

    print(f"Running in {'interactive' if interactive_mode else 'non-interactive'} mode.")
    print(f"Fixed output will be saved to: '{fixed_tsv_file_path}' (replaces previous content).")
    print(f"Validation summary will be saved to: '{summary_tsv_file_path}'.")
    print(f"Cache will be saved/loaded from: '{cache_file_path}'.")


    prompt_content = read_file_content(PROMPT_FILE_NAME)
    if not prompt_content:
        return
    print(f"DEBUG: Prompt content loaded successfully.")

    # Read input TSV
    input_records = []
    input_headers = [] # This will hold the original headers
    try:
        with open(input_tsv_path, 'r', encoding='utf-8') as f:
            input_lines = [line.strip() for line in f if line.strip()]
        
        if not input_lines:
            print(f"Input TSV file '{input_tsv_path}' is empty or only contains whitespace lines.")
            return
        
        input_headers = input_lines[0].split('\t')
        
        # Robustly read records, ensuring all fields are present even if empty
        for line in input_lines[1:]:
            parts = line.split('\t')
            # Pad the record to match the input_headers length if it's shorter (e.g., missing trailing comment)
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
    
    # Verify minimum headers for Date, Artist, Song, Comments (4 columns)
    if len(input_headers) < 4: 
        print(f"Error: Input TSV headers are too short. Expected at least 4 columns (e.g., Date, Artist, Song, Comment). Found {len(input_headers)}.")
        return

    # The 'fixed' file headers will be [Date, Artist, Song, Album_Name, Comments]
    # Assuming input_headers are: [date, artist, song, comments] after fix_comments.py
    final_fixed_file_headers = [
        input_headers[original_date_col_idx],   # e.g., 'date' (index 0)
        input_headers[original_artist_col_idx], # e.g., 'artist' (index 1)
        input_headers[original_song_col_idx],   # e.g., 'song' (index 2)
        "Album_Name",                           # New column at index 3
        input_headers[3]                        # Original 'comments' header (which is at index 3 in input_headers)
    ]
    print(f"DEBUG: Final fixed file headers: {final_fixed_file_headers}")
    
    # original_comment_col_idx_in_input is the index of the original comment column in the *input record* (after fix_comments.py)
    original_comment_col_idx_in_input = 3 # This is now consistently 3, as fix_comments.py ensures 4 columns.


    # Get initial fixed data (headers only, because overwrite_mode=True)
    # This list will be built up row by row in the loop.
    output_fixed_data_rows = get_current_data_from_tsv(fixed_tsv_file_path, final_fixed_file_headers, overwrite_mode=True) 
    print(f"DEBUG: Initial output_fixed_data_rows has {len(output_fixed_data_rows)} rows (including header).")
    
    # Initialize summary data with its specific headers
    # This list will be built up row by row in the loop.
    summary_headers = ["Original_Artist", "Corrected_Artist", "Original_Song", "Corrected_Song", "ALBUM_NAME", "Verified", "Note", "Verification_URL"]
    output_summary_data_rows = get_current_data_from_tsv(summary_tsv_file_path, summary_headers, overwrite_mode=True)
    print(f"DEBUG: Initial output_summary_data_rows has {len(output_summary_data_rows)} rows (including header).")


    original_prompt_content_for_update = prompt_content # Keep a copy for prompt update calls

    # --- Load Cache ---
    processed_cache = {} # This dict will ALWAYS use string keys internally
    if os.path.exists(cache_file_path):
        try:
            with open(cache_file_path, 'r', encoding='utf-8') as f:
                temp_cache_loaded_dict = json.load(f)
                # Populate processed_cache with string keys from loaded JSON
                # This explicitly handles potential old malformed keys by converting them to canonical string format
                for k_loaded_str, v in temp_cache_loaded_dict.items():
                    # Attempt to parse keys like "('Artist', 'Song')" from old corrupted caches
                    if k_loaded_str.startswith("('") and k_loaded_str.endswith("')") and '::' not in k_loaded_str:
                        try:
                            # Safely evaluate string representation of tuple to get the tuple
                            import ast # Import ast for literal_eval
                            parsed_tuple = ast.literal_eval(k_loaded_str) 
                            if isinstance(parsed_tuple, tuple) and len(parsed_tuple) == 2:
                                # Re-format into our canonical "artist::song" string key
                                cleaned_k_str = f"{parsed_tuple[0]}::{parsed_tuple[1]}"
                                processed_cache[cleaned_k_str] = v
                                print(f"DEBUG: Converted old-format cache key '{k_loaded_str}' to new string format.")
                            else:
                                print(f"WARNING: Malformed cache key '{k_loaded_str}' found during load (eval to non-tuple). Skipping entry.")
                        except (SyntaxError, ValueError) as eval_error: # ast.literal_eval raises ValueError, not TypeError/NameError
                            print(f"WARNING: Malformed cache key '{k_loaded_str}' found during load (eval error: {eval_error}). Skipping entry.")
                    else:
                        # If it's already in the "artist::song" format or another string, just use it directly
                        processed_cache[k_loaded_str] = v
            print(f"DEBUG: Loaded {len(processed_cache)} entries from cache '{cache_file_path}'.")
        except json.JSONDecodeError as e:
            print(f"WARNING: Cache file '{cache_file_path}' is corrupted or invalid JSON: {e}. Deleting and starting with empty cache.")
            processed_cache = {}
            # Delete the corrupted file so it doesn't cause future errors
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

    # Flag to track if any new API calls were made or manual changes occurred in this run
    # This dictates if the cache needs to be saved at the end of the run.
    cache_updated_in_this_run = False 

    for i, record_orig_from_file in enumerate(input_records):
        # Create a mutable copy and pad it to expected input_headers length for safe indexing
        record = record_orig_from_file[:] # Make a mutable copy
        while len(record) < len(input_headers):
            record.append('') # Pad with empty strings for missing trailing columns

        # Now, ensure core columns are present before processing
        # This check is for truly broken rows, not just missing optional trailing columns
        if len(record) <= original_song_col_idx: 
            print(f"WARNING: Skipping row {i+2} in input TSV: Core columns (Date/Artist/Song) are missing or record too short after padding. Found {len(record)} columns, expected at least {original_song_col_idx + 1}.")
            
            # Prepare fixed record for truly malformed input
            fixed_record_for_malformed = [
                record[original_date_col_idx] if len(record) > original_date_col_idx else '', # Date
                record[original_artist_col_idx] if len(record) > original_artist_col_idx else '', # Artist
                record[original_song_col_idx] if len(record) > original_song_col_idx else '',   # Song
                'N/A', # Album Name
                'Input row malformed (core columns missing). No validation.' # Comment
            ]
            # Ensure it matches the exact expected number of columns for the fixed output file
            while len(fixed_record_for_malformed) < len(final_fixed_file_headers):
                fixed_record_for_malformed.append('')
            
            # Prepare summary record for malformed input
            summary_entry = [
                record[original_artist_col_idx] if len(record) > original_artist_col_idx else 'N/A',
                record[original_artist_col_idx] if len(record) > original_artist_col_idx else 'N/A',
                record[original_song_col_idx] if len(record) > original_song_col_idx else 'N/A',
                record[original_song_col_idx] if len(record) > original_song_col_idx else 'N/A',
                'N/A', # Album Name for summary
                'NO',
                'Input row malformed (core columns missing). No validation performed.',
                ''
            ]
            
            # Add to the lists that will be written to fixed/summary files.
            output_fixed_data_rows.append(fixed_record_for_malformed)
            output_summary_data_rows.append(summary_entry)
            
            # Write after each entry to save progress. This overwrites the file each time.
            write_tsv_data(fixed_tsv_file_path, output_fixed_data_rows)
            write_tsv_data(summary_tsv_file_path, output_summary_data_rows)
            
            # No cache update for malformed records.
            continue # Skip to next input record
            
        original_date = record[original_date_col_idx] 
        
        # --- Standardize input artist and song for cache key consistency ---
        original_artist = record[original_artist_col_idx].strip() 
        original_song = record[original_song_col_idx].strip() 

        original_comment_content = record[original_comment_col_idx_in_input] 
        original_comment_content = ' '.join(original_comment_content.split()).strip() 
        
        if not original_comment_content:
            original_comment_content = ""

        print(f"\n--- Processing Entry {i+1}/{len(input_records)}: '{original_artist}' - '{original_song}' ---")

        # --- Initialize final_* variables with default (original) values ---
        final_fixed_artist = original_artist
        final_fixed_song = original_song
        final_fixed_album_name = 'N/A' 
        
        final_summary_artist = original_artist
        final_summary_song = original_song
        final_summary_album_name = 'N/A' 
        final_summary_verified = 'NO' 
        final_summary_note = "Processing initiated."
        final_summary_url = ''

        # --- Caching Check (using standardized string key for lookup) ---
        cache_key_str = f"{original_artist}::{original_song}" # String form for lookup and storage
        
        if cache_key_str in processed_cache: # Lookup using string key
            print(f"DEBUG: Duplicate entry found in cache for '{original_artist}' - '{original_song}'. Using cached result. Skipping API calls.")
            cached_result = processed_cache[cache_key_str] # Retrieve using string key
            
            # Populate final_* variables from cache's stored outcome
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
            # This 'else' branch executes if the entry is NOT found in the cache.
            # Thus, we are performing a *new* lookup.
            
            # --- Call primary Gemini validator ---
            initial_validation_result = call_gemini_for_validation( 
                prompt_content, original_artist, original_song
            )
            
            # If initial API call failed (returns None or default unverified)
            if not initial_validation_result or (initial_validation_result.get('VERIFIED') == 'NO' and 'API call failed' in initial_validation_result.get('NOTE', '')):
                print(f"API call failed for initial validation. Skipping full process for: {original_artist} - {original_song}")
                # final_fixed_* will remain original (initialized default)
                # final_fixed_album_name remains 'N/A'
                final_summary_note = "API call failed during primary validation. No verification."

            else: # Initial API call succeeded, process its result
                # Update final_* with AI's initial proposal
                final_fixed_artist = initial_validation_result['CORRECTED_ARTIST']
                final_fixed_song = initial_validation_result['CORRECTED_SONG']
                final_fixed_album_name = initial_validation_result.get('ALBUM_NAME', 'N/A') 
                
                final_summary_artist = initial_validation_result['CORRECTED_ARTIST']
                final_summary_song = initial_validation_result['CORRECTED_SONG']
                final_summary_album_name = initial_validation_result.get('ALBUM_NAME', 'N/A') 
                final_summary_verified = initial_validation_result['VERIFIED']
                final_summary_note = initial_validation_result['NOTE']
                final_summary_url = initial_validation_result['VERIFICATION_URL']

                # --- Conditional Self-Verification ---
                # Only run secondary AI validation if a correction was proposed OR primary verification failed.
                # This explicitly avoids unnecessary secondary API calls for entries already verified as correct by primary AI.
                needs_self_verification = (
                    final_fixed_artist != original_artist or
                    final_fixed_song != original_song or
                    final_summary_verified == 'NO' # If primary AI couldn't verify (and no API error note)
                )

                if needs_self_verification:
                    if interactive_mode:
                        print("\n--- Human Review of Proposed Change ---")
                        print(f"Original Artist:           '{original_artist}'")
                        print(f"Original Song:             '{original_song}'")
                        print(f"Proposed Corrected Artist: '{final_fixed_artist}'") 
                        print(f"Proposed Corrected Song:   '{final_fixed_song}'")   
                        print(f"Proposed Album Name:       '{final_fixed_album_name}'") # Display album
                        print(f"AI Verified:               {final_summary_verified}")
                        print(f"AI Note:                   {final_summary_note}")
                        print(f"Verification URL:          {final_summary_url if final_summary_url else 'N/A'}")

                        response = input("Is this proposed change acceptable? (yes/no): ").strip().lower()

                        if response == 'yes':
                            print("User accepted the proposed change.")
                            # final_* variables already hold the AI's proposed values
                            cache_updated_in_this_run = True # A new API call led to an accepted change
                        else:
                            user_explanation = input("Why is this proposed change NOT acceptable? (e.g., 'Artist should be X', 'Song Y is correct for this artist', 'URL is broken/wrong'): ").strip()
                            print("\nUser rejected change. Attempting to update prompt.txt based on feedback...")

                            # --- Call Gemini to update prompt based on user feedback ---
                            updated_prompt_text = call_gemini_for_prompt_update( 
                                prompt_content, # use prompt_content here for consistency
                                original_artist, original_song,
                                initial_validation_result, # Pass original AI result for context
                                user_explanation
                            )
                            
                            if updated_prompt_text:
                                prompt_content = updated_prompt_text # Update current prompt for subsequent records
                                original_prompt_content_for_update = updated_prompt_text # For future prompt corrections
                                # Now, save the updated prompt to disk
                                if not (archive_file(PROMPT_FILE_NAME, original_prompt_content_for_update) and \
                                        write_file_content(PROMPT_FILE_NAME, prompt_content)):
                                    print("Warning: Failed to save updated prompt to disk. Prompt not permanently changed.")
                            else:
                                print("Warning: Gemini API failed to generate a new prompt. Current prompt remains unchanged.")
                            
                            # --- Manual Correction for This Entry (after rejection) ---
                            print("\n--- Manual Correction for This Entry ---")
                            manual_artist = input(f"What should the FINAL CORRECTED ARTIST be for '{original_artist}'? (Press Enter to keep original '{original_artist}'): ").strip()
                            manual_song = input(f"What should the FINAL CORRECTED SONG be for '{original_song}'? (Press Enter to keep original '{original_song}'): ").strip()
                            manual_album = input(f"What should the FINAL ALBUM NAME be for '{original_song}'? (Press Enter to keep 'N/A'): ").strip() or 'N/A'
                            manual_verified_str = input(f"Should this manual entry be VERIFIED? (yes/no): ").strip().lower()
                            manual_note = input(f"Enter a NOTE for this manual correction (e.g., 'User corrected due to X'): ").strip()
                            manual_url = input(f"Enter VERIFICATION_URL for this manual correction (required if 'yes' to verified): ").strip()

                            # Set final_* variables based on user's manual input
                            final_fixed_artist = manual_artist if manual_artist else original_artist
                            final_fixed_song = manual_song if manual_song else original_song
                            final_fixed_album_name = manual_album
                            
                            final_summary_artist = final_fixed_artist
                            final_summary_song = final_fixed_song
                            final_summary_album_name = final_fixed_album_name
                            final_summary_verified = 'YES' if manual_verified_str == 'yes' else 'NO'
                            final_summary_note = manual_note
                            final_summary_url = manual_url

                            # Final confirmation for user's manual correction
                            print("\n--- Confirm Manual Correction ---")
                            print(f"Original Artist:         '{original_artist}'")
                            print(f"Original Song:           '{original_song}'")
                            print(f"Final Corrected Artist (for fixed TSV):  '{final_fixed_artist}'")
                            print(f"Final Corrected Song (for fixed TSV):    '{final_fixed_song}'")
                            print(f"Final Album Name:        '{final_fixed_album_name}'") # Confirm album
                            print(f"Final Summary Verified:  {final_summary_verified}")
                            print(f"Final Summary Note:      {final_summary_note}")
                            print(f"Final Summary URL:       {final_summary_url if final_summary_url else 'N/A'}")
                            
                            confirm_manual_apply = input("Confirm this manual correction is correct and should be applied to the TSV? (yes/no): ").strip().lower()
                            
                            if confirm_manual_apply != 'yes':
                                # If user rejects their own manual correction, revert fixed file to original
                                print("Manual correction rejected by user. Reverting to original values for this entry in fixed TSV and summary.")
                                final_fixed_artist = original_artist
                                final_fixed_song = original_song
                                final_fixed_album_name = 'N/A'
                                final_summary_artist = original_artist
                                final_summary_song = original_song
                                final_summary_album_name = 'N/A'
                                final_summary_verified = 'NO'
                                final_summary_note = "User rejected proposed AI change and subsequent manual correction. Reverted to original."
                                final_summary_url = ''
                            # cache_updated_in_this_run is already True if API call happened
                    
                else: # Non-interactive mode (default) - AI Self-Verification
                    ai_verification_result = call_gemini_for_self_verification( 
                        prompt_content, original_artist, original_song, initial_validation_result
                    )
                    
                    if not ai_verification_result or ai_verification_result.get('VERIFIED') != 'YES':
                        print("AI self-verification failed. Reverting to original values as per self-verification.")
                        final_fixed_artist = original_artist # Revert to original
                        final_fixed_song = original_song     # Revert to original
                        final_fixed_album_name = 'N/A' # Revert album to N/A
                        
                        final_summary_artist = original_artist
                        final_summary_song = original_song
                        final_summary_album_name = 'N/A' # Revert album to N/A
                        final_summary_verified = 'NO'
                        final_summary_note = f"AI self-verification failed: {ai_verification_result.get('NOTE', 'Reason not specified.')}"
                        final_summary_url = ''
                        # Otherwise, final_* variables remain the proposed values from initial_validation_result
                    # cache_updated_in_this_run is already True if API call happened
            
            # --- Store result in cache ---
            # This 'cached_result' will be the final decision (AI's proposed or reverted by AI/user)
            # We store the outcome related to the original (artist, song) pair.
            # The key for processed_cache MUST be a string for JSON serialization.
            processed_cache[cache_key_str] = { 
                'ORIGINAL_ARTIST': original_artist, 
                'ORIGINAL_SONG': original_song, # Store original values for reference in cache, using the clean strip() version
                'CORRECTED_ARTIST': final_summary_artist, 
                'CORRECTED_SONG': final_summary_song,
                'ALBUM_NAME': final_summary_album_name, 
                'VERIFIED': final_summary_verified, 
                'NOTE': final_summary_note, 
                'VERIFICATION_URL': final_summary_url
            }

        # --- Update fixed_data.tsv (in-place modification) ---
        # Construct the row for the fixed TSV:
        # Date, Corrected_Artist, Corrected_Song, Album_Name, Original_Cleaned_Comment
        fixed_entry_values = [
            original_date, # Date (index 0)
            final_fixed_artist, # Corrected Artist (index 1)
            final_fixed_song,   # Corrected Song (index 2)
            final_fixed_album_name, # Album Name (index 3)
            original_comment_content # Original cleaned comment (index 4)
        ]
        
        # Add the constructed row to the list that will be written to fixed_data.tsv
        output_fixed_data_rows.append(fixed_entry_values)
        # Write fixed data after each entry to save progress. This overwrites the file each time.
        write_tsv_data(fixed_tsv_file_path, output_fixed_data_rows) 

        # --- Update summary.tsv (new file with all details) ---
        summary_entry_values = [
            original_artist,           # Original Artist (from input)
            final_summary_artist,      # Corrected Artist (final decision)
            original_song,             # Original Song (from input)
            final_summary_song,        # Corrected Song (final decision)
            final_summary_album_name,  # Album Name (final decision)
            final_summary_verified,    # Verified Status (YES/NO)
            final_summary_note,        # Note (AI's final verification note / user's note)
            final_summary_url          # Verification URL (final decision)
        ]
        # Add the constructed row to the list that will be written to summary_data.tsv
        output_summary_data_rows.append(summary_entry_values)
        # Write summary data after each entry to save progress. This overwrites the file each time.
        write_tsv_data(summary_tsv_file_path, output_summary_data_rows)

        # --- Save Cache Incrementally ---
        # Cache is saved incrementally if cache_updated_in_this_run flag was set to True
        # (meaning a new API call happened for this entry or manual override)
        if cache_updated_in_this_run: 
            try:
                with open(cache_file_path, 'w', encoding='utf-8') as f:
                    json.dump(processed_cache, f, indent=2)
                print(f"DEBUG: Cache saved incrementally to '{cache_file_path}'.")
            except Exception as e:
                print(f"WARNING: Failed to save cache to '{cache_file_path}' incrementally: {e}")


    print("\n--- Script Finished ---")
    print(f"Number of entries in source file: {len(input_records)}") # Total records read
    print(f"Number of entries in fixed file: {len(output_fixed_data_rows) - 1}") # Subtract header
    print(f"Corrected data (in original format) saved to '{fixed_tsv_file_path}'.")
    print(f"Validation summary saved to '{summary_tsv_file_path}'.")
    if not interactive_mode:
        print("Remember to review the '-fixed.tsv' and '-summary.tsv' files for accuracy.")
    
    # --- Final Save Cache (Only if cache was updated during this run) ---
    # This acts as a final safety net to ensure the most up-to-date cache is written if
    # the script exits gracefully, especially if only a few entries were processed.
    # It checks the global `cache_updated_in_this_run` flag.
    if cache_updated_in_this_run:
        try:
            with open(cache_file_path, 'w', encoding='utf-8') as f:
                json.dump(processed_cache, f, indent=2)
            print(f"DEBUG: Final cache saved to '{cache_file_path}'.")
        except Exception as e:
            print(f"WARNING: Failed to save cache to '{cache_file_path}' during final save: {e}")


if __name__ == "__main__":
    main()
