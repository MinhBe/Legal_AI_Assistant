"""Gắn metadata thời gian từ V7, giữ unknown khi thiếu hoặc mâu thuẫn."""
import json
import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

if __package__:
    from .corpus_io import aliases, jsonl, refs, values
else:
    from corpus_io import aliases, jsonl, refs, values

FROM = ('from_id', 'from_record_id', 'from_provision_id', 'from_document_id', 'from_version_id',
        'from_document_version_id', 'subject_id')
TO = ('to_id', 'to_record_id', 'to_provision_id', 'to_document_id', 'document_target_id',
      'to_version_id', 'to_document_version_id', 'object_id')
SCOPE = ('scope', 'target_scope', 'relationship_scope', 'relation_scope')
FULL = {'DOCUMENT', 'WHOLE_DOCUMENT', 'ENTIRE_DOCUMENT', 'DOCUMENT_LEVEL_ONLY', 'FULL', 'FULL_DOCUMENT',
        'VERSION', 'PROVISION'}
CURRENT = {'CURRENT', 'IN_FORCE', 'IN_FORCE_OBSERVED', 'IN_FORCE_SCOPED'}


def day(value):
    if isinstance(value, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    return None


def one(items):
    options = set(items) - {None}
    return next(iter(options)) if len(options) == 1 else None


def end(record):
    value = day(record.get('effective_to'))
    if not value:
        return None
    meaning = ' '.join(values(record, 'effective_to_semantics', 'interval_semantics', 'interval_convention')).upper()
    exclusive = (re.search(r'\bEXCLUSIVE\b', meaning.replace('_', ' '))
                 or any(record.get(k) is True for k in ('effective_to_exclusive', 'end_exclusive')))
    inclusive = (re.search(r'\bINCLUSIVE\b', meaning.replace('_', ' '))
                 or any(record.get(k) is True for k in ('effective_to_inclusive', 'end_inclusive')))
    if bool(exclusive) == bool(inclusive):
        return None
    return value + timedelta(days=1) if inclusive and value < date.max else value if exclusive else None


class TemporalEvidence:
    def __init__(self, directory, repo_input):
        self.records, self.version_docs = {}, {}
        self.starts, self.ends, self.replacements = {}, {}, defaultdict(set)
        self.as_of = datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).date()
        by_alias, by_doc, by_number = (defaultdict(set) for _ in range(3))
        numbers, self.doc_starts = {}, {}
        for table in ('CANONICAL_DOCUMENTS', 'LEGAL_VERSIONS', 'LEGAL_PROVISIONS'):
            for row in jsonl(repo_input(directory / f'{table}.jsonl')):
                ident, record = row['canonical_id'], row['record']
                self.records[ident] = record
                self.starts[ident] = day(record.get('effective_from'))
                self.ends[ident] = end(record)
                fields = {'CANONICAL_DOCUMENTS': ('document_id',),
                          'LEGAL_VERSIONS': ('document_version_id', 'version_id'),
                          'LEGAL_PROVISIONS': ('provision_id', 'canonical_provision_id')}[table]
                for alias in aliases(row, *fields):
                    by_alias[alias].add(ident)
                if table == 'CANONICAL_DOCUMENTS' and (number := one(values(record, 'document_number'))):
                    numbers[ident] = number.casefold()
                    by_number[numbers[ident]].add(ident)
                if table == 'LEGAL_VERSIONS' and (doc := row.get('document_id')):
                    by_doc[doc].add(ident)
                    self.version_docs[ident] = doc
        findings_path = repo_input(directory / 'OFFICIAL_TEMPORAL_FINDINGS.json')
        if findings_path.exists():
            findings = json.loads(findings_path.read_text(encoding='utf-8'))
            official_number = findings.get('document_number')
            official_date = day(findings.get('official_effective_date'))
            if official_number and official_date:
                for ident, record in self.records.items():
                    if record.get('document_number') == official_number and ident.startswith('LAWVN-V7-DOC-'):
                        self.doc_starts[ident] = official_date
        for doc, versions in by_doc.items():
            starts = [self.starts[v] for v in versions]
            if all(starts) and (point := one(starts)):
                self.starts[doc] = self.starts.get(doc) or point
        for row in jsonl(repo_input(directory / 'LEGAL_RELATIONSHIPS.jsonl')):
            record = row['record']
            if not {'REPEALS', 'REPLACES'}.intersection(values(record, 'relationship_type', 'relation_type',
                                                               'relation', 'legal_relation')):
                continue
            scope = {value.upper().replace(' ', '_') for value in values(record, *SCOPE)}
            if scope - FULL or record.get('effective_to') or record.get('applicable_to'):
                continue
            def endpoint(entry, fields):
                resolved = refs(entry, *fields) & self.records.keys()
                return one(resolved or (ident for a in values(entry['record'], *fields) for ident in by_alias[a]))
            src, dst = endpoint(row, FROM), endpoint(row, TO)
            if not src or not dst or src == dst:
                continue
            point = one(day(v) for v in values(record, 'effective_from', 'applicable_from'))
            if not point and not list(values(record, 'effective_from', 'applicable_from')):
                # Đối chiếu ngày kết thúc tường minh với ngày bắt đầu văn bản thay thế.
                candidates = {self.ends.get(dst), *(self.ends[v] for v in by_doc[dst])}
                source_starts = {self.doc_starts.get(src) or self.starts.get(src),
                                 *(self.starts[v] for v in by_doc[src])}
                point = one(source_starts & candidates)
            if point:
                successor = self.version_docs.get(src, src)
                successor = min(by_number.get(numbers.get(successor)) or [successor])
                for target in by_number.get(numbers.get(dst)) or [dst]:
                    self.replacements[target].add((point, successor))

    def metadata(self, doc, record=None, version=None, provisions=()):
        start = self.doc_starts.get(doc) or next((p for p in (
            day((record or {}).get('effective_from')), self.starts.get(version), self.starts.get(doc)) if p), None)
        relations = set().union(*(self.replacements.get(k, ()) for k in (doc, version, *provisions)))
        explicit = end(record or {}) or self.ends.get(version) or self.ends.get(doc)
        candidates = {moment for moment, _ in relations}
        until = one([explicit, *candidates])
        successor = one(target for moment, target in relations if moment == until)
        observed = one(day(v) for r in (record or {}, self.records.get(version or doc, {}))
                       if r.get('legal_status') in CURRENT for v in values(r, 'as_of', 'as_of_date', 'verified_as_of'))
        if (start and until and start >= until) or len(candidates | ({explicit} if explicit else set())) > 1:
            start = until = observed = successor = None
        status = ('superseded' if until and until <= self.as_of else
                  'current' if start and start <= self.as_of and (until or observed and self.as_of <= observed)
                  else 'unknown')
        return {'effective_status': status, 'effective_from': start.isoformat() if start else None,
                'effective_until': until.isoformat() if until else None, 'superseded_by': successor,
                'observed_current_on': observed.isoformat() if observed else None}
