"""
Gimbal serial controller — SVTVision Dashboard
Adapted from Software/_archived_Apriltag_gimble_tracking/

Provides:
  connect(port=None)   — auto-detect or open specific port
  disconnect()
  send_pan_tilt(pan, tilt)
  get_state()          — dict with connected, port, pan, tilt, imu
  list_ports()         — list of available serial ports
  set_imu_callback(fn) — fn(imu_dict) called whenever IMU data arrives
"""

import os
import sys
import time
import struct
import threading
import concurrent.futures
from typing import Optional, Callable

try:
    import serial
    import serial.tools.list_ports as _list_ports_mod
    _SERIAL_AVAILABLE = True
except ImportError:
    serial = None
    _list_ports_mod = None
    _SERIAL_AVAILABLE = False

# ──────────────────────────────────────────
# Binary protocol (matches Apriltag gimbal FW)
# ──────────────────────────────────────────

STX = 0x02
ETX = 0x03
CMD_GET_IMU     = 126
CMD_PAN_TILT_ABS = 133
CMD_GET_FW_INFO  = 610
RSP_IMU          = 1002
RSP_FW_INFO      = 2610
MODEL_ID_TARGET  = 99
PROBE_TIMEOUT    = 2.0
BAUD             = 921600


def _crc8(data: bytes) -> int:
    crc = 0x00
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (0x07 ^ (crc << 1)) if (crc & 0x80) else (crc << 1)
        crc &= 0xFF
    return crc


def _build_frame(seq: int, type_id: int, payload: bytes = b"") -> bytes:
    length = 4 + len(payload)
    body = struct.pack("<BHH", length, seq & 0xFFFF, type_id & 0xFFFF) + payload
    return bytes([STX]) + body + bytes([_crc8(body), ETX])


def _parse_frame(data: bytes):
    if len(data) < 8 or data[0] != STX:
        return None
    length = data[1]
    if length < 4 or length > 251:
        return None
    frame_size = 4 + length
    if len(data) < frame_size or data[frame_size - 1] != ETX:
        return None
    body = data[1:frame_size - 2]
    if _crc8(body) != data[frame_size - 2]:
        return None
    seq    = struct.unpack_from("<H", body, 1)[0]
    tid    = struct.unpack_from("<H", body, 3)[0]
    pl     = body[5:5 + (length - 4)] if length > 4 else b""
    return seq, tid, pl


def _build_pan_tilt(seq: int, pan: float, tilt: float, spd: int = 3400, acc: int = 3000) -> bytes:
    return _build_frame(seq, CMD_PAN_TILT_ABS, struct.pack("<ffHH", pan, tilt, spd, acc))


def _decode_imu(payload: bytes) -> Optional[dict]:
    if len(payload) < 50:
        return None
    return {
        "roll":  struct.unpack_from("<f", payload,  0)[0],
        "pitch": struct.unpack_from("<f", payload,  4)[0],
        "yaw":   struct.unpack_from("<f", payload,  8)[0],
        "ax":    struct.unpack_from("<f", payload, 12)[0],
        "ay":    struct.unpack_from("<f", payload, 16)[0],
        "az":    struct.unpack_from("<f", payload, 20)[0],
    }


def _decode_fw_info(payload: bytes) -> Optional[dict]:
    try:
        if len(payload) >= 70:
            return {
                "active_slot": payload[0],
                "model_id":    payload[5],
                "version_a":   payload[6:38].rstrip(b"\x00").decode("utf-8", errors="replace"),
                "version_b":   payload[38:70].rstrip(b"\x00").decode("utf-8", errors="replace"),
            }
        if len(payload) >= 65:
            return {
                "active_slot": payload[0],
                "model_id":    None,
                "version_a":   payload[1:33].rstrip(b"\x00").decode("utf-8", errors="replace"),
                "version_b":   payload[33:65].rstrip(b"\x00").decode("utf-8", errors="replace"),
            }
    except (struct.error, UnicodeDecodeError):
        pass
    return None


# ──────────────────────────────────────────
# Module State
# ──────────────────────────────────────────

_lock        = threading.Lock()   # guards _serial reference + module state
_write_lock  = threading.Lock()   # serializes all serial port writes (prevents frame interleaving)
_serial      = None
_running     = False
_rx_buf      = bytearray()
_seq         = 0
_connected   = False
_port_name   = ""
_current_pan  = 0.0
_current_tilt = 42.0
_last_imu    = None
_last_tx_log_time = 0.0   # throttle serial TX log messages
_TX_LOG_INTERVAL  = 0.5   # max 2x/second during continuous D-pad hold
_imu_cb: Optional[Callable] = None   # called with imu dict when new data arrives
_state_cb: Optional[Callable] = None  # called with state dict on connect/disconnect
_log_cb: Optional[Callable] = None   # called with (msg, level) for dashboard console


def set_imu_callback(fn: Callable):
    global _imu_cb
    _imu_cb = fn


def set_state_callback(fn: Callable):
    global _state_cb
    _state_cb = fn


def set_log_callback(fn: Callable):
    global _log_cb
    _log_cb = fn


def _log(msg: str, level: str = "info"):
    print(msg)
    if _log_cb:
        try:
            _log_cb(msg, level)
        except Exception:
            pass


def _next_seq() -> int:
    global _seq
    _seq = (_seq + 1) & 0xFFFF
    return _seq


def _emit_state(connected: bool, port: str = "", error: str = ""):
    if _state_cb:
        try:
            _state_cb({"connected": connected, "port": port, "error": error,
                       "pan": _current_pan, "tilt": _current_tilt})
        except Exception:
            pass


# ──────────────────────────────────────────
# Background Threads
# ──────────────────────────────────────────

def _find_stx(data: bytes) -> int:
    try:
        return data.index(STX)
    except ValueError:
        return -1


def _process_rx():
    global _last_imu
    while len(_rx_buf) >= 8:
        idx = _find_stx(bytes(_rx_buf))
        if idx < 0:
            _rx_buf.clear()
            return
        if idx > 0:
            del _rx_buf[:idx]
        length = _rx_buf[1]
        if length < 4 or length > 251:
            _rx_buf.pop(0)
            continue
        frame_size = 4 + length
        if len(_rx_buf) < frame_size:
            return
        frame_bytes = bytes(_rx_buf[:frame_size])
        result = _parse_frame(frame_bytes)
        del _rx_buf[:frame_size]
        if result is None:
            continue
        _, tid, payload = result
        if tid == RSP_IMU:
            imu = _decode_imu(payload)
            if imu:
                _last_imu = imu
                if _imu_cb:
                    try:
                        _imu_cb(imu)
                    except Exception:
                        pass
    if len(_rx_buf) > 4096:
        _rx_buf.clear()


def _read_loop():
    global _rx_buf, _connected
    while _running and _serial and getattr(_serial, "is_open", False):
        try:
            chunk = _serial.read(256)
            if chunk:
                _rx_buf.extend(chunk)
                _process_rx()
        except Exception:
            break
        time.sleep(0.001)
    # Serial error or intentional stop — notify if we were connected
    if _connected and _running:
        _connected = False
        _log("[Gimbal] Connection lost (read error)", "err")
        _emit_state(False, error="Connection lost")


def _poll_imu_loop():
    while _running and _serial and getattr(_serial, "is_open", False):
        try:
            frame = _build_frame(_next_seq(), CMD_GET_IMU)
            with _write_lock:
                if _serial and getattr(_serial, "is_open", False):
                    _serial.write(frame)
        except Exception:
            break
        time.sleep(0.04)   # 25 Hz


# ──────────────────────────────────────────
# Port Discovery & Probing
# ──────────────────────────────────────────

def list_ports() -> list:
    result = []
    if _list_ports_mod:
        try:
            for p in _list_ports_mod.comports():
                result.append({"device": p.device, "description": p.description or ""})
        except Exception:
            pass
    return result


def _probe_one(port: str):
    """Open port, send FW_INFO, return (serial_obj, fw_info) or (None, None)."""
    if not _SERIAL_AVAILABLE:
        return None, None
    try:
        ser = serial.Serial(port, BAUD, timeout=0.05)
        ser.reset_input_buffer()
        ser.write(_build_frame(_next_seq(), CMD_GET_FW_INFO))
        ser.write(_build_frame(_next_seq(), CMD_GET_IMU))
        deadline = time.time() + PROBE_TIMEOUT
        buf = bytearray()
        while time.time() < deadline:
            chunk = ser.read(256)
            if chunk:
                buf.extend(chunk)
            while len(buf) >= 8:
                idx = _find_stx(bytes(buf))
                if idx < 0:
                    buf.clear()
                    break
                if idx > 0:
                    del buf[:idx]
                length = buf[1]
                if length < 4 or length > 251:
                    buf.pop(0)
                    continue
                frame_size = 4 + length
                if len(buf) < frame_size:
                    break
                frame_bytes = bytes(buf[:frame_size])
                r = _parse_frame(frame_bytes)
                del buf[:frame_size]
                if r is None:
                    continue
                _, tid, payload = r
                if tid == RSP_FW_INFO and len(payload) >= 65:
                    fw = _decode_fw_info(payload)
                    if fw:
                        mid = fw.get("model_id")
                        if mid == MODEL_ID_TARGET or mid is None:
                            ser.timeout = 0.02
                            return ser, fw
                elif tid == RSP_IMU and len(payload) >= 50:
                    # IMU response also confirms gimbal
                    ser.timeout = 0.02
                    return ser, {"model_id": None, "version_a": "unknown"}
        ser.close()
    except Exception:
        pass
    return None, None


# ──────────────────────────────────────────
# Public API
# ──────────────────────────────────────────

def connect(port: str = None) -> tuple:
    """
    Connect to gimbal. If port is None, auto-detect.
    Returns (ok: bool, port: str, fw_info: dict|None).
    """
    global _serial, _running, _rx_buf, _connected, _port_name
    disconnect()

    if not _SERIAL_AVAILABLE:
        _log("[Gimbal] pyserial not installed", "err")
        return False, "", None

    # Auto-detect
    if port is None:
        ports = [p["device"] for p in list_ports()]
        if not ports:
            _log("[Gimbal] No serial ports found", "warn")
            return False, "", None
        _log(f"[Gimbal] Probing {len(ports)} port(s): {', '.join(ports)}", "info")

        result_ser = result_port = result_fw = None
        others = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(16, len(ports))) as ex:
            futures = {ex.submit(_probe_one, p): p for p in ports}
            for fut in concurrent.futures.as_completed(futures):
                ser, fw = fut.result()
                if ser and fw and result_ser is None:
                    result_ser, result_port, result_fw = ser, futures[fut], fw
                elif ser:
                    others.append(ser)
        for s in others:
            try:
                s.close()
            except Exception:
                pass
        if result_ser is None:
            _log("[Gimbal] No gimbal found on any port", "err")
            return False, "", None
    else:
        _log(f"[Gimbal] Probing {port} ...", "info")
        result_ser, result_fw = _probe_one(port)
        result_port = port
        if result_ser is None:
            _log(f"[Gimbal] No gimbal on {port}", "err")
            return False, port, None

    with _lock:
        _serial = result_ser
        _rx_buf.clear()
        _running = True
        _connected = True
        _port_name = result_port

    threading.Thread(target=_read_loop, daemon=True).start()
    threading.Thread(target=_poll_imu_loop, daemon=True).start()

    _log(f"[Gimbal] Connected on {result_port}", "ok")
    _emit_state(True, result_port)
    return True, result_port, result_fw


def disconnect():
    global _serial, _running, _connected, _port_name
    with _lock:
        _running = False
    time.sleep(0.25)
    with _lock:
        if _serial and getattr(_serial, "is_open", False):
            try:
                _serial.close()
            except Exception:
                pass
        _serial = None
        _connected = False
        _port_name = ""
    _log("[Gimbal] Disconnected", "warn")
    _emit_state(False)


def send_pan_tilt(pan: float, tilt: float) -> bool:
    global _current_pan, _current_tilt, _last_tx_log_time
    with _lock:
        ser = _serial
    if not ser or not getattr(ser, "is_open", False):
        return False
    try:
        frame = _build_pan_tilt(_next_seq(), pan, tilt)
        with _write_lock:
            ser.write(frame)
        _current_pan  = pan
        _current_tilt = tilt
        # Throttled log so continuous D-pad hold doesn't flood the console
        now = time.monotonic()
        if now - _last_tx_log_time >= _TX_LOG_INTERVAL:
            _last_tx_log_time = now
            _log(f"[Serial] TX → pan={pan:.1f}°  tilt={tilt:.1f}°", "ok")
        return True
    except Exception:
        return False


def get_state() -> dict:
    return {
        "connected": _connected,
        "port":      _port_name,
        "pan":       _current_pan,
        "tilt":      _current_tilt,
        "imu":       _last_imu,
    }
