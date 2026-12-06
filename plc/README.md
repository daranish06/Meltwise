# PLC program (Siemens S7-1200, TIA Portal V14, SCL)

## Complete TIA Portal project
`MeltWise_4Furnace.zap14` is the full project archive from the lab PC: the S7-1200 PLC (CPU 1214C, 6ES7 214-1BG40-0XB0) with its tags and program, and the KTP700 Basic HMI with the 4-furnace root screen and the HMI connection.

To open it:
1. In TIA Portal V14 (or later; newer versions offer to upgrade the project), go to **Project → Retrieve…**
2. Select `MeltWise_4Furnace.zap14` and choose an empty folder to unpack it into.
3. The project opens with the PLC and HMI. Compile and download as usual (PLC 192.168.0.1, HMI 192.168.0.2).

## Source files
The same logic as plain files, for reading on GitHub or rebuilding the project by hand:

| File | Goes into |
|---|---|
| `PLC_tags.xlsx` | PLC tags → Default tag table (64 tags, F1_ … F4_) plus existing K1 %Q0.0, Lamp_Melt %Q0.1, Lamp_Hold %Q0.2, Lamp_Alarm %Q0.3, HMI_Stop %M11.5 |
| `meltwise_OB123.scl` | Program-cycle OB `meltwise` (SCL) – control logic for 4 furnaces |
| `SimFurnace_OB30.scl` | Cyclic-interrupt OB30, 100 ms (SCL) – simulated furnace temperature and energy |
| `status_and_alarms_OB123_addon.scl` | Optional: furnace status colours and HMI alarms |

Contactor outputs: Furnace 1 → K1 (%Q0.0), Furnace 2 → Lamp_Melt (%Q0.1), Furnace 3 → Lamp_Hold (%Q0.2), Furnace 4 → Lamp_Alarm (%Q0.3).

## On a real furnace
- **Power:** the outputs step the inverter between full and holding power (holding-power select or a 4–20 mA power set-point). The main contactor is opened only by the emergency stop and over-temperature trip.
- **Temperature:** no sensor stays in the molten metal. After each dip-thermocouple or pyrometer reading, the PLC counts the energy still needed to reach the target (about 0.5 kWh per °C per tonne) from the furnace energy meter and cuts back on time. This replaces the simulated `Fn_Temp` and the simulation lines in OB30.
