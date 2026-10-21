# MeltWise hardware options

The MeltWise engine needs only one input: furnace power in kW, read every
few seconds. Any meter or sensor that provides that works.

Prices are approximate (October 2026) and should be checked before buying.

## Option 1: Lab demo kit (about ₹1,000–3,500)

A household induction cooktop stands in for the furnace: it heats by
induction like a foundry furnace, with high power (melting) and low power
(holding) settings.

| Part | Purpose | Approx. cost |
|---|---|---|
| PZEM-004T v3 (100 A) with clip-on CT coil | Measures voltage, current, power, energy; TTL-to-USB adapter included | ~₹490 incl. GST |
| ESP32 dev board (optional) | Sends readings over Wi-Fi instead of USB | ~₹400 |
| Induction cooktop | Stand-in furnace | ~₹2,000–2,500 (or borrow) |
| Extension board, wiring, enclosure | Safe connection | ~₹300 |
| Old phone | Operator screen | free |

Software change needed: a small reader for the PZEM's serial data that
feeds `Engine.ingest(ts, kw)`, and power bands in `config.py` scaled from
furnace kW to cooktop W.

## Option 2: Foundry pilot kit (about ₹25,000–35,000)

| Part | Purpose | Approx. cost |
|---|---|---|
| Schneider Conzerv EM6400NG, RS485 | Three-phase meter on the furnace feeder (Modbus RTU) | ~₹8,900 + GST (list ₹19,326) |
| 3 × split-core CT (e.g. 400/5 A) | Clip around the three supply cables, no disconnection | ~₹1,500–3,000 each |
| Raspberry Pi 4 (4 GB) + PSU, SD card, case | Edge gateway running the MeltWise engine | ~₹6,200–7,800 |
| USB-to-RS485 converter | Meter to gateway | ~₹300–600 |
| Dust-proof enclosure | Protection near the furnace | ~₹500–1,000 |
| Rugged tablet or phone | Operator screen | ~₹8,000–12,000 (or reuse) |

Installation on live furnace cables must be done by a licensed electrician.

## Data flow

```
CTs on supply cables → energy meter (EM6400NG) → RS485/Modbus → Raspberry Pi
    → MeltWise engine (this repo) → operator tablet + owner dashboard
```
