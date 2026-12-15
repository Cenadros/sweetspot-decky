#!/usr/bin/env python3
"""FPS de un juego medidos por gamescope (protocolo Wayland gamescope_control, v6+).

Uso: fpsprobe.py APPID SEGUNDOS  ->  imprime JSON {"fps", "low", "frames", "windows"} o {"error"}.

gamescope responde a request_app_performance_stats(app_id) con un evento app_performance_stats
(app_id, frametime_ns) por cada fotograma presentado; cada respuesta consume la petición, así que se
vuelve a pedir en cuanto llega. Se ejecuta como proceso aparte (python del sistema) para que el
intérprete del plugin, ocupado con otras cosas, no llegue tarde y pierda fotogramas.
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
    """Busca gamescope_control en el registro y lo enlaza. False si no existe o es antiguo."""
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
    frames = []                       # (instante, duración del fotograma en ns)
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
    finally:
        conn.s.close()
    # Descarta lo que haya llegado antes de la primera respuesta completa (el primer valor puede ser antiguo)
    frames = frames[1:]
    if len(frames) < 3:
        return {"fps": None, "low": None, "frames": len(frames), "windows": []}
    total = sum(ft for _, ft in frames)
    fps = len(frames) * 1e9 / total if total else None
    worst = sorted((ft for _, ft in frames), reverse=True)
    k = max(1, len(worst) // 100)                       # 1 % de los fotogramas más lentos
    low = 1e9 / (sum(worst[:k]) / k) if worst[0] else None
    windows, t0 = [], frames[0][0]
    while t0 < frames[-1][0]:
        w = [ft for t, ft in frames if t0 <= t < t0 + WINDOW_S]
        if w and sum(w):
            windows.append(round(len(w) * 1e9 / sum(w), 1))
        t0 += WINDOW_S
    return {"fps": round(fps, 1) if fps else None, "low": round(low, 1) if low else None,
            "frames": len(frames), "windows": windows}


if __name__ == "__main__":
    try:
        print(json.dumps(measure(int(sys.argv[1]), float(sys.argv[2]))))
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}))
