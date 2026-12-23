"""
Each practice against a fixture whose answer is known by construction.

The tests are written from the ontology's `:check` strings, not from the
implementation, so that an implementation which disagrees with the declaration
fails rather than being blessed by a test copied from it.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixtures as F  # noqa: E402
from upsbmp import practices  # noqa: E402

P = practices.default_params()


def fire(fn, df, **over):
    p = {**P, **over}
    return fn(practices.prepare(df), p).astype(bool)


# ---------------------------------------------------------------- BMP01 ----
def test_bmp01_fires_when_a_day_exceeds_the_transfer_budget():
    """:check "transfers_per_day > :maxTransfersPerDay"  (default 4)"""
    df = F.frame(F.day([1, 5, 9, 13, 17]))          # 5 transfers in one day
    assert fire(practices.bmp01_excessive_transfer_frequency, df).sum() == 24


def test_bmp01_silent_at_exactly_the_budget():
    """`>` not `>=` — four transfers on a 4-per-day budget is compliant."""
    df = F.frame(F.day([1, 5, 9, 13]))              # exactly 4
    assert fire(practices.bmp01_excessive_transfer_frequency, df).sum() == 0


def test_bmp01_counts_per_local_day_not_across_the_whole_window():
    """Four transfers on each of two days is compliant; eight in a row is not."""
    df = F.frame(F.day([1, 5, 9, 13], repeat=2))    # 4 + 4
    assert fire(practices.bmp01_excessive_transfer_frequency, df).sum() == 0


def test_bmp01_does_not_flag_a_compliant_day_next_to_a_violating_one():
    df = F.frame(F.day([1, 5, 9, 13, 17]) + F.day([2]))
    m = fire(practices.bmp01_excessive_transfer_frequency, df)
    assert m[:24].all() and not m[24:].any()


# ---------------------------------------------------------------- BMP02 ----
def test_bmp02_fires_on_a_transfer_in_the_unattended_window():
    """:check "on_battery_hour AND hour_local IN [0,5]"  (default 0..5)"""
    df = F.frame(F.day([3]))                        # 03:00 local
    assert fire(practices.bmp02_unattended_hour_transfer, df).sum() == 1


def test_bmp02_window_is_inclusive_at_both_ends():
    for h in (0, 5):
        df = F.frame(F.day([h]))
        assert fire(practices.bmp02_unattended_hour_transfer, df).sum() == 1, f"hour {h}"


def test_bmp02_silent_one_hour_past_the_window():
    df = F.frame(F.day([6]))
    assert fire(practices.bmp02_unattended_hour_transfer, df).sum() == 0


def test_bmp02_uses_local_time_not_utc():
    """
    17:00 UTC is 03:00 the next local day. A rule reading UTC would call this
    attended; the facility's night is what matters.
    """
    df = F.frame(F.day([3]))                        # 03:00 local == 17:00 UTC
    prepared = practices.prepare(df)
    assert prepared.loc[prepared.on_ob, "hour_local"].iloc[0] == 3
    assert fire(practices.bmp02_unattended_hour_transfer, df).sum() == 1


def test_bmp02_silent_when_off_battery_in_an_unattended_hour():
    df = F.frame(F.day([]))                         # quiet night
    assert fire(practices.bmp02_unattended_hour_transfer, df).sum() == 0


# ---------------------------------------------------------------- BMP03 ----
def test_bmp03_fires_when_a_run_reaches_the_threshold():
    """
    :check "consecutive_on_battery_hours >= :maxConsecutiveOnBatteryHours" (4)

    Semantics worth stating: a run flags from the hour at which it *becomes*
    prolonged onward. The first three hours of a four-hour discharge were not
    yet a violation when they happened. So a 4-hour run yields one flagged hour
    and a 6-hour run yields three.
    """
    df = F.frame([1, 1, 1, 1, 0, 0, 0, 0])
    m = fire(practices.bmp03_prolonged_on_battery, df)
    assert m.sum() == 1 and m[3]


def test_bmp03_flags_every_hour_after_the_threshold_is_crossed():
    df = F.frame([1, 1, 1, 1, 1, 1, 0, 0])          # 6-hour run
    m = fire(practices.bmp03_prolonged_on_battery, df)
    assert m.sum() == 3 and not m[:3].any()


def test_bmp03_silent_below_the_threshold():
    df = F.frame([1, 1, 1, 0, 1, 1, 1, 0])
    assert fire(practices.bmp03_prolonged_on_battery, df).sum() == 0


def test_bmp03_does_not_flag_long_off_battery_runs():
    """
    The `& on_ob` guard. A week of clean mains power is not a violation, and a
    run-length computed without the guard would flag it.
    """
    df = F.frame([0] * 200 + [1, 1])
    assert fire(practices.bmp03_prolonged_on_battery, df).sum() == 0


def test_bmp03_run_breaks_on_a_single_off_hour():
    """3 + 4 hours split by one off-hour: only the second run ever qualifies."""
    df = F.frame([1, 1, 1, 0, 1, 1, 1, 1])
    m = fire(practices.bmp03_prolonged_on_battery, df)
    assert not m[:4].any() and m[7] and m.sum() == 1


# ---------------------------------------------------------------- BMP04 ----
def test_bmp04_fires_on_a_power_quality_burst():
    """:check "non_ob_event_rows >= :pqBurstPerHour"  (default 5)"""
    df = F.frame([0, 0, 0], non_ob=[0, 5, 4])
    assert fire(practices.bmp04_power_quality_burst, df).sum() == 1


def test_bmp04_silent_below_the_burst_threshold():
    df = F.frame([0] * 5, non_ob=[0, 1, 4, 3, 2])
    assert fire(practices.bmp04_power_quality_burst, df).sum() == 0


def test_bmp04_is_independent_of_on_battery_state():
    """Mains-side events matter whether or not the battery came online."""
    a = F.frame([0], non_ob=[9])
    b = F.frame([1], non_ob=[9])
    assert fire(practices.bmp04_power_quality_burst, a).sum() == 1
    assert fire(practices.bmp04_power_quality_burst, b).sum() == 1


# ---------------------------------------------------------------- BMP05 ----
def test_bmp05_fires_on_any_alarm_transfer():
    """:check "on_battery_alarm_rows >= 1" — no threshold to tune."""
    df = F.frame([0, 0], alarm=[0, 1])
    assert fire(practices.bmp05_alarm_transfer, df).sum() == 1


def test_bmp05_ignores_normal_severity_transfers():
    df = F.frame([1, 1], alarm=[0, 0])
    assert fire(practices.bmp05_alarm_transfer, df).sum() == 0


# ---------------------------------------------------------------- BMP06 ----
def test_bmp06_fires_once_the_exercise_interval_is_exceeded():
    """:check "consecutive_days_without_on_battery >= :exerciseIntervalDays" (30)"""
    # 29 quiet days then a transfer: never reaches 30
    df = F.frame(F.quiet(29) + F.day([12]))
    assert fire(practices.bmp06_missing_exercise, df).sum() == 0


def test_bmp06_fires_on_the_thirtieth_quiet_day():
    df = F.frame(F.quiet(30))
    m = fire(practices.bmp06_missing_exercise, df)
    # only the final day is the 30th consecutive quiet day
    assert m[:29 * 24].sum() == 0 and m[29 * 24:].sum() == 24


def test_bmp06_counts_every_day_thereafter_not_just_the_first():
    """A 40-day drought is 11 flagged days: the condition persists."""
    df = F.frame(F.quiet(40))
    m = fire(practices.bmp06_missing_exercise, df)
    assert m.sum() == 11 * 24


def test_bmp06_resets_on_a_transfer():
    """29 quiet, a transfer, 29 quiet — the counter never reaches 30."""
    df = F.frame(F.quiet(29) + F.day([12]) + F.quiet(29))
    assert fire(practices.bmp06_missing_exercise, df).sum() == 0


def test_bmp06_a_drought_before_a_transfer_still_counts():
    """Reset is forward-looking only: the earlier drought already violated."""
    df = F.frame(F.quiet(30) + F.day([12]) + F.quiet(10))
    assert fire(practices.bmp06_missing_exercise, df).sum() == 24


def test_bmp06_is_the_absence_of_evidence_practice():
    """
    BMP06 fires on a window containing no on-battery activity at all. That is
    the paper's structural argument: a model whose target is the *presence* of
    future on-battery activity has nothing to condition on here.
    """
    df = F.frame(F.quiet(45))
    assert not practices.prepare(df).on_ob.any()
    assert fire(practices.bmp06_missing_exercise, df).sum() > 0


# ------------------------------------------------------------- evaluate ----
def test_evaluate_returns_every_declared_practice():
    df = F.frame(F.quiet(2))
    out = practices.evaluate(df)
    assert set(out) == set(practices.RULES)
    assert all(len(s) == len(df) for s in out.values())


def test_evaluate_accepts_a_raw_frame_without_prepare():
    """Callers should not have to know about the derived columns."""
    df = F.frame(F.quiet(2))
    assert "on_ob" not in df.columns
    practices.evaluate(df)
    assert "on_ob" not in df.columns, "evaluate must not mutate the caller's frame"


def test_prepare_rejects_a_frame_missing_required_columns():
    df = F.frame(F.quiet(1)).drop(columns=["non_ob_event_rows"])
    with pytest.raises(KeyError, match="non_ob_event_rows"):
        practices.prepare(df)


def test_rules_are_parameterised_not_hardcoded():
    """Lower the exercise interval and the same data becomes compliant."""
    df = F.frame(F.quiet(10))
    assert fire(practices.bmp06_missing_exercise, df, exercise_interval_days=10).sum() > 0
    assert fire(practices.bmp06_missing_exercise, df, exercise_interval_days=30).sum() == 0


def test_prepare_is_idempotent():
    df = practices.prepare(F.frame(F.quiet(1)))
    again = practices.prepare(df)
    assert (again["on_ob"].to_numpy() == df["on_ob"].to_numpy()).all()


# ------------------------------------------------------- stress frame -------
def test_stress_frame_provokes_every_practice():
    """
    The real 99-day window leaves BMP01 and BMP03 at zero, so the honest demo
    has two silent rules. This frame exists so that all six are exercised in one
    run and a wiring mistake in any of them is caught.
    """
    from upsbmp import data

    df = practices.prepare(data.stress_frame())
    v = practices.evaluate(df)
    silent = [n for n, m in v.items() if not m.any()]
    assert not silent, f"stress frame failed to provoke: {silent}"


def test_stress_frame_drought_actually_suppresses_transfers():
    """The BMP06 injection must be a real drought, not a sparse stretch."""
    from upsbmp import data

    df = practices.prepare(data.stress_frame())
    tail = df[df.date >= sorted(set(df.date))[len(set(df.date)) - 34]]
    assert not tail.on_ob.any()
