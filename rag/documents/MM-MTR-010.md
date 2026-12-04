---
doc_id: MM-MTR-010
title: "Motor and MCC Breaker Maintenance"
doc_type: maintenance_manual
asset_types: [electric_motor, breaker]
asset_ids: [M-501, M-502, MCC-501]
revision: A
effective_date: 2025-09-30
---
# Motor and MCC Breaker Maintenance

## Scope
Planned and corrective maintenance for low-voltage induction motors (M-501, M-502) and their
motor control centre breaker MCC-501 in SouthPlant Unit 5.

## Insulation resistance test
Required annually, after any overcurrent or earth-fault trip, and after the motor has stood
idle for more than a month.
1. Isolate and lock out the motor at the MCC (SI-LOTO-001) and prove it dead.
2. Disconnect the supply cables at the motor terminal box.
3. Apply 1000 V DC between the windings and earth for one minute.
4. Acceptance: at least 100 megohm, and a polarisation index of at least 2.0.
5. Below 10 megohm, do not energise: send the motor for drying or rewinding.

## MCC breaker checks after a Breaker Trip
1. Read and record the trip unit's fault indication before resetting.
2. Inspect the breaker contacts and arc chutes for burning.
3. Check the trip unit settings against the protection schedule; they must not be raised to
   avoid nuisance trips.
4. Test the breaker trip function with the injection test set once a year.

## Repeated trips
A motor that trips twice within 60 days on the same cause needs a root-cause review of the driven
equipment and cooling, in addition to these checks (see OP-MTR-001).

## Cooling fan
A motor-mounted or separate cooling fan (such as FAN-501) must be confirmed running before a
motor that has had a thermal trip is restarted. Check fan blades, the fan motor current and
the airflow path for blockage.

## Records
Record insulation readings, polarisation index, breaker fault indications and any parts
replaced against the asset's maintenance history.
