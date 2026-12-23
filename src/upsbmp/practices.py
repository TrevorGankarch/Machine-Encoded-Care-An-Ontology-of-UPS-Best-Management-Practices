"""
The six UPS-BMP practices, implemented as row-level predicates.

Each function takes an observations frame and a parameter mapping and returns a
boolean Series aligned to the frame's index — one row per violated hour. The
paper's rule is that a practice fires for a *day* if it fires for any hour in
that day; that reduction lives in `alignment.py`, not here.

The defaults are not hard-coded. They are read from the ontology, so
`ups_bmp.ttl` is genuinely the specification and `tests/test_ontology.py` fails
if the two ever disagree.

Every rule is documented with the `:check` string it implements, so a reader
can put the two side by side.
"""

from __future__ import annotations

import pandas as pd

from .ontology import load as load_ontology

#: ontology parameter name -> the short key the engine uses internally
PARAM_KEYS = {
    "maxTransfersPerDay": "max_transfers_per_day",
    "unattendedWindowStart": "unattended_start",
    "unattendedWindowEnd": "unattended_end",
    "maxConsecutiveOnBatteryHours": "max_consecutive_ob",
    "pqBurstPerHour": "pq_burst_per_hour",
    "exerciseIntervalDays": "exercise_interval_days",
}


def default_params() -> dict[str, int | float]:
    """Engine defaults, taken from the ontology's :defaultValue triples."""
    return {PARAM_KEYS[k]: v for k, v in load_ontology().defaults().items()}


# --------------------------------------------------------------------------
# Required columns. Declared once so a wrong input fails with a message naming
# the missing column instead of an AttributeError three frames down.
# --------------------------------------------------------------------------
REQUIRED_COLUMNS = (
    "timestamp_utc",
    "timestamp_local_plus10",
    "on_battery_alarm_rows",
    "on_battery_normal_rows",
    "non_ob_event_rows",
)


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Add the derived columns the rules need. Idempotent; returns a copy."""
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise KeyError(
            "observation table is missing column(s): " + ", ".join(missing) +
            f". Expected at least: {', '.join(REQUIRED_COLUMNS)}")

    out = df.copy()
    if not pd.api.types.is_datetime64_any_dtype(out["timestamp_utc"]):
        out["timestamp_utc"] = pd.to_datetime(out["timestamp_utc"], utc=True)
    out = out.sort_values("timestamp_utc").reset_index(drop=True)

    local = pd.to_datetime(out["timestamp_local_plus10"], utc=True)
    out["hour_local"] = local.dt.hour
    out["date"] = local.dt.date
    out["on_ob"] = (out["on_battery_alarm_rows"] + out["on_battery_normal_rows"]) > 0
    return out


# --------------------------------------------------------------------------
# The six practices
# --------------------------------------------------------------------------
def bmp01_excessive_transfer_frequency(df: pd.DataFrame, p: dict) -> pd.Series:
    """:check "transfers_per_day > :maxTransfersPerDay"

    Counts on-battery hours per local day and flags every hour of a day whose
    count exceeds the budget. Flagging the whole day rather than the marginal
    hour is deliberate: the finding is about the day's maintenance state.
    """
    per_day = df["on_ob"].astype(int).groupby(df["date"]).transform("sum")
    return per_day > p["max_transfers_per_day"]


def bmp02_unattended_hour_transfer(df: pd.DataFrame, p: dict) -> pd.Series:
    """:check "on_battery_hour AND hour_local IN [0,5]"

    Transfers during the unattended window cannot be observed and aborted
    safely, so they belong in an attended maintenance slot.
    """
    return df["on_ob"] & df["hour_local"].between(p["unattended_start"], p["unattended_end"])


def bmp03_prolonged_on_battery(df: pd.DataFrame, p: dict) -> pd.Series:
    """:check "consecutive_on_battery_hours >= :maxConsecutiveOnBatteryHours"

    Run-length over consecutive on-battery hours. `groupby(cumcount)` on a
    change-detection mask is the standard idiom; the trailing `& on_ob` stops a
    long run of *off*-battery hours from being flagged.
    """
    s = df["on_ob"].astype(int)
    run = s.groupby((s != s.shift()).cumsum()).cumcount() + 1
    return (run >= p["max_consecutive_ob"]) & df["on_ob"]


def bmp04_power_quality_burst(df: pd.DataFrame, p: dict) -> pd.Series:
    """:check "non_ob_event_rows >= :pqBurstPerHour"

    A burst of mains-side events in one hour warrants investigation even when
    the battery never came online.
    """
    return df["non_ob_event_rows"] >= p["pq_burst_per_hour"]


def bmp05_alarm_transfer(df: pd.DataFrame, p: dict) -> pd.Series:
    """:check "on_battery_alarm_rows >= 1"

    Any alarm-severity transfer implies an abnormal condition. No threshold to
    tune — this is the one practice with no parameter in the ontology.
    """
    return df["on_battery_alarm_rows"] >= 1


def bmp06_missing_exercise(df: pd.DataFrame, p: dict) -> pd.Series:
    """:check "consecutive_days_without_on_battery >= :exerciseIntervalDays"

    The absence-of-evidence practice, and the paper's central example: a model
    trained to predict the *presence* of on-battery activity cannot represent
    this. A day is flagged if it is the 30th (or later) consecutive day with no
    recorded transfer, so a 40-day drought flags 11 days, not one.
    """
    any_ob = df.groupby("date")["on_ob"].any().sort_index()
    bad, run = {}, 0
    for day, seen in any_ob.items():
        run = 0 if seen else run + 1
        bad[day] = run >= p["exercise_interval_days"]
    return df["date"].map(bad).fillna(False).astype(bool)


#: registry keyed by the ontology's practice local-names. `test_ontology.py`
#: asserts this set equals the set declared in ups_bmp.ttl.
RULES = {
    "BMP01_ExcessiveTransferFrequency": bmp01_excessive_transfer_frequency,
    "BMP02_UnattendedHourTransfer": bmp02_unattended_hour_transfer,
    "BMP03_ProlongedOnBattery": bmp03_prolonged_on_battery,
    "BMP04_PowerQualityBurst": bmp04_power_quality_burst,
    "BMP05_AlarmTransfer": bmp05_alarm_transfer,
    "BMP06_MissingExercise": bmp06_missing_exercise,
}


def evaluate(df: pd.DataFrame, params: dict | None = None) -> dict[str, pd.Series]:
    """Run every declared practice. Returns {practice_name: bool Series}."""
    p = {**default_params(), **(params or {})}
    frame = df if "on_ob" in df.columns else prepare(df)
    return {name: rule(frame, p).fillna(False).astype(bool) for name, rule in RULES.items()}
