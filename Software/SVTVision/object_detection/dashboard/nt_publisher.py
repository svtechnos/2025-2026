"""
SVTVision NetworkTables Publisher

Broadcasts detection results over NetworkTables 4 (NT4) so any
WPILib-compatible client on the same LAN can consume them.

By default this laptop runs as an NT server on port 5810.
The receiving laptop connects as a client using this machine's IP
(e.g. in OutlineViewer: connect to 192.168.1.x).

To swap to client mode (connecting to a roboRIO on the field):
    NTPublisher(server_mode=False, team_number=9202)

NT table layout
───────────────
/SVTVision/nearest_ball/detected        boolean
/SVTVision/nearest_ball/distance_m      double   (metres)
/SVTVision/nearest_ball/bearing_deg     double   (degrees, + = right of centre)
/SVTVision/nearest_ball/confidence      double   (0–1)
/SVTVision/nearest_ball/pixel_x         double
/SVTVision/nearest_ball/pixel_y         double
/SVTVision/ball_count                   integer
/SVTVision/cluster_count                integer
/SVTVision/pipeline/fps                 double
/SVTVision/pipeline/latency_ms          double
/SVTVision/pipeline/health              string
/SVTVision/pipeline/detector            string
"""

import math
import random as _random
from typing import Optional

try:
    import ntcore
    _NTCORE_AVAILABLE = True
except ImportError:
    _NTCORE_AVAILABLE = False
    print(
        '[NT] robotpy-ntcore not installed — NetworkTables disabled.\n'
        '     Install with: pip install robotpy-ntcore'
    )


class NTPublisher:
    """
    Wraps NT4 publishing for SVTVision detection data.

    Call update() on each telemetry tick (10 Hz is sufficient).
    Thread-safe: ntcore handles its own internal locking.
    """

    TABLE = 'SVTVision'

    def __init__(self, server_mode: bool = True, team_number: int = 9202,
                 server_host: str = None, server_port: int = 5810):
        """
        Args:
            server_mode:  True  → this machine is the NT server.
                          False → this machine is a client connecting to
                                  server_host (or the roboRIO if server_host
                                  is None).
            team_number:  FRC team number, used for roboRIO mDNS when
                          server_host is None and server_mode=False.
            server_host:  Explicit hostname/IP to connect to (client mode).
                          Overrides team_number-based mDNS lookup.
            server_port:  NT port on the remote server (default 5810).
        """
        if not _NTCORE_AVAILABLE:
            self._enabled = False
            return

        self._enabled = True
        self._inst = ntcore.NetworkTableInstance.getDefault()

        if server_mode:
            self._inst.startServer()
            print('[NT] Server started on port 5810 — '
                  'other laptop connects with this machine\'s IP address')
        else:
            if server_host:
                self._inst.setServer(server_host, server_port)
                print(f'[NT] Client connecting to {server_host}:{server_port}')
            else:
                self._inst.setServerTeam(team_number)
                print(f'[NT] Client connecting to team {team_number} roboRIO')
            self._inst.startClient4('SVTVision')

        table = self._inst.getTable(self.TABLE)

        # nearest_ball sub-table
        nb = table.getSubTable('nearest_ball')
        self._pub_detected   = nb.getBooleanTopic('detected').publish()
        self._pub_distance   = nb.getDoubleTopic('distance_m').publish()
        self._pub_bearing    = nb.getDoubleTopic('bearing_deg').publish()
        self._pub_confidence = nb.getDoubleTopic('confidence').publish()
        self._pub_pixel_x    = nb.getDoubleTopic('pixel_x').publish()
        self._pub_pixel_y    = nb.getDoubleTopic('pixel_y').publish()

        # scene-level counts
        self._pub_ball_count    = table.getIntegerTopic('ball_count').publish()
        self._pub_cluster_count = table.getIntegerTopic('cluster_count').publish()

        # random topic
        self._pub_random = table.getDoubleTopic('random').publish()

        # hello world
        self._pub_hello = table.getStringTopic('hello').publish()
        self._pub_hello.set('Hello from SVTVision!')

        # pipeline sub-table
        pipe = table.getSubTable('pipeline')
        self._pub_fps      = pipe.getDoubleTopic('fps').publish()
        self._pub_latency  = pipe.getDoubleTopic('latency_ms').publish()
        self._pub_health   = pipe.getStringTopic('health').publish()
        self._pub_detector = pipe.getStringTopic('detector').publish()

        self._publish_defaults()
        print(f'[NT] Publishers ready under /{self.TABLE}/')

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def update(
        self,
        nearest: Optional[dict],
        ball_count: int,
        cluster_count: int,
        fps: float,
        latency_ms: float,
        health: str,
        detector_type: str = 'unknown',
        focal_length_px: float = 1000.0,
        image_center_x: float = 640.0,
    ) -> None:
        """
        Publish one telemetry snapshot.

        Args:
            nearest:        dict with keys x, y, distance_m, confidence
                            (same format as tracks_payload[0] in server.py),
                            or None when no ball is visible.
            ball_count:     total confirmed tracks
            cluster_count:  total clusters
            fps / latency_ms / health: pipeline performance metrics
            detector_type:  'YOLO', 'HSV', 'YOLO+HSV', etc.
            focal_length_px:  camera focal length in pixels (for bearing calc)
            image_center_x:   horizontal centre of the image in pixels
        """
        if not self._enabled:
            return

        detected = nearest is not None
        self._pub_detected.set(detected)
        self._pub_ball_count.set(ball_count)
        self._pub_cluster_count.set(cluster_count)
        self._pub_random.set(_random.random())
        self._pub_fps.set(float(fps))
        self._pub_latency.set(float(latency_ms))
        self._pub_health.set(str(health))
        self._pub_detector.set(str(detector_type))

        if detected:
            px = float(nearest.get('x', image_center_x))
            py = float(nearest.get('y', 0.0))
            # Positive bearing = ball to the right of image centre
            bearing = math.degrees(math.atan2(px - image_center_x, focal_length_px))
            self._pub_distance.set(float(nearest.get('distance_m', 0.0)))
            self._pub_bearing.set(round(bearing, 2))
            self._pub_confidence.set(float(nearest.get('confidence', 0.0)))
            self._pub_pixel_x.set(px)
            self._pub_pixel_y.set(py)
        else:
            self._pub_distance.set(0.0)
            self._pub_bearing.set(0.0)
            self._pub_confidence.set(0.0)
            self._pub_pixel_x.set(0.0)
            self._pub_pixel_y.set(0.0)

    def stop(self) -> None:
        """Cleanly shut down the NT server/client."""
        if self._enabled:
            self._inst.stopServer()
            print('[NT] Server stopped')

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _publish_defaults(self) -> None:
        self._pub_detected.set(False)
        self._pub_distance.set(0.0)
        self._pub_bearing.set(0.0)
        self._pub_confidence.set(0.0)
        self._pub_pixel_x.set(0.0)
        self._pub_pixel_y.set(0.0)
        self._pub_ball_count.set(0)
        self._pub_cluster_count.set(0)
        self._pub_random.set(0.0)
        self._pub_fps.set(0.0)
        self._pub_latency.set(0.0)
        self._pub_health.set('INITIALIZING')
        self._pub_detector.set('unknown')
