# Machine-Encoded Care

**An OWL 2 ontology of UPS best-management practices, the rule engine that
implements it, and a day-level comparison against explainable data-driven
alerts.**

Reference implementation for the preprint
[*Machine-Encoded Care: An Ontology of UPS Best Management Practices and Its
Alignment with Explainable Data-Driven Alerts*](https://zenodo.org/records/25333960)
— Gankarch T., Liu F.T., Zenodo, 2026. DOI [10.5281/zenodo.25333960](https://doi.org/10.5281/zenodo.25333960).

---

## The argument, in one paragraph

UPS care knowledge lives in prose standards — IEC 62040-3, IEEE 1188 — and
vendor manuals. Condition monitoring lives in model scores. Both watch the same
battery, and nobody has checked whether they are watching the same *risk*. This
work encodes six practices as machine-executable rules with declared
parameters, runs them and a chronologically-validated risk model over the same
99 days of facility event data, and compares them day by day.

They disagree almost completely: **Jaccard 0.048**. 94% of practice findings are
invisible to the model; 85% of model flags are uncovered by any practice. The
divergence is not noise. BMP06 — *the facility has not exercised the battery in
30+ days* — fires on **absence**, and a model whose target is the *presence* of
future on-battery activity cannot represent it no matter how well it is trained.
That gap is structural, and it is the one the paper is really about.

## Try it without the data

The observation table is private ([why](docs/DATA_ACCESS.md)). Everything else
runs:

```bash
pip install -r requirements.txt
pytest                                    # 72 tests, no data needed
python scripts/run_alignment.py --synthetic   # schema-correct demo
python scripts/run_alignment.py --stress      # all six practices provoked
python -m upsbmp.ontology                     # dump the declared spec
```

`--synthetic` reproduces the *qualitative* shape of the published result and
nothing more. BMP06 dominates (40 of 48 practice days), the Jaccard is low
(0.093 against 0.048 published), and practice-only findings swamp the rest
(~90% against the published 94%). The model's PR-AUC does **not** come close —
0.039 against 0.121 — because a random generator has no facility, no grid and no
weather, and there is no reason to expect it to. Every run prints a banner saying
so. Do not quote these numbers as a reproduction.

## With the data

```bash
export UPS_BMP_DATA=/path/to/bms_on_battery_hourly_ml_v2.csv
python scripts/run_alignment.py --data "$UPS_BMP_DATA" --check-paper
```

`--check-paper` exits non-zero if the run disagrees with
`results/alignment_expected.json`, which holds the published Table II and
Table III.

## Layout

```
ontology/ups_bmp.ttl        the specification. Six practices, six parameters,
                            :check strings and :grounding for each
src/upsbmp/
  ontology.py               parses the TTL; makes the spec machine-readable
  practices.py              the six rules, one function per declared practice
  model.py                  balanced LogReg, 5 expanding folds, top-1.5% flags
  alignment.py              the four-way day split and Jaccard
  data.py                   loading, schema, and the private-data situation
scripts/run_alignment.py    reproduces Table II and Table III
tests/                      72 tests on hand-built fixtures with known answers
results/alignment_expected.json   the published numbers, as a fixture
docs/DATA_ACCESS.md         what is and is not reproducible, and why
```

## Why the tests are worth anything

The paper says the `:check` annotations *are* the specification and the engine
implements them "exactly as declared". `tests/test_ontology.py` makes that
checkable rather than rhetorical:

- every practice declared in the TTL has an implementation, and every
  implementation is declared — no silent additions on either side
- the engine's default thresholds **equal** the TTL's `:defaultValue` literals,
  so nudging a number in one place and not the other fails the suite
- a `:check` that names a parameter the practice does not declare is a lie in
  the specification itself, and is caught

The rules are then tested against fixtures small enough to verify by eye,
written from the `:check` strings rather than from the code, so an implementation
that drifts from its declaration fails instead of being blessed by a test copied
from it.

Three deliberate mutations were checked against the suite — BMP06 `>=`→`>`,
BMP02 reading UTC instead of local time, and dropping BMP03's `& on_ob` guard.
All three were caught.

## What is honest to know before trusting the result

- **One facility, 99 days, one tropical weak-grid climate.** The ontology is
  facility-agnostic; the empirical divergence is not.
- **The model is deliberately weak.** Balanced logistic regression scores *below*
  XGBoost (0.049) and EBM (0.041) on PR-AUC. It was chosen anyway: a permutation
  audit shows it relies almost entirely on time-of-day features, so if practice
  and model diverge *despite* the model knowing when transfers usually happen,
  the divergence is structural. A stronger model would have weakened the argument
  it was supporting.
- **BMP01 and BMP03 fire zero times.** Those are real zeros about the facility,
  not engine gaps — `--stress` shows both rules firing on provoked data.
- **The dataset cannot be redistributed.** See [docs/DATA_ACCESS.md](docs/DATA_ACCESS.md).
  This is the main limitation of the artifact and it is not fixable here.

## Parameters

All six thresholds are declared defaults, tunable per site:

| parameter | default | practice |
|---|---|---|
| `maxTransfersPerDay` | 4 | BMP01 |
| `unattendedWindowStart` / `End` | 0 / 5 | BMP02 |
| `maxConsecutiveOnBatteryHours` | 4 | BMP03 |
| `pqBurstPerHour` | 5 | BMP04 |
| — (no parameter, by design) | — | BMP05 |
| `exerciseIntervalDays` | 30 | BMP06 |

BMP06 is the most sensitive and the most consequential: halve the interval and
its 23 days roughly double. It is also the practice whose violation is an
absence, which is why it is the one no dashboard shows.

## Citation

```bibtex
@misc{gankarch2026machineencodedcare,
  author = {Gankarch, Trevor and Liu, Fei Tony},
  title  = {Machine-Encoded Care: An Ontology of UPS Best Management Practices
            and Its Alignment with Explainable Data-Driven Alerts},
  year   = {2026},
  doi    = {10.5281/zenodo.25333960},
  url    = {https://zenodo.org/records/25333960}
}
```

## Licence

Split, deliberately:

- **Code** — GPL-3.0, see [LICENSE](LICENSE).
- **Ontology (`ups_bmp.ttl`) and the preprint** — CC-BY-4.0, as deposited on
  [Zenodo](https://zenodo.org/records/25333960). The vocabulary is meant to be
  reused; that is the point of it.

## Related

- [Zenodo record](https://zenodo.org/records/25333960) — the preprint, the TTL,
  and the alignment engine as published
- [docs/ZENODO_RELEASE.md](docs/ZENODO_RELEASE.md) — archiving this repo on
  Zenodo via GitHub: what it links, what it does not, and why the linking step
  has to be done in a browser
- `trevoragankarch/bms-on-battery-hourly-ml-v2` — the companion dataset (private)
