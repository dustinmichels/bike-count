#!/usr/bin/env bash
# Regenerate research/references.bib from the Zotero collection "bike-computer-vision".
# Needs Zotero running with the local API enabled (Settings > Advanced > "Allow other applications…").
set -euo pipefail

COLLECTION=3RBSHH5Y
URL="http://localhost:23119/api/users/0/collections/$COLLECTION/items/top?format=bibtex&limit=100"
OUT="$(dirname "$0")/../research/references.bib"

tmp=$(mktemp)
start=0
while :; do
  page=$(curl -sf "$URL&start=$start")
  [ -z "$page" ] && break
  printf '%s\n' "$page" >>"$tmp"
  start=$((start + 100))
done
mv "$tmp" "$OUT"
echo "$(grep -c '^@' "$OUT") entries -> $OUT"
