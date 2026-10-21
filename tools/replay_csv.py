"""Run the MeltWise engine on real (or exported) meter readings.

Use this with data from a foundry visit: export the energy meter's log as
CSV and run

    python tools/replay_csv.py foundry_meter.csv --report batches.csv

The CSV needs a timestamp column and a power column in kW. Column names
are detected automatically (timestamp/time/datetime and kw/power/kW_total);
use --time-col / --kw-col if yours are different. Readings every 1 to 30
seconds work; one minute or slower will blur short holds.

If you also have the operator's logbook, compare its batch times with the
report to measure how accurately the engine detects batches.
"""
import argparse
import csv
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine.state_machine import Engine  # noqa: E402

TIME_NAMES = ["timestamp", "time", "datetime", "date_time", "ts"]
KW_NAMES = ["kw", "power", "power_kw", "kw_total", "active_power", "p_kw"]


def pick(header, wanted, explicit):
    if explicit:
        return explicit
    low = {h.lower().strip(): h for h in header}
    for w in wanted:
        if w in low:
            return low[w]
    raise SystemExit(f"Could not find a column like {wanted} in {header}. Use --time-col/--kw-col.")


def parse_time(s: str) -> datetime:
    s = s.strip()
    for fmt in (None, "%d-%m-%Y %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M", "%d/%m/%Y %H:%M"):
        try:
            return datetime.fromisoformat(s) if fmt is None else datetime.strptime(s, fmt)
        except ValueError:
            continue
    raise ValueError(f"Unrecognised timestamp: {s}")


def replay(path, time_col=None, kw_col=None, watts=False):
    engine = Engine()
    with open(path, newline="") as f:
        rows = csv.DictReader(f)
        tc = pick(rows.fieldnames, TIME_NAMES, time_col)
        kc = pick(rows.fieldnames, KW_NAMES, kw_col)
        for row in rows:
            try:
                ts, kw = parse_time(row[tc]), float(row[kc])
            except (ValueError, TypeError):
                continue
            engine.ingest(ts, kw / 1000 if watts else kw)
    # close a batch that is still tapping at the end of the file
    return engine


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv")
    ap.add_argument("--time-col")
    ap.add_argument("--kw-col")
    ap.add_argument("--watts", action="store_true", help="power column is in W, not kW")
    ap.add_argument("--report", help="write the batch table to this CSV")
    a = ap.parse_args()

    e = replay(a.csv, a.time_col, a.kw_col, a.watts)
    print(f"\n{'#':>2}  {'melt start':<10} {'melt':>6} {'hold':>6} {'kWh':>7} {'kWh/t':>6} {'cost':>9} {'extra hold':>10}")
    for b in e.batches:
        d = b.to_dict()
        print(f"{d['id']:>2}  {d['start'][11:16]:<10} {d['melt_minutes']:>5}m {d['hold_minutes']:>5}m "
              f"{d['kwh']:>7} {d['kwh_per_tonne'] or '-':>6} {'Rs ' + format(round(d['cost']), ','):>9} "
              f"{'Rs ' + format(round(d['extra_hold_cost']), ','):>10}")
    s = e.summary()
    print(f"\nBatches: {s['batches_total']}   Energy: {s['kwh']} kWh   Cost: Rs {s['cost']:,.0f}   "
          f"Extra holding: Rs {s['extra_hold_cost']:,.0f}   kWh/t: {s['kwh_per_tonne']}")
    print(f"Holds long enough to trigger an alert: {s['alerts']}\n")

    if a.report:
        with open(a.report, "w", newline="") as f:
            rows = [b.to_dict() for b in e.batches]
            if rows:
                w = csv.DictWriter(f, fieldnames=[k for k in rows[0] if k != "responses"], extrasaction="ignore")
                w.writeheader()
                w.writerows(rows)
        print(f"Report written to {a.report}")


if __name__ == "__main__":
    main()
