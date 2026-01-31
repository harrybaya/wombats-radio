import os
import argparse
import time

# Import shared configuration and modules
import config
# Explicitly import functions needed from file_manager
from file_manager import (
    read_file_content, 
    write_file_content, 
    archive_file,
    get_current_data_from_tsv, # <-- Explicitly imported now
    write_tsv_data,            # <-- Explicitly imported now
    update_tsv_entry_in_place  # <-- Explicitly imported now
)
import api_client
import validator_logic 

def main():
    global GEMINI_API_KEY # Declare that we are modifying the global variable in config.py

    parser = argparse.ArgumentParser(description="AI-powered music data validator for TSV files.")
    parser.add_argument("input_tsv_file", help="Path to the input TSV file to analyze.")
    parser.add_argument("--interactive", action="store_true", help="Enable interactive mode for human review.")
    
    args = parser.parse_args()

    input_tsv_path = args.input_tsv_file
    interactive_mode = args.interactive

    # --- Load API Key (into config) ---
    api_key_content = read_file_content(config.API_KEY_FILE) # Use explicitly imported read_file_content
    if not api_key_content:
        # Error message already printed by read_file_content
        return
    config.GEMINI_API_KEY = api_key_content # Set the global API key in config
    print("DEBUG: API Key loaded successfully.")

    # --- Determine output file paths ---
    base, ext = os.path.splitext(input_tsv_path)
    fixed_tsv_file_path = f"{base}-fixed{ext}"
    summary_tsv_file_path = f"{base}-summary.tsv" # New summary file

    print(f"Running in {'interactive' if interactive_mode else 'non-interactive'} mode.")
    print(f"Fixed output will be saved to: '{fixed_tsv_file_path}' (replaces previous content).")
    print(f"Validation summary will be saved to: '{summary_tsv_file_path}'.")

    prompt_content = read_file_content(config.PROMPT_FILE_NAME) # Use explicitly imported read_file_content
    if not prompt_content:
        return
    print("DEBUG: Prompt content loaded successfully.")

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
        print(f"DEBUG: Read {len(input_headers)} headers and {len(input_records)} records from '{input_tsv_path}'.")
        
    except FileNotFoundError:
        print(f"Error: Input TSV file '{input_tsv_path}' not found. Please create it.")
        return
    except Exception as e:
        print(f"Error reading input TSV file '{input_tsv_path}': {e}")
        return

    # --- Determine column indices and final fixed file headers ---
    original_artist_col_idx = 1 # 0-based index for Artist column
    original_song_col_idx = 2   # 0-based index for Song column
    
    # Verify minimum headers for Date, Artist, Song, Comments, Track (5 columns)
    if len(input_headers) < 5: 
        print(f"Error: Input TSV headers are too short. Expected at least 5 columns (e.g., Date, Artist, Song, Comment, Track). Found {len(input_headers)}.")
        return

    # The 'fixed' file should contain all original columns EXCEPT the last one ('track').
    final_fixed_file_headers = input_headers[:-1] 
    print(f"DEBUG: Final fixed file headers: {final_fixed_file_headers}")
    
    # This is the index of the original comment column (assumed to be before 'track').
    original_comment_col_idx = len(input_headers) - 2 


    # --- Initialize output data structures ---
    # overwrite_mode=True ensures fixed and summary files start fresh on each run as requested.
    current_fixed_data = get_current_data_from_tsv(fixed_tsv_file_path, final_fixed_file_headers, overwrite_mode=True) 
    print(f"DEBUG: Initial current_fixed_data has {len(current_fixed_data)} rows (including header).")
    
    summary_headers = ["Original_Artist", "Corrected_Artist", "Original_Song", "Corrected_Song", "Verified", "Note", "Verification_URL"]
    current_summary_data = get_current_data_from_tsv(summary_tsv_file_path, summary_headers, overwrite_mode=True)
    print(f"DEBUG: Initial current_summary_data has {len(current_summary_data)} rows (including header).")


    original_prompt_content_for_update = prompt_content # Keep a copy for prompt update calls

    # --- Caching for duplicate entries ---
    processed_cache = {} # Key: (original_artist, original_song), Value: full validation_result dict

    for i, record in enumerate(input_records):
        # --- Handle malformed input rows ---
        if len(record) < len(input_headers): 
            print(f"WARNING: Skipping row {i+2} in input TSV: Row has {len(record)} columns, expected {len(input_headers)}. Data mismatch with headers.")
            
            # Prepare fixed record for malformed input: take all columns up to the one before the 'track' column
            fixed_record_for_malformed = record[:]
            if len(fixed_record_for_malformed) > len(final_fixed_file_headers):
                fixed_record_for_malformed = fixed_record_for_malformed[:len(final_fixed_file_headers)]
            else: # Pad if it's too short
                 while len(fixed_record_for_malformed) < len(final_fixed_file_headers):
                    fixed_record_for_malformed.append('')
            
            # Prepare summary record for malformed input
            summary_entry = [
                record[original_artist_col_idx] if len(record) > original_artist_col_idx else 'N/A',
                record[original_artist_col_idx] if len(record) > original_artist_col_idx else 'N/A',
                record[original_song_col_idx] if len(record) > original_song_col_idx else 'N/A',
                record[original_song_col_idx] if len(record) > original_song_col_idx else 'N/A',
                'NO',
                'Input row malformed (column count mismatch with header). No validation performed.',
                ''
            ]
            
            # Update files and continue to next record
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

        # --- Initialize final_* variables with default (original) values ---
        # These will be overwritten if a successful validation or manual correction occurs.
        final_fixed_artist = original_artist
        final_fixed_song = original_song
        final_summary_artist = original_artist
        final_summary_song = original_song
        final_summary_verified = 'NO' 
        final_summary_note = "Processing initiated."
        final_summary_url = ''

        # --- Caching Check ---
        cache_key = (original_artist, original_song)
        if cache_key in processed_cache:
            print(f"DEBUG: Duplicate entry found in cache for '{original_artist}' - '{original_song}'. Using cached result.")
            cached_result = processed_cache[cache_key]
            
            # Populate final_* variables from cache's stored outcome
            final_fixed_artist = cached_result['CORRECTED_ARTIST']
            final_fixed_song = cached_result['CORRECTED_SONG']
            final_summary_artist = cached_result['CORRECTED_ARTIST']
            final_summary_song = cached_result['CORRECTED_SONG']
            final_summary_verified = cached_result['VERIFIED']
            final_summary_note = cached_result['NOTE']
            final_summary_url = cached_result['VERIFICATION_URL']
            
        else: # Not in cache, proceed with API calls and full validation
            # --- Call primary Gemini validator ---
            initial_validation_result = validator_logic.run_single_validation(
                prompt_content, original_artist, original_song
            )
            
            # If initial API call failed within run_single_validation (returns None or default unverified)
            if not initial_validation_result or (initial_validation_result.get('VERIFIED') == 'NO' and 'API call failed' in initial_validation_result.get('NOTE', '')):
                print(f"API call failed for initial validation. Skipping full process for: {original_artist} - {original_song}")
                # final_fixed_* will remain original (initialized default)
                final_summary_note = "API call failed during primary validation. No verification."
            else: # Initial API call succeeded, process its result
                # Update final_* with AI's initial proposal
                final_fixed_artist = initial_validation_result['CORRECTED_ARTIST']
                final_fixed_song = initial_validation_result['CORRECTED_SONG']
                final_summary_artist = initial_validation_result['CORRECTED_ARTIST']
                final_summary_song = initial_validation_result['CORRECTED_SONG']
                final_summary_verified = initial_validation_result['VERIFIED']
                final_summary_note = initial_validation_result['NOTE']
                final_summary_url = initial_validation_result['VERIFICATION_URL']

                if interactive_mode:
                    print("\n--- Human Review of Proposed Change ---")
                    print(f"Original Artist:           '{original_artist}'")
                    print(f"Original Song:             '{original_song}'")
                    print(f"Proposed Corrected Artist: '{final_fixed_artist}'") # Use final_fixed for display
                    print(f"Proposed Corrected Song:   '{final_fixed_song}'")   # Use final_fixed for display
                    print(f"AI Verified:               {final_summary_verified}")
                    print(f"AI Note:                   {final_summary_note}")
                    print(f"Verification URL:          {final_summary_url if final_summary_url else 'N/A'}")

                    response = input("Is this proposed change acceptable? (yes/no): ").strip().lower()

                    if response == 'yes':
                        print("User accepted the proposed change.")
                        # final_* variables already hold the AI's proposed values
                    else:
                        user_explanation = input("Why is this proposed change NOT acceptable? (e.g., 'Artist should be X', 'Song Y is correct for this artist', 'URL is broken/wrong'): ").strip()
                        print("\nUser rejected change. Attempting to update prompt.txt based on feedback...")

                        # --- Call Gemini to update prompt based on user feedback ---
                        updated_prompt_text = validator_logic.update_prompt_with_feedback(
                            original_prompt_content_for_update,
                            original_artist, original_song,
                            initial_validation_result, # Pass original AI result for context
                            user_explanation
                        )
                        
                        if updated_prompt_text:
                            prompt_content = updated_prompt_text # Update current prompt for subsequent records
                            original_prompt_content_for_update = updated_prompt_text # For future prompt corrections
                        else:
                            print("Warning: Failed to get new prompt from Gemini. Current prompt remains unchanged.")
                        
                        # --- Manual Correction for This Entry (after rejection) ---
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
                        
                        if confirm_manual_apply != 'yes':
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
                    ai_verification_result = validator_logic.run_ai_self_verification(
                        prompt_content, original_artist, original_song, initial_validation_result
                    )
                    
                    if not ai_verification_result or ai_verification_result.get('VERIFIED') != 'YES':
                        print("AI self-verification failed. Reverting to original values as per self-verification.")
                        final_fixed_artist = original_artist # Revert to original
                        final_fixed_song = original_song     # Revert to original
                        final_summary_artist = original_artist
                        final_summary_song = original_song
                        final_summary_verified = 'NO'
                        final_summary_note = f"AI self-verification failed: {ai_verification_result.get('NOTE', 'Reason not specified.')}"
                        final_summary_url = ''
                        # Otherwise, final_* variables remain the proposed values from initial_validation_result
            
            # --- Store result in cache ---
            # This 'cached_result' will be the final decision (AI's proposed or reverted by AI/user)
            # We store the outcome related to the original (artist, song) pair.
            processed_cache[cache_key] = {
                'ORIGINAL_ARTIST': original_artist, 
                'CORRECTED_ARTIST': final_summary_artist, 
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
        # (It's already in fixed_entry_values from original_record_copy[:-1])
        fixed_entry_values[original_comment_col_idx] = original_comment_content # Re-insert original cleaned comment
        
        current_fixed_data = update_tsv_entry_in_place(current_fixed_data, record, fixed_entry_values, original_artist_col_idx, original_song_col_idx)
        file_manager.write_tsv_data(fixed_tsv_file_path, current_fixed_data) 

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
        current_summary_data = file_manager.update_tsv_entry_in_place(current_summary_data, record, summary_entry_values, original_artist_col_idx, original_song_col_idx) 
        file_manager.write_tsv_data(summary_tsv_file_path, current_summary_data)


    print("\n--- Script Finished ---")
    print(f"Processed all entries from '{input_tsv_path}'.")
    print(f"Corrected data (in original format) saved to '{fixed_tsv_file_path}'.")
    print(f"Validation summary saved to '{summary_tsv_file_path}'.")
    if not interactive_mode:
        print("Remember to review the '-fixed.tsv' and '-summary.tsv' files for accuracy.")

if __name__ == "__main__":
    main()
