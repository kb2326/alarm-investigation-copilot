---
doc_id: OP-BFP-004
title: "Boiler Feed Pump: Motor Current High Response"
doc_type: operating_procedure
asset_types: [boiler_feed_pump]
asset_ids: [BFP-101, BFP-102]
revision: B
effective_date: 2026-02-15
---
# Boiler Feed Pump: Motor Current High Response

## Alarm
Motor Current High on the BFP-101 or BFP-102 drive motor (critical above 410 A). Sustained high
current overheats the motor windings and will trip the motor protection relay, which removes
one pump from service without warning.

## Probable causes
- Pump running far out on its curve because of very high flow demand.
- Mechanical binding: a failing bearing, a rubbing impeller or a misaligned coupling.
- Low supply voltage at the motor control centre.
- Discharge pressure collapsing at the same time, which can mean the pump is running against
  an open bypass.

## Operator response
1. Acknowledge the alarm and compare the current with the other phase readings and the trend.
2. Check whether discharge pressure and flow are normal. High current with low discharge
   pressure needs the low pressure procedure OP-BFP-003 as well.
3. Reduce load on the affected pump if the process allows, for example by sharing load with
   the standby pump.
4. If current stays above the alarm limit for more than 5 minutes, or keeps rising, start the
   standby pump (OP-BFP-001) and stop the affected pump before the protection relay trips it.
5. Ask the electrical technician to check the motor and supply.
6. Inform the shift supervisor.

## Do not
- Do not reset or raise the protection relay setting to keep the pump running.
- Do not restart a motor that tripped on overcurrent until the cause is found (OP-MTR-001).

## After the event
Record current, voltage, discharge pressure and bearing temperatures. If the cause was
mechanical, raise a work order for a bearing and alignment check (MM-BRG-001).
