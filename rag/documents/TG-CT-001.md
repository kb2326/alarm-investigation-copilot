---
doc_id: TG-CT-001
title: "Cooling Tower Fan Vibration and Chattering Alarms"
doc_type: troubleshooting_guide
asset_types: [cooling_fan]
asset_ids: [CT-401]
revision: A
effective_date: 2026-03-20
---
# Cooling Tower Fan Vibration and Chattering Alarms

## Symptom
Fan Vibration High on cooling tower fan CT-401 in NorthPlant Unit 4 activates and clears again
within seconds, many times in a day. Each occurrence is shorter than a minute.

## Why it chatters
The measured vibration hovers around the alarm limit (11 mm/s). With no deadband and no delay,
small fluctuations push it over and back under the limit repeatedly. The alarm is then a
nuisance: it trains operators to ignore it and can hide a real increase in vibration.

## Diagnostic steps
1. Count the activations per hour and their duration from the alarm history.
2. Look at the vibration trend: a steady value near the limit points to tuning; a rising trend
   points to a mechanical problem.
3. Inspect the fan for blade damage, ice or deposits, loose bolts and gearbox oil level.

## Fixes
- Mechanical cause found: repair it first (balance blades, tighten bolts, correct the oil
  level).
- Value steady near the limit: apply alarm rationalization. Add a deadband of about 5 percent
  and an on-delay of 10 to 30 seconds, so the alarm only activates for sustained vibration.
- Record the change through the alarm management change process (see SI-ALM-002).

## Related alarms
A cooling tower fan that stops or runs with high vibration reduces cooling-water performance.
Watch for high cooling-water inlet temperature on exchangers served by the tower, such as
HX-301 (see OP-HX-001).

## Do not
Do not simply shelve or disable the alarm. A suppressed vibration alarm can miss a real blade
failure.
