# 2025-2026
# SVTechno FRC 2026 -- Software & System Architecture Repository

This repository contains the official system architecture, hardware
specifications, software design, and execution plan for the **SVTechno
FRC 2026 robot**.

All documents listed below are considered **canonical baseline
references**. Changes must be versioned and intentionally revised.

------------------------------------------------------------------------

# 📘 Canonical Architecture Documents

## 1️⃣ Hardware Specification

**SVTechno FRC2026 Hardware v1.0**

Defines: - roboRIO control architecture - CANivore CAN FD topology -
Kraken + CANcoder drivetrain baseline - Pigeon2 drivetrain gyro - MS-R1
(RTX3050 CUDA) vision computer - AR0234 camera configuration - 3×
Waveshare gimbals - ICM-42688 perception IMU - Shooter + intake system
structure

This is the frozen hardware baseline for the 2026 robot.

------------------------------------------------------------------------

## 2️⃣ Connection Specification



**SVTechno FRC2026 Connection Spec v1.1**

Defines: - USB topology (direct + powered hub) - CAN FD architecture -
PWM mapping - Network layout - NT4 communication structure - Bring-up
checklist

This document governs all wiring and integration topology.

------------------------------------------------------------------------

## 3️⃣ SVTVision High-Level Architecture

**SVTVision High-Level Spec v0.2**

Defines the MS-R1 backend system:

-   Camera Manager
-   AprilTag pipeline
-   Ball tracking pipeline
-   Gimbal control system
-   Tag-based navigation
-   PathPlanner integration
-   NT4 interface
-   Health monitoring
-   Shooter analytics
-   Neural network shot optimization

SVTVision is the high-level autonomy brain of the robot.

------------------------------------------------------------------------

## 4️⃣ roboRIO Software Specification

**SVTechno roboRIO Software Spec v0.2**

Defines: - WPILib command-based structure - Phoenix Pro 2026 swerve
control - ChassisSpeeds-only drive interface - Style A autonomous
(SVTVision-driven only) - NT4 arbitration contract - Safety and fallback
rules - Shooter + intake control contracts

roboRIO maintains real-time control and safety authority.

------------------------------------------------------------------------

## 5️⃣ SVTVision-First Sprint Plan

**SVTVision-First Sprint Plan v2**

Defines execution roadmap:

-   Phase 1: Core platform
-   Phase 2: Perception systems
-   Phase 3: Arcade integration
-   Phase 4: Shooter + intake integration
-   Phase 5: Swerve integration
-   Final: Competition hardening

This is the official software development plan for 2026.

------------------------------------------------------------------------

# 🔐 Architectural Principles

1.  **SVTVision owns high-level autonomy**
2.  **roboRIO owns real-time actuation and safety**
3.  **NT4 is the single integration contract**
4.  **Driver override always has priority**
5.  **All major changes must be versioned**

------------------------------------------------------------------------

# 📂 Repository Structure (Suggested)

    /hardware
        Hardware_v1.0.md
        Connection_Spec_v1.1.md

    /software
        SVTVision_High_Level_Spec_v0.2.md
        roboRIO_Software_Spec_v0.2.md

    /planning
        SVTVision_First_Sprint_Plan_v2.md

------------------------------------------------------------------------

# 🚀 Long-Term Goal

Deliver a competition-ready system that includes:

-   Phoenix Pro swerve
-   Tag-based autonomous navigation
-   Multi-camera perception
-   Active ball tracking
-   Neural-network-based shot optimization
-   Robust health monitoring and fallback
-   Deterministic safety architecture

------------------------------------------------------------------------

End of README
