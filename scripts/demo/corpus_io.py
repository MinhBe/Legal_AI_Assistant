"""Đọc snapshot V7 và phân giải định danh, không đoán đầu mút."""
import json
import unicodedata


def normalize(value):
    return ' '.join(unicodedata.normalize('NFC', '' if value is None else str(value)).split())


def values(record, *fields):
    for key in fields:
        value = record.get(key)
        for item in value if isinstance(value, list) else [value]:
            if isinstance(item, (str, int)) and normalize(item):
                yield normalize(item)


def refs(row, *fields):
    return {target for ref in row.get('normalized_references', [])
            if ref['field'] in fields and ref['status'] == 'RESOLVED'
            for target in ref['target_canonical_ids']}


def aliases(row, *fields):
    return {row['canonical_id'], *values(row, 'original_record_id'),
            *values(row['record'], 'record_id', *fields),
            *(alias for origin in row.get('origin_rows', [])
              for alias in values(origin['original'], 'record_id', *fields))}


def jsonl(path):
    with path.open(encoding='utf-8') as stream:
        yield from (json.loads(line) for line in stream if line.strip())


def write_jsonl(path, rows):
    with path.open('w', encoding='utf-8') as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + '\n')
