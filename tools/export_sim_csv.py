"""Export one simulated shift as a CSV of meter readings.

    python tools/export_sim_csv.py --out data/sample_shift.csv --every 5

The file has the same columns a real energy meter export would have
(timestamp, kw, kva, pf, amps), so it can be fed to replay_csv.py.
"""
import argparse
import csv
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from simulator.furnace import FurnaceSimulator, shift_start  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/sample_shift.csv")
    ap.add_argument("--every", type=int, default=5, help="keep one reading every N seconds")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--date", default="2026-11-02")
    a = ap.parse_args()

    sim = FurnaceSimulator(shift_start(datetime.fromisoformat(a.date)), seed=a.seed)
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    n = 0
    with open(a.out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "kw", "kva", "pf", "amps"])
        i = 0
        while not sim.finished:
            ts, r = sim.step()
            if i % a.every == 0:
                w.writerow([ts.isoformat(timespec="seconds"), r["kw"], r["kva"], r["pf"], r["amps"]])
                n += 1
            i += 1
    print(f"Wrote {n} readings to {a.out}")


if __name__ == "__main__":
    main()
