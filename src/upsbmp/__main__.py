"""
Package entry point: `python -m upsbmp`.

Prints the declared specification — the six practices, their `:check` strings,
their grounding, and the parameter defaults. This is the fastest way to see what
the ontology claims, and the thing `tests/test_ontology.py` holds the code to.
"""

from __future__ import annotations

import sys

from .ontology import load


def main(argv: list[str] | None = None) -> int:
    ont = load()
    print(f"UPS-BMP: {len(ont.practices)} practices, {len(ont.parameters)} parameters\n")
    for name, pr in sorted(ont.practices.items()):
        print(f"  {name}")
        print(f"      check  : {pr.check}")
        print(f"      params : {', '.join(pr.parameters) or '(none — nothing to tune)'}")
        print(f"      why    : {pr.grounding}")
        print()
    print("defaults (from :defaultValue in ups_bmp.ttl):")
    for k, v in ont.defaults().items():
        print(f"  {k:34s} {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
