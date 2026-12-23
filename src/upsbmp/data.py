"""
Loading the hourly observation table, and being straight about who can get it.

The companion dataset is **private**. It sits on Kaggle as
`trevoragankarch/bms-on-battery-hourly-ml-v2` with `isPrivate: true`, and its
own README states it was derived from instrument telemetry under a data
agreement with the instruction *keep private — do not publish or redistribute*.

So this repository cannot ship the data, and a reader without access cannot
reproduce Table II and Table III. That is a real limitation of the artifact and
it is stated here rather than hidden behind a `fetch_data.py` that would fail
confusingly. What is reproducible without the data:

  - the ontology parses, and every declared practice has an implementation
  - every rule's logic, against the synthetic fixtures in `tests/fixtures.py`
  - the alignment arithmetic and its edge cases
  - the model protocol, on any table with the same schema

`tests/` runs entirely on synthetic frames for exactly this reason.
"""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

KAGGLE_REF = "trevoragankarch/bms-on-battery-hourly-ml-v2"
FILENAME = "bms_on_battery_hourly_ml_v2.csv"

#: the schema the engine expects, with the paper's 99-day window for reference
SCHEMA = {
    "timestamp_utc": "UTC timestamp of the hourly bucket",
    "timestamp_local_plus10": "local facility timestamp (UTC+10)",
    "on_battery_alarm_rows": "hourly count of alarm-severity on-battery events",
    "on_battery_normal_rows": "hourly count of normal-severity on-battery events",
    "non_ob_event_rows": "hourly count of non-on-battery (mains-side) events",
    "target_on_battery_next_6h": "binary: any on-battery activity in the next 6 h",
}

PAPER_WINDOW = {"days": 99, "hourly_buckets": 2343,
                "span": "31 August - 7 December", "target_prevalence": 0.0154}


class DataNotAvailable(RuntimeError):
    pass


def load(path: str | os.PathLike | None = None) -> pd.DataFrame:
    """
    Read the hourly observation table.

    Order of resolution: explicit `path`, then `$UPS_BMP_DATA`, then
    `data/bms_on_battery_hourly_ml_v2.csv`. Raises `DataNotAvailable` with the
    access situation explained rather than a bare FileNotFoundError.
    """
    candidates = []
    if path:
        candidates.append(Path(path))
    if os.environ.get("UPS_BMP_DATA"):
        candidates.append(Path(os.environ["UPS_BMP_DATA"]))
    here = Path(__file__).resolve().parents[2]
    candidates += [here / "data" / FILENAME, Path.cwd() / FILENAME]

    for c in candidates:
        if c and c.exists():
            df = pd.read_csv(c, parse_dates=["timestamp_utc"])
            missing = [k for k in SCHEMA if k not in df.columns]
            if missing:
                raise KeyError(
                    f"{c} is missing required column(s): {', '.join(missing)}")
            return df

    raise DataNotAvailable(
        "The observation table is not present, and it is not available for "
        "download.\n\n"
        f"  expected one of: {', '.join(str(c) for c in candidates if c)}\n\n"
        f"  The companion dataset ({KAGGLE_REF}) is PRIVATE on Kaggle. It was "
        "derived from facility NMC event logs under a data agreement that says "
        "keep private, do not publish or redistribute. Only hourly aggregate "
        "counts ever left the facility, and those stay private too.\n\n"
        "  To run the full reproduction you must be a party to that agreement "
        "and point $UPS_BMP_DATA at your own copy.\n"
        "  Everything else in this repo - the ontology, the six rules, the "
        "alignment arithmetic, the model protocol - runs on the synthetic "
        "fixtures in tests/, via: pytest"
    )


def stress_frame(days: int = 60) -> pd.DataFrame:
    """
    A frame built so that all six practices fire. Not representative of anything.

    The real 99-day window leaves BMP01 and BMP03 at zero — the facility simply
    never transferred five times in a day or sat on battery for four continuous
    hours — so `synthetic_frame` reproducing those zeros is correct behaviour and
    a poor demonstration. This frame exists so a reader can see all six rules
    working in one run, and so the wiring of each rule into the report is covered.

    Every violation is labelled in `stress_frame.notes`.
    """
    import numpy as np

    rng = np.random.default_rng(2)
    df = synthetic_frame(days=days, seed=4, exercise_drought=False)
    ob = (df.on_battery_alarm_rows + df.on_battery_normal_rows) > 0
    local_h = df.timestamp_local_plus10.dt.hour.to_numpy()

    # BMP01: five transfers in one local day
    d0 = 5 * 24
    for k, h in enumerate((2, 6, 10, 14, 18)):
        i = d0 + h
        df.loc[i, ["on_battery_normal_rows", "on_battery_alarm_rows"]] = [1, 0]
    # BMP02: a transfer at 03:00 local
    i = int(np.argmax((local_h == 3) & (np.arange(len(df)) > 24 * 10)))
    df.loc[i, "on_battery_normal_rows"] = 1
    # BMP03: six continuous hours on battery
    j = 24 * 20
    df.loc[j:j + 5, "on_battery_normal_rows"] = 1
    df.loc[j:j + 5, "on_battery_alarm_rows"] = 0
    # BMP04: a mains-side burst
    df.loc[24 * 30 + 4, "non_ob_event_rows"] = 9
    # BMP05: an alarm-severity transfer. Placed before the drought below, which
    # zeroes every on-battery column in its range and would silently erase an
    # injection made after it.
    df.loc[24 * 10 + 9, "on_battery_alarm_rows"] = 1
    # BMP06: a 34-day drought with no transfers at all
    lo, hi = 24 * (days - 36), 24 * days
    df.loc[lo:hi, ["on_battery_normal_rows", "on_battery_alarm_rows"]] = 0

    ob = (df.on_battery_alarm_rows + df.on_battery_normal_rows) > 0
    fwd = ob.astype(int).rolling(6, min_periods=1).max().shift(-6).fillna(0)
    df["target_on_battery_next_6h"] = (fwd > 0).astype(int)

    df.attrs["notes"] = {
        "BMP01": f"five transfers on one day (hour {d0 + 2})",
        "BMP02": "transfer at 03:00 local",
        "BMP03": "six continuous on-battery hours",
        "BMP04": "nine mains-side events in one hour",
        "BMP05": "one alarm-severity transfer",
        "BMP06": f"34-day transfer drought over the last {days - 36}-{days} days",
    }
    return df


def synthetic_frame(days: int = 99, seed: int = 0,
                    prevalence: float = PAPER_WINDOW["target_prevalence"],
                    night_bias: float = 0.6,
                    exercise_drought: bool = True) -> pd.DataFrame:
    """
    A frame with the real schema and plausible structure, for tests and for
    trying the engine without the data.

    Not a stand-in for the real thing in any quantitative sense: it has no
    facility, no weather, no grid behaviour. It exists so the rule logic can be
    exercised against known ground truth, which is what the tests need and the
    paper's numbers do not.

    Defaults are tuned to the published window rather than to convenience:
    99 days and ~1.5% target prevalence, matching the paper. Two structural
    features are reproduced because the paper's findings depend on them:

    `night_bias`
        transfers concentrate in the unattended window. This is the same
        time-of-day structure the permutation audit exposes in the model, and
        the reason the divergence result is interesting.

    `exercise_drought`
        a stretch with no transfers at all, so BMP06 has something to find.
        BMP06 is the paper's central finding and the one a presence-prediction
        model cannot represent, so a demo that could not show it would be a weak
        demo. Real droughts arise from neglect, not from a parameter; this is a
        stand-in for the shape of the data, not its cause.
    """
    import numpy as np

    rng = np.random.default_rng(seed)
    hours = days * 24
    start = pd.Timestamp("2026-01-01", tz="UTC")
    ts = pd.date_range(start, periods=hours, freq="h")
    # The facility's night, not UTC's. The unattended window in BMP02 is defined
    # in local time, so biasing on the UTC clock would put the generator's
    # structure eight to fourteen hours away from the window the practice reads —
    # and the permutation audit's time-of-day argument would be testing nothing.
    hour_local = (ts + pd.Timedelta(hours=10)).hour.to_numpy()

    # A stretch with no transfers at all, so BMP06 has something to find. Sized
    # against the window rather than fixed: the real 99-day window contained a
    # drought long enough to fire BMP06 on 23 days while still yielding ~36
    # positive target hours, and a generator that reproduces one and not the
    # other is not reproducing the shape of the data.
    drought_len = min(int(hours * 0.36), 38 * 24) if exercise_drought else 0
    drought_lo = (hours - drought_len) // 3
    in_drought = np.zeros(hours, dtype=bool)
    in_drought[drought_lo:drought_lo + drought_len] = True

    # Hourly on-battery rate that yields the requested 6-hour target prevalence,
    # renormalised over the non-drought hours so the drought does not silently
    # change the study's prevalence.
    hourly_p = 1.0 - (1.0 - prevalence) ** (1.0 / 6.0)
    active = (~in_drought).sum()
    n_events = rng.binomial(hours - drought_len, hourly_p)

    # Night-biased sampling: transfers concentrate in the unattended window.
    # This is the structure the permutation audit exposes in the model, and the
    # reason the divergence result is interesting rather than an artefact.
    weight = np.where((hour_local >= 0) & (hour_local <= 5), 1.0 + night_bias,
                      np.maximum(1.0 - night_bias, 0.0))
    weight = np.where(in_drought, 0.0, weight)
    if weight.sum() <= 0:
        weight = np.where(in_drought, 0.0, 1.0)
    prob = weight / weight.sum()

    on_ob = np.zeros(hours, dtype=bool)
    if n_events:
        on_ob[rng.choice(hours, size=min(n_events, hours), replace=False, p=prob)] = True

    alarm = on_ob & (rng.random(hours) < 0.08)
    normal = on_ob & ~alarm

    non_ob = rng.poisson(0.4, hours)
    burst = rng.random(hours) < 0.004
    non_ob[burst] += rng.integers(5, 12, burst.sum())

    df = pd.DataFrame({
        "timestamp_utc": ts,
        "timestamp_local_plus10": ts + pd.Timedelta(hours=10),
        "on_battery_alarm_rows": alarm.astype(int),
        "on_battery_normal_rows": normal.astype(int),
        "non_ob_event_rows": non_ob,
    })
    # target: any on-battery activity in the next 6 hours
    ob = (df.on_battery_alarm_rows + df.on_battery_normal_rows) > 0
    fwd = ob.astype(int).rolling(6, min_periods=1).max().shift(-6).fillna(0)
    df["target_on_battery_next_6h"] = (fwd > 0).astype(int)

    # Engineered columns, matching the real table's schema so the model sees the
    # same feature set it saw in the paper. The permutation audit depends on
    # these existing: the paper's claim is that the model leans on time-of-day
    # features, and a frame without them cannot test that.
    local = pd.to_datetime(df["timestamp_local_plus10"], utc=True)
    df["hour_local"] = local.dt.hour
    df["day_of_week"] = local.dt.day_of_week
    df["is_weekend"] = (local.dt.day_of_week >= 5).astype(int)
    df["hour_sin"] = np.sin(2 * np.pi * df.hour_local / 24)
    df["hour_cos"] = np.cos(2 * np.pi * df.hour_local / 24)
    df["non_ob_roll_24h"] = df.non_ob_event_rows.rolling(24, min_periods=1).sum()
    df["non_ob_roll_72h"] = df.non_ob_event_rows.rolling(72, min_periods=1).sum()
    df["ob_alarm_roll_24h"] = df.on_battery_alarm_rows.rolling(24, min_periods=1).sum()
    return df
