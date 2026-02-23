# SVTechno FRC2026 System Overview v1.0

**Team:** SVTechno #9202
**Competition:** FIRST Robotics Competition 2026
**Document Type:** High-Level System Architecture Overview

---

## Executive Summary

This document provides a comprehensive overview of the SVTechno FRC2026 robot system, featuring a sophisticated **dual-compute architecture** where high-level autonomy and perception run on a dedicated vision computer (MS-R1) while real-time control remains on the roboRIO.

---

## Core Architecture Philosophy

### Dual-Brain Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    DUAL-BRAIN ARCHITECTURE                   │
├─────────────────────────────────────────────────────────────┤
│                                                               │
│  ┌─────────────────────┐         ┌─────────────────────┐   │
│  │   MS-R1 (RTX3050)   │   NT4   │      roboRIO        │   │
│  │  "The Strategist"   │◄────────►│   "The Executor"    │   │
│  │                     │         │                     │   │
│  │ • Vision/Perception │         │ • Motor Control     │   │
│  │ • Path Planning     │         │ • Safety Authority  │   │
│  │ • ML Optimization   │         │ • Real-time Loops   │   │
│  │ • High-level Logic  │         │ • Driver Interface  │   │
│  └─────────────────────┘         └─────────────────────┘   │
│           │                                │                 │
│           │                                │                 │
│    ┌──────▼────────┐              ┌───────▼────────┐       │
│    │  3× Cameras   │              │ Swerve Drive   │       │
│    │  3× Gimbals   │              │ Shooter System │       │
│    │  ICM-42688    │              │ Intake System  │       │
│    └───────────────┘              └────────────────┘       │
│                                                               │
└─────────────────────────────────────────────────────────────┘
```

### Key Design Principles

1. **SVTVision owns high-level autonomy** - All perception, planning, ML on MS-R1
2. **roboRIO owns real-time actuation and safety** - Motor control, limits, failsafes
3. **NT4 is the single integration contract** - All inter-system communication via NetworkTables
4. **Driver override always has priority** - Human control supersedes automation
5. **All major changes must be versioned** - Maintain document version history

---

## System Goals

### Competition-Ready Features

**Must-Have:**
- ✅ Phoenix Pro swerve drive
- ✅ Tag-based autonomous navigation
- ✅ Multi-camera perception (AprilTag + ball)
- ✅ Active gimbal stabilization
- ✅ Robust health monitoring
- ✅ Deterministic safety architecture
- ✅ Driver override system

**Innovation:**
- 🚀 Neural network shot optimization
- 🚀 Active ball trajectory tracking
- 🚀 Shot data collection and ML training
- 🚀 Gimbal-stabilized multi-camera vision
- 🚀 Dual-compute architecture

---

## Hardware Platform

### Control & Compute
- **roboRIO**: Real-time motor control, safety authority, driver interface
- **MS-R1 Mini-PC**: NVIDIA RTX3050 GPU, runs SVTVision perception stack
- **CANivore**: CAN FD network for high-speed motor communication

### Drivetrain
- **Phoenix Pro Swerve Drive**
  - Kraken motors with CANcoders on all 4 modules
  - Pigeon2 IMU for odometry and field-relative drive
  - Full holonomic motion capability

### Game Mechanisms
- **Dual-Motor Shooter**: Closed-loop velocity control
- **Turret**: Position-controlled rotation
- **Hood**: PWM linear servo for angle adjustment
- **Intake**: Ball collection system with jam detection

### Vision System (All USB to MS-R1)
- **3× AR0234 Cameras**: High-resolution, high-FPS cameras
  - Front Camera #1: Ball detection (ground pickup)
  - Front Camera #2: AprilTag detection (field localization)
  - Back Camera: AprilTag detection (360° coverage)
- **3× Waveshare Gimbals**: 2-axis pan/tilt with onboard IMUs
  - Custom firmware for precise control
  - Local stabilization capability
- **ICM-42688 IMU**: High-accuracy perception reference for global coordination

---

## Software Architecture

### SVTVision (MS-R1 Backend) - "The Brain"

**Core Modules:**

1. **Camera Manager**
   - USB device discovery and stable enumeration
   - Health monitoring (FPS, latency, dropped frames)
   - Calibration management (intrinsics/extrinsics)
   - Frame timestamping for latency compensation

2. **AprilTag Pipeline (CUDA)**
   - Multi-camera tag detection (GPU-accelerated)
   - Pose estimation with uncertainty metrics
   - Multi-tag fusion for robustness
   - Field localization and confidence scoring

3. **Ball Detection Pipeline**
   - Ground ball tracking for autonomous pickup
   - Distance estimation and prioritization
   - Confidence-based target selection

4. **Gimbal Control System**
   - Local stabilization using gimbal IMUs
   - Global coordination using ICM-42688
   - Smart aiming (optimize viewing angles for tags)
   - Multiple modes: Scan, Lock-on, Track, Park

5. **Tag-Based Navigation**
   - Field model (2026 official tag layout)
   - Goal selection and approach planning
   - PathPlanner integration
   - Real-time trajectory generation

6. **Shooter Analytics & ML**
   - **Active Ball Tracking**: Track launched ball, measure trajectory
   - **Data Logger**: Record shot parameters and outcomes
   - **NN Shot Model**: Predict optimal RPM + hood angle based on conditions
   - **Fallback LUT**: Physics-based backup when NN confidence is low

7. **NT4 Interface**
   - Telemetry publishing to roboRIO
   - Command reception and health monitoring
   - Latency measurement and stale data rejection

8. **Dashboard Server**
   - Browser-based UI accessible from driver station
   - Live camera feeds with detection overlays
   - Control panels for pipeline tuning
   - Real-time health monitoring

### roboRIO Software - "The Executor"

**WPILib Command-Based Architecture (Java):**

**Subsystems:**
- `SwerveSubsystem`: Phoenix Pro 2026 swerve control
- `ShooterSubsystem`: Dual motor velocity control with ready detection
- `TurretSubsystem`: Position control with soft limits
- `HoodSubsystem`: PWM servo control with range validation
- `IntakeSubsystem`: Ball collection with sensor integration
- `SafetySubsystem`: Global interlocks and e-stop semantics
- `TelemetrySubsystem`: Logging and NT4 publishing

**Driving Authority Model:**
1. **Disabled/Test Mode**: Safety override all commands
2. **Driver Override**: Always highest priority (joystick threshold)
3. **Auto Mode**: Accept SVTVision ChassisSpeeds commands
4. **Teleop Assist**: Blend driver input with vision assistance

---

## Safety Architecture

### Command Acceptance Gates (roboRIO)
1. **Stale check**: Reject commands older than threshold (default 100ms)
2. **Health check**: Reject if `svt/meta/health_ok == false`
3. **Range clamp**: Limit all velocities to safe maximums
4. **Driver override**: Monitor joystick; driver input always wins
5. **Mode validation**: Only accept Auto commands in Auto mode

### Failsafe Behaviors
- **MS-R1 Failure**: roboRIO continues normal teleoperated control
- **Camera Loss**: Reject vision measurements, revert to odometry-only
- **NT4 Link Loss**: roboRIO ignores stale commands, driver control only
- **NN Low Confidence**: Fallback to physics-based lookup table
- **Brownout**: Safety subsystem enforces current limits

---

## Communication Architecture

### Network Topology

```
Driver Station (Wi-Fi)
        |
     FRC Radio
        |
  -------------------
  |                 |
roboRIO          MS-R1
(Ethernet)       (Ethernet)
```

**Guidelines:**
- Wired Ethernet for both roboRIO and MS-R1 to radio
- Minimize latency with direct connections
- NT4 over TCP for reliability

### Primary Data Flow

**MS-R1 → roboRIO (NT4):**
- Drive commands (ChassisSpeeds: vx, vy, omega)
- Shooter setpoints (RPM, hood angle, turret position)
- Vision measurements (pose, confidence, latency)
- System health flags

**roboRIO → MS-R1 (NT4):**
- Robot state (enabled, mode, match time)
- Current pose and velocity
- Shooter feedback (actual RPM, ready status)
- Applied command echo for verification

---

## Repository Structure

```
2025-2026/
├── README.md                                    ← Project overview
├── SVTechno_FRC2026_System_Overview_v1.0.md    ← This document
├── SVTechno_FRC2026_Technical_Reference_v1.0.md
├── SVTechno_FRC2026_Data_Flow_Diagrams_v1.0.md
│
├── Hardware/
│   ├── SVTechno_FRC2026_Hardware_v1.0.md
│   ├── SVTechno_FRC2026_Connection_Spec_v1.1.md
│   ├── Hardware.png
│   └── Connections.png
│
├── Software/
│   ├── SVTVision_High_Level_Spec_v0.2.md
│   ├── SVTechno_roboRIO_Software_Spec_v0.2.md
│   ├── HighLevelSpec.png
│   └── Software_Spec.png
│
└── Planing/
    ├── SVTechno_SVTVision_First_Sprint_Plan_v2.md
    └── SprintPlan.png
```

---

## Current Status

**Development Phase:**
- ✅ Architecture fully specified (frozen baseline)
- ✅ Hardware validated through proof-of-concepts
- ✅ Sprint plan defined and approved
- 🎯 **Ready to begin Sprint 1: SVTVision Architecture Skeleton**

**Proof-of-Concept Work Completed:**
- AprilTag detection at 1200p/50fps validated
- Gimbal control firmware and protocol finalized
- Environment mapping algorithms proven
- Web dashboard framework established

---

## Next Steps

### Immediate: Sprint 1 (Architecture Skeleton)

**Goal**: Create foundational SVTVision codebase structure

**Deliverables**:
1. Modular Python project structure (8 core modules)
2. Unified logging system with structured output
3. YAML-based configuration system
4. Thread separation for capture/process/control
5. Web UI operational with NT4 connection live

**Timeline**: 2-3 weeks

### Subsequent Phases:
- **Phase 2**: Perception systems (AprilTag, Gimbal, Ball tracking)
- **Phase 3**: Arcade platform integration and validation
- **Phase 4**: Shooter and intake integration
- **Phase 5**: Swerve drive integration
- **Phase 6**: Competition hardening and stress testing

---

## Success Criteria

1. **Functionality**: All subsystems operational and integrated
2. **Performance**: Vision latency <50ms, control loop 50Hz, stable FPS
3. **Reliability**: Graceful degradation, no single point of failure
4. **Safety**: Driver override <10ms response, all limits enforced
5. **Usability**: Clear dashboard, easy calibration, good diagnostics

---

## Reference Documents

- **Hardware Spec**: `Hardware/SVTechno_FRC2026_Hardware_v1.0.md`
- **Connection Spec**: `Hardware/SVTechno_FRC2026_Connection_Spec_v1.1.md`
- **SVTVision Spec**: `Software/SVTVision_High_Level_Spec_v0.2.md`
- **roboRIO Spec**: `Software/SVTechno_roboRIO_Software_Spec_v0.2.md`
- **Sprint Plan**: `Planing/SVTechno_SVTVision_First_Sprint_Plan_v2.md`
- **Technical Reference**: `SVTechno_FRC2026_Technical_Reference_v1.0.md`
- **Data Flow Diagrams**: `SVTechno_FRC2026_Data_Flow_Diagrams_v1.0.md`

---

**Document Version**: 1.0
**Last Updated**: February 2026
**Status**: Approved Baseline
