# Ball Detection System - Test Cases v1.0

**Document Owner:** Anav (SVTVision Developer)
**Date:** 2026-02-16
**Status:** Draft for Review
**Target:** FRC 2026 REBUILT Game - Sprint 5 Implementation

---

## 1. Test Strategy Overview

### 1.1 Test Pyramid

```
         /\
        /E2\  End-to-End Field Tests (10% - 20 tests)
       /────\  - Competition field validation
      /      \  - Practice matches
     / Integr \
    /  Tests   \ Integration Tests (30% - 60 tests)
   /────────────\ - Pipeline end-to-end
  /__Unit Tests__\ Unit Tests (60% - 120 tests)
    Component tests  - Detector, Tracker, Classifier
```

### 1.2 Test Coverage Targets

| Component | Target Coverage | Priority |
|-----------|----------------|----------|
| ColorBallDetector | >85% | P0 |
| BallTracker | >80% | P0 |
| BallClassifier | >75% | P1 (Phase 3) |
| BallDetectionPipeline | >70% | P0 |
| Configuration | >90% | P1 |
| NT4 Publisher | >70% | P0 |

### 1.3 Test Execution Schedule

**Sprint 5 Week 1:**
- Day 1-3: Write unit tests alongside implementation
- Day 5: Execute full unit test suite, fix failures

**Sprint 5 Week 2:**
- Day 2-3: Write integration tests
- Day 4: Execute integration tests, field validation
- Day 5: Competition field testing

---

## 2. Unit Tests

### 2.1 ColorBallDetector Tests

**Test File:** `tests/test_ball_detection.py`

#### 2.1.1 Test: detect_single_yellow_ball_synthetic

**Objective:** Verify detector finds single yellow ball in synthetic image

**Test ID:** UT-CD-001
**Priority:** P0
**Type:** Positive Test

```python
def test_detect_single_yellow_ball_synthetic():
    """
    Given: Synthetic 1920×1080 image with single yellow circle
           - Center: (640, 480)
           - Radius: 50 pixels
           - Color: HSV(25, 200, 200) - yellow
    When: ColorBallDetector.detect() is called
    Then: Returns exactly 1 detection
          - Center within 5 pixels of (640, 480)
          - Radius within 5 pixels of 50
          - Confidence >= 0.9 (high circularity)
          - Distance estimated correctly (±20% tolerance)
    """
    # Arrange
    img = np.zeros((1080, 1920, 3), dtype=np.uint8)
    cv2.circle(img, (640, 480), 50, (0, 200, 200), -1)  # Yellow circle
    img_bgr = cv2.cvtColor(img, cv2.COLOR_HSV2BGR)

    config = ColorDetectorConfig(
        hsv_lower=(20, 100, 100),
        hsv_upper=(35, 255, 255),
        min_circularity=0.7
    )
    intrinsics = CameraIntrinsics(focal_length_px=1000, ball_diameter_m=0.150)
    detector = ColorBallDetector(config, intrinsics)

    # Act
    detections = detector.detect(img_bgr, timestamp=123.0)

    # Assert
    assert len(detections) == 1
    det = detections[0]
    assert abs(det.center[0] - 640) < 5
    assert abs(det.center[1] - 480) < 5
    assert abs(det.radius - 50) < 5
    assert det.confidence >= 0.9
    assert 1.0 < det.distance_m < 3.0  # Reasonable range for 50px radius
```

#### 2.1.2 Test: detect_multiple_yellow_balls_synthetic

**Test ID:** UT-CD-002
**Priority:** P0
**Type:** Positive Test

```python
def test_detect_multiple_yellow_balls_synthetic():
    """
    Given: Synthetic image with 3 yellow balls at different positions
    When: ColorBallDetector.detect() is called
    Then: Returns exactly 3 detections
          All detections have confidence >= 0.7
          Detections are sorted by confidence (descending)
    """
    img = create_synthetic_field_with_balls(
        ball_positions=[(320, 240), (960, 540), (1600, 800)],
        ball_radii=[40, 50, 60]
    )

    config = get_test_config()
    detector = ColorBallDetector(config, get_test_intrinsics())

    detections = detector.detect(img, timestamp=123.0)

    assert len(detections) == 3
    for det in detections:
        assert det.confidence >= 0.7

    # Check sorted by confidence
    for i in range(len(detections) - 1):
        assert detections[i].confidence >= detections[i+1].confidence
```

#### 2.1.3 Test: reject_non_circular_shapes

**Test ID:** UT-CD-003
**Priority:** P0
**Type:** Negative Test

```python
def test_reject_non_circular_shapes():
    """
    Given: Synthetic image with yellow rectangle and triangle
    When: ColorBallDetector.detect() with min_circularity=0.7
    Then: Returns 0 detections (non-circular shapes rejected)
    """
    img = np.zeros((1080, 1920, 3), dtype=np.uint8)

    # Yellow rectangle (circularity ~0.785)
    cv2.rectangle(img, (300, 200), (400, 300), (0, 200, 200), -1)

    # Yellow triangle (circularity ~0.6)
    pts = np.array([[800, 400], [900, 400], [850, 300]], np.int32)
    cv2.fillPoly(img, [pts], (0, 200, 200))

    img_bgr = cv2.cvtColor(img, cv2.COLOR_HSV2BGR)

    config = ColorDetectorConfig(
        hsv_lower=(20, 100, 100),
        hsv_upper=(35, 255, 255),
        min_circularity=0.8  # Strict threshold
    )
    detector = ColorBallDetector(config, get_test_intrinsics())

    detections = detector.detect(img_bgr, timestamp=123.0)

    assert len(detections) == 0
```

#### 2.1.4 Test: filter_by_area

**Test ID:** UT-CD-004
**Priority:** P0
**Type:** Edge Case

```python
def test_filter_by_area():
    """
    Given: Synthetic image with 3 yellow circles:
           - Small: radius=3px (area ~28px²) → below min_area_px=100
           - Medium: radius=20px (area ~1257px²) → valid
           - Large: radius=150px (area ~70686px²) → above max_area_px=50000
    When: ColorBallDetector.detect() is called
    Then: Returns only 1 detection (medium ball)
    """
    img = create_synthetic_field_with_balls(
        ball_positions=[(300, 300), (960, 540), (1600, 800)],
        ball_radii=[3, 20, 150]  # Small, Medium, Large
    )

    config = ColorDetectorConfig(
        hsv_lower=(20, 100, 100),
        hsv_upper=(35, 255, 255),
        min_area_px=100,
        max_area_px=50000
    )
    detector = ColorBallDetector(config, get_test_intrinsics())

    detections = detector.detect(img, timestamp=123.0)

    assert len(detections) == 1
    assert 15 < detections[0].radius < 25  # Medium ball
```

#### 2.1.5 Test: distance_estimation_accuracy

**Test ID:** UT-CD-005
**Priority:** P1
**Type:** Functional

```python
def test_distance_estimation_accuracy():
    """
    Given: Known camera intrinsics (focal_length=1000px)
           Known ball diameter (0.150m)
           Ball at known distance (2.0m → radius=37.5px expected)
    When: Detect ball with measured radius
    Then: Estimated distance within ±20% of ground truth
    """
    # Create ball with radius that corresponds to 2.0m distance
    # distance = (ball_diameter * focal_length) / pixel_diameter
    # 2.0 = (0.150 * 1000) / pixel_diameter
    # pixel_diameter = 75px → radius = 37.5px
    expected_radius = 37.5

    img = create_synthetic_ball_at_center(radius=expected_radius)

    intrinsics = CameraIntrinsics(
        focal_length_px=1000.0,
        ball_diameter_m=0.150
    )
    detector = ColorBallDetector(get_test_config(), intrinsics)

    detections = detector.detect(img, timestamp=123.0)

    assert len(detections) == 1
    estimated_distance = detections[0].distance_m

    # Verify within ±20% of 2.0m
    assert 1.6 < estimated_distance < 2.4
```

#### 2.1.6 Test: update_hsv_thresholds_runtime

**Test ID:** UT-CD-006
**Priority:** P1
**Type:** Functional

```python
def test_update_hsv_thresholds_runtime():
    """
    Given: ColorBallDetector with initial HSV thresholds
    When: update_hsv_thresholds() called with new values
    Then: Subsequent detections use new thresholds
          Detections that were found before are no longer found
    """
    img_yellow = create_synthetic_ball_hsv(hsv_color=(25, 200, 200))
    img_orange = create_synthetic_ball_hsv(hsv_color=(15, 200, 200))

    config = ColorDetectorConfig(
        hsv_lower=(20, 100, 100),  # Yellow only
        hsv_upper=(35, 255, 255)
    )
    detector = ColorBallDetector(config, get_test_intrinsics())

    # Initially, detect yellow but not orange
    dets_yellow = detector.detect(img_yellow, timestamp=123.0)
    dets_orange = detector.detect(img_orange, timestamp=124.0)

    assert len(dets_yellow) == 1
    assert len(dets_orange) == 0

    # Update to orange range
    detector.update_hsv_thresholds(lower=(10, 100, 100), upper=(20, 255, 255))

    # Now detect orange but not yellow
    dets_yellow_after = detector.detect(img_yellow, timestamp=125.0)
    dets_orange_after = detector.detect(img_orange, timestamp=126.0)

    assert len(dets_yellow_after) == 0
    assert len(dets_orange_after) == 1
```

#### 2.1.7 Test: invalid_input_handling

**Test ID:** UT-CD-007
**Priority:** P0
**Type:** Negative Test

```python
def test_invalid_input_handling():
    """
    Given: ColorBallDetector instance
    When: detect() called with invalid inputs
    Then: Raises ValueError with descriptive message
    """
    detector = ColorBallDetector(get_test_config(), get_test_intrinsics())

    # Test None frame
    with pytest.raises(ValueError, match="Frame is None or empty"):
        detector.detect(None, timestamp=123.0)

    # Test empty frame
    with pytest.raises(ValueError, match="Frame is None or empty"):
        detector.detect(np.array([]), timestamp=123.0)

    # Test wrong shape (grayscale)
    with pytest.raises(ValueError, match="Frame must be BGR image"):
        detector.detect(np.zeros((1080, 1920), dtype=np.uint8), timestamp=123.0)

    # Test wrong dtype
    with pytest.raises(ValueError, match="Frame must be uint8"):
        detector.detect(np.zeros((1080, 1920, 3), dtype=np.float32), timestamp=123.0)
```

---

### 2.2 BallTracker Tests

**Test File:** `tests/test_ball_tracking.py`

#### 2.2.1 Test: track_maintains_id_across_frames

**Test ID:** UT-BT-001
**Priority:** P0
**Type:** Functional

```python
def test_track_maintains_id_across_frames():
    """
    Given: BallTracker with max_track_age_frames=10
           Detection at (100, 100) in frame 1
           Detection at (110, 105) in frame 2 (small movement)
    When: update() called with both detections sequentially
    Then: Same track ID persisted across frames
          Track confidence remains high (>0.8)
          Velocity estimated correctly (~300 px/sec for 10px in 0.033s)
    """
    config = TrackerConfig(max_track_age_frames=10, distance_threshold_m=0.5)
    tracker = BallTracker(config)

    # Frame 1
    det1 = BallDetection(center=(100, 100), radius=30, confidence=0.9,
                         distance_m=2.0, timestamp=0.0)
    tracks1 = tracker.update([det1], dt=0.033)

    assert len(tracks1) == 1
    track_id = tracks1[0].track_id

    # Frame 2
    det2 = BallDetection(center=(110, 105), radius=30, confidence=0.9,
                         distance_m=2.0, timestamp=0.033)
    tracks2 = tracker.update([det2], dt=0.033)

    assert len(tracks2) == 1
    assert tracks2[0].track_id == track_id  # Same ID
    assert tracks2[0].confidence > 0.8
    assert tracks2[0].frames_since_update == 0

    # Check velocity estimate (~300 px/sec for 10px in 0.033s)
    vx, vy = tracks2[0].velocity
    assert 200 < vx < 400  # Reasonable velocity range
```

#### 2.2.2 Test: track_survives_brief_occlusion

**Test ID:** UT-BT-002
**Priority:** P0
**Type:** Functional

```python
def test_track_survives_brief_occlusion():
    """
    Given: Active track at (100, 100)
    When: No detection for 5 frames (occlusion)
          Detection reappears at predicted position
    Then: Track ID persisted throughout occlusion
          frames_since_update incremented during occlusion
          Track re-confirmed when detection reappears
    """
    tracker = BallTracker(TrackerConfig(max_track_age_frames=10))

    # Frame 1: Initialize track
    det1 = create_test_detection((100, 100))
    tracks1 = tracker.update([det1], dt=0.033)
    track_id = tracks1[0].track_id

    # Frames 2-6: Occlusion (no detections)
    for i in range(5):
        tracks_occluded = tracker.update([], dt=0.033)
        assert len(tracks_occluded) == 1
        assert tracks_occluded[0].track_id == track_id
        assert tracks_occluded[0].frames_since_update == i + 1

    # Frame 7: Detection reappears
    det7 = create_test_detection((115, 100))  # Moved slightly
    tracks7 = tracker.update([det7], dt=0.033)

    assert len(tracks7) == 1
    assert tracks7[0].track_id == track_id  # Same ID
    assert tracks7[0].frames_since_update == 0  # Re-confirmed
```

#### 2.2.3 Test: track_pruned_after_max_age

**Test ID:** UT-BT-003
**Priority:** P0
**Type:** Edge Case

```python
def test_track_pruned_after_max_age():
    """
    Given: Track with max_track_age_frames=10
    When: No detection for 10 frames
    Then: Track is pruned (removed from active_tracks)
    """
    tracker = BallTracker(TrackerConfig(max_track_age_frames=10))

    # Frame 1: Initialize track
    det1 = create_test_detection((100, 100))
    tracker.update([det1], dt=0.033)

    # Frames 2-10: Occlusion (9 frames without detection)
    for i in range(9):
        tracks = tracker.update([], dt=0.033)
        assert len(tracks) == 1  # Still alive

    # Frame 11: 10th frame without detection → prune
    tracks_final = tracker.update([], dt=0.033)
    assert len(tracks_final) == 0  # Track pruned
```

#### 2.2.4 Test: hungarian_assignment_optimal

**Test ID:** UT-BT-004
**Priority:** P1
**Type:** Functional

```python
def test_hungarian_assignment_optimal():
    """
    Given: 2 active tracks at (100, 100) and (200, 200)
           2 new detections at (105, 105) and (205, 205)
    When: update() called with both detections
    Then: Hungarian algorithm assigns:
          Detection (105, 105) → Track at (100, 100)
          Detection (205, 205) → Track at (200, 200)
          (Not the suboptimal cross-assignment)
    """
    tracker = BallTracker(TrackerConfig(distance_threshold_m=0.5))

    # Frame 1: Initialize 2 tracks
    det1 = create_test_detection((100, 100))
    det2 = create_test_detection((200, 200))
    tracks1 = tracker.update([det1, det2], dt=0.033)

    track_id_1 = tracks1[0].track_id
    track_id_2 = tracks1[1].track_id

    # Frame 2: Both balls move slightly
    det3 = create_test_detection((105, 105))
    det4 = create_test_detection((205, 205))
    tracks2 = tracker.update([det3, det4], dt=0.033)

    # Verify assignments (order may vary, but IDs should match positions)
    positions = {t.track_id: t.position for t in tracks2}

    # Track 1 should be near (105, 105)
    assert abs(positions[track_id_1][0] - 105) < 10
    assert abs(positions[track_id_1][1] - 105) < 10

    # Track 2 should be near (205, 205)
    assert abs(positions[track_id_2][0] - 205) < 10
    assert abs(positions[track_id_2][1] - 205) < 10
```

#### 2.2.5 Test: new_track_creation_for_unmatched_detection

**Test ID:** UT-BT-005
**Priority:** P0
**Type:** Functional

```python
def test_new_track_creation_for_unmatched_detection():
    """
    Given: Tracker with 1 active track at (100, 100)
    When: 2 detections at (105, 105) and (500, 500)
          (Second detection is far from existing track)
    Then: First detection matched to existing track
          Second detection spawns new track with new ID
    """
    tracker = BallTracker(TrackerConfig(distance_threshold_m=0.5))

    # Frame 1: Initialize track
    det1 = create_test_detection((100, 100))
    tracks1 = tracker.update([det1], dt=0.033)
    track_id_1 = tracks1[0].track_id

    # Frame 2: Near + far detections
    det2 = create_test_detection((105, 105))  # Near existing track
    det3 = create_test_detection((500, 500))  # Far (new ball appears)
    tracks2 = tracker.update([det2, det3], dt=0.033)

    assert len(tracks2) == 2
    track_ids = [t.track_id for t in tracks2]
    assert track_id_1 in track_ids  # Existing track persisted

    # New track should have different ID
    track_id_2 = [tid for tid in track_ids if tid != track_id_1][0]
    assert track_id_2 != track_id_1
```

#### 2.2.6 Test: get_nearest_track_returns_highest_confidence

**Test ID:** UT-BT-006
**Priority:** P1
**Type:** Functional

```python
def test_get_nearest_track_returns_highest_confidence():
    """
    Given: 3 confirmed tracks with confidences [0.95, 0.7, 0.85]
    When: get_nearest_track() called
    Then: Returns track with confidence=0.95
    """
    tracker = BallTracker(TrackerConfig())

    # Create 3 tracks with different confidences
    for conf in [0.95, 0.7, 0.85]:
        det = create_test_detection((100, 100), confidence=conf)
        tracker.update([det], dt=0.033)
        # Confirm track (3+ frames)
        for _ in range(3):
            tracker.update([det], dt=0.033)

    nearest = tracker.get_nearest_track()

    assert nearest is not None
    assert nearest.confidence == 0.95
```

---

### 2.3 BallClassifier Tests (Phase 3)

**Test File:** `tests/test_ball_classifier.py`

#### 2.3.1 Test: predict_ball_vs_non_ball

**Test ID:** UT-BC-001
**Priority:** P1 (Phase 3)
**Type:** Functional

```python
def test_predict_ball_vs_non_ball():
    """
    Given: Trained CNN classifier
           ROI images: 5 balls + 5 non-balls (yellow tape, etc.)
    When: predict_batch() called with all 10 ROIs
    Then: Ball probabilities >0.7 for balls
          Ball probabilities <0.3 for non-balls
    """
    config = MLClassifierConfig(
        model_path="tests/data/test_model.onnx",
        confidence_threshold=0.7
    )
    classifier = BallClassifier(config)

    ball_rois = load_test_ball_rois(count=5)
    non_ball_rois = load_test_non_ball_rois(count=5)

    all_rois = ball_rois + non_ball_rois
    probs = classifier.predict_batch(all_rois)

    # First 5 (balls) should have high probability
    for i in range(5):
        assert probs[i] > 0.7, f"Ball {i} prob={probs[i]:.2f} (expected >0.7)"

    # Last 5 (non-balls) should have low probability
    for i in range(5, 10):
        assert probs[i] < 0.3, f"Non-ball {i} prob={probs[i]:.2f} (expected <0.3)"
```

#### 2.3.2 Test: batch_inference_speedup

**Test ID:** UT-BC-002
**Priority:** P2 (Phase 3)
**Type:** Performance

```python
def test_batch_inference_speedup():
    """
    Given: 5 ROI images
    When: predict_batch(5 ROIs) vs 5× predict(single ROI)
    Then: Batched inference is >2× faster
    """
    classifier = BallClassifier(get_test_ml_config())
    rois = load_test_ball_rois(count=5)

    # Sequential inference
    start_seq = time.perf_counter()
    for roi in rois:
        classifier.predict(roi)
    time_sequential = time.perf_counter() - start_seq

    # Batched inference
    start_batch = time.perf_counter()
    classifier.predict_batch(rois)
    time_batched = time.perf_counter() - start_batch

    # Batched should be >2× faster
    speedup = time_sequential / time_batched
    assert speedup > 2.0, f"Speedup={speedup:.2f}x (expected >2.0x)"
```

---

### 2.4 BallDetectionPipeline Tests

**Test File:** `tests/test_ball_pipeline.py`

#### 2.4.1 Test: end_to_end_pipeline_flow

**Test ID:** UT-BP-001
**Priority:** P0
**Type:** Integration

```python
def test_end_to_end_pipeline_flow():
    """
    Given: BallDetectionPipeline with color + tracking enabled
           Test frame with 2 yellow balls
    When: process() called
    Then: Returns PipelineResult with:
          - 2 detections
          - 2 tracks (after 3 frames to confirm)
          - Latency <20ms
          - FPS >0
    """
    config = load_test_config()
    pipeline = BallDetectionPipeline(config)

    frame = load_test_frame_with_2_balls()

    # Process 3 frames to confirm tracks
    for i in range(3):
        result = pipeline.process(frame, timestamp=float(i) * 0.033)

    assert len(result.detections) == 2
    assert len(result.tracks) == 2
    assert result.latency_ms < 20
    assert result.fps > 0
    assert result.timestamp == 2 * 0.033
```

#### 2.4.2 Test: latency_measurement_accuracy

**Test ID:** UT-BP-002
**Priority:** P1
**Type:** Functional

```python
def test_latency_measurement_accuracy():
    """
    Given: Pipeline with known processing time (simulated delay)
    When: process() called with delay injected
    Then: Reported latency matches expected delay (±1ms)
    """
    pipeline = BallDetectionPipeline(get_test_config())
    frame = create_empty_test_frame()

    # Inject 10ms delay in color detector
    with patch.object(pipeline.color_detector, 'detect') as mock_detect:
        def detect_with_delay(frame, timestamp):
            time.sleep(0.010)  # 10ms delay
            return []
        mock_detect.side_effect = detect_with_delay

        result = pipeline.process(frame, timestamp=123.0)

        assert 9 < result.latency_ms < 11  # 10ms ±1ms
```

#### 2.4.3 Test: get_latency_stats

**Test ID:** UT-BP-003
**Priority:** P1
**Type:** Functional

```python
def test_get_latency_stats():
    """
    Given: Pipeline with 100 processed frames
           Latencies: 50 frames @10ms, 45 frames @15ms, 5 frames @30ms
    When: get_latency_stats() called
    Then: Returns:
          - mean ≈ 13.25ms
          - median = 12.5ms (average of 50th and 51st samples)
          - p95 = 30ms
          - p99 = 30ms
    """
    pipeline = BallDetectionPipeline(get_test_config())
    frame = create_empty_test_frame()

    # Simulate latencies
    for _ in range(50):
        inject_latency(pipeline, latency_ms=10)
    for _ in range(45):
        inject_latency(pipeline, latency_ms=15)
    for _ in range(5):
        inject_latency(pipeline, latency_ms=30)

    stats = pipeline.get_latency_stats()

    assert 13 < stats['mean'] < 14
    assert 12 < stats['median'] < 13
    assert stats['p95'] > 25  # Should capture high latencies
    assert stats['min'] == 10
    assert stats['max'] == 30
```

---

## 3. Integration Tests

### 3.1 NT4 Publisher Integration

**Test File:** `tests/integration/test_nt4_integration.py`

#### 3.1.1 Test: publish_tracks_to_nt4

**Test ID:** IT-NT4-001
**Priority:** P0
**Type:** Integration

```python
def test_publish_tracks_to_nt4():
    """
    Given: NetworkTables server running
           BallNT4Publisher initialized
           2 confirmed tracks
    When: publish() called
    Then: NT4 topics updated correctly:
          - svt/balls/count = 2
          - svt/balls/nearest/* populated
          - svt/balls/all/* arrays have length 2
          - svt/balls/meta/* metadata updated
    """
    # Setup NT4 server
    nt_inst = NetworkTablesInstance.getDefault()
    nt_inst.startServer()

    publisher = BallNT4Publisher(nt_inst)

    # Create 2 confirmed tracks
    tracks = [
        create_test_track(track_id=1, position=(640, 480), confidence=0.95),
        create_test_track(track_id=2, position=(1280, 720), confidence=0.85)
    ]

    # Publish
    publisher.publish(tracks, latency_ms=12.5, fps=29.8, timestamp=123.456)

    # Verify topics
    table = nt_inst.getTable("svt/balls")

    assert table.getEntry("count").getNumber(0) == 2

    # Nearest ball (highest confidence = track 1)
    assert table.getEntry("nearest/x_px").getNumber(0) == 640
    assert table.getEntry("nearest/y_px").getNumber(0) == 480
    assert table.getEntry("nearest/confidence").getNumber(0) == 0.95

    # All balls arrays
    assert len(table.getEntry("all/track_ids").getNumberArray([])) == 2
    assert len(table.getEntry("all/x_px").getNumberArray([])) == 2

    # Metadata
    assert table.getEntry("meta/latency_ms").getNumber(0) == 12.5
    assert table.getEntry("meta/fps").getNumber(0) == 29.8
```

### 3.2 Dashboard Integration

**Test File:** `tests/integration/test_dashboard_integration.py`

#### 3.2.1 Test: hsv_slider_updates_detector

**Test ID:** IT-DASH-001
**Priority:** P1
**Type:** Integration

```python
def test_hsv_slider_updates_detector():
    """
    Given: Dashboard server running
           ColorBallDetector instance
    When: HSV slider values updated via HTTP POST
    Then: Detector HSV thresholds updated in real-time
          Subsequent detections use new thresholds
    """
    # Setup dashboard server
    app = create_test_dashboard_app()
    client = app.test_client()

    detector = ColorBallDetector(get_test_config(), get_test_intrinsics())

    # Update HSV via dashboard
    response = client.post('/api/ball_tracking/hsv', json={
        'lower': [22, 110, 110],
        'upper': [33, 250, 250]
    })

    assert response.status_code == 200

    # Verify detector updated
    assert tuple(detector.hsv_lower) == (22, 110, 110)
    assert tuple(detector.hsv_upper) == (33, 250, 250)
```

---

## 4. Field Validation Tests

### 4.1 Practice Field Tests

**Test File:** `tests/field/test_practice_field.py`

#### 4.1.1 Test: detect_balls_at_multiple_distances

**Test ID:** FT-DIST-001
**Priority:** P0
**Type:** Field Test

```
Given: Practice field with balls at 0.5m, 1m, 2m, 3m, 5m from robot
When: Robot stationary, pipeline running
Then: All balls detected with:
      - Detection rate >90%
      - Distance accuracy ±30cm
      - Confidence >0.7
      - Latency <15ms (average)
```

**Procedure:**
1. Place 5 balls at measured distances: 0.5m, 1m, 2m, 3m, 5m
2. Position robot camera facing balls
3. Run pipeline for 100 frames (3.3 seconds @ 30fps)
4. Count detections per ball
5. Measure reported distance vs ground truth
6. Log latency per frame

**Success Criteria:**
- [x] Detection rate ≥90% for all balls
- [x] Distance error ≤30cm for distances 0.5-3m
- [x] Distance error ≤50cm for 5m distance
- [x] Average latency <15ms
- [x] P95 latency <20ms

#### 4.1.2 Test: tracking_stability_moving_robot

**Test ID:** FT-TRACK-001
**Priority:** P0
**Type:** Field Test

```
Given: Ball at fixed position on field
When: Robot drives past ball at 1 m/s
Then: Track ID persists throughout robot motion
      Ball position updates smoothly (no jitter)
      Velocity estimate reflects robot motion (~1 m/s)
```

**Procedure:**
1. Place ball at field center
2. Drive robot in straight line past ball (5 meters, 5 seconds)
3. Monitor track ID throughout drive
4. Analyze position updates (should be smooth)
5. Check velocity estimate (should be ~1 m/s opposite robot motion)

**Success Criteria:**
- [x] Track ID unchanged throughout drive
- [x] Position updates smooth (no >50px jumps between frames)
- [x] Velocity estimate within ±50% of expected

#### 4.1.3 Test: occlusion_handling_robot_structure

**Test ID:** FT-OCC-001
**Priority:** P1
**Type:** Field Test

```
Given: Ball partially occluded by robot structure (intake mechanism)
When: Pipeline running with occlusion
Then: Track survives occlusion (<10 frames)
      Track ID persists when ball reappears
      Confidence decays during occlusion, recovers after
```

**Procedure:**
1. Position ball such that robot intake partially occludes it
2. Measure frames with no detection (occlusion period)
3. Verify track persists via predicted state
4. Verify track re-identified when occlusion ends

**Success Criteria:**
- [x] Track survives occlusion ≤10 frames
- [x] Track ID persists after occlusion
- [x] Confidence recovers to >0.7 after re-identification

#### 4.1.4 Test: false_positive_rate_field_elements

**Test ID:** FT-FP-001
**Priority:** P0
**Type:** Field Test

```
Given: Practice field with yellow field tape, yellow team jerseys visible
When: Pipeline running, no actual balls in frame
Then: False positive rate <10% (color-only) or <5% (with ML)
      No tracks confirmed (all rejections within 3 frames)
```

**Procedure:**
1. Position camera toward yellow field markings (no balls)
2. Run pipeline for 300 frames (10 seconds)
3. Count false positive detections
4. Verify no tracks reach CONFIRMED state

**Success Criteria:**
- [x] False positive rate <10% (Phase 1-2)
- [x] False positive rate <5% (Phase 3 with ML)
- [x] No confirmed tracks (all tentative → rejected)

---

### 4.2 Competition Field Tests

**Test File:** `tests/field/test_competition_field.py`

#### 4.2.1 Test: arena_lighting_calibration

**Test ID:** FT-LIGHT-001
**Priority:** P0
**Type:** Field Test

```
Given: Official competition field with arena lighting
When: HSV thresholds calibrated via dashboard
Then: Detection rate >90% under arena lights
      Calibrated thresholds documented
      No re-calibration needed during matches
```

**Procedure:**
1. Capture 50 frames from competition field
2. Tune HSV thresholds using dashboard sliders
3. Validate detection rate across all frames
4. Save calibrated thresholds to config file
5. Test stability over 10 practice matches

**Success Criteria:**
- [x] Detection rate ≥90% after calibration
- [x] Thresholds remain stable across 10 matches
- [x] Calibration documented in competition checklist

#### 4.2.2 Test: autonomous_5_ball_run

**Test ID:** FT-AUTO-001
**Priority:** P0
**Type:** Field Test

```
Given: 5 balls scattered in NEUTRAL ZONE
When: Autonomous period (20 seconds)
      Robot navigates to nearest ball detections
Then: Robot successfully picks up ≥3 balls
      Ball detection enables aggressive AUTO strategy
      No collisions or navigation failures
```

**Procedure:**
1. Place 5 balls randomly in NEUTRAL ZONE
2. Run autonomous routine using ball detections for navigation
3. Count successful pickups
4. Monitor for detection failures causing navigation errors

**Success Criteria:**
- [x] ≥3 balls picked up in 20-second AUTO
- [x] Detection-based navigation works reliably
- [x] No false positives cause incorrect navigation

---

## 5. Performance Tests

### 5.1 Latency Tests

**Test File:** `tests/performance/test_latency.py`

#### 5.1.1 Test: latency_p95_under_load

**Test ID:** PT-LAT-001
**Priority:** P0
**Type:** Performance

```python
def test_latency_p95_under_load():
    """
    Given: Pipeline processing 1000 frames with varying ball counts (0-10)
    When: All frames processed sequentially
    Then: P95 latency <20ms
          P99 latency <30ms
          No latency spikes >50ms
    """
    pipeline = BallDetectionPipeline(load_config())

    latencies = []
    for i in range(1000):
        num_balls = i % 11  # 0-10 balls
        frame = create_test_frame_with_n_balls(num_balls)

        result = pipeline.process(frame, timestamp=float(i) * 0.033)
        latencies.append(result.latency_ms)

    latencies_np = np.array(latencies)

    assert np.percentile(latencies_np, 95) < 20
    assert np.percentile(latencies_np, 99) < 30
    assert np.max(latencies_np) < 50
```

### 5.2 FPS Tests

#### 5.2.1 Test: sustained_30fps_processing

**Test ID:** PT-FPS-001
**Priority:** P0
**Type:** Performance

```python
def test_sustained_30fps_processing():
    """
    Given: Pipeline processing continuous frame stream
    When: 300 frames (10 seconds) processed
    Then: Average FPS ≥28
          No FPS drops below 25
          Frame drops <5%
    """
    pipeline = BallDetectionPipeline(load_config())

    fps_samples = []
    for i in range(300):
        frame = load_test_frame()
        result = pipeline.process(frame, timestamp=float(i) * 0.033)
        fps_samples.append(result.fps)

    avg_fps = np.mean(fps_samples)
    min_fps = np.min(fps_samples)

    assert avg_fps >= 28
    assert min_fps >= 25
```

---

## 6. Test Execution Matrix

| Test ID | Phase | Environment | Automation | Priority |
|---------|-------|-------------|------------|----------|
| UT-CD-001 to UT-CD-007 | Week 1 | Local | pytest | P0 |
| UT-BT-001 to UT-BT-006 | Week 2 | Local | pytest | P0 |
| UT-BC-001 to UT-BC-002 | Phase 3 | Local | pytest | P1 |
| UT-BP-001 to UT-BP-003 | Week 2 | Local | pytest | P0 |
| IT-NT4-001 | Week 2 | Test bench | pytest | P0 |
| IT-DASH-001 | Week 2 | Test bench | pytest | P1 |
| FT-DIST-001 | Week 1 Day 4 | Practice field | Manual | P0 |
| FT-TRACK-001 | Week 2 Day 3 | Practice field | Manual | P0 |
| FT-OCC-001 | Week 2 Day 3 | Practice field | Manual | P1 |
| FT-FP-001 | Week 1 Day 4 | Practice field | Manual | P0 |
| FT-LIGHT-001 | Pre-comp | Competition | Manual | P0 |
| FT-AUTO-001 | Pre-comp | Competition | Manual | P0 |
| PT-LAT-001 | Week 2 Day 4 | Local | pytest | P0 |
| PT-FPS-001 | Week 2 Day 4 | Local | pytest | P0 |

---

## 7. Test Tools and Fixtures

### 7.1 Test Data Generation

```python
# tests/fixtures/synthetic_images.py

def create_synthetic_field_with_balls(
    ball_positions: List[Tuple[int, int]],
    ball_radii: List[int]
) -> np.ndarray:
    """Creates synthetic 1920×1080 image with yellow balls"""
    img = np.zeros((1080, 1920, 3), dtype=np.uint8)
    # Gray background (field carpet)
    img[:, :] = (128, 128, 128)

    for (x, y), radius in zip(ball_positions, ball_radii):
        cv2.circle(img, (x, y), radius, (0, 200, 200), -1)  # Yellow HSV

    return cv2.cvtColor(img, cv2.COLOR_HSV2BGR)
```

### 7.2 Test Configurations

```yaml
# tests/data/test_config.yaml

ball_tracking:
  enabled: true
  processing_fps: 30

color_detector:
  hsv_lower: [20, 100, 100]
  hsv_upper: [35, 255, 255]
  min_circularity: 0.7
  min_area_px: 100
  max_area_px: 50000

tracker:
  max_track_age_frames: 10
  min_track_confidence: 0.5
  distance_threshold_m: 0.5

camera_intrinsics:
  focal_length_px: 1000
  ball_diameter_m: 0.150
```

---

## 8. Document History

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-02-16 | Anav | Initial test cases for Sprint 5 |

---

**Next Document:** [Ball_Detection_Telemetry_v1.0.md](Ball_Detection_Telemetry_v1.0.md)
