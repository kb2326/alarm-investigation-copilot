---
doc_id: OP-DA-001
title: "Deaerator Level Control"
doc_type: operating_procedure
asset_types: [deaerator]
asset_ids: [DA-101]
revision: C
effective_date: 2025-12-05
---
# Deaerator Level Control

## Purpose
Deaerator DA-101 removes dissolved oxygen from boiler feedwater and stores it as the suction
source for boiler feed pumps BFP-101 and BFP-102. Its level sets the suction head available to
the pumps, so a falling level directly increases the risk of pump cavitation.

## Normal operation
- Normal level band: 45 to 75 percent. Level Low alarm at 35 percent.
- The level controller adjusts the condensate make-up valve. Keep it in automatic.
- Operating pressure is held by the pegging steam valve.

## Response to Level Low
1. Acknowledge the alarm and confirm the reading against the local gauge glass.
2. Check the make-up valve. If it is not opening, switch the controller to manual and open the
   valve to restore level.
3. Check condensate return flow and the make-up water supply.
4. Warn the feed pump operator: a low deaerator level reduces pump suction head. Watch for
   Discharge Pressure Low and Suction Strainer DP High on the running feed pump.
5. If level keeps falling below 25 percent, reduce boiler load to cut feedwater demand.
6. Inform the shift supervisor.

## Effect on the feed pumps
Low deaerator level and a fouled suction strainer add together: each lowers the suction head at
the pump. Events where Level Low and Discharge Pressure Low occur within a few minutes of each
other should be reported, because they speed up cavitation damage. See TG-BFP-020.

## Records
Record the minimum level reached, the duration below the alarm limit, and any feed pump alarms
during the same period.
