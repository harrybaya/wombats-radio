import os
import datetime
import shutil

# Import configuration
import config

def read_file_content(file_name):
    """Reads the content of a specified file."""
    try:
        with open(file_name, 'r', encoding='utf-8') as f:
            content = f.read().strip()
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

def get_data_from_tsv(file_path, expected_headers=None, overwrite_mode=False):
    """
    Reads TSV data. If overwrite_mode is True, it ensures the file starts with expected_headers,
    effectively preparing for a fresh write (e.g., for the fixed output file).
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
        if (len(target_data[i]) > original_artist_col_idx and target_data[i][original_artist_col_idx] == original_input_record_for_matching[original_artist_col_idx]) and \
           (len(target_data[i]) > original_song_col_idx and target_data[i][original_song_col_idx] == original_input_record_for_matching[original_song_col_idx]):
            target_data[i] = new_row_values
            found = True
            print(f"DEBUG: Updated existing row in target_data at index {i}.")
            break
    
    if not found:
        target_data.append(new_row_values)
        print(f"DEBUG: Appended new row to target_data.")
    
    return target_data
