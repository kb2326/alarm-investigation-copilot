---
doc_id: OP-CMP-001
title: "Centrifugal Compressor Anti-Surge Control"
doc_type: operating_procedure
asset_types: [compressor]
asset_ids: [C-201, C-202, C-203]
revision: E
effective_date: 2026-04-02
---
# Centrifugal Compressor Anti-Surge Control

## Purpose
Compressors C-201, C-202 and C-203 in NorthPlant Unit 1 are protected against surge by an
anti-surge control valve that recycles gas from discharge to suction. Surge is a flow reversal
that causes violent vibration and can destroy the machine within seconds.

## How the anti-surge system works
The controller keeps the operating point a safe margin away from the surge line by opening the
recycle valve as flow falls. The valve position should track the controller demand within 5
percent.

## Alarms
- Anti-Surge Valve Position Deviation: the valve is not where the controller asked it to be.
- Discharge Pressure High: discharge pressure above 9.5 bar.

A position deviation usually comes 2 to 10 minutes before Discharge Pressure High. When the
valve does not open as demanded, recycle flow is lost, the compressor moves toward surge and
discharge pressure rises.

## Operator response
1. Acknowledge the alarm and compare the valve position feedback with the controller output.
2. If the deviation persists, reduce compressor load to move the operating point away from
   surge.
3. Do not put the anti-surge controller in manual unless instructed by the shift supervisor.
4. If Discharge Pressure High follows, reduce load further and check the downstream valve
   line-up.
5. Request an instrument check of the valve positioner (TG-CMP-010).

## Recurring alarms
Repeated Discharge Pressure High alarms each preceded by a position deviation point to the
anti-surge valve or its positioner, not to the process. Treat them as an instrument defect.
