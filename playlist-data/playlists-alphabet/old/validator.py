import os
import requests
import json
import datetime
import shutil
import re
import argparse
import time

# --- Configuration ---
PROMPT_FILE_NAME = 'prompt.txt'
API_KEY_FILE = 'key.txt' # File containing your Gemini API Key

# --- IMPORTANT: Ensure this matches your Gemini API endpoint structure ---
GEMINI_API_BASE_ENDPOINT = 'https://generativelanguage.googleapis.com' 
# Using gemini-2.5-pro as requested
GEMINI_API_MODEL_PATH = '/v1beta/models/gemini-2.5-pro:generateContent'

# --- Global variable for API Key (will be loaded from file) ---
GEMINI_API_KEY = None

# --- Helper Functions ---

def read_file_content(file_name):
    """Reads the content of a specified file."""
    try:
        with open(file_name, 'r', encoding='utf-8') as f:
            return f.read().strip() # .strip() to remove potential trailing newlines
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
            print(f"DEBUG: Calling Gemini API (Attempt {attempt+1}/{max_retries})...") # DEBUG
            response = requests.post(url, headers=headers, data=payload, timeout=90) # Increased timeout for Gemini
            response.raise_for_status() # Raises HTTPError for bad responses (4xx or 5xx)
            
            parsed_response = response.json()
            if 'candidates' in parsed_response and parsed_response['candidates']:
                # Ensure the 'text' part exists within the candidate's content
                if 'text' in parsed_response['candidates'][0]['content']['parts'][0]:
                    print(f"DEBUG: Gemini API call successful (Attempt {attempt+1}).") # DEBUG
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
        print(f"DEBUG: '{file_path}' not found or overwrite_mode is True. {'Creating new file.' if not os.path.exists(file_path) else 'Overwriting existing file.'}") # DEBUG
        if expected_headers:
            print(f"DEBUG: Returning expected headers for new/overwritten file: {expected_headers}") # DEBUG
            return [expected_headers] 
        return []

    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            lines = [line.strip() for line in f if line.strip()] 
        
        if not lines:
            print(f"DEBUG: '{file_path}' is empty.") # DEBUG
            if expected_headers:
                return [expected_headers]
            return []

        current_data = [line.split('\t') for line in lines]
        
        # Check if the first line is the expected header
        if expected_headers and current_data[0] != expected_headers:
            print(f"Warning: '{file_path}' exists but its header does not match the expected format ({len(current_data[0])} vs {len(expected_headers)} cols). {'Overwriting with correct headers.' if overwrite_mode else 'Returning current data with a warning.'}")
            if overwrite_mode:
                print(f"DEBUG: Overwriting '{file_path}' with correct headers.") # DEBUG
                return [expected_headers] 
        
        print(f"DEBUG: Successfully read {len(current_data)} rows from '{file_path}'.") # DEBUG
        return current_data
    except Exception as e:
        print(f"Error reading {file_path}: {e}. {'Returning default headers for overwrite.' if overwrite_mode else 'Returning empty data.'}")
        if overwrite_headers: # Should be expected_headers here
            return [expected_headers]
        return []

def write_tsv_data(file_path, data):
    """Writes the data back to a TSV file."""
    try:
        with open(file_path, 'w', encoding='utf-8') as f:
            for row in data:
                f.write('\t'.join(row) + '\n')
        print(f"DEBUG: Wrote {len(data)} rows to '{file_path}'.") # DEBUG
    except Exception as e:
        print(f"Error writing to '{file_path}': {e}")

def update_tsv_entry_in_place(target_data, original_input_record_for_matching, new_row_values, original_artist_col_idx, original_song_col_idx):
    """
    Updates an existing entry in the target TSV data or appends a new one.
    Matches based on the original artist and song values from the input record.
    `new_row_values` should be the complete row ready to be written.
    """
    found = False
    # Start from index 1 to skip header for matching
    for i in range(1, len(target_data)): 
        # Match based on the original artist and song from the input record,
        # checking against the corresponding positions in the target_data row.
        # It's crucial to compare the specific columns that serve as the "key" for the record.
        # This assumes fixed_data.tsv matches input file's original artist/song columns
        # even if other columns are removed.
        if (len(target_data[i]) > original_artist_col_idx and target_data[i][original_artist_col_idx] == original_input_record_for_matching[original_artist_col_idx]) and \
           (len(target_data[i]) > original_song_col_idx and target_data[i][original_song_col_idx] == original_input_record_for_matching[original_song_col_idx]):
            target_data[i] = new_row_values
            found = True
            print(f"DEBUG: Updated existing row in target_data at index {i}.") # DEBUG
            break
    
    if not found:
        # If not found, append. This assumes headers have already been handled by get_current_data_from_tsv
        target_data.append(new_row_values)
        print(f"DEBUG: Appended new row to target_data.") # DEBUG
    
    return target_data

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
    summary_tsv_file_path = f"{base}-summary.tsv" # New summary file

    # --- Load API Key ---
    api_key_content = read_file_content(API_KEY_FILE)
    if not api_key_content:
        # Error message already printed by read_file_content
        return
    GEMINI_API_KEY = api_key_content
    print("DEBUG: API Key loaded successfully.") # DEBUG

    print(f"Running in {'interactive' if interactive_mode else 'non-interactive'} mode.")
    print(f"Fixed output will be saved to: '{fixed_tsv_file_path}' (replaces previous content).")
    print(f"Validation summary will be saved to: '{summary_tsv_file_path}'.")

    prompt_content = read_file_content(PROMPT_FILE_NAME)
    if not prompt_content:
        return
    print("DEBUG: Prompt content loaded successfully.") # DEBUG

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
        input_records = [line.split('\t') for line in input_lines[1:]]
        print(f"DEBUG: Read {len(input_headers)} headers and {len(input_records)} records from '{input_tsv_path}'.") # DEBUG
        
    except FileNotFoundError:
        print(f"Error: Input TSV file '{input_tsv_path}' not found. Please create it.")
        return
    except Exception as e:
        print(f"Error reading input TSV file '{input_tsv_path}': {e}")
        return

    # --- Determine column indices and final fixed file headers ---
    original_artist_col_idx = 1 # 0-based index for Artist column
    original_song_col_idx = 2   # 0-based index for Song column
    
    # Verify minimum headers for Date, Artist, Song, Comments, Track (5 columns) as per your example
    if len(input_headers) < 5: 
        print(f"Error: Input TSV headers are too short. Expected at least 5 columns (e.g., Date, Artist, Song, Comment, Track). Found {len(input_headers)}.")
        return

    # The 'fixed' file should contain all original columns EXCEPT the last one ('track').
    final_fixed_file_headers = input_headers[:-1] 
    print(f"DEBUG: Final fixed file headers: {final_fixed_file_headers}") # DEBUG
    
    # This is the index of the original comment column (assumed to be before 'track').
    original_comment_col_idx = len(input_headers) - 2 


    # Get initial fixed data, passing the new, truncated headers for the fixed file
    # overwrite_mode=True ensures fixed file starts fresh on each run as requested.
    current_fixed_data = get_current_data_from_tsv(fixed_tsv_file_path, final_fixed_file_headers, overwrite_mode=True) 
    print(f"DEBUG: Initial current_fixed_data has {len(current_fixed_data)} rows (including header).") # DEBUG
    
    # Initialize summary data with its specific headers (summary is always consistent)
    summary_headers = ["Original_Artist", "Corrected_Artist", "Original_Song", "Corrected_Song", "Verified", "Note", "Verification_URL"]
    current_summary_data = get_current_data_from_tsv(summary_tsv_file_path, summary_headers, overwrite_mode=True)
    print(f"DEBUG: Initial current_summary_data has {len(current_summary_data)} rows (including header).") # DEBUG


    original_prompt_content_for_update = prompt_content # Keep a copy for prompt update calls

    # --- Caching for duplicate entries ---
    processed_cache = {} # Key: (original_artist, original_song), Value: validation_result dict

    for i, record in enumerate(input_records):
        # Make sure the input record has enough columns for all expected original data
        if len(record) < len(input_headers): 
            print(f"WARNING: Skipping row {i+2} in input TSV: Row has {len(record)} columns, expected {len(input_headers)}. Data mismatch with headers.")
            
            # Prepare fixed record for malformed input: take all columns up to the one before the 'track' column
            fixed_record_for_malformed = record[:]
            # Pad or truncate to match the expected number of columns for the fixed output file
            if len(fixed_record_for_malformed) > len(final_fixed_file_headers):
                fixed_record_for_malformed = fixed_record_for_malformed[:len(final_fixed_file_headers)]
            else: # Pad if it's too short
                 while len(fixed_record_for_malformed) < len(final_fixed_file_headers):
                    fixed_record_for_malformed.append('')
            
            # Prepare summary record for malformed input
            # Use original artist/song if available, otherwise 'N/A'
            summary_entry = [
                record[original_artist_col_idx] if len(record) > original_artist_col_idx else 'N/A',
                record[original_artist_col_idx] if len(record) > original_artist_col_idx else 'N/A',
                record[original_song_col_idx] if len(record) > original_song_col_idx else 'N/A',
                record[original_song_col_idx] if len(record) > original_song_col_idx else 'N/A',
                'NO',
                'Input row malformed (column count mismatch with header). No validation performed.',
                ''
            ]
            
            # Update files
            current_fixed_data = update_tsv_entry_in_place(current_fixed_data, record, fixed_record_for_malformed, original_artist_col_idx, original_song_col_idx)
            current_summary_data = update_tsv_entry_in_place(current_summary_data, record, summary_entry, original_artist_col_idx, original_song_col_idx)
            write_tsv_data(fixed_tsv_file_path, current_fixed_data)
            write_tsv_data(summary_tsv_file_path, current_summary_data)
            continue
            
        original_record_copy = record[:] # Create a mutable copy of the original input row
        original_artist = original_record_copy[original_artist_col_idx] 
        original_song = original_record_copy[original_song_col_idx]
        original_comment_content = original_record_copy[original_comment_col_idx] # This is safe now due to len(record) check
        
        # Clean the original comment: replace tabs with spaces
        original_comment_content = original_comment_content.replace('\t', ' ')


        print(f"\n--- Processing Entry {i+1}/{len(input_records)}: '{original_artist}' - '{original_song}' ---")

        # --- Check Cache for Duplicate ---
        cache_key = (original_artist, original_song)
        
        # Initialize final_* variables with default (original) values for this loop iteration
        # These will be overwritten if a successful validation or manual correction occurs.
        final_fixed_artist = original_artist
        final_fixed_song = original_song
        final_summary_artist = original_artist
        final_summary_song = original_song
        final_summary_verified = 'NO' 
        final_summary_note = "Processing initiated."
        final_summary_url = ''

        if cache_key in processed_cache:
            print(f"DEBUG: Duplicate entry found in cache for '{original_artist}' - '{original_song}'. Using cached result.") # DEBUG
            validation_result = processed_cache[cache_key]
            
            # Populate final_* variables from cache's stored outcome
            final_fixed_artist = validation_result['CORRECTED_ARTIST']
            final_fixed_song = validation_result['CORRECTED_SONG']
            final_summary_artist = validation_result['CORRECTED_ARTIST']
            final_summary_song = validation_result['CORRECTED_SONG']
            final_summary_verified = validation_result['VERIFIED']
            final_summary_note = validation_result['NOTE']
            final_summary_url = validation_result['VERIFICATION_URL']
            
        else: # Not in cache, proceed with API calls and full validation
            # --- Step 1: Call Gemini for initial validation ---
            validation_request_text = f"""
{prompt_content}

ARTIST_TO_VALIDATE: {original_artist}
SONG_TO_VALIDATE: {original_song}
"""
            raw_validation_output = call_gemini_api(validation_request_text)
            if not raw_validation_output:
                print(f"API call failed for initial validation. Skipping API process for: {original_artist} - {original_song}")
                # final_fixed_* will remain original (initialized default)
                final_summary_note = "API call failed during primary validation. No verification."

            else: # Raw validation output received
                validation_result = parse_gemini_output(raw_validation_output)
                
                # Ensure all expected keys are present with defaults
                validation_result.setdefault('ORIGINAL_ARTIST', original_artist)
                validation_result.setdefault('CORRECTED_ARTIST', original_artist)
                validation_result.setdefault('ORIGINAL_SONG', original_song)
                validation_result.setdefault('CORRECTED_SONG', original_song)
                validation_result.setdefault('VERIFIED', 'NO')
                validation_result.setdefault('NOTE', 'Validation process issue or missing data.')
                validation_result.setdefault('VERIFICATION_URL', '')

                print(f"Initial AI Suggestion:\n{json.dumps(validation_result, indent=2)}")

                # These are the proposed corrected values from the AI's first pass
                proposed_corrected_artist = validation_result['CORRECTED_ARTIST']
                proposed_corrected_song = validation_result['CORRECTED_SONG']
                proposed_verified = validation_result['VERIFIED']
                proposed_note = validation_result['NOTE']
                proposed_verification_url = validation_result['VERIFICATION_URL']
                
                # Update final_* variables with AI's proposal initially (before interactive/self-verification)
                final_fixed_artist = proposed_corrected_artist
                final_fixed_song = proposed_corrected_song
                final_summary_artist = proposed_corrected_artist
                final_summary_song = proposed_corrected_song
                final_summary_verified = proposed_verified
                final_summary_note = proposed_note
                final_summary_url = proposed_verification_url

                if interactive_mode:
                    print("\n--- Human Review of Proposed Change ---")
                    print(f"Original Artist:           '{original_artist}'")
                    print(f"Original Song:             '{original_song}'")
                    print(f"Proposed Corrected Artist: '{proposed_corrected_artist}'")
                    print(f"Proposed Corrected Song:   '{proposed_corrected_song}'")
                    print(f"AI Verified:               {proposed_verified}")
                    print(f"AI Note:                   {proposed_note}")
                    print(f"Verification URL:          {proposed_verification_url if proposed_verification_url else 'N/A'}")

                    response = input("Is this proposed change acceptable? (yes/no): ").strip().lower()

                    if response == 'yes':
                        print("User accepted the proposed change.")
                        # final_fixed_artist/song/etc. already holds proposed values
                    else:
                        user_explanation = input("Why is this proposed change NOT acceptable? (e.g., 'Artist should be X', 'Song Y is correct for this artist', 'URL is broken/wrong'): ").strip()
                        print("\nUser rejected change. Attempting to update prompt.txt based on feedback...")

                        # --- Call Gemini to update prompt based on user feedback ---
                        prompt_correction_request_text = f"""
You are an AI prompt engineer specializing in Python scripts that call APIs.
I am providing you with the current version of a prompt designed for an AI music data validator.
This validator recently made an incorrect correction, and the user has provided feedback.

Your task is to analyze the user's feedback, the original prompt, and the problematic validation result, then propose an improved version of the prompt that prevents similar mistakes in the future.
The goal is to make the validator more accurate and reliable based on the user's specific complaint.

---
Current Prompt:
\"\"\"
{original_prompt_content_for_update}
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
VERIFIED: {validation_result.get('VERIFIED', 'NO')}
NOTE: {validation_result.get('NOTE', 'No note from previous validation.')}
VERIFICATION_URL: {validation_result.get('VERIFICATION_URL', 'N/A')}

---
User's Explanation for Rejection:
{user_explanation}

---
Based on this, provide ONLY the full, corrected version of the prompt. Do not include any other text or explanation.
"""
                        new_prompt_text = call_gemini_api(prompt_correction_request_text)
                        
                        if new_prompt_text:
                            if archive_file(PROMPT_FILE_NAME, original_prompt_content_for_update) and write_file_content(PROMPT_FILE_NAME, new_prompt_text):
                                prompt_content = new_prompt_text # Update prompt content for subsequent loops
                                original_prompt_content_for_update = new_prompt_text # Update the copy for future corrections
                                print("Prompt.txt successfully updated based on user feedback.")
                            else:
                                print("Failed to save new prompt. The prompt will not be updated for subsequent entries.")
                        else:
                            print("Gemini API failed to generate a new prompt. Prompt will not be updated.")
                        
                        # After rejection and potential prompt update, prompt user for manual correction for *this* entry
                        print("\n--- Manual Correction for This Entry ---")
                        manual_artist = input(f"What should the FINAL CORRECTED ARTIST be for '{original_artist}'? (Press Enter to keep original '{original_artist}'): ").strip()
                        manual_song = input(f"What should the FINAL CORRECTED SONG be for '{original_song}'? (Press Enter to keep original '{original_song}'): ").strip()
                        manual_verified_str = input(f"Should this manual entry be VERIFIED? (yes/no): ").strip().lower()
                        manual_note = input(f"Enter a NOTE for this manual correction (e.g., 'User corrected due to X'): ").strip()
                        manual_url = input(f"Enter VERIFICATION_URL for this manual correction (required if 'yes' to verified): ").strip()

                        # Set final_* variables based on user's manual input
                        final_fixed_artist = manual_artist if manual_artist else original_artist
                        final_fixed_song = manual_song if manual_song else original_song
                        
                        final_summary_artist = final_fixed_artist
                        final_summary_song = final_fixed_song
                        final_summary_verified = 'YES' if manual_verified_str == 'yes' else 'NO'
                        final_summary_note = manual_note
                        final_summary_url = manual_url

                        # Final confirmation for user's manual correction
                        print("\n--- Confirm Manual Correction ---")
                        print(f"Original Artist:         '{original_artist}'")
                        print(f"Original Song:           '{original_song}'")
                        print(f"Final Corrected Artist (for fixed TSV):  '{final_fixed_artist}'")
                        print(f"Final Corrected Song (for fixed TSV):    '{final_fixed_song}'")
                        print(f"Final Summary Verified:  {final_summary_verified}")
                        print(f"Final Summary Note:      {final_summary_note}")
                        print(f"Final Summary URL:       {final_summary_url if final_summary_url else 'N/A'}")
                        
                        confirm_manual_apply = input("Confirm this manual correction is correct and should be applied to the TSV? (yes/no): ").strip().lower()
                        
                        if confirm_manual_apply == 'yes':
                            # User's manual correction is confirmed and will be applied
                            pass # Values are already in final_fixed_* and final_summary_*
                        else:
                            # If user rejects their own manual correction, revert fixed file to original
                            print("Manual correction rejected by user. Reverting to original values for this entry in fixed TSV and summary.")
                            final_fixed_artist = original_artist
                            final_fixed_song = original_song
                            final_summary_artist = original_artist
                            final_summary_song = original_song
                            final_summary_verified = 'NO'
                            final_summary_note = "User rejected proposed AI change and subsequent manual correction. Reverted to original."
                            final_summary_url = ''

            else: # Non-interactive mode (default)
                print("\n--- AI Self-Verification ---")
                # --- Call AI Self-Verification ---
                self_verification_request_text = f"""
You are an AI validator for music data. Your task is to verify the accuracy of a previously generated correction for an artist and song.
You must rigorously check the provided VERIFICATION_URL to ensure it explicitly and unequivocally supports the corrected artist and song combination.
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
ORIGINAL_ARTIST: {validation_result.get('ORIGINAL_ARTIST', original_artist)}
CORRECTED_ARTIST: {validation_result.get('CORRECTED_ARTIST', original_artist)}
ORIGINAL_SONG: {validation_result.get('ORIGINAL_SONG', original_song)}
CORRECTED_SONG: {validation_result.get('CORRECTED_SONG', original_song)}
VERIFIED: {validation_result.get('VERIFIED', 'NO')}
NOTE: {validation_result.get('NOTE', 'No note from primary validation.')}
VERIFICATION_URL: {validation_result.get('VERIFICATION_URL', 'N/A')}

---
Based on the provided Proposed Correction, especially critically examining the VERIFICATION_URL and its content, determine if the proposed correction is valid and truly verified.
You MUST return your decision in the following key-value format. Do not add any other text.

VERIFIED: [YES or NO]
NOTE: [A brief note explaining your verification decision. If NO, state why the verification failed (e.g., URL invalid, URL content does not match claim, information is ambiguous, original artist/song was correct and should not have been changed).]
"""
                raw_self_verification_output = call_gemini_api(self_verification_request_text)
                
                if not raw_self_verification_output:
                    print("API call failed for AI self-verification. Defaulting to NO verification for this entry.")
                    # final_fixed_* vars remain at their initialized (original) values
                    final_summary_note = "AI self-verification API call failed. Reverted to original."
                else:
                    ai_verification_result = parse_gemini_output(raw_self_verification_output)
                    ai_self_verifies_change = ai_verification_result.get('VERIFIED', 'NO').upper() == 'YES'
                    
                    print(f"AI Self-Verification Result: {ai_verification_result.get('VERIFIED')}")
                    print(f"AI Self-Verification Note: {ai_verification_result.get('NOTE')}")

                    if ai_self_verifies_change:
                        print("AI self-verification successful. Applying primary validator's proposed change.")
                        # final_fixed_* and final_summary_* already hold proposed values
                    else:
                        print("AI self-verification failed. Reverting to original values as per self-verification.")
                        final_fixed_artist = original_artist # Revert to original
                        final_fixed_song = original_song     # Revert to original
                        final_summary_artist = original_artist
                        final_summary_song = original_song
                        final_summary_verified = 'NO'
                        final_summary_note = f"AI self-verification failed: {ai_verification_result.get('NOTE', 'Reason not specified.')}"
                        final_summary_url = ''
            
            # --- Store result in cache AFTER interactive/self-verification ---
            # This 'cached_result' will be the final decision (AI's proposed or reverted by AI/user)
            # We store the outcome related to the original (artist, song) pair.
            processed_cache[cache_key] = {
                'ORIGINAL_ARTIST': original_artist, 
                'CORRECTED_ARTIST': final_summary_artist, # Use final summary values for cache
                'ORIGINAL_SONG': original_song, 
                'CORRECTED_SONG': final_summary_song,
                'VERIFIED': final_summary_verified, 
                'NOTE': final_summary_note, 
                'VERIFICATION_URL': final_summary_url
            }

        # --- Update fixed_data.tsv (in-place modification) ---
        # Start with a copy of the original input record, but exclude the LAST column ('track')
        fixed_entry_values = original_record_copy[:-1] 
        
        # Replace the original artist and song in their respective columns
        fixed_entry_values[original_artist_col_idx] = final_fixed_artist
        fixed_entry_values[original_song_col_idx] = final_fixed_song
        
        # The comment column in the fixed TSV always stays as its original content
        # (It's already in fixed_entry_values from original_record_copy[:-1] if it exists)
        fixed_entry_values[original_comment_col_idx] = original_comment_content # Ensure cleaned comment is retained
        
        current_fixed_data = update_tsv_entry_in_place(current_fixed_data, record, fixed_entry_values, original_artist_col_idx, original_song_col_idx)
        # Write fixed data after each entry to save progress.
        write_tsv_data(fixed_tsv_file_path, current_fixed_data) 

        # --- Update summary.tsv (new file with all details) ---
        summary_entry_values = [
            original_artist,           # Original Artist (from input)
            final_summary_artist,      # Corrected Artist (final decision)
            original_song,             # Original Song (from input)
            final_summary_song,        # Corrected Song (final decision)
            final_summary_verified,    # Verified Status (YES/NO)
            final_summary_note,        # Note (AI's final verification note / user's note)
            final_summary_url          # Verification URL (final decision)
        ]
        # Use the original artist/song from the input record for matching in the summary file as well
        current_summary_data = update_tsv_entry_in_place(current_summary_data, record, summary_entry_values, original_artist_col_idx, original_song_col_idx) 
        write_tsv_data(summary_tsv_file_path, current_summary_data) # Write after each entry to save progress


    print("\n--- Script Finished ---")
    print(f"Processed all entries from '{input_tsv_path}'.")
    print(f"Corrected data (in original format) saved to '{fixed_tsv_file_path}'.")
    print(f"Validation summary saved to '{summary_tsv_file_path}'.")
    if not interactive_mode:
        print("Remember to review the '-fixed.tsv' and '-summary.tsv' files for accuracy.")

if __name__ == "__main__":
    main()
