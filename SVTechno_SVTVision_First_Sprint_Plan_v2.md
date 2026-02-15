# SVTechno FRC2026 -- SVTVision-First Sprint Plan (Revised)

**Strategy:** Build SVTVision software platform first.\
Hardware used for validation only after core stability.

------------------------------------------------------------------------

# Overview

Development is divided into structured phases:

1.  Platform Foundation (SVTVision Core)
2.  Perception & Tracking
3.  Early Robot Integration (Arcade)
4.  Shooter & Intake Integration (Main Robot)
5.  Swerve Integration
6.  Competition Hardening

------------------------------------------------------------------------

# Phase 1 -- SVTVision Core Platform

## Sprint 1 -- Architecture Skeleton

### Implement

-   Modular project structure:
    -   CameraManager
    -   AprilTagPipeline
    -   BallTrackingPipeline
    -   GimbalController
    -   PathManager
    -   NTInterface
    -   HealthMonitor
    -   DashboardServer
-   Unified logging
-   Config system (YAML/JSON)
-   Thread separation (capture/process/control)
-   Startup dependency management

### Deliverable

-   SVTVision boots clean
-   Web UI operational
-   NT4 connection live

------------------------------------------------------------------------

## Sprint 2 -- Camera Manager & Time System

### Implement

-   USB discovery + deterministic mapping
-   Frame timestamping (monotonic)
-   Latency measurement
-   FPS monitoring
-   Frame drop detection
-   Auto reconnect logic
-   Camera configuration profiles

### Deliverable

-   Stable capture 30--60 FPS
-   Accurate latency reporting

------------------------------------------------------------------------

# Phase 2 -- Perception Systems

## Sprint 3 -- AprilTag Pipeline

### Implement

-   CUDA AprilTag detection
-   Multi-camera fusion
-   Pose estimation
-   Confidence + uncertainty metrics
-   Field layout integration

### Deliverable

-   Stable pose under static + handheld tests

------------------------------------------------------------------------

## Sprint 4 -- Gimbal Control

### Implement

-   USB gimbal interface
-   PID tuning
-   IMU integration
-   Scan mode
-   Lock-to-tag mode
-   Motion smoothing

### Deliverable

-   Smooth tag lock with no jitter

------------------------------------------------------------------------

## Sprint 5 -- Ball Tracking

### Implement

-   Ball segmentation
-   Multi-frame tracking
-   Kalman filtering
-   Velocity estimation
-   Trajectory fitting
-   Confidence metric
-   Frame timing calibration

### Deliverable

-   Accurate moving ball velocity estimation

------------------------------------------------------------------------

# Phase 3 -- Early Robot Integration (Arcade Platform)

## Sprint 6 -- NT4 + Arcade Integration

### Implement

-   Connect ChassisSpeeds to arcade drive
-   Arbitration logic
-   Driver override
-   PathManager output to drivetrain

### Deliverable

-   MS-R1 drives arcade safely
-   Override always works

------------------------------------------------------------------------

## Sprint 7 -- PathPlanner + Vision Drive (Arcade)

### Implement

-   Load real paths
-   Tag-corrected path tracking
-   Dashboard visualization
-   Override validation

### Deliverable

-   Full Style A autonomous validated on arcade robot

------------------------------------------------------------------------

# Phase 4 -- Shooter & Intake Integration (Main Robot)

## Sprint 8 -- Shooter Hardware Integration

### roboRIO

-   Shooter velocity tuning
-   Turret position tuning
-   Hood servo calibration
-   Ready-to-fire detection
-   NT4 telemetry publishing

### MS-R1

-   Shooter dashboard telemetry
-   Setpoint publishing
-   Shot data logging enabled

### Deliverable

-   Stable shooter closed-loop control
-   Full telemetry visibility

------------------------------------------------------------------------

## Sprint 9 -- Intake Integration

### roboRIO

-   Intake motor control
-   Jam detection logic
-   Sensor integration (beam break if available)
-   State machine integration with shooter

### MS-R1

-   Pickup detection display
-   Intake telemetry integration

### Deliverable

-   Reliable pickup → feed → shoot flow
-   Integrated superstructure control

------------------------------------------------------------------------

# Phase 5 -- Swerve Integration

## Sprint 10 -- Phoenix Pro Swerve Bring-Up

-   Replace arcade subsystem
-   Kraken + CANcoder configuration
-   Enable vy axis
-   Odometry validation
-   Path tuning

### Deliverable

-   Full holonomic drive with SVTVision control

------------------------------------------------------------------------

# Phase 6 -- Competition Hardening

## Final Sprint -- System Stress & Freeze

-   NT packet drop tests
-   MS-R1 reboot test
-   USB disconnect test
-   GPU overload test
-   Gimbal failure test
-   Shooter fault simulation
-   Brownout simulation
-   CAN utilization stress test

### Deliverable

-   Documented recovery behavior
-   Configuration freeze
-   Backup configs saved

------------------------------------------------------------------------

# Summary Timeline

Sprints 1--2: Core Platform\
Sprints 3--5: Perception & Tracking\
Sprints 6--7: Arcade Integration\
Sprints 8--9: Shooter + Intake Integration\
Sprint 10: Swerve Integration\
Final: Competition Hardening

------------------------------------------------------------------------

End of Document
