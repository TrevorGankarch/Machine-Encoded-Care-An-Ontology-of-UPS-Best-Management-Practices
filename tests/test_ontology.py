"""
The ontology is the specification. These tests make that sentence true.

The paper says the `:check` annotations "are the specification" and the engine
implements the practices "exactly as declared". If nothing verifies that, the
claim is decoration and the two artifacts drift apart silently — which is the
same failure this repository's own README accuses other people's data of.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from upsbmp import ontology, practices  # noqa: E402

ONT = ontology.load()


def test_ontology_parses_six_practices():
    assert len(ONT.practices) == 6, sorted(ONT.practices)


def test_every_practice_declares_a_check_and_a_grounding():
    for name, p in ONT.practices.items():
        assert p.check, f"{name} declares no :check"
        assert p.grounding, f"{name} declares no :grounding — an ungrounded " \
                            "practice is a threshold with no justification"


def test_engine_implements_exactly_the_declared_practices():
    """No rule in the code that the ontology does not declare, and vice versa."""
    declared = set(ONT.practices)
    implemented = set(practices.RULES)
    assert declared == implemented, (
        f"declared but not implemented: {sorted(declared - implemented)}; "
        f"implemented but not declared: {sorted(implemented - declared)}")


def test_engine_defaults_are_the_ontology_defaults():
    """
    The engine's defaults must equal the TTL's :defaultValue literals.

    This is the test that catches a threshold being nudged in one place only.
    """
    ont_defaults = ONT.defaults()
    eng = practices.default_params()
    expected = {practices.PARAM_KEYS[k]: v for k, v in ont_defaults.items()}
    assert eng == expected, f"engine {eng} != ontology {expected}"


def test_every_declared_parameter_has_an_engine_key():
    missing = [p for p in ONT.parameters if p not in practices.PARAM_KEYS]
    assert not missing, f"ontology declares parameters with no engine key: {missing}"


def test_known_defaults_match_the_paper():
    """Pinned against the paper's stated defaults, so a silent edit is caught."""
    d = ONT.defaults()
    assert d["maxTransfersPerDay"] == 4
    assert d["unattendedWindowStart"] == 0
    assert d["unattendedWindowEnd"] == 5
    assert d["maxConsecutiveOnBatteryHours"] == 4
    assert d["pqBurstPerHour"] == 5
    assert d["exerciseIntervalDays"] == 30


def test_bmp05_is_the_only_parameterless_practice():
    """BMP05 is 'any alarm transfer' — there is nothing to tune, by design."""
    no_param = {n for n, p in ONT.practices.items() if not p.parameters}
    assert no_param == {"BMP05_AlarmTransfer"}


def test_check_strings_reference_their_declared_parameters():
    """
    A :check that names a parameter the practice does not declare is a lie in
    the specification itself.
    """
    for name, p in ONT.practices.items():
        for param in ONT.parameters:
            if f":{param}" in p.check:
                assert param in p.parameters, (
                    f"{name}: check mentions :{param} but does not declare it "
                    f"via :hasParameter")


def test_alignment_vocabulary_declares_all_three_cases():
    """The four-way split needs three named agreement cases plus silence."""
    text = ontology.ONT_PATH.read_text()
    for term in ("concordantDay", "practiceOnlyDay", "modelOnlyDay"):
        assert term in text, f"alignment vocabulary is missing :{term}"
