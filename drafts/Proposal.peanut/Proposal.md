---
title: Counting cyclist, pedestrian, and car traffic with computer vision
subtitle: "For: Analysis Methods for Images, Text, and Unstructured Data"
author: Dustin Michels
topic: Research Proposal
date: Dec 9, 2026
header: Tufts University
template: technical
zotero: My Library / bike-computer-vision
peanut-version: dev
---

# Introduction

City planners are interested in how many people are walk, bike, and drive their streets, and how street redesigns impact those numbers. For example, Somerville, Massachusetts organizes an annual count of pedestrians and cyclists at various intersections each fall. This endeavor relies on volunteers completing a training then spending an hour counting at their assigned intersection. Due to the large amount of labor involved, the count only happens once a year. And despite the training and the best efforts of volunteers, it is hard to achieve accurate and consistent counts in a busy, fast-paced, urban environment.

![](images/somerville_form1.png)
![](images/somerville_form2.png)
Figure: Somerville bike counts {#fig:somerville-bike-counts columns=2 width=70%}

I want to design a tool that lets a city employee (or advocacy group) upload a video and get back automated counts of cyclist, pedestrian, and car traffic. A few requirements:

- The tool should count different streets separately
- The tool should only count moving traffic, not stationary cars, for example, people playing at a park in frame but off the street.

Additionally, there is a chance this could grow into a commercial product, so I will refrain from using YOLO in favor of libraries that allow closed-source commercial use, like [RF-DETR](https://github.com/roboflow/rf-detr) from Roboflow.

# Research proposal

I have four, thirty-minute videos from Tufts Urban and Environmental Policy professor Mark Chase. They represent before and after videos at particular intersections in Somerville. All files are 1920×1080 MP4.

| File                                     | Size   | Duration | Codec        | Frame rate         |
| :--------------------------------------- | ------ | -------- | ------------ | ------------------ |
| `glen-broadway/before_glen-broadway.mp4` | 4.4 GB | 30:51    | HEVC (H.265) | 30 fps             |
| `glen-broadway/after_glen-broadway.mp4`  | 3.6 GB | 30:55    | H.264        | 23.976 fps         |
| `glen-oliver/before_glen-oliver.mp4`     | 3.8 GB | 30:52    | H.264        | ~29.83 fps (179/6) |
| `glen-oliver/after_glen-oliver.mp4`      | 3.0 GB | 25:47    | H.264        | 23.976 fps         |

Total: ~14.8 GB, ~1 h 58 min.

## Train and test data

### Video samples

Using Claude Opus 5.5, I wrote a shell script that chops these videos up into train and test samples.[^1] It divides each video into nine equal slots and takes one 30-second clip at a random offset inside each slot, so clips span the whole recording and never overlap. Every third slot is held out for testing, giving 24 train and 12 test clips in total (about 18 minutes). A fixed random seed makes the sampling reproducible, and each clip's start time is logged in a manifest.

### Manual counting

I think the next step is manual counts. I decided that to measure _moving_ traffic on particular streets, it is necessary to add count lines / gate lines to the video.

With Claude Opus 5.5, I created a web tool (bun/vue/typescript) that lets a user draw count lines associated with each street. Then, the user (me) can use the web tool to work through all the train and test samples and manually count cyclists, cars, and vehicles as they cross those lines. The counts are saved to a sqlite database, and the gate lines are saved to json files.

![My custom UI for counting cyclists, pedestrians, and cars as they cross gate lines](images/Screenshot-2026-12-09-at-1-04-56-PM.png){#fig:custom-ui-for-counting width=70%}

## Next: Training the computer vision system

Once those counts are in place, I can get to work on building the computer vision system and do experiments on what system will best match my manual counts.

I will use RF-DETR is the base detection model architecture. Its default weights come from training it on COCO, so out of the box it detects COCO's 80 everyday object classes. The ones relevant here are person, bicycle, car, motorcycle, bus and truck. There is no cyclist class, so I will either need to fine-tune this class or detect a person+bicycle bounding box moving together. Additionally, we must ensure cyclists don’t get double-counted as pedestrians.

To track objects between frames I will use Roboflow's trackers package in conjunction with RF-DETR. I imagine part of the experimentation will be finding the right sensitivity to track objects in a resilient yet sensitive way: resilient enough to avoid double-counting them if they vanish behind another object for a few frames, but sensitive enough to tell two different people appearing near each other apart.

# Questions and concerns

## Which classes to detect?

One question is about which classes to use. I was thinking: Cyclist, Pedestrian, Car.

The Coco dataset also has “motorcycle,” which may be good to include. They also have “truck” and “bus.” I’m not sure if those are worth including or not. “Truck” seems poorly defined. From what I can glean, pickup trucks, SUVs and vans sometimes register as “truck” and sometimes as “cars” while box trucks, semis and delivery trucks usually count as “trucks” (but could sometimes be a bus.) I think I will lump all of them together as “cars.”

Additionally, micro mobility vehicles like e-bikes, e-scooters, and electric skateboards are increasingly popular and are not in the training data. I’m not sure if these should be in a separate class.

## How to use train vs. test?

I am imagining I will generate code then see how well the model matches my hand counts. When should I use train samples and when should I use test?

## Links

- My GitHub repo: https://github.com/dustinmichels/bike-count
- Source video: https://drive.google.com/drive/folders/1YW-8rCr3flbPVk7ckhywmAxfii2zlpri

[^1]: https://github.com/dustinmichels/bike-count/blob/main/scripts/make_samples.sh
