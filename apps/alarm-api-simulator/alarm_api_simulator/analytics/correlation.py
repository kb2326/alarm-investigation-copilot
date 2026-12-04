"""Co-occurrence correlation for POST /alarms/correlation."""

from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import median

from ..data.generator import Alarm

TOP_N = 20


@dataclass(frozen=True)
class Pair:
    a_asset: str
    a_name: str
    b_asset: str
    b_name: str
    support: int
    confidence: float
    lift: float
    median_lag_minutes: float


def correlate(
    anchors: Sequence[Alarm],
    candidates: Sequence[Alarm],
    lag: int,
    window_minutes: float,
    min_support: int,
) -> list[Pair]:
    """For each anchor (asset, name) and candidate (asset, name): how often they co-occur.

    support    = anchors with at least one candidate within +-lag minutes
    confidence = support / anchor count
    lift       = confidence / (candidate count * 2 * lag / window_minutes)
    median lag = median over supporting anchors of (nearest candidate start - anchor start);
                 negative means the candidate usually comes first.
    """
    cands = sorted(candidates, key=lambda c: c.start_time)
    cand_starts = [c.start_time.timestamp() for c in cands]
    cand_count: dict[tuple[str, str], int] = defaultdict(int)
    for c in cands:
        cand_count[(c.asset_id, c.alarm_name)] += 1

    anchor_groups: dict[tuple[str, str], list[Alarm]] = defaultdict(list)
    for a in anchors:
        anchor_groups[(a.asset_id, a.alarm_name)].append(a)

    pairs: list[Pair] = []
    lag_s = lag * 60
    for a_key, group in anchor_groups.items():
        lags: dict[tuple[str, str], list[float]] = defaultdict(list)
        for anchor in group:
            t = anchor.start_time.timestamp()
            nearest: dict[tuple[str, str], float] = {}
            lo, hi = bisect_left(cand_starts, t - lag_s), bisect_right(cand_starts, t + lag_s)
            for c in cands[lo:hi]:
                key = (c.asset_id, c.alarm_name)
                if c.alarm_id == anchor.alarm_id or key == a_key:
                    continue
                d = (c.start_time.timestamp() - t) / 60
                if key not in nearest or abs(d) < abs(nearest[key]):
                    nearest[key] = d
            for key, d in nearest.items():
                lags[key].append(d)
        for b_key, found in lags.items():
            support = len(found)
            if support < min_support:
                continue
            confidence = support / len(group)
            expected = cand_count[b_key] * 2 * lag / window_minutes
            pairs.append(
                Pair(
                    a_asset=a_key[0],
                    a_name=a_key[1],
                    b_asset=b_key[0],
                    b_name=b_key[1],
                    support=support,
                    confidence=round(confidence, 3),
                    lift=round(confidence / expected, 2) if expected else 0.0,
                    median_lag_minutes=round(median(found), 1),
                )
            )
    pairs.sort(key=lambda p: (-p.support, -p.confidence, p.a_name, p.b_asset, p.b_name))
    return pairs[:TOP_N]
