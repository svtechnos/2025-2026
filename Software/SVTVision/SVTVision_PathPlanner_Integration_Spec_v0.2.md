# SVTVision PathPlanner Integration Spec v0.2

**Target:** Integrate FRC PathPlanner into SVTVision (MS-R1)\
**Initial platform:** Arcade-drive roboRIO robot (2-wheel differential)\
**Final platform:** Phoenix Pro swerve (holonomic)\
**Drive command interface:** NT4 → **ChassisSpeeds** only

------------------------------------------------------------------------

## Dashboard Reference Implementation

Below is the reference SVTVision Dashboard layout with PathPlanner
integration:

![SVTVision Dashboard with PathPlanner
Integration](SVTVision_Dashboard_PathPlanner.webp)

------------------------------------------------------------------------

### Key UI Areas Shown

#### 1. Camera Panels (Left Column)

-   Front AprilTag view
-   Back AprilTag view
-   Ball tracking view

#### 2. Field View & PathPlanner (Center)

-   Field map overlay
-   Planned path visualization (red trajectory)
-   Robot pose indicator
-   Real-time motion arrow
-   Target scoring zones

#### 3. Controls & Status Panel (Right)

-   Pipeline activation toggles
-   Gimbal mode selection
-   Path selection dropdown
-   Override / Abort button
-   Health status indicators
-   Shooter recommendations display

------------------------------------------------------------------------

## Functional Integration Summary

PathPlanner is integrated into SVTVision as:

-   Path file loader
-   Trajectory sampler
-   PathFollower controller (Arcade-safe initially)
-   NT4 ChassisSpeeds publisher
-   Dashboard visualization module

### Arcade Mode Constraints

-   `vy = 0`
-   Convert trajectory to `vx + omega`

### Swerve Mode (Future)

-   Enable full `vx, vy, omega`
-   Holonomic controller activation

------------------------------------------------------------------------

## Validation Workflow (Arcade Robot)

1.  Load path via dashboard\
2.  Preview trajectory overlay\
3.  Arm → Start\
4.  Observe:
    -   Path tracking on field view
    -   Commanded vx/omega
    -   Pose error telemetry\
5.  Override via driver input → auto aborts\
6.  Confirm robot stops safely

------------------------------------------------------------------------

End of Document
