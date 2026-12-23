#!/usr/bin/env python3
"""
Reproduce Table II (practice firings) and Table III (day-level alignment)
from the paper.

    python scripts/run_alignment.py --synthetic        # schema-correct demo, no data needed
    python scripts/run_alignment.py --data path/to.csv # the real reproduction
    python scripts/run_alignment.py --data ... --check-paper
    python scripts/run_alignment.py --synthetic --json results/alignment.json

`--check-paper` compares against results/alignment_expected.json and exits
non-zero on any mismatch. It only means anything against the real table: the
synthetic frame has the right schema and none of the facility's behaviour, so
its numbers are expected to differ wildly.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

import pandas as pd  # noqa: E402

from upsbmp import alignment, data, model, practices  # noqa: E402

EXPECTED = REPO / "results" / "alignment_expected.json"


def run(df: pd.DataFrame) -> tuple[pd.DataFrame, alignment.Alignment, dict]:
    df = practices.prepare(df)
    violations = practices.evaluate(df)
    firings = alignment.firings_table(df, violations)

    bmp_days = {name: set(df.loc[mask, "date"]) for name, mask in violations.items()}
    flag, diag = model.flag_hours(df)
    model_days = set(df.loc[flag, "date"])

    a = alignment.align_over_days(df["date"], bmp_days, model_days)
    return firings, a, diag


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--data", help=f"path to the hourly observation table")
    src.add_argument("--synthetic", action="store_true",
                     help="use a schema-correct synthetic frame (no facility behaviour)")
    src.add_argument("--stress", action="store_true",
                     help="frame built so all six practices fire; demonstrates wiring, "
                          "reproduces nothing")
    ap.add_argument("--json", help="write results here")
    ap.add_argument("--check-paper", action="store_true",
                    help="compare against results/alignment_expected.json")
    args = ap.parse_args()

    if args.stress:
        df = data.stress_frame()
        print("!! STRESS FRAME — every practice provoked on purpose. "
              "Reproduces nothing.\n")
    elif args.synthetic:
        df = data.synthetic_frame()
        print("!! SYNTHETIC FRAME — demonstrates the engine, reproduces nothing\n")
    else:
        try:
            df = data.load(args.data)
        except data.DataNotAvailable as e:
            print(e, file=sys.stderr)
            return 2

    firings, a, diag = run(df)

    print("=== PRACTICE FIRINGS (Table II) ===")
    print(firings.to_string(index=False))
    print("\n=== DAY-LEVEL ALIGNMENT (Table III) ===")
    print(a.summary())
    print(f"\nmodel: mean PR-AUC {diag['mean_pr_auc']:.3f} over "
          f"{diag['n_folds_with_pr_auc']} folds | prevalence {diag['prevalence']:.3f} | "
          f"{diag['flagged_hours']} flagged hours")

    payload = {"firings": firings.to_dict(orient="records"), **a.to_dict(),
               "model": {k: diag[k] for k in
                         ("flagged_hours", "mean_pr_auc", "prevalence", "n_folds_with_pr_auc")}}

    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, indent=2))
        print(f"\nwrote {out}")

    if args.check_paper:
        if args.synthetic or args.stress:
            print("\n--check-paper is meaningless without the real table.", file=sys.stderr)
            return 2
        exp = json.loads(EXPECTED.read_text())
        bad = [k for k in ("concordant", "practice_only", "model_only", "bmp_days", "model_days")
               if abs(payload[k] - exp[k]) > 0]
        if abs(payload["jaccard"] - exp["jaccard"]) > 1e-3:
            bad.append("jaccard")
        if bad:
            print(f"\nMISMATCH vs published: {', '.join(bad)}", file=sys.stderr)
            for k in bad:
                print(f"  {k}: got {payload[k]}, published {exp[k]}", file=sys.stderr)
            return 1
        print("\nmatches the published result")

    return 0


if __name__ == "__main__":
    sys.exit(main())
