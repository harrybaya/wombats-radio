import os
import argparse
import datetime
import shutil
import re

# --- Helper Functions (All defined within this single file, callable by main) ---

def clean_comment_field(comment_parts):
    """
    Combines parts of a comment field, replaces tabs with spaces,
    normalizes whitespace, and strips leading/trailing space.
    """
    if not comment_parts:
        return ""
    
    # Join parts, replace tabs with spaces, then normalize all whitespace (including multiple spaces)
    cleaned_comment = ' '.join(comment_parts).replace('\t', ' ')
    cleaned_comment = re.sub(r'\s+', ' ', cleaned_comment).strip()
    return cleaned_comment

def read_tsv_data(file_path):
    """Reads TSV data, returning headers and records."""
    records = []
    headers = []
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            lines = [line.strip() for line in f if line.strip()]
        
        if not lines:
            print(f"Error: Input TSV file '{file_path}' is empty.")
            return None, None
        
        headers = lines[0].split('\t')
        records = [line.split('\t') for line in lines[1:]]
        
        print(f"DEBUG: Read {len(headers)} headers and {len(records)} records from '{file_path}'.")
        return headers, records
    except FileNotFoundError:
        print(f"Error: Input TSV file '{file_path}' not found.")
        return None, None
    except Exception as e:
        print(f"Error reading input TSV file '{file_path}': {e}")
        return None, None

def write_tsv_data(file_path, headers, data):
    """Writes data (including headers) to a TSV file."""
    try:
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write('\t'.join(headers) + '\n')
            for row in data:
                f.write('\t'.join(row) + '\n')
        print(f"DEBUG: Wrote {len(data)} rows to '{file_path}'.")
        return True
    except Exception as e:
        print(f"Error writing to '{file_path}': {e}")
        return False

def archive_original_file(original_file_path):
    """Moves the original file to an 'old' subfolder with a timestamp."""
    archive_dir = os.path.join(os.path.dirname(original_file_path), "old")
    os.makedirs(archive_dir, exist_ok=True)
    
    basename = os.path.basename(original_file_path)
    filename_without_ext, ext = os.path.splitext(basename)
    timestamp = datetime.datetime.now().strftime('%Y%m%d%H%M%S')
    
    archive_file_name = f"{filename_without_ext}.{timestamp}{ext}"
    archive_file_path = os.path.join(archive_dir, archive_file_name)
    
    try:
        shutil.move(original_file_path, archive_file_path)
        print(f"Original file '{basename}' moved to '{archive_file_path}'")
        return True
    except Exception as e:
        print(f"Error archiving original file: {e}")
        return False

# --- Main Logic ---

def main():
    parser = argparse.ArgumentParser(description="Splits and cleans a master TSV playlist file into alphabetized per-letter files.")
    parser.add_argument("master_tsv_file", help="Path to the master TSV file (e.g., wombats-all.tsv).")
    parser.add_argument("--output_dir", default=".", help="Directory to save the split playlist files (default: current directory).")
    args = parser.parse_args()

    master_tsv_path = args.master_tsv_file
    output_dir = args.output_dir

    if not os.path.exists(master_tsv_path):
        print(f"Error: Master TSV file '{master_tsv_path}' not found.")
        return

    os.makedirs(output_dir, exist_ok=True)

    print(f"Reading master file: '{master_tsv_path}'")
    
    # Store data for each output file
    # Key: playlist filename (e.g., 'playlist-A.tsv'), Value: list of rows (list of lists)
    split_playlists_data = {
        f"playlist-{chr(ord('A') + i)}.tsv": [] for i in range(26)
    }
    split_playlists_data["playlist-NUM.tsv"] = []

    # Store headers for each output file
    output_headers = ['date', 'artist', 'song', 'comments']
    
    line_count = 0
    processed_records_count = 0
    try:
        # Using the defined read_tsv_data function
        original_headers, input_records = read_tsv_data(master_tsv_path)
        if original_headers is None or input_records is None:
            return

        # --- Column Indexing (0-based) ---
        date_col_idx = 0
        artist_col_idx = 1
        song_col_idx = 2
        
        # The 'comments' data starts from column index 3 (the 4th column)
        # And the very last column in the original input is 'track' (which we discard).
        # So, comments_start_idx will be 3.
        comments_start_idx = 3 

        # Verify minimum columns for processing from the original input file
        # We need at least Date (0), Artist (1), Song (2), Comments_Start (3), and Track (at least index 4).
        # So, total of 5 columns in original input.
        if len(original_headers) < 5: 
            print(f"Error: Input master TSV needs at least 5 columns (date, artist, song, comments, track). Found {len(original_headers)}.")
            print(f"Found headers: {original_headers}")
            return

        # Loop through records and process
        for i, record in enumerate(input_records):
            line_num = i + 2 # +2 for header and 0-based index
            
            # Basic validation for record length
            if len(record) < len(original_headers):
                print(f"WARNING: Skipping line {line_num} due to column count mismatch. Expected {len(original_headers)}, found {len(record)}: {record}")
                continue
            if len(record) <= song_col_idx: # Not enough columns for artist/song
                print(f"WARNING: Skipping line {line_num} due to missing artist/song columns: {record}")
                continue
            # Ensure the record also has enough columns to extract comments_start_idx and the final 'track' column
            if len(record) < (comments_start_idx + 2): # needs to have comments_start_idx, then at least one for track
                print(f"WARNING: Skipping line {line_num} as it's too short for full comment/track processing. Found {len(record)} columns, expected at least {comments_start_idx + 2} for full comment/track extraction: {record}")
                continue


            date_val = record[date_col_idx].strip()
            artist_val = record[artist_col_idx].strip()
            song_val = record[song_col_idx].strip()

            # --- Extract and clean comments ---
            # This slice captures all columns starting from comments_start_idx (index 3)
            # up to the second-to-last column (excluding the final 'track' column, which is record[-1])
            comments_parts_raw = record[comments_start_idx:-1] 
            cleaned_comment = clean_comment_field(comments_parts_raw)
            
            # Construct the output row for the split file
            output_row = [date_val, artist_val, song_val, cleaned_comment]

            # --- Determine target file based on artist name ---
            target_filename = "playlist-NUM.tsv" # Default for numbers or non-letters
            if artist_val: # Only categorize if artist name is not empty
                first_char = artist_val[0].upper()
                if 'A' <= first_char <= 'Z':
                    target_filename = f"playlist-{first_char}.tsv"
            
            # Add row to the appropriate list
            split_playlists_data[target_filename].append(output_row)
            processed_records_count += 1

        print(f"\nProcessed {processed_records_count} valid records from master file.")
        
        # --- Write out split playlist files ---
        total_files_written = 0
        for filename, rows in split_playlists_data.items():
            if rows: # Only write files that have content
                file_path = os.path.join(output_dir, filename)
                
                # Using the defined write_tsv_data function
                if write_tsv_data(file_path, output_headers, rows): 
                    print(f"Wrote {len(rows)} records to '{file_path}'.")
                    total_files_written += 1
                else:
                    print(f"Failed to write to '{file_path}'.")
            else:
                print(f"DEBUG: No records for '{filename}'. Skipping file creation.")

        print(f"\nSplitting and cleaning complete. {total_files_written} playlist files generated in '{output_dir}'.")

    except Exception as e:
        print(f"An unexpected error occurred during processing: {e}")

if __name__ == "__main__":
    main()
