#!/usr/bin/env bash
# Cut 30s clips from every video under video/ into vid_samples/{train,test}.
# Each video is split into N equal slots; one clip is taken at a random offset
# inside each slot (spread over the whole video, never overlapping). Test slots
# are interleaved evenly among train slots.
# Count lines drawn in the hand-count app (data/gates/<video name>.json) are copied
# next to each clip as <clip>.json; same camera, same pixels, so they apply as-is.
# Existing clips are not re-encoded, so re-running just refreshes the gates.
# Usage: scripts/make_samples.sh [n_train_per_video] [n_test_per_video]
set -euo pipefail
cd "$(dirname "$0")/.." # paths below are relative to the repo root

N_TRAIN=${1:-4}
N_TEST=${2:-2}
CLIP=30
OUT=vid_samples
RANDOM=42 # fixed seed; actual start times are recorded in the manifest

N=$((N_TRAIN + N_TEST))
mkdir -p "$OUT/train" "$OUT/test"
echo "split,file,source,start_s" >"$OUT/manifest.csv"

while read -r src; do
  dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$src")
  slot=$((${dur%.*} / N))
  if ((slot <= CLIP)); then
    echo "skip $src: too short for $N clips" >&2
    continue
  fi
  name=$(basename "$src" .mp4)
  gates=data/gates/$name.json
  [[ -f $gates ]] || echo "no count lines for $src: draw them in hand-count (#gates)" >&2
  for ((i = 0; i < N; i++)); do
    start=$((i * slot + RANDOM % (slot - CLIP)))
    split=train
    (((i + 1) * N_TEST / N > i * N_TEST / N)) && split=test
    file="$OUT/$split/${name}_$(printf %04d "$start")s.mp4"
    echo "$file"
    # re-encode: frame-accurate cuts, and normalizes the HEVC source to h264
    # (via .tmp so an interrupted run never leaves a truncated clip that gets skipped later)
    [[ -f $file ]] || {
      ffmpeg -nostdin -v error -y -ss "$start" -i "$src" -t "$CLIP" \
        -an -c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p -f mp4 "$file.tmp"
      mv "$file.tmp" "$file"
    }
    if [[ -f $gates ]]; then cp "$gates" "${file%.mp4}.json"; else rm -f "${file%.mp4}.json"; fi
    echo "$split,$file,$src,$start" >>"$OUT/manifest.csv"
  done
done < <(find video -name '*.mp4' | sort)
