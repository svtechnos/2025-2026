# Implementation Plan – Structured Cursor Task Board

This document restructures the full system implementation into a Cursor‑ready task board.

Format:
- Epic
- Task ID
- Objective
- Owner (suggested)
- Dependencies
- Acceptance Criteria

---

# EPIC 0 – Project Setup & Contract Freeze

## TASK 0.1 – Repository Initialization
Objective: Create unified repo structure for firmware, roboRIO, and PC app.
Owner: Lead
Dependencies: None
Acceptance:
- /firmware, /roborio, /pc, /protocol, /testdata, /tools exist
- All components build independently

## TASK 0.2 – Versioning Strategy
Objective: Define firmware, protocol, and file format versions.
Owner: Firmware
Dependencies: 0.1
Acceptance:
- Version constants centralized
- Documented compatibility matrix

## TASK 0.3 – Protocol Freeze
Objective: Lock BLE UUIDs, NT topic names, file structure, OTA flow.
Owner: Systems
Dependencies: 0.2
Acceptance:
- Shared spec updated
- No ambiguity in commands or formats

---

# EPIC 1 – Micro Firmware Core Logging

## TASK 1.1 – SPI & Device Bring‑Up
Objective: Initialize SPI and detect LSM6DSOX, ADXL375, XTSD.
Owner: Firmware
Dependencies: 0.3
Acceptance:
- Device IDs verified
- Stable XTSD mount

## TASK 1.2 – Sampling Engine
Objective: Implement timer-driven sampling loop.
Owner: Firmware
Dependencies: 1.1
Acceptance:
- Gyro ~1000 Hz stable
- High-G ~2000 Hz stable

## TASK 1.3 – Ring Buffer Implementation
Objective: Implement pre-trigger circular buffer.
Owner: Firmware
Dependencies: 1.2
Acceptance:
- Correct wrap behavior
- Pre-window preserved at trigger

## TASK 1.4 – Trigger Detection
Objective: Threshold + debounce logic for ADXL375.
Owner: Firmware
Dependencies: 1.3
Acceptance:
- Reliable detection during shake tests

## TASK 1.5 – Atomic Storage Engine
Objective: Write .svtshot with CRC and recovery support.
Owner: Firmware
Dependencies: 1.4
Acceptance:
- Power loss safe
- Recovery scan ignores partial file

---

# EPIC 2 – Micro BLE Interface

## TASK 2.1 – BLE Service Setup
Objective: Implement RX/TX characteristics.
Owner: Firmware
Dependencies: 1.5
Acceptance:
- STATUS command functional

## TASK 2.2 – Shot Management Commands
Objective: Implement LIST, GET, DEL.
Owner: Firmware
Dependencies: 2.1
Acceptance:
- Downloaded file CRC matches

## TASK 2.3 – Robust Transfer Handling
Objective: Handle disconnects and retries.
Owner: Firmware
Dependencies: 2.2
Acceptance:
- Reconnect and resume successful

---

# EPIC 3 – App‑Managed OTA

## TASK 3.1 – OTA State Machine
Objective: Implement OTA_IDLE → OTA_RECEIVING → VERIFY → COMMIT.
Owner: Firmware
Dependencies: 2.3
Acceptance:
- OTA restricted to safe states

## TASK 3.2 – Image Staging & Verification
Objective: Stage image on XTSD and verify CRC32 + SHA256.
Owner: Firmware
Dependencies: 3.1
Acceptance:
- Corrupt image rejected

## TASK 3.3 – Dual-Slot Commit + Rollback
Objective: Implement boot confirmation and rollback.
Owner: Firmware
Dependencies: 3.2
Acceptance:
- Failed boot rolls back safely

## TASK 3.4 – OTA PC Tool
Objective: Implement OTA_START, CHUNK, FINISH flow on PC.
Owner: PC
Dependencies: 3.3
Acceptance:
- Successful firmware update end‑to‑end

---

# EPIC 4 – RoboRIO Shooter & Logging

## TASK 4.1 – Shooter Master/Follower Setup
Objective: Configure master velocity + follower.
Owner: Controls
Dependencies: 0.3
Acceptance:
- Stable closed‑loop performance

## TASK 4.2 – Shooter State Machine
Objective: Implement IDLE, SPINUP, READY, FIRING, RECOVERY.
Owner: Controls
Dependencies: 4.1
Acceptance:
- Correct state transitions logged

## TASK 4.3 – Beam Break DIO Integration
Objective: Debounced edge detection and timestamp logging.
Owner: Controls
Dependencies: 4.2
Acceptance:
- Clean rise/fall detection at full speed

## TASK 4.4 – CTRE SignalLogger Setup
Objective: Configure high/medium/low rate signals.
Owner: Controls
Dependencies: 4.1
Acceptance:
- .hoot captures launch transient

## TASK 4.5 – WPILib DataLog Setup
Objective: Log shot_id, setpoint, markers.
Owner: Controls
Dependencies: 4.2
Acceptance:
- .wpilog contains correct shot metadata

## TASK 4.6 – NetworkTables Contract
Objective: Implement ShooterCmd and Shooter topics.
Owner: Controls
Dependencies: 4.2
Acceptance:
- PC can trigger and observe events

---

# EPIC 5 – PC Orchestrator

## TASK 5.1 – BLE Client
Objective: Implement connect, STATUS, ARM, GET.
Owner: PC
Dependencies: 2.2
Acceptance:
- Successful shot download

## TASK 5.2 – NetworkTables Client
Objective: Subscribe and publish shooter topics.
Owner: PC
Dependencies: 4.6
Acceptance:
- Fire command triggers shot

## TASK 5.3 – Integrated Shot Flow
Objective: End-to-end ARM → FIRE → DOWNLOAD pipeline.
Owner: PC
Dependencies: 5.1, 5.2
Acceptance:
- Full shot bundle saved

---

# EPIC 6 – Data Merge & Analytics

## TASK 6.1 – Import .wpilog
Objective: Parse shot markers and timestamps.
Owner: PC
Dependencies: 5.3
Acceptance:
- Shot segments identifiable by shot_id

## TASK 6.2 – Import .hoot
Objective: Convert and ingest CTRE logs.
Owner: PC
Dependencies: 4.4
Acceptance:
- Motor telemetry loaded correctly

## TASK 6.3 – Alignment Engine
Objective: Align ball log with motor logs using t_exit_rise.
Owner: PC
Dependencies: 6.1, 6.2
Acceptance:
- Impulse peak aligns with motor transient

## TASK 6.4 – Metrics Computation
Objective: Compute RPM, spin decay, peak G, current spikes.
Owner: PC
Dependencies: 6.3
Acceptance:
- Session summary generated

---

# EPIC 7 – Automated Testing & Hardening

## TASK 7.1 – Micro Unit Tests
Objective: Ring buffer, trigger, CRC, recovery.
Owner: Firmware
Dependencies: 1.5
Acceptance:
- CI passing

## TASK 7.2 – PC Unit Tests
Objective: Protocol parsing and CRC validation.
Owner: PC
Dependencies: 5.1
Acceptance:
- All parsing tests pass

## TASK 7.3 – HIL Stress Test
Objective: 50+ shot automated sweep.
Owner: Systems
Dependencies: 5.3
Acceptance:
- No corruption or crashes

---

# PROJECT DONE CRITERIA

- Shooter controlled via NT
- Kraken logs capture transient
- Ball logger captures consistent data
- BLE downloads validated via CRC
- OTA safe and resumable
- Multi-source merge accurate
- System stable over long sessions

---

# END TASK BOARD

