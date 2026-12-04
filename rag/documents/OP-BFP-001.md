---
doc_id: OP-BFP-001
title: "Boiler Feed Pump: Normal Operation and Start-up"
doc_type: operating_procedure
asset_types: [boiler_feed_pump]
asset_ids: [BFP-101, BFP-102]
revision: D
effective_date: 2026-01-20
---
# Boiler Feed Pump: Normal Operation and Start-up

## Purpose
This procedure describes how to start, run and change over the boiler feed pumps BFP-101 and
BFP-102 in Unit 2. The two pumps are a duty and standby pair. Either pump can supply the full
feedwater demand of Boiler 201 on its own.

## Pre-start checks
1. Confirm the deaerator DA-101 level is in the normal band (45 to 75 percent). A low deaerator
   level reduces the suction head available to the pump.
2. Open the suction isolation valve fully and vent the pump casing until water flows without
   air.
3. Check the suction strainer differential pressure gauge. It should read below 0.5 bar on a
   clean strainer.
4. Confirm lube oil level and that the minimum-flow recirculation valve is in automatic.
5. Confirm no work permits or isolations are open on the pump (see SI-LOTO-001).

## Start-up sequence
1. Start the pump from the control room with the discharge valve closed.
2. Watch motor current settle to its no-load value within 10 seconds.
3. Open the discharge valve slowly over about one minute while watching discharge pressure.
4. Normal discharge pressure is 95 to 110 bar. Normal suction pressure is at least 4 bar.
5. Confirm the minimum-flow valve closes as forward flow rises.

## Standby changeover
Changeover from the duty to the standby pump is done weekly and whenever the duty pump shows a
fault.
1. Start the standby pump following the start-up sequence.
2. When both pumps share load, slowly close the discharge valve of the pump being taken out of
   service.
3. Stop that pump and leave it lined up as standby, with suction open and the discharge
   non-return valve holding.
4. Record the changeover and any abnormal readings in the shift log.

## Normal running limits
| Parameter | Normal | Alarm |
|---|---|---|
| Discharge pressure | 95-110 bar | below 95 bar (Discharge Pressure Low) |
| Suction strainer DP | below 0.5 bar | above 0.8 bar (Suction Strainer DP High) |
| Bearing temperature | below 75 degC | above 85 degC |
| Vibration | below 4.5 mm/s | above 7.1 mm/s |

For abnormal discharge pressure follow OP-BFP-003. For high motor current follow OP-BFP-004.
