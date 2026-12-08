# Ball Detection System - Sprint 5 Implementation

Object detection system for yellow FUEL balls in FRC 2026 REBUILT game.

## Overview

This system implements a hybrid ball detection approach:
- **Phase 1**: HSV color-based detection (CPU-only, 5-10ms)
- **Phase 2**: Kalman filter multi-frame tracking (1-2ms)
- **Phase 3**: Optional ML confirmation (3-5ms GPU) - *To be implemented*

**Performance Targets:**
- Latency: <15ms (P95 <20ms)
- Detection Rate: >90%
- Processing: 30 fps sustained
- GPU Usage: 5-10ms (preserves headroom)

## Directory Structure

```
object_detection/
├── docs/                          # Design documentation
│   ├── Ball_Detection_HLD_v1.0.md
│   ├── Ball_Detection_LLD_v1.0.md
│   ├── Ball_Detection_Test_Cases_v1.0.md
│   └── Ball_Detection_Telemetry_v1.0.md
├── svtvision/
│   └── ball_tracking/             # Core implementation
│       ├── __init__.py
│       ├── ball_pipeline.py       # Main orchestrator
│       ├── color_detector.py      # HSV-based detection
│       ├── tracker.py             # Kalman filter tracking
│       ├── utils.py               # Data models
│       └── config_loader.py       # Configuration management
├── config/
│   └── ball_tracking.yaml         # Detection parameters
├── tests/                         # Unit tests
│   ├── __init__.py
│   └── test_color_detector.py
├── scripts/                       # Deployment scripts
│   └── test_ball_detection.py    # Test harness
├── requirements.txt               # Python dependencies
└── README.md                      # This file
```

## Installation

### Prerequisites

- Python 3.8+
- pip

### Install Dependencies

```bash
cd object_detection
pip install -r requirements.txt
```

### Dependencies Installed:
- `numpy>=1.21.0` - Array operations
- `opencv-python>=4.5.0` - Computer vision
- `scipy>=1.7.0` - Hungarian algorithm
- `filterpy>=1.4.5` - Kalman filtering
- `pyyaml>=5.4.0` - Configuration parsing
- `pytest>=7.0.0` - Testing framework

## Configuration

Edit `config/ball_tracking.yaml` to adjust detection parameters:

### Key Parameters:

```yaml
color_detector:
  hsv_lower: [20, 100, 100]     # Yellow lower bound (tune for arena lighting)
  hsv_upper: [35, 255, 255]     # Yellow upper bound
  min_circularity: 0.7          # Circle filter (1.0 = perfect circle)

tracker:
  max_track_age_frames: 10      # Occlusion tolerance (frames)
  distance_threshold_px: 100    # Association distance (pixels)

camera_intrinsics:
  focal_length_px: 1000.0       # MUST calibrate with checkerboard
  ball_diameter_m: 0.150        # 5.91 inches = 150mm
```

## Testing

### Quick Test (Synthetic Data)

Test the pipeline without hardware:

```bash
cd scripts
python test_ball_detection.py
```

Expected output:
```
============================================================
Ball Detection System Test
============================================================

1. Loading configuration from: ../config/ball_tracking.yaml
   ✓ Configuration loaded successfully

2. Initializing ball detection pipeline
   ✓ Pipeline initialized successfully

3. Processing test frames with synthetic balls
------------------------------------------------------------

Frame 1/30:
  Detections: 3
  Tracks:     3 total, 0 confirmed
  Latency:    8.5 ms
  FPS:        0.0
  Nearest:    ID=0, pos=(640, 480), conf=0.95

...

============================================================
Pipeline Performance Statistics
============================================================
Latency (ms):
  Mean:   12.34
  P95:    15.67

Target Performance:
  Latency P95:  <20ms  ✓ PASS
  Latency Mean: <15ms  ✓ PASS
```

### Unit Tests

Run the full test suite:

```bash
cd tests
pytest test_color_detector.py -v
```

Expected output:
```
test_color_detector.py::TestColorBallDetector::test_detect_single_ball PASSED
test_color_detector.py::TestColorBallDetector::test_detect_multiple_balls PASSED
test_color_detector.py::TestColorBallDetector::test_reject_non_circular PASSED
test_color_detector.py::TestColorBallDetector::test_filter_by_area PASSED
test_color_detector.py::TestColorBallDetector::test_invalid_input PASSED
test_color_detector.py::TestColorBallDetector::test_update_hsv_thresholds PASSED
```

### Coverage Report

```bash
pytest tests/ --cov=svtvision/ball_tracking --cov-report=term-missing
```

## Usage Example

### Basic Detection

```python
from svtvision.ball_tracking import BallDetectionPipeline
from svtvision.ball_tracking.config_loader import BallTrackingConfig
import cv2
import time

# Load configuration
config = BallTrackingConfig.from_yaml('config/ball_tracking.yaml')

# Initialize pipeline
pipeline = BallDetectionPipeline(config)

# Process frame
frame = cv2.imread('field_image.jpg')
result = pipeline.process(frame, timestamp=time.monotonic())

# Access detections
print(f"Found {len(result.detections)} balls")
print(f"Latency: {result.latency_ms:.1f}ms")
print(f"FPS: {result.fps:.1f}")

# Access tracks
for track in result.tracks:
    if track.is_confirmed():
        x, y = track.position
        print(f"Track {track.track_id}: pos=({x:.0f}, {y:.0f}), conf={track.confidence:.2f}")
```

### Real-time Processing

```python
# Simulated camera loop
cap = cv2.VideoCapture(0)  # Or camera device ID

while True:
    ret, frame = cap.read()
    if not ret:
        break

    timestamp = time.monotonic()
    result = pipeline.process(frame, timestamp)

    # Visualize detections
    output = pipeline.draw_detections(frame, result.tracks)
    cv2.imshow('Ball Detection', output)

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()
```

## Field Calibration

### Step 1: Camera Intrinsics Calibration

Use checkerboard pattern to calibrate focal length:

```bash
# TODO: Implement calibration script
# python scripts/calibrate_camera.py --checkerboard 9x6 --square_size 25mm
```

Update `camera_intrinsics.focal_length_px` in `config/ball_tracking.yaml`.

### Step 2: HSV Threshold Tuning

On practice field under arena lighting:

1. Capture test images with balls
2. Adjust `hsv_lower` and `hsv_upper` in config
3. Run `test_ball_detection.py` to validate
4. Iterate until detection rate >90%

**Tuning Tips:**
- **Too many false positives**: Increase `min_circularity` (e.g., 0.75-0.8)
- **Missing balls**: Widen HSV range or lower `min_circularity`
- **Lighting changes**: Adjust V (Value) range in HSV thresholds

## Performance Monitoring

### Latency Statistics

```python
stats = pipeline.get_latency_stats()
print(f"Latency P95: {stats['p95']:.1f}ms")
print(f"Latency Mean: {stats['mean']:.1f}ms")
```

### Health Checks

- **Latency P95 > 20ms**: Performance degradation, check GPU usage
- **FPS < 25**: Processing too slow, reduce resolution or disable ML
- **Detection rate < 80%**: Re-calibrate HSV thresholds

## Troubleshooting

### Issue: No balls detected

**Possible Causes:**
1. HSV thresholds incorrect for lighting conditions
   - **Fix**: Re-calibrate using field images
2. `min_circularity` too strict
   - **Fix**: Lower to 0.6-0.7 in config
3. Balls too small (distant) or too large (close)
   - **Fix**: Adjust `min_area_px` / `max_area_px`

### Issue: High false positive rate

**Possible Causes:**
1. Yellow field markings/tape detected
   - **Fix**: Increase `min_circularity` to 0.75+
   - **Fix**: Enable ML classifier (Phase 3)
2. Lighting artifacts
   - **Fix**: Narrow HSV S (Saturation) range

### Issue: Latency > 20ms

**Possible Causes:**
1. Frame resolution too high
   - **Fix**: Downsample to 1280×720 before processing
2. Too many detections
   - **Fix**: Limit max detections processed
3. ML classifier enabled (Phase 3)
   - **Fix**: Disable in config if not needed

## Development

### Adding New Features

1. Create feature branch: `git checkout -b feature/your-feature`
2. Implement changes in `svtvision/ball_tracking/`
3. Add tests in `tests/`
4. Update documentation
5. Run tests: `pytest tests/ -v`
6. Commit and create PR

### Code Style

- Follow PEP 8
- Use type hints
- Add docstrings (Google style)
- Keep functions <50 lines

## Next Steps

### Sprint 5 Week 1 ✅
- [x] Implement ColorBallDetector
- [x] Configuration management
- [x] Unit tests
- [x] Test harness

### Sprint 5 Week 2 ✅
- [x] Implement BallTracker with Kalman filter
- [x] Integration with pipeline
- [ ] Field validation (requires practice robot)
- [ ] NT4 publisher (requires NetworkTables setup)

### Post-Sprint 5 (Phase 3)
- [ ] ML Classifier implementation
- [ ] Training data collection tool
- [ ] CNN training script
- [ ] ONNX export and deployment

## References

- [High-Level Design](docs/Ball_Detection_HLD_v1.0.md)
- [Low-Level Design](docs/Ball_Detection_LLD_v1.0.md)
- [Test Cases](docs/Ball_Detection_Test_Cases_v1.0.md)
- [Telemetry Specification](docs/Ball_Detection_Telemetry_v1.0.md)

## License

FRC Team #9202 SVTechno - Internal Use Only

## Contact

- **Developer**: Anav (SVTVision Developer)
- **Sprint**: 5 - Ball Tracking
- **Target**: FRC 2026 REBUILT Game
