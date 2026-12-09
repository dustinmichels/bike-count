---
title: Counting cyclists, pedestrians, and car traffic
subtitle: Analysis Methods for Images, Text, and Unstructured Data
author: Dustin Michels
topic: Research Proposal
date: Dec 9, 2026
header: Tufts University
template: technical
peanut-version: 0.1.5
---

# Introduction

City planners are interested in how many people are walk, bike, and drive their streets, and how redesigns impact those numbers. For example, Somerville, Massachusetts organizes an annual count of pedestrians and cyclists at various intersections each fall. This endeavor relies on volunteers completing a training then spending an hour counting at their assigned intersection. Due to the large amount of labor involved, the count only happens once a year. And despite the training and the best efforts of volunteers, it is hard to achieve accurate and consistent counts in a busy, fast-paced, urban environment.

![](images/Screenshot-2026-12-09-at-12-00-06-PM.png) ![](images/Screenshot-2026-12-09-at-12-00-13-PM.png) Figure: City of Somerville bike and pedestrian counting form (2026) {#fig:city-of-somerville-form columns=2 width=70%}

I want to design a tool that lets a city employee (or advocacy group) upload a video and get back automated counts of cyclist, pedestrian, and car traffic. A few requirements:

- The tool should count different streets separately
- The tool should only count moving traffic, not stationary cars, for example, people playing at a park in frame but off the street.

# Research proposal

I have four, thirty-minute videos from Tufts Urban and Environmental Policy professor Mark Chase.

All files are 1920×1080 MP4.

| File | Size | Duration | Codec | Frame rate |
| --- | --- | --- | --- | --- |
| `glen-broadway/before_glen-broadway.mp4` | 4.4 GB | 30:51 | HEVC (H.265) | 30 fps |
| `glen-broadway/after_glen-broadway.mp4` | 3.6 GB | 30:55 | H.264 | 23.976 fps |
| `glen-oliver/before_glen-oliver.mp4` | 3.8 GB | 30:52 | H.264 | ~29.83 fps (179/6) |
| `glen-oliver/after_glen-oliver.mp4` | 3.0 GB | 25:47 | H.264 | 23.976 fps |

Total: ~14.8 GB, ~1 h 58 min.
