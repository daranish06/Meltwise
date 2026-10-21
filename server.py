"""Demo server: runs the simulator and edge engine in the background and
serves the operator tablet screen and the owner dashboard.

Uses only the Python standard library, so it runs on any laptop with
Python 3.9+ and no internet.
"""
import json
import os
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import config
from engine.state_machine import Engine
from engine.store import Store
from simulator.furnace import FurnaceSimulator, shift_start

ROOT = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(ROOT, "web")
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "application/javascript",
         ".svg": "image/svg+xml", ".png": "image/png"}


class Runtime:
    """Holds the simulator, engine and database, and advances them in real time."""

    def __init__(self, speed: int = config.DEFAULT_SPEED, seed: int = 7, db_path: str = config.DB_PATH):
        self.lock = threading.RLock()
        self.seed = seed
        self.speed = speed
        self.store = Store(os.path.join(ROOT, db_path) if db_path != ":memory:" else db_path)
        self.reset()

    def reset(self) -> None:
        with self.lock:
            self.store.clear()
            self.sim = FurnaceSimulator(shift_start(), seed=self.seed)
            self.engine = Engine(self.store, on_ready=self.sim.end_hold)
            self.running = False
            self._carry = 0.0

    def advance(self, seconds: int) -> None:
        for _ in range(seconds):
            if self.sim.finished:
                self.running = False
                break
            ts, r = self.sim.step()
            self.store.add_reading(ts.isoformat(timespec="seconds"), r)
            self.engine.ingest(ts, r["kw"])
        self.store.commit()

    def loop(self) -> None:
        tick = 0.1
        while True:
            time.sleep(tick)
            with self.lock:
                if not self.running:
                    continue
                self._carry += self.speed * tick
                n = int(self._carry)
                self._carry -= n
                self.advance(n)

    def live(self) -> dict:
        with self.lock:
            e = self.engine
            return {
                "running": self.running,
                "finished": self.sim.finished,
                "speed": self.speed,
                "shift_start": self.sim.start.isoformat(timespec="seconds"),
                "shift_end": self.sim.end.isoformat(timespec="seconds"),
                "live": e.snapshot(),
                "summary": e.summary(),
                "batches": e.batch_views(),
                "alerts": [a.to_dict() for a in e.alerts][-8:],
                "events": e.events[-12:],
                "series": e.series(),
                "config": {
                    "rated_kw": config.RATED_KW, "hold_kw": config.HOLD_KW,
                    "rate": config.RATE_PER_KWH, "peak_multiplier": config.PEAK_MULTIPLIER,
                    "peak_windows": config.PEAK_WINDOWS, "alert_minutes": config.HOLD_ALERT_MINUTES,
                    "allowed_hold_minutes": config.ALLOWED_HOLD_MINUTES,
                    "snooze_minutes": config.SNOOZE_MINUTES,
                },
            }


RT: Runtime = None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):          # keep the console quiet
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _file(self, name):
        path = os.path.normpath(os.path.join(WEB, name))
        if not path.startswith(WEB) or not os.path.isfile(path):
            return self._json({"error": "not found"}, 404)
        with open(path, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", TYPES.get(os.path.splitext(path)[1], "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return {}

    def do_GET(self):
        p = urlparse(self.path).path
        if p == "/api/live":
            return self._json(RT.live())
        if p in ("/", "/index.html"):
            return self._file("index.html")
        if p in ("/operator", "/dashboard"):
            return self._file(p[1:] + ".html")
        return self._file(p.lstrip("/"))

    def do_POST(self):
        p = urlparse(self.path).path
        data = self._body()
        if p == "/api/control":
            with RT.lock:
                action = data.get("action")
                if action == "play":
                    if RT.sim.finished:
                        RT.reset()
                    RT.running = True
                elif action == "pause":
                    RT.running = False
                elif action == "reset":
                    RT.reset()
                elif action == "skip":            # jump forward N simulated minutes
                    RT.advance(int(data.get("minutes", 10)) * 60)
                if "speed" in data:
                    RT.speed = max(1, min(int(data["speed"]), 1200))
            return self._json({"ok": True, "running": RT.running, "speed": RT.speed})
        if p == "/api/respond":
            with RT.lock:
                result = RT.engine.respond(int(data.get("alert_id", 0)), data.get("response", ""))
            if result is None:
                return self._json({"ok": False, "error": "No open alert with that id"}, 409)
            return self._json({"ok": True, "alert": result})
        return self._json({"error": "not found"}, 404)


def serve(port: int = 8000, speed: int = config.DEFAULT_SPEED, seed: int = 7, autoplay: bool = True,
          host: str = "0.0.0.0"):
    global RT
    RT = Runtime(speed=speed, seed=seed)
    RT.running = autoplay
    threading.Thread(target=RT.loop, daemon=True).start()
    httpd = ThreadingHTTPServer((host, port), Handler)
    return httpd
