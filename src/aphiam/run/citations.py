"""Citations: what APHIAM, its methods and each data package ask to be cited.

A citation is a mapping or, for a reference that can't be split up, one complete reference as
a string. A mapping needs ``title`` and may give:

- ``authors``: a list of names as they should print (``"Tessum, C. W."``). End it with
  ``"et al."`` to shorten it.
- ``year``.
- ``source``: the journal with volume and pages, the report series, or the publisher.
- ``doi`` (without ``https://doi.org/``) and ``url``.
- ``type``: ``article``, ``report``, ``software``, ``dataset`` or ``misc`` (the default).

``text`` formats one for ``methods.md``, and ``bibtex`` writes the run's ``references.bib``.
"""

from __future__ import annotations

import re
from typing import Any

Citation = dict[str, Any] | str

FIELDS = {"title", "authors", "year", "source", "doi", "url", "type"}
# APHIAM's types, and the BibTeX entry and the field that holds ``source`` for each.
TYPES = {
    "article": ("article", "journal"),
    "report": ("techreport", "institution"),
    "software": ("misc", "howpublished"),
    "dataset": ("misc", "howpublished"),
    "misc": ("misc", "howpublished"),
}
ET_AL = "et al."


class CitationError(ValueError):
    pass


def check(citation: Any) -> Citation:
    """The citation as given, or an error saying what it lacks."""
    if isinstance(citation, str) and citation.strip():
        return citation.strip()
    if not isinstance(citation, dict) or not str(citation.get("title") or "").strip():
        raise CitationError(
            f"a citation needs a title, or must be one complete reference: {citation!r}"
        )
    unknown = sorted(set(citation) - FIELDS)
    if unknown:
        raise CitationError(f"unknown citation fields {unknown}; use {sorted(FIELDS)}")
    if citation.get("type", "misc") not in TYPES:
        raise CitationError(f"citation type must be one of {sorted(TYPES)}")
    authors = citation.get("authors", [])
    if not isinstance(authors, list) or not all(isinstance(name, str) for name in authors):
        raise CitationError(f"citation authors must be a list of names: {authors!r}")
    return dict(citation)


def _authors(names: list[str]) -> str:
    if not names:
        return ""
    if names[-1] == ET_AL:
        return ", ".join(names[:-1]) + " " + ET_AL
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " & " + names[-1]


def _sentence(part: str) -> str:
    part = part.strip()
    return part if part.endswith(".") else part + "."


def link(citation: Citation) -> str | None:
    if isinstance(citation, str):
        return None
    if citation.get("doi"):
        return f"https://doi.org/{citation['doi']}"
    return citation.get("url") or None


def text(citation: Citation) -> str:
    """One reference, as it prints in ``methods.md``."""
    if isinstance(citation, str):
        return citation
    head = _authors(list(citation.get("authors") or []))
    if citation.get("year"):
        head = f"{head} ({citation['year']})".strip()
    parts = [_sentence(head)] if head else []
    parts.append(_sentence(str(citation["title"])))
    if citation.get("source"):
        parts.append(_sentence(str(citation["source"])))
    if link(citation):
        parts.append(str(link(citation)))
    return " ".join(parts)


def same(a: Citation, b: Citation) -> bool:
    """Whether two citations are the same work: the same DOI, or the same text."""
    doi_a = None if isinstance(a, str) else a.get("doi")
    doi_b = None if isinstance(b, str) else b.get("doi")
    if doi_a and doi_b:
        return doi_a == doi_b
    return text(a) == text(b)


def _escape(value: str) -> str:
    return re.sub(r"([&%$#_])", r"\\\1", value)


def _key(citation: Citation, taken: set[str]) -> str:
    if isinstance(citation, str):
        base = "ref"
    else:
        authors = citation.get("authors") or ["anon"]
        surname = re.sub(r"[^a-z]", "", authors[0].split(",")[0].lower()) or "anon"
        word = re.sub(r"[^a-z0-9]", "", str(citation["title"]).split()[0].lower())
        base = f"{surname}{citation.get('year', '')}{word}"
    key, n = base, 1
    while key in taken:
        n += 1
        key = f"{base}{n}"
    taken.add(key)
    return key


def bibtex(citations: list[Citation]) -> str:
    """A BibTeX file of the citations, one entry each."""
    taken: set[str] = set()
    entries = []
    for citation in citations:
        key = _key(citation, taken)
        if isinstance(citation, str):
            entries.append(f"@misc{{{key},\n  note = {{{_escape(citation)}}}\n}}")
            continue
        entry, source_field = TYPES[citation.get("type", "misc")]
        names = [("others" if name == ET_AL else name) for name in citation.get("authors") or []]
        fields = []
        if names:
            fields.append(("author", _escape(" and ".join(names))))
        fields.append(("title", "{" + _escape(str(citation["title"])) + "}"))
        if citation.get("year"):
            fields.append(("year", str(citation["year"])))
        if citation.get("source"):
            fields.append((source_field, _escape(str(citation["source"]))))
        if citation.get("doi"):
            fields.append(("doi", str(citation["doi"])))
        if citation.get("url"):
            fields.append(("url", str(citation["url"])))
        body = ",\n".join(f"  {name} = {{{value}}}" for name, value in fields)
        entries.append(f"@{entry}{{{key},\n{body}\n}}")
    return "\n\n".join(entries) + "\n"
