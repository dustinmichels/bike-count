# Video samples

`scripts/make_samples.sh` cuts 30-second clips from the source videos for the train/test pipeline.

## Source videos

Two intersections, each filmed before and after (`video/`, gitignored):

| File | Duration | Codec | FPS |
| --- | --- | --- | --- |
| `glen-broadway/before_glen-broadway.mp4` | 30:51 | HEVC | 30 |
| `glen-broadway/after_glen-broadway.mp4` | 30:55 | h264 | 23.976 |
| `glen-oliver/before_glen-oliver.mp4` | 30:52 | h264 | 29.83 |
| `glen-oliver/after_glen-oliver.mp4` | 25:47 | h264 | 23.976 |

All 1920×1080.

## Usage

```sh
scripts/make_samples.sh            # default: 6 train + 3 test clips per video
scripts/make_samples.sh 10 4       # custom: n_train n_test per video
```

Output (gitignored):

```
vid_samples/
  train/<video>_<start>s.mp4
  test/<video>_<start>s.mp4
  manifest.csv              # split,file,source,start_s
```

The default run gives 24 train and 12 test clips (12 + 6 minutes of video) and takes about 4 minutes.

## How clips are picked

- Each video is split into `n_train + n_test` equal blocks. One clip comes from a random point inside each block, so clips never overlap and cover the whole recording, including changes in light and traffic over time.
- Test blocks are spread evenly among train blocks (by default every 3rd block), so the test set isn't just the end of each video.
- The random seed is fixed (`RANDOM=42`), and `manifest.csv` records the exact start times. Bash's random generator can change between bash versions, so use the manifest, not the seed, to reproduce clips.
- Clips are re-encoded to h264 with no audio (`libx264`, CRF 20, `yuv420p`). This makes the cuts land on the exact second and converts the HEVC source to the same format as the others.
- Each clip keeps its source frame rate. Add `-r 30` to the ffmpeg command to make them all the same, which matters if tracker settings depend on frame count.

## Why these quantities

The limit is labelling time: each clip needs hand-counted bikes, cars and pedestrians as ground truth, and 36 × 30 s is about 18 minutes of footage to count.

- **Pretrained RF-DETR + tracker + counting line:** "training" mostly means tuning settings (confidence threshold, line position, tracker). About 24 clips is enough for that, and 12 test clips give a usable error estimate across all four videos.
- **Fine-tuning RF-DETR:** this needs labelled boxes on individual frames, not clip counts. Pull frames from the train clips; around 300–1000 frames is typical, and RF-DETR is built to fine-tune on datasets this small. Fine-tuning is also how to add a `cyclist` class, which COCO lacks.
- **Rare classes:** bikes are probably rare. If a lot of train clips have no bikes, take more samples rather than longer ones.
- **Generalization experiment:** train on one intersection and test on the other, to see if the system works at a new location.
