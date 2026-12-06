# MeltWise – automatic power cut-back for induction furnaces

MeltWise automates one step of the induction-furnace melt cycle that is still done by hand in many Indian foundries: **turning the power down when the metal reaches its tapping temperature**.

Today the operator checks the molten metal with a pyrometer and turns the power knob down manually. When this is done late, the metal overheats and energy is wasted. MeltWise runs the cycle automatically:

**FULL power melt → cut back at the grade's tapping temperature → HOLD until the ladle is ready → TAP → reset to FULL for the next heat**

![HMI layout](hmi/HMI_layout.png)

## What is built
- Siemens **S7-1200 PLC** (CPU 1214C AC/DC/Relay) programmed in **SCL** with TIA Portal V14
- Siemens **KTP700 Basic** touch-panel HMI showing four furnaces
- Four 900 kW furnaces controlled independently; relay outputs switch each furnace contactor
- Grade targets: grey cast iron **1477 °C**, SG iron **1517 °C**
- Automatic hold at tapping temperature (off at target, on below target − 10 °C)
- AUTO and MANUAL modes side by side, so automatic and operator turn-down can be compared
- Live temperature, overshoot and energy (kWh) per heat
- Safety: emergency stop and over-temperature (> 1580 °C) open all contactors

## Measured on the prototype

Same heat from 1400 °C, side by side on the HMI:

| | AUTO (MeltWise) | MANUAL (operator) |
|---|---|---|
| Overshoot | 0 °C | 57 °C |
| Energy for the heat | 71 kWh | 81 kWh |

Other runs: AUTO 0 °C vs late manual turn-down 40–57 °C.

**Demo note:** the furnace temperature is simulated inside the PLC (OB30). The control logic, outputs and HMI are the real system. On a real furnace the outputs step the inverter to holding power, and the target moment comes from the energy delivered, corrected by the operator's dip or pyrometer readings (see `plc/README.md`).

## Architecture
See [`docs/MeltWise_Solution_Architecture.pdf`](docs/MeltWise_Solution_Architecture.pdf).

## Repository structure
```
plc/   complete TIA Portal V14 project (.zap14), SCL code, PLC tag list
hmi/   HMI root-screen design (positions, colours, tags), build sheet, layout image
docs/  solution architecture and control-flow diagram
archive/  first software-only concept (kept for reference)
```

## How to run
**Quickest:** in TIA Portal V14 or later, use **Project → Retrieve…** on `plc/MeltWise_4Furnace.zap14`. It opens the complete project (PLC program, tags and the 4-furnace HMI screen), ready to compile and download.

**Or rebuild it from the source files:**
1. TIA Portal V14 or later, S7-1200 CPU 1214C + KTP700 Basic PN (or PLCSIM / HMI simulation).
2. Add the tags from `plc/PLC_tags.xlsx`.
3. Paste `plc/meltwise_OB123.scl` into a Program-cycle OB (SCL) and `plc/SimFurnace_OB30.scl` into a 100 ms Cyclic-interrupt OB.
4. Build the HMI root screen from `hmi/HMI_root_screen_design.xlsx`.
5. Compile and download PLC, then HMI. On the HMI: RUN → AUTO → NEXT HEAT → type 1400 in TEMP → the contactor opens at 1477 °C.

## Data and assumptions
- Real data from an iron foundry in Coimbatore (visit, October 2026): 900 kW furnaces, ~1 t per heat, 35–40 min melts, ~22 heats per shift, tapping temperatures by grade, ~38,000 kWh/day, tariff ₹7.5 / ₹10.5 per kWh.
- Plant-scale impact is **estimated** with our furnace model calibrated to these figures: about **2.4 %** less furnace energy, roughly **₹19–24 lakh per year**, about **130–160 t CO₂ per year** (grid factor ≈ 0.7 kg/kWh, 250 working days). These are estimates, not measured savings.

## Team
Team MeltWise – Department of EEE, PSG Institute of Technology and Applied Research

- Balaharish M (team lead)
- Dhanush T
- Bavithran T
- Daranish K

Mentor: Mr. Ravikrishna S
