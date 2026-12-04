---
doc_id: OP-BFP-003
title: "Boiler Feed Pump: Low Discharge Pressure Response"
doc_type: operating_procedure
asset_types: [boiler_feed_pump]
asset_ids: [BFP-101, BFP-102]
revision: C
effective_date: 2026-02-15
---
# Boiler Feed Pump: Low Discharge Pressure Response

## Alarm
Discharge Pressure Low on BFP-101 or BFP-102 (high priority; critical if pressure falls below
85 bar). Low discharge pressure starves Boiler 201 of feedwater and can lead to a low drum level
trip within minutes.

## Probable causes
- Fouled suction strainer, shown by Suction Strainer DP High before or during the event.
- Low suction head from a falling deaerator level (DA-101 Level Low).
- Cavitation damage to the impeller after repeated low-suction events.
- Recirculation valve stuck open, diverting flow back to the deaerator.
- Worn wear rings or a failing discharge non-return valve.

## Operator response
1. Acknowledge the alarm and confirm the reading against the local pressure gauge.
2. Check the suction strainer differential pressure. A reading above 0.8 bar points to a
   blocked strainer.
3. Check the deaerator level. If DA-101 is low, follow OP-DA-001 to restore level first.
4. Check the minimum-flow recirculation valve position.
5. If discharge pressure does not recover within 5 minutes, or falls below 85 bar, start the
   standby pump (OP-BFP-001, standby changeover) and stop the affected pump.
6. Inform the shift supervisor.

## After the event
Record the time, pressures and strainer DP in the shift log. Repeated low discharge pressure on
the same pump is a maintenance matter: refer to the suction strainer maintenance manual
MM-BFP-010 for inspection criteria, and to TG-BFP-020 if noise, vibration or bearing temperature
rose during the event.

## Consequence of no action
Loss of feedwater flow, boiler drum level low trip, and possible pump damage from running at low
flow.
