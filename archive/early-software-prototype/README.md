# MeltWise prototype

Per-batch energy costing and holding alerts for small induction foundries.
Team MeltWise, PSG Institute of Technology and Applied Research.
Schneider Electric Yuva Yodha 2026, prototype round.

MeltWise reads only the furnace's power signal. From that it works out what
the furnace is doing, what every batch cost at the time-of-day tariff, and
when metal has been held hot too long. When that happens it asks the operator
"Are moulds ready?" on a tablet near the furnace, and
gives the owner a daily summary.

This prototype runs a realistic 12-hour furnace shift through the real
MeltWise engine. The simulator stands in for the clip-on current sensors;
the same engine reads a real energy meter without changes (see "Using real
meter data").

## Run it

Needs Python 3.9 or newer. No other installs, no internet.

```
python run_demo.py
```

Then open:

| Screen | Address |
|---|---|
| Owner dashboard | http://localhost:8000/dashboard |
| Operator tablet | http://localhost:8000/operator |

To show the operator screen on a phone, connect it to the same Wi-Fi and use
the "From a phone" address printed in the terminal.

Options:

```
python run_demo.py --speed 60     # slower (12-hour shift in ~12 min); default 120
python run_demo.py --paused       # start paused, press Play on the dashboard
python run_demo.py --port 8080
```

On the dashboard you can pause, change speed, skip 30 minutes, or restart
the shift.

### Suggested demo flow (about 4 minutes)

1. Open the dashboard and operator tablet side by side.
2. Watch batch 1 melt during the morning peak; the dashboard marks it "peak".
3. Batch 2 holds for a long time (moulds not ready). At 20 minutes the tablet
   asks "Are moulds ready?" and beeps (turn sound on first).
4. Tap **Ready**. The hold ends, the dashboard records the reply and the
   estimated saving.
5. Let a later long hold go unanswered: after 10 more minutes it is escalated
   to the supervisor, and the extra holding cost shows in orange.
6. Skip to the end of the shift and show the owner's daily summary.

## Checking each part

Run these from the `meltwise-prototype` folder.

| Part | Command | What you should see |
|---|---|---|
| All tests | `python -m unittest -v` | 15 tests, ending in `OK` |
| Simulator | `python tools/export_sim_csv.py --out data/test_shift.csv` | `Wrote 8640 readings to data/test_shift.csv` |
| Edge engine | `python tools/replay_csv.py data/sample_shift.csv` | A table of 7 batches; batches 2, 4, 6 and 7 have extra hold cost; 4 alerts |
| Full demo | `python run_demo.py` | Three addresses printed; dashboard and operator screen update every second |
| Operator alert | Dashboard: Skip 30 min until 10:46 | Operator screen turns orange: "Are moulds ready?" |
| Ready button | Tap Ready on the operator screen | Batch 2's hold stops near 20 min, "Ready" in its row, "Saved by operator replies" goes up |
| Delay button | Tap Delay on a later alert | Screen says "Delayed. Next check at …"; the prompt returns 10 simulated minutes later |
| Escalation | Leave an alert unanswered | After 10 more minutes, "Supervisor has been notified" appears |
| End of shift | Skip to 20:00 | Owner's phone card shows the end-of-shift summary |

## How it works

```
 clip-on sensors / meter          (simulator in this demo)
            │  power in kW, every second
            ▼
 ┌──────────────────────────────┐
 │ Edge engine (engine/)        │  state machine: idle → charging → melting
 │                              │                 → holding → tapping
 │                              │  batch energy + cost at time-of-day tariff
 │                              │  holding alert, snooze, escalation
 └──────────────┬───────────────┘
                │ SQLite (data/meltwise.db), works offline
        ┌───────┴────────┐
        ▼                ▼
 Operator tablet    Owner dashboard + daily summary
 (web/operator)     (web/dashboard)
```

**State detection.** Each reading is placed in a power band: above 400 kW is
melting, 100–400 kW holding, 30–100 kW charging or tapping, below 30 kW idle.
A new state is accepted only after it has lasted 60 seconds, so the ramp-up
at the start of a melt or a brief dip does not cause false changes. Whether
low power means charging or tapping depends on what came before it.

**Batches.** A batch starts when melting begins and ends when the furnace
goes idle after tapping. The engine adds up energy and rupee cost reading by
reading, using the tariff band at that moment, and tracks melt time, hold
time and energy per tonne.

**Holding alerts.** Holding up to 15 minutes is treated as normal. Energy
beyond that is counted as "extra holding". At 20 minutes the operator is
asked whether the moulds are ready:

- **Ready**: recorded against the batch; in the demo the simulated furnace
  then taps, and the avoided holding is shown as an estimated saving.
- **Delay**: the prompt returns after 10 minutes.
- **No reply for 10 minutes**: the alert is escalated to the supervisor.

All thresholds, the tariff and the furnace ratings are in `config.py`.

## Using real meter data

`tools/replay_csv.py` runs the engine on any CSV of power readings, for
example an energy meter export from a foundry visit:

```
python tools/replay_csv.py foundry_meter.csv --report batches.csv
```

It needs a timestamp column and a power column in kW (names are detected
automatically; use `--time-col`, `--kw-col` or `--watts` otherwise).
Readings every 1–30 seconds work best. Compare the report with the
operator's logbook to measure how accurately batches were detected.

`data/sample_shift.csv` is an example in that format (one simulated shift,
one reading every 5 seconds), and `data/sample_report.csv` is its report.

## Tests

```
python -m unittest -v
```

15 tests cover the tariff, power bands, batch detection on a full shift
(every batch found, melt and hold times within 1.5 minutes), alerts only for
long holds, Ready/Delay/escalation, peak-hour flags, CSV replay, and the
server's data feed.

## Project layout

```
config.py                 all settings (tariff, thresholds, furnace)
run_demo.py               start the demo
server.py                 web server and JSON API (/api/live, /api/respond, /api/control)
simulator/furnace.py      furnace power simulator
engine/state_machine.py   edge engine: states, batches, costs, alerts
engine/tariff.py          time-of-day tariff
engine/store.py           SQLite storage
web/dashboard.html        owner dashboard
web/operator.html         operator tablet screen
tools/export_sim_csv.py   export a simulated shift as meter-style CSV
tools/replay_csv.py       run the engine on real meter CSV data
tests/test_engine.py      tests
```

## What is simulated and what is real

| Part | In this prototype | In a foundry |
|---|---|---|
| Power readings | Simulator | Clip-on CTs or a Schneider PowerLogic meter (Modbus) |
| Edge engine | Real code | Same code on a Raspberry Pi or industrial gateway |
| Tariff | Example TN HT values | The foundry's actual tariff order |
| Operator screen | Browser page | Rugged tablet near the furnace |
| Daily summary | Dashboard panel | SMS / phone notification |
| Savings from "Ready" | Estimated from the simulated hold plan | Measured against the foundry's baseline |

The operator screen is in English for now. Regional languages can be added
later by translating the few lines of text in web/operator.html.
