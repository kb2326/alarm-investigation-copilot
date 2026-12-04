---
doc_id: SI-ALM-002
title: "Alarm Response Principles"
doc_type: safety_instruction
asset_types: [general]
asset_ids: []
revision: B
effective_date: 2025-08-15
---
# Alarm Response Principles

## Purpose
These principles follow the alarm management lifecycle in ISA-18.2. Every alarm must indicate
an abnormal condition that needs a timely operator action.

## Responding to an alarm
1. Acknowledge: confirm you have seen the alarm. Acknowledging does not fix anything.
2. Diagnose: check the reading against another instrument, look at the trend, and find related
   alarms on the same or connected equipment that came first.
3. Respond: follow the alarm response procedure for that alarm, within its time to respond.
4. Monitor: confirm the condition returns to normal and the alarm clears.

## Priorities
- Critical: immediate action, consequences within minutes.
- High: prompt action, consequences within about 30 minutes.
- Medium: action within the shift.
Several alarms at once should be handled highest priority first, and the earliest alarm in a
chain is usually closest to the root cause.

## Nuisance alarms
- Chattering alarm: an alarm that repeatedly activates and clears within a short time, often
  many times an hour. It distracts operators and hides real alarms. Report it for
  rationalization; tuning the deadband or adding an on-delay is the usual fix.
- Stale alarm: an alarm that stays active, or acknowledged but not cleared, for hours. Either
  the condition needs action or the alarm no longer reflects a real need.
- Alarm flood: more than 10 alarms in 10 minutes for one operator. Focus on the highest
  priority alarms and the first alarm in the flood.

## Escalation
Inform the shift supervisor for any critical alarm, any alarm whose response procedure cannot
be followed, and any alarm that keeps returning after the response.
