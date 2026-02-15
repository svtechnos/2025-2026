# SVTechno FRC2026 Hardware v1.0

**Frozen Baseline -- February 2026**

------------------------------------------------------------------------

## 1) Robot Control System

### Main Controller

-   **roboRIO**

### CAN Network

-   **CANivore (CAN FD)** -- Primary CAN bus\
    Connected devices:
    -   Kraken motors (swerve modules)
    -   CANcoders (1 per swerve module)
    -   Pigeon2 gyro
    -   Any additional CAN motor controllers / sensors (future
        expansion)

### Direct roboRIO Connections

-   **Shooter hood linear servo motor → PWM**
-   Standard FRC connections (RSL, DIO, etc.)

------------------------------------------------------------------------

## 2) Drivetrain

### Swerve Drive

-   Kraken motors
-   CANcoder on each module
-   **Pigeon2 gyro** (primary drivetrain yaw reference)

------------------------------------------------------------------------

## 3) Game Mechanisms

-   Intake motor(s)
-   Turret rotate motor
-   Two shooter motors
-   Hood linear servo (PWM)

*All mechanism motors controlled by roboRIO.*

------------------------------------------------------------------------

## 4) Vision & Compute System

### Main Vision Computer

-   **MS-R1 mini-PC**
    -   NVIDIA **RTX 3050** (CUDA capable)

### Sensors connected to MS-R1

-   **ICM-42688 base gyro**
    -   High-accuracy reference for perception stack

------------------------------------------------------------------------

## 5) Camera & Gimbal System (USB to MS-R1)

### Cameras (AR0234 -- 3 total)

-   Front Camera #1 → Ground ball detection
-   Front Camera #2 → AprilTag detection
-   Back Camera → AprilTag detection

### Gimbals (3× Waveshare 2-axis pan-tilt)

-   Custom firmware
-   Onboard gyro per gimbal
-   USB-connected to MS-R1
-   Used for camera stabilization + target tracking

------------------------------------------------------------------------

## 6) Driver Station

-   Laptop (strong CPU + NVIDIA GPU)
-   Runs DS + dashboards + analysis tools

------------------------------------------------------------------------

## 7) IMU Architecture Summary

  Location      Device        Purpose
  ------------- ------------- ---------------------------
  roboRIO       Pigeon2       Swerve control + odometry
  MS-R1         ICM-42688     Perception reference
  Each gimbal   Onboard IMU   Local stabilization

------------------------------------------------------------------------
