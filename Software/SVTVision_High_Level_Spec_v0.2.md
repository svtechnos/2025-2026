# SVTVision High-Level Architecture Spec v0.2
**Platform:** MS-R1 (RTX3050, CUDA)  
**Robot:** SVTechno FRC2026  
**Scope:** Full backend perception + navigation + high-level control + shooter analytics & ML

---

## 1. System Philosophy

SVTVision is the **central high-level autonomy and perception system**.

- Runs entirely on **MS-R1**
- Owns perception pipelines, navigation logic, gimbal behaviors, and shooter analytics/ML
- Publishes intent/commands and telemetry via **NT4**
- Can drive the robot in both **Auto** and **Teleop assist**
- **Driver override** always takes priority

**Safety boundary:** roboRIO remains the **real-time actuator controller + safety authority**. SVTVision generates high-level intent and setpoints; roboRIO enforces limits and failsafes.

---

## 2. Core System Modules

### 2.1 Camera Manager
**Responsibilities**
- USB device discovery + stable enumeration
- Per-device health (FPS, dropped frames, latency, disconnect detection)
- Exposure/gain control + profiles
- Resolution/FPS profiles (competition vs analytics)
- Calibration load (intrinsics/extrinsics) + validation
- Frame timestamping (monotonic time)

**Outputs**
- Frame streams to pipelines
- Camera health metrics to dashboard + NT4

---

### 2.2 AprilTag Pipeline (CUDA accelerated)
**Responsibilities**
- Multi-camera AprilTag detection
- Pose estimation (camera→tag and camera→field transforms)
- Ambiguity filtering + multi-tag fusion
- Confidence scoring + uncertainty estimate
- Latency measurement + timestamp alignment

**Outputs**
- Field-relative pose measurements (with timestamps/latency)
- Per-tag metadata (ID, distance, reprojection error, ambiguity)
- Confidence + uncertainty

---

### 2.3 Tag-Based Navigation Layer (Perception → Intent)
**Responsibilities**
- Field model (official 2026 tag layout + scoring landmarks)
- Pose fusion strategy (MS-R1 side estimation and/or measurement packaging for roboRIO fusion)
- Goal selection (alignment targets, approach points, scoring points)
- Heading/trajectory suggestions
- Constraints (no-go zones, preferred lanes, approach angles)

**Outputs to roboRIO (choose one primary mode)**
- **Target Pose Mode:** target pose + tolerances (roboRIO runs controller), OR
- **Velocity Command Mode:** desired chassis speeds (roboRIO executes), OR
- Hybrid (pose targets with optional velocity hints)

---

### 2.4 Ball Detection Pipeline (Ground pickup)
**Responsibilities**
- Ball detection (color/ML-based as needed)
- Distance estimation + prioritization
- Optional tracking for pickup assist
- Confidence scoring

**Outputs**
- Ball detections (bearing/offset, estimated distance, confidence)
- Recommended pickup target

---

### 2.5 Gimbal Control System (3× Modules)
**Responsibilities**
- Local stabilization using **onboard gimbal IMUs**
- Global reference using **ICM-42688** for coordinated behavior
- Modes:
  - Scan (field search)
  - Lock-on tag (maximize tag quality)
  - Track ball (maximize pickup reliability)
  - Park/safe

**Smart aiming logic**
- Select best viewing angle for tags (reduce obliquity)
- Tilt optimization vs distance + tag height
- Avoid occlusions; maximize FOV coverage across cameras
- Local tuning layer (per-gimbal PID, smoothing, scan patterns)

**Outputs**
- Gimbal angles, rates, health, lock target status

---

### 2.6 PathPlanner Integration (with visuals)
**Capabilities**
- Load PathPlanner paths/trajectories
- Overlay current pose vs planned path
- Compute path-follow corrections
- Apply tag-based correction while following
- Provide a “next waypoint / ETA / error” view

**Outputs**
- Path following setpoints (pose targets or velocity commands)
- Path selection state

---

## 3. Shooter Analytics + ML Shot Optimization (NEW in v0.2)

### 3.1 Active Ball Tracking (Shooter data collection mode)
This is **not** ground pickup detection. It tracks the **launched ball** to measure shot quality.

**Responsibilities**
- Detect and track ball across frames post-launch
- Fit 2D/3D trajectory (depending on available geometry)
- Estimate:
  - exit velocity (initial speed)
  - launch angle
  - time-of-flight
  - deviation from expected arc/aim line
- Classify shot outcome (hit/miss/zone) when possible

**Outputs**
- Trajectory parameters per shot
- Shot outcome + error metrics
- Confidence + tracking quality metrics

---

### 3.2 Shooter Data Logger (dataset builder)
**Logged per shot (minimum viable)**
- Timestamp
- Robot pose at shot time (field x/y/theta) + confidence
- Distance/angle to target (from tags)
- Shooter motor setpoints + measured RPM
- Hood angle setpoint + measured position
- Turret angle setpoint + measured position
- Ball tracking results (exit velocity, launch angle, error)
- Mode/context (auto vs teleop; stationary vs moving)
- Outcome label (if available)

**Storage**
- MS-R1 local store (CSV and/or SQLite)
- Export workflow for training

---

### 3.3 NN Shot Model (RPM + Hood prediction)
**Objective**
Predict optimal:
- Shooter motor RPMs (two motors / coupled model)
- Hood angle (and optionally turret trim)

**Inputs (typical)**
- Distance to target
- Relative yaw to target
- Robot velocity (optional)
- Pose confidence + tag quality metrics
- Battery/voltage proxy (optional)
- Recent shot history features (optional)

**Outputs**
- Target RPM (left/right or master + trim)
- Target hood position
- Model confidence score

**Runtime requirements**
- Real-time inference on MS-R1 (GPU optional; CPU fallback allowed)
- Hard limits enforced by roboRIO (safety clamp)

**Fallback strategy**
- If NN confidence low or sensor quality poor:
  - revert to LUT/physics-based baseline
  - log that fallback occurred

---

### 3.4 Shot Execution Orchestration (closed-loop sequence)
**High-level flow**
1. Acquire tag-based target (pose + distance)
2. Compute recommended RPM/hood via NN (or fallback LUT)
3. Publish setpoints to roboRIO
4. Wait for “ready” (RPM stable, hood in position, turret aligned)
5. Fire
6. Track ball in-flight (analytics mode)
7. Log results + attach labels/metadata

---

## 4. Robot Driving Authority Model

### Mode A: Teleop Assist
- Driver primary control
- SVTVision provides:
  - auto-align assist
  - heading hold suggestions
  - pickup guidance
  - shot recommendations (RPM/hood)

### Mode B: Autonomous
- SVTVision selects path + generates setpoints
- roboRIO executes and enforces safety

### Override rule (hard priority)
- If driver input > threshold or “override” trigger pressed → **driver wins**
- SVTVision immediately drops to assist-only output

---

## 5. Dashboard (Browser UI served from MS-R1)

### 5.1 Visual panels
- Live camera feeds (ball + tag cams)
- Detection overlays (tags, balls, trajectories)
- Field view: robot pose + confidence
- PathPlanner view: planned path + error + next waypoint

### 5.2 Control panels
- Pipeline toggles (tag/ball/tracking)
- Camera exposure presets
- Gimbal mode & tuning (safe-gated)
- Path selection + auto start options
- Shooter analytics mode + dataset controls

### 5.3 Health panels
- Cameras: FPS, dropped frames, disconnects
- Gimbals: heartbeat, angles, faults
- IMU: sample rate, timestamp integrity
- GPU: utilization, thermals (high level)
- NT link: latency, topic freshness

---

## 6. NT4 Telemetry & Health System

### MS-R1 → roboRIO
- Vision pose measurements (tags) + uncertainty + latency
- Ball detections (pickup)
- Path following setpoints (pose or velocity)
- Shot model recommendations (RPM + hood) + confidence
- System health flags

### roboRIO → MS-R1
- Robot mode (Disabled/Auto/Teleop)
- Alliance/match time
- Robot pose estimate (optional echo)
- Shooter state (actual RPM, hood position, turret position)
- Faults and limit states

### Health monitoring (must-have)
- Camera online/offline
- Frame timing jitter
- Gimbal heartbeat
- IMU data integrity
- NT topic freshness/latency
- GPU load/thermal guardrails

---

## 7. Timing & Latency Strategy (required)
Every MS-R1 measurement must include:
- capture timestamp
- processing latency
- confidence

Fusion/consumption logic must reject stale/low-confidence measurements.

---

## 8. Auto vs Teleop Behavior

### Autonomous
- PathPlanner path selected
- Tag-based correction enabled
- SVTVision drives via setpoints
- Driver override always possible

### Teleop
- Driver primary
- Vision assist + auto-align
- Shooter recommendation engine active
- Analytics mode optional (practice / calibration)

---

## 9. Safety & Fallback Strategy

If MS-R1 fails:
- roboRIO continues drivetrain normally
- Driver retains full control
- Vision fusion disabled gracefully

If cameras degrade:
- reject bad vision measurements
- reduce to odometry-only + driver control

If NT link lost:
- roboRIO enters safe local behavior and ignores stale commands

NN safety:
- roboRIO clamps RPM/hood within safe limits
- NN confidence gates determine when to trust model
- Always log NN output vs applied output

---

## 10. Summary

SVTVision (MS-R1 backend) includes:
- Camera Manager
- AprilTag pipeline
- Tag-based navigation + PathPlanner visuals
- Ball pickup detection
- Gimbal control with local tuning
- NT4 telemetry + health monitoring
- **Active ball tracking for shooter analytics**
- **NN-based shot optimization (RPM + hood) with fallback**
- Driver-viewable browser dashboard + override-safe control model
