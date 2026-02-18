#!/usr/bin/env python3
"""
Test script for ball detection system using synthetic test images.

This script demonstrates the ball detection pipeline without requiring
a camera or robot hardware.
"""

import sys
import os
import time
import cv2
import numpy as np

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from svtvision.ball_tracking.config_loader import BallTrackingConfig
from svtvision.ball_tracking.ball_pipeline import BallDetectionPipeline


def create_test_frame_with_balls(num_balls=3):
    """
    Creates a synthetic test frame with yellow balls.

    Args:
        num_balls: Number of balls to generate

    Returns:
        np.ndarray: 1920×1080 BGR image with yellow balls
    """
    # Create gray background (simulating field carpet)
    frame = np.ones((1080, 1920, 3), dtype=np.uint8) * 128

    # Add some texture/noise
    noise = np.random.randint(-20, 20, frame.shape, dtype=np.int16)
    frame = np.clip(frame.astype(np.int16) + noise, 0, 255).astype(np.uint8)

    # Generate random ball positions
    np.random.seed(42)  # Reproducible test
    positions = [
        (640, 480),   # Center ball
        (320, 300),   # Left ball
        (1280, 700),  # Right ball
        (960, 200),   # Top ball
        (1500, 900),  # Bottom-right ball
    ]

    radii = [50, 40, 45, 35, 55]

    # Draw balls in HSV space for accurate yellow color
    hsv_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

    for i in range(min(num_balls, len(positions))):
        x, y = positions[i]
        radius = radii[i]

        # Yellow in HSV: H=25, S=200, V=200
        cv2.circle(hsv_frame, (x, y), radius, (25, 200, 200), -1)

    # Convert back to BGR
    frame = cv2.cvtColor(hsv_frame, cv2.COLOR_HSV2BGR)

    return frame


def main():
    """Main test function"""
    print("=" * 60)
    print("Ball Detection System Test")
    print("=" * 60)

    # Load configuration
    config_path = os.path.join(os.path.dirname(__file__), '..', 'config', 'ball_tracking.yaml')
    print(f"\n1. Loading configuration from: {config_path}")

    try:
        config = BallTrackingConfig.from_yaml(config_path)
        print("   ✓ Configuration loaded successfully")
    except Exception as e:
        print(f"   ✗ Failed to load configuration: {e}")
        return 1

    # Initialize pipeline
    print("\n2. Initializing ball detection pipeline")
    try:
        pipeline = BallDetectionPipeline(config)
        print("   ✓ Pipeline initialized successfully")
        print(f"   - Color detector: HSV range H={config.color_detector.hsv_lower[0]}-{config.color_detector.hsv_upper[0]}")
        print(f"   - Tracker: Max age={config.tracker.max_track_age_frames} frames")
    except Exception as e:
        print(f"   ✗ Failed to initialize pipeline: {e}")
        return 1

    # Process test frames
    print("\n3. Processing test frames with synthetic balls")
    print("-" * 60)

    num_frames = 30
    num_balls_sequence = [3, 3, 3, 3, 3, 2, 2, 2, 2, 2] + [3] * 20  # Simulate ball appearing/disappearing

    for frame_num in range(num_frames):
        # Create test frame
        num_balls = num_balls_sequence[frame_num % len(num_balls_sequence)]
        frame = create_test_frame_with_balls(num_balls=num_balls)
        timestamp = time.monotonic()

        # Process frame
        try:
            result = pipeline.process(frame, timestamp)

            # Print results every 5 frames
            if frame_num % 5 == 0:
                print(f"\nFrame {frame_num + 1}/{num_frames}:")
                print(f"  Detections: {len(result.detections)}")
                print(f"  Tracks:     {len(result.tracks)} total, {len([t for t in result.tracks if t.is_confirmed()])} confirmed")
                print(f"  Latency:    {result.latency_ms:.1f} ms")
                print(f"  FPS:        {result.fps:.1f}")

                if len(result.tracks) > 0:
                    nearest = result.tracks[0]
                    print(f"  Nearest:    ID={nearest.track_id}, pos=({nearest.position[0]:.0f}, {nearest.position[1]:.0f}), conf={nearest.confidence:.2f}")

        except Exception as e:
            print(f"   ✗ Frame {frame_num + 1} failed: {e}")
            import traceback
            traceback.print_exc()
            return 1

        # Simulate 30fps processing rate
        time.sleep(0.001)  # Small delay for realistic timing

    # Print final statistics
    print("\n" + "=" * 60)
    print("Pipeline Performance Statistics")
    print("=" * 60)

    stats = pipeline.get_latency_stats()
    print(f"Latency (ms):")
    print(f"  Mean:   {stats['mean']:.2f}")
    print(f"  Median: {stats['median']:.2f}")
    print(f"  P95:    {stats['p95']:.2f}")
    print(f"  P99:    {stats['p99']:.2f}")
    print(f"  Min:    {stats['min']:.2f}")
    print(f"  Max:    {stats['max']:.2f}")

    print(f"\nTarget Performance:")
    print(f"  Latency P95:  <20ms  {'✓ PASS' if stats['p95'] < 20 else '✗ FAIL'}")
    print(f"  Latency Mean: <15ms  {'✓ PASS' if stats['mean'] < 15 else '✗ FAIL'}")

    print("\n" + "=" * 60)
    print("Test completed successfully!")
    print("=" * 60)

    return 0


if __name__ == '__main__':
    sys.exit(main())
