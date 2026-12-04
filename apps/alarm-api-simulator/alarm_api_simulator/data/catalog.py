"""Static plant asset catalog and asset search."""

import re
from dataclasses import dataclass
from datetime import date
from typing import Literal

Criticality = Literal["high", "medium", "low"]


@dataclass(frozen=True)
class Asset:
    asset_id: str
    name: str
    asset_type: str
    site: str
    unit: str
    manufacturer: str
    model: str
    install_date: date
    criticality: Criticality
    operating_limits: dict[str, float]
    related: tuple[tuple[str, str], ...] = ()
    maintenance: tuple[tuple[date, str, str], ...] = ()


def _a(*args: object, **kwargs: object) -> Asset:
    return Asset(*args, **kwargs)  # type: ignore[arg-type]


_ALL = [
    _a("BFP-101", "Boiler Feed Pump 101", "boiler_feed_pump", "EastRefinery", "Unit 2",
       "Sulzer", "MBN 80", date(2014, 3, 12), "high",
       {"discharge_pressure_min_bar": 95.0, "bearing_temp_max_c": 85.0, "vibration_max_mm_s": 7.1},
       (("DA-101", "suction source"), ("BLR-201", "feeds"), ("BFP-102", "standby pair")),
       ((date(2026, 6, 27), "WO-48211", "Suction strainer cleaned"),
        (date(2026, 9, 2), "WO-50977", "Bearing inspection, no defects found"))),
    _a("BFP-102", "Boiler Feed Pump 102", "boiler_feed_pump", "EastRefinery", "Unit 2",
       "Sulzer", "MBN 80", date(2014, 3, 12), "high",
       {"discharge_pressure_min_bar": 95.0, "motor_current_max_a": 410.0},
       (("DA-101", "suction source"), ("BLR-201", "feeds"), ("BFP-101", "standby pair")),
       ((date(2026, 8, 14), "WO-49930", "Motor insulation resistance test"),)),
    _a("DA-101", "Deaerator 101", "deaerator", "EastRefinery", "Unit 2",
       "Stork", "DT-40", date(2013, 11, 5), "high", {"level_min_pct": 35.0},
       (("BFP-101", "supplies"), ("BFP-102", "supplies"))),
    _a("BLR-201", "Boiler 201", "boiler", "EastRefinery", "Unit 2",
       "Babcock", "FM-120", date(2013, 9, 30), "high", {"drum_level_min_pct": 40.0},
       (("BFP-101", "fed by"), ("BFP-102", "fed by"))),
    _a("HX-301", "Heat Exchanger 301", "heat_exchanger", "EastRefinery", "Unit 3",
       "Alfa Laval", "T20", date(2016, 5, 18), "medium", {"outlet_temp_max_c": 140.0},
       (("P-301", "fed by"),)),
    _a("P-301", "Process Pump 301", "centrifugal_pump", "EastRefinery", "Unit 3",
       "KSB", "Etanorm", date(2016, 5, 18), "medium", {"flow_min_m3_h": 40.0},
       (("HX-301", "feeds"),)),
    _a("C-201", "Compressor 201", "compressor", "NorthPlant", "Unit 1",
       "Atlas Copco", "ZH 1600", date(2018, 2, 1), "high", {"discharge_pressure_max_bar": 9.5},
       (("C-202", "parallel train"), ("C-203", "parallel train"))),
    _a("C-202", "Compressor 202", "compressor", "NorthPlant", "Unit 1",
       "Atlas Copco", "ZH 1600", date(2018, 2, 1), "high", {"discharge_pressure_max_bar": 9.5},
       (("C-201", "parallel train"), ("C-203", "parallel train"))),
    _a("C-203", "Compressor 203", "compressor", "NorthPlant", "Unit 1",
       "Atlas Copco", "ZH 1600", date(2019, 7, 9), "high", {"discharge_pressure_max_bar": 9.5},
       (("C-201", "parallel train"), ("C-202", "parallel train"))),
    _a("CT-401", "Cooling Tower Fan 401", "cooling_fan", "NorthPlant", "Unit 4",
       "Howden", "CTF-9", date(2012, 4, 22), "low", {"vibration_max_mm_s": 11.0},
       (("TK-401", "cools"),)),
    _a("TK-401", "Storage Tank 401", "tank", "NorthPlant", "Unit 4",
       "CB&I", "API-650", date(2011, 8, 3), "medium", {"level_max_pct": 90.0},
       (("CT-401", "cooled by"),)),
    _a("M-501", "Motor 501", "electric_motor", "SouthPlant", "Unit 5",
       "ABB", "M3BP 355", date(2017, 10, 16), "high", {"current_max_a": 520.0},
       (("P-501", "drives"), ("MCC-501", "power supply"), ("FAN-501", "cooling"))),
    _a("M-502", "Motor 502", "electric_motor", "SouthPlant", "Unit 5",
       "ABB", "M3BP 280", date(2017, 10, 16), "medium", {"current_max_a": 310.0},
       (("P-501", "standby drive"),)),
    _a("P-501", "Pump 501", "centrifugal_pump", "SouthPlant", "Unit 5",
       "Flowserve", "Durco Mark 3", date(2017, 10, 16), "high", {"flow_min_m3_h": 120.0},
       (("M-501", "driven by"),)),
    _a("MCC-501", "MCC Breaker 501", "breaker", "SouthPlant", "Unit 5",
       "ABB", "Emax 2", date(2017, 10, 16), "high", {"trip_current_a": 600.0},
       (("M-501", "supplies"),)),
    _a("FAN-501", "Cooling Fan 501", "cooling_fan", "SouthPlant", "Unit 5",
       "ebm-papst", "W3G", date(2019, 1, 25), "medium", {"speed_min_rpm": 900.0},
       (("M-501", "cools"),)),
]  # fmt: skip

ASSETS: dict[str, Asset] = {a.asset_id: a for a in _ALL}


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _score(query: str, asset: Asset) -> float:
    q = query.strip().lower()
    name = asset.name.lower()
    if q in (name, asset.asset_id.lower()):
        return 1.0
    if name.startswith(q):
        return 0.9
    q_tokens = _tokens(q)
    if not q_tokens:
        return 0.0
    name_tokens = set(_tokens(name))
    if all(t in name_tokens for t in q_tokens):
        return 0.8
    haystack = f"{name} {asset.asset_type.replace('_', ' ')} {asset.asset_id.lower()}"
    if all(t in haystack for t in q_tokens):
        return 0.6
    return 0.0


def search_assets(
    query: str, unit: str | None, site: str | None, limit: int
) -> list[tuple[Asset, float]]:
    hits = [
        (a, s)
        for a in ASSETS.values()
        if (unit is None or a.unit == unit)
        and (site is None or a.site == site)
        and (s := _score(query, a)) > 0
    ]
    hits.sort(key=lambda h: (-h[1], h[0].asset_id))
    return hits[:limit]
