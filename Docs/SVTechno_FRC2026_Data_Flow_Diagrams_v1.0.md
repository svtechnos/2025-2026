# SVTechno FRC2026 Data Flow Diagrams v1.0

**Team:** SVTechno #9202
**Purpose:** Visual representation of system data flow and control logic
**Audience:** All team members and stakeholders

---

## Table of Contents

1. [Complete System Data Flow](#complete-system-data-flow)
2. [Autonomy Control Flow](#autonomy-control-flow)
3. [Shooter Optimization Flow](#shooter-optimization-flow)
4. [Safety and Arbitration Flow](#safety-and-arbitration-flow)
5. [Camera and Gimbal Flow](#camera-and-gimbal-flow)

---

## Complete System Data Flow

This diagram shows the complete data flow from hardware sensors through processing pipelines to actuators.

```mermaid
flowchart TB
    subgraph Hardware["Hardware Layer"]
        CAM1[Front Camera 1<br/>Ball Detection]
        CAM2[Front Camera 2<br/>AprilTag]
        CAM3[Back Camera<br/>AprilTag]
        GIM1[Gimbal 1]
        GIM2[Gimbal 2]
        GIM3[Gimbal 3]
        IMU_BASE[ICM-42688<br/>Base IMU]
        PIGEON[Pigeon2<br/>Drivetrain IMU]
        MOTORS[Kraken Motors<br/>+ CANcoders]
        SHOOTER[Shooter Motors]
        TURRET[Turret Motor]
        HOOD[Hood Servo]
        INTAKE[Intake Motor]
    end

    subgraph MSR1["MS-R1 Vision Computer (RTX3050)"]
        direction TB
        CAMMGR[Camera Manager<br/>USB Discovery & Health]
        APTAG[AprilTag Pipeline<br/>CUDA Detection]
        BALL[Ball Detection<br/>Pipeline]
        GIMCTL[Gimbal Controller<br/>Stabilization & Tracking]
        NAV[Tag-Based<br/>Navigation]
        PATH[PathPlanner<br/>Integration]
        TRACK[Active Ball<br/>Tracking]
        LOGGER[Shot Data<br/>Logger]
        NN[NN Shot Model<br/>RPM + Hood]
        DASH[Dashboard<br/>Server]
        NT_MS[NT4 Interface<br/>Publisher/Subscriber]
    end

    subgraph RIO["roboRIO (Real-time Control)"]
        direction TB
        NT_RIO[NT4 Interface<br/>Subscriber/Publisher]
        ARB[Arbitration<br/>Logic]
        SWERVE[Swerve<br/>Subsystem]
        SHOOT_SYS[Shooter<br/>Subsystem]
        TURR_SYS[Turret<br/>Subsystem]
        HOOD_SYS[Hood<br/>Subsystem]
        INT_SYS[Intake<br/>Subsystem]
        SAFETY[Safety<br/>Subsystem]
        DRIVER[Driver<br/>Input]
    end

    subgraph DS["Driver Station"]
        UI[Browser<br/>Dashboard]
        DSINPUT[Driver<br/>Joysticks]
    end

    CAM1 -->|USB 3.0| CAMMGR
    CAM2 -->|USB 3.0| CAMMGR
    CAM3 -->|USB 3.0| CAMMGR
    GIM1 -->|USB Hub| GIMCTL
    GIM2 -->|USB Hub| GIMCTL
    GIM3 -->|USB Hub| GIMCTL
    IMU_BASE -->|USB Hub| GIMCTL

    CAMMGR --> APTAG
    CAMMGR --> BALL
    CAMMGR --> TRACK

    APTAG --> NAV
    BALL --> NAV
    NAV --> PATH
    PATH --> NT_MS

    APTAG --> GIMCTL
    GIMCTL -.->|Commands| GIM1
    GIMCTL -.->|Commands| GIM2
    GIMCTL -.->|Commands| GIM3

    TRACK --> LOGGER
    LOGGER --> NN
    NAV --> NN
    NN --> NT_MS

    APTAG --> DASH
    BALL --> DASH
    GIMCTL --> DASH
    PATH --> DASH
    TRACK --> DASH

    NT_MS <-->|NT4<br/>Ethernet| NT_RIO

    NT_RIO --> ARB
    DRIVER --> ARB
    ARB --> SWERVE
    ARB --> SHOOT_SYS
    ARB --> TURR_SYS
    ARB --> HOOD_SYS
    ARB --> INT_SYS

    SAFETY --> ARB

    SWERVE -->|Phoenix Pro<br/>CANivore| MOTORS
    SWERVE <--> PIGEON
    SHOOT_SYS --> SHOOTER
    TURR_SYS --> TURRET
    HOOD_SYS --> HOOD
    INT_SYS --> INTAKE

    UI -->|HTTP/WebSocket| DASH
    DSINPUT --> DRIVER

    style MSR1 fill:#9370DB,color:#fff
    style RIO fill:#4682B4,color:#fff
    style Hardware fill:#90EE90
    style DS fill:#FFB6C1
```

### Key Data Streams

**Sensor → MS-R1:**
- Camera frames: 1920×1080/1200 @ 30-60 FPS (USB 3.0)
- Gimbal IMU: 100 Hz (USB Serial)
- ICM-42688: 200 Hz (USB-I2C)

**MS-R1 → roboRIO (NT4):**
- Vision pose: 30 Hz with latency compensation
- Drive commands: 50 Hz (ChassisSpeeds)
- Shooter setpoints: 10 Hz (or on-demand)
- Health telemetry: 1 Hz

**roboRIO → MS-R1 (NT4):**
- Robot state: 50 Hz
- Odometry: 50 Hz
- Shooter feedback: 50 Hz

**MS-R1 → Dashboard:**
- Camera streams: 15 FPS (JPEG compressed)
- Telemetry: 10 Hz (WebSocket)

---

## Autonomy Control Flow

This diagram shows the autonomous navigation control loop using tag-based localization.

```mermaid
flowchart LR
    START([Match Start<br/>Auto Mode])

    START --> TAGS[Multi-Camera<br/>AprilTag Detection]

    TAGS --> POSE[Estimate<br/>Field Pose<br/>with Uncertainty]

    POSE --> GOAL[Select<br/>Navigation Goal<br/>from Field Model]

    GOAL --> PATH[PathPlanner<br/>Trajectory<br/>Generation]

    PATH --> CORRECT[Tag-Based<br/>Real-time<br/>Correction]

    CORRECT --> GIMBAL[Gimbal<br/>Lock-On<br/>for Tracking]

    GIMBAL --> CHASSIS[Compute<br/>ChassisSpeeds<br/>vx, vy, omega]

    CHASSIS --> NT4{NT4 Publish<br/>to roboRIO<br/>50 Hz}

    NT4 --> ACCEPT{roboRIO<br/>Acceptance<br/>Gates}

    ACCEPT -->|Stale Command<br/>>100ms| REJECT[Reject]
    ACCEPT -->|Health Flag<br/>False| REJECT
    ACCEPT -->|Valid| CLAMP[Clamp to<br/>Safe Limits<br/>vmax, ωmax]

    CLAMP --> OVERRIDE{Driver<br/>Override<br/>Detected?}

    OVERRIDE -->|Joystick Active<br/>>10%| MANUAL[Driver<br/>Control<br/>Takes Over]
    OVERRIDE -->|No Override| EXECUTE[Execute<br/>Vision<br/>Motion]

    EXECUTE --> MOTORS[Phoenix Pro<br/>Swerve Drive<br/>Field-Relative]

    MOTORS --> FEEDBACK[Odometry<br/>Feedback<br/>from Pigeon2]

    FEEDBACK --> TAGS

    REJECT --> MANUAL
    MANUAL --> MOTORS

    style START fill:#90EE90
    style EXECUTE fill:#4682B4,color:#fff
    style MOTORS fill:#FFD700
    style REJECT fill:#FF6B6B,color:#fff
    style OVERRIDE fill:#FFA500
```

### Control Loop Timing

| Stage | Target Latency | Notes |
|-------|---------------|-------|
| Tag Detection | 30ms | CUDA-accelerated |
| Pose Estimation | 10ms | Multi-tag fusion |
| Path Planning | 5ms | Pre-computed paths |
| NT4 Publish | 5ms | Network overhead |
| Acceptance Gates | 1ms | roboRIO validation |
| Motor Command | 10ms | Phoenix Pro |
| **Total Loop** | **~60ms** | End-to-end latency |

---

## Shooter Optimization Flow

This diagram shows the machine learning-based shooter optimization with active ball tracking for dataset collection.

```mermaid
flowchart TB
    ACQUIRE[Acquire Target<br/>via AprilTags<br/>Multi-camera]

    ACQUIRE --> MEASURE[Measure Distance<br/>& Angle to Target<br/>with Uncertainty]

    MEASURE --> INPUTS[Collect Inputs:<br/>• Distance to target<br/>• Relative yaw<br/>• Robot velocity<br/>• Pose confidence]

    INPUTS --> NN{NN Shot Model<br/>Inference<br/>PyTorch/TensorRT}

    NN -->|Confidence > 0.5| PREDICT[Predict Optimal:<br/>• RPM left/right<br/>• Hood angle]
    NN -->|Confidence < 0.5| FALLBACK[Fallback to LUT<br/>Physics-Based<br/>Lookup Table]

    PREDICT --> PUBLISH[Publish Setpoints<br/>to roboRIO via NT4<br/>with confidence score]
    FALLBACK --> PUBLISH

    PUBLISH --> SPINUP[roboRIO:<br/>Spin Up Shooter<br/>Velocity Closed-Loop]

    SPINUP --> READY{Shooter<br/>Ready?}

    READY -->|RPM Stable<br/>Hood in Position<br/>Turret Aligned| FIRE[Fire Shot<br/>Feed Ball]
    READY -->|Not Ready<br/>Wait...| SPINUP

    FIRE --> TRACK[Active Ball<br/>Tracking<br/>Multi-frame Detection]

    TRACK --> MEASURE_TRAJ[Measure Trajectory:<br/>• Exit velocity<br/>• Launch angle<br/>• Time of flight<br/>• Deviation from aim]

    MEASURE_TRAJ --> LOG[Log Shot Data:<br/>Inputs + Outputs<br/>+ Outcome<br/>CSV/SQLite]

    LOG --> DATASET[(Shot Dataset<br/>for Training<br/>Labeled Data)]

    DATASET --> RETRAIN[Periodic<br/>NN Retraining<br/>Offline on DS Laptop]

    RETRAIN -.->|Deploy Model| NN

    style NN fill:#9370DB,color:#fff
    style FIRE fill:#FF6B6B,color:#fff
    style DATASET fill:#4682B4,color:#fff
    style TRACK fill:#FFD700
```

### Shot Data Schema

```yaml
shot_record:
  timestamp_ms: 1234567890  # Shot initiation time

  # Input features
  pose_x_m: 5.5
  pose_y_m: 2.3
  pose_theta_rad: 1.57
  pose_confidence: 0.92
  distance_to_target_m: 4.2
  relative_yaw_deg: -5.3
  robot_vx_mps: 0.1
  robot_vy_mps: -0.2

  # Setpoints (what we commanded)
  target_rpm_left: 4500
  target_rpm_right: 4500
  target_hood_pos: 0.45
  model_confidence: 0.87
  fallback_used: false

  # Actual values (what happened)
  actual_rpm_left: 4498
  actual_rpm_right: 4502
  actual_hood_pos: 0.44

  # Measured outcome
  exit_velocity_mps: 12.3
  launch_angle_deg: 42.5
  time_of_flight_s: 0.82
  deviation_from_aim_deg: 2.1
  outcome: "hit"  # hit | miss | unknown
```

---

## Safety and Arbitration Flow

This diagram shows the safety-critical arbitration logic on the roboRIO that decides who controls the robot.

```mermaid
flowchart TB
    START([Command Sources])

    START --> DRIVER_IN[Driver Joystick<br/>Input]
    START --> VISION_IN[SVTVision NT4<br/>Commands]
    START --> MODE_IN[Robot Mode<br/>Disabled/Auto/Teleop]

    DRIVER_IN --> ARB[Arbitration Logic]
    VISION_IN --> STALE{Stale Check<br/>timestamp age<br/>> 100ms?}
    MODE_IN --> ARB

    STALE -->|Yes - Stale| REJ1[Reject Vision]
    STALE -->|No - Fresh| HEALTH{Health Check<br/>svt/meta/health_ok<br/>== true?}

    HEALTH -->|False| REJ2[Reject Vision]
    HEALTH -->|True| MODE{Mode Check<br/>Auto commands<br/>in Auto mode?}

    MODE -->|Invalid| REJ3[Reject Vision]
    MODE -->|Valid| CLAMP[Clamp to Safe<br/>Limits]

    REJ1 --> ARB
    REJ2 --> ARB
    REJ3 --> ARB

    CLAMP --> ARB

    ARB --> PRIORITY{Priority<br/>Decision}

    PRIORITY -->|1. Disabled/Test| SAFE[Safety Stop<br/>Zero All]
    PRIORITY -->|2. Driver Override<br/>Joystick > 10%| DRV[Driver Control<br/>Direct Pass]
    PRIORITY -->|3. Auto + No Override| VIS[Vision Control<br/>Clamped]
    PRIORITY -->|4. Teleop Assist| BLEND[Driver + Vision<br/>Blended]

    SAFE --> ECHO[Echo Applied<br/>Source to NT4]
    DRV --> ECHO
    VIS --> ECHO
    BLEND --> ECHO

    ECHO --> SWERVE[Swerve Subsystem<br/>Execute Motion]

    SWERVE --> LOG[Log to DataLog<br/>for Analysis]

    style SAFE fill:#FF6B6B,color:#fff
    style DRV fill:#90EE90
    style VIS fill:#9370DB,color:#fff
    style BLEND fill:#FFD700
    style REJ1 fill:#FF6B6B,color:#fff
    style REJ2 fill:#FF6B6B,color:#fff
    style REJ3 fill:#FF6B6B,color:#fff
```

### Priority Table

| Priority | Condition | Action | Override |
|----------|-----------|--------|----------|
| 1 (Highest) | Robot Disabled or Test | Zero all outputs | None |
| 2 | Driver input magnitude > 10% | Driver control | Immediate |
| 3 | Auto mode + no driver input | Vision control (clamped) | Driver always |
| 4 (Lowest) | Teleop + assist enabled | Blend driver + vision | Driver always |

### Rejection Reasons Logged

```java
enum RejectionReason {
    STALE_COMMAND,        // timestamp too old
    HEALTH_CHECK_FAILED,  // svt/meta/health_ok == false
    MODE_MISMATCH,        // Auto command but not in Auto
    DRIVER_OVERRIDE,      // Driver took control
    SAFETY_LIMIT          // Exceeded max speed/accel
}
```

---

## Camera and Gimbal Flow

This diagram shows the camera capture, processing, and gimbal stabilization flow.

```mermaid
flowchart LR
    subgraph Cameras["Camera Capture (3× parallel)"]
        CAM1[Front Ball Cam<br/>USB 3.0]
        CAM2[Front Tag Cam<br/>USB 3.0]
        CAM3[Back Tag Cam<br/>USB 3.0]
    end

    subgraph CamMgr["Camera Manager"]
        ENUM[USB Enumeration<br/>Stable Mapping]
        CAPT[Frame Capture<br/>3 Threads]
        TIME[Timestamp<br/>Monotonic Clock]
        HEALTH[Health Monitor<br/>FPS, Drops, Latency]
    end

    subgraph Processing["Processing Pipelines"]
        BALL_PROC[Ball Detection<br/>Color Segmentation]
        TAG_PROC[AprilTag Detection<br/>CUDA Accelerated]
        TRACK_PROC[Ball Tracking<br/>Post-shot Analysis]
    end

    subgraph GimbalCtl["Gimbal Controller"]
        IMU_READ[Read Gimbal IMUs<br/>100 Hz]
        BASE_IMU[Read ICM-42688<br/>200 Hz]
        MODE{Gimbal Mode}
        SCAN[Scan Mode<br/>Search Pattern]
        LOCK[Lock-on Mode<br/>Tag Tracking]
        TRACK_MODE[Track Mode<br/>Ball Following]
        PARK[Park Mode<br/>Safe Position]
        PID[PID Controller<br/>Smooth Motion]
        SERIAL[Serial Commands<br/>to ESP32]
    end

    subgraph Gimbals["Gimbal Hardware"]
        GIM1[Gimbal 1<br/>Front Left]
        GIM2[Gimbal 2<br/>Front Right]
        GIM3[Gimbal 3<br/>Back]
    end

    CAM1 --> ENUM
    CAM2 --> ENUM
    CAM3 --> ENUM

    ENUM --> CAPT
    CAPT --> TIME
    TIME --> HEALTH

    TIME --> BALL_PROC
    TIME --> TAG_PROC
    TIME --> TRACK_PROC

    TAG_PROC --> MODE
    BALL_PROC --> MODE

    GIM1 --> IMU_READ
    GIM2 --> IMU_READ
    GIM3 --> IMU_READ

    IMU_READ --> MODE
    BASE_IMU --> MODE

    MODE -->|Search| SCAN
    MODE -->|Target Locked| LOCK
    MODE -->|Ball Detected| TRACK_MODE
    MODE -->|Idle| PARK

    SCAN --> PID
    LOCK --> PID
    TRACK_MODE --> PID
    PARK --> PID

    PID --> SERIAL

    SERIAL --> GIM1
    SERIAL --> GIM2
    SERIAL --> GIM3

    style BALL_PROC fill:#90EE90
    style TAG_PROC fill:#9370DB,color:#fff
    style TRACK_PROC fill:#FFD700
    style LOCK fill:#4682B4,color:#fff
```

### Gimbal Modes

**Scan Mode:**
- Systematic pan sweep across field of view
- Tilt optimization based on expected tag heights
- Used when no targets detected
- Pattern: -90° to +90° pan, 30° to 60° tilt

**Lock-on Mode:**
- Active tracking of detected AprilTag
- Maximize tag detection quality (frontal view, reduce obliquity)
- Smooth PID control to center tag in frame
- Predict tag position based on robot motion

**Track Mode:**
- Follow detected ball for pickup guidance
- Lower priority than lock-on
- Assist driver with visual feedback

**Park Mode:**
- Return to safe neutral position
- Protect gimbal during transport
- Default mode when disabled

### Camera Pipeline Timing

```
Frame Capture (t=0ms)
    ↓
Timestamp & Queue (t=2ms)
    ↓
Pipeline Selection (t=3ms)
    ├─ Ball Detection (10-15ms)
    ├─ AprilTag Detection (20-30ms CUDA)
    └─ Trajectory Tracking (15-20ms)
    ↓
Results to Dashboard & NT4 (t=35ms)
```

---

## Summary

These diagrams illustrate the complete data flow and control logic of the SVTechno FRC2026 robot system:

1. **System Data Flow**: Hardware → MS-R1 processing → NT4 → roboRIO → Actuators
2. **Autonomy Flow**: Vision-based navigation with tag-corrected path following
3. **Shooter Optimization**: ML-powered shot tuning with active learning
4. **Safety Arbitration**: Multi-layer safety with driver override priority
5. **Camera/Gimbal Flow**: Parallel capture with intelligent gimbal stabilization

All diagrams emphasize the **dual-compute architecture** where MS-R1 handles high-level perception and planning while roboRIO maintains real-time control and safety authority.

---

**Document Version**: 1.0
**Last Updated**: February 2026
**Status**: Approved Baseline
**Related Documents**: `SVTechno_FRC2026_System_Overview_v1.0.md`, `SVTechno_FRC2026_Technical_Reference_v1.0.md`
