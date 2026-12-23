"""
The two metadata files must agree.

Zenodo reads `.zenodo.json` and **ignores** `CITATION.cff` when both are present;
GitHub reads `CITATION.cff` for its citation box and ignores `.zenodo.json`. Two
audiences, two files, one set of facts. That is a drift invitation, and the drift
would be invisible to both audiences.

These tests do not make the files redundant — they cannot be merged, because
neither format can express what the other needs. They make divergence loud.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

yaml = pytest.importorskip("yaml", reason="PyYAML is needed to parse CITATION.cff")

ZEN = json.loads((REPO / ".zenodo.json").read_text())
CFF = yaml.safe_load((REPO / "CITATION.cff").read_text())

PREPRINT_DOI = "10.5281/zenodo.25333960"


def _names(people):
    """
    CITATION.cff puts the name at the top level; .zenodo.json nests it under
    `person` (or `institution`). Same fact, two shapes, so the comparison has to
    normalise before it can be meaningful.
    """
    out = []
    for p in people:
        name = p.get("name") or (p.get("person") or {}).get("name") \
            or (p.get("institution") or {}).get("name")
        out.append(name)
    return sorted(n for n in out if n)


def _orcids(people):
    out = []
    for p in people:
        o = p.get("orcid") or (p.get("person") or {}).get("orcid")
        if o:
            out.append(str(o))
    return out


def test_authors_match_in_order():
    assert _names(CFF["authors"]) == _names(ZEN["creators"])


def test_orcid_present_on_the_author_who_has_one():
    """The ORCID is empty on the ORCID side too; if it lands anywhere it must match."""
    for src in (CFF["authors"], ZEN["creators"]):
        found = _orcids(src)
        assert all("0009-0005-1241-3464" in i for i in found), \
            f"unexpected ORCID in {[i for i in found]}"
        assert len(found) == 1, "exactly one author claims an ORCID today"


def test_licence_matches():
    assert CFF["license"] == ZEN["license"]


def test_version_matches():
    assert CFF["version"] == ZEN["version"]


def test_version_matches_the_package():
    from upsbmp import __version__

    # CITATION.cff carries the release tag form (v1.0.0), the package the bare form
    assert CFF["version"].lstrip("v") == __version__ == ZEN["version"].lstrip("v")


def test_both_point_at_the_preprint():
    assert CFF["preferred-citation"]["doi"] == PREPRINT_DOI
    rels = {r["identifier"]: r["relation"] for r in ZEN["related_identifiers"]}
    assert rels.get(PREPRINT_DOI) == "isSupplementTo", \
        "the software must declare itself a supplement to the paper"


def test_zenodo_json_declares_software_not_preprint():
    """This is code. The preprint already has its own record and its own type."""
    assert ZEN["upload_type"] == "software"


def test_no_observation_data_referenced_as_included():
    """
    The dataset is private under agreement. Neither metadata file may imply it
    ships with the release.
    """
    blob = json.dumps(ZEN) + json.dumps(CFF)
    for bad in ("bms_on_battery_hourly_ml_v2.csv", "included dataset", "data included"):
        assert bad.lower() not in blob.lower(), f"metadata mentions {bad!r}"
    assert "not included" in json.dumps(ZEN).lower()


def test_zenodo_json_is_valid_json_with_required_fields():
    for field in ("title", "upload_type", "creators", "license", "description"):
        assert ZEN.get(field), f".zenodo.json missing {field}"
    assert len(ZEN["creators"]) >= 1


def test_citation_cff_is_valid_yaml():
    assert CFF.get("cff-version") and CFF.get("title")


def test_readme_does_not_claim_the_repos_are_linked():
    """
    The integration is not enabled yet, and it makes a separate DOI either way.
    The README must not imply a connection that does not exist.
    """
    readme = (REPO / "README.md").read_text()
    assert not re.search(r"(Zenodo|zenodo)[^.]{0,60}\barchiv(?:ed|ing) this\b", readme)
