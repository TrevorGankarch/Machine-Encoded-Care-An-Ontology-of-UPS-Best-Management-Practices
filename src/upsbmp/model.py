"""
The explainable model that produces the alert stream the practices are compared
against.

Deliberately the *weakest* defensible model, not the strongest. The paper flags
this openly: a permutation audit shows this logistic regression relies almost
entirely on time-of-day features, and that is the point. If practice and model
diverge *despite* the model knowing when transfers usually happen, the
divergence is structural rather than an artefact of a weak learner. Boosted
trees score higher on PR-AUC and were rejected for exactly that reason.

Protocol, matching the paper:
  - balanced logistic regression
  - five expanding-window folds, never shuffled (these are time series)
  - within each test window, flag the top 1.5% by score — the operator-relevant
    budget at the observed 1.54% prevalence
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.model_selection import TimeSeriesSplit

TARGET = "target_on_battery_next_6h"

#: Identity and bookkeeping columns only. `hour_local` is deliberately NOT here:
#: the paper's model is accused of being a clock, and that accusation only makes
#: sense if the clock is one of its inputs. Excluding it would quietly make the
#: permutation audit vacuous.
NON_FEATURES = (TARGET, "timestamp_utc", "timestamp_local_plus10", "date", "on_ob")

#: operator-relevant alert budget, as a fraction of each test window
FLAG_BUDGET = 0.015


def feature_matrix(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Return (X, y, feature_names). Names are kept for the permutation audit."""
    if TARGET not in df.columns:
        raise KeyError(
            f"observation table has no {TARGET!r} column, so the model lens cannot "
            "be computed. The practice lens in `practices.py` still works without it.")
    names = [c for c in df.columns if c not in NON_FEATURES]
    return df[names].to_numpy(dtype=float), df[TARGET].to_numpy(), names


def flag_hours(df: pd.DataFrame, n_splits: int = 5,
               budget: float = FLAG_BUDGET, seed: int = 0) -> tuple[np.ndarray, dict]:
    """
    Out-of-sample risk flags at the operating budget.

    Returns (bool array of flagged hours, diagnostics). Every flag is produced
    by a model that never saw that hour: `TimeSeriesSplit` trains only on
    strictly earlier data.
    """
    X, y, names = feature_matrix(df)
    flag = np.zeros(len(df), dtype=bool)
    prauc: list[float] = []

    for train_ix, test_ix in TimeSeriesSplit(n_splits=n_splits).split(X):
        if y[train_ix].sum() == 0 or len(test_ix) == 0:
            continue
        mdl = LogisticRegression(max_iter=2000, class_weight="balanced",
                                 random_state=seed).fit(X[train_ix], y[train_ix])
        p = mdl.predict_proba(X[test_ix])[:, 1]
        if y[test_ix].sum() > 0:
            prauc.append(average_precision_score(y[test_ix], p))
        budget_n = max(int(round(budget * len(test_ix))), 1)
        thr = np.quantile(p, 1 - budget_n / len(test_ix))
        flag[test_ix] = p >= thr

    diag = {
        "flagged_hours": int(flag.sum()),
        "flagged_fraction": float(flag.mean()) if len(flag) else 0.0,
        "mean_pr_auc": float(np.mean(prauc)) if prauc else float("nan"),
        "n_folds_with_pr_auc": len(prauc),
        "prevalence": float(y.mean()) if len(y) else float("nan"),
        "features": names,
    }
    return flag, diag


def permutation_importance(df: pd.DataFrame, n_repeats: int = 10,
                           seed: int = 0, n_splits: int = 5) -> pd.DataFrame:
    """
    How much the model leans on each feature, as the fall in out-of-sample
    PR-AUC when that column is shuffled.

    The paper uses this to establish that the model is essentially a clock, and
    includes it because that is what makes the divergence result interesting
    rather than an artefact of a weak learner.

    PR-AUC rather than agreement-on-flagged-days: the day-level Jaccard between
    two sparse flag sets is too coarse to rank features, and under the near-
    separable fits this data produces it ranks noise above signal. Degrading a
    continuous score is both the standard measure and the one the paper quotes.

    Returns a frame sorted by descending importance. A drop of ~0 means the
    model does not use that column at all.
    """
    X, y, names = feature_matrix(df)
    rng = np.random.default_rng(seed)

    def mean_prauc(mat: np.ndarray) -> float:
        scores = []
        for train_ix, test_ix in TimeSeriesSplit(n_splits=n_splits).split(mat):
            if y[train_ix].sum() == 0 or y[test_ix].sum() == 0:
                continue
            mdl = LogisticRegression(max_iter=2000, class_weight="balanced",
                                     random_state=seed).fit(mat[train_ix], y[train_ix])
            scores.append(average_precision_score(
                y[test_ix], mdl.predict_proba(mat[test_ix])[:, 1]))
        return float(np.mean(scores)) if scores else float("nan")

    base = mean_prauc(X)
    rows = []
    for j, name in enumerate(names):
        drops = []
        for _ in range(n_repeats):
            Xp = X.copy()
            Xp[:, j] = rng.permutation(Xp[:, j])
            p = mean_prauc(Xp)
            if not np.isnan(p) and not np.isnan(base):
                drops.append(base - p)
        rows.append({"feature": name,
                     "mean_prauc_drop": float(np.mean(drops)) if drops else float("nan"),
                     "sd": float(np.std(drops)) if drops else float("nan")})

    return (pd.DataFrame(rows)
            .sort_values("mean_prauc_drop", ascending=False, na_position="last")
            .reset_index(drop=True))
