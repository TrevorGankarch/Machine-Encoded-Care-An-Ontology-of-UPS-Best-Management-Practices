"""
The model protocol: no leakage, and the alert budget is what the paper says.

The protocol is the part a reviewer should be able to trust without reading the
paper, so it is tested directly — especially that no flag is ever produced by a
model that saw the hour it is flagging.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from upsbmp import data, model, practices  # noqa: E402


@pytest.fixture(scope="module")
def frame():
    return practices.prepare(data.synthetic_frame(days=99, seed=7))


def test_flags_are_out_of_sample(frame):
    """
    The load-bearing test. Re-fitting fold k using only its own training data
    must reproduce exactly the flags that fold produced — if any flag came from
    a model that had already seen that hour, this would not hold.
    """
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import TimeSeriesSplit

    flag, _ = model.flag_hours(frame)
    X, y, _ = model.feature_matrix(frame)

    for train_ix, test_ix in TimeSeriesSplit(n_splits=5).split(X):
        mdl = LogisticRegression(max_iter=2000, class_weight="balanced",
                                 random_state=0).fit(X[train_ix], y[train_ix])
        p = mdl.predict_proba(X[test_ix])[:, 1]
        budget = max(int(round(model.FLAG_BUDGET * len(test_ix))), 1)
        thr = np.quantile(p, 1 - budget / len(test_ix))
        assert (flag[test_ix] == (p >= thr)).all(), "fold flags not reproducible"


def test_training_windows_never_follow_their_test_window(frame):
    """A time-series split that trains on the future is the classic silent bug."""
    from sklearn.model_selection import TimeSeriesSplit
    X, y, _ = model.feature_matrix(frame)
    for train_ix, test_ix in TimeSeriesSplit(n_splits=5).split(X):
        assert train_ix.max() < test_ix.min()


def test_flag_budget_is_respected_per_window(frame):
    """~1.5% of each test window, never 1.5% of the whole frame."""
    from sklearn.model_selection import TimeSeriesSplit
    flag, diag = model.flag_hours(frame)
    X, y, _ = model.feature_matrix(frame)
    for _, test_ix in TimeSeriesSplit(n_splits=5).split(X):
        if test_ix[0] < 24:
            continue
        n_flag = flag[test_ix].sum()
        assert n_flag <= max(int(round(model.FLAG_BUDGET * len(test_ix))) + 2, 3)


def test_first_fold_has_no_flags_before_its_test_window(frame):
    """Hours before the first test window cannot be flagged — nothing trained yet."""
    from sklearn.model_selection import TimeSeriesSplit
    flag, _ = model.flag_hours(frame)
    X, y, _ = model.feature_matrix(frame)
    first_test_start = next(te for _, te in TimeSeriesSplit(n_splits=5).split(X))[0]
    assert not flag[:first_test_start].any()


def test_diagnostics_report_prevalence_and_prauc(frame):
    _, d = model.flag_hours(frame)
    for k in ("flagged_hours", "mean_pr_auc", "prevalence", "features"):
        assert k in d
    assert 0.0 <= d["prevalence"] <= 1.0
    assert d["features"], "no features selected"


def test_target_and_bookkeeping_columns_are_not_features(frame):
    """
    Leaking the target through a near-duplicate column would make the model
    look good and the divergence result meaningless.
    """
    _, d = model.flag_hours(frame)
    for bad in ("target_on_battery_next_6h", "timestamp_utc", "on_ob", "date"):
        assert bad not in d["features"]


def test_missing_target_raises_a_useful_error():
    """The practice lens works without a target; the message should say so."""
    df = practices.prepare(data.synthetic_frame(days=10)).drop(
        columns=["target_on_battery_next_6h"])
    with pytest.raises(KeyError, match="practice lens"):
        model.flag_hours(df)


def test_permutation_audit_detects_a_known_driver():
    """
    The audit must actually detect dependence, not just return a table.

    Asserting *which* feature dominates on real data is a claim about the
    facility and cannot be tested here, so this tests the machinery: a frame
    where one planted column is strongly predictive and another is pure noise.
    The audit must rank the driver above the noise.

    The driver is deliberately not perfectly predictive. Under perfect
    separation the logistic fit is degenerate — coefficients blow up and the
    decision surface depends arbitrarily on every column — which is a property
    of the optimiser, not something this test should be encoding.
    """
    import numpy as np
    rng = np.random.default_rng(11)
    n = 24 * 200
    ts = pd.date_range("2026-01-01", periods=n, freq="h", tz="UTC")

    driver = rng.integers(0, 2, n)
    target = np.where(rng.random(n) < 0.85, driver, rng.integers(0, 2, n))
    df = pd.DataFrame({
        "timestamp_utc": ts,
        "timestamp_local_plus10": ts + pd.Timedelta(hours=10),
        "on_battery_alarm_rows": np.zeros(n, int),
        "on_battery_normal_rows": np.zeros(n, int),
        "non_ob_event_rows": np.zeros(n, int),
        "planted_driver": driver,
        "pure_noise": rng.integers(0, 2, n),
        "target_on_battery_next_6h": target,
    })

    imp = model.permutation_importance(practices.prepare(df), n_repeats=4)
    rank = imp.set_index("feature")
    assert rank.loc["planted_driver", "mean_prauc_drop"] > \
        rank.loc["pure_noise", "mean_prauc_drop"], (
        "audit failed to rank a strong driver above noise\n" + imp.head().to_string())


def test_permutation_audit_output_is_well_formed():
    df = practices.prepare(data.synthetic_frame(days=60, seed=5))
    imp = model.permutation_importance(df, n_repeats=2)
    _, d = model.flag_hours(df)
    assert "feature" in imp.columns and "mean_prauc_drop" in imp.columns
    assert set(imp["feature"]) == set(d["features"])
    assert imp["mean_prauc_drop"].is_monotonic_decreasing

def test_readme_demo_numbers_match_a_live_run():
    """
    The README quotes Jaccard and PR-AUC for `--synthetic`. It quoted 0.056 and
    0.118 until a generator fix moved them to 0.093 and 0.039, and nothing
    noticed because nothing compared them.

    A documentation number that no test reads is a guess that hasn't expired yet.
    """
    import re
    from pathlib import Path

    from upsbmp import alignment as al, practices as pr

    df = pr.prepare(data.synthetic_frame())
    v = pr.evaluate(df)
    bmp = {k: set(df.loc[m, "date"]) for k, m in v.items()}
    flag, diag = model.flag_hours(df)
    a = al.align_over_days(df["date"], bmp, set(df.loc[flag, "date"]))

    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text()
    # Scope to the paragraph that describes the demo. The README also quotes the
    # *published* Jaccard and PR-AUC elsewhere, and comparing the live demo
    # against those would be exactly the confusion this test exists to prevent.
    para = re.search(r"`--synthetic` reproduces.*?(?=\n\n|\Z)", readme, re.S)
    assert para, "README no longer has a `--synthetic` reproduces paragraph"
    block = para.group(0)

    for label, live in (("Jaccard", a.jaccard), ("PR-AUC", diag["mean_pr_auc"])):
        m = re.search(rf"{label}[^0-9]*([01]\.\d{{3}})", block)
        if not m:
            continue
        assert abs(float(m.group(1)) - live) < 5e-4, (
            f"README quotes {label} {m.group(1)}, live run gives {live:.3f}. "
            "Either fix the README or the code, not neither.")
