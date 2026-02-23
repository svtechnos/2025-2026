PLEASE OPEN THIS DOCUMENT IN OBSIDIAN, NOT CURSOR.

> **Images are in the `assets/` folder next to this file.** Download the entire `Software/SVTVision/` folder to view images locally.

## Initial Setup
![Initial Setup](assets/Screenshot%202026-02-22%20at%202.53.13%20PM.png)
This is the initial setup for a field. Imagine our robot to be on the blue alliance.

## Plan 1
![Plan 1](assets/Screenshot%202026-02-22%20at%201.34.12%20PM%203.png)

Our robot should plan to be in the middle or left starting position. We will target the balls directly behind us near the driver station. The autonomous routine will start with the robot and camera facing the ball cluster near the driver station. The routine should consist of the robot using an instance segmentation model and possibly an HSV model to detect and identify the cluster of balls. This will be set as the target. This target is then sent to the path planner and the robot moves there the robot is intaking, it will shoot those balls into the funnel-like Hub structure, scoring the balls.


## Plan 2 (Only implemented if robot can fit under the bar)
![Plan 2](assets/Screenshot%202026-02-22%20at%203.13.00%20PM.png)

Our robot should plan to be in the left or right starting position. We will target the balls in the center. The autonomous routine will start with the path planner driving us forward a predetermined number of ft. (~6ft) in order to make the fuel bluster visible to the detection camera. The camera will use an instance segmentation model and possibly an HSV model to detect and identify a cluster of balls and pick them up. Then, using April-tag based navigation, the path planner will drive the robot back to an optimal scoring position and score the balls into the Hub.

## Sample Cluster Viewing
![Sample Cluster Viewing](assets/Screenshot%202026-02-22%20at%204.08.32%20PM%201.png)
Metadata gathered and calculated by the camera:
```
{
  "tracks": [          // All confirmed balls (3+ consecutive detections), sorted nearest-first
    {
      "id": 3,         // Unique track ID, persists across frames
      "x": 641.4,      // Ball center X in pixels (0 = left edge, 1280 = right edge)
      "y": 388.2,      // Ball center Y in pixels (0 = top edge, 720 = bottom edge)
      "vx": -2.1,      // Kalman-estimated X velocity in px/frame (negative = moving left)
      "vy": 0.8,       // Kalman-estimated Y velocity in px/frame (positive = moving down)
      "radius": 34,    // Bounding circle radius in pixels
      "confidence": 0.812,   // Detection confidence score (0.0–1.0)
      "distance_m": 1.47     // Estimated distance from camera in metres (pinhole model)
    },
    {
      "id": 7,
      "x": 912.0,
      "y": 510.6,
      "vx": 0.0,
      "vy": 0.0,
      "radius": 18,
      "confidence": 0.671,
      "distance_m": 2.78
    }
  ],
  "count": 2,          // Number of confirmed tracks in this frame
  "nearest": { ... },  // Shortcut to the first (closest/highest-confidence) track, or null if none
  "latency_ms": 48.3,  // Time to process the last frame end-to-end in milliseconds
  "fps": 22.1,         // Current pipeline throughput in frames per second
  "health": "OK",      // Pipeline health: "OK" / "DEGRADED" / "CRITICAL" based on latency
  "latency_p95": 67.2, // 95th percentile latency over the last 30 frames (ms)
  "latency_mean": 51.4,// Mean latency over the last 30 frames (ms)
  "debug_mode": false, // Whether the debug overlay is drawn on the video feed
  "detector_type": "yolo+hsv",  // Active detector: "yolo+hsv", "yolo", or "hsv"
  "timestamp_ms": 482910        // Monotonic clock timestamp in ms (for staleness checks on robot side)
}
```

## Visual Model of Detection
![Visual Model of Detection](assets/IMG_5713.png)
The box represents the robot. The coral box represents the camera. And the blue lines represent the camera's FOV, as it views the several fuel clusters on the field.
