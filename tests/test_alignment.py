"""
Alignment arithmetic. Small sets, answers you can compute in your head.

The paper's headline is a Jaccard of 0.048 on 99 days, so the function that
produces it needs to be right on cases where correctness is obvious.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from upsbmp import alignment  # noqa: E402


def test_perfect_agreement():
    a = alignment.align({"x": {1, 2, 3}}, {1, 2, 3})
    assert (a.concordant, a.practice_only, a.model_only) == (3, 0, 0)
    assert a.jaccard == pytest.approx(1.0)


def test_total_disagreement():
    a = alignment.align({"x": {1, 2}}, {3, 4})
    assert (a.concordant, a.practice_only, a.model_only) == (0, 2, 2)
    assert a.jaccard == pytest.approx(0.0)


def test_jaccard_of_the_papers_headline_case():
    """
    2 concordant, 29 practice-only, 11 model-only -> union 42, J = 2/42 = 0.048.
    This is the published number, pinned here as arithmetic that can be checked
    without the private data.
    """
    bmp = {0, 1} | set(range(2, 31))        # 2 concordant + 29 practice-only = 31
    model = {0, 1} | set(range(32, 43))     # 2 concordant + 11 model-only = 13
    a = alignment.align({"ANY": bmp}, model)
    assert (a.bmp_days, a.model_days) == (31, 13)
    assert (a.concordant, a.practice_only, a.model_only) == (2, 29, 11)
    assert a.jaccard == pytest.approx(2 / 42, abs=1e-3)
    assert round(a.jaccard, 3) == 0.048, "the paper reports Jaccard 0.048"


def test_both_silent_is_not_a_division_by_zero():
    a = alignment.align({"x": set()}, set())
    assert a.jaccard == 0.0
    assert a.days_total == 0


def test_union_across_practices():
    a = alignment.align({"bmp01": {1, 2}, "bmp06": {2, 3}}, {2})
    assert a.bmp_days == 3
    assert (a.concordant, a.practice_only, a.model_only) == (1, 2, 0)


def test_align_over_days_counts_quiet_days_in_neither():
    """
    `align` measures the union of days either lens touched. `align_over_days`
    measures the observation window, so `neither` means genuinely quiet — which
    is what the paper's Table III reports.
    """
    all_days = set(range(100))
    bmp = {0, 1} | set(range(2, 31))
    model = {0, 1} | set(range(32, 43))
    a = alignment.align_over_days(all_days, {"ANY": bmp}, model)
    assert a.days_total == 100
    assert (a.concordant, a.practice_only, a.model_only) == (2, 29, 11)
    assert a.neither == 100 - 2 - 29 - 11 == 58


def test_four_way_split_partitions_the_window():
    all_days = set(range(99))
    bmp, model = {1, 2, 3, 4}, {3, 4, 5}
    a = alignment.align_over_days(all_days, {"ANY": bmp}, model)
    assert a.concordant + a.practice_only + a.model_only + a.neither == a.days_total


def test_alignment_is_symmetric_in_jaccard_but_not_in_reading():
    """J is symmetric; the practice-only and model-only counts swap."""
    a = alignment.align({"x": {1, 2, 3}}, {3})
    b = alignment.align({"x": {3}}, {1, 2, 3})
    assert a.jaccard == pytest.approx(b.jaccard)
    assert (a.practice_only, a.model_only) == (b.model_only, b.practice_only)


def test_summary_reports_the_percentages_the_paper_quotes():
    a = alignment.Alignment(days_total=99, bmp_days=31, model_days=13, concordant=2,
                            practice_only=29, model_only=11, neither=57, jaccard=0.048)
    s = a.summary()
    assert "94%" in s      # 29/31 of practice days invisible to the model
    assert "85%" in s      # 11/13 of model days uncovered by practice
    assert "0.048" in s


def test_firings_table_includes_the_any_practice_row():
    import pandas as pd
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import fixtures as F
    from upsbmp import practices

    df = practices.prepare(F.frame(F.day([3]) + F.quiet(1)))
    v = practices.evaluate(df)
    t = alignment.firings_table(df, v)
    assert t["practice"].str.startswith("ANY_").any()
    assert len(t) == len(practices.RULES) + 1
