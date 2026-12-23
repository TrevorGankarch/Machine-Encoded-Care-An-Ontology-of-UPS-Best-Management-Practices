"""
Read the UPS-BMP ontology and expose it as a specification the engine must obey.

The paper claims the ``:check`` annotations in ``ups_bmp.ttl`` *are* the
specification, and that the Python engine implements the practices "exactly as
declared". A claim like that is worth nothing unless something checks it, so
this module parses the ontology and `tests/test_ontology.py` asserts that every
declared practice has an implementation and every declared default matches the
engine's default. Change a threshold in the TTL without changing the code and
the suite fails, which is the whole point of declaring it in both places.

rdflib is used only here, and only if installed; the fallback parser is a
line-oriented reader for the specific shapes this ontology uses, so the test
suite has no hard dependency.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

ONT_PATH = Path(__file__).resolve().parents[2] / "ontology" / "ups_bmp.ttl"
NS = "https://kumulcloud.dev/ont/ups-bmp#"


@dataclass(frozen=True)
class Parameter:
    name: str
    default: float | int
    unit: str


@dataclass(frozen=True)
class Practice:
    name: str
    check: str
    grounding: str
    parameters: tuple[str, ...] = ()


@dataclass
class Ontology:
    practices: dict[str, Practice] = field(default_factory=dict)
    parameters: dict[str, Parameter] = field(default_factory=dict)

    def defaults(self) -> dict[str, int | float]:
        """Parameter defaults keyed by the short names the engine uses."""
        return {p.name: p.default for p in self.parameters.values()}

    def checks(self) -> dict[str, str]:
        return {p.name: p.check for p in self.practices.values()}


def _ttl_local(token: str) -> str:
    """`:BMP01_Foo` -> `BMP01_Foo`; strip angle brackets and full IRIs."""
    token = token.strip().rstrip(" .;").strip()
    token = token.strip("<>")
    if token.startswith(NS):
        return token[len(NS):]
    m = re.match(r"^<?[^>]*#(.+?)>?$", token)
    return m.group(1) if m else token


def _parse_with_rdflib(path: Path) -> Ontology:
    from rdflib import Graph, URIRef
    from rdflib.namespace import RDFS

    g = Graph()
    g.parse(path, format="turtle")
    ont = Ontology()

    def local(u) -> str:
        s = str(u)
        return s[len(NS):] if s.startswith(NS) else s

    from rdflib import RDF
    for s in g.subjects(RDF.type, URIRef(NS + "Practice")):
        name = local(s)
        ont.practices[name] = Practice(
            name=name,
            check=str(next(g.objects(s, URIRef(NS + "check")), "")),
            grounding=str(next(g.objects(s, URIRef(NS + "grounding")), "")),
            parameters=tuple(sorted(local(p) for p in g.objects(s, URIRef(NS + "hasParameter")))),
        )
    for s in g.subjects(RDF.type, URIRef(NS + "PracticeParameter")):
        name = local(s)
        default = next(g.objects(s, URIRef(NS + "defaultValue")), None)
        unit = str(next(g.objects(s, URIRef(NS + "unit")), ""))
        if default is None:
            continue
        val: float | int = float(default)
        if float(val).is_integer():
            val = int(val)
        ont.parameters[name] = Parameter(name, val, unit)
    return ont


# Fallback: the ontology is small and regular, so a targeted reader keeps the
# test suite runnable without rdflib installed.
_PRAC_RE = re.compile(r"^:(\w+)\s+a\s+:Practice\s*;", re.M)
_PARAM_RE = re.compile(r"^:(\w+)\s+a\s+:PracticeParameter\s*;(.*?)\.\s*$", re.M | re.S)


def _parse_text(path: Path) -> Ontology:
    text = path.read_text()
    ont = Ontology()

    for m in _PRAC_RE.finditer(text):
        name = m.group(1)
        # the practice's own block, up to the next blank-line-separated subject
        block = text[m.start():]
        nxt = re.search(r"\n\s*\n", block)
        block = block[: nxt.start()] if nxt else block
        check = re.search(r':check\s+"((?:[^"\\]|\\.)*)"', block)
        grounding = re.search(r':grounding\s+"((?:[^"\\]|\\.)*)"', block)
        params = re.findall(r":hasParameter\s+:([A-Za-z0-9_]+)", block)
        ont.practices[name] = Practice(
            name=name,
            check=check.group(1) if check else "",
            grounding=grounding.group(1) if grounding else "",
            parameters=tuple(sorted(params)),
        )

    for m in _PARAM_RE.finditer(text):
        name, block = m.group(1), m.group(2)
        dv = re.search(r":defaultValue\s+([0-9.]+)", block)
        un = re.search(r':unit\s+"([^"]*)"', block)
        if not dv:
            continue
        raw = dv.group(1)
        val = float(raw)
        ont.parameters[name] = Parameter(name, int(val) if val.is_integer() else val,
                                         un.group(1) if un else "")
    return ont


def load(path: Path | str = ONT_PATH) -> Ontology:
    """Parse the ontology, preferring rdflib and falling back to a text reader."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"ontology not found at {p}")
    try:
        return _parse_with_rdflib(p)
    except ImportError:
        return _parse_text(p)
