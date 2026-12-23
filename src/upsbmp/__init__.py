"""
UPS-BMP: machine-executable best-management practices for stationary UPS
installations, and a day-level comparison against explainable data-driven alerts.

    from upsbmp import practices, alignment, model, data

    df = data.load()                       # or data.synthetic_frame()
    v  = practices.evaluate(df)            # {practice: bool Series per hour}
    flag, diag = model.flag_hours(df)      # out-of-sample alert stream
    a = alignment.align_over_days(df["date"], {k: set(df.loc[v, "date"]) ...}, ...)

See README.md for the paper, the ontology, and why the dataset is private.
"""

from . import alignment, data, model, ontology, practices  # noqa: F401
from .alignment import Alignment, align, align_over_days, firings_table  # noqa: F401
from .practices import RULES, default_params, evaluate, prepare  # noqa: F401

__version__ = "1.0.0"
__all__ = [
    "alignment", "data", "model", "ontology", "practices",
    "Alignment", "align", "align_over_days", "firings_table",
    "RULES", "default_params", "evaluate", "prepare",
]
