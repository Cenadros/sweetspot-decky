#!/usr/bin/env python3
"""A game's FPS as measured by gamescope (gamescope_control Wayland protocol, v6+).

Usage: fpsprobe.py APPID SECONDS  ->  prints JSON {"fps", "low", "frames", "windows"} or {"error"}.

gamescope answers request_app_performance_stats(app_id) with an app_performance_stats event
(app_id, frametime_ns) for each presented frame; each answer consumes the request, so it is
requested again as soon as one arrives. Runs as a separate process (system python) so the
plugin's interpreter, busy with other things, doesn't fall behind and drop frames.
"""

import glob
import json
import os
import socket
import struct
import sys
import time

DISPLAY, REGISTRY, SYNC, CONTROL = 1, 2, 3, 4
REQ_PERF = 6          # gamescope_control.request_app_performance_stats
EVT_PERF = 3          # gamescope_control.app_performance_stats
MIN_VERSION = 6
WINDOW_S = 0.5


def _msg(obj, opcode, payload=b""):
    return struct.pack("<IHH", obj, opcode, 8 + len(payload)) + payload


def _wl_str(text):
    raw = text.encode() + b"\0"
    return struct.pack("<I", len(raw)) + raw + b"\0" * (-len(raw) % 4)


class Conn:
    def __init__(self, path):
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.s.connect(path)
        self.buf = b""

    def send(self, data):
        self.s.sendall(data)

    def events(self, timeout):
        self.s.settimeout(timeout)
        try:
            chunk = self.s.recv(65536)
        except socket.timeout:
            return []
        if not chunk:
            raise ConnectionError("gamescope cerró la conexión")
        self.buf += chunk
        out = []
        while len(self.buf) >= 8:
            obj, opcode, size = struct.unpack_from("<IHH", self.buf)
            if size < 8 or len(self.buf) < size:
                break
            out.append((obj, opcode, self.buf[8:size]))
            self.buf = self.buf[size:]
        return out


def _bind(conn):
    """Find gamescope_control in the registry and bind it. False if missing or too old."""
    conn.send(_msg(DISPLAY, 1, struct.pack("<I", REGISTRY)))   # wl_display.get_registry
    conn.send(_msg(DISPLAY, 0, struct.pack("<I", SYNC)))       # wl_display.sync
    found, end = None, time.monotonic() + 2
    while time.monotonic() < end:
        evs = conn.events(0.5)
        done = False
        for obj, opcode, data in evs:
            if obj == REGISTRY and opcode == 0:                # wl_registry.global
                name, = struct.unpack_from("<I", data)
                ln, = struct.unpack_from("<I", data, 4)
                iface = data[8:8 + ln - 1].decode(errors="replace")
                ver, = struct.unpack_from("<I", data, 8 + ((ln + 3) & ~3))
                if iface == "gamescope_control":
                    found = (name, ver)
            elif obj == SYNC:
                done = True
        if done:
            break
    if not found or found[1] < MIN_VERSION:
        return False
    name, ver = found
    conn.send(_msg(REGISTRY, 0, struct.pack("<I", name) + _wl_str("gamescope_control")
                   + struct.pack("<II", min(ver, 7), CONTROL)))
    return True


def windows_of(frames, end=0.0):
    """The FPS of each whole half-second: [(when it arrived, how long it took in ns)] → [FPS]. What's left at the end
    (a few frames) isn't one: a single slow frame there would read as the slowest half-second of the session. One with no
    frame at all belongs to the frame everyone was waiting for: skipped, the longest freezes would leave no trace. end: when it stopped looking; frozen until then for a whole
    half-second or more, what's left counts too, by the frames that did arrive."""
    out, t0 = [], frames[0][0] if frames else 0
    while frames and t0 + WINDOW_S <= frames[-1][0]:
        w = [ft for t, ft in frames if t0 <= t < t0 + WINDOW_S]
        if w and sum(w):
            out.append(round(len(w) * 1e9 / sum(w), 1))
        elif not w and (late := next((ft for t, ft in frames if t >= t0 + WINDOW_S and ft), None)):
            out.append(max(0.1, round(1e9 / late, 1)))
        t0 += WINDOW_S
    while frames and end - frames[-1][0] >= WINDOW_S and t0 + WINDOW_S <= end:
        out.append(max(0.1, round(sum(1 for t, _ in frames if t0 <= t < t0 + WINDOW_S) / WINDOW_S, 1)))
        t0 += WINDOW_S
    return out


def measure(appid, seconds):
    rt = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    paths = sorted(p for p in glob.glob(os.path.join(rt, "gamescope-[0-9]*")) if not p.endswith((".lock", "-ei")))
    conn = None
    for p in paths:
        try:
            c = Conn(p)
            if _bind(c):
                conn = c
                break
            c.s.close()
        except (OSError, struct.error, ConnectionError):
            continue
    if conn is None:
        return {"error": "gamescope sin protocolo de rendimiento"}
    app = appid & 0xFFFFFFFF
    frames = []                       # (timestamp, frame duration in ns)
    ask = lambda: conn.send(_msg(CONTROL, REQ_PERF, struct.pack("<I", app)))
    ask()
    asked = start = time.monotonic()
    end = start + seconds
    try:
        while time.monotonic() < end:
            got = False
            for obj, opcode, data in conn.events(0.2):
                if obj == CONTROL and opcode == EVT_PERF and len(data) >= 12:
                    who, lo, hi = struct.unpack_from("<III", data)
                    if who == app:
                        frames.append((time.monotonic(), hi << 32 | lo))
                        got = True
            if got or time.monotonic() - asked > 1.0:
                ask()
                asked = time.monotonic()
    except (OSError, ConnectionError, struct.error) as e:
        if not frames:
            return {"error": str(e)}
        end = 0.0  # gamescope went away, not the game: nothing after it is a freeze
    finally:
        conn.s.close()
    # Drop whatever arrived before the first complete answer (the first value may be stale)
    frames = frames[1:]
    if len(frames) < 3:
        return {"fps": None, "low": None, "frames": len(frames), "windows": []}
    total = sum(ft for _, ft in frames)
    fps = len(frames) * 1e9 / total if total else None
    worst = sorted((ft for _, ft in frames), reverse=True)
    k = max(1, len(worst) // 100)                       # slowest 1% of frames
    low = 1e9 / (sum(worst[:k]) / k) if worst[0] else None
    windows = windows_of(frames, end)
    return {"fps": round(fps, 1) if fps else None, "low": round(low, 1) if low else None,
            "frames": len(frames), "windows": windows}


if __name__ == "__main__":
    try:
        print(json.dumps(measure(int(sys.argv[1]), float(sys.argv[2]))))
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}))
