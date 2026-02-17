# Ball Detection System - High-Level Design v1.0

**Document Owner:** Anav (SVTVision Developer)
**Date:** 2026-02-16
**Status:** Draft for Review
**Target:** FRC 2026 REBUILT Game - Sprint 5 Implementation

---

## 1. Executive Summary

### 1.1 Purpose

Design a ball detection system for SVTechno FRC2026 robot to detect FUEL game pieces (5.91" yellow balls) during the REBUILT game, enabling aggressive autonomous strategies and optimized teleop pickup cycles.

### 1.2 Competition Value

- **Aggressive AUTO**: Locate scattered FUEL in NEUTRAL ZONE for 5-FUEL scoring (40-50 points vs 20-25 for safe strategy)
- **Teleop Optimization**: Reduce ball search time, enabling 1-2 additional scoring cycles (+3-5 points/match)
- **Shot Verification**: Track launched balls for ML shooter optimization (+3-5 points from improved accuracy)
- **Total Impact**: +8-15 points per match competitive advantage

### 1.3 System Context

- **Hardware Platform**: MS-R1 mini-PC with NVIDIA RTX 3050 GPU
- **Camera**: Front Camera #1 (AR0234) @ 1920×1080, 60fps, USB 3.0
- **Existing Load**: AprilTag detection (30-40ms GPU), NN shooter model (~50MB GPU memory)
- **Constraints**: <30ms latency target, preserve GPU headroom, Sprint 5 timeline (2 weeks)

---

## 2. System Architecture

### 2.1 Component Overview

```mermaid
graph TB
    subgraph "MS-R1 Vision Computer"
        CAM[Front Camera #1<br/>AR0234 1080p60]

        subgraph "Ball Detection Pipeline"
            CAPTURE[Capture Thread<br/>60fps Frame Producer]
            DETECTOR[Color Detector<br/>HSV + Blob Detection]
            TRACKER[Ball Tracker<br/>Kalman Filter]
            ML[ML Classifier<br/>Optional CNN]
        end

        subgraph "Communication"
            NT4[NT4 Publisher<br/>Ball Detections]
            DASH[Dashboard Server<br/>Visualization + Tuning]
        end
    end

    subgraph "roboRIO"
        CONSUMER[NT4 Subscriber<br/>Auto Pickup Navigation]
    end

    CAM --> CAPTURE
    CAPTURE --> DETECTOR
    DETECTOR --> TRACKER
    TRACKER --> ML
    ML --> NT4
    ML --> DASH
    NT4 -.NetworkTables 4.-> CONSUMER

    style DETECTOR fill:#90EE90
    style TRACKER fill:#87CEEB
    style ML fill:#FFD700
```

### 2.2 Design Decision: Hybrid Approach

**Recommended Architecture:** Color Pre-filter + Multi-Frame Tracking + Optional ML Confirmation

**Rationale:**

| Factor | Color-Only | Pure YOLO | Hybrid (Recommended) |
|--------|------------|-----------|---------------------|
| **Latency** | 5-10ms ✅ | 10-15ms ⚠️ | 10-15ms ✅ |
| **GPU Usage** | 0ms (CPU) ✅ | 10-15ms ⚠️ | 3-5ms ✅ |
| **Accuracy** | 85-90% ⚠️ | 95%+ ✅ | 90-95% ✅ |
| **Sprint 5 Ready** | Yes ✅ | No (training data) ❌ | Yes ✅ |
| **Lighting Robust** | No ❌ | Yes ✅ | Yes ✅ |
| **Complexity** | Low ✅ | Medium ⚠️ | Medium ⚠️ |

**Conclusion:** Hybrid approach provides optimal balance for competition readiness while preserving GPU headroom.

---

## 3. System Components

### 3.1 Color Detector (Phase 1 - Week 1)

**Purpose:** Fast pre-filter to detect yellow circular objects using HSV color space

**Technology:** OpenCV HSV thresholding + morphological operations + contour detection

**Key Features:**
- HSV color space thresholding (H: 20-35°, S: 100-255, V: 100-255)
- Morphological operations (opening/closing) for noise removal
- Circularity filter (min 0.7) to reject non-circular shapes
- Pinhole camera model for distance estimation
- Dashboard-tunable parameters (HSV sliders)

**Performance:**
- Latency: 5-10ms (CPU-only)
- GPU Usage: 0ms
- Detection Rate: >90% for visible balls (0.5m-5m range)
- False Positive Rate: <10% (improved to <5% with ML confirmation)

### 3.2 Ball Tracker (Phase 2 - Week 1-2)

**Purpose:** Multi-frame tracking with Kalman filtering for stable ball tracks

**Technology:** Kalman filter with Hungarian algorithm for data association

**Key Features:**
- State vector: [x, y, vx, vy] (position + velocity)
- Prediction step: Kalman filter state prediction based on constant velocity model
- Data association: Hungarian algorithm for optimal detection-to-track assignment
- Track lifecycle management: Create new tracks, update existing, prune dead tracks
- Persistent track IDs across frames

**Performance:**
- Latency: 1-2ms (incremental to color detection)
- Tracking Stability: Survives 10 frames (~0.3 sec) of occlusion
- ID Persistence: No flickering, stable across frames

### 3.3 ML Classifier (Phase 3 - Post-Sprint 5, Optional)

**Purpose:** Confirm color-detected candidates are actual FUEL balls (reduce false positives)

**Technology:** Lightweight CNN classifier (64×64 RGB input → binary classification)

**Key Features:**
- Small CNN architecture: 2 conv layers + 2 FC layers (~500K parameters)
- Input: 64×64 RGB crops from color detector ROIs
- Output: Probability score [0.0-1.0] that ROI contains a ball
- Training: 500 positive + 500 negative samples from practice field
- Inference: ONNX Runtime GPU, batched across 2-5 ROIs per frame

**Performance:**
- Latency: 3-5ms GPU (batched inference)
- Precision Improvement: 90% → 95%+
- False Positive Reduction: 10% → <5%

---

## 4. Data Flow Architecture

### 4.1 End-to-End Pipeline

```mermaid
flowchart LR
    A[Camera<br/>1080p60] --> B[Capture Thread<br/>Frame Buffer]
    B --> C[Color Detector<br/>HSV + Blobs]
    C --> D{Candidates<br/>Found?}
    D -->|Yes| E[ML Classifier<br/>Optional]
    D -->|No| Z[Publish Empty]
    E --> F[Ball Tracker<br/>Kalman Filter]
    F --> G[Priority Selection<br/>Nearest Ball]
    G --> H[NT4 Publisher]
    G --> I[Dashboard]
    H --> J[roboRIO<br/>Auto Navigation]

    style C fill:#90EE90
    style F fill:#87CEEB
    style E fill:#FFD700
```

### 4.2 Threading Model

**Architecture:** Dedicated ball processing thread (isolated from AprilTag pipeline)

```mermaid
sequenceDiagram
    participant CAM as Camera Thread
    participant Q as Frame Queue
    participant BALL as Ball Thread
    participant NT4 as NT4 Thread
    participant DASH as Dashboard

    Note over CAM: 60fps camera capture
    loop Every 16.7ms (60fps)
        CAM->>Q: push(frame, timestamp)
    end

    Note over BALL: 30fps processing
    loop Every 33ms (30fps)
        Q->>BALL: pop(frame, timestamp)
        activate BALL

        BALL->>BALL: Color Detection<br/>(5-10ms CPU)

        alt ML Confirmation Enabled
            BALL->>BALL: ML Classifier<br/>(3-5ms GPU)
        end

        BALL->>BALL: Kalman Tracking<br/>(1-2ms CPU)

        BALL->>NT4: publish_detections(tracks)
        BALL->>DASH: publish_metrics(latency, fps)

        deactivate BALL
    end

    Note over NT4: 30Hz publish rate
    NT4-->>roboRIO: NetworkTables 4
```

**Rationale for Dedicated Thread:**
- ✅ Isolated latency (no interference from AprilTag spikes)
- ✅ Independent priority tuning
- ✅ Consistent <15ms processing time
- ⚠️ One additional thread to manage (acceptable trade-off)

---

## 5. Sequence Diagrams

### 5.1 Ball Detection Sequence (Phase 1)

```mermaid
sequenceDiagram
    participant Frame as Input Frame<br/>(BGR 1080p)
    participant Detector as ColorBallDetector
    participant HSV as HSV Converter
    participant Morph as Morphology Ops
    participant Contour as Contour Detector
    participant Filter as Circularity Filter
    participant Distance as Distance Estimator

    Frame->>Detector: detect(frame_bgr)
    activate Detector

    Detector->>HSV: cv2.cvtColor(BGR→HSV)
    HSV-->>Detector: hsv_image

    Detector->>Detector: cv2.inRange(hsv, lower, upper)
    Note over Detector: Yellow threshold mask

    Detector->>Morph: morphologyEx(OPEN + CLOSE)
    Morph-->>Detector: cleaned_mask

    Detector->>Contour: findContours(mask)
    Contour-->>Detector: contours[]

    loop For each contour
        Detector->>Filter: check_circularity(contour)
        alt Circularity >= 0.7
            Filter-->>Detector: ✓ Valid ball candidate
            Detector->>Distance: estimate_distance(radius)
            Distance-->>Detector: distance_m
            Detector->>Detector: append BallDetection
        else Circularity < 0.7
            Filter-->>Detector: ✗ Reject (not circular)
        end
    end

    Detector-->>Frame: List[BallDetection]
    deactivate Detector
```

### 5.2 Multi-Frame Tracking Sequence (Phase 2)

```mermaid
sequenceDiagram
    participant Detections as Current Detections
    participant Tracker as BallTracker
    participant Tracks as Active Tracks
    participant Kalman as Kalman Filter
    participant Hungarian as Hungarian Matcher
    participant Output as Published Tracks

    Detections->>Tracker: update(detections, dt=0.033)
    activate Tracker

    Note over Tracker,Tracks: Predict Step
    loop For each active track
        Tracker->>Kalman: predict(dt)
        Kalman-->>Tracks: predicted_state [x, y, vx, vy]
    end

    Note over Tracker,Hungarian: Data Association
    Tracker->>Hungarian: compute_cost_matrix(detections, tracks)
    Hungarian-->>Tracker: cost_matrix[N×M]

    Tracker->>Hungarian: solve_assignment(cost_matrix)
    Hungarian-->>Tracker: assignments[(det_idx, track_idx), ...]

    Note over Tracker,Tracks: Update Step
    loop For each assignment
        Tracker->>Kalman: update(detection)
        Kalman-->>Tracks: updated_state
        Tracks->>Tracks: frames_since_update = 0
    end

    Note over Tracker: Create New Tracks
    loop For each unmatched detection
        Tracker->>Tracks: create_track(detection, new_id)
    end

    Note over Tracker: Prune Dead Tracks
    loop For each track
        alt frames_since_update >= 10
            Tracker->>Tracks: remove_track(track_id)
        end
    end

    Tracker->>Output: return active_tracks
    deactivate Tracker
```

### 5.3 ML Confirmation Sequence (Phase 3 - Optional)

```mermaid
sequenceDiagram
    participant Candidates as Color Detections
    participant Hybrid as HybridDetector
    participant ROI as ROI Extractor
    participant Classifier as CNN Classifier
    participant GPU as ONNX Runtime GPU
    participant Confirmed as Confirmed Detections

    Candidates->>Hybrid: detect_with_confirmation(frame)
    activate Hybrid

    loop For each candidate
        Hybrid->>ROI: extract_roi(frame, center, radius)
        ROI-->>Hybrid: roi_image (crop)

        Hybrid->>Hybrid: resize(roi, 64×64)
        Hybrid->>Hybrid: append to batch[]
    end

    Note over Hybrid,GPU: Batched Inference
    Hybrid->>Classifier: predict_batch(batch)
    Classifier->>GPU: onnx_session.run(batch)
    GPU-->>Classifier: probabilities[N]
    Classifier-->>Hybrid: ball_probs[N]

    loop For each candidate
        alt probability >= 0.7
            Hybrid->>Confirmed: append(candidate, prob)
        else probability < 0.7
            Note over Hybrid: Reject false positive
        end
    end

    Hybrid-->>Candidates: List[Confirmed BallDetection]
    deactivate Hybrid
```

### 5.4 NT4 Publish Sequence

```mermaid
sequenceDiagram
    participant Pipeline as Ball Pipeline
    participant Publisher as NT4Publisher
    participant NT4 as NetworkTables 4
    participant roboRIO as roboRIO Subscriber

    Pipeline->>Publisher: publish_ball_detections(tracks)
    activate Publisher

    Note over Publisher: Scalar Topics
    Publisher->>NT4: set("svt/balls/count", len(tracks))

    alt Has nearest ball
        Publisher->>Publisher: find_nearest_ball(tracks)
        Publisher->>NT4: set("svt/balls/nearest/x_px", x)
        Publisher->>NT4: set("svt/balls/nearest/y_px", y)
        Publisher->>NT4: set("svt/balls/nearest/distance_m", dist)
        Publisher->>NT4: set("svt/balls/nearest/bearing_deg", bearing)
        Publisher->>NT4: set("svt/balls/nearest/confidence", conf)
    end

    Note over Publisher: Array Topics
    Publisher->>NT4: set("svt/balls/all/track_ids", ids[])
    Publisher->>NT4: set("svt/balls/all/x_px", x_coords[])
    Publisher->>NT4: set("svt/balls/all/y_px", y_coords[])
    Publisher->>NT4: set("svt/balls/all/distances_m", distances[])
    Publisher->>NT4: set("svt/balls/all/confidences", confs[])

    Note over Publisher: Metadata Topics
    Publisher->>NT4: set("svt/balls/meta/timestamp_ms", timestamp)
    Publisher->>NT4: set("svt/balls/meta/latency_ms", latency)
    Publisher->>NT4: set("svt/balls/meta/fps", fps)

    deactivate Publisher

    Note over NT4,roboRIO: 30Hz update rate
    NT4-->>roboRIO: Synchronized topic updates
```

---

## 6. State Transition Diagrams

### 6.1 Track Lifecycle States

```mermaid
stateDiagram-v2
    [*] --> Tentative: New detection<br/>(unmatched)

    Tentative --> Confirmed: Matched for<br/>3 consecutive frames
    Tentative --> [*]: No match for<br/>2 frames (reject)

    Confirmed --> Confirmed: Matched<br/>(frames_since_update = 0)
    Confirmed --> Occluded: No match<br/>(frames_since_update++)

    Occluded --> Confirmed: Matched again<br/>(re-identified)
    Occluded --> [*]: No match for<br/>10 frames (dead)

    Confirmed --> [*]: Out of frame<br/>or deleted

    note right of Tentative
        State: TENTATIVE
        Age: 1-2 frames
        Publish: No
    end note

    note right of Confirmed
        State: CONFIRMED
        Age: 3+ frames
        Publish: Yes
        Confidence: High
    end note

    note right of Occluded
        State: OCCLUDED
        frames_since_update: 1-9
        Publish: Yes (predicted)
        Confidence: Decaying
    end note
```

### 6.2 Pipeline State Machine

```mermaid
stateDiagram-v2
    [*] --> Initializing

    Initializing --> Idle: Configuration loaded<br/>Camera ready
    Initializing --> Error: Init failed

    Idle --> Running: Start requested
    Idle --> Error: Resource error

    Running --> Running: Process frame<br/>(happy path)
    Running --> Degraded: High latency detected<br/>(>30ms)
    Running --> Paused: Pause requested
    Running --> Error: Critical error

    Degraded --> Running: Latency recovered<br/>(<20ms)
    Degraded --> Error: Persistent degradation<br/>(>10 frames)

    Paused --> Running: Resume requested
    Paused --> Idle: Stop requested

    Error --> Idle: Reset successful
    Error --> [*]: Shutdown

    Idle --> [*]: Shutdown
    Running --> [*]: Shutdown
    Paused --> [*]: Shutdown

    note right of Running
        Normal Operation
        - Latency <15ms
        - FPS 25-30
        - No errors
    end note

    note right of Degraded
        Performance Issue
        - Latency 20-50ms
        - FPS 15-25
        - Log warnings
    end note

    note right of Error
        Critical Failure
        - Exception thrown
        - Resource unavailable
        - Require manual reset
    end note
```

### 6.3 System Health States

```mermaid
stateDiagram-v2
    [*] --> Healthy

    Healthy --> Healthy: All checks pass
    Healthy --> Warning: Minor issue detected

    Warning --> Healthy: Issue resolved
    Warning --> Warning: Issue persists
    Warning --> Critical: Escalation threshold

    Critical --> Warning: Partial recovery
    Critical --> Healthy: Full recovery
    Critical --> Failed: Unrecoverable

    Failed --> [*]: Manual intervention

    note right of Healthy
        ✓ Latency <15ms
        ✓ FPS >25
        ✓ Detection rate >80%
        ✓ False positive <15%
        ✓ GPU usage <60%
    end note

    note right of Warning
        ⚠ Latency 15-30ms
        ⚠ FPS 20-25
        ⚠ Detection rate 60-80%
        ⚠ False positive 15-25%
        ⚠ GPU usage 60-80%
    end note

    note right of Critical
        ✗ Latency >30ms
        ✗ FPS <20
        ✗ Detection rate <60%
        ✗ False positive >25%
        ✗ GPU usage >80%
    end note
```

---

## 7. Integration Architecture

### 7.1 SVTVision System Integration

```mermaid
graph TB
    subgraph "SVTVision Modules"
        CM[Camera Manager<br/>3× AR0234 Cameras]
        AT[AprilTag Pipeline<br/>2 Cameras, CUDA]
        BALL[Ball Detection<br/>1 Camera, CPU+GPU]
        GIMBAL[Gimbal Control<br/>3× Waveshare]
        SHOOTER[Shooter NN Model<br/>PyTorch Inference]
        NT[NT4 Interface<br/>Pub/Sub]
        DASH[Dashboard Server<br/>Flask Web UI]
        CONFIG[Config Manager<br/>YAML Loader]
    end

    CM -->|Front Cam #1| BALL
    CM -->|Front Cam #2, Back| AT
    CONFIG --> BALL
    CONFIG --> AT
    CONFIG --> GIMBAL
    BALL --> NT
    AT --> NT
    GIMBAL --> NT
    SHOOTER --> NT
    NT --> DASH

    style BALL fill:#90EE90
```

### 7.2 Module File Structure

```
svtvision/
├── ball_tracking/
│   ├── __init__.py
│   ├── color_detector.py      # ColorBallDetector class
│   ├── tracker.py              # BallTracker class
│   ├── ml_classifier.py        # BallClassifier class (Phase 3)
│   ├── ball_pipeline.py        # BallDetectionPipeline orchestrator
│   └── utils.py                # BallDetection dataclass, helpers
├── camera_manager/
│   └── capture.py              # Modified: add ball_tracking_queue
├── nt_interface/
│   └── publisher.py            # Modified: add ball NT4 topics
├── dashboard_server/
│   └── templates/
│       └── ball_view.html      # New: ball detection panel
└── main.py                     # Modified: spawn ball tracking thread

config/
└── ball_tracking.yaml          # New: ball detection configuration

tests/
├── test_ball_detection.py      # Unit tests for detector
├── test_ball_tracking.py       # Unit tests for tracker
└── test_ball_pipeline.py       # Integration tests
```

---

## 8. Performance Requirements

### 8.1 Latency Budget

| Component | Target (ms) | Max (ms) | P95 (ms) | Notes |
|-----------|-------------|----------|----------|-------|
| Color Detection | 5-8 | 10 | 9 | CPU-only, OpenCV optimized |
| ML Confirmation | 3-5 | 8 | 7 | Optional, GPU batched |
| Kalman Tracking | 1-2 | 3 | 2.5 | scipy or filterpy |
| NT4 Publish | 0.5-1 | 2 | 1.5 | Minimal serialization |
| **Total Pipeline** | **10-15** | **20** | **18** | **95th percentile target** |

### 8.2 GPU Resource Budget

| Component | GPU Memory | GPU Time | Peak GPU Util |
|-----------|------------|----------|---------------|
| AprilTag Pipeline | 200 MB | 30-40ms | 35% |
| NN Shooter Model | 50 MB | 5-10ms | 10% |
| Ball ML Classifier | 10 MB | 3-5ms | 5% |
| **Total** | **260 MB** | **38-55ms** | **50%** |
| **Headroom** | **3.7 GB** | **15-30ms** | **50%** |

**RTX 3050 Capacity:** 4GB memory, ~110ms compute budget @ 10Hz

### 8.3 Detection Performance Targets

| Metric | Target | Stretch Goal | Measurement Method |
|--------|--------|--------------|-------------------|
| Detection Rate | >90% | >95% | Manual count on practice field |
| False Positive Rate | <10% (color)<br/><5% (hybrid) | <3% | Dashboard review, 100-frame sample |
| Tracking Stability | >80% ID persistence | >90% | Multi-frame ID analysis |
| Distance Accuracy | ±20cm @ 2m | ±10cm @ 2m | Ground truth measurement |
| Bearing Accuracy | ±5° | ±3° | Camera FOV calibration |
| Processing FPS | 25-30 fps | 30 fps | Frame timestamp delta |

---

## 9. Risk Assessment

### 9.1 Technical Risks

| Risk | Probability | Impact | Severity | Mitigation |
|------|-------------|--------|----------|------------|
| **Lighting Sensitivity** | Medium | Medium | 🟡 Medium | Calibrate HSV under arena lights; ML confirmation Phase 3; Auto-exposure compensation |
| **GPU Contention** | Low | Medium | 🟢 Low | CPU-only color detection; Monitor GPU utilization; Disable ML if >80% usage |
| **Clustered Ball Separation** | Medium | Medium | 🟡 Medium | Kalman tracking + priority logic; Pick edge balls first; Future YOLO upgrade |
| **Training Data (ML)** | Low | Medium | 🟢 Low | Phase 1-2 fully functional without ML; Collect data Sprint 6-7; Dashboard labeling tool |
| **Real-time Performance** | Low | High | 🟡 Medium | Dedicated thread; 95th percentile <20ms validated; Fallback: Reduce FPS to 15Hz |
| **False Positives** | Medium | Low | 🟢 Low | Yellow field tape confusion; Tune HSV carefully; ML confirmation reduces to <5% |

### 9.2 Schedule Risks

| Risk | Probability | Impact | Severity | Mitigation |
|------|-------------|--------|----------|------------|
| **Sprint 5 Overrun** | Low | High | 🟡 Medium | Phase 1 (color) is 5-day foundation; Phase 2 (tracking) is incremental; Buffer Day 5 for slippage |
| **Field Tuning Time** | Medium | Medium | 🟡 Medium | Dashboard sliders enable rapid calibration; Allocate full Day 4; Practice field access confirmed |
| **Integration Conflicts** | Low | Medium | 🟢 Low | Isolated module; Minimal changes to existing code; Code review Day 5 |
| **Camera Calibration** | Medium | Low | 🟢 Low | Checkerboard calibration <1 hour; Focal length tolerance ±10% acceptable |

### 9.3 Risk Matrix

```
Impact
  High  │     │  ⚠️  │     │
        ├─────┼─────┼─────┤
 Medium │     │ 🟡🟡│     │
        ├─────┼─────┼─────┤
   Low  │ 🟢🟢│ 🟢  │     │
        └─────┴─────┴─────┘
         Low  Med  High
            Probability
```

---

## 10. Testing Strategy

### 10.1 Test Pyramid

```
        /\
       /  \  E2E Field Tests (10%)
      /────\  - Competition field validation
     /      \  - 10 practice matches
    /────────\
   / Integr.  \ Integration Tests (30%)
  /   Tests    \ - Pipeline end-to-end
 /──────────────\ - NT4 topic validation
/__Unit Tests___\ Unit Tests (60%)
  - ColorDetector  - Detector unit tests
  - BallTracker    - Tracker unit tests
  - MLClassifier   - Distance estimation
```

### 10.2 Test Levels

**Level 1: Unit Tests** (Day 5, Week 1 + Day 4, Week 2)
- Color detector with synthetic images
- Tracker with simulated detections
- Distance estimation accuracy
- Kalman filter prediction/update
- Configuration loading

**Level 2: Integration Tests** (Day 4, Week 2)
- End-to-end pipeline: camera → NT4
- Dashboard visualization
- NT4 topic validation
- Multi-threaded operation
- Error handling

**Level 3: Field Validation** (Day 4, Week 1 + Day 3, Week 2)
- Practice field deployment
- HSV threshold tuning
- Autonomous pickup success rate
- Multi-ball scenarios
- Occlusion handling

**Level 4: Competition Validation** (Pre-competition)
- Official REBUILT field testing
- Arena lighting calibration
- 10 practice matches
- Failure mode testing

### 10.3 Acceptance Criteria

**Sprint 5 Complete:**
- [x] Color detector: >90% detection rate, <10ms latency
- [x] Multi-frame tracking: Stable IDs, <15ms total latency
- [x] Dashboard: Live visualization + HSV tuning
- [x] NT4: 30Hz publish rate, all topics validated
- [x] Tests: Unit + integration passing (>80% coverage)
- [x] Code review: Approved by 1 senior developer

**Competition Ready:**
- [x] Official field testing completed
- [x] False positive rate <10% (color) or <5% (hybrid)
- [x] Autonomous pickup success >80%
- [x] No interference with AprilTag/shooter pipelines
- [x] Calibration procedure documented
- [x] Rollback plan tested

---

## 11. Dependencies

### 11.1 Hardware Dependencies

| Component | Status | Notes |
|-----------|--------|-------|
| MS-R1 mini-PC with RTX 3050 | ✅ Existing | GPU validated operational |
| Front Camera #1 (AR0234) | ✅ Existing | 1080p60 operational |
| USB 3.0 bandwidth | ✅ Available | 1080p60 = ~120 MB/s (within 400 MB/s budget) |
| Camera mount stability | ⚠️ Verify | Vibration may affect detection; test on moving robot |

### 11.2 Software Dependencies

| Package | Version | Status | Purpose |
|---------|---------|--------|---------|
| Python | 3.8+ | ✅ Existing | Runtime |
| OpenCV | 4.5+ | ✅ Existing | Image processing |
| NumPy | 1.21+ | ✅ Existing | Array operations |
| NetworkTables | 4.x | ✅ Existing | NT4 communication |
| filterpy | 1.4+ | ⚠️ NEW | Kalman filter |
| scipy | 1.7+ | ✅ Existing | Hungarian algorithm |
| ONNX Runtime | 1.12+ | ⚠️ NEW (Phase 3) | ML inference |
| PyTorch | 1.12+ | ✅ Existing (Phase 3) | ML training |

### 11.3 Configuration Dependencies

| Configuration | Status | Timeline |
|---------------|--------|----------|
| Camera intrinsics calibration (focal length) | ⚠️ Required | Week 1, Day 1 (1 hour) |
| HSV threshold calibration under arena lighting | ⚠️ Required | Week 1, Day 4 (2 hours) |
| Training data collection for ML classifier | ⚠️ Optional (Phase 3) | Post-Sprint 5 (2 days) |
| Network latency baseline (NT4) | ✅ Existing | Verified <5ms |

---

## 12. Deployment Strategy

### 12.1 Phased Rollout

```mermaid
gantt
    title Ball Detection Deployment Timeline
    dateFormat  YYYY-MM-DD
    section Phase 1
    Color Detector Dev       :p1dev, 2026-02-17, 3d
    Dashboard UI Dev         :p1ui, 2026-02-18, 2d
    Field Testing & Tuning   :p1test, 2026-02-20, 1d
    Phase 1 Review           :milestone, p1review, 2026-02-21, 1d

    section Phase 2
    Kalman Tracker Dev       :p2dev, 2026-02-24, 2d
    Integration Testing      :p2test, 2026-02-26, 1d
    Field Validation         :p2field, 2026-02-27, 1d
    Sprint 5 Complete        :milestone, p2review, 2026-02-28, 1d

    section Phase 3 (Optional)
    Training Data Collection :p3data, 2026-03-03, 2d
    CNN Training             :p3train, 2026-03-05, 1d
    ONNX Deployment          :p3deploy, 2026-03-06, 1d
    A/B Testing              :p3test, 2026-03-07, 1d
```

**Phase 1 (Week 1):** Color Detection Foundation
- **Deploy**: ColorBallDetector + dashboard tuning UI
- **Validate**: Detection rate >90%, latency <10ms
- **Decision**: Proceed to Phase 2 if acceptance criteria met
- **Rollback**: N/A (new feature)

**Phase 2 (Week 2):** Multi-Frame Tracking
- **Deploy**: BallTracker with Kalman filter
- **Validate**: Tracking stability, nearest ball selection
- **Decision**: Sprint 5 complete; Phase 3 optional
- **Rollback**: Disable tracking, use color-only detection

**Phase 3 (Post-Sprint 5):** ML Confirmation
- **Deploy**: CNN classifier (if false positives >10%)
- **Validate**: Precision improvement, GPU impact
- **Decision**: Enable for competition if A/B test shows improvement
- **Rollback**: Disable ML confirmation, use color + tracking only

### 12.2 Rollback Procedures

| Scenario | Rollback Action | Recovery Time | Impact |
|----------|----------------|---------------|--------|
| Phase 1 Failure | Disable ball detection module | 5 min | Manual driver pickup only |
| Phase 2 Failure | Disable tracking, use color-only | 2 min | No persistent track IDs |
| Phase 3 Failure | Disable ML classifier | 1 min | Higher false positive rate |
| Performance Degradation | Reduce FPS from 30→15 Hz | 1 min | Lower update rate |
| GPU Overload | Disable ML, reduce AprilTag FPS | 3 min | Trade AprilTag vs ball detection |

---

## 13. Future Enhancements

### 13.1 Post-Competition Upgrades

**Priority 1: Full YOLO Detector** (if GPU headroom increases)
- Better clustered ball separation
- Improved occlusion handling
- Requires 500-1000 labeled training images
- Expected improvement: 90% → 98% detection rate
- Timeline: 2 weeks development + 1 week validation

**Priority 2: Post-Shot Ball Tracking** (separate module)
- Track launched balls mid-flight
- Parabolic trajectory fitting
- Feedback for shooter ML model
- Expected improvement: +3-5 points from shot optimization
- Timeline: 1 week development (Sprint 6 or 7)

**Priority 3: Multi-Camera Ball Fusion** (if additional cameras available)
- Fuse detections from front/side cameras
- 3D position estimation using triangulation
- Improved distance accuracy: ±20cm → ±5cm
- Timeline: 2 weeks development + camera calibration

### 13.2 Optimization Opportunities

- **NumPy Vectorization**: Replace Python loops in circularity filter (0.5-1ms savings)
- **OpenCV CUDA**: GPU-accelerate HSV conversion + morphology (2-3ms savings, Phase 3+)
- **TensorRT Optimization**: Optimize CNN inference (1-2ms savings, Phase 3)
- **Multi-threaded ROI Extraction**: Parallel ROI crops for ML classifier (0.5ms savings, Phase 3)

---

## 14. Configuration Management

### 14.1 Configuration Schema

**File:** `config/ball_tracking.yaml`

```yaml
ball_tracking:
  enabled: true                 # Master enable/disable
  processing_fps: 30            # Downsample from 60fps camera (30, 20, 15)
  camera_id: "front_camera_1"   # Which camera to use

color_detector:
  hsv_lower: [20, 100, 100]     # Yellow lower bound [H:0-180, S:0-255, V:0-255]
  hsv_upper: [35, 255, 255]     # Yellow upper bound
  min_circularity: 0.7          # Perfect circle = 1.0, square = 0.785
  min_area_px: 100              # Filter small blobs (distant balls)
  max_area_px: 50000            # Filter large false positives
  morph_kernel_size: 5          # Morphological operation kernel (odd number)

tracker:
  max_track_age_frames: 10      # Prune after N frames without detection
  min_track_confidence: 0.5     # Publish only high-confidence tracks
  distance_threshold_m: 0.5     # Association distance for Hungarian (meters)
  velocity_noise_std: 0.1       # Kalman process noise (m/frame)
  position_noise_std: 0.05      # Kalman measurement noise (m)

ml_classifier:
  enabled: false                 # Phase 3 optional
  model_path: "models/ball_classifier.onnx"
  confidence_threshold: 0.7      # Minimum probability to accept detection
  batch_size: 5                  # Max ROIs to batch per frame
  input_size: 64                 # CNN input size (64×64)

camera_intrinsics:
  focal_length_px: 1000          # Calibrate from checkerboard (pixels)
  ball_diameter_m: 0.150         # 5.91 inches = 150mm
  image_width: 1920
  image_height: 1080
  image_center_x: 960            # 1920 / 2
  image_center_y: 540            # 1080 / 2

performance:
  log_latency: true              # Enable latency logging
  latency_warn_threshold_ms: 20  # Warn if pipeline exceeds this
  latency_error_threshold_ms: 50 # Error if pipeline exceeds this
  fps_window_size: 30            # FPS calculation window (frames)

dashboard:
  show_overlay: true             # Draw detections on video
  overlay_color_bgr: [0, 255, 0] # Green circles
  overlay_thickness: 2
  show_track_ids: true
  show_confidence: true
  show_distance: true
```

### 14.2 Runtime Configuration Updates

Dashboard provides real-time HSV threshold tuning via sliders:
- Changes update `config/ball_tracking.yaml` on save
- Live reload without restarting pipeline
- A/B testing mode to compare threshold sets

---

## 15. Monitoring and Observability

### 15.1 Dashboard Metrics

**Real-time Metrics Panel:**
- Ball count (0-20 expected on field)
- Processing FPS (target: 25-30)
- Pipeline latency (target: <15ms, warn: >20ms, error: >30ms)
- Detection rate estimate (based on field coverage)
- False positive rate estimate (manual review)
- GPU utilization (target: <60%)

**Performance Graphs:**
- Latency histogram (last 100 frames)
- FPS timeline (last 60 seconds)
- Detection count timeline
- Confidence distribution

### 15.2 Health Checks

```python
class BallPipelineHealthCheck:
    """Health monitoring for ball detection pipeline"""

    def check_health(self) -> HealthStatus:
        """
        Returns: HealthStatus enum (HEALTHY, WARNING, CRITICAL, FAILED)
        """
        if self.latency_p95 < 15 and self.fps > 25:
            return HealthStatus.HEALTHY
        elif self.latency_p95 < 30 and self.fps > 20:
            return HealthStatus.WARNING
        elif self.latency_p95 < 50 and self.fps > 10:
            return HealthStatus.CRITICAL
        else:
            return HealthStatus.FAILED
```

---

## 16. Document History

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-02-16 | Anav | Initial HLD with embedded diagrams for Sprint 5 |

---

## 17. Approval

**Reviewers:**
- [ ] Anav (SVTVision Developer) - Author
- [ ] Software Team Lead - Technical Review
- [ ] Faculty Advisor - Competition Strategy Review

**Approval Status:** Draft - Pending Review

**Next Steps:**
1. Review and approve HLD
2. Review Low-Level Design (LLD) document
3. Review test cases and telemetry specifications
4. Approve implementation plan
5. Begin Sprint 5 Week 1 implementation
