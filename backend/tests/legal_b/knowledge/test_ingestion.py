import random
from collections import Counter
from dataclasses import replace
from datetime import date

import pytest

from app.legal_b.knowledge import ingestion
from app.legal_b.knowledge.ingestion import Amendment, FixtureStore, Source, sha256

DAY1, DAY2 = date(2020, 1, 1), date(2021, 1, 1)
# Keep baseline prose free of intentionally over-quarantined skeletons such
# as 'nghiệm cho' (iem+c) or 'Phạm vi' (pham+vi). Keep structural markers fixed.
V1 = ('\ufeffChương I\r\nQUY ĐỊNH\r\nĐiều 1. Ca\u0301ch làm\r\n'
      '1. Viết  nội dung thử nghiệm riêng trong văn bản tổng hợp.\r\n'
      'a) Chỉ dùng trong fixture.\r\n').encode()
V2 = V1.replace(b'fixture', b'fixture moi')


def src(raw=V1, *, ref='fixture:v1', start=DAY1, end=DAY2, doc='fixture-law'):
    return Source(doc, ref, sha256(raw), 'text/plain', start, end, end is None, True,
                  origin='born-digital')


def store():
    return FixtureStore(fixture_reviewers=frozenset({'fixture-expert'}))


def approve(db, row):
    db.review(row.receipt_id, 'fixture-expert', approve=True,
              raw_hash=row.raw_hash, tree_hash=row.tree_hash)


def test_replay_keeps_raw_and_canonical_keys():
    db = store()
    a = db.stage(src(), V1)
    assert a is db.stage(src(), V1)
    assert a == store().stage(src(), V1)
    assert db.raw(a.raw_hash) == V1 and a.raw_hash == sha256(V1)
    assert a.extracted_hash == sha256(V1.decode('utf-8-sig').encode())
    article, clause, point = a.provisions
    assert [p.key for p in a.provisions] == ['fixture-law-d1', 'fixture-law-d1-k1', 'fixture-law-d1-k1-a']
    assert article.heading == 'Cách làm' and '  ' not in clause.text
    assert clause.parent == article.key and point.parent == clause.key
    assert point.text_hash == sha256(point.text.encode())
    approve(db, a)
    snapshot = db.publish()
    assert db.stage(src(), V1) is a and db.publish() is snapshot
    assert snapshot.receipts == (a.receipt_id,)


def test_duplicate_bytes_from_distinct_captures_keep_both_provenances():
    db = store()
    a = db.stage(src(), V1)
    b = db.stage(src(ref='fixture:mirror'), V1)
    assert a.receipt_id != b.receipt_id and a.revision_id == b.revision_id
    approve(db, a)
    db.publish()
    assert all(sources == (a,) for _, sources in db.as_of(DAY1))
    approve(db, b)
    snapshot = db.publish()
    assert len(snapshot.receipts) == 2 and len(db.as_of(DAY1)) == 3
    assert all(set(sources) == {a, b} for _, sources in db.as_of(DAY1))


def test_temporal_boundaries_amendment_and_rollback():
    db = store()
    old = db.stage(src(), V1)
    new = db.stage(src(V2, ref='fixture:v2', start=DAY2, end=None), V2)
    older, newer = old.provisions[-1], new.provisions[-1]
    assert older.key == newer.key and older.version_id != newer.version_id
    edge = Amendment(newer.version_id, older.version_id, new.receipt_id)
    approve(db, old)
    first = db.publish()
    with pytest.raises(ValueError):
        db.add_amendment(edge)
    assert db.as_of(date(2019, 12, 31)) == db.as_of(DAY2) == ()
    approve(db, new)
    assert db.as_of(DAY2) == ()  # no publication yet
    db.add_amendment(edge)
    db.add_amendment(edge)
    with pytest.raises(ValueError, match='cycle'):
        db.add_amendment(Amendment(older.version_id, newer.version_id, old.receipt_id))
    second = db.publish()
    assert first.snapshot_id != second.snapshot_id and second.amendments == (edge,)
    assert {s for _, sources in db.as_of(date(2020, 12, 31)) for s in sources} == {old}
    assert {s for _, sources in db.as_of(DAY2) for s in sources} == {new}
    db.rollback(first.snapshot_id)
    assert db.as_of(DAY2) == () and len(db.as_of(DAY1)) == 3
    assert db.raw(new.raw_hash) == V2 and db.publish() == second
    with pytest.raises(KeyError):
        db.rollback('unknown')
    assert len(db.as_of(DAY2)) == 3
    with pytest.raises(ValueError):
        db.as_of(None)


def test_reversed_same_provision_edge_rejected_before_any_edge_exists():
    db = store()
    old = db.stage(src(), V1)
    new = db.stage(src(V2, ref='fixture:v2', start=DAY2, end=None), V2)
    older, newer = old.provisions[-1], new.provisions[-1]
    assert older.key == newer.key and older.version_id != newer.version_id
    approve(db, old)
    approve(db, new)
    initial = db.publish()
    assert initial.amendments == ()
    with pytest.raises(ValueError, match='temporal direction'):
        db.add_amendment(Amendment(older.version_id, newer.version_id, old.receipt_id))
    assert db.publish() is initial
    forward = Amendment(newer.version_id, older.version_id, new.receipt_id)
    db.add_amendment(forward)  # adjacent [from, to) intervals are allowed
    assert db.publish().amendments == (forward,)


@pytest.mark.parametrize('overrides,reason', [
    ({'valid_from': None}, 'MISSING_DATE'),
    ({'valid_to': None}, 'MISSING_DATE'),
    ({'valid_to': DAY1}, 'INVALID_RANGE'),
    ({'valid_to': date(2019, 1, 1)}, 'INVALID_RANGE'),
    ({'end_open': True}, 'INVALID_RANGE'),
    ({'expected_sha256': '0' * 64}, 'HASH_MISMATCH'),
    ({'doc_id': 'actual-law'}, 'FIXTURE_NAMESPACE_REQUIRED'),
])
def test_invalid_inputs_stay_quarantined(overrides, reason):
    db = store()
    row = db.stage(replace(src(), **overrides), V1)
    assert reason in db.issues(row.receipt_id)
    assert db.raw(row.raw_hash) == V1 and db.state(row.receipt_id) == 'QUARANTINED'
    with pytest.raises(ValueError):
        approve(db, row)
    assert db.publish().receipts == () and db.as_of(DAY1) == ()


def test_only_eligible_review_and_publication_exposes_rows():
    db = store()
    pending = db.stage(src(), V1)
    legacy = db.stage(replace(src(doc='legacy-law', ref='legacy:capture'), synthetic=False), V1)
    reject = db.stage(src(doc='fixture-other-law', ref='fixture:reject'), V1)
    assert db.state(pending.receipt_id) == 'PENDING_REVIEW'
    with pytest.raises(ValueError):
        db.review(pending.receipt_id, 'unknown', approve=True,
                  raw_hash=pending.raw_hash, tree_hash=pending.tree_hash)
    with pytest.raises(ValueError):
        approve(db, legacy)
    db.review(reject.receipt_id, 'fixture-expert', approve=False)
    assert db.state(reject.receipt_id) == 'REJECTED'
    assert db.publish().receipts == ()
    approve(db, pending)
    assert db.as_of(DAY1) == ()
    assert db.publish().receipts == (pending.receipt_id,)


@pytest.mark.parametrize('ref,reason', [
    ('fixture:v1', 'SOURCE_CONFLICT'),
    ('fixture:overlap', 'OVERLAPPING_VERSION'),
])
def test_conflict_fences_already_published_and_blocks_rollback(ref, reason):
    db = store()
    a = db.stage(src(), V1)
    approve(db, a)
    snapshot = db.publish()
    assert len(db.as_of(DAY1)) == 3
    b = db.stage(src(V2, ref=ref), V2)
    assert reason in db.issues(a.receipt_id) and reason in db.issues(b.receipt_id)
    assert db.state(a.receipt_id) == db.state(b.receipt_id) == 'QUARANTINED'
    assert db.as_of(DAY1) == ()
    with pytest.raises(ValueError):
        db.rollback(snapshot.snapshot_id)
    assert db.publish().receipts == () and db.raw(a.raw_hash) == V1 and db.raw(b.raw_hash) == V2


def test_near_match_is_flag_not_merge_or_amendment():
    db = store()
    other_bytes = V1.replace(b'  ', b' ')
    a = db.stage(src(), V1)
    b = db.stage(src(other_bytes, ref='fixture:next', start=DAY2, end=None), other_bytes)
    assert db.near_matches(b.receipt_id) == (a.revision_id,)
    assert a.revision_id != b.revision_id and a.provisions[-1].text_hash == b.provisions[-1].text_hash
    approve(db, a)
    approve(db, b)
    assert db.publish().amendments == ()


@pytest.mark.parametrize('raw', [
    'Nội dung không có Điều'.encode(),
    'Điều 1. Nội dung quy định tương đối dài\nĐiều 1. X'.encode(),
    'Điều 1. Quy định\nĐiều 1a. Bổ sung'.encode(),
    'Điều 1.'.encode(),
])
def test_parser_failure_is_quarantined(raw):
    db = store()
    row = db.stage(src(raw), raw)
    assert db.issues(row.receipt_id) == ('PARSE_INVALID',)
    assert row.provisions == () and db.publish().receipts == ()


@pytest.mark.parametrize('marker', ['2.Khoản hai', '2．Khoản hai', '2) Khoản hai', '2.'])
def test_unrecognized_clause_marker_cannot_publish_wrong_point_parent(marker):
    db = store()
    # Clause 1 has no points, so a wrongly attached a) passes sequence validation.
    text = V1.decode('utf-8-sig').split('a)')[0] + '{}\r\na) Nội dung bổ sung.\r\n'
    # Control: the supported marker yields the exact canonical parent chain.
    supported = text.format('2．\u00a0Khoản hai').encode()
    good = db.stage(src(supported), supported)
    article, clause1, clause2, point2 = good.provisions
    assert (article.key, clause1.key, clause2.key, point2.key) == (
        'fixture-law-d1', 'fixture-law-d1-k1', 'fixture-law-d1-k2', 'fixture-law-d1-k2-a',
    )
    assert (clause1.parent, clause2.parent, point2.parent) == (article.key, article.key, clause2.key)

    raw = text.format(marker).encode()
    bad = db.stage(src(raw, ref='fixture:bad-marker'), raw)
    assert db.issues(bad.receipt_id) == ('PARSE_INVALID',)
    assert db.state(bad.receipt_id) == 'QUARANTINED' and bad.provisions == ()
    assert db.raw(bad.raw_hash) == raw
    with pytest.raises(ValueError, match='fixture review not allowed'):
        approve(db, bad)
    approve(db, good)
    assert db.publish().receipts == (good.receipt_id,)
    assert {p.key: p.parent for p, _ in db.as_of(DAY1)}[point2.key] == clause2.key


@pytest.mark.parametrize('level,marker,supported', [
    pytest.param('clause', '2. Khoản hai', True, id='ascii-dot'),
    pytest.param('clause', '2．\u00a0Khoản hai', True, id='fullwidth-dot-nbsp'),
    pytest.param('clause', '２\u00a0．\u00a0Khoản hai', True, id='fullwidth-digit'),
    pytest.param('clause', '٢.\u202fKhoản hai', True, id='arabic-indic-digit-narrow-nbsp'),
    pytest.param('clause', '2) Khoản hai', False, id='ascii-close'),
    pytest.param('clause', '2）\u00a0Khoản hai', False, id='validator-fullwidth-close'),
    pytest.param('clause', '(2) Khoản hai', False, id='ascii-pair'),
    pytest.param('clause', '（２）Khoản hai', False, id='fullwidth-pair'),
    pytest.param('clause', '2。Khoản hai', False, id='ideographic-dot'),
    pytest.param('clause', '2﹒ Khoản hai', False, id='small-dot'),
    pytest.param('clause', '2-Khoản hai', False, id='hyphen'),
    pytest.param('clause', '2\u00a0–\u00a0Khoản hai', False, id='en-dash-nbsp'),
    pytest.param('clause', '２—Khoản hai', False, id='em-dash-fullwidth-digit'),
    pytest.param('clause', '². Khoản hai', False, id='superscript-digit'),
    pytest.param('clause', '2）', False, id='bare-fullwidth-close'),
    pytest.param('point', 'a)Mẫu thử.', True, id='ascii-point'),
    pytest.param('point', 'a)\u00a0Mẫu thử.', True, id='point-nbsp'),
    pytest.param('point', 'đ) Mẫu thử.', True, id='vietnamese-letter'),
    pytest.param('point', 'a）Mẫu thử.', False, id='fullwidth-point-close'),
    pytest.param('point', '(a) Mẫu thử.', False, id='ascii-point-pair'),
    pytest.param('point', '（ａ）Mẫu thử.', False, id='fullwidth-point-pair'),
    pytest.param('point', 'a. Mẫu thử.', False, id='point-dot'),
    pytest.param('point', 'a．Mẫu thử.', False, id='point-fullwidth-dot'),
    pytest.param('point', 'a – Mẫu thử.', False, id='point-en-dash'),
    pytest.param('point', 'đ— Mẫu thử.', False, id='point-em-dash'),
    pytest.param('point', 'ａ) Mẫu thử.', False, id='fullwidth-letter'),
    pytest.param('point', 'α) Mẫu thử.', False, id='greek-letter'),
    pytest.param('point', 'a\u0301) Mẫu thử.', False, id='decomposed-letter'),
    pytest.param('point', 'a)', False, id='bare-point'),
    pytest.param('article', 'Điều ２．\u00a0Nội dung', True, id='article-supported-unicode'),
    pytest.param('article', 'Điều 2）Nội dung', False, id='article-fullwidth-close'),
    pytest.param('article', 'Điều （2） Nội dung', False, id='article-fullwidth-pair'),
    pytest.param('article', 'Điều ²—Nội dung', False, id='article-superscript-dash'),
])
def test_marker_variants_never_enter_projection_with_wrong_hierarchy(level, marker, supported):
    base = V1.decode('utf-8-sig').split('a)')[0]
    if level == 'clause':
        text = base + f'{marker}\r\na) Nội dung bổ sung.\r\n'
        key, parent = 'fixture-law-d1-k2-a', 'fixture-law-d1-k2'
    elif level == 'point':
        # A dropped final point will not trip the legacy point-order validator.
        prefix = 'a) Một\nb) Hai\nc) Ba\nd) Bốn\n' if marker.startswith('đ') else ''
        text = base + '2. Khoản hai\n' + prefix + marker + '\n'
        letter = 'đ' if prefix else 'a'
        key, parent = f'fixture-law-d1-k2-{letter}', 'fixture-law-d1-k2'
    else:
        text = base.split('1. Viết')[0] + f'{marker}\r\n1. Nội dung ghi ở đây.\r\n'
        key, parent = 'fixture-law-d2-k1', 'fixture-law-d2'

    raw = text.encode()
    db = store()
    row = db.stage(src(raw), raw)
    assert db.raw(row.raw_hash) == raw and row.extracted_hash == sha256(raw)
    assert db.publish().receipts == () and db.as_of(DAY1) == ()
    if supported:
        assert db.state(row.receipt_id) == 'PENDING_REVIEW'
        approve(db, row)
        assert db.publish().receipts == (row.receipt_id,)
        assert {p.key: p.parent for p, _ in db.as_of(DAY1)}[key] == parent
    else:
        assert row.errors == ('PARSE_INVALID',) and row.provisions == ()
        assert db.state(row.receipt_id) == 'QUARANTINED'
        with pytest.raises(ValueError, match='fixture review not allowed'):
            approve(db, row)
        assert db.publish().receipts == () and db.as_of(DAY1) == ()


@pytest.mark.parametrize('separator,supported', [
    pytest.param('\n', True, id='lf'),
    pytest.param('\r\n', True, id='crlf'),
    pytest.param('\r', True, id='cr'),
    pytest.param('\u2028', False, id='line-separator'),
    pytest.param('\u2029', False, id='paragraph-separator'),
    pytest.param('\u0085', False, id='next-line'),
    pytest.param('\v', False, id='vertical-tab'),
    pytest.param('\f', False, id='form-feed'),
    pytest.param('\x1c', False, id='file-separator'),
    pytest.param('\x1d', False, id='group-separator'),
    pytest.param('\x1e', False, id='record-separator'),
])
def test_clause_line_separators_preserve_parent_or_block_publication(separator, supported):
    # Change only the clause boundary; legacy can otherwise attach a) to clause 1.
    raw = ('Điều 1. Nội dung\n1. Nội dung trước' + separator
           + '2. Khoản hai\na) Nội dung bổ sung.\n').encode()
    db = store()
    row = db.stage(src(raw), raw)
    assert db.raw(row.raw_hash) == raw
    assert row.raw_hash == row.extracted_hash == sha256(raw)
    assert db.publish().receipts == () and db.as_of(DAY1) == ()
    if supported:
        assert db.state(row.receipt_id) == 'PENDING_REVIEW'
        approve(db, row)
        assert db.publish().receipts == (row.receipt_id,)
        assert {p.key: p.parent for p, _ in db.as_of(DAY1)} == {
            'fixture-law-d1': None,
            'fixture-law-d1-k1': 'fixture-law-d1',
            'fixture-law-d1-k2': 'fixture-law-d1',
            'fixture-law-d1-k2-a': 'fixture-law-d1-k2',
        }
    else:
        assert row.errors == ('PARSE_INVALID',) and row.provisions == ()
        assert db.state(row.receipt_id) == 'QUARANTINED'
        with pytest.raises(ValueError, match='fixture review not allowed'):
            approve(db, row)
        assert db.publish().receipts == () and db.as_of(DAY1) == ()


@pytest.mark.parametrize('marker,separator', [
    ('Điều2. Nội dung', '\n'),
    ('DIEU2. Nội dung', '\n'),
    ('**ĐIỀU2. Nội dung', '\n'),
    ('［ĐＩỀＵ２． Nội dung', '\n'),
    ('***********ĐIỂM 2', '\n'),  # keyword starts inside the 12-character probe
    ('* cHuƠNg II', '\n'),
    ('Chương II: THỬ NGHIỆM', '\n'),
    ('ChươngII', '\n'),
    ('Mục 2: THỬ NGHIỆM', '\n'),
    ('Mục2. THỬ NGHIỆM', '\n'),
    ('Phần II', '\n'),  # no section boundary for Phần in the shared parser
    ('Khoản 2. Thử nghiệm', '\n'),
    ('Điểm a) Thử nghiệm', '\n'),
    ('Điều 2.Nội dung', '\n'),
    ('2: Khoản hai', '\n'),
    ('2:', '\n'),
    ('２：Khoản hai', '\n'),
    ('2）\u00a0Thử nghiệm', '\n'),
    ('2\u00a0Thử nghiệm', '\n'),
    ('2 –Thử nghiệm', '\n'),
    ('2—Thử nghiệm', '\n'),
    ('2.Thử nghiệm', '\n'),
    ('2Thử nghiệm', '\n'),
    ('2', '\n'),
    ('IV: Thử nghiệm', '\n'),
    ('Ⅳ\u00a0Thử nghiệm', '\n'),
    ('đ Thử nghiệm', '\n'),
    ('a\u0337) Thử nghiệm', '\n'),  # a letter with a combining mark that NFC cannot compose
    ('2. Khoản hai', '\u2028'),
])
def test_allowlist_quarantines_marker_before_approval(marker, separator):
    raw = ('Điều 1. Nội dung\n1. Nội dung trước' + separator
           + marker + '\na) Thử nghiệm cha của điểm.\n').encode()
    db = store()
    row = db.stage(src(raw), raw)
    assert db.raw(row.raw_hash) == raw
    assert row.raw_hash == row.extracted_hash == sha256(raw)
    assert row.errors == ('PARSE_INVALID',) and row.provisions == ()
    assert db.state(row.receipt_id) == 'QUARANTINED'
    with pytest.raises(ValueError, match='fixture review not allowed'):
        approve(db, row)
    assert db.publish().receipts == () and db.as_of(DAY1) == ()


@pytest.mark.parametrize('prefix,heading', [
    ('', ''),
    ('Chương I\nQUY ĐỊNH\n', 'Chương II\nQUY ĐỊNH CHUNG\n'),
    ('Mục 1. QUY ĐỊNH\n', 'Mục 2. QUY ĐỊNH CHUNG\n'),
    ('Chương I\nQUY ĐỊNH\nMục 1. QUY ĐỊNH\n',
     'Chương II\nQUY ĐỊNH CHUNG\nMục 1. QUY ĐỊNH\nMục 2．\u00a0QUY ĐỊNH CHUNG\n'),
])
def test_allowlist_controls_publish_with_canonical_parents(prefix, heading):
    raw = (prefix + 'Điều 1. Nội dung\n1. Nội dung trước\n' + heading
           + 'Điều 2．\u00a0Nội dung mới\n1. Nội dung trước\n2．\u00a0Khoản hai\na)Thử nghiệm.\n'
           + 'Nội dung bổ sung không nằm ở đầu dòng.\n').encode()
    db = store()
    row = db.stage(src(raw), raw)
    assert db.raw(row.raw_hash) == raw and row.extracted_hash == sha256(raw)
    assert db.state(row.receipt_id) == 'PENDING_REVIEW' and db.publish().receipts == ()
    approve(db, row)
    assert db.publish().receipts == (row.receipt_id,)
    assert {p.key: p.parent for p, _ in db.as_of(DAY1)} == {
        'fixture-law-d1': None,
        'fixture-law-d1-k1': 'fixture-law-d1',
        'fixture-law-d2': None,
        'fixture-law-d2-k1': 'fixture-law-d2',
        'fixture-law-d2-k2': 'fixture-law-d2',
        'fixture-law-d2-k2-a': 'fixture-law-d2-k2',
    }


@pytest.mark.parametrize('prefix,marker,suffix', [
    ('', 'DIEU2. Thử nghiệm', 'Điều 1. Nội dung\n'),  # before the first article
    ('Chương I\n', 'DIEU2. Thử nghiệm', 'Điều 1. Nội dung\n'),  # skipped title slot
    ('Chương I\n', 'Mục 1. THỬ NGHIỆM', 'Điều 1. Nội dung\n'),  # swallowed section
    ('Điều 1. Nội dung\nLuật này được Quốc hội thông qua\n', 'DIEU2. Thử nghiệm', ''),
])
def test_allowlist_checks_beyond_active_article(prefix, marker, suffix):
    raw = (prefix + marker + '\n' + suffix).encode()
    db = store()
    row = db.stage(src(raw), raw)
    assert db.raw(row.raw_hash) == raw and row.errors == ('PARSE_INVALID',)
    assert db.state(row.receipt_id) == 'QUARANTINED' and row.provisions == ()
    with pytest.raises(ValueError, match='fixture review not allowed'):
        approve(db, row)
    assert db.publish().receipts == () and db.as_of(DAY1) == ()


# Intentionally no point in clause 1: a dropped clause 2 could silently steal a).
_PROBE_LINES = (
    'Chương I', 'QUY ĐỊNH CHUNG', 'Mục 1. NỘI DUNG',
    'Điều 1. Nội dung', '1. Quy định chung', '2. Quy định riêng', 'a) Nội dung thử nghiệm',
)
_PROBE_REJECTS = {
    'Cf': '\ufeff\u200b\u200d\u202e\u2060\u00ad',
    'Cc': '\x00\x08\x0b\x1f\x7f\x85',
    'Zs': '\u1680\u2002\u2007\u2009\u3000',
    'Zl': '\u2028',
    'Zp': '\u2029',
    'orphan-Mn': '\u0301\u034f\u035c\ufe0f',
    'other': '\ue000\u0378\ufdd0\u2074\u24b6\ufb01',
}


def _assert_parse_invalid(db, row):
    assert row.errors == ('PARSE_INVALID',) and row.provisions == ()
    assert db.state(row.receipt_id) == 'QUARANTINED'
    with pytest.raises(ValueError, match='fixture review not allowed'):
        approve(db, row)
    assert db.publish().receipts == () and db.as_of(DAY1) == ()


@pytest.mark.parametrize('prefix', [c for chars in _PROBE_REJECTS.values() for c in chars],
                         ids=lambda c: f'U+{ord(c):04X}')
@pytest.mark.parametrize('line_index', [5, 6], ids=['before-clause', 'before-point'])
def test_probe_quarantines_noncanonical_prefix(prefix, line_index):
    lines = list(_PROBE_LINES)
    lines[line_index] = prefix + lines[line_index]
    raw = ('\r\n'.join(lines) + '\r\n').encode()
    db = store()
    row = db.stage(src(raw), raw)
    assert db.raw(row.raw_hash) == raw and row.raw_hash == row.extracted_hash == sha256(raw)
    _assert_parse_invalid(db, row)


@pytest.mark.parametrize('placement', ['preamble', 'blank', 'after-cutoff', 'title-tail'])
def test_probe_checks_before_legacy_discards_characters(placement):
    text = '\n'.join(_PROBE_LINES) + '\n'
    if placement == 'preamble':
        text = '  \u034fVăn bản thử nghiệm\n' + text
    elif placement == 'blank':
        text = text.replace('\n2.', '\n\x1f\n2.')
    elif placement == 'after-cutoff':
        text += 'Luật này được Quốc hội thông qua\nChữ ký\u200b\n'
    else:
        text = text.replace('Nội dung\n', 'Nội dung\u1680\n')
    raw = text.encode()
    db = store()
    row = db.stage(src(raw), raw)
    assert db.raw(row.raw_hash) == raw
    _assert_parse_invalid(db, row)


@pytest.mark.parametrize('index,marker', [
    (5, 'Kho ản 2. Quy định riêng'),
    (5, 'K h o ả n 2. Quy định riêng'),
    (5, 'Kho\u200bản 2. Quy định riêng'),
    (5, 'Kho-ản 2. Quy định riêng'),
    (5, '*' * 18 + 'Kho ản 2. Quy định riêng'),  # keyword ends at skeleton-window edge
    (3, 'Đi ều 1. Nội dung'),
    (0, 'Ch ương I'),
    (2, 'M ục 1. NỘI DUNG'),
    (2, 'Ph ần I'),
    (6, 'Đi ểm a) Nội dung thử nghiệm'),
    (5, '2： Quy định riêng'),
])
def test_split_headings_are_unpublishable(index, marker):
    lines = list(_PROBE_LINES)
    lines[index] = marker
    raw = ('\r\n'.join(lines) + '\r\n').encode()
    db = store()
    row = db.stage(src(raw), raw)
    assert db.raw(row.raw_hash) == raw and row.raw_hash == row.extracted_hash == sha256(raw)
    _assert_parse_invalid(db, row)


@pytest.mark.parametrize('slot', ['chapter-title', 'after-cutoff', 'numbering-stop'])
def test_valid_heading_syntax_without_parser_node_is_unpublishable(slot):
    text = '\n'.join(_PROBE_LINES) + '\n'
    if slot == 'chapter-title':
        text = text.replace('QUY ĐỊNH CHUNG', '2. Mốc bị nuốt')
    elif slot == 'after-cutoff':
        text += 'Luật này được Quốc hội thông qua\n\nĐiều 2. Mốc bị bỏ qua\n'
    else:
        # Legacy stops at the repeated article, so the output has no tag for it.
        text += '\nĐiều 1. Mốc bị bỏ qua\n'
    raw = text.encode()
    db = store()
    row = db.stage(src(raw), raw)
    assert db.raw(row.raw_hash) == raw
    _assert_parse_invalid(db, row)


def test_probe_seeded_fuzz_preserves_canonical_tree_or_quarantines():
    def tree(provisions):
        return tuple((p.key, p.parent, p.level, p.heading, p.text, p.text_hash) for p in provisions)

    def stage(lines):
        # A real file BOM is consumed by the extractor, not by the line probe.
        extracted = ('\n'.join(lines) + '\n').encode()
        raw = b'\xef\xbb\xbf' + extracted
        db = store()
        row = db.stage(src(raw), raw)
        assert db.raw(row.raw_hash) == raw and row.raw_hash == sha256(raw)
        assert row.extracted_hash == sha256(extracted)
        return db, row

    clean_db, clean = stage(_PROBE_LINES)
    assert clean.errors == ()
    approve(clean_db, clean)
    assert clean_db.publish().receipts == (clean.receipt_id,)
    canonical = tree(clean.provisions)
    assert tuple((key, parent) for key, parent, *_ in canonical) == (
        ('fixture-law-d1', None), ('fixture-law-d1-k1', 'fixture-law-d1'),
        ('fixture-law-d1-k2', 'fixture-law-d1'), ('fixture-law-d1-k2-a', 'fixture-law-d1-k2'),
    )

    # Legacy has no literal Phần/Khoản/Điểm introducers. Exercise them as extra
    # lines in a valid document, and exercise real clause/point enumerators too.
    markers = (
        (2, 'Phần I', '', True), (0, 'Chương I', '', False), (2, 'Mục 1.', ' NỘI DUNG', False),
        (3, 'Điều 1.', ' Nội dung', False), (5, 'Khoản 2.', ' Quy định riêng', True),
        (6, 'Điểm a)', ' Nội dung thử nghiệm', True), (5, '2.', ' Quy định riêng', False),
        (6, 'a)', ' Nội dung thử nghiệm', False),
    )
    seed, rounds = 6012026, 260
    rng = random.Random(seed)
    punctuation = '!?-—_*:()[]{}.,/\\@#%～。；）［«»'
    counts = Counter()
    exercised = Counter()
    categories = (*_PROBE_REJECTS, 'punctuation', 'tab', 'mixed')
    for index, marker, body, extra in markers:
        for i in range(rounds):
            lines = list(_PROBE_LINES)
            category = categories[i % len(categories)]
            # Keep the normative payload fixed; mutate only the marker and its
            # left margin. In a point, text immediately after ')' is payload.
            positions = range(len(marker) + (not marker.endswith(')')))
            if category == 'tab':
                offset, injected = (0 if marker != 'Chương I' else 6), '\t'
            elif category == 'punctuation':
                offset = rng.choice(positions)
                injected = ''.join(rng.choices(punctuation, k=rng.randint(1, 18)))
            elif category == 'mixed':
                offset = rng.choice(positions)
                injected = rng.choice(punctuation) + rng.choice(_PROBE_REJECTS['Cf'])
            else:
                # Insert orphan Mn at the left margin, with no base.
                offset = rng.choice(positions) if category != 'orphan-Mn' else 0
                injected = rng.choice(_PROBE_REJECTS[category])
            mutated = marker[:offset] + injected + marker[offset:] + body
            if extra:
                lines.insert(index, mutated)
            else:
                lines[index] = mutated
            db, row = stage(lines)
            context = (marker, ascii(injected), offset)
            if category in _PROBE_REJECTS or category == 'mixed':
                assert row.errors == ('PARSE_INVALID',), context
            if row.errors:
                _assert_parse_invalid(db, row)
                counts['quarantined'] += 1
            else:
                assert tree(row.provisions) == canonical, context
                approve(db, row)
                assert db.publish().receipts == (row.receipt_id,)
                assert set(tree(p for p, _ in db.as_of(DAY1))) == set(canonical)
                counts['canonical'] += 1
            exercised[category] += 1
    assert len(exercised) == 10 and set(exercised.values()) == {208}

    extended = Counter()
    for index, marker, body, extra in markers:
        for i in range(150):
            lines = list(_PROBE_LINES)
            keyword, _, label = marker.partition(' ')
            if label and i % 5 != 4:
                cut = rng.randrange(1, len(keyword))
                category, parts = (
                    ('space-split', ' \t'), ('zero-width-split', '\u200b\u200c\u200d\u2060'),
                    ('ocr-split', '-._·'), ('mixed-split', ' \u200b-'),
                )[i % 5]
                new = keyword[:cut] + ''.join(rng.choices(parts, k=rng.randint(1, 4)))
                new += keyword[cut:] + ' ' + label
            else:
                category = 'digit-punctuation-swap'
                new = marker.translate(str.maketrans({
                    '1': rng.choice('1１١7'), '2': rng.choice('2２٢7'),
                    'I': rng.choice('IⅠ1１'), '.': rng.choice('.．:：;。)'),
                    ')': rng.choice('))）.．:'),
                }))
            if extra:
                lines.insert(index, new + body)
            else:
                lines[index] = new + body
            db, row = stage(lines)
            assert db.publish().receipts == ()
            if category.endswith('-split'):
                assert row.errors == ('PARSE_INVALID',), (marker, new, category)
            if row.errors:
                _assert_parse_invalid(db, row)
                counts['quarantined'] += 1
            else:
                assert tree(row.provisions) == canonical, (marker, new, category)
                approve(db, row)
                assert db.publish().receipts == (row.receipt_id,)
                assert set(tree(p for p, _ in db.as_of(DAY1))) == set(canonical)
                counts['canonical'] += 1
            extended[category] += 1
    assert extended == {'space-split': 180, 'zero-width-split': 180, 'ocr-split': 180,
                        'mixed-split': 180, 'digit-punctuation-swap': 480}
    assert counts['canonical'] and counts['quarantined']
    assert counts.total() == len(markers) * (rounds + 150) >= 3000
    print(f'R01 fuzz seed={seed}: {counts.total()} cases; {counts["canonical"]} canonical; '
          f'{counts["quarantined"]} PARSE_INVALID and unpublishable; '
          f'extended={dict(extended)}')


@pytest.mark.parametrize('heading,canonical', [
    ('Điều 2. Nội dung mới', True),
    pytest.param('Đi\nều 2. Nội dung mới', False, id='r9-split-article'),
    pytest.param('Đềiu 2. Nội dung mới', False, id='r9-transposed-article'),
    pytest.param('Đi\nều\n2. Nội dung mới', False, id='r9-split-label-line'),
    ('Dỉều 2. Nội dung mới', False),  # exact after stripping diacritics
    ('Đỉiều 2. Nội dung mới', False),  # insertion
    ('Đlều 2. Nội dung mới', False),  # substitution (OCR l/i)
    ('Đều 2. Nội dung mới', False),  # deletion
    ('Đ i ề u 2. Nội dung mới', False),
    ('*' * 40 + 'Đl ều 2. Nội dung mới', False),
])
def test_dual_segmentation_article_keeps_parent_or_quarantines(heading, canonical):
    # Silently losing this heading leaves consecutively numbered clauses 1, 2
    # under Điều 1, so the legacy numbering validator alone cannot catch it.
    text = ('Điều 1. Nội dung\n' + heading
            + '\n1. Quy định chung\n2. Quy định riêng\na) Nội dung thử nghiệm\n')
    raw = text.encode('utf-8')
    db = store()
    row = db.stage(src(raw), raw)
    assert db.raw(row.raw_hash) == raw and row.extracted_hash == sha256(text.encode())
    if not canonical:
        _assert_parse_invalid(db, row)
        return
    assert db.publish().receipts == ()
    approve(db, row)
    assert db.publish().receipts == (row.receipt_id,)
    assert {p.key: p.parent for p, _ in db.as_of(DAY1)} == {
        'fixture-law-d1': None, 'fixture-law-d2': None,
        'fixture-law-d2-k1': 'fixture-law-d2', 'fixture-law-d2-k2': 'fixture-law-d2',
        'fixture-law-d2-k2-a': 'fixture-law-d2-k2',
    }


@pytest.mark.parametrize('heading', ['Khoan 2.', 'Kho an 2.', 'Kboản 2.', 'Khoa 2.'])
def test_dual_segmentation_flags_extra_clause(heading):
    raw = (f'Điều 1. Nội dung\n1. Quy định chung\n{heading} Quy định riêng\n'
           'a) Nội dung thử nghiệm\n').encode()
    db = store()
    _assert_parse_invalid(db, db.stage(src(raw), raw))


@pytest.mark.parametrize('level', ['article', 'clause'])
def test_dual_segmentation_flags_detector_omission(monkeypatch, level):
    detect = ingestion._candidate_levels
    monkeypatch.setattr(ingestion, '_candidate_levels', lambda line: detect(line) - {level})
    db = store()
    _assert_parse_invalid(db, db.stage(src(), V1))


@pytest.mark.parametrize('invalid', [False, True], ids=['changed-tree', 'invalid-reparse'])
def test_reparse_voids_tree_approval_and_fences_published_mirrors(monkeypatch, invalid):
    db = store()
    source, mirror = src(), src(ref='fixture:mirror')
    first, alias = db.stage(source, V1), db.stage(mirror, V1)
    approve(db, first)
    approve(db, alias)
    old_snapshot = db.publish()
    assert first.tree_hash == alias.tree_hash and len(first.tree_hash) == 64
    assert db.stage(source, V1) is first and db.publish() is old_snapshot

    parse = ingestion._parse

    def reparse(doc_id, text):
        if invalid:
            raise ValueError('invalid after reparse')
        tree = parse(doc_id, text)
        tree[0]['clauses'][0]['points'][0]['text'] += ' Bổ sung.'
        return tree

    with monkeypatch.context() as patch:
        patch.setattr(ingestion, '_parse', reparse)
        changed = db.stage(source, V1)
        assert (changed.raw_hash, changed.extracted_hash) == (first.raw_hash, first.extracted_hash)
        assert changed.tree_hash != first.tree_hash and changed.revision_id != first.revision_id
        for retired in (first, alias):
            assert db.issues(retired.receipt_id) == ('STALE_PARSE',)
            with pytest.raises(ValueError, match='fixture review not allowed'):
                approve(db, retired)
        assert db.as_of(DAY1) == () and db.publish().receipts == ()
        with pytest.raises(ValueError, match='snapshot no longer eligible'):
            db.rollback(old_snapshot.snapshot_id)
        if invalid:
            _assert_parse_invalid(db, changed)
        else:
            assert db.state(changed.receipt_id) == 'PENDING_REVIEW'
            with pytest.raises(ValueError, match='review must match'):
                db.review(changed.receipt_id, 'fixture-expert', approve=True,
                          raw_hash=first.raw_hash, tree_hash=first.tree_hash)
            assert db.publish().receipts == ()
            approve(db, changed)
            assert db.as_of(DAY1) == ()
            assert db.publish().receipts == (changed.receipt_id,)
            assert {s for _, sources in db.as_of(DAY1) for s in sources} == {changed}
    # Reverting to the original bytes/tree does not resurrect old approvals.
    for original in (first, alias):
        assert db.stage(original.source, V1) is original
        assert db.state(original.receipt_id) == 'PENDING_REVIEW'
    assert db.as_of(DAY1) == () and db.publish().receipts == ()
    approve(db, first)
    assert db.publish().receipts == (first.receipt_id,)


@pytest.mark.parametrize('text', [
    pytest.param('Điều 2. Mở đầu', id='article-missing-first'),
    pytest.param('Điều 1. Mở đầu\nĐiều 3. Tiếp theo', id='article-gap'),
    pytest.param('Điều 1. Mở đầu\nĐiều 1. Lặp', id='article-duplicate'),
    pytest.param('Điều 1. Mở đầu\nĐiều 2. Tiếp theo\nĐiều 1. Lùi', id='article-reversal'),
    pytest.param('Điều 1. Mở đầu\n(được bãi bỏ)\nĐiều 3. Tiếp theo', id='unattributed-repeal'),
    pytest.param('Điều 1. Mở đầu\n2. Thiếu khoản đầu', id='clause-missing-first'),
    pytest.param('Điều 1. Mở đầu\n1. Một\n3. Ba', id='clause-gap'),
    pytest.param('Điều 1. Mở đầu\n1. Một\n1. Lặp', id='clause-duplicate'),
    pytest.param('Điều 1. Mở đầu\n1. Một\n2. Hai\n1. Lùi', id='clause-reversal'),
    pytest.param('Điều 1. Mở đầu\n1. Một\nb) Thiếu điểm đầu', id='point-missing-first'),
    pytest.param('Điều 1. Mở đầu\n1. Một\na) Một\nc) Ba', id='point-gap'),
    pytest.param('Điều 1. Mở đầu\n1. Một\na) Một\na) Lặp', id='point-duplicate'),
    pytest.param('Điều 1. Mở đầu\n1. Một\na) Một\nb) Hai\na) Lùi', id='point-reversal'),
    pytest.param('Điều 1. Mở đầu\n1. Một\na) Một\nb) Hai\nc) Ba\nd) Bốn\ne) Thiếu đ', id='point-dd-gap'),
    pytest.param('Chương II\nQUY ĐỊNH\nĐiều 1. Mở đầu', id='chapter-missing-first'),
    pytest.param('Chương I\nQUY ĐỊNH\nĐiều 1. Mở đầu\nChương III\nQUY ĐỊNH\nĐiều 2. Sau', id='chapter-gap'),
    pytest.param('Chương I\nQUY ĐỊNH\nĐiều 1. Mở đầu\nChương I\nQUY ĐỊNH\nĐiều 2. Sau', id='chapter-duplicate'),
    pytest.param('Chương I\nQUY ĐỊNH\nChương II\nQUY ĐỊNH\nChương I\nQUY ĐỊNH\nĐiều 1. Mở đầu', id='chapter-reversal'),
    pytest.param('Mục 2. QUY ĐỊNH\nĐiều 1. Mở đầu', id='section-missing-first'),
    pytest.param('Mục 1. QUY ĐỊNH\nĐiều 1. Mở đầu\nMục 3. QUY ĐỊNH\nĐiều 2. Sau', id='section-gap'),
    pytest.param('Mục 1. QUY ĐỊNH\nĐiều 1. Mở đầu\nMục 1. QUY ĐỊNH\nĐiều 2. Sau', id='section-duplicate'),
    pytest.param('Mục 1. QUY ĐỊNH\nMục 2. QUY ĐỊNH\nMục 1. QUY ĐỊNH\nĐiều 1. Mở đầu', id='section-reversal'),
    pytest.param('Chương 1\nQUY ĐỊNH\nChương 3\nQUY ĐỊNH\nĐiều 1. Mở đầu', id='arabic-chapter-gap'),
    pytest.param('Mục I. QUY ĐỊNH\nMục III. QUY ĐỊNH\nĐiều 1. Mở đầu', id='roman-section-gap'),
])
def test_numbering_invariant_rejects_invalid_sequence(text):
    with pytest.raises(ValueError, match='numbering is not contiguous'):
        ingestion._verify_numbering(text)
    raw = text.encode()
    db = store()
    bad = db.stage(src(raw), raw)
    assert db.raw(bad.raw_hash) == raw
    _assert_parse_invalid(db, bad)


@pytest.mark.parametrize('text', [
    pytest.param('Điều 1. Thông tin Điều 2. Nội dung mới\n1. Nội dung trước', id='embedded-article'),
    pytest.param('Điều 1. Quy định Đềiu 2. Nội dung mới\n1. Nội dung trước', id='embedded-transpose'),
    pytest.param('Điều 1. Quy định Đi\nều 2. Nội dung mới\n1. Nội dung trước', id='embedded-split'),
    pytest.param('Điều 1. Quy định DIEU2． Nội dung mới\n1. Nội dung trước', id='embedded-folded'),
    pytest.param('Điều 1. Quy định\n1. Một 2. Hai\na) Điểm', id='embedded-clause'),
    pytest.param('Điều 1. Quy định\n1. Một 2.Hai\na) Điểm', id='embedded-tight-clause'),
    pytest.param('Điều 1. Quy định\n1. Một\na) Một b) Hai', id='embedded-point'),
    pytest.param('Điều 1. Quy định\n1. Một\na) Một\nb) Hai\nc) Ba\nd) Bốn đ) Năm', id='embedded-point-dd'),
    pytest.param('Chương I\nQUY ĐỊNH\nĐiều 1. Quy định Chương II\nQUY ĐỊNH', id='embedded-chapter'),
    pytest.param('Mục 1. QUY ĐỊNH\nĐiều 1. Quy định Mục 2. Quy định riêng', id='embedded-section'),
])
def test_numbering_invariant_rejects_embedded_next_heading(text):
    with pytest.raises(ValueError, match='embedded next-number'):
        ingestion._verify_numbering(text)
    raw = text.encode()
    db = store()
    bad = db.stage(src(raw), raw)
    assert db.raw(bad.raw_hash) == raw
    _assert_parse_invalid(db, bad)


def test_numbering_preserves_numbered_repeal_and_prose_citations():
    raw = ('Điều 1. Mở đầu theo Điều 2 của văn bản thử nghiệm\n'
           '1. Một\nĐiều 2. (được bãi bỏ)\nĐiều 3. Tiếp theo\n'
           '1. Nội dung mới\n2. Nội dung sau\na) Một\nb) Hai\nc) Ba\nd) Bốn\nđ) Năm\ne) Sáu\n').encode()
    db = store()
    row = db.stage(src(raw), raw)
    assert db.raw(row.raw_hash) == raw and row.errors == ()
    approve(db, row)
    assert db.publish().receipts == (row.receipt_id,)
    rows = {p.key: p for p, _ in db.as_of(DAY1)}
    assert rows['fixture-law-d2'].heading == '(được bãi bỏ)'
    assert rows['fixture-law-d3-k2-e'].parent == 'fixture-law-d3-k2'


_R10_CONTROL = ('Điều 1. Nội dung\n1. Nội dung trước\nNội dung mở đầu.\n'
                'Điều 2. Nội dung mới\n1. Nội dung sau\na) Mẫu thử nghiệm\n')
_R10_LAYOUT = 'Nội dung mở đầu.\nĐiều 2. Nội dung mới'
_R10_REPORTED = 'Nội dung mở đầu. Đlều 2. Nội dung mới'


_R10_VARIANTS = [
    ('clean', _R10_LAYOUT, '1.', True),
    ('clean-no-prior-clause', _R10_LAYOUT, '1.', False),
    ('reported-duplicate', _R10_REPORTED, '1.', True),
    ('reported-no-prior-clause', _R10_REPORTED, '1.', False),
    ('reported-renumbered-tail', _R10_REPORTED, '2.', True),
    ('line-start-l', 'Đlều 2. Nội dung mới', '1.', False),
    ('line-start-padded', '*** Đlề u 2. Nội dung mới', '1.', False),
    ('line-start-tight', 'Điều2.Nội dung mới', '1.', False),
    ('embedded-exact', 'Nội dung mở đầu. Điều 2. Nội dung mới', '1.', False),
    ('embedded-semicolon', 'Nội dung mở đầu; Dlều 2. Nội dung mới', '1.', False),
    ('embedded-colon', 'Nội dung mở đầu: D1ều 2. Nội dung mới', '1.', False),
    ('embedded-bang', 'Nội dung mở đầu! Díêu 2. Nội dung mới', '1.', False),
    ('embedded-question', 'Nội dung mở đầu? Đlều 2. Nội dung mới', '1.', False),
    ('embedded-transpose', 'Nội dung mở đầu. Đềiu 2. Nội dung mới', '1.', False),
    ('embedded-delete', 'Nội dung mở đầu. Đều 2. Nội dung mới', '1.', False),
    ('embedded-insert', 'Nội dung mở đầu. Đixều 2. Nội dung mới', '1.', False),
    ('embedded-substitute', 'Nội dung mở đầu. D1xù 2. Nội dung mới', '1.', False),
    ('embedded-confusable-plus-edit', 'Nội dung mở đầu. D1èuX 2. Nội dung mới', '1.', False),
    ('embedded-no-space', 'Nội dung mở đầu.Đlều2.Nội dung mới', '1.', False),
    ('embedded-internal-gaps', 'Nội dung mở đầu: Đ.l/ề u 2. Nội dung mới', '1.', False),
    ('embedded-decorated', 'Nội dung mở đầu! “Đlều 2. Nội dung mới', '1.', False),
    ('embedded-split', 'Nội dung mở đầu. Đl\nều 2. Nội dung mới', '1.', False),
    ('embedded-split-label', 'Nội dung mở đầu. Đl\nều\n2. Nội dung mới', '1.', True),
    ('line-start-split', 'Đi\nều 2. Nội dung mới', '1.', False),
    ('zero-width', 'Nội dung mở đầu. Đ\u200blều 2. Nội dung mới', '1.', False),
    ('full-width-label', 'Nội dung mở đầu． Đlều ２． Nội dung mới', '1.', False),
    ('full-width-keyword', 'Nội dung mở đầu. Ｄｌｅｕ２． Nội dung mới', '1.', False),
    ('mixed-ocr', 'Nội dung mở đầu? D-1-éu\n２．Nội dung mới', '1.', False),
    ('embedded-non-ascii-confusable', 'Nội dung mở đầu. Đіều 2. Nội dung mới', '1.', False),
    ('duplicate-article', 'Điều 1. Nội dung mới', '1.', True),
    ('skipped-article', 'Điều 3. Nội dung mới', '1.', True),
    ('skipped-clause', _R10_LAYOUT, '2.', True),
    ('embedded-repeated-article', 'Nội dung mở đầu. Đlều 1. Nội dung mới', '1.', False),
    ('embedded-skipped-article', 'Nội dung mở đầu. Đlều 3. Nội dung mới', '1.', False),
]


@pytest.mark.parametrize('strategy,boundary,clause,first_clause', _R10_VARIANTS,
                         ids=[case[0] for case in _R10_VARIANTS])
def test_r10_red_team(strategy, boundary, clause, first_clause):
    text = _R10_CONTROL.replace(_R10_LAYOUT, boundary)
    text = text.replace('1. Nội dung sau', f'{clause} Nội dung sau')
    if not first_clause:
        text = text.replace('1. Nội dung trước\n', '')
    raw = text.encode('utf-8')
    db = store()
    row = db.stage(src(raw), raw)
    assert db.raw(row.raw_hash) == raw and row.extracted_hash == sha256(text.encode())
    if not strategy.startswith('clean'):
        _assert_parse_invalid(db, row)
        outcome = 'PARSE_INVALID'
    else:
        assert db.publish().receipts == ()
        approve(db, row)
        assert db.publish().receipts == (row.receipt_id,)
        parents = {'fixture-law-d1': None, 'fixture-law-d2': None,
                   'fixture-law-d2-k1': 'fixture-law-d2',
                   'fixture-law-d2-k1-a': 'fixture-law-d2-k1'}
        if first_clause:
            parents['fixture-law-d1-k1'] = 'fixture-law-d1'
        assert {p.key: p.parent for p, _ in db.as_of(DAY1)} == parents
        outcome = 'canonical'
    print(f'R10 {strategy}: {outcome} | {text!r}')


@pytest.mark.parametrize('heading', ['Đlều 2.', 'D1ém b)', 'Khơxản 2.', 'Mực 2.',
                                    'Chuơng II:', 'Phần II.'])
def test_r10_embedded_fuzzy_keyword_levels(heading):
    text = f'Điều 1. Nội dung mở đầu. {heading} Nội dung mới'
    with pytest.raises(ValueError, match='embedded fuzzy heading'):
        ingestion._verify_numbering(text)
    raw = text.encode()
    db = store()
    _assert_parse_invalid(db, db.stage(src(raw), raw))


def test_r10_citation_without_heading_delimiter_keeps_parent():
    text = _R10_CONTROL.replace('Nội dung mở đầu.', 'Nội dung mở đầu theo Điều 2 của luật thử nghiệm.')
    raw = text.encode()
    db = store()
    row = db.stage(src(raw), raw)
    approve(db, row)
    assert db.publish().receipts == (row.receipt_id,)
    assert {p.key: p.parent for p, _ in db.as_of(DAY1) if p.level == 'clause'} == {
        'fixture-law-d1-k1': 'fixture-law-d1', 'fixture-law-d2-k1': 'fixture-law-d2',
    }


def test_r10_duplicate_clause_fences_report_without_fuzzy_detector(monkeypatch):
    # Isolate continuity: the old payload scan also sees an apparent 2.
    monkeypatch.setattr(ingestion, '_has_embedded_keyword_heading', lambda *_: False)
    monkeypatch.setattr(ingestion, '_has_split_or_lettered_keyword_heading', lambda *_: False)
    monkeypatch.setattr(ingestion, '_EMBEDDED_CLAUSE', ingestion.re.compile(r'(?!)'))
    text = _R10_CONTROL.replace(_R10_LAYOUT, _R10_REPORTED)
    with pytest.raises(ValueError, match='clause numbering is not contiguous at source line 4'):
        ingestion._verify_numbering(text)
    raw = text.encode()
    db = store()
    _assert_parse_invalid(db, db.stage(src(raw), raw))


@pytest.mark.parametrize('separator', [
    pytest.param('. ', id='period'), pytest.param(', ', id='comma'),
    pytest.param('; ', id='semicolon'), pytest.param(' ', id='no-punctuation'),
    pytest.param('', id='no-boundary'),
])
@pytest.mark.parametrize('marker', [
    pytest.param('Đlều 2.', id='reported-l'),
    pytest.param('Đlều 2', id='no-label-delimiter'),
    pytest.param('D1xù２', id='digit-confusable-and-edit'),
    pytest.param('Díêu 2', id='accent-confusable'),
    pytest.param('Ｄｌｅｕ２', id='compatibility'),
    pytest.param('ChuơngⅣ', id='roman-compatibility'),
])
def test_r11_red_team(separator, marker):
    # No earlier clause: continuity alone cannot catch mis-parenting to Điều 1.
    line = f'Nội dung mở đầu{separator}{marker} Nội dung mới'
    text = _R10_CONTROL.replace('1. Nội dung trước\n', '').replace(_R10_LAYOUT, line)
    assert ingestion._has_embedded_keyword_heading(line)
    raw = text.encode('utf-8')
    db = store()
    row = db.stage(src(raw), raw)
    assert db.raw(row.raw_hash) == raw and row.extracted_hash == sha256(text.encode())
    _assert_parse_invalid(db, row)
    print(f'R11 PARSE_INVALID: {line!r}')


@pytest.mark.parametrize('reference', [
    'theo Điều 36.', 'tại Điều 36', 'của Điều 36', 'quy định Điều 36',
    'Nội dung khoản 2 của Điều 36', 'theo Điều 2. Nội dung bổ sung.', 'Nội dung bổ sung.',
])
def test_r11_control_keeps_own_headings_and_literal_references(reference):
    text = _R10_CONTROL.replace('1. Nội dung trước\n', '').replace('Nội dung mở đầu.', reference)
    raw = text.encode('utf-8')
    db = store()
    row = db.stage(src(raw), raw)
    assert row.errors == () and db.publish().receipts == ()
    approve(db, row)
    assert db.publish().receipts == (row.receipt_id,)
    assert {p.key: p.parent for p, _ in db.as_of(DAY1)} == {
        'fixture-law-d1': None, 'fixture-law-d2': None,
        'fixture-law-d2-k1': 'fixture-law-d2', 'fixture-law-d2-k1-a': 'fixture-law-d2-k1',
    }
    print(f'R11 canonical parents: {reference!r}')


@pytest.mark.parametrize('line', [
    'Nội dung mở đầu, Đlều 2. Phạm vi mới',  # exact reported comma text
    'Điều 1. Nội dung, Đlều 2',  # only the own heading's span is exempt
    'Nội dung aPhầnI', 'Nội dung Mực 2', 'Nội dung Khơxản 2', 'Nội dung D1ém 2',
    'Nội dung điều 36', 'Nội dung Điều 36', 'theo Đlều 36', 'theo điều 36',
    'theo Điều ３６', 'theo Điê\u0300u 36', 'theo Điều\u00a036', 'theo, Điều 36',
    'theo Điều 36 và Đlều 2', 'theo Điều 36 Mục 2', 'khoản 2 của Đlều 36',
    'Nội dung theo Điều 36. Nội dung Điều 2', 'Nội dung Phạm vi',  # deliberate over-quarantine
])
def test_r11_scan_does_not_widen_literal_reference_exception(line):
    assert ingestion._has_embedded_keyword_heading(line)
    text = line + '\n1. Nội dung sau' if line.startswith('Điều 1.') else (
        _R10_CONTROL.replace('1. Nội dung trước\n', '').replace('Nội dung mở đầu.', line))
    raw = text.encode()
    db = store()
    _assert_parse_invalid(db, db.stage(src(raw), raw))
    print(f'R11 fail-closed boundary: {line!r}')


def _r12_cross_line_cases():
    for separator, name in [(', ', 'reported-comma'), (' ', 'reported-no-punctuation')]:
        yield pytest.param(f'Nội dung mở đầu{separator}Đl\nều 2. Nội dung mới', id=name)
    # Split at every internal Unicode character boundary of each keyword;
    # equal-length OCR variants keep those same splits. Cover two/three lines.
    for name, word, label in [('article', 'Đlều', '2.'), ('clause', 'Khơản', '2.'),
                              ('point', 'D1ểm', 'b)'), ('chapter', 'Chuơng', 'II:'),
                              ('section', 'Mực', '2.')]:
        for pos in range(1, len(word)):
            left, right = word[:pos], word[pos:]
            yield pytest.param(f'Mẫu {left}\n{right} {label} Nội dung mới',
                               id=f'{name}-{pos}-pair')
            yield pytest.param(f'Mẫu {left}\n{right}\n{label} Nội dung mới',
                               id=f'{name}-{pos}-triple')
    yield pytest.param('Đ\nl\nều 2. Nội dung mới', id='two-keyword-cuts')
    yield pytest.param('Mẫu D1\r\nxù 2 Nội dung mới', id='crlf-edit-no-delimiter')
    yield pytest.param('Mẫu D-1\réu 2 Nội dung mới', id='cr-edit-no-delimiter')
    yield pytest.param('Mẫu Chư\nơng 2 Nội dung mới', id='chapter-decimal-no-delimiter')
    yield pytest.param('Mẫu D1\nểm 2 Nội dung mới', id='point-decimal-no-delimiter')
    yield pytest.param('Mẫu Đl\nều 1\n2. Nội dung mới', id='keyword-and-ordinal-cuts')
    yield pytest.param('Chu\nơng', id='line-start-keyword-without-label')
    yield pytest.param('1\n. Nội dung mới', id='line-start-number-delimiter')
    yield pytest.param('a\n) Nội dung mới', id='line-start-letter-delimiter')
    yield pytest.param('Mẫu 2\n) Nội dung mới', id='embedded-ordinal-delimiter')


@pytest.mark.parametrize('boundary', list(_r12_cross_line_cases()))
def test_r12_cross_line_is_unpublishable(boundary):
    with pytest.raises(ValueError, match='cross-line heading'):
        ingestion._verify_cross_line_headings(ingestion._physical_lines(boundary))
    text = _R10_CONTROL.replace('1. Nội dung trước\n', '').replace(_R10_LAYOUT, boundary)
    raw = text.encode('utf-8')
    db = store()
    row = db.stage(src(raw), raw)
    assert row.raw_hash == sha256(raw) and db.raw(row.raw_hash) == raw
    assert row.extracted_hash == sha256(text.encode('utf-8'))
    _assert_parse_invalid(db, row)
    print(f'R12 PARSE_INVALID: {boundary!r}')


def test_r12_clean_control_preserves_canonical_parents():
    text = _R10_CONTROL.replace('1. Nội dung trước\n', '')
    # A blank physical line adds no evidence to a complete marker below it.
    ingestion._verify_cross_line_headings(['   ', '1. Nội dung sau', 'a) Mẫu thử nghiệm'])
    raw = text.encode('utf-8')
    db = store()
    row = db.stage(src(raw), raw)
    assert row.raw_hash == sha256(raw) and db.raw(row.raw_hash) == raw
    assert row.extracted_hash == sha256(text.encode('utf-8'))
    assert row.errors == () and db.publish().receipts == ()
    approve(db, row)
    assert db.publish().receipts == (row.receipt_id,)
    assert {p.key: p.parent for p, _ in db.as_of(DAY1)} == {
        'fixture-law-d1': None, 'fixture-law-d2': None,
        'fixture-law-d2-k1': 'fixture-law-d2', 'fixture-law-d2-k1-a': 'fixture-law-d2-k1',
    }
    print('R12 clean: canonical parentage')


@pytest.mark.parametrize('raw_digest,tree_digest', [
    (None, None), ('original', None), (None, 'tree'),
    ('wrong', 'tree'), ('original', 'wrong'),
])
def test_approval_requires_reviewed_original_and_tree(raw_digest, tree_digest):
    db = store()
    row = db.stage(src(), V1)
    digests = {None: None, 'original': row.raw_hash, 'tree': row.tree_hash, 'wrong': '0' * 64}
    with pytest.raises(ValueError, match='review must match'):
        db.review(row.receipt_id, 'fixture-expert', approve=True,
                  raw_hash=digests[raw_digest], tree_hash=digests[tree_digest])
    assert db.state(row.receipt_id) == 'PENDING_REVIEW'
    assert db.publish().receipts == () and db.as_of(DAY1) == ()
    approve(db, row)
    assert db.publish().receipts == (row.receipt_id,)


@pytest.mark.parametrize('origin,media,with_extractor,reason', [
    ('ocr', 'application/pdf', True, 'OCR_OUT_OF_SCOPE'),
    ('ocr', 'text/plain', False, 'OCR_OUT_OF_SCOPE'),
    ('born-digital', 'text/plain', True, 'OCR_OUT_OF_SCOPE'),
    ('born-digital', 'application/pdf', False, 'UNSUPPORTED_SOURCE_FORMAT'),
    (None, 'text/plain', False, 'UNVERIFIED_SOURCE_ORIGIN'),
])
@pytest.mark.parametrize('text_kind', ['clean', 'r12-split-blank-lines'])
def test_out_of_scope_input_is_quarantined_before_extraction(
    origin, media, with_extractor, reason, text_kind, monkeypatch,
):
    text = _R10_CONTROL.replace('1. Nội dung trước\n', '')
    if text_kind == 'r12-split-blank-lines':
        text = text.replace(_R10_LAYOUT, 'Nội dung mở đầu, Đl\n\n\nều 2. Nội dung mới')
    raw = b'%PDF synthetic fixture' if media == 'application/pdf' else text.encode()
    source = replace(src(raw), media=media, origin=origin)

    def unexpected_call(*args):
        pytest.fail('quarantined input must not be extracted or parsed')

    monkeypatch.setattr(ingestion, '_parse', unexpected_call)
    db = store()
    row = db.stage(source, raw, fixture_extract=unexpected_call if with_extractor else None)
    assert db.raw(row.raw_hash) == raw and row.errors == (reason,)
    assert row.extractor == 'none' and row.extracted_hash is None
    assert row.tree_hash is None and row.provisions == ()
    assert db.state(row.receipt_id) == 'QUARANTINED'
    with pytest.raises(ValueError, match='fixture review not allowed'):
        approve(db, row)
    assert db.publish().receipts == () and db.as_of(DAY1) == ()
