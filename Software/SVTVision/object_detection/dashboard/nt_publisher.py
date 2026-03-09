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
/SVTVision/timestamp_ms                    integer  monotonic ms — check for staleness on robot side

/SVTVision/nearest_ball/detected           boolean
/SVTVision/nearest_ball/track_id           integer
/SVTVision/nearest_ball/distance_m         double   (metres)
/SVTVision/nearest_ball/bearing_deg        double   (degrees, + = right of centre)
/SVTVision/nearest_ball/confidence         double   (0–1)
/SVTVision/nearest_ball/pixel_x            double
/SVTVision/nearest_ball/pixel_y            double
/SVTVision/nearest_ball/vx                 double   (px/frame, Kalman velocity)
/SVTVision/nearest_ball/vy                 double
/SVTVision/nearest_ball/radius             integer  (pixels)

/SVTVision/ball_count                      integer
/SVTVision/cluster_count                   integer

/SVTVision/tracks/count                    integer  number of entries in arrays below
/SVTVision/tracks/ids                      integer[]
/SVTVision/tracks/x                        double[]
/SVTVision/tracks/y                        double[]
/SVTVision/tracks/vx                       double[]
/SVTVision/tracks/vy                       double[]
/SVTVision/tracks/distance_m               double[]
/SVTVision/tracks/confidence               double[]
/SVTVision/tracks/bearing_deg              double[]

/SVTVision/nearest_cluster/detected        boolean
/SVTVision/nearest_cluster/distance_m      double
/SVTVision/nearest_cluster/bearing_deg     double
/SVTVision/nearest_cluster/ball_count      integer
/SVTVision/nearest_cluster/pixel_x         double
/SVTVision/nearest_cluster/pixel_y         double

/SVTVision/pipeline/fps                    double
/SVTVision/pipeline/latency_ms             double
/SVTVision/pipeline/latency_p95_ms         double
/SVTVision/pipeline/latency_mean_ms        double
/SVTVision/pipeline/health                 string
/SVTVision/pipeline/detector               string
"""

import math
import time
from typing import Optional, List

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
                  'other devices connect with this machine\'s IP address')
        else:
            if server_host:
                self._inst.setServer(server_host, server_port)
                print(f'[NT] Client connecting to {server_host}:{server_port}')
            else:
                self._inst.setServerTeam(team_number)
                print(f'[NT] Client connecting to team {team_number} roboRIO')
            self._inst.startClient4('SVTVision')

        table = self._inst.getTable(self.TABLE)

        # Top-level timestamp for staleness detection on robot side
        self._pub_timestamp = table.getIntegerTopic('timestamp_ms').publish()

        # nearest_ball sub-table
        nb = table.getSubTable('nearest_ball')
        self._pub_detected    = nb.getBooleanTopic('detected').publish()
        self._pub_track_id    = nb.getIntegerTopic('track_id').publish()
        self._pub_distance    = nb.getDoubleTopic('distance_m').publish()
        self._pub_bearing     = nb.getDoubleTopic('bearing_deg').publish()
        self._pub_confidence  = nb.getDoubleTopic('confidence').publish()
        self._pub_pixel_x     = nb.getDoubleTopic('pixel_x').publish()
        self._pub_pixel_y     = nb.getDoubleTopic('pixel_y').publish()
        self._pub_nb_vx       = nb.getDoubleTopic('vx').publish()
        self._pub_nb_vy       = nb.getDoubleTopic('vy').publish()
        self._pub_nb_radius   = nb.getIntegerTopic('radius').publish()

        # scene-level counts
        self._pub_ball_count    = table.getIntegerTopic('ball_count').publish()
        self._pub_cluster_count = table.getIntegerTopic('cluster_count').publish()

        # all-tracks arrays (parallel, index-aligned, sorted nearest-first)
        tr = table.getSubTable('tracks')
        self._pub_tracks_count   = tr.getIntegerTopic('count').publish()
        self._pub_tracks_ids     = tr.getIntegerArrayTopic('ids').publish()
        self._pub_tracks_x       = tr.getDoubleArrayTopic('x').publish()
        self._pub_tracks_y       = tr.getDoubleArrayTopic('y').publish()
        self._pub_tracks_vx      = tr.getDoubleArrayTopic('vx').publish()
        self._pub_tracks_vy      = tr.getDoubleArrayTopic('vy').publish()
        self._pub_tracks_dist    = tr.getDoubleArrayTopic('distance_m').publish()
        self._pub_tracks_conf    = tr.getDoubleArrayTopic('confidence').publish()
        self._pub_tracks_bearing = tr.getDoubleArrayTopic('bearing_deg').publish()

        # nearest cluster
        nc = table.getSubTable('nearest_cluster')
        self._pub_nc_detected = nc.getBooleanTopic('detected').publish()
        self._pub_nc_dist     = nc.getDoubleTopic('distance_m').publish()
        self._pub_nc_bearing  = nc.getDoubleTopic('bearing_deg').publish()
        self._pub_nc_count    = nc.getIntegerTopic('ball_count').publish()
        self._pub_nc_x        = nc.getDoubleTopic('pixel_x').publish()
        self._pub_nc_y        = nc.getDoubleTopic('pixel_y').publish()

        # pipeline sub-table
        pipe = table.getSubTable('pipeline')
        self._pub_fps          = pipe.getDoubleTopic('fps').publish()
        self._pub_latency      = pipe.getDoubleTopic('latency_ms').publish()
        self._pub_latency_p95  = pipe.getDoubleTopic('latency_p95_ms').publish()
        self._pub_latency_mean = pipe.getDoubleTopic('latency_mean_ms').publish()
        self._pub_health       = pipe.getStringTopic('health').publish()
        self._pub_detector     = pipe.getStringTopic('detector').publish()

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
        tracks: Optional[List[dict]] = None,
        clusters: Optional[List[dict]] = None,
        timestamp_ms: Optional[int] = None,
        latency_p95_ms: float = 0.0,
        latency_mean_ms: float = 0.0,
    ) -> None:
        """
        Publish one telemetry snapshot.

        Args:
            nearest:        dict with keys x, y, distance_m, confidence, vx, vy,
                            radius, id — or None when no ball is visible.
            ball_count:     total confirmed tracks
            cluster_count:  total clusters
            fps / latency_ms / health: pipeline performance metrics
            detector_type:  'YOLO', 'HSV', 'YOLO+HSV', etc.
            focal_length_px:  camera focal length in pixels (for bearing calc)
            image_center_x:   horizontal centre of the image in pixels
            tracks:         full list of track dicts (sorted nearest-first)
            clusters:       full list of cluster dicts (sorted nearest-first)
            timestamp_ms:   monotonic timestamp in ms; robot checks for staleness
            latency_p95_ms: 95th-percentile pipeline latency
            latency_mean_ms: mean pipeline latency
        """
        if not self._enabled:
            return

        ts = timestamp_ms if timestamp_ms is not None else int(time.monotonic() * 1000)
        self._pub_timestamp.set(ts)

        detected = nearest is not None
        self._pub_detected.set(detected)
        self._pub_ball_count.set(ball_count)
        self._pub_cluster_count.set(cluster_count)
        self._pub_fps.set(float(fps))
        self._pub_latency.set(float(latency_ms))
        self._pub_latency_p95.set(float(latency_p95_ms))
        self._pub_latency_mean.set(float(latency_mean_ms))
        self._pub_health.set(str(health))
        self._pub_detector.set(str(detector_type))

        # ── Nearest ball ──────────────────────────────────────────────
        if detected:
            px = float(nearest.get('x', image_center_x))
            py = float(nearest.get('y', 0.0))
            bearing = math.degrees(math.atan2(px - image_center_x, focal_length_px))
            self._pub_distance.set(float(nearest.get('distance_m', 0.0)))
            self._pub_bearing.set(round(bearing, 2))
            self._pub_confidence.set(float(nearest.get('confidence', 0.0)))
            self._pub_pixel_x.set(px)
            self._pub_pixel_y.set(py)
            self._pub_nb_vx.set(float(nearest.get('vx', 0.0)))
            self._pub_nb_vy.set(float(nearest.get('vy', 0.0)))
            self._pub_nb_radius.set(int(nearest.get('radius', 0)))
            self._pub_track_id.set(int(nearest.get('id', -1)))
        else:
            self._pub_distance.set(0.0)
            self._pub_bearing.set(0.0)
            self._pub_confidence.set(0.0)
            self._pub_pixel_x.set(0.0)
            self._pub_pixel_y.set(0.0)
            self._pub_nb_vx.set(0.0)
            self._pub_nb_vy.set(0.0)
            self._pub_nb_radius.set(0)
            self._pub_track_id.set(-1)

        # ── All tracks (parallel arrays, sorted nearest-first) ────────
        tlist = tracks if tracks is not None else ([] if nearest is None else [nearest])
        self._pub_tracks_count.set(len(tlist))
        self._pub_tracks_ids.set([int(t.get('id', -1))          for t in tlist])
        self._pub_tracks_x.set([float(t.get('x', 0.0))          for t in tlist])
        self._pub_tracks_y.set([float(t.get('y', 0.0))          for t in tlist])
        self._pub_tracks_vx.set([float(t.get('vx', 0.0))        for t in tlist])
        self._pub_tracks_vy.set([float(t.get('vy', 0.0))        for t in tlist])
        self._pub_tracks_dist.set([float(t.get('distance_m', 0.0)) for t in tlist])
        self._pub_tracks_conf.set([float(t.get('confidence', 0.0)) for t in tlist])
        self._pub_tracks_bearing.set([
            round(math.degrees(math.atan2(
                float(t.get('x', image_center_x)) - image_center_x,
                focal_length_px
            )), 2)
            for t in tlist
        ])

        # ── Nearest cluster ───────────────────────────────────────────
        nc = clusters[0] if clusters else None
        if nc:
            cx = float(nc.get('x', image_center_x))
            self._pub_nc_detected.set(True)
            self._pub_nc_dist.set(float(nc.get('distance_m', 0.0)))
            self._pub_nc_bearing.set(round(math.degrees(
                math.atan2(cx - image_center_x, focal_length_px)), 2))
            self._pub_nc_count.set(int(nc.get('count', 0)))
            self._pub_nc_x.set(cx)
            self._pub_nc_y.set(float(nc.get('y', 0.0)))
        else:
            self._pub_nc_detected.set(False)
            self._pub_nc_dist.set(0.0)
            self._pub_nc_bearing.set(0.0)
            self._pub_nc_count.set(0)
            self._pub_nc_x.set(0.0)
            self._pub_nc_y.set(0.0)

    def stop(self) -> None:
        """Cleanly shut down the NT server/client."""
        if self._enabled:
            self._inst.stopServer()
            print('[NT] Server stopped')

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _publish_defaults(self) -> None:
        self._pub_timestamp.set(0)
        self._pub_detected.set(False)
        self._pub_track_id.set(-1)
        self._pub_distance.set(0.0)
        self._pub_bearing.set(0.0)
        self._pub_confidence.set(0.0)
        self._pub_pixel_x.set(0.0)
        self._pub_pixel_y.set(0.0)
        self._pub_nb_vx.set(0.0)
        self._pub_nb_vy.set(0.0)
        self._pub_nb_radius.set(0)
        self._pub_ball_count.set(0)
        self._pub_cluster_count.set(0)
        self._pub_tracks_count.set(0)
        self._pub_tracks_ids.set([])
        self._pub_tracks_x.set([])
        self._pub_tracks_y.set([])
        self._pub_tracks_vx.set([])
        self._pub_tracks_vy.set([])
        self._pub_tracks_dist.set([])
        self._pub_tracks_conf.set([])
        self._pub_tracks_bearing.set([])
        self._pub_nc_detected.set(False)
        self._pub_nc_dist.set(0.0)
        self._pub_nc_bearing.set(0.0)
        self._pub_nc_count.set(0)
        self._pub_nc_x.set(0.0)
        self._pub_nc_y.set(0.0)
        self._pub_fps.set(0.0)
        self._pub_latency.set(0.0)
        self._pub_latency_p95.set(0.0)
        self._pub_latency_mean.set(0.0)
        self._pub_health.set('INITIALIZING')
        self._pub_detector.set('unknown')
