---
doc_id: OP-MTR-001
title: "Motor Trip Response"
doc_type: operating_procedure
asset_types: [electric_motor]
asset_ids: [M-501, M-502]
revision: C
effective_date: 2026-01-08
---
# Motor Trip Response

## Alarm
Motor Trip on an electric motor such as M-501 in SouthPlant Unit 5 (critical, safety). A trip
means the protection relay has disconnected the motor. It is a protective action, not a fault in
itself: the cause must be found before any restart.

## Related assets to inspect
A motor trip is often the last event in a chain that starts on a connected asset. For M-501
inspect, in this order:
1. Cooling fan FAN-501: a Cooling Fan Failure lets the motor overheat until the thermal
   protection trips it.
2. Driven pump P-501: a Low Flow alarm or a seized pump overloads the motor.
3. MCC breaker MCC-501: a Breaker Trip or a supply fault on the motor control centre.
Check the alarm history of these assets for the 15 minutes before the trip; the asset that
alarmed first is the most likely starting point.

## Operator response
1. Acknowledge the alarm and make the area safe. Start the standby equipment if available.
2. Do not restart the motor until the trip cause has been identified.
3. Record the relay flags shown on the protection relay before anyone resets them.
4. Inform the shift supervisor and the electrical maintenance team.

## Restart rules
- A motor that tripped on overcurrent or earth fault needs an insulation resistance test before
  restart (MM-MTR-010).
- A thermal trip needs the cooling fan confirmed running and the motor cooled to below 60 degC.
- No more than two start attempts in one hour, to avoid overheating the windings.

## Repeated trips
Two or more trips of the same motor within 60 days require an engineering review of the driven
equipment and the cooling arrangement, not just a reset.
