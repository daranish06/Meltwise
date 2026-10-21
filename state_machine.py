"""MeltWise edge engine.

Reads power readings (from the simulator today, from clip-on sensors or an
energy meter later) and works out, in real time:

* what the furnace is doing: idle, charging, melting, holding or tapping
* where each batch starts and ends, its energy and its rupee cost at the
  time-of-day tariff
* when holding has gone on too long, so the operator can be asked
  "Are moulds ready?"

It only needs the power signal. Nothing is wired into the furnace controls.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable, List, Optional

import config
from engine.tariff import band_at, rate_at

IDLE, CHARGING, MELTING, HOLDING, TAPPING = "IDLE", "CHARGING", "MELTING", "HOLDING", "TAPPING"
STATES = [IDLE, CHARGING, MELTING, HOLDING, TAPPING]


def classify(kw: float) -> str:
    """Raw power band for one reading."""
    if kw >= config.MELT_KW:
        return "melt"
    if kw >= config.HOLD_KW_MIN:
        return "hold"
    if kw >= config.ACTIVE_KW:
        return "low"
    return "off"


# Which state a sustained power band leads to, from each current state.
TRANSITIONS = {
    IDLE:     {"low": CHARGING, "hold": MELTING, "melt": MELTING},
    CHARGING: {"off": IDLE, "hold": MELTING, "melt": MELTING},
    MELTING:  {"hold": HOLDING, "low": TAPPING, "off": TAPPING},
    HOLDING:  {"melt": MELTING, "low": TAPPING, "off": TAPPING},
    TAPPING:  {"off": IDLE, "hold": MELTING, "melt": MELTING},
}


def _iso(ts: Optional[datetime]) -> Optional[str]:
    return ts.isoformat(timespec="seconds") if ts else None


@dataclass
class Batch:
    id: int
    start: datetime
    end: Optional[datetime] = None
    kwh: float = 0.0
    cost: float = 0.0
    melt_kwh: float = 0.0
    hold_kwh: float = 0.0
    tap_kwh: float = 0.0
    peak_kwh: float = 0.0
    melt_seconds: float = 0.0
    hold_seconds: float = 0.0
    extra_hold_kwh: float = 0.0
    extra_hold_cost: float = 0.0
    tonnes: float = config.BATCH_TONNES
    responses: List[str] = field(default_factory=list)

    @property
    def started_in_peak(self) -> bool:
        return band_at(self.start) == "peak"

    def to_dict(self) -> dict:
        return {
            "id": self.id, "start": _iso(self.start), "end": _iso(self.end),
            "open": self.end is None,
            "kwh": round(self.kwh, 1), "cost": round(self.cost, 2),
            "melt_kwh": round(self.melt_kwh, 1), "hold_kwh": round(self.hold_kwh, 1),
            "tap_kwh": round(self.tap_kwh, 1), "peak_kwh": round(self.peak_kwh, 1),
            "melt_minutes": round(self.melt_seconds / 60, 1),
            "hold_minutes": round(self.hold_seconds / 60, 1),
            "extra_hold_kwh": round(self.extra_hold_kwh, 1),
            "extra_hold_cost": round(self.extra_hold_cost, 2),
            "kwh_per_tonne": round(self.kwh / self.tonnes, 1) if self.tonnes else None,
            "started_in_peak": self.started_in_peak,
            "responses": list(self.responses),
        }


@dataclass
class Alert:
    id: int
    batch_id: int
    raised_at: datetime
    held_minutes: float
    status: str = "open"            # open | ready | delay | no_response
    responded_at: Optional[datetime] = None
    escalated: bool = False
    est_saving: float = 0.0          # rupees, estimate only

    def to_dict(self) -> dict:
        return {"id": self.id, "batch_id": self.batch_id, "raised_at": _iso(self.raised_at),
                "held_minutes": round(self.held_minutes, 1), "status": self.status,
                "responded_at": _iso(self.responded_at), "escalated": self.escalated,
                "est_saving": round(self.est_saving, 2)}


class Engine:
    def __init__(self, store=None, on_ready: Optional[Callable[[], int]] = None):
        self.store = store
        self.on_ready = on_ready           # called when operator taps Ready
        self.state = IDLE
        self.state_since: Optional[datetime] = None
        self.candidate: Optional[str] = None
        self.candidate_since: Optional[datetime] = None
        self.hold_start: Optional[datetime] = None
        self.batch: Optional[Batch] = None
        self.batches: List[Batch] = []
        self.alerts: List[Alert] = []
        self.active_alert: Optional[Alert] = None
        self.snooze_until: Optional[datetime] = None
        self.ready_acked = False
        self.last_ts: Optional[datetime] = None
        self.last_kw = 0.0
        self.between_kwh = 0.0             # energy used outside any batch
        self.between_cost = 0.0
        self.minutes = {}                  # minute key -> [kw_sum, n, {state: count}]
        self.events: List[dict] = []

    # ================================================================ input
    def ingest(self, ts: datetime, kw: float) -> None:
        """Feed one power reading (kW) taken at time ts."""
        dt = 1.0
        if self.last_ts is not None:
            dt = min(max((ts - self.last_ts).total_seconds(), 0.0), 60.0)
        self.last_ts, self.last_kw = ts, kw
        if self.state_since is None:
            self.state_since = ts

        self._update_state(ts, classify(kw))
        self._account(ts, kw, dt)
        self._check_alerts(ts)
        self._bucket(ts, kw)

    # ================================================================ states
    def _update_state(self, ts: datetime, band: str) -> None:
        target = TRANSITIONS[self.state].get(band)

        # long low-power period after tapping means the next charge has begun
        if self.state == TAPPING and band == "low" and \
                ts - self.state_since >= timedelta(minutes=config.TAP_MAX_MINUTES):
            self._transition(CHARGING, ts)
            return

        if target != self.candidate:
            self.candidate = target
            self.candidate_since = ts if target else None
        if self.candidate and ts - self.candidate_since >= timedelta(seconds=config.DWELL_SECONDS):
            self._transition(self.candidate, self.candidate_since)

    def _transition(self, new: str, at: datetime) -> None:
        old = self.state
        if self.batch and self.state_since:
            span = (at - self.state_since).total_seconds()
            if old == MELTING:
                self.batch.melt_seconds += span
            elif old == HOLDING:
                self.batch.hold_seconds += span

        if old == HOLDING and new != HOLDING:
            if self.active_alert:
                self._close_alert(self.active_alert, "no_response", at)
            self.snooze_until = None
            self.ready_acked = False
            self.hold_start = None

        if old == TAPPING and new in (IDLE, CHARGING, MELTING):
            self._close_batch(at)
        if new == MELTING and old in (IDLE, CHARGING, TAPPING):
            self._open_batch(at)
        if new == HOLDING:
            self.hold_start = at

        self.state, self.state_since = new, at
        self.candidate = self.candidate_since = None
        self._event(at, f"{old} -> {new}")

    def _open_batch(self, at: datetime) -> None:
        n = (self.batches[-1].id + 1) if self.batches else 1
        self.batch = Batch(id=n, start=at)
        self.batches.append(self.batch)
        self._event(at, f"batch {n} started")

    def _close_batch(self, at: datetime) -> None:
        if not self.batch:
            return
        self.batch.end = at
        self._event(at, f"batch {self.batch.id} closed: {self.batch.kwh:.0f} kWh, Rs {self.batch.cost:.0f}")
        if self.store:
            self.store.save_batch(self.batch.to_dict())
        self.batch = None

    # ================================================================ energy
    def _account(self, ts: datetime, kw: float, dt: float) -> None:
        kwh = kw * dt / 3600
        cost = kwh * rate_at(ts)
        b = self.batch
        if not b:
            self.between_kwh += kwh
            self.between_cost += cost
            return
        b.kwh += kwh
        b.cost += cost
        if band_at(ts) == "peak":
            b.peak_kwh += kwh
        if self.state == MELTING:
            b.melt_kwh += kwh
        elif self.state == HOLDING:
            b.hold_kwh += kwh
            if self.hold_start and ts - self.hold_start >= timedelta(minutes=config.ALLOWED_HOLD_MINUTES):
                b.extra_hold_kwh += kwh
                b.extra_hold_cost += cost
        elif self.state == TAPPING:
            b.tap_kwh += kwh

    # ================================================================ alerts
    def held_minutes(self, ts: Optional[datetime] = None) -> float:
        if self.state != HOLDING or not self.hold_start:
            return 0.0
        ts = ts or self.last_ts
        return (ts - self.hold_start).total_seconds() / 60

    def _check_alerts(self, ts: datetime) -> None:
        if self.state != HOLDING or not self.batch:
            return
        if self.active_alert:
            a = self.active_alert
            if not a.escalated and ts - a.raised_at >= timedelta(minutes=config.ESCALATE_MINUTES):
                a.escalated = True
                self._event(ts, f"alert {a.id} escalated to supervisor")
            return
        if self.ready_acked:            # operator already said Ready for this hold
            return
        if self.snooze_until and ts < self.snooze_until:
            return
        held = self.held_minutes(ts)
        if held >= config.HOLD_ALERT_MINUTES:
            a = Alert(id=len(self.alerts) + 1, batch_id=self.batch.id, raised_at=ts, held_minutes=held)
            self.alerts.append(a)
            self.active_alert = a
            self._event(ts, f"alert {a.id}: holding {held:.0f} min, asked 'Are moulds ready?'")

    def respond(self, alert_id: int, response: str) -> Optional[dict]:
        """Operator reply from the tablet: 'ready' or 'delay'."""
        a = self.active_alert
        if not a or a.id != alert_id or response not in ("ready", "delay"):
            return None
        ts = self.last_ts
        if response == "ready":
            self.ready_acked = True
            avoided_s = self.on_ready() if self.on_ready else 0
            a.est_saving = avoided_s / 3600 * max(self.last_kw, 0) * rate_at(ts)
        else:
            self.snooze_until = ts + timedelta(minutes=config.SNOOZE_MINUTES)
        self._close_alert(a, response, ts)
        return a.to_dict()

    def _close_alert(self, a: Alert, status: str, ts: datetime) -> None:
        a.status, a.responded_at = status, ts
        label = {"ready": "Ready", "delay": "Delayed", "no_response": "No reply"}[status]
        if a.escalated and status == "no_response":
            label = "No reply (escalated)"
        for b in reversed(self.batches):
            if b.id == a.batch_id:
                b.responses.append(label)
                break
        if self.store:
            self.store.save_alert(a.to_dict())
        self._event(ts, f"alert {a.id} closed: {label}")
        self.active_alert = None

    # ================================================================ reporting
    def _bucket(self, ts: datetime, kw: float) -> None:
        key = ts.strftime("%H:%M")
        b = self.minutes.setdefault(key, [0.0, 0, {}])
        b[0] += kw
        b[1] += 1
        b[2][self.state] = b[2].get(self.state, 0) + 1

    def series(self) -> List[dict]:
        out = []
        for key, (s, n, counts) in self.minutes.items():
            out.append({"t": key, "kw": round(s / n, 1), "state": max(counts, key=counts.get)})
        return out

    def _event(self, ts: datetime, text: str) -> None:
        self.events.append({"t": _iso(ts), "text": text})
        if self.store:
            self.store.save_event(_iso(ts), text)

    def batch_view(self, b: Batch) -> dict:
        """Batch as a dict, including the time spent so far in the current state."""
        d = b.to_dict()
        if b is self.batch and self.last_ts and self.state_since:
            span = (self.last_ts - self.state_since).total_seconds() / 60
            if self.state == MELTING:
                d["melt_minutes"] = round(d["melt_minutes"] + span, 1)
            elif self.state == HOLDING:
                d["hold_minutes"] = round(d["hold_minutes"] + span, 1)
        return d

    def batch_views(self) -> List[dict]:
        return [self.batch_view(b) for b in self.batches]

    def summary(self) -> dict:
        closed = [b for b in self.batches if b.end]
        allb = self.batches
        kwh = sum(b.kwh for b in allb)
        cost = sum(b.cost for b in allb)
        tonnes = sum(b.tonnes for b in closed)
        return {
            "batches_done": len(closed),
            "batches_total": len(allb),
            "kwh": round(kwh, 1),
            "cost": round(cost, 2),
            "between_batches_kwh": round(self.between_kwh, 1),
            "extra_hold_cost": round(sum(b.extra_hold_cost for b in allb), 2),
            "extra_hold_kwh": round(sum(b.extra_hold_kwh for b in allb), 1),
            "kwh_per_tonne": round(sum(b.kwh for b in closed) / tonnes, 1) if tonnes else None,
            "peak_batches": sum(1 for b in allb if b.started_in_peak),
            "peak_kwh": round(sum(b.peak_kwh for b in allb), 1),
            "alerts": len(self.alerts),
            "alerts_ready": sum(1 for a in self.alerts if a.status == "ready"),
            "alerts_unanswered": sum(1 for a in self.alerts if a.status == "no_response"),
            "est_saving": round(sum(a.est_saving for a in self.alerts), 2),
        }

    def snapshot(self) -> dict:
        ts = self.last_ts
        return {
            "time": _iso(ts),
            "kw": round(self.last_kw, 1),
            "state": self.state,
            "state_since": _iso(self.state_since),
            "state_minutes": round((ts - self.state_since).total_seconds() / 60, 1) if ts and self.state_since else 0,
            "held_minutes": round(self.held_minutes(), 1),
            "tariff_band": band_at(ts) if ts else "normal",
            "rate": round(rate_at(ts), 2) if ts else config.RATE_PER_KWH,
            "batch": self.batch_view(self.batch) if self.batch else None,
            "alert": self.active_alert.to_dict() if self.active_alert else None,
            "snoozed_until": _iso(self.snooze_until),
        }
