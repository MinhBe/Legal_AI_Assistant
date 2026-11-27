"""Offline staging and snapshot oracle. No DB, index writer, network or authority binding."""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from typing import Callable

from app.ingestion import parser


PARSER_REVISION = "r01-legacy-parser-adapter-v1"


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _id(*parts: object) -> str:
    return sha256(json.dumps(parts, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


@dataclass(frozen=True)
class Source:
    # doc_id must be the existing canonical registry key, not a filename/hash.
    doc_id: str
    source_ref: str  # immutable capture locator assigned by the fixture steward
    expected_sha256: str
    media: str
    valid_from: date | None
    valid_to: date | None
    end_open: bool = False  # unknown end is not open-ended
    synthetic: bool = False


@dataclass(frozen=True)
class Provision:
    key: str  # legacy LegalNode.node_id convention
    version_id: str
    parent: str | None
    level: str
    heading: str
    text: str
    text_hash: str


@dataclass(frozen=True)
class Candidate:
    receipt_id: str
    revision_id: str
    source: Source
    raw_hash: str
    extracted_hash: str | None
    extractor: str
    provisions: tuple[Provision, ...]
    errors: tuple[str, ...]


@dataclass(frozen=True, order=True)
class Amendment:
    newer: str  # approved provision version ID, never a mutable node ID
    older: str
    evidence_receipt: str  # capture containing the amendment; document-level locator


@dataclass(frozen=True)
class Snapshot:
    snapshot_id: str
    receipts: tuple[str, ...]
    amendments: tuple[Amendment, ...]


def _flatten(articles: list[dict], revision: str) -> tuple[Provision, ...]:
    def make(key: str, parent: str | None, level: str, heading: str, text: str) -> Provision:
        return Provision(key, _id(revision, key), parent, level, heading, text,
                         sha256(text.encode("utf-8")))

    rows = []
    for a in articles:
        aid, heading = a["article_id"], a["heading"]
        rows.append(make(aid, None, "article", heading, a["text"] or heading))
        for c in a["clauses"]:
            cid = c["clause_id"]
            rows.append(make(cid, aid, "clause", heading, c["text"]))
            for p in c["points"]:
                rows.append(make(p["point_id"], cid, "point", heading, p["text"]))
    return tuple(rows)


# Full-line grammar on legacy-normalized input, not on the compatibility probe.
# The parser has no safe Phần boundary and no literal Khoản/Điểm introducers;
# their allowlist is empty. Its numbered Khoản and lettered Điểm are below.
_CHAPTER = re.compile(r"Chương\s+(?=[IVXLCDM])M{0,3}(?:CM|CD|D?C{0,3})"
                      r"(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})")
_SECTION = re.compile(r"Mục\s+\d+\s*[.．]\s+\S.*")
_ARTICLE = re.compile(r"Điều\s+(\d+)\s*[.．]\s+\S.*")
_CLAUSE = re.compile(r"(\d{1,2})\s*[.．]\s+\S.*")
_POINT = re.compile(rf"[{parser.VN_LETTERS}]\)\s*\S.*")
_HEADINGS = (("chapter", _CHAPTER), ("section", _SECTION), ("article", _ARTICLE),
             ("clause", _CLAUSE), ("point", _POINT))
_KEYWORD_LEVEL = {"phan": "part", "chuong": "chapter", "muc": "section",
                  "dieu": "article", "khoan": "clause", "diem": "point"}
_ROMAN_PREFIX = re.compile(r"[ivxlcdm]+", re.I | re.ASCII)
_LINE_TAG = re.compile(r"\x00([0-9]+)\x00")  # NUL cannot occur in verified input
_LEGACY_SPACES = "\u00a0\u202f"  # mapped by _normalize or accepted by legacy's heading \s


def _check_probe(raw_line: str) -> None:
    # Inspect physical lines before _normalize can trim or drop them. This is
    # a validation view only: legacy still receives the original extracted text.
    nfc_line = unicodedata.normalize("NFC", raw_line)
    probe = unicodedata.normalize("NFKC", nfc_line)
    has_base = False
    for char in probe:
        category = unicodedata.category(char)
        if char != "\t" and (category in {"Cf", "Cc", "Zl", "Zp"} or not char.isprintable()):
            raise ValueError("non-printable input")
        if category == "Mn" and not has_base:
            raise ValueError("unattached combining mark")
        if not category.startswith("M"):
            has_base = category[0] in "LN"

    # Compatibility folding can hide unsupported whitespace/glyphs. Preserve
    # only the variants that the legacy grammar already supports (spaces,
    # decimal labels, fullwidth dot); never parse the folded version itself.
    if probe != nfc_line:
        for char in nfc_line:
            if char in _LEGACY_SPACES or char == "．" or char.isdecimal():
                continue
            if unicodedata.normalize("NFKC", char) != char:
                raise ValueError("unsupported compatibility character")


def _expected_level(raw_line: str) -> str | None:
    # The skeleton detects missing headings, never repairs or parses them.
    folded = unicodedata.normalize("NFD", unicodedata.normalize("NFKC", raw_line))
    folded = "".join(c for c in folded if not unicodedata.category(c).startswith("M"))
    skeleton = re.sub(r"[^a-z0-9]", "", folded.lower().replace("đ", "d")[:24])
    for keyword, level in _KEYWORD_LEVEL.items():
        if skeleton.startswith(keyword):
            return level

    # Test delimiters on the original line (after indentation). Keep the
    # prior conservative coverage for punctuation prefixes and glued digits.
    start = 0
    while start < len(raw_line) and (raw_line[start].isspace()
                                    or unicodedata.category(raw_line[start])[0] in "PS"):
        start += 1
    label = raw_line[start:]
    if not label:
        return None
    if label[0].isdigit():
        return "clause"
    if len(label) == 1 or not label[1].isalpha():
        if label[0].isalpha():
            # A single letter followed by ')' is the supported point syntax,
            # even if that letter could also be read as a Roman numeral.
            if label[1:2] == ")" or not _ROMAN_PREFIX.fullmatch(label[0]):
                return "point"
    roman = _ROMAN_PREFIX.match(label)
    if roman and (roman.end() == len(label) or not label[roman.end()].isalpha()):
        return "roman"  # a bare Roman heading has no matching legacy level
    return None


def _verify_line_map(articles: list[dict], tagged_lines: list[str],
                     expected: list[tuple[int, str, tuple]]) -> None:
    # The legacy return type has no offsets. A second parse places a unique
    # physical-line tag in each *expected* heading's payload. Require the tag
    # to come back on the right node, not as a continuation on its predecessor.
    # The tagged parse is discarded; only the untouched parse is published.
    witnessed = []

    def consume(node: dict, field: str, kind: str, path: tuple) -> None:
        payload = node[field]
        tags = list(_LINE_TAG.finditer(payload))
        if len(tags) != 1:
            raise ValueError("heading does not map to exactly one source line")
        tag = tags[0]
        witnessed.append((int(tag[1]), kind, path))
        node[field] = (payload[:tag.start()] + payload[tag.end():]).strip()

    tagged = parser.parse_articles("\n".join(tagged_lines))
    for article in tagged:
        a = (article["number"],)
        consume(article, "heading", "article", a)
        for clause in article["clauses"]:
            c = (*a, clause["number"])
            consume(clause, "text", "clause", c)
            for point in clause["points"]:
                consume(point, "text", "point", (*c, point["letter"]))
    if witnessed != expected or tagged != articles:
        raise ValueError("legacy tree does not match source line map")


def _parse(doc_id: str, text: str, revision: str) -> tuple[Provision, ...]:
    # Split only at LF/CRLF/CR, exactly like legacy. str.splitlines() would
    # hide the forbidden controls and separators we need to quarantine.
    raw_lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    tagged_lines = []
    expected = []
    article = clause = None
    chapter_title = past_cutoff = False
    for line_no, raw_line in enumerate(raw_lines, 1):
        _check_probe(raw_line)
        level = _expected_level(raw_line)
        normalized = parser._normalize(raw_line)
        if not normalized:
            continue
        line = normalized[0]
        kind, match = next(((kind, match) for kind, grammar in _HEADINGS
                            if (match := grammar.fullmatch(line))), (None, None))
        if level is not None and level != kind:
            raise ValueError("heading has no matching legacy level")
        cutoff = parser.RE_CLOSING.match(line) or parser.RE_APPENDIX.match(line)
        address = None
        if past_cutoff or chapter_title:
            if kind or (chapter_title and cutoff):
                raise ValueError("heading or cutoff consumed outside parser tree")
            chapter_title = False
        elif cutoff:
            past_cutoff = True
        elif kind in ("chapter", "section"):
            # Legacy emits these as structural boundaries, not provisions.
            # Verify its exact boundary at this line, including its title skip.
            boundary = parser.RE_CHAPTER if kind == "chapter" else parser.RE_SECTION
            if not boundary.match(line):
                raise ValueError("missing legacy structural boundary")
            article = clause = None
            chapter_title = kind == "chapter"
        elif kind == "article":
            article, clause = int(match[1]), None
            address = (article,)
        elif kind == "clause":
            if article is None:
                raise ValueError("unparented clause")
            clause = int(match[1])
            address = (article, clause)
        elif kind == "point":
            if clause is None:
                raise ValueError("unparented point")
            address = (article, clause, line[0])
        if address is not None:
            expected.append((line_no, kind, address))
            line += f"\x00{line_no}\x00"
        tagged_lines.append(line)
    if chapter_title:
        raise ValueError("missing chapter title")
    articles = parser.parse_articles(text)
    if not articles:
        raise ValueError("missing article headings")
    _verify_line_map(articles, tagged_lines, expected)
    parser.assign_ids(doc_id, articles)
    rows = _flatten(articles, revision)
    if parser.validate(articles, text) or any(not r.text for r in rows):
        raise ValueError("legacy validation failed")
    return rows


class FixtureStore:
    """Single-process test adapter. Receipt approval simulates expert review only."""

    def __init__(self, *, fixture_reviewers: frozenset[str] = frozenset()) -> None:
        self._reviewers = frozenset(fixture_reviewers)
        self._raw: dict[str, bytes] = {}
        self._texts: dict[str, str] = {}
        self._candidates: dict[str, Candidate] = {}
        self._approvals: dict[str, str] = {}
        self._rejections: set[str] = set()
        self._edges: set[Amendment] = set()
        self._snapshots: dict[str, Snapshot] = {}
        self._active: str | None = None

    def raw(self, raw_hash: str) -> bytes:
        return self._raw[raw_hash]

    def stage(self, source: Source, raw: bytes, *,
              fixture_extract: Callable[[bytes], str] | None = None) -> Candidate:
        if not isinstance(raw, bytes):
            raise TypeError("expected immutable bytes")
        raw_hash = sha256(raw)
        self._raw.setdefault(raw_hash, raw)
        errors = []
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", source.doc_id) or not source.source_ref:
            errors.append("BAD_IDENTITY")
        if raw_hash != source.expected_sha256:
            errors.append("HASH_MISMATCH")
        if source.synthetic and not (source.doc_id.startswith("fixture-")
                                     and source.source_ref.startswith("fixture:")):
            errors.append("FIXTURE_NAMESPACE_REQUIRED")
        start, end = source.valid_from, source.valid_to
        if any(d is not None and type(d) is not date for d in (start, end)):
            raise TypeError("date metadata must be date or None")
        if start is None or (end is None and not source.end_open):
            errors.append("MISSING_DATE")
        if (end is not None and source.end_open) or (start and end and end <= start):
            errors.append("INVALID_RANGE")

        text = None
        extractor = "none"
        extracted_hash = None
        if "HASH_MISMATCH" not in errors:
            try:
                if source.media == "text/plain" and fixture_extract is None:
                    extractor, text = "utf8-sig-v1", raw.decode("utf-8-sig")
                elif source.media == "application/pdf" and source.synthetic and fixture_extract:
                    extractor, text = "fixture-ocr-v1", fixture_extract(raw)
                if not isinstance(text, str) or not text.strip():
                    errors.append("NO_EXTRACTION")
                else:
                    extracted_hash = sha256(text.encode("utf-8"))
                    self._texts.setdefault(extracted_hash, text)
            except Exception:  # extractor boundary: never expose source content in errors
                errors.append("EXTRACTION_FAILED")

        dates = (str(start), str(end), source.end_open)
        revision = _id(source.doc_id, raw_hash, extracted_hash, extractor, PARSER_REVISION, dates)
        rows = ()
        if extracted_hash and "BAD_IDENTITY" not in errors:
            try:
                rows = _parse(source.doc_id, self._texts[extracted_hash], revision)
            except ValueError:
                errors.append("PARSE_INVALID")
        receipt = _id(revision, source.source_ref, source.expected_sha256, source.media,
                      source.synthetic, errors)
        return self._candidates.setdefault(receipt, Candidate(
            receipt, revision, source, raw_hash, extracted_hash, extractor, rows, tuple(errors)))

    def issues(self, receipt: str) -> tuple[str, ...]:
        candidate = self._candidates[receipt]
        a = candidate.source
        issues = set(candidate.errors)
        for other in self._candidates.values():
            b = other.source
            if other.revision_id == candidate.revision_id:
                continue
            if a.source_ref == b.source_ref:
                issues.add("SOURCE_CONFLICT")
            if a.doc_id == b.doc_id and not candidate.errors and not other.errors:
                if ((a.valid_to is None or b.valid_from < a.valid_to)
                        and (b.valid_to is None or a.valid_from < b.valid_to)):
                    issues.add("OVERLAPPING_VERSION")
        return tuple(sorted(issues))

    def near_matches(self, receipt: str) -> tuple[str, ...]:
        """Same canonical document only; token trigram Jaccard >= 0.8 is advisory."""
        def shingles(c: Candidate) -> set[tuple[str, str, str]]:
            tokens = re.findall(r"\w+", unicodedata.normalize(
                "NFC", self._texts.get(c.extracted_hash, "")).casefold())
            return set(zip(tokens, tokens[1:], tokens[2:]))

        candidate = self._candidates[receipt]
        base = shingles(candidate)
        matches = set()
        for other in self._candidates.values():
            if other.source.doc_id == candidate.source.doc_id and other.revision_id != candidate.revision_id:
                compared = shingles(other)
                if base and len(base & compared) * 5 >= len(base | compared) * 4:
                    matches.add(other.revision_id)
        return tuple(sorted(matches))

    def state(self, receipt: str) -> str:
        if self.issues(receipt):
            return "QUARANTINED"
        if receipt in self._rejections:
            return "REJECTED"
        if receipt in self._approvals:
            return "APPROVED_FIXTURE"
        return "PENDING_REVIEW" if self._candidates[receipt].source.synthetic else "QUARANTINED"

    def review(self, receipt: str, reviewer: str, *, approve: bool) -> None:
        if reviewer not in self._reviewers or self.state(receipt) != "PENDING_REVIEW":
            raise ValueError("fixture review not allowed")
        if approve is True:
            self._approvals[receipt] = reviewer
        elif approve is False:
            self._rejections.add(receipt)
        else:
            raise TypeError("approve must be bool")

    def _eligible(self, receipt: str) -> bool:
        return self.state(receipt) == "APPROVED_FIXTURE"

    def add_amendment(self, edge: Amendment) -> None:
        evidence = self._candidates[edge.evidence_receipt]
        newer = next((p for p in evidence.provisions if p.version_id == edge.newer), None)
        if not self._eligible(edge.evidence_receipt) or newer is None:
            raise ValueError("amendment evidence not approved or not bound to newer version")
        if edge.newer == edge.older:
            raise ValueError("invalid prior endpoint")
        prior = next((
            (c, p) for rid, c in self._candidates.items() if self._eligible(rid)
            for p in c.provisions if p.version_id == edge.older
        ), None)
        if prior is None:
            raise ValueError("invalid prior endpoint")
        older_candidate, older = prior
        visited: set[str] = set()
        pending = [edge.older]
        while pending:
            endpoint = pending.pop()
            if endpoint == edge.newer:
                raise ValueError("amendment cycle")
            if endpoint not in visited:
                visited.add(endpoint)
                pending.extend(e.older for e in self._edges if e.newer == endpoint)
        # Same-key succession is chronological; cross-provision links retain
        # their existing evidence and cycle checks without date inference.
        new_from, old_from = evidence.source.valid_from, older_candidate.source.valid_from
        if newer.key == older.key and (new_from is None or old_from is None or new_from <= old_from):
            raise ValueError("invalid amendment temporal direction")
        self._edges.add(edge)  # explicit, not inferred from similarity or dates

    def publish(self) -> Snapshot:
        receipts = tuple(sorted(r for r in self._candidates if self._eligible(r)))
        versions = {p.version_id for r in receipts for p in self._candidates[r].provisions}
        edges = tuple(sorted(e for e in self._edges if e.evidence_receipt in receipts
                             and e.newer in versions and e.older in versions))
        snapshot_id = _id(PARSER_REVISION, receipts, [(e.newer, e.older, e.evidence_receipt) for e in edges])
        snapshot = self._snapshots.setdefault(snapshot_id, Snapshot(snapshot_id, receipts, edges))
        self._active = snapshot_id
        return snapshot

    def rollback(self, snapshot_id: str) -> None:
        snapshot = self._snapshots[snapshot_id]
        if not all(self._eligible(r) for r in snapshot.receipts):
            raise ValueError("snapshot no longer eligible")
        self._active = snapshot_id

    def as_of(self, on: date) -> tuple[tuple[Provision, tuple[Candidate, ...]], ...]:
        if type(on) is not date:
            raise ValueError("as_of date required")
        if self._active is None:
            return ()
        hits = {}
        for receipt in self._snapshots[self._active].receipts:
            if not self._eligible(receipt):
                continue  # new conflicts fence old snapshots immediately
            candidate = self._candidates[receipt]
            s = candidate.source
            if s.valid_from <= on and (s.valid_to is None or on < s.valid_to):
                for p in candidate.provisions:
                    hits.setdefault(p.version_id, (p, []))[1].append(candidate)
        return tuple((hits[k][0], tuple(hits[k][1])) for k in sorted(hits))
