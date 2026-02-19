# SVTechno FRC2026 Technical Reference v1.0

**Team:** SVTechno #9202
**Purpose:** Low-level technical specifications and implementation details
**Audience:** Software developers and system integrators

---

## Table of Contents

1. [Network Communication (NT4)](#network-communication-nt4)
2. [USB Topology](#usb-topology)
3. [CAN Network Architecture](#can-network-architecture)
4. [Safety Architecture Details](#safety-architecture-details)
5. [Development Sprint Plan](#development-sprint-plan)
6. [Technology Stack](#technology-stack)
7. [Performance Requirements](#performance-requirements)
8. [Archive Directory Reference](#archive-directory-reference)

---

## Network Communication (NT4)

### MS-R1 → roboRIO Topics

#### Drive Commands (ChassisSpeeds Only)
```
svt/drive/vx_mps          [double]  Forward/back velocity (m/s), field-relative
svt/drive/vy_mps          [double]  Strafe velocity (m/s), field-relative
svt/drive/omega_rps       [double]  Rotation rate (rad/s), CCW positive
```

#### Vision Measurements
```
svt/vision/pose_x_m       [double]  Estimated field X position (meters)
svt/vision/pose_y_m       [double]  Estimated field Y position (meters)
svt/vision/pose_theta_rad [double]  Estimated field heading (radians)
svt/vision/confidence     [double]  Pose confidence score [0.0-1.0]
svt/vision/latency_ms     [double]  Total processing latency (ms)
svt/vision/num_tags       [int]     Number of tags detected
```

#### Shooter Setpoints
```
svt/shooter/target_rpm_1     [double]  Shooter motor 1 target RPM
svt/shooter/target_rpm_2     [double]  Shooter motor 2 target RPM
svt/hood/target_pos          [double]  Hood angle setpoint (units TBD)
svt/turret/target_angle_deg  [double]  Turret rotation setpoint (degrees)
svt/shooter/model_conf       [double]  NN model confidence [0.0-1.0]
```

#### High-Level Intents
```
svt/intent/enable_assist  [boolean]  Enable autonomous assist in teleop
svt/intent/fire_request   [boolean]  Request shot execution
svt/intent/abort          [boolean]  Emergency abort automation
```

#### System Health & Meta
```
svt/meta/timestamp_ms     [long]     Command generation timestamp (ms)
svt/meta/latency_ms       [double]   Total processing latency (ms)
svt/meta/health_ok        [boolean]  Overall system health flag
svt/health/cameras_ok     [boolean]  All cameras operational
svt/health/gimbals_ok     [boolean]  All gimbals responding
svt/health/nt_ok          [boolean]  NT4 connection healthy
svt/health/gpu_ok         [boolean]  GPU within thermal limits
```

### roboRIO → MS-R1 Topics

#### Robot State
```
rio/state/enabled         [boolean]  Robot enabled status
rio/state/mode            [string]   "Disabled" | "Auto" | "Teleop" | "Test"
rio/state/match_time_s    [double]   Remaining match time (seconds)
rio/state/alliance        [string]   "Red" | "Blue" | "Unknown"
```

#### Odometry & Pose
```
rio/pose/x_m              [double]   Current field X position (meters)
rio/pose/y_m              [double]   Current field Y position (meters)
rio/pose/theta_rad        [double]   Current heading (radians)
rio/pose/vx_mps           [double]   Current X velocity (m/s)
rio/pose/vy_mps           [double]   Current Y velocity (m/s)
rio/pose/omega_rps        [double]   Current angular velocity (rad/s)
```

#### Shooter Feedback
```
rio/shooter/rpm_1         [double]   Actual shooter motor 1 RPM
rio/shooter/rpm_2         [double]   Actual shooter motor 2 RPM
rio/shooter/ready         [boolean]  Ready to fire (on target)
rio/turret/angle_deg      [double]   Actual turret angle (degrees)
rio/hood/pos              [double]   Actual hood position
```

#### Applied Command Echo
```
rio/applied/drive_source  [string]   "Driver" | "Vision" | "Safety"
rio/applied/vx_mps        [double]   Actually applied vx
rio/applied/vy_mps        [double]   Actually applied vy
rio/applied/omega_rps     [double]   Actually applied omega
```

#### Safety & Faults
```
rio/safety/faults         [string[]] Array of active fault descriptions
rio/safety/brownout       [boolean]  Brownout condition detected
rio/safety/estop          [boolean]  Emergency stop active
```

---

## USB Topology (MS-R1)

### Direct USB 3.x Connections (High Bandwidth)

**Must connect directly to native MS-R1 USB 3.0/3.1 ports:**

| Device | Port Type | Bandwidth | Notes |
|--------|-----------|-----------|-------|
| AR0234 Camera - Front #1 (Ball) | USB 3.0 | ~300 Mbps | Short cable, strain relief |
| AR0234 Camera - Front #2 (Tag) | USB 3.0 | ~300 Mbps | Short cable, strain relief |
| AR0234 Camera - Back (Tag) | USB 3.0 | ~300 Mbps | Short cable, strain relief |

**Critical Guidelines:**
- Use high-quality USB 3.0 cables (6 ft max length)
- Secure with strain relief to prevent disconnection
- Avoid sharing high-bandwidth cameras on a hub
- Label each cable with camera ID

### Powered USB Hub (Lower Speed Devices)

**Connected to industrial powered USB hub, then to MS-R1:**

| Device | Interface | Bandwidth | Notes |
|--------|-----------|-----------|-------|
| Gimbal #1 | USB Serial (UART) | <1 Mbps | ESP32 gimbal controller |
| Gimbal #2 | USB Serial (UART) | <1 Mbps | ESP32 gimbal controller |
| Gimbal #3 | USB Serial (UART) | <1 Mbps | ESP32 gimbal controller |
| ICM-42688 IMU | USB-I2C Bridge | <100 Kbps | High-accuracy base IMU |

**Hub Requirements:**
- **Powered**: Must provide sufficient current margin (>2A total)
- **Industrial**: Vibration-resistant, secure mounting
- **USB 2.0 sufficient**: Lower speed devices
- **Cable routing**: Separate from high-current motor wiring

### USB Enumeration Strategy

**Device Naming Convention:**
```python
# Camera mapping (by serial number or USB path)
/dev/v4l/by-path/platform-xhci-hcd.0-usb-0:2:1.0-video-index0  → FRONT_BALL_CAM
/dev/v4l/by-path/platform-xhci-hcd.0-usb-0:3:1.0-video-index0  → FRONT_TAG_CAM
/dev/v4l/by-path/platform-xhci-hcd.0-usb-0:4:1.0-video-index0  → BACK_TAG_CAM

# Gimbal mapping (by serial number)
/dev/ttyUSB0 (SN: GIMBAL_001) → GIMBAL_FRONT_LEFT
/dev/ttyUSB1 (SN: GIMBAL_002) → GIMBAL_FRONT_RIGHT
/dev/ttyUSB2 (SN: GIMBAL_003) → GIMBAL_BACK
```

**Bring-Up Checklist:**
1. ✅ All cameras enumerate consistently after reboot
2. ✅ Powered hub shows stable device mapping
3. ✅ Gimbals report telemetry reliably
4. ✅ ICM-42688 stream stable with timestamp integrity
5. ✅ No dropped frames under full load test

---

## CAN Network Architecture

### CANivore CAN FD Bus

**Topology:**
```
roboRIO USB
    │
    └─ CANivore (CAN FD)
         │
         ├─ Kraken Motor (ID 1) - Front-Left Drive
         ├─ Kraken Motor (ID 2) - Front-Right Drive
         ├─ Kraken Motor (ID 3) - Back-Left Drive
         ├─ Kraken Motor (ID 4) - Back-Right Drive
         ├─ CANcoder (ID 10) - Front-Left
         ├─ CANcoder (ID 11) - Front-Right
         ├─ CANcoder (ID 12) - Back-Left
         ├─ CANcoder (ID 13) - Back-Right
         └─ Pigeon2 IMU (ID 20)
```

### CAN Device Configuration

| Device Type | CAN ID | Name | Update Rate | Notes |
|-------------|--------|------|-------------|-------|
| Kraken | 1 | FL_DRIVE | 100 Hz | Phoenix Pro config |
| Kraken | 2 | FR_DRIVE | 100 Hz | Phoenix Pro config |
| Kraken | 3 | BL_DRIVE | 100 Hz | Phoenix Pro config |
| Kraken | 4 | BR_DRIVE | 100 Hz | Phoenix Pro config |
| CANcoder | 10 | FL_ENCODER | 100 Hz | Absolute position |
| CANcoder | 11 | FR_ENCODER | 100 Hz | Absolute position |
| CANcoder | 12 | BL_ENCODER | 100 Hz | Absolute position |
| CANcoder | 13 | BR_ENCODER | 100 Hz | Absolute position |
| Pigeon2 | 20 | DRIVETRAIN_IMU | 100 Hz | Yaw for field-relative |

**Bus Termination:**
- 120Ω termination resistors at both ends of CAN trunk
- Phoenix Tuner to verify termination impedance
- Monitor CAN utilization (<80% recommended)

### PWM Connections (roboRIO Direct)

| Channel | Device | Type | Notes |
|---------|--------|------|-------|
| PWM 0 | Hood Servo | Linear servo | Range calibration required |

---

## Safety Architecture Details

### Command Acceptance Pipeline (roboRIO)

```
Incoming NT4 Command
        │
        ▼
┌────────────────────┐
│  1. Timestamp Check │  → Reject if (now - timestamp) > 100ms
└────────┬───────────┘
         ▼
┌────────────────────┐
│  2. Health Check    │  → Reject if svt/meta/health_ok == false
└────────┬───────────┘
         ▼
┌────────────────────┐
│  3. Mode Validation │  → Reject Auto commands if not in Auto mode
└────────┬───────────┘
         ▼
┌────────────────────┐
│  4. Range Clamp     │  → Clamp vx/vy/omega to safe maximums
└────────┬───────────┘
         ▼
┌────────────────────┐
│  5. Driver Override │  → Check joystick magnitude > threshold
└────────┬───────────┘
         │
    ┌───┴────┐
    │        │
    ▼        ▼
  Driver   Vision
  Wins     Applied
```

### Acceptance Gate Parameters

```java
// roboRIO Configuration
public static final double MAX_STALE_COMMAND_MS = 100.0;  // Reject after 100ms
public static final double MAX_VX_MPS = 4.5;               // Max forward speed
public static final double MAX_VY_MPS = 4.5;               // Max strafe speed
public static final double MAX_OMEGA_RPS = 3.0 * Math.PI;  // Max rotation rate
public static final double DRIVER_OVERRIDE_THRESHOLD = 0.1; // Joystick deadband
```

### Failsafe State Machine

```
Normal Operation
       │
       ├─ MS-R1 Failure Detected
       │    └─→ Disable vision fusion, driver control only
       │
       ├─ Camera Loss Detected
       │    └─→ Reject vision measurements, odometry-only
       │
       ├─ NT4 Link Loss Detected
       │    └─→ Ignore stale commands, driver control only
       │
       ├─ NN Low Confidence (<0.5)
       │    └─→ Fallback to LUT for shooter setpoints
       │
       └─ Brownout Detected
            └─→ Reduce current limits, disable non-critical systems
```

### Health Monitoring

**MS-R1 Health Criteria:**
```python
# SVTVision health checks
health_ok = (
    all_cameras_fps > 25.0 and
    all_gimbals_heartbeat < 1.0 and  # Last response <1s ago
    nt4_latency < 50.0 and           # NT4 round-trip <50ms
    gpu_temp < 80.0 and              # GPU temp <80°C
    no_critical_errors
)
```

**roboRIO Health Criteria:**
```java
// roboRIO health checks
boolean healthOk = (
    canUtilization < 0.8 &&          // CAN bus <80%
    !brownoutDetected &&             // No brownout condition
    swerveModulesResponding &&       // All modules alive
    driverStationConnected           // DS link active
);
```

---

## Development Sprint Plan

### Phase 1: SVTVision Core Platform (Weeks 1-4)

#### Sprint 1 - Architecture Skeleton (Weeks 1-2)
**Implementation Tasks:**
1. Create modular Python project structure
   - `svtvision/camera_manager/` - USB discovery, capture, health
   - `svtvision/apriltag_pipeline/` - Tag detection module
   - `svtvision/ball_tracking/` - Ball detection module
   - `svtvision/gimbal_controller/` - Gimbal control interface
   - `svtvision/path_manager/` - PathPlanner integration
   - `svtvision/nt_interface/` - NetworkTables wrapper
   - `svtvision/health_monitor/` - System health aggregation
   - `svtvision/dashboard_server/` - Flask/FastAPI web backend

2. Unified logging system
   - Python `logging` with structured JSON output
   - Per-module log levels (DEBUG for development)
   - Timestamp all events with monotonic clock
   - Log rotation (max 10 files × 100MB)

3. YAML-based configuration
   - `config/cameras.yaml` - Camera calibrations
   - `config/network.yaml` - NT4 server, IP addresses
   - `config/pipelines.yaml` - Detection thresholds
   - `config/gimbals.yaml` - Gimbal PID tuning

4. Thread separation
   - Main thread: initialization and coordination
   - Capture threads: one per camera (real-time priority)
   - Processing threads: pipeline workers
   - Control thread: gimbal commands
   - Dashboard thread: web server
   - NT4 thread: network communication

**Deliverable:** SVTVision boots clean, web UI operational at `http://localhost:5000`, NT4 connection to roboRIO live

#### Sprint 2 - Camera Manager & Time System (Weeks 3-4)
**Implementation Tasks:**
1. USB device discovery with stable enumeration
2. Frame timestamping (monotonic time, latency measurement)
3. FPS monitoring and frame drop detection
4. Auto-reconnect logic for USB disconnects
5. Camera configuration profiles (exposure, gain, resolution)

**Deliverable:** Stable 30-60 FPS capture with accurate latency reporting

### Phase 2: Perception Systems (Weeks 5-10)

#### Sprint 3 - AprilTag Pipeline (Weeks 5-6)
- CUDA-accelerated AprilTag detection
- Pose estimation with multi-tag fusion
- Confidence scoring and uncertainty estimation

#### Sprint 4 - Gimbal Control (Weeks 7-8)
- USB serial interface to ESP32 gimbals
- PID tuning with IMU feedback
- Scan, lock-on, and tracking modes

#### Sprint 5 - Ball Tracking (Weeks 9-10)
- Ball segmentation (color/ML-based)
- Kalman filtering for smooth tracking
- Velocity and trajectory estimation

### Phase 3: Arcade Integration (Weeks 11-14)

#### Sprint 6 - NT4 + Arcade Integration (Weeks 11-12)
- ChassisSpeeds publishing to arcade drive
- Arbitration logic implementation
- Driver override validation

#### Sprint 7 - PathPlanner + Vision Drive (Weeks 13-14)
- Load real PathPlanner paths
- Tag-corrected path following
- Full autonomous validation on arcade platform

### Phase 4: Shooter & Intake (Weeks 15-18)

#### Sprint 8 - Shooter Hardware Integration (Weeks 15-16)
- Shooter velocity tuning on roboRIO
- Shot data logging on MS-R1
- NN model inference integration

#### Sprint 9 - Intake Integration (Weeks 17-18)
- Intake control and jam detection
- Full pickup → feed → shoot flow

### Phase 5: Swerve Integration (Weeks 19-20)

#### Sprint 10 - Phoenix Pro Swerve
- Replace arcade subsystem with swerve
- Kraken + CANcoder configuration
- Full holonomic drive with SVTVision control

### Phase 6: Competition Hardening (Weeks 21-22)

**Stress Testing:**
- NT packet drop simulation
- MS-R1 reboot recovery
- USB disconnect handling
- GPU thermal overload
- Gimbal failure scenarios
- Brownout simulation
- CAN utilization stress

**Deliverable:** Configuration freeze, documented recovery behaviors

---

## Technology Stack

### MS-R1 (SVTVision)

**Core:**
- **Python**: 3.10+ (with type hints)
- **OS**: Ubuntu 22.04 LTS or Jetson Linux

**Vision & Perception:**
- **OpenCV**: 4.8+ (CUDA-enabled build)
- **AprilTag**: `pupil-apriltags` or `dt-apriltags` (CUDA wrapper)
- **NumPy**: Array operations and transformations

**Machine Learning:**
- **PyTorch**: 2.0+ (CUDA 11.8+) for NN shot model
- **TensorRT**: Optional inference optimization

**Communication:**
- **pynetworktables**: 2024.0+ (NT4 support)
- **Flask** or **FastAPI**: Web dashboard backend
- **SocketIO**: Real-time dashboard updates

**Hardware Interfaces:**
- **PySerial**: USB serial for gimbals
- **smbus2** or **py-i2c**: ICM-42688 IMU interface
- **v4l2**: Camera capture (OpenCV wrapper)

**Utilities:**
- **PyYAML**: Configuration file parsing
- **structlog**: Structured logging
- **asyncio**: Asynchronous I/O for web server

### roboRIO

**Core:**
- **Java**: 17 (WPILib 2026 requirement)
- **WPILib**: 2026.1.1+
- **Gradle**: Build system

**Motor Control:**
- **Phoenix Pro**: 2026 release (CTRE)
- **REVLib**: For any REV Robotics devices

**Communication:**
- **NetworkTables**: 4.0 (built into WPILib)

**Utilities:**
- **WPILib Telemetry**: DataLogManager
- **WPILib Commands**: Command-based framework

### Development Tools

- **Version Control**: Git + GitHub
- **IDEs**: VS Code (Python), IntelliJ IDEA (Java)
- **Simulation**: WPILib simulation for roboRIO
- **Documentation**: MkDocs Material theme
- **Testing**: pytest (Python), JUnit (Java)

---

## Performance Requirements

### Latency Targets

| Component | Target | Maximum | Notes |
|-----------|--------|---------|-------|
| Camera capture → AprilTag | <30ms | 50ms | GPU-accelerated |
| AprilTag → NT4 publish | <5ms | 10ms | Network overhead |
| NT4 → roboRIO receive | <10ms | 20ms | Network latency |
| **Total vision latency** | **<45ms** | **80ms** | Capture to actuation |
| Driver override response | <10ms | 20ms | Critical safety |
| Gimbal control loop | 20ms (50Hz) | 33ms | Smooth motion |

### Throughput Targets

| System | Target | Notes |
|--------|--------|-------|
| Camera FPS | 30-60 FPS | Per camera, sustained |
| AprilTag detection rate | 30 Hz | Multi-camera fusion |
| NT4 update rate | 50 Hz | Drive commands |
| roboRIO control loop | 50 Hz | Phoenix Pro default |

### Resource Limits

| Resource | Limit | Notes |
|----------|-------|-------|
| MS-R1 GPU usage | <80% | Thermal headroom |
| MS-R1 CPU usage | <70% | Non-GPU threads |
| roboRIO CAN utilization | <80% | Bus congestion |
| Network bandwidth | <10 Mbps | NT4 + dashboard |

---

## Archive Directory Reference

### `ARCHIVE-DONT READ/`

This directory contains **completed proof-of-concept code** from earlier development phases. These projects validated hardware and algorithms but are **not part of the production system**.

#### `April_tag_gimbal_tracking/`
**Status:** ✅ Proof of concept completed

**Contents:**
- Standalone Python project for AprilTag detection
- Validated 1200p/50fps capture and processing
- Environment mapping via gimbal pan scanning
- Web GUI with circular radar visualization
- Rotation compensation algorithms

**Key Files:**
- `app.py` - Flask web server with SocketIO
- `apriltag_detect.py` - Detection pipeline
- `mapping.py` - Environment map builder
- `protocol.py` - Gimbal serial protocol

**Learnings Integrated:**
- USB camera enumeration strategies
- AprilTag detection parameter tuning
- Gimbal control protocol (now in firmware)
- Web dashboard architecture

#### `gimble_conrol/` (note: typo in name)
**Status:** ✅ Hardware validated, protocol finalized

**Contents:**
- ESP32 firmware for Waveshare pan-tilt gimbals
- Custom binary protocol over UART (921600 baud)
- OTA firmware update system (A/B partition)
- IMU integration (QMI8658C + AK09918C)
- Python tools for testing and flashing

**Key Files:**
- `pan_tilt_serial_project/pan_tilt_serial_project.ino` - Main firmware
- `pan_tilt_serial_project/backend/protocol.py` - Protocol implementation
- `SERIAL_PAN_TILT_SPEC.md` - Binary protocol specification

**Learnings Integrated:**
- Gimbal control commands and responses
- IMU data format and rates
- OTA update procedure for field updates
- Serial communication error handling

#### `docs/`
**Status:** Superseded by formal specs in `2025-2026/`

**Contents:**
- Earlier MkDocs-based documentation
- Drive, Vision, Auton/Navigation goals
- Proof-of-concept tracking

**Replacement:**
- See `2025-2026/` directory for canonical specifications
- All formal architecture now in versioned markdown files

---

## Configuration File Templates

### `config/cameras.yaml`
```yaml
cameras:
  front_ball:
    device: /dev/v4l/by-path/platform-xhci-hcd.0-usb-0:2:1.0-video-index0
    resolution: [1920, 1080]
    fps: 60
    exposure: auto
    calibration_file: calibrations/front_ball_calib.json

  front_tag:
    device: /dev/v4l/by-path/platform-xhci-hcd.0-usb-0:3:1.0-video-index0
    resolution: [1920, 1200]
    fps: 50
    exposure: auto
    calibration_file: calibrations/front_tag_calib.json

  back_tag:
    device: /dev/v4l/by-path/platform-xhci-hcd.0-usb-0:4:1.0-video-index0
    resolution: [1920, 1200]
    fps: 50
    exposure: auto
    calibration_file: calibrations/back_tag_calib.json
```

### `config/network.yaml`
```yaml
networktables:
  server: roboRIO-9202-FRC.local
  port: 5810
  identity: SVTVision

dashboard:
  host: 0.0.0.0
  port: 5000
  debug: false
```

### `config/gimbals.yaml`
```yaml
gimbals:
  front_left:
    serial_number: GIMBAL_001
    port: /dev/ttyUSB0
    baud: 921600
    pan_limits: [-180, 180]
    tilt_limits: [-30, 90]

  front_right:
    serial_number: GIMBAL_002
    port: /dev/ttyUSB1
    baud: 921600
    pan_limits: [-180, 180]
    tilt_limits: [-30, 90]

  back:
    serial_number: GIMBAL_003
    port: /dev/ttyUSB2
    baud: 921600
    pan_limits: [-180, 180]
    tilt_limits: [-30, 90]
```

---

**Document Version**: 1.0
**Last Updated**: February 2026
**Status**: Approved Baseline
**Related Documents**: `SVTechno_FRC2026_System_Overview_v1.0.md`, `SVTechno_FRC2026_Data_Flow_Diagrams_v1.0.md`
