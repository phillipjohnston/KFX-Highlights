#!/bin/bash
# Triggered by launchd (StartOnMount) whenever any volume mounts.
# If the Kindle is present: copy My Clippings.txt to the Desktop (only when it
# changed), import annotation metadata from the Kindle, then process against
# Calibre matches.

KINDLE="/Volumes/Kindle"
PROJECT="$HOME/Library/Mobile Documents/com~apple~CloudDocs/PARA/Meta/KFX-Highlights"
CACHE="$HOME/Library/Caches/kindle-autosync"
LOCK="$CACHE/lock"

[ -d "$KINDLE/documents" ] || exit 0

mkdir -p "$CACHE"
mkdir "$LOCK" 2>/dev/null || exit 0          # another run in progress
trap 'rmdir "$LOCK"' EXIT

notify() { osascript -e "display notification \"$1\" with title \"Kindle Highlights\"" >/dev/null 2>&1; }

echo "=== $(date '+%F %T') Kindle mounted ==="

# 1. Clippings -> Desktop (dated name; never overwrite an existing file)
CLIP="$KINDLE/documents/My Clippings.txt"
if [ -f "$CLIP" ] && ! cmp -s "$CLIP" "$CACHE/last-clippings.txt"; then
    dest="$HOME/Desktop/My Clippings $(date +%F).txt"
    n=2
    while [ -e "$dest" ]; do dest="$HOME/Desktop/My Clippings $(date +%F) ($n).txt"; n=$((n+1)); done
    cp "$CLIP" "$dest" && cp "$CLIP" "$CACHE/last-clippings.txt"
    echo "Copied clippings -> $dest"
else
    echo "Clippings unchanged; skipped copy"
fi

# 2 + 3. Import metadata, then process Calibre matches
cd "$PROJECT" || { notify "Project folder not found"; exit 1; }
source .venv/bin/activate

python extract_highlights.py --kindle --import-metadata || { notify "Import from Kindle failed - see log"; exit 1; }
python extract_highlights.py --calibre-library          || { notify "Calibre processing failed - see log"; exit 1; }

echo "=== $(date '+%F %T') done ==="
notify "Clippings copied, highlights imported and processed."
