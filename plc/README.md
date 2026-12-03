# PLC program (Siemens S7-1200, TIA Portal V14, SCL)

| File | Goes into |
|---|---|
| `PLC_tags.xlsx` | PLC tags → Default tag table (64 tags, F1_ … F4_) plus existing K1 %Q0.0, Lamp_Melt %Q0.1, Lamp_Hold %Q0.2, Lamp_Alarm %Q0.3, HMI_Stop %M11.5 |
| `meltwise_OB123.scl` | Program-cycle OB `meltwise` (SCL) – control logic for 4 furnaces |
| `SimFurnace_OB30.scl` | Cyclic-interrupt OB30, 100 ms (SCL) – simulated furnace temperature and energy |
| `status_and_alarms_OB123_addon.scl` | Optional: furnace status colours and HMI alarms |

Contactor outputs: Furnace 1 → K1 (%Q0.0), Furnace 2 → Lamp_Melt (%Q0.1), Furnace 3 → Lamp_Hold (%Q0.2), Furnace 4 → Lamp_Alarm (%Q0.3).

For a real installation, replace the simulated `Fn_Temp` with the scaled analog input from a thermocouple/pyrometer 4–20 mA transmitter and remove the simulation lines in OB30.
