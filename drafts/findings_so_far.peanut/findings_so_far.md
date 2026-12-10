---
title: Findings so far
subtitle: Counting cyclist, pedestrian, and car traffic with computer vision
author: Dustin Michels
topic: Progress Report
date: today
header: Tufts University
template: technical
peanut-version: dev
---

# Update

Before counting vehicles in my training and test data, I needed to decide what to count and how to count, so I spent some time exploring the videos and my computer vision tools.

I wanted to associate traffic with specific streets (in my manual and automatic counts) and I thought "gate lines” would make this easier since they would make it clear that a vehicle is traveling (not stationary) and in what direction.

I initially created a web app for drawing gate lines and only counted objects when they crossed one line or the other. This made it cognitively easier to count, since there was a clear moment to watch for. The problem was that because of the camera perspective it was hard to draw lines that formed proper gates.

For example, lines like this seem sensible except cars that no matter what I tried, cars would end up crossing the the vertical line as well as the horizontal line as they entered the bottom right corner and fully obscured that street.

![](images/Screenshot-2026-12-09-at-11-09-29-PM.png)
![](images/Screenshot-2026-12-09-at-11-09-38-PM.png)
Figure: Attempt at gate lines {#fig:attempt-at-gate-lines columns=2 width=95%}

I tried drawing polygons over streets instead of lines and had similar issues, and felt this would be too complicated for a user.

Next, I coded a basic script (using scripts) that takes a video in, detects objects with RF-DETR, and tracks them with `trackers.ByteTrackTracker`, and draws the motion lines.

![](images/Screenshot-2026-12-09-at-11-28-07-PM.png)
![](images/Screenshot-2026-12-09-at-11-29-34-PM.png)
Figure: Direction of travel {#fig:direction-of-travel columns=2 width=94%}

This made it clear to me that direction of travel lines are a pretty good indicator of which road the vehicle is on. So, I thought: using the web app could prompt the user to draw lines indicating what _direction_ the streets go. Then the AI could count a vehicle/person as traveling on that road if their travel line roughly matches that direction for a few frames.

The tricky thing here is when a car turns from one street onto another, their travel line transitions from one direction to another. But I think that’s okay? And we just count it twice, separately, for each street. I think it makes more sense to count traffic on specific streets than “how many cars are in the frame."

The other tricky thing is that pedestrians sometimes move in a more meandering way and don’t have such clear travel lines as cars/bikes.

## Updated web app

![When camera shakes, everything gets messed up](images/Screenshot-2026-12-09-at-10-17-01-PM.png){#fig:when-camera-shakes-everything width=70%}

# Data

# Methods

# Results

# Next steps
