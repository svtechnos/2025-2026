PLEASE OPEN THIS DOCUMENT IN OBSIDIAN, NOT CURSOR, TO RENDER IMAGES.
## Initial Setup
![[Screenshot 2026-02-22 at 2.53.13 PM.png]]
This is the initial setup for a field. Imagine our robot to be on the blue alliance. 

## Plan 1:
![[Screenshot 2026-02-22 at 1.34.12 PM 3.png]]

Our robot should plan to be in the middle or left starting position. We will target the balls directly behind us near the driver station. The autonomous routine will start with the robot and camera facing the ball cluster near the driver station. The routine should consist of the robot using an instance segmentation model and possibly an HSV model to detect and identify the cluster of balls. This will be set as the target. This target is then sent to the path planner and the robot moves there the robot is intaking, it will shoot those balls into the funnel-like Hub structure, scoring the balls.


## Plan 2 (Only implemented if robot can fit under the bar):
![[Screenshot 2026-02-22 at 3.13.00 PM.png]]

Our robot should plan to be in the left or right starting position. We will target the balls in the center. The autonomous routine will start with the path planner driving us forward a predetermined number of ft. (~6ft) in order to make the fuel bluster visible to the detection camera. The camera will use an instance segmentation model and possibly an HSV model to detect and identify a cluster of balls and pick them up. Then, using April-tag based navigation, the path planner will drive the robot back to an optimal scoring position and score the balls into the Hub.