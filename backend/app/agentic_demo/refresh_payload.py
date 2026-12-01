"""Cập nhật metadata staging, giữ nguyên text, ID, manifest và vector."""
import json

from .retriever import COLLECTION


def metadata(row):
    return {key: value for key, value in row.items() if key != 'text'}


def corpus_by_id(chunks):
    expected = {row['chunk_id']: row for row in chunks}
    if not expected or len(expected) != len(chunks) or any('effective_status' not in row for row in chunks):
        raise RuntimeError('Corpus thiếu metadata hiệu lực, rỗng hoặc trùng ID; hãy build lại.')
    return expected


def refresh_qdrant(client, chunks, collection=COLLECTION):
    from qdrant_client.models import SetPayload, SetPayloadOperation

    expected = corpus_by_id(chunks)
    verified = set()
    offset = None
    while True:
        points, offset = client.scroll(collection, offset=offset, limit=256,
                                       with_payload=['page_content'], with_vectors=False)
        for point in points:
            key = str(point.id)
            if key not in expected or (point.payload or {}).get('page_content') != expected[key]['text']:
                raise RuntimeError('ID/text Qdrant khác corpus; không cập nhật payload.')
            verified.add(key)
        if offset is None:
            break
    if verified != expected.keys():
        raise RuntimeError('Qdrant thiếu ID; không cập nhật payload.')
    for start in range(0, len(chunks), 128):
        client.batch_update_points(collection, [SetPayloadOperation(set_payload=SetPayload(
            points=[row['chunk_id']], payload={'metadata': metadata(row)})) for row in chunks[start:start+128]],
            wait=True)
    return len(expected)


def refresh_pg(connection, chunks):
    expected = corpus_by_id(chunks)
    with connection.transaction(), connection.cursor() as cur:
        cur.execute('SELECT pg_advisory_xact_lock(856928122)')
        cur.execute('SELECT chunk_id, text FROM agentic_demo.chunks FOR UPDATE')
        original = {str(cid): text for cid, text in cur.fetchall()}
        if original != {key: row['text'] for key, row in expected.items()}:
            raise RuntimeError('ID/text pgvector khác corpus; không cập nhật payload.')
        cur.executemany('''UPDATE agentic_demo.chunks SET doc_id=%s, provision_ref=%s, payload=%s::jsonb
                          WHERE chunk_id=%s''', [(row['doc_id'], row['provision_ref'],
                                                  json.dumps(metadata(row), ensure_ascii=False), key)
                                                 for key, row in expected.items()])
    return len(expected)
