"""Tests for the MeltWise edge engine.  Run:  python -m unittest -v"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import config  # noqa: E402
from engine.state_machine import Engine, HOLDING, classify  # noqa: E402
from engine.tariff import band_at, rate_at  # noqa: E402
from simulator.furnace import DEFAULT_PLAN, FurnaceSimulator, shift_start  # noqa: E402

DAY = datetime(2026, 11, 2)


def run_shift(on_alert=None):
    """Run a full simulated shift. on_alert(engine, sim) is called once per new alert."""
    sim = FurnaceSimulator(shift_start(DAY))
    eng = Engine(on_ready=sim.end_hold)
    seen = set()
    while not sim.finished:
        ts, r = sim.step()
        eng.ingest(ts, r["kw"])
        a = eng.active_alert
        if a and a.id not in seen:
            seen.add(a.id)
            if on_alert:
                on_alert(eng, sim)
    return eng, sim


class TariffTests(unittest.TestCase):
    def test_bands(self):
        self.assertEqual(band_at(DAY.replace(hour=8, minute=30)), "peak")
        self.assertEqual(band_at(DAY.replace(hour=12)), "normal")
        self.assertEqual(band_at(DAY.replace(hour=19)), "peak")
        self.assertEqual(band_at(DAY.replace(hour=23)), "offpeak")
        self.assertEqual(band_at(DAY.replace(hour=3)), "offpeak")

    def test_peak_costs_more(self):
        self.assertAlmostEqual(rate_at(DAY.replace(hour=9)), config.RATE_PER_KWH * config.PEAK_MULTIPLIER)
        self.assertAlmostEqual(rate_at(DAY.replace(hour=13)), config.RATE_PER_KWH)


class ClassifyTests(unittest.TestCase):
    def test_power_bands(self):
        self.assertEqual(classify(590), "melt")
        self.assertEqual(classify(160), "hold")
        self.assertEqual(classify(50), "low")
        self.assertEqual(classify(4), "off")


class ShiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.eng, _ = run_shift()

    def test_detects_every_batch(self):
        self.assertEqual(len(self.eng.batches), len(DEFAULT_PLAN))
        self.assertTrue(all(b.end for b in self.eng.batches))

    def test_melt_and_hold_times_match_the_furnace(self):
        for b, p in zip(self.eng.batches, DEFAULT_PLAN):
            self.assertAlmostEqual(b.melt_seconds / 60, p["melt"], delta=1.5)
            self.assertAlmostEqual(b.hold_seconds / 60, p["hold"], delta=1.5)

    def test_alerts_only_for_long_holds(self):
        long_holds = [i + 1 for i, p in enumerate(DEFAULT_PLAN) if p["hold"] >= config.HOLD_ALERT_MINUTES]
        self.assertEqual(sorted({a.batch_id for a in self.eng.alerts}), long_holds)

    def test_unanswered_alerts_escalate(self):
        a = next(a for a in self.eng.alerts if a.batch_id == 4)      # 46-minute hold
        self.assertTrue(a.escalated)
        self.assertEqual(a.status, "no_response")

    def test_peak_batches_flagged(self):
        peak_ids = [b.id for b in self.eng.batches if b.started_in_peak]
        self.assertIn(1, peak_ids)        # 08:10 melt, morning peak
        self.assertIn(7, peak_ids)        # 18:21 melt, evening peak
        self.assertNotIn(4, peak_ids)

    def test_energy_per_tonne_is_plausible(self):
        kpt = self.eng.summary()["kwh_per_tonne"]
        self.assertTrue(450 < kpt < 700, kpt)

    def test_extra_hold_cost_only_on_long_holds(self):
        b1 = self.eng.batches[0]              # 12-minute hold, within allowance
        b4 = self.eng.batches[3]              # 46-minute hold
        self.assertEqual(b1.extra_hold_cost, 0)
        self.assertGreater(b4.extra_hold_cost, 500)


class OperatorResponseTests(unittest.TestCase):
    def test_ready_ends_the_hold_and_records_a_saving(self):
        def answer(eng, sim):
            eng.respond(eng.active_alert.id, "ready")
        eng, _ = run_shift(answer)
        b2 = eng.batches[1]                        # planned 38-minute hold
        self.assertLess(b2.hold_seconds / 60, 22)
        self.assertEqual(b2.responses, ["Ready"])     # no second prompt after Ready
        s = eng.summary()
        self.assertEqual(s["alerts_ready"], s["alerts"])
        self.assertGreater(s["est_saving"], 0)

    def test_delay_asks_again_later(self):
        def answer(eng, sim):
            if eng.active_alert.batch_id == 2 and len(eng.alerts) == 1:
                eng.respond(eng.active_alert.id, "delay")
        eng, _ = run_shift(answer)
        b2_alerts = [a for a in eng.alerts if a.batch_id == 2]
        self.assertEqual(len(b2_alerts), 2)
        gap = (b2_alerts[1].raised_at - b2_alerts[0].raised_at).total_seconds() / 60
        self.assertAlmostEqual(gap, config.SNOOZE_MINUTES, delta=0.1)

    def test_wrong_alert_id_is_rejected(self):
        self.assertIsNone(Engine().respond(99, "ready"))


class ReplayTests(unittest.TestCase):
    def test_replay_of_exported_csv_finds_same_batches(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "shift.csv")
            subprocess.run([sys.executable, os.path.join(ROOT, "tools", "export_sim_csv.py"),
                            "--out", out, "--every", "5"], check=True, capture_output=True)
            sys.path.insert(0, os.path.join(ROOT, "tools"))
            from replay_csv import replay
            eng = replay(out)
            self.assertEqual(len(eng.batches), len(DEFAULT_PLAN))


class ServerTests(unittest.TestCase):
    def test_live_payload_is_json(self):
        from server import Runtime
        rt = Runtime(db_path=":memory:")
        rt.advance(3 * 3600)
        payload = rt.live()
        json.dumps(payload)
        self.assertGreaterEqual(payload["summary"]["batches_total"], 2)
        self.assertTrue(payload["series"])


if __name__ == "__main__":
    unittest.main()
