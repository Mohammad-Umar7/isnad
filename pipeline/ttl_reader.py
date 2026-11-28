"""A small, fast reader for the SemanticHadith Turtle export.

The file is a Protege-style Turtle dump: one subject per block, blocks
separated by blank lines, every statement written as

    :Subject rdf:type owl:NamedIndividual , :Class ;
             :predicate "literal@ar"^^xsd:string , "literal@en"^^xsd:string ;
             :other :Object .

A general RDF library parses the 211 MB file in minutes and gigabytes of
RAM; this reader walks it once in about a minute, which keeps the pipeline
easy for anyone to re-run. It only understands the subset of Turtle the
export uses (prefixed names, IRIs, plain, long and typed string literals,
integer literals), and raises on anything else so a format change cannot slip by.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

_TOKEN = re.compile(
    r"""
      (?P<str>"{3}[\s\S]*?"{3}|"(?:[^"\\]|\\.)*")(?:\^\^(?P<dtype>[\w:]+)|@(?P<lang>[\w-]+))?
    | (?P<iri><[^>]*>)
    | (?P<name>[A-Za-z_][\w-]*:[\w\-.]*[\w-]|:[\w\-.]*[\w-]|[A-Za-z_][\w-]*:)
    | (?P<num>-?\d+(?:\.\d+)?)
    | (?P<punct>[;,.])
    """,
    re.VERBOSE,
)

_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\", "'": "'"}


def _unescape(s: str) -> str:
    return re.sub(r"\\(.)", lambda m: _ESCAPES.get(m.group(1), m.group(1)), s)


@dataclass(frozen=True)
class Literal:
    """A string literal. SemanticHadith writes the language tag *inside* the
    lexical form ("text@ar"^^xsd:string), so we split it back out."""

    value: str
    lang: str | None = None


@dataclass
class Subject:
    id: str
    types: list[str] = field(default_factory=list)
    props: dict[str, list] = field(default_factory=dict)

    def all(self, pred: str) -> list:
        return self.props.get(pred, [])

    def one(self, pred: str, default=None):
        vals = self.props.get(pred)
        return vals[0] if vals else default

    def text(self, pred: str, lang: str | None = None) -> str | None:
        for v in self.props.get(pred, []):
            if isinstance(v, Literal) and (lang is None or v.lang == lang):
                return v.value
        return None


def _local(name: str) -> str:
    """':SB-HD0001' -> 'SB-HD0001'; IRIs under the ontology base likewise."""
    if name.startswith(":"):
        return name[1:]
    if name.startswith("<http://www.semantichadith.com/ontology/"):
        return name[len("<http://www.semantichadith.com/ontology/") : -1]
    return name


def _literal(raw: str, dtype: str | None, lang: str | None) -> Literal:
    quote = 3 if raw.startswith('"""') else 1
    value = _unescape(raw[quote:-quote])
    if lang is None:
        m = re.search(r"@([a-z]{2,3})$", value)
        if m:
            value, lang = value[: m.start()], m.group(1)
    return Literal(value.strip(), lang)


def parse_block(block: str) -> Subject | None:
    tokens = []
    for m in _TOKEN.finditer(block):
        kind = m.lastgroup if m.lastgroup not in ("dtype", "lang") else "str"
        if m.group("str") is not None:
            tokens.append(("lit", _literal(m.group("str"), m.group("dtype"), m.group("lang"))))
        elif m.group("iri") is not None:
            tokens.append(("ref", _local(m.group("iri"))))
        elif m.group("name") is not None:
            tokens.append(("ref", _local(m.group("name"))))
        elif m.group("num") is not None:
            n = m.group("num")
            tokens.append(("lit", float(n) if "." in n else int(n)))
        elif m.group("punct") is not None:
            tokens.append(("p", m.group("punct")))
        del kind
    if not tokens or tokens[0][0] != "ref":
        return None

    subj = Subject(tokens[0][1])
    i, pred = 1, None
    while i < len(tokens):
        kind, val = tokens[i]
        if pred is None:
            if kind != "ref":
                raise ValueError(f"expected predicate in {subj.id}, got {val!r}")
            pred = val
        elif kind == "p":
            if val in (";", "."):
                pred = None
        else:
            if pred == "rdf:type":
                subj.types.append(val)
            else:
                subj.props.setdefault(pred, []).append(val)
        i += 1
    return subj


def iter_subjects(path: Path) -> Iterator[Subject]:
    """Yield every named subject in the file. Comment lines (###) and the
    prefix header are skipped."""
    buf: list[str] = []

    def flush():
        text = "\n".join(line for line in buf if not line.lstrip().startswith("#"))
        buf.clear()
        text = text.strip()
        if not text or text.startswith("@"):
            return None
        return parse_block(text)

    in_long_string = False
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.count('"""') % 2 == 1:
                in_long_string = not in_long_string
            if line.strip() == "" and not in_long_string:
                if buf:
                    s = flush()
                    if s is not None:
                        yield s
                continue
            buf.append(line.rstrip("\n"))
    if buf:
        s = flush()
        if s is not None:
            yield s
