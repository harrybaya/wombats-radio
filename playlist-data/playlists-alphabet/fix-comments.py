import os
import argparse
import datetime
import shutil
import re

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

def main():
    parser = argparse.ArgumentParser(description="Clean and reformat comments in a TSV file.")
    parser.add_argument("input_tsv_file", help="Path to the input TSV file.")
    args = parser.parse_args()

    input_tsv_path = args.input_tsv_file
    output_tsv_path = input_tsv_path # Output file will have the same name as input

    print(f"Processing '{input_tsv_path}' to clean comments.")

    original_headers, original_records = read_tsv_data(input_tsv_path)
    if original_headers is None or original_records is None:
        return

    # Define the output headers for the fixed file
    output_headers = ['date', 'artist', 'song', 'comments']

    # --- Column Indexing (0-based) ---
    date_col_idx = 0
    artist_col_idx = 1
    song_col_idx = 2
    # The 'comments' data starts from column index 3 (the 4th column)
    comments_start_idx = 3

    # Verify minimum columns for processing
    if len(original_headers) < 3: # Need at least date, artist, song
        print(f"Error: Input TSV must have at least 3 columns (date, artist, song). Found {len(original_headers)}.")
        return
    
    # If there are fewer than 4 headers, there's no dedicated 'comments' column to consolidate,
    # so we'll just take first 3 and the comment will be empty.
    # If the input has more than 3 columns, comments_start_idx should be 3.
    # The script will gather everything from comments_start_idx onwards for the comment string.

    cleaned_records = []
    for i, record in enumerate(original_records):
        # Ensure record has at least the basic columns (date, artist, song)
        if len(record) <= song_col_idx:
            print(f"WARNING: Skipping row {i+2} due to insufficient columns for date/artist/song: {record}")
            # If the row is too short, we still want to output something
            cleaned_row = record[:len(output_headers)] # Take what's available up to output headers count
            while len(cleaned_row) < len(output_headers):
                cleaned_row.append('') # Pad with empty strings
            cleaned_records.append(cleaned_row)
            continue

        date_val = record[date_col_idx]
        artist_val = record[artist_col_idx]
        song_val = record[song_col_idx]

        # Consolidate all fields from comments_start_idx onwards into one string
        # If the record is shorter than comments_start_idx, comments_parts will be empty.
        comments_parts = record[comments_start_idx:]
        
        # Join parts, replace all whitespace sequences (tabs, multiple spaces) with a single space, and strip.
        cleaned_comment = ' '.join(comments_parts).replace('\t', ' ').strip()
        # More robust cleaning of multiple spaces (already included above with ' '.join(...).split())
        cleaned_comment = ' '.join(cleaned_comment.split()) 

        cleaned_row = [date_val, artist_val, song_val, cleaned_comment]
        cleaned_records.append(cleaned_row)

    # --- Archive original file and write new fixed file ---
    if archive_original_file(input_tsv_path):
        if write_tsv_data(output_tsv_path, output_headers, cleaned_records):
            print(f"Successfully cleaned comments and saved to '{output_tsv_path}'.")
        else:
            print(f"Failed to write cleaned data to '{output_tsv_path}'.")
    else:
        print(f"Failed to archive original file. Cleaned data not written to '{output_tsv_path}'.")

if __name__ == "__main__":
    main()
