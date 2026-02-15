# SVTechno FRC2026 roboRIO Software Spec v0.2

**Drivetrain Control Stack:** Phoenix Pro 2026 (CTRE) -- Advanced Motor
Control\
**Integration:** SVTVision (MS-R1) via **NT4**\
**Scope:** What runs on roboRIO (real-time control + safety authority)

------------------------------------------------------------------------

## 1) Role of roboRIO (Non-negotiables)

The roboRIO is the **real-time control and safety authority** for the
robot.

roboRIO owns: - Motor/sensor I/O and hard safety limits - Deterministic
control loops for drivetrain + mechanisms - Match-mode behavior
(Disabled/Auto/Teleop/Test) - Failsafes when comms/vision drop - Final
arbitration of "who drives" (driver vs SVTVision)

SVTVision can **request** motion/setpoints; roboRIO decides what is
applied.

------------------------------------------------------------------------

## 2) Software Stack & Project Structure

### WPILib command-based (Java)

**Subsystems** - `SwerveSubsystem` (Phoenix Pro 2026) -
`IntakeSubsystem` - `ShooterSubsystem` (2 shooter motors) -
`TurretSubsystem` (rotate motor) - `HoodSubsystem` (PWM linear servo) -
`SafetySubsystem` (global interlocks, e-stop semantics, brownout
strategy) - `TelemetrySubsystem` (logging + NT publishing)

**Commands** - Teleop drive (driver-centric) - Auto execution wrapper
(SVTVision-driven) - Intake sequence - Shoot sequence (spin-up → ready →
feed) - Align/aim assist - "Override/Abort" (immediate safe stop of
automation)

Minimal "superstructure" sequencing ensures safe coordination of
intake/shooter/turret/hood.

------------------------------------------------------------------------

## 3) Phoenix Pro 2026 Swerve Control (Drivetrain)

### Hardware baseline

-   Kraken drive motors on CANivore (CAN FD)
-   CANcoders per module
-   Pigeon2 gyro on CANivore

### roboRIO responsibilities

-   Configure Phoenix Pro swerve modules
-   Closed-loop tuning (drive + steer)
-   Current limits + voltage compensation
-   Field-relative drive using Pigeon2 yaw
-   Kinematics + wheel desaturation
-   Odometry + pose estimator (Pigeon2 = primary yaw source)

### Control inputs supported (ONLY mode)

**ChassisSpeeds mode** - vx (m/s) - vy (m/s) - omega (rad/s)

All autonomous and assist commands from SVTVision must resolve into
ChassisSpeeds.

------------------------------------------------------------------------

## 4) Mechanism Control

### Shooter (2 motors)

-   Velocity closed-loop
-   Feedforward
-   Ready-to-fire detection (RPM within tolerance)

### Turret

-   Position control
-   Soft limits + hard stop protection
-   On-target detection

### Hood (PWM linear servo)

-   Position bounds enforced
-   Motion rate limiting
-   Unit normalization enforced (documented contract)

### Intake

-   Basic motor control
-   Optional jam detection logic

------------------------------------------------------------------------

## 5) Driving Authority & Arbitration

### Inputs

-   Driver joystick
-   SVTVision NT4 commands (ChassisSpeeds only)
-   Robot enable state
-   Safety interlocks

### Priority Model

1.  Disabled/Test safety overrides all
2.  Driver override always wins (joystick threshold or override button)
3.  If Auto mode and no driver override → accept SVTVision speeds
4.  If Teleop and assist enabled → allow SVTVision blending but driver
    remains primary

### Acceptance Gates

-   Reject stale commands
-   Reject if SVTVision health flag false
-   Clamp all speeds within safe max limits

------------------------------------------------------------------------

## 6) NT4 Interface Contract

### SVTVision → roboRIO

**Drive Commands (ONLY supported drive interface)** -
`svt/drive/vx_mps` - `svt/drive/vy_mps` - `svt/drive/omega_rps`

**Shooter Setpoints** - `svt/shooter/target_rpm_1` -
`svt/shooter/target_rpm_2` - `svt/hood/target_pos` -
`svt/turret/target_angle_deg` - `svt/shooter/model_conf`

**High-Level Intents** - `svt/intent/enable_assist` -
`svt/intent/fire_request` - `svt/intent/abort`

**Meta** - `svt/meta/timestamp_ms` - `svt/meta/latency_ms` -
`svt/meta/health_ok`

roboRIO must reject stale or unhealthy commands.

------------------------------------------------------------------------

### roboRIO → SVTVision

**Robot State** - `rio/state/enabled` - `rio/state/mode` -
`rio/state/match_time_s`

**Pose** - `rio/pose/x_m` - `rio/pose/y_m` - `rio/pose/theta_rad` -
`rio/pose/vx_mps` - `rio/pose/vy_mps` - `rio/pose/omega_rps`

**Shooter Feedback** - `rio/shooter/rpm_1` - `rio/shooter/rpm_2` -
`rio/shooter/ready` - `rio/turret/angle_deg` - `rio/hood/pos`

**Applied Command Echo** - `rio/applied/drive_source` -
`rio/applied/vx_mps` - `rio/applied/vy_mps` - `rio/applied/omega_rps`

------------------------------------------------------------------------

## 7) Autonomous Mode (roboRIO Perspective)

### Style A ONLY: SVTVision-driven Autonomous

-   roboRIO loads minimal Auto wrapper command
-   SVTVision computes paths + navigation logic
-   SVTVision sends ChassisSpeeds via NT4
-   roboRIO executes commands with safety clamps
-   Driver override always available

There is NO roboRIO-native autonomous path following mode in this
architecture.

------------------------------------------------------------------------

## 8) Logging & Diagnostics

-   WPILib DataLogManager
-   Log arbitration switches
-   Log rejected commands (stale/unhealthy/out-of-range)
-   Log CAN faults + brownouts
-   NT health summary topic for DS

------------------------------------------------------------------------

## 9) Safety Requirements

roboRIO must: - Clamp all SVTVision setpoints to safe bounds - Ignore
stale commands - Default to driver if SVTVision unhealthy - Provide
immediate abort path - Maintain deterministic drivetrain behavior

------------------------------------------------------------------------

## 10) Implementation Checklist

-   Phoenix Pro swerve bring-up
-   Pigeon2 odometry baseline
-   NT4 contract implemented
-   Arbitration + acceptance gates
-   Mechanism safety clamps
-   Logging hooks

------------------------------------------------------------------------
