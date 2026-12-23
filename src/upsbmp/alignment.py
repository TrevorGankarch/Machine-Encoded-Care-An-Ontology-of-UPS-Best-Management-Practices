"""
Day-level alignment of the two lenses, and the four-way split that is the
paper's actual result.

Everything here operates on sets of dates. Reducing hour-level violations to
days is deliberate: maintenance is scheduled in days, and comparing a per-hour
signal against a per-hour model threshold makes the disagreement a artefact of
granularity rather than a finding.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict

import pandas as pd


@dataclass(frozen=True)
class Alignment:
    """The four-way day split plus the Jaccard index reported in the paper."""
    days_total: int
    bmp_days: int
    model_days: int
    concordant: int
    practice_only: int
    model_only: int
    neither: int
    jaccard: float

    def to_dict(self) -> dict:
        return asdict(self)

    def summary(self) -> str:
        pct = lambda n, d: f"{100 * n / d:.0f}%" if d else "n/a"
        return "\n".join([
            f"days total:            {self.days_total}",
            f"BMP-fired days:        {self.bmp_days} ({pct(self.bmp_days, self.days_total)})",
            f"model-flagged days:    {self.model_days} ({pct(self.model_days, self.days_total)})",
            f"concordant:            {self.concordant}",
            f"practice-only:         {self.practice_only} "
            f"({pct(self.practice_only, self.bmp_days)} of BMP days invisible to the model)",
            f"model-only:            {self.model_only} "
            f"({pct(self.model_only, self.model_days)} of model days uncovered by any practice)",
            f"neither:               {self.neither}",
            f"Jaccard(BMP, model):   {self.jaccard:.3f}",
        ])


def days_from_hours(df: pd.DataFrame, mask) -> set:
    """The set of local-time days containing at least one flagged hour."""
    return set(df.loc[mask, "date"]) if hasattr(mask, "__len__") else set()


def align(bmp_day_sets: dict[str, set] | set, model_days: set) -> Alignment:
    """
    Combine practice-day sets and compare with the model's.

    `bmp_day_sets` may be the union already, or a {practice: days} mapping whose
    union is taken — the paper reports "any practice fired" as the BMP set.
    """
    bmp = set().union(*bmp_day_sets.values()) if isinstance(bmp_day_sets, dict) else set(bmp_day_sets)
    model_days = set(model_days)
    universe = bmp | model_days

    conc = bmp & model_days
    p_only = bmp - model_days
    m_only = model_days - bmp

    return Alignment(
        days_total=len(universe),
        bmp_days=len(bmp),
        model_days=len(model_days),
        concordant=len(conc),
        practice_only=len(p_only),
        model_only=len(m_only),
        neither=len(universe) - len(conc) - len(p_only) - len(m_only),
        jaccard=len(conc) / len(universe) if universe else 0.0,
    )


def align_over_days(all_days, bmp_day_sets: dict[str, set] | set,
                    model_days: set) -> Alignment:
    """
    As `align`, but `days_total` counts every observed day, so `neither` means
    "quiet under both lenses" rather than "outside the union".

    The paper's Table III reports against the 99-day window, so this is the
    variant the reproduction script uses.
    """
    a = align(bmp_day_sets, model_days)
    universe = set(all_days)
    bmp = set().union(*bmp_day_sets.values()) if isinstance(bmp_day_sets, dict) else set(bmp_day_sets)
    md = set(model_days)
    conc = len(bmp & md)
    return Alignment(
        days_total=len(universe),
        bmp_days=a.bmp_days,
        model_days=a.model_days,
        concordant=conc,
        practice_only=a.practice_only,
        model_only=a.model_only,
        neither=len(universe) - conc - a.practice_only - a.model_only,
        jaccard=a.jaccard,
    )


def firings_table(df: pd.DataFrame, violations: dict[str, pd.Series]) -> pd.DataFrame:
    """Per-practice hour and day counts — Table II of the paper."""
    rows = []
    for name, mask in sorted(violations.items()):
        days = set(df.loc[mask, "date"])
        rows.append({"practice": name, "hours": int(mask.sum()), "days": len(days)})
    any_day = set().union(*(set(df.loc[m, "date"]) for m in violations.values())) if violations else set()
    rows.append({"practice": "ANY_PRACTICE", "hours": int(sum(m.sum() for m in violations.values())),
                 "days": len(any_day)})
    return pd.DataFrame(rows)
