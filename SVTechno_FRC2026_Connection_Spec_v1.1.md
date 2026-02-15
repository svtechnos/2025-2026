# SVTechno FRC2026 Connection Spec v1.1
**Focus: how everything is physically + logically connected**  
**Update:** All USB devices connect directly to MS-R1.  
High-bandwidth devices use direct ports; lower-speed devices use powered USB hub.

---

## 0) System Domains

1. **Robot Control (roboRIO domain)**
2. **Vision / Gimbal Compute (MS-R1 domain)**
3. **Driver Station (DS domain)**

Primary inter-domain link:
- Robot Network (Ethernet/Wi-Fi) carrying NT4 traffic.

---

# 1) USB Architecture (MS-R1 Focus)

## A. Direct USB Connections to MS-R1 (High Bandwidth)

These must connect directly to native MS-R1 USB 3.x ports:

- AR0234 Camera – Front #1 (Ball detection)
- AR0234 Camera – Front #2 (AprilTag)
- AR0234 Camera – Back (AprilTag)

Guidelines:
- Use short, high-quality USB 3 cables
- Secure with strain relief
- Avoid sharing high-bandwidth cameras on a hub

---

## B. Powered USB Hub (Lower Speed Devices)

Connected to a **powered industrial USB hub**, then to MS-R1:

- Gimbal #1 (USB control + telemetry)
- Gimbal #2
- Gimbal #3
- ICM-42688 IMU bridge (USB interface board)

Guidelines:
- Powered hub must provide sufficient current margin
- Mount hub rigidly to chassis
- Separate hub power from high-current motor wiring if possible

---

# 2) roboRIO Domain Connections

## CANivore (CAN FD)
- CANivore USB → roboRIO USB
- CAN FD trunk → Kraken motors
- CAN FD trunk → CANcoders
- CAN FD trunk → Pigeon2

Proper termination required (2× 120Ω at ends of bus).

## PWM
- Hood linear servo → roboRIO PWM output
- Ensure common ground reference
- Label channel (example: PWM0-HOOD)

---

# 3) Network Topology

Recommended competition layout:

Driver Station (Wi-Fi)
        |
     FRC Radio
        |
  -------------------
  |                 |
roboRIO          MS-R1
(Ethernet)       (Ethernet)

Notes:
- Use wired Ethernet from MS-R1 to radio for lowest latency.
- Use wired Ethernet from roboRIO to radio.
- Avoid Wi-Fi for onboard compute devices.

---

# 4) Logical Communication Paths

## MS-R1 → roboRIO (NT4)
- Tag poses + latency + quality metrics
- Ball detections
- Gimbal orientation + health

## roboRIO → MS-R1
- Robot mode (Disabled/Auto/Teleop)
- Alliance color
- Robot pose (optional feedback)
- High-level intent signals

## Driver Station → MS-R1 (Browser)
- Access SVTVision UI
- Send configuration / override commands

---

# 5) IMU Layer Summary

| Location | Device | Connected To | Purpose |
|-----------|--------|--------------|----------|
| roboRIO | Pigeon2 | CANivore | Drivetrain control + odometry |
| MS-R1 | ICM-42688 | USB bridge → MS-R1 | Perception reference |
| Each Gimbal | Onboard IMU | Internal to gimbal (USB control) | Local stabilization |

---

# 6) Bring-Up Checklist (USB-Focused)

1. All cameras enumerate consistently after reboot.
2. Powered hub shows stable device mapping (no random renumbering).
3. Gimbals report telemetry reliably.
4. ICM-42688 stream stable with timestamp integrity.
5. No dropped frames under full load test.

---

**This supersedes Connection Spec v1.0 and reflects USB topology finalization.**
