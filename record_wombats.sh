#!/bin/bash
#
# Record Harry's "Wombats & Music" show from WEHC FM 90.7
# Uses ffmpeg to capture the live stream for 62 minutes (1 hour + overlap)
#
# Stream URL: http://wehc.streamguys1.com/live
# Schedule: Mondays 7PM EST
#

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_FILE="$SCRIPT_DIR/record_wombats.log"
FFMPEG="/home/harry/bin/ffmpeg"

# Output directory for recordings
OUTPUT_DIR="/home/harry/www/wombats/archives"
mkdir -p "$OUTPUT_DIR"

# Stream URL
STREAM_URL="http://wehc.streamguys1.com/live"

# Recording duration in seconds (62 minutes = 1 hour + 2 min overlap)
DURATION=3720

# Generate filename with date
DATE_STR=$(date '+%Y-%m-%d')
SHOW_NUM=$(date '+%V')  # Week number for rough show numbering
FILENAME="Wombats-${DATE_STR}.mp3"
OUTPUT_FILE="$OUTPUT_DIR/$FILENAME"

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" | tee -a "$LOG_FILE"
}

log "=== Starting Wombats & Music Recording ==="
log "Date: $DATE_STR"
log "Stream: $STREAM_URL"
log "Output: $OUTPUT_FILE"
log "Duration: $DURATION seconds (62 minutes)"

# Check if ffmpeg exists
if [ ! -x "$FFMPEG" ]; then
    log "ERROR: ffmpeg not found at $FFMPEG"
    exit 1
fi

# Test stream connectivity first
log "Testing stream connectivity..."
if ! curl -s -I "$STREAM_URL" --max-time 10 | grep -q "200 OK"; then
    log "WARNING: Stream may not be available, attempting recording anyway..."
fi

# Record the stream
log "Starting recording..."
"$FFMPEG" -y -i "$STREAM_URL" \
    -t $DURATION \
    -acodec copy \
    -metadata title="Wombats & Music - $DATE_STR" \
    -metadata artist="Harry Baya" \
    -metadata album="Wombats & Music Radio Show" \
    -metadata genre="Radio Show" \
    -metadata date="$DATE_STR" \
    "$OUTPUT_FILE" \
    >> "$LOG_FILE" 2>&1

EXIT_CODE=$?

if [ $EXIT_CODE -eq 0 ] && [ -f "$OUTPUT_FILE" ]; then
    FILE_SIZE=$(stat -c%s "$OUTPUT_FILE" 2>/dev/null || stat -f%z "$OUTPUT_FILE" 2>/dev/null)
    FILE_SIZE_MB=$((FILE_SIZE / 1048576))
    log "Recording complete: $FILENAME ($FILE_SIZE_MB MB)"
    log "=== Recording Finished Successfully ==="
else
    log "ERROR: Recording failed with exit code $EXIT_CODE"
    log "=== Recording Failed ==="
fi

exit $EXIT_CODE
