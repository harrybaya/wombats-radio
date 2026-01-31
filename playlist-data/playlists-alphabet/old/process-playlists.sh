#!/bin/bash

# This script efficiently verifies and corrects a TSV playlist file.
# It uses portable shell commands to ensure compatibility with older bash versions.
# 1. Finds unique artist-song pairs to minimize API calls.
# 2. Ignores the last column of the input file.
# 3. Consolidates columns 4+ into a single 'comments' field.
# 4. Produces a clean, corrected TSV and a summary of changes.

# --- Prerequisite and File Checks ---
# (Same as before)
if ! command -v curl &> /dev/null || ! command -v jq &> /dev/null || ! command -v awk &> /dev/null; then
    echo "Error: curl, jq, and awk must be installed." >&2; exit 1;
fi
if [ -z "$1" ]; then
    echo "Usage: $0 <input_file.tsv>" >&2; exit 1;
fi
if [ ! -f "key.txt" ] || [ ! -f "prompt.txt" ] || [ ! -f "$1" ]; then
    echo "Error: Ensure key.txt, prompt.txt, and your input file exist." >&2; exit 1;
fi

INPUT_FILE="$1"

# --- Main Processing Logic ---

# Generate output and temporary filenames
BASENAME="${INPUT_FILE%.tsv}"
FINAL_TSV_OUTPUT="${BASENAME}-fixed.tsv"
SUMMARY_OUTPUT="${BASENAME}-summary.txt"
UNIQUE_PAIRS_TMP="unique_pairs.tmp"
CORRECTIONS_TMP="corrections.tmp"

echo "Processing '$INPUT_FILE'..."
echo "--------------------------------------------------"

# Read API key and prompt content
API_KEY=$(tr -d '[:space:]' < key.txt)
PROMPT_TEXT=$(cat "prompt.txt")

# --- Step 1: Find unique artist-song pairs using awk/sort/uniq ---
echo "Finding unique artist-song pairs..."
tail -n +2 "$INPUT_FILE" | awk -F'\t' '{print $2 "\t" $3}' | sort -u > "$UNIQUE_PAIRS_TMP"

# --- Step 2: Call API for each unique pair and store corrections ---
echo "Verifying unique pairs via API..."
# Clear previous run files
rm -f "$CORRECTIONS_TMP" "$SUMMARY_OUTPUT"
touch "$CORRECTIONS_TMP"

while IFS=$'\t' read -r original_artist original_song; do
    echo "Verifying: '$original_artist' - '$original_song'"

    user_query="Artist: \"$original_artist\", Song: \"$original_song\""

    json_payload=$(jq -n --arg prompt "$PROMPT_TEXT" --arg query "$user_query" \
        '{"contents": [{ "role": "user", "parts": [{"text": $prompt}] }, { "role": "user", "parts": [{"text": $query}] }]}')

    api_response=$(curl -s -X POST "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-pro-latest:generateContent?key=${API_KEY}" \
        -H "Content-Type: application/json" \
        -d "$json_payload")

    api_text_response=$(echo "$api_response" | jq -r '.candidates[0].content.parts[0].text')

    if [ -z "$api_text_response" ] || [ "$api_text_response" == "null" ]; then
        echo "  └── ERROR: No valid response from API. Using original values."
        corrected_artist="$original_artist"
        corrected_song="$original_song"
        note="API call failed; using original data."
    else
      corrected_artist=$(echo "$api_text_response" | grep "CORRECTED_ARTIST:" | sed -e 's/CORRECTED_ARTIST:[[:space:]]*//' -e 's/^[[:space:]]*//;s/[[:space:]]*$//')
      corrected_song=$(echo "$api_text_response" | grep "CORRECTED_SONG:" | sed -e 's/CORRECTED_SONG:[[:space:]]*//' -e 's/^[[:space:]]*//;s/[[:space:]]*$//')
      note=$(echo "$api_text_response" | grep "NOTE:" | sed -e 's/NOTE:[[:space:]]*//' -e 's/^[[:space:]]*//;s/[[:space:]]*$//')
    fi

    if [ -z "$corrected_artist" ]; then corrected_artist="$original_artist"; fi
    if [ -z "$corrected_song" ]; then corrected_song="$original_song"; fi

    if [ "$original_artist" != "$corrected_artist" ] || [ "$original_song" != "$corrected_song" ]; then
        printf -- "--- \n" >> "$SUMMARY_OUTPUT"
        printf "Original:  '%s' - '%s'\n" "$original_artist" "$original_song" >> "$SUMMARY_OUTPUT"
        printf "Corrected: '%s' - '%s'\n" "$corrected_artist" "$corrected_song" >> "$SUMMARY_OUTPUT"
        printf "Note:      %s\n\n" "$note" >> "$SUMMARY_OUTPUT"
    fi
    
    # Store the correction for lookup, using a pipe as a separator
    printf "%s|%s|%s|%s\n" "$original_artist" "$original_song" "$corrected_artist" "$corrected_song" >> "$CORRECTIONS_TMP"
    sleep 1
done < "$UNIQUE_PAIRS_TMP"

# --- Step 3: Rebuild the final TSV file with all corrections applied ---
echo "Rebuilding corrected TSV file..."
printf "date\tartist\tsong\tcomments\n" > "$FINAL_TSV_OUTPUT"

tail -n +2 "$INPUT_FILE" | while IFS= read -r line; do
    # Extract the key fields
    original_artist=$(echo -e "$line" | cut -f2)
    original_song=$(echo -e "$line" | cut -f3)

    # Find the correction line from our temporary corrections file
    lookup_key=$(printf "%s|%s" "$original_artist" "$original_song")
    correction_line=$(grep "^${lookup_key}|" "$CORRECTIONS_TMP")

    # Parse the final corrected values
    final_artist=$(echo "$correction_line" | cut -d'|' -f3)
    final_song=$(echo "$correction_line" | cut -d'|' -f4)

    # Extract date and consolidate comments, dropping the last column
    original_date=$(echo -e "$line" | cut -f1)
    num_fields=$(echo -e "$line" | awk -F'\t' '{print NF}')
    comments=$(echo -e "$line" | cut -f4-$((num_fields - 1)) | tr '\t' ' ')

    # Write the clean, corrected 4-column row
    printf "%s\t%s\t%s\t%s\n" "$original_date" "$final_artist" "$final_song" "$comments" >> "$FINAL_TSV_OUTPUT"
done

# --- Final Cleanup and Output ---
rm -f "$UNIQUE_PAIRS_TMP" "$CORRECTIONS_TMP"

echo "--------------------------------------------------"
echo "Processing complete."

if [ -f "$SUMMARY_OUTPUT" ]; then
    echo ""
    echo "Summary of corrections from '$SUMMARY_OUTPUT':"
    echo "=================================================="
    cat "$SUMMARY_OUTPUT"
else
    echo "No corrections were made for '$INPUT_FILE'."
fi
