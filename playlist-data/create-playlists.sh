#!/bin/bash

# This script parses a tab-separated (TSV) file to create smaller playlist files.
# It groups artists by the first letter of their name (A-Z).
# All artists whose names start with a number are placed in a single file.

# Usage: ./create_playlists.sh your_input_file.tsv

# Check if an input file was provided
if [ -z "$1" ]; then
  echo "Usage: $0 <input_file.tsv>"
  exit 1
fi

INPUT_FILE="$1"

# Use awk to process the file. This is more efficient as it reads the file only once.
# -F'\t'       : Sets the input field separator to a tab.
# BEGIN{OFS=FS}: Sets the output field separator to a tab.
# NR==1        : This block runs only for the first record (the header).
# NR > 1       : This block runs for all other records.
awk -F'\t' '
BEGIN { OFS=FS }
NR==1 {
    header = $0
    next
}
NR > 1 {
    # Get the first character of the artist name (column 2) and convert to uppercase
    first_char = toupper(substr($2, 1, 1));

    # Determine the output filename
    if (first_char ~ /[0-9]/) {
        filename = "playlist-NUM.tsv";
    } else if (first_char ~ /[A-Z]/) {
        filename = "playlist-" first_char ".tsv";
    } else {
        # Skip lines where the artist does not start with a letter or number
        next;
    }

    # If we have not seen this file before, add the header first
    if ( !(filename in seen) ) {
        print header > filename;
        seen[filename] = 1;
    }

    # Append the current line to the correct file
    print $0 >> filename;
}' "$INPUT_FILE"

echo "Processing complete. Playlist files have been created."
