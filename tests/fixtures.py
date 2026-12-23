"""
Hand-built frames with known ground truth.

Every fixture here is small enough to verify by eye. That is the point: a rule
that fires on a 2,343-row table tells you nothing, but a rule that fires on
exactly the three hours you expected, in a nine-row table, is checked.

The frame starts at 14:00 UTC so that local time (UTC+10) begins at midnight.
Each 24-row block is therefore exactly one local day, which is what BMP01 and
BMP06 group by — and getting that alignment wrong is precisely the kind of
off-by-one that would make a day-level rule silently measure the wrong thing.
"""

from __future__ import annotations

import pandas as pd

#: 2026-03-01 00:00 local (UTC+10) == 2026-02-28 14:00 UTC
START_UTC = pd.Timestamp("2026-02-28 14:00", tz="UTC")
LOCAL_OFFSET = pd.Timedelta(hours=10)


def frame(on_battery: list[int], alarm: list[int] | None = None,
          non_ob: list[int] | None = None, pad_to_days: int | None = None) -> pd.DataFrame:
    """
    One row per hour, starting at local midnight.

    `on_battery[i]` is the i-th hour. `alarm` and `non_ob` default to zero so a
    test only sets what it is about — a BMP05 test should not have to think
    about power-quality bursts.
    """
    n = len(on_battery)
    if pad_to_days is not None:
        n = max(n, pad_to_days * 24)
        on_battery = list(on_battery) + [0] * (n - len(on_battery))
    ts = pd.date_range(START_UTC, periods=n, freq="h")
    return pd.DataFrame({
        "timestamp_utc": ts,
        "timestamp_local_plus10": ts + LOCAL_OFFSET,
        "on_battery_alarm_rows": (alarm if alarm is not None else [0] * n)[:n],
        "on_battery_normal_rows": list(on_battery)[:n],
        "non_ob_event_rows": (non_ob if non_ob is not None else [0] * n)[:n],
        "target_on_battery_next_6h": 0,
    })


def day(local_hours: list[int], repeat: int = 1) -> list[int]:
    """A local day with on-battery activity at the given local hours."""
    row = [0] * 24
    for h in local_hours:
        row[h] = 1
    return row * repeat


def quiet(n_days: int) -> list[int]:
    return [0] * (n_days * 24)
