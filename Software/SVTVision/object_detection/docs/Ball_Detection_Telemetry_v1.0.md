# Ball Detection System - Telemetry Specification v1.0

**Document Owner:** Anav (SVTVision Developer)
**Date:** 2026-02-17
**Status:** Draft for Review
**Target:** FRC 2026 REBUILT Game - Sprint 5 Implementation

---

## 1. Telemetry Overview

### 1.1 Purpose

This document specifies all telemetry data published by the ball detection system for:
- **roboRIO Consumption**: Real-time ball positions for autonomous navigation
- **Dashboard Monitoring**: Live visualization, performance metrics, health status
- **Post-Match Analysis**: Recorded data for performance tuning and debugging

### 1.2 Telemetry Architecture

```mermaid
graph LR
    subgraph "MS-R1 (Publisher)"
        PIPELINE[Ball Pipeline] --> NT4_PUB[NT4 Publisher]
        PIPELINE --> DASH_PUB[Dashboard Publisher]
        PIPELINE --> LOG[File Logger]
    end

    subgraph "roboRIO (Consumer)"
        NT4_PUB -->|NetworkTables 4| NT4_SUB[NT4 Subscriber]
        NT4_SUB --> AUTO[Autonomous Code]
        NT4_SUB --> TELEOP[Teleop Code]
    end

    subgraph "Dashboard (Monitor)"
        DASH_PUB -->|WebSocket| DASH_UI[Dashboard UI]
        DASH_UI --> VIZ[Visualization Panel]
        DASH_UI --> METRICS[Metrics Panel]
    end

    subgraph "Post-Match Analysis"
        LOG -->|CSV/JSON| ANALYSIS[Analysis Tools]
    end
```

---

## 2. NetworkTables 4 Topics

### 2.1 Topic Hierarchy

```
svt/balls/
├── count                    (int)
├── nearest/
│   ├── x_px                 (float)
│   ├── y_px                 (float)
│   ├── distance_m           (float)
│   ├── bearing_deg          (float)
│   └── confidence           (float)
├── all/
│   ├── track_ids            (int[])
│   ├── x_px                 (float[])
│   ├── y_px                 (float[])
│   ├── distances_m          (float[])
│   └── confidences          (float[])
└── meta/
    ├── timestamp_ms         (int)
    ├── latency_ms           (float)
    └── fps                  (float)
```

### 2.2 Scalar Topics (Nearest Ball)

#### 2.2.1 svt/balls/count

**Type:** `int`
**Update Rate:** 30 Hz
**Range:** [0, 20] (0-20 balls expected on field)

**Description:** Total number of confirmed tracked balls currently visible.

**roboRIO Usage:**
```java
// Check if any balls detected before navigating
int ballCount = NetworkTableInstance.getDefault()
    .getTable("svt/balls")
    .getEntry("count")
    .getNumber(0)
    .intValue();

if (ballCount > 0) {
    // Navigate to nearest ball
} else {
    // Search pattern or fallback behavior
}
```

**Edge Cases:**
- `0`: No balls detected (search mode)
- `>10`: Likely false positives, verify confidence values

---

#### 2.2.2 svt/balls/nearest/x_px

**Type:** `float`
**Update Rate:** 30 Hz
**Range:** [0, 1920] pixels (image width)
**Unit:** Pixels from left edge

**Description:** X coordinate of nearest ball center in image coordinates.

**Coordinate System:**
- Origin: Top-left corner of image
- X-axis: Left (0) to right (1920)
- Center of image: 960

**roboRIO Usage:**
```java
// Compute steering angle toward ball
float ballX = (float) NetworkTableInstance.getDefault()
    .getTable("svt/balls")
    .getEntry("nearest/x_px")
    .getNumber(-1)
    .doubleValue();

if (ballX >= 0) {
    float imageCenter = 960.0f;
    float xOffset = ballX - imageCenter;
    // Convert to steering angle using camera FOV
    float steeringAngle = computeSteeringAngle(xOffset);
}
```

**Special Values:**
- `-1`: No ball detected (invalid)

---

#### 2.2.3 svt/balls/nearest/y_px

**Type:** `float`
**Update Rate:** 30 Hz
**Range:** [0, 1080] pixels (image height)
**Unit:** Pixels from top edge

**Description:** Y coordinate of nearest ball center in image coordinates.

**roboRIO Usage:**
```java
// Verify ball is in lower half of image (on ground, not flying)
float ballY = (float) NetworkTableInstance.getDefault()
    .getTable("svt/balls")
    .getEntry("nearest/y_px")
    .getNumber(-1)
    .doubleValue();

if (ballY > 540) {  // Lower half of 1080p image
    // Ball likely on ground, safe to approach
} else {
    // Ball may be elevated or false detection
}
```

**Special Values:**
- `-1`: No ball detected (invalid)

---

#### 2.2.4 svt/balls/nearest/distance_m

**Type:** `float`
**Update Rate:** 30 Hz
**Range:** [0.5, 5.0] meters
**Unit:** Meters

**Description:** Estimated distance from camera to nearest ball using pinhole camera model.

**Accuracy:**
- 0.5-2m: ±20cm (high confidence)
- 2-3m: ±30cm (medium confidence)
- 3-5m: ±50cm (lower confidence)

**roboRIO Usage:**
```java
// Decide navigation strategy based on distance
float distance = (float) NetworkTableInstance.getDefault()
    .getTable("svt/balls")
    .getEntry("nearest/distance_m")
    .getNumber(-1)
    .doubleValue();

if (distance > 0 && distance < 1.0) {
    // Close enough, activate intake
    intake.run();
} else if (distance < 3.0) {
    // Approach ball
    driveTowardBall();
} else {
    // Ball too far, search for closer ball
}
```

**Special Values:**
- `-1`: No ball detected (invalid)
- `>5.0`: Ball very far, low confidence

**Calibration:**
Requires accurate camera `focal_length_px` from checkerboard calibration.

---

#### 2.2.5 svt/balls/nearest/bearing_deg

**Type:** `float`
**Update Rate:** 30 Hz
**Range:** [-30.0, +30.0] degrees
**Unit:** Degrees

**Description:** Bearing angle to nearest ball relative to camera center axis.

**Convention:**
- `0°`: Ball directly ahead (center of image)
- Negative: Ball to the left
- Positive: Ball to the right

**Calculation:**
Assumes 60° horizontal FOV (typical for AR0234 camera):
```python
bearing_deg = ((x_px - 960) / 960) * 30
```

**roboRIO Usage:**
```java
// Direct steering toward ball
float bearing = (float) NetworkTableInstance.getDefault()
    .getTable("svt/balls")
    .getEntry("nearest/bearing_deg")
    .getNumber(0)
    .doubleValue();

// Simple proportional control
float turnRate = bearing * TURN_KP;  // TURN_KP = 0.05
drive.arcadeDrive(forwardSpeed, turnRate);
```

**Accuracy:**
- ±3° for balls in center 50% of image
- ±5° for balls near image edges

---

#### 2.2.6 svt/balls/nearest/confidence

**Type:** `float`
**Update Rate:** 30 Hz
**Range:** [0.0, 1.0]
**Unit:** Dimensionless probability

**Description:** Detection confidence for nearest ball.

**Confidence Sources:**
- **Phase 1-2 (Color only)**: Circularity score (1.0 = perfect circle)
- **Phase 3 (Hybrid)**: CNN classifier probability

**Interpretation:**
- `>0.9`: Very high confidence (perfect circle or ML confirmed)
- `0.7-0.9`: High confidence (good detection)
- `0.5-0.7`: Medium confidence (use with caution)
- `<0.5`: Low confidence (reject, not published)

**roboRIO Usage:**
```java
// Only navigate if confidence sufficient
float confidence = (float) NetworkTableInstance.getDefault()
    .getTable("svt/balls")
    .getEntry("nearest/confidence")
    .getNumber(0)
    .doubleValue();

if (confidence > 0.7) {
    // High confidence, safe to navigate
    navigateToBall();
} else if (confidence > 0.5) {
    // Medium confidence, slow approach
    navigateToBallCautiously();
} else {
    // Low confidence, ignore
}
```

---

### 2.3 Array Topics (All Balls)

#### 2.3.1 svt/balls/all/track_ids

**Type:** `int[]`
**Update Rate:** 30 Hz
**Length:** [0, 20] elements

**Description:** Array of track IDs for all confirmed balls.

**Track ID Properties:**
- Unique per track (incremented globally)
- Persistent across frames (same ball = same ID)
- Never reused (monotonically increasing)

**roboRIO Usage:**
```java
// Track which balls have been picked up
Set<Integer> pickedUpBalls = new HashSet<>();

long[] trackIds = NetworkTableInstance.getDefault()
    .getTable("svt/balls")
    .getEntry("all/track_ids")
    .getNumberArray(new long[0]);

for (long trackId : trackIds) {
    if (!pickedUpBalls.contains((int)trackId)) {
        // New ball detected, add to targets
        targetBalls.add((int)trackId);
    }
}
```

**Ordering:**
Arrays are sorted by confidence (descending), so:
- `track_ids[0]` = Highest confidence ball (nearest)
- `track_ids[N-1]` = Lowest confidence ball

---

#### 2.3.2 svt/balls/all/x_px

**Type:** `float[]`
**Update Rate:** 30 Hz
**Length:** Same as `track_ids[]`

**Description:** X coordinates for all tracked balls (parallel array to `track_ids`).

**roboRIO Usage:**
```java
// Find ball closest to left edge of image
double[] xCoords = NetworkTableInstance.getDefault()
    .getTable("svt/balls")
    .getEntry("all/x_px")
    .getNumberArray(new double[0]);

int leftmostIdx = 0;
double minX = Double.MAX_VALUE;

for (int i = 0; i < xCoords.length; i++) {
    if (xCoords[i] < minX) {
        minX = xCoords[i];
        leftmostIdx = i;
    }
}

// Navigate to leftmost ball
long[] trackIds = ...;
int targetTrackId = (int)trackIds[leftmostIdx];
```

---

#### 2.3.3 svt/balls/all/y_px

**Type:** `float[]`
**Update Rate:** 30 Hz
**Length:** Same as `track_ids[]`

**Description:** Y coordinates for all tracked balls.

---

#### 2.3.4 svt/balls/all/distances_m

**Type:** `float[]`
**Update Rate:** 30 Hz
**Length:** Same as `track_ids[]`

**Description:** Distances for all tracked balls.

**roboRIO Usage:**
```java
// Find second-nearest ball (backup target)
double[] distances = NetworkTableInstance.getDefault()
    .getTable("svt/balls")
    .getEntry("all/distances_m")
    .getNumberArray(new double[0]);

if (distances.length >= 2) {
    // Arrays sorted by confidence, not distance
    // Find second-smallest distance
    double[] sortedDistances = distances.clone();
    Arrays.sort(sortedDistances);

    double secondNearestDist = sortedDistances[1];
}
```

---

#### 2.3.5 svt/balls/all/confidences

**Type:** `float[]`
**Update Rate:** 30 Hz
**Length:** Same as `track_ids[]`

**Description:** Confidence scores for all tracked balls.

**Guaranteed Property:**
```
confidences[0] >= confidences[1] >= ... >= confidences[N-1]
```
(Sorted descending)

---

### 2.4 Metadata Topics

#### 2.4.1 svt/balls/meta/timestamp_ms

**Type:** `int` (64-bit)
**Update Rate:** 30 Hz
**Unit:** Milliseconds since epoch

**Description:** Frame timestamp when detections were captured.

**roboRIO Usage:**
```java
// Check data freshness
long timestamp = NetworkTableInstance.getDefault()
    .getTable("svt/balls")
    .getEntry("meta/timestamp_ms")
    .getNumber(0)
    .longValue();

long currentTime = System.currentTimeMillis();
long age = currentTime - timestamp;

if (age > 100) {  // 100ms = 3 frames @ 30fps
    // Data stale, vision system may be lagging
    logger.warn("Ball detection data is stale: " + age + "ms old");
}
```

---

#### 2.4.2 svt/balls/meta/latency_ms

**Type:** `float`
**Update Rate:** 30 Hz
**Range:** [5, 50] ms (typical)
**Unit:** Milliseconds

**Description:** Pipeline processing latency (time from frame capture to NT4 publish).

**Thresholds:**
- `<15ms`: Healthy (target)
- `15-20ms`: Acceptable
- `20-30ms`: Warning (performance degradation)
- `>30ms`: Error (missing real-time target)

**roboRIO Usage:**
```java
// Monitor vision performance
double latency = NetworkTableInstance.getDefault()
    .getTable("svt/balls")
    .getEntry("meta/latency_ms")
    .getNumber(0)
    .doubleValue();

if (latency > 30) {
    // Vision overloaded, reduce trust in detections
    SmartDashboard.putString("Vision Status", "DEGRADED");
}
```

---

#### 2.4.3 svt/balls/meta/fps

**Type:** `float`
**Update Rate:** 30 Hz (updates slowly, averaged over 30 frames)
**Range:** [15, 30] fps
**Unit:** Frames per second

**Description:** Ball detection pipeline processing rate.

**Thresholds:**
- `>28 fps`: Healthy
- `25-28 fps`: Acceptable
- `20-25 fps`: Warning
- `<20 fps`: Error

**roboRIO Usage:**
```java
// Monitor processing rate
double fps = NetworkTableInstance.getDefault()
    .getTable("svt/balls")
    .getEntry("meta/fps")
    .getNumber(0)
    .doubleValue();

SmartDashboard.putNumber("Ball Detection FPS", fps);

if (fps < 25) {
    // Performance issue, may need to disable ML classifier
    logger.warn("Ball detection FPS low: " + fps);
}
```

---

## 3. Dashboard WebSocket Topics

### 3.1 WebSocket Message Format

**Protocol:** JSON over WebSocket
**Endpoint:** `ws://ms-r1:5800/ws/ball_tracking`
**Update Rate:** 10 Hz (dashboard, lower rate than NT4)

### 3.2 Detection Overlay Message

**Topic:** `ball_tracking/detections`

```json
{
  "type": "detections",
  "timestamp": 123456.789,
  "detections": [
    {
      "center": [640, 480],
      "radius": 50,
      "confidence": 0.95,
      "distance_m": 2.3,
      "track_id": 42,
      "is_nearest": true
    },
    {
      "center": [1280, 720],
      "radius": 40,
      "confidence": 0.87,
      "distance_m": 3.1,
      "track_id": 43,
      "is_nearest": false
    }
  ]
}
```

**Dashboard Rendering:**
- Draw green circle at `center` with `radius`
- Label with track ID and confidence
- Highlight nearest ball in red

---

### 3.3 Performance Metrics Message

**Topic:** `ball_tracking/metrics`

```json
{
  "type": "metrics",
  "timestamp": 123456.789,
  "latency_ms": 12.5,
  "fps": 29.8,
  "ball_count": 2,
  "latency_stats": {
    "mean": 12.3,
    "median": 12.0,
    "p95": 15.2,
    "p99": 18.7,
    "min": 8.5,
    "max": 19.3
  },
  "gpu_utilization": 0.45,
  "detection_rate": 0.92
}
```

**Dashboard Rendering:**
- Real-time latency graph (last 60 seconds)
- FPS gauge (target: 30 fps)
- GPU utilization bar (warn if >80%)
- Detection rate percentage

---

### 3.4 Configuration Update Message

**Topic:** `ball_tracking/config_update`

**Direction:** Dashboard → MS-R1 (bidirectional)

```json
{
  "type": "config_update",
  "timestamp": 123456.789,
  "config": {
    "hsv_lower": [22, 110, 110],
    "hsv_upper": [33, 250, 250],
    "min_circularity": 0.75,
    "ml_enabled": false
  }
}
```

**Use Case:** Real-time HSV threshold tuning during field calibration.

---

## 4. File Logging

### 4.1 CSV Log Format

**File Path:** `logs/ball_tracking_YYYYMMDD_HHMMSS.csv`
**Update Rate:** 30 Hz (one row per frame)

**Columns:**
```csv
timestamp_ms,frame_number,ball_count,nearest_x,nearest_y,nearest_dist,nearest_conf,latency_ms,fps,track_ids,all_x,all_y,all_dist,all_conf
123456789,1,2,640.5,480.2,2.3,0.95,12.5,29.8,"42,43","640.5,1280.3","480.2,720.1","2.3,3.1","0.95,0.87"
123456822,2,2,642.1,481.0,2.28,0.94,12.7,29.7,"42,43","642.1,1282.5","481.0,721.3","2.28,3.08","0.94,0.86"
```

**Purpose:**
- Post-match analysis
- Performance debugging
- Detection rate calculation
- False positive analysis

**Retention Policy:**
- Keep logs for 7 days
- Archive competition match logs indefinitely

---

### 4.2 JSON Event Log Format

**File Path:** `logs/ball_tracking_events_YYYYMMDD.jsonl`
**Format:** JSON Lines (one JSON object per line)

**Event Types:**

#### 4.2.1 Detection Event
```json
{"event": "detection", "timestamp": 123456.789, "track_id": 42, "position": [640, 480], "distance": 2.3, "confidence": 0.95}
```

#### 4.2.2 Track Lost Event
```json
{"event": "track_lost", "timestamp": 123457.123, "track_id": 42, "last_position": [650, 485], "age_frames": 15}
```

#### 4.2.3 Performance Warning Event
```json
{"event": "performance_warning", "timestamp": 123458.456, "metric": "latency_ms", "value": 32.5, "threshold": 30.0}
```

#### 4.2.4 Configuration Change Event
```json
{"event": "config_change", "timestamp": 123459.789, "parameter": "hsv_lower", "old_value": [20, 100, 100], "new_value": [22, 110, 110]}
```

---

## 5. Health Monitoring

### 5.1 Health Status Topic

**NT4 Topic:** `svt/balls/health/status`
**Type:** `string`
**Values:** `"HEALTHY"`, `"WARNING"`, `"CRITICAL"`, `"FAILED"`

**Health Checks:**

| Check | Healthy | Warning | Critical | Failed |
|-------|---------|---------|----------|--------|
| Latency P95 | <15ms | 15-20ms | 20-30ms | >30ms |
| FPS | >28 | 25-28 | 20-25 | <20 |
| Detection Rate | >90% | 80-90% | 60-80% | <60% |
| GPU Utilization | <60% | 60-80% | 80-90% | >90% |
| False Positive Rate | <10% | 10-15% | 15-25% | >25% |

**Health Determination:**
```python
def compute_health_status(metrics: Metrics) -> HealthStatus:
    if any_failed_check(metrics):
        return HealthStatus.FAILED
    elif any_critical_check(metrics):
        return HealthStatus.CRITICAL
    elif any_warning_check(metrics):
        return HealthStatus.WARNING
    else:
        return HealthStatus.HEALTHY
```

---

### 5.2 Health Metrics Topics

```
svt/balls/health/
├── status                   (string: HEALTHY/WARNING/CRITICAL/FAILED)
├── latency_p95              (float: ms)
├── fps_current              (float: fps)
├── detection_rate           (float: 0.0-1.0)
├── false_positive_rate      (float: 0.0-1.0)
├── gpu_utilization          (float: 0.0-1.0)
└── last_check_timestamp     (int: ms)
```

**roboRIO Usage:**
```java
// Check vision health before autonomous
String healthStatus = NetworkTableInstance.getDefault()
    .getTable("svt/balls/health")
    .getEntry("status")
    .getString("UNKNOWN");

if (healthStatus.equals("HEALTHY") || healthStatus.equals("WARNING")) {
    // Vision reliable, use ball detections
    useVisionGuidedAuto();
} else {
    // Vision degraded, use dead reckoning
    useSafeAuto();
}
```

---

## 6. Telemetry Dashboard

### 6.1 Dashboard Panels

#### Panel 1: Live Detection Overlay

**Content:**
- MJPEG video stream from Front Camera #1
- Green circles around detected balls
- Track IDs labeled
- Nearest ball highlighted in red
- Confidence scores displayed

**Update Rate:** 30 fps (video), 10 Hz (overlay annotations)

---

#### Panel 2: Performance Metrics

**Gauges:**
- Latency (target: <15ms, max: 30ms)
- FPS (target: 30, min: 25)
- Ball count (0-20)

**Graphs (60-second window):**
- Latency over time (line chart)
- FPS over time (line chart)
- Ball count over time (area chart)

---

#### Panel 3: HSV Tuning Controls

**Sliders:**
- HSV Lower H: [0-180] (default: 20)
- HSV Lower S: [0-255] (default: 100)
- HSV Lower V: [0-255] (default: 100)
- HSV Upper H: [0-180] (default: 35)
- HSV Upper S: [0-255] (default: 255)
- HSV Upper V: [0-255] (default: 255)
- Min Circularity: [0.0-1.0] (default: 0.7)

**Buttons:**
- "Apply" - Update detector in real-time
- "Save to Config" - Persist to YAML
- "Reset Defaults" - Restore original values

---

#### Panel 4: Health Status

**Indicators:**
- Overall Health: ⚪ HEALTHY / 🟡 WARNING / 🟠 CRITICAL / 🔴 FAILED
- Latency P95: ✅ 12.5ms / ⚠️ 25.3ms
- FPS: ✅ 29.8 / ⚠️ 22.1
- GPU Utilization: ✅ 45% / ⚠️ 78%
- Detection Rate: ✅ 92% / ⚠️ 65%

---

## 7. Telemetry API Reference

### 7.1 Python API (MS-R1 Publisher)

```python
from svtvision.nt_interface.ball_publisher import BallNT4Publisher
from networktables import NetworkTablesInstance

# Initialize
nt_inst = NetworkTablesInstance.getDefault()
nt_inst.startServer()
publisher = BallNT4Publisher(nt_inst)

# Publish detections
tracks = tracker.update(detections, dt=0.033)
publisher.publish(
    tracks=tracks,
    latency_ms=12.5,
    fps=29.8,
    timestamp=time.monotonic()
)
```

---

### 7.2 Java API (roboRIO Consumer)

```java
import edu.wpi.first.networktables.*;

// Subscribe to ball detections
NetworkTableInstance nt = NetworkTableInstance.getDefault();
nt.startClient4("roboRIO");
nt.setServerTeam(9202);

NetworkTable ballTable = nt.getTable("svt/balls");

// Read nearest ball
NetworkTableEntry countEntry = ballTable.getEntry("count");
NetworkTableEntry nearestXEntry = ballTable.getEntry("nearest/x_px");
NetworkTableEntry nearestYEntry = ballTable.getEntry("nearest/y_px");
NetworkTableEntry nearestDistEntry = ballTable.getEntry("nearest/distance_m");

// Periodic read (called at 50 Hz in robot code)
int ballCount = (int) countEntry.getNumber(0);
if (ballCount > 0) {
    double x = nearestXEntry.getNumber(-1).doubleValue();
    double y = nearestYEntry.getNumber(-1).doubleValue();
    double dist = nearestDistEntry.getNumber(-1).doubleValue();

    // Use for navigation
    navigateToBall(x, y, dist);
}
```

---

## 8. Telemetry Testing

### 8.1 NT4 Topic Validation Test

```python
# tests/test_nt4_telemetry.py

def test_all_topics_published():
    """Verify all NT4 topics are published with correct types"""
    publisher = BallNT4Publisher(get_test_nt_instance())
    tracks = create_test_tracks(count=2)

    publisher.publish(tracks, latency_ms=12.5, fps=29.8, timestamp=123.0)

    table = nt_inst.getTable("svt/balls")

    # Verify scalar topics
    assert table.getEntry("count").getNumber(0) == 2
    assert table.getEntry("nearest/x_px").getNumber(-1) >= 0
    assert table.getEntry("nearest/y_px").getNumber(-1) >= 0
    assert table.getEntry("nearest/distance_m").getNumber(-1) > 0
    assert table.getEntry("nearest/bearing_deg").getNumber(999) != 999
    assert 0 <= table.getEntry("nearest/confidence").getNumber(0) <= 1

    # Verify array topics
    assert len(table.getEntry("all/track_ids").getNumberArray([])) == 2
    assert len(table.getEntry("all/x_px").getNumberArray([])) == 2
    assert len(table.getEntry("all/y_px").getNumberArray([])) == 2
    assert len(table.getEntry("all/distances_m").getNumberArray([])) == 2
    assert len(table.getEntry("all/confidences").getNumberArray([])) == 2

    # Verify metadata topics
    assert table.getEntry("meta/timestamp_ms").getNumber(0) == 123000
    assert table.getEntry("meta/latency_ms").getNumber(0) == 12.5
    assert table.getEntry("meta/fps").getNumber(0) == 29.8
```

---

## 9. Document History

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-02-17 | Anav | Initial telemetry specification for Sprint 5 |

---

## 10. Summary

### 10.1 Telemetry Checklist

**NT4 Topics (roboRIO):**
- [x] 16 topics defined (6 scalar, 5 arrays, 3 metadata, 2 health)
- [x] 30 Hz update rate
- [x] Type specifications
- [x] Usage examples

**Dashboard (WebSocket):**
- [x] 3 message types (detections, metrics, config)
- [x] 10 Hz update rate
- [x] JSON schemas
- [x] 4 dashboard panels specified

**Logging:**
- [x] CSV format (30 Hz, post-match analysis)
- [x] JSON event log (sparse, key events)
- [x] Retention policy

**Health Monitoring:**
- [x] 5 health checks defined
- [x] 4 health states (HEALTHY/WARNING/CRITICAL/FAILED)
- [x] Thresholds specified

**APIs:**
- [x] Python publisher API
- [x] Java consumer API
- [x] Testing utilities

---

**Related Documents:**
- [Ball_Detection_HLD_v1.0.md](Ball_Detection_HLD_v1.0.md) - High-Level Design
- [Ball_Detection_LLD_v1.0.md](Ball_Detection_LLD_v1.0.md) - Low-Level Design
- [Ball_Detection_Test_Cases_v1.0.md](Ball_Detection_Test_Cases_v1.0.md) - Test Specifications
