---
doc_id: TG-CMP-010
title: "Compressor High Discharge Pressure Troubleshooting"
doc_type: troubleshooting_guide
asset_types: [compressor]
asset_ids: [C-201, C-202, C-203]
revision: B
effective_date: 2026-04-02
---
# Compressor High Discharge Pressure Troubleshooting

## Symptoms
Repeated Discharge Pressure High alarms on a compressor, often with an Anti-Surge Valve
Position Deviation a few minutes earlier, and sometimes rising vibration.

## Likely causes, most common first
1. Anti-surge valve positioner drift or a sticking valve stem, so the valve lags its demand.
2. Instrument air supply pressure low at the positioner.
3. Downstream valve partly closed or a blocked downstream line.
4. Process changes that raise the gas molecular weight.

## Checking the anti-surge valve positioner
1. With the compressor stable, compare positioner feedback against controller output over a
   slow ramp of plus and minus 10 percent.
2. A lag greater than 5 percent, or a step response slower than 2 seconds, points to the
   positioner or the valve.
3. Check the instrument air supply pressure at the positioner (normally 4 to 6 bar).
4. Stroke the valve fully with the compressor stopped or on full recycle, and listen for
   sticking.
5. Recalibrate or replace the positioner. Inspect and repack the stem if it sticks.

## Downstream checks
Walk the discharge line and confirm all block valves are fully open. A partly closed valve
raises discharge pressure without any position deviation.

## Records
Record the deviation measured, the air supply pressure and what was adjusted or replaced, so
repeat failures on the same valve can be seen.

## When to escalate
Escalate to the rotating equipment engineer if vibration rises with the pressure, or if the same
compressor alarms more than three times in a week after the positioner has been checked.
