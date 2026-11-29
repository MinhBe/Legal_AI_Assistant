"""Offline staging and snapshot oracle. No DB, index writer, network or authority binding."""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from bisect import bisect_left
from dataclasses import dataclass
from datetime import date
from typing import Callable, Literal

from app.ingestion import parser


PARSER_REVISION = "r01-legacy-parser-adapter-v3"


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
    # Provenance supplied by the fixture steward for these exact raw bytes.
    origin: Literal["born-digital", "ocr"] | None = None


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
    tree_hash: str | None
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
_ROMAN = (r"(?=[IVXLCDM])M{0,3}(?:CM|CD|D?C{0,3})"
          r"(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})")
_CHAPTER = re.compile(rf"Chương\s+({_ROMAN})")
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


def _one_edit(left: str, right: str) -> bool:
    if len(left) == len(right):
        offsets = [i for i, (a, b) in enumerate(zip(left, right)) if a != b]
        if len(offsets) <= 1:
            return True
        if len(offsets) == 2:
            i, j = offsets
            return j == i + 1 and left[i] == right[j] and left[j] == right[i]
        return False
    if len(left) > len(right):
        left, right = right, left
    return len(right) == len(left) + 1 and any(
        left == right[:i] + right[i + 1:] for i in range(len(right)))


def _fold(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", unicodedata.normalize("NFKC", value))
    return "".join(c for c in decomposed.lower() if not unicodedata.combining(c))


_KEYWORD_CONFUSABLES = str.maketrans({"l": "i", "1": "i"})


def _keyword_levels(skeleton: str, *, prefix: bool) -> frozenset[str]:
    for keyword, level in _KEYWORD_LEVEL.items():
        if (skeleton.startswith(keyword) if prefix else skeleton == keyword):
            return frozenset({level})

    # Equivalence is only for keywords (never ordinal labels). Accent folding
    # covers í/i, ê/e, ư/u and ơ/o; l/i/1 cost no edit within this comparison.
    probe = skeleton.translate(_KEYWORD_CONFUSABLES)
    return frozenset(level for keyword, level in _KEYWORD_LEVEL.items()
                     if (any(_one_edit(keyword, probe[:n])
                             for n in range(len(keyword) - 1, len(keyword) + 2))
                         if prefix else _one_edit(keyword, probe)))


def _candidate_levels(raw_line: str) -> frozenset[str]:
    # Independent of legacy grammar, normalization and tree state. Fold the
    # entire line before taking prefixes, including arbitrary internal gaps.
    compat = unicodedata.normalize("NFKC", raw_line)
    folded = _fold(compat).replace("đ", "d")
    skeleton = re.sub(r"[^a-z0-9]", "", folded)
    keywords = _keyword_levels(skeleton, prefix=True)
    if any(skeleton.startswith(keyword) for keyword in _KEYWORD_LEVEL):
        return keywords  # preserve exact keyword precedence over enumerators
    # Enumerators keep their delimiters and Unicode in a separate view.
    # Retain competing fuzzy levels so an ambiguous boundary fails closed.
    start = 0
    while start < len(compat) and (compat[start].isspace()
                                  or unicodedata.category(compat[start])[0] in "PS"):
        start += 1
    label = compat[start:]
    if label and (label[0].isdigit() or skeleton[:1].isdigit()):
        return keywords | {"clause"}
    if label[:1].isalpha() and label[1:2] == ")":
        return keywords | {"point"}
    if keywords:
        return keywords
    if (label[:1].isalpha() and not label[1:2].isalpha()
            and not _ROMAN_PREFIX.fullmatch(label[0])):
        return frozenset({"point"})
    roman = _ROMAN_PREFIX.match(label)
    if roman and not label[roman.end():roman.end() + 1].isalpha():
        return frozenset({"roman"})  # no matching legacy level
    return frozenset()


_CORE_BOUNDARIES = frozenset({"article", "clause"})


def _verify_line_map(articles: list[dict], tagged_lines: list[str],
                     expected: list[tuple[int, str, tuple]],
                     detected: set[tuple[int, str]]) -> None:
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
    if {(i, kind) for i, kind, _ in witnessed if kind in _CORE_BOUNDARIES} != detected:
        raise ValueError("article/clause boundary sets disagree")
    if witnessed != expected or tagged != articles:
        raise ValueError("legacy tree does not match source line map")


def _physical_lines(text: str) -> list[str]:
    # str.splitlines() would hide controls and separators legacy does not split.
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


_STRUCTURAL_NUMBER = re.compile(r"(Chương|Mục)\s+(\d+|[IVXLCDM]+)(?=\W|$)")
_ROMAN_VALUES = dict(zip("IVXLCDM", (1, 5, 10, 50, 100, 500, 1000)))


def _ordinal(label: str) -> int:
    if label.isdecimal():
        return int(label)
    if not re.fullmatch(_ROMAN, label.upper()):
        raise ValueError("invalid Roman numeral")
    values = [_ROMAN_VALUES[c] for c in label.upper()]
    return sum(-a if a < b else a for a, b in zip(values, values[1:] + [0]))


def _keyword_pattern(word: str) -> str:
    # Recognize an adjacent transposition and whitespace/OCR separators,
    # including a physical newline inside the keyword. No repair is attempted.
    variants = [word] + [word[:i] + word[i:i + 2][::-1] + word[i + 2:]
                         for i in range(len(word) - 1)]
    return r"(?:" + "|".join(r"[\s._·-]*".join(variant).replace("đ", "[dđ]")
                             for variant in variants) + ")"


_KEYWORD_FRAGMENTS = tuple(
    (level, re.compile(rf"(?<!\w){_keyword_pattern(word)}[\s._·-]*({label}){suffix}"))
    for level, word, label, suffix in (
        ("chapter", "chuong", r"\d+|[ivxlcdm]+", r"(?=[ \t]*[.:)]|[ \t]*(?:\n|$))"),
        ("section", "muc", r"\d+|[ivxlcdm]+", r"[ \t]*[.:)]"),
        ("article", "đieu", r"\d+", r"[ \t]*[.:)]"),
        ("clause", "khoan", r"\d+", r"[ \t]*[.:)]"),
        ("point", "điem", rf"[{parser.VN_LETTERS}]", r"[ \t]*\)"),
    )
)
_EMBEDDED_CLAUSE = re.compile(r"(?<![\w/])(\d+)[ \t]*[.)](?![ \t]*\d)")
_EMBEDDED_POINT = re.compile(rf"(?<!\w)([{parser.VN_LETTERS}])[ \t]*\)")


_ARTICLE_REFERENCE = re.compile(
    r"(?<!\w)(?:(?P<clause>khoản [0-9]+) (?i:của)|(?i:theo|tại|của|quy định)) "
    r"(?P<article>Điều [0-9]+)(?!\w)")
_OWN_KEYWORD_HEADING = re.compile(r"(?:Chương|Mục|Điều)\s+(?:\d+|[IVXLCDM]+)")
_SKELETON_DELETE = re.compile(r"[^a-z0-9]")
_LABEL_START = re.compile(r"[0-9ivxlcdm]")
_ASCII = "abcdefghijklmnopqrstuvwxyz0123456789"


def _keyword_edits(word: str):
    yield word
    for i in range(len(word)):
        yield word[:i] + word[i + 1:]
        if i + 1 < len(word):
            yield word[:i] + word[i:i + 2][::-1] + word[i + 2:]
        for char in _ASCII:
            yield word[:i] + char + word[i + 1:]
    for i in range(len(word) + 1):
        for char in _ASCII:
            yield word[:i] + char + word[i:]


_FUZZY_BY_LEVEL = {level: frozenset(_keyword_edits(keyword))
                   for keyword, level in _KEYWORD_LEVEL.items()}
_FUZZY_KEYWORDS = frozenset().union(*_FUZZY_BY_LEVEL.values())
_KEYWORD_LENGTHS = tuple(sorted(set(map(len, _FUZZY_KEYWORDS))))


def _line_skeleton(raw_line: str) -> str:
    return _SKELETON_DELETE.sub("", _fold(raw_line).replace("đ", "d"))


def _has_embedded_keyword_heading(raw_line: str) -> bool:
    skeleton = _line_skeleton(raw_line)
    ocr = skeleton.translate(_KEYWORD_CONFUSABLES)
    normalized = parser._normalize(raw_line)
    own_end = 0
    if normalized:
        line = normalized[0]
        if (match := _OWN_KEYWORD_HEADING.match(line)) and any(
                grammar.fullmatch(line) for kind, grammar in _HEADINGS
                if kind in {"chapter", "section", "article"}):
            own_end = len(_line_skeleton(match[0]))
    references = []
    for match in _ARTICLE_REFERENCE.finditer(raw_line):
        for group, keyword_length in (("clause", 5), ("article", 4)):
            if match[group] is not None:
                start = len(_line_skeleton(raw_line[:match.start(group)]))
                end = start + len(_line_skeleton(match[group]))
                references.append((start, start + keyword_length, end))
    # The first Roman glyph is enough to flag a potential numeral, even
    # inside prose after spacing is erased. OCR 1 maps to i, still a label.
    for label in _LABEL_START.finditer(ocr):
        stop = label.start()
        for width in _KEYWORD_LENGTHS:
            start = stop - width
            if start < own_end or ocr[start:stop] not in _FUZZY_KEYWORDS:
                continue
            # Ignore near spellings of the very same literal reference, not
            # other keywords nearby or any later number in the same line.
            if any(s - 1 <= start < keyword_end <= stop <= end
                   for s, keyword_end, end in references):
                continue
            return True
    return False


def _without_article_references(raw_line: str) -> str:
    # Also hide approved reference spans from the older split/ordinal checks;
    # the marker cannot join fragments across an exempt span.
    return _ARTICLE_REFERENCE.sub(
        lambda m: "~" if m["clause"] else m[0][:m.start("article") - m.start()] + "~",
        raw_line)


# Keep the earlier detector for split physical lines and lettered points.
# The rest of the keyword and its label can straddle physical lines.
# A punctuation-only run is consumed once even if no keyword follows.
_EMBEDDED_SENTENCE_START = re.compile(r"[.;:!?][^a-z0-9\n]*([a-z0-9]?)")
_OCR_GAP = r"[^a-z0-9]*"
_EMBEDDED_KEYWORD_CHAR = re.compile(rf"{_OCR_GAP}([a-z0-9])")
_MAX_KEYWORD_CHARS = max(map(len, _KEYWORD_LEVEL)) + 1
_NUMBER_DELIMITER = r"[ \t]*[.:;!?)]"
_EMBEDDED_LABELS = {
    "part": re.compile(rf"{_OCR_GAP}(?:\d+|[ivxlcdm]+){_NUMBER_DELIMITER}"),
    "chapter": re.compile(rf"{_OCR_GAP}(?:\d+|[ivxlcdm]+)(?={_NUMBER_DELIMITER}|[ \t]*(?:\n|$))"),
    "section": re.compile(rf"{_OCR_GAP}(?:\d+|[ivxlcdm]+){_NUMBER_DELIMITER}"),
    "article": re.compile(rf"{_OCR_GAP}\d+{_NUMBER_DELIMITER}"),
    "clause": re.compile(rf"{_OCR_GAP}\d+{_NUMBER_DELIMITER}"),
    "point": re.compile(rf"{_OCR_GAP}[{parser.VN_LETTERS}][ \t]*\)"),
}


def _has_split_or_lettered_keyword_heading(folded: str, following_clause: str = "", *,
                                           crosses=None) -> bool:
    # The next clause's prefix is only eligible to complete a split article
    # heading, not e.g. to turn ordinary prose into an embedded clause label.
    view = (folded + following_clause).replace("đ", "d")
    for start in _EMBEDDED_SENTENCE_START.finditer(view, 0, len(folded)):
        if not start[1]:
            continue
        skeleton, pos = start[1], start.end()
        for _ in range(_MAX_KEYWORD_CHARS):
            for level in _keyword_levels(skeleton, prefix=False):
                label = _EMBEDDED_LABELS[level].match(view, pos)
                if (label and (level == "article" or label.end() <= len(folded))
                        and (crosses is None or crosses(start.start(1), label.end()))):
                    return True
            char = _EMBEDDED_KEYWORD_CHAR.match(view, pos)
            if not char:
                break
            skeleton += char[1]
            pos = char.end()
    return False


_JOINED_START_MARKER = re.compile(rf"^\s*(\d+[ \t]*[.)]|[{parser.VN_LETTERS}][ \t]*\))")
_JOINED_LABELS = (
    (re.compile(r"\d+"), ("article", "clause", "section")),
    # Require a complete Roman token, not e.g. the first D in a new Điều.
    # A lookahead also finds labels attached directly to the keyword.
    (re.compile(r"(?=([ivxlcdm]+)(?!\w))"), ("chapter", "section", "part")),
    (re.compile(rf"[{parser.VN_LETTERS}][ \t]*\)"), ("point",)),
)


def _has_joined_fuzzy_heading(folded, crosses, protected) -> bool:
    view = folded.replace("đ", "d")
    positions = [m.start() for m in re.finditer(r"[a-z0-9]", view)]
    ocr = "".join(view[i] for i in positions).translate(_KEYWORD_CONFUSABLES)
    # The line-start probe also treats a bare heading keyword as suspicious.
    # Require the keyword itself, not leading whitespace, to cross the cut.
    if (len(ocr) >= 3 and ocr in _FUZZY_KEYWORDS
            and crosses(positions[0], positions[-1] + 1)):
        return True
    for pattern, levels in _JOINED_LABELS:
        for label in pattern.finditer(view):
            a, b = label.span(label.lastindex or 0)
            stop = bisect_left(positions, a)
            end = bisect_left(positions, b)
            for width in _KEYWORD_LENGTHS:
                start = stop - width
                if start < 0 or not crosses(positions[start], b) or protected(start, end):
                    continue
                # The whole-line detector also treats a number or Roman glyph
                # as a cue for a malformed level/label pairing. Across lines,
                # require the keyword itself to be split for those loose cues;
                # prose ending in "chung" + a real new clause is not a heading.
                candidates = (_FUZZY_BY_LEVEL if crosses(positions[start], positions[stop - 1] + 1)
                              and "point" not in levels else levels)
                if any(ocr[start:stop] in _FUZZY_BY_LEVEL[level] for level in candidates):
                    return True
    return False


def _verify_cross_line_headings(lines: list[str]) -> None:
    """Scan joined views for marker spans, never parse or repair the joined text."""
    def protected(line):
        # Exempt only complete markers witnessed on a physical line. Insertion
        # fuzz can otherwise borrow a character before a real heading, e.g.
        # "…đầu. | Điều 2." becomes the near keyword "udieu".
        for match in _ARTICLE_REFERENCE.finditer(line):
            for group in ("clause", "article"):
                if match[group] is not None:
                    yield match.span(group)
        normalized = parser._normalize(line)
        if normalized and any(grammar.fullmatch(normalized[0]) for kind, grammar in _HEADINGS
                              if kind in {"chapter", "section", "article"}):
            match = re.match(r"[\s\ufeff]*(?:Chương|Mục|Điều)\s+(?:\d+|[IVXLCDM]+)", line)
            if match:
                yield match.span()

    spans = [list(protected(line)) for line in lines]
    for i in range(len(lines) - 1):
        for width in (2, 3):
            window = lines[i:i + width]
            if len(window) < width:
                continue
            for sep in ("", " "):
                view = sep.join(window)
                folded = _fold(view)
                # The same physical cut has different offsets in each detector
                # view. Keep the gap out of the evidence on both sides.
                cuts, own = [], []
                offset = 0
                for j, line in enumerate(window):
                    own.extend((offset + a, offset + b) for a, b in spans[i + j])
                    offset += len(line)
                    if j < width - 1:
                        cuts.append((offset, offset + len(sep)))
                    offset += len(sep)

                def offsets(pairs, transform):
                    return [(len(transform(view[:a])), len(transform(view[:b]))) for a, b in pairs]

                edges, existing = offsets(cuts, _fold), offsets(own, _line_skeleton)

                def cross_folded(start, end):
                    return any(start < left and end > right for left, right in edges)

                def protect_skeleton(start, end):
                    return any(a - 1 <= start < a and a < end <= b for a, b in existing)

                line_start = _JOINED_START_MARKER.match(folded)
                if ((line_start and cross_folded(*line_start.span(1)))
                        or _has_joined_fuzzy_heading(folded, cross_folded, protect_skeleton)
                        or _has_split_or_lettered_keyword_heading(folded, crosses=cross_folded)
                        or any(cross_folded(*m.span()) for _, pattern in _KEYWORD_FRAGMENTS
                               for m in pattern.finditer(folded))
                        or any(cross_folded(*m.span()) for pattern in (_EMBEDDED_CLAUSE, _EMBEDDED_POINT)
                               for m in pattern.finditer(folded))):
                    raise ValueError(f"cross-line heading in window at source line {i + 1}")


def _verify_numbering(text: str) -> None:
    """Source-only continuity preflight; the dual line-map check still owns tree alignment."""
    counts = dict.fromkeys(("chapter", "section", "article", "clause", "point"), 0)
    payload: list[str] = []
    payload_start = 1

    def next_fragment(level: str, label: str) -> bool:
        if level == "point":
            return label == parser.VN_LETTERS[counts[level]:counts[level] + 1]
        return _ordinal(label) == counts[level] + 1

    def verify_payload(next_line: str = "") -> None:
        joined = unicodedata.normalize("NFKC", "\n".join(payload))
        folded = _fold(joined)
        # A split Điều label on its own line could masquerade as a clause.
        # Do not treat each valid clause/point label as a continuation of
        # ordinary preceding prose (e.g. text ending in "khoán.").
        following_clause = "\n" + _fold(next_line) if next_line else ""
        article_view = folded + following_clause
        # Do not require the expected next ordinal here: a repeated/skipped
        # embedded heading is as ambiguous as a correctly numbered one.
        if _has_split_or_lettered_keyword_heading(folded, following_clause):
            raise ValueError(f"embedded fuzzy heading in block at source line {payload_start}")
        if (any(next_fragment(level, m[1]) for level, pattern in _KEYWORD_FRAGMENTS
                for m in pattern.finditer(article_view if level == "article" else folded))
                or (counts["article"] and any(next_fragment("clause", m[1])
                                              for m in _EMBEDDED_CLAUSE.finditer(joined)))
                or (counts["clause"] and any(next_fragment("point", m[1])
                                             for m in _EMBEDDED_POINT.finditer(joined)))):
            raise ValueError(f"embedded next-number heading fragment in block at source line {payload_start}")
        payload.clear()

    for line_no, raw_line in enumerate(_physical_lines(text), 1):
        normalized = parser._normalize(raw_line)
        if not normalized:
            continue
        line = normalized[0]
        if parser.RE_CLOSING.match(line) or parser.RE_APPENDIX.match(line):
            break  # r8 independently checks that no later heading is swallowed
        if match := _STRUCTURAL_NUMBER.match(line):
            level = "chapter" if match[1] == "Chương" else "section"
            label, tail = match[2], line[match.end():]
        elif match := parser.RE_ARTICLE.fullmatch(line):
            level, label, tail = "article", match[1], match[2]
        elif match := parser.RE_CLAUSE.fullmatch(line):
            level, label, tail = "clause", match[1], match[2]
        elif match := parser.RE_POINT.fullmatch(line):
            level, label, tail = "point", match[1], match[2]
        else:
            if not payload:
                payload_start = line_no
            payload.append(parser._normalize(_without_article_references(raw_line))[0])
            continue
        verify_payload(line[:match.start(2)] if level == "clause" else "")
        # A numbered repeal placeholder (e.g. Điều 2. (được bãi bỏ))
        # occupies its source position like any other heading. Never infer a
        # missing number from an unnumbered marker or a reference in prose.
        # Equality with the next ordinal also rejects a duplicate in scope.
        if not next_fragment(level, label):
            raise ValueError(f"{level} numbering is not contiguous at source line {line_no}")
        counts[level] += 1
        if level == "chapter":
            counts["section"] = 0
        if level in ("chapter", "section", "article"):
            counts["clause"] = 0
        if level != "point":
            counts["point"] = 0
        payload_start = line_no
        # Find literal references on the raw physical line; legacy NFC and
        # spacing normalization must not turn OCR lookalikes into exceptions.
        probe = parser._normalize(_without_article_references(raw_line))[0]
        payload.append(probe[len(line) - len(tail):])
    verify_payload()
    if not counts["article"]:
        raise ValueError("missing article headings")
    for line_no, raw_line in enumerate(_physical_lines(text), 1):
        if _has_embedded_keyword_heading(raw_line):
            raise ValueError(f"embedded fuzzy heading in whole-line skeleton at source line {line_no}")


def _parse(doc_id: str, text: str) -> list[dict]:
    _verify_numbering(text)
    raw_lines = _physical_lines(text)
    _verify_cross_line_headings(raw_lines)
    detected = set()
    tagged_lines = []
    expected = []
    article = clause = None
    chapter_title = past_cutoff = False
    for line_no, raw_line in enumerate(raw_lines, 1):
        _check_probe(raw_line)
        levels = _candidate_levels(raw_line)
        detected.update((line_no, level) for level in levels & _CORE_BOUNDARIES)
        normalized = parser._normalize(raw_line)
        if not normalized:
            continue
        line = normalized[0]
        kind, match = next(((kind, match) for kind, grammar in _HEADINGS
                            if (match := grammar.fullmatch(line))), (None, None))
        if levels - _CORE_BOUNDARIES - {kind}:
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
    _verify_line_map(articles, tagged_lines, expected, detected)
    parser.assign_ids(doc_id, articles)
    if parser.validate(articles, text):
        raise ValueError("legacy validation failed")
    return articles


class FixtureStore:
    """Single-process test adapter. Receipt approval simulates expert review only."""

    def __init__(self, *, fixture_reviewers: frozenset[str] = frozenset()) -> None:
        self._reviewers = frozenset(fixture_reviewers)
        self._raw: dict[str, bytes] = {}
        self._texts: dict[str, str] = {}
        self._candidates: dict[str, Candidate] = {}
        self._approvals: dict[str, tuple[str, str]] = {}  # receipt -> (reviewer, tree hash)
        self._parse_keys: dict[str, str] = {}  # receipt -> identity of parser input
        self._current_revision: dict[str, str] = {}  # parser input -> latest revision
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
        if source.origin == "ocr" or fixture_extract is not None:
            errors.append("OCR_OUT_OF_SCOPE")
        elif source.origin != "born-digital":
            errors.append("UNVERIFIED_SOURCE_ORIGIN")
        elif source.media != "text/plain":
            # The fixture adapter consumes canonical legal text. Native
            # document formats require an integrator-owned structured adapter.
            errors.append("UNSUPPORTED_SOURCE_FORMAT")
        elif "HASH_MISMATCH" not in errors:
            try:
                extractor, text = "utf8-sig-v1", raw.decode("utf-8-sig")
                if not text.strip():
                    errors.append("NO_EXTRACTION")
                else:
                    extracted_hash = sha256(text.encode("utf-8"))
                    self._texts.setdefault(extracted_hash, text)
            except Exception:  # extractor boundary: never expose source content in errors
                errors.append("EXTRACTION_FAILED")

        dates = (str(start), str(end), source.end_open)
        parse_key = _id(source.doc_id, raw_hash, extracted_hash, extractor, dates)
        articles = []
        tree_hash = None
        if extracted_hash and "BAD_IDENTITY" not in errors:
            try:
                articles = _parse(source.doc_id, self._texts[extracted_hash])
                tree_hash = sha256(json.dumps(articles, sort_keys=True, ensure_ascii=False,
                                             separators=(",", ":")).encode("utf-8"))
            except ValueError:
                errors.append("PARSE_INVALID")
        revision = _id(parse_key, PARSER_REVISION, tree_hash)
        previous = self._current_revision.get(parse_key)
        if previous is not None and previous != revision:
            # Re-parsing the same input fences every mirror and historical
            # snapshot, even if a subsequent re-parse returns to the old tree.
            for rid in list(self._approvals):
                if self._parse_keys[rid] == parse_key:
                    del self._approvals[rid]
        self._current_revision[parse_key] = revision
        receipt = _id(revision, source.source_ref, source.expected_sha256, source.media,
                      source.synthetic, source.origin, errors)
        self._parse_keys[receipt] = parse_key
        return self._candidates.setdefault(receipt, Candidate(
            receipt, revision, source, raw_hash, extracted_hash, extractor, tree_hash,
            _flatten(articles, revision), tuple(errors)))

    def _is_current(self, candidate: Candidate) -> bool:
        return self._current_revision[self._parse_keys[candidate.receipt_id]] == candidate.revision_id

    def issues(self, receipt: str) -> tuple[str, ...]:
        candidate = self._candidates[receipt]
        if not self._is_current(candidate):
            return tuple(sorted({*candidate.errors, "STALE_PARSE"}))
        a = candidate.source
        issues = set(candidate.errors)
        for other in self._candidates.values():
            b = other.source
            if other.revision_id == candidate.revision_id or not self._is_current(other):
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
        candidate = self._candidates[receipt]
        approval = self._approvals.get(receipt)
        if approval is not None and candidate.tree_hash == approval[1]:
            return "APPROVED_FIXTURE"
        return "PENDING_REVIEW" if candidate.source.synthetic and candidate.tree_hash else "QUARANTINED"

    def review(self, receipt: str, reviewer: str, *, approve: bool,
               raw_hash: str | None = None, tree_hash: str | None = None) -> None:
        """Approval attests the reviewer compared this exact tree to the original bytes."""
        if reviewer not in self._reviewers or self.state(receipt) != "PENDING_REVIEW":
            raise ValueError("fixture review not allowed")
        if approve is True:
            candidate = self._candidates[receipt]
            if raw_hash != candidate.raw_hash or tree_hash is None or tree_hash != candidate.tree_hash:
                raise ValueError("review must match the original and parsed tree")
            self._approvals[receipt] = (reviewer, tree_hash)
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
