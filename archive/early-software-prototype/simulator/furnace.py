"""Induction furnace simulator.

Stands in for the clip-on current sensors during the demo. It produces one
power reading per simulated second, following a realistic cycle for each
batch:

    charging (scrap loaded) -> melting -> holding -> tapping -> idle

Some batches have long holds (moulds not ready) and one melts during peak
hours, so the edge engine has something to catch. The operator can end a
hold early from the tablet ("Ready"), which this simulator honours.
"""
import math
import random
from datetime import datetime, timedelta

import config

# Minutes for each phase of each batch over a 12-hour shift starting 08:00.
DEFAULT_PLAN = [
    {"charge": 10, "melt": 50, "hold": 12, "tap": 6, "idle": 8},
    {"charge": 10, "melt": 50, "hold": 38, "tap": 6, "idle": 10},   # long hold
    {"charge": 10, "melt": 50, "hold": 18, "tap": 6, "idle": 8},
    {"charge": 10, "melt": 50, "hold": 46, "tap": 6, "idle": 12},   # very long hold
    {"charge": 10, "melt": 50, "hold": 15, "tap": 6, "idle": 8},
    {"charge": 10, "melt": 50, "hold": 30, "tap": 6, "idle": 10},   # long hold
    {"charge": 10, "melt": 50, "hold": 22, "tap": 6, "idle": 40},   # melts in evening peak
]
PHASES = ["charge", "melt", "hold", "tap", "idle"]


class FurnaceSimulator:
    def __init__(self, start: datetime, plan=None, seed: int = 7,
                 rated_kw: float = config.RATED_KW, hold_kw: float = config.HOLD_KW,
                 shift_hours: float = config.SHIFT_HOURS):
        self.start = start
        self.t = start
        self.end = start + timedelta(hours=shift_hours)
        self.plan = [dict(p) for p in (plan or DEFAULT_PLAN)]
        self.rng = random.Random(seed)
        self.rated_kw = rated_kw
        self.hold_kw = hold_kw
        self.batch = 0
        self.phase = "charge"
        self.elapsed = 0            # seconds spent in the current phase
        self.plan_done = False
        self.drift = 0.0

    # ------------------------------------------------------------ helpers
    @property
    def finished(self) -> bool:
        return self.t >= self.end

    def _phase_seconds(self) -> int:
        if self.plan_done:
            return 10 ** 9
        return int(self.plan[self.batch][self.phase] * 60)

    def _power(self) -> float:
        r = self.rng
        e = self.elapsed
        if self.plan_done or self.phase == "idle":
            return max(0.0, 5 + r.gauss(0, 1.5))
        if self.phase == "charge":
            return 38 + r.gauss(0, 4)
        if self.phase == "melt":
            if e < 180:                             # power ramps up over 3 minutes
                return 150 + (self.rated_kw - 150) * e / 180 + r.gauss(0, 8)
            self.drift = 0.98 * self.drift + r.gauss(0, 1.2)
            return self.rated_kw * 0.985 + self.drift + 6 * math.sin(e / 47) + r.gauss(0, 5)
        if self.phase == "hold":
            return self.hold_kw + r.gauss(0, 4)
        if self.phase == "tap":
            return 52 + r.gauss(0, 5)
        return 0.0

    # ------------------------------------------------------------ public
    def step(self):
        """Advance one second. Returns (timestamp, reading dict)."""
        kw = max(0.0, self._power())
        pf = 0.95 if kw > config.MELT_KW else 0.9 if kw > config.HOLD_KW_MIN else 0.8
        kva = kw / pf if pf else 0.0
        amps = kva * 1000 / (math.sqrt(3) * config.SUPPLY_VOLTAGE)
        ts = self.t
        reading = {"kw": round(kw, 2), "kva": round(kva, 2), "pf": pf,
                   "amps": round(amps, 1), "sim_phase": self.phase, "sim_batch": self.batch + 1}

        self.t += timedelta(seconds=1)
        self.elapsed += 1
        if self.elapsed >= self._phase_seconds():
            self._next_phase()
        return ts, reading

    def _next_phase(self):
        self.elapsed = 0
        i = PHASES.index(self.phase)
        if i < len(PHASES) - 1:
            self.phase = PHASES[i + 1]
        else:
            self.batch += 1
            self.phase = "charge"
            if self.batch >= len(self.plan):
                self.batch = len(self.plan) - 1
                self.phase = "idle"
                self.plan_done = True

    def end_hold(self) -> int:
        """Operator says moulds are ready: stop holding now.

        Returns the number of hold seconds avoided compared with the plan
        (used only to estimate savings in the demo).
        """
        if self.phase != "hold" or self.plan_done:
            return 0
        planned = self._phase_seconds()
        avoided = max(0, planned - self.elapsed)
        self.plan[self.batch]["hold"] = self.elapsed / 60
        self._next_phase()
        return avoided


def shift_start(date: datetime = None) -> datetime:
    """Datetime for today's shift start (from config.SHIFT_START)."""
    date = date or datetime.now()
    h, m = (int(x) for x in config.SHIFT_START.split(":"))
    return date.replace(hour=h, minute=m, second=0, microsecond=0)
