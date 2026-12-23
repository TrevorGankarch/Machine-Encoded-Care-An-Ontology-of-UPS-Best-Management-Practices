# Data access

Short version: **the observation table is private, it stays private, and you
cannot reproduce Table II and Table III without being party to the agreement that
produced it.** That is a real limitation of this artifact. It is documented here
rather than papered over with a `fetch_data.py` that 404s confusingly.

## What the data is

An hourly feature table derived from network-management-card event logs at one
anonymised mission-critical institutional facility operating in a tropical
weak-grid environment.

| | |
|---|---|
| Window | 99 days, 31 August – 7 December |
| Rows | 2,343 hourly buckets |
| Target | `target_on_battery_next_6h`, prevalence 1.54% |
| Location | Kaggle `trevoragankarch/bms-on-battery-hourly-ml-v2`, `isPrivate: true` |

Only hourly aggregate counts ever left the facility: on-battery rows by
severity, non-on-battery event rows, and derived calendar features. There are no
site, device, serial or network identifier columns.

## Why it is not in this repository

The dataset's own README states:

> **Private research artifact.** Derived from instrument telemetry under data
> agreement; keep private — do not publish or redistribute.

The Zenodo record says *"Facility data remain private"*, and that is accurate —
the deposited record contains the paper, the ontology and the alignment engine,
and no data.

Publishing it here would breach the agreement. So the repository ships the
engine and the specification, and is explicit that the empirical half of the
paper is verifiable only by someone with authorised access.

## What you can verify without it

| | |
|---|---|
| The ontology parses; all six practices and six parameters are declared | `python -m upsbmp.ontology` |
| Every declared practice has an implementation, and defaults match the TTL | `pytest tests/test_ontology.py` |
| Each rule's logic against fixtures with known answers | `pytest tests/test_practices.py` |
| The alignment arithmetic, including the published Jaccard | `pytest tests/test_alignment.py` |
| The model protocol is leak-free and respects the alert budget | `pytest tests/test_model.py` |
| All six rules fire when provoked | `python scripts/run_alignment.py --stress` |

That is most of what the paper claims *methodologically*. What it does not cover
is the empirical result itself, which requires the facility's data.

## What you cannot verify without it

- Table II (rule firings over 99 days)
- Table III (the day-level four-way split)
- The permutation audit's finding that time-of-day features dominate

## If you have access

```bash
export UPS_BMP_DATA=/path/to/bms_on_battery_hourly_ml_v2.csv
python scripts/run_alignment.py --data "$UPS_BMP_DATA" --check-paper
```

`--check-paper` compares against `results/alignment_expected.json` — the
published numbers — and exits non-zero on any mismatch.

## Schema

Any frame with these columns will drive the practice engine:

| column | meaning |
|---|---|
| `timestamp_utc` | UTC timestamp of the hourly bucket |
| `timestamp_local_plus10` | local facility timestamp (UTC+10) |
| `on_battery_alarm_rows` | hourly count of alarm-severity on-battery events |
| `on_battery_normal_rows` | hourly count of normal-severity on-battery events |
| `non_ob_event_rows` | hourly count of non-on-battery (mains-side) events |

`target_on_battery_next_6h` is additionally required for the model lens. The
practice lens works without it, and says so if it is missing.

## A note on re-identification

The timestamps are absolute. Combined with the affiliation on the paper they are
a re-identification vector for the facility even though no identifier column
exists. If this dataset is ever published, shift the timestamps to relative
offsets from day zero first.
