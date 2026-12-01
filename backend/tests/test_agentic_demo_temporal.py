"""Kiểm tra chính sách ngày và nguồn trích dẫn trên dữ liệu giả."""
from contextlib import closing
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from app.agentic_demo.generation import verify
from app.agentic_demo.refresh_payload import refresh_pg, refresh_qdrant
from app.agentic_demo.retriever import HybridRetriever
from app.agentic_demo.temporal import status_at
from qdrant_client import QdrantClient, models


def test_status_has_no_invented_end():
    assert status_at({'effective_from': '2021-01-01'}, date(2022, 1, 1)) == 'unknown'
    bounded = {'effective_from': '2013-05-01', 'effective_until': '2021-01-01'}
    assert status_at(bounded, date(2020, 12, 31)) == 'current'
    assert status_at(bounded, date(2021, 1, 1)) == 'superseded'


def test_temporal_modes(monkeypatch):
    def chunk(key, start, end=None):
        source = {'doc_id': key, 'doc_title': key, 'provision_ref': key,
                  'effective_from': start, 'effective_until': end, 'superseded_by': None}
        return {**source, 'chunk_id': key, 'sources': [source], 'text': 'thử việc tối đa', 'quality_status': 'staging'}

    rows = [chunk('27', '2013-05-01', '2021-01-01'), chunk('25', '2021-01-01')]
    monkeypatch.delenv('TEMPORAL_MODE', raising=False)
    retriever = HybridRetriever(rows)
    def search(q):
        return retriever.search(q, mode='bm25')
    assert [hit['chunk_id'] for hit in search('thử việc')] == ['25']
    assert [hit['chunk_id'] for hit in search('thử việc năm 2015')] == ['27']
    monkeypatch.setenv('TEMPORAL_MODE', 'all')
    assert {hit['chunk_id'] for hit in search('thử việc')} == {'25', '27'}
    monkeypatch.setenv('TEMPORAL_MODE', 'as_of:2021-01-01')
    assert [hit['chunk_id'] for hit in search('thử việc')] == ['25']
    monkeypatch.setenv('TEMPORAL_MODE', 'as_of:2021-02-30')
    with pytest.raises(ValueError, match='TEMPORAL_MODE'):
        search('thử việc')


def test_duplicate_source_reselects_citation():
    stale = {'doc_id': 'old', 'provision_ref': 'Điều 27', 'doc_title': '2012',
             'effective_until': '2021-01-01'}
    newer = {'doc_id': 'new', 'provision_ref': 'Điều 25', 'doc_title': '2019', 'effective_from': '2021-01-01'}
    chunk = {**stale, 'chunk_id': 'same', 'text': 'thử việc', 'quality_status': 'staging', 'sources': [stale, newer]}
    retriever = HybridRetriever([chunk])
    hit, = retriever.search('thử việc', mode='bm25', temporal_mode='current')
    assert hit['sources'] == [newer]
    assert hit['explain']['temporal_reason'] == 'superseded_at_query_date'
    assert verify({'answer': 'Mẫu [same].', 'citations': ['same']}, [hit], retriever.chunks)[1][0][
        'provision_ref'] == 'Điều 25'


def test_build_document_repeal_uses_source_dates_and_scope(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    builder = pytest.importorskip('scripts.demo.build_corpus')
    monkeypatch.setattr(builder, 'ROOT', tmp_path)
    def row(key, doc=None, version=None, **fields):
        return {'canonical_id': key, 'document_id': doc, 'version_id': version, 'record': fields}
    data = {
        'CANONICAL_DOCUMENTS': [row('old', title='Cũ'), row('new', title='Mới'), row('unclear', title='Chưa rõ')],
        'LEGAL_VERSIONS': [row('old-v', 'old', effective_from='2013-05-01',
                               effective_to='2020-12-31', effective_to_inclusive=True),
                           row('new-v', 'new', effective_from='2021-01-01')],
        'LEGAL_RELATIONSHIPS': [row('repeal', relationship_type='REPEALS', from_document_id='new',
                                    to_document_id='old'),
                                row('partial', relationship_type='REPEALS', from_document_id='new',
                                    to_document_id='unclear', effective_from='2021-01-01', target_scope='Điều 1')],
        'RETRIEVAL_CHUNKS': [row('c1', 'old', 'old-v', text='Luật cũ'), row('c2', 'unclear', text='Chưa rõ')],
    }
    for table in builder.TABLES:
        builder.write_jsonl(tmp_path / f'{table}.jsonl', data.get(table, []))
    builder.build(tmp_path, tmp_path / 'out')
    rows = {r['doc_id']: r for r in builder.jsonl(tmp_path / 'out/chunks.jsonl')}
    assert rows['old']['effective_until'] == '2021-01-01'
    assert rows['old']['effective_status'] == 'superseded'
    assert rows['old']['superseded_by'] == 'new'
    assert rows['unclear']['effective_status'] == 'unknown'


def test_refresh_only_updates_vector_payload():
    cid = '00000000-0000-0000-0000-000000000001'
    row = {'chunk_id': cid, 'text': 'Mẫu', 'doc_id': 'doc', 'provision_ref': 'Điều 27',
           'effective_status': 'superseded', 'superseded_by': 'new'}
    with closing(QdrantClient(':memory:')) as client:
        client.create_collection('test', vectors_config=models.VectorParams(size=2, distance=models.Distance.COSINE))
        client.upsert('test', points=[models.PointStruct(id=cid, vector=[1.0, 0.0], payload={'page_content': 'Mẫu'})])
        assert refresh_qdrant(client, [row], 'test') == 1
        point, = client.retrieve('test', [cid], with_vectors=True)
        assert point.payload['metadata']['superseded_by'] == 'new' and point.vector == [1.0, 0.0]
        with pytest.raises(RuntimeError, match='ID/text'):
            refresh_qdrant(client, [{**row, 'text': 'Khác'}], 'test')
    connection = MagicMock()
    cur = connection.cursor.return_value.__enter__.return_value
    cur.fetchall.return_value = [(cid, 'Mẫu')]
    assert refresh_pg(connection, [row]) == 1
    sql, params = cur.executemany.call_args.args
    assert 'embedding' not in sql and 'superseded' in params[0][2]
    cur.reset_mock()
    cur.fetchall.return_value = [(cid, 'Khác')]
    with pytest.raises(RuntimeError, match='ID/text'):
        refresh_pg(connection, [row])
    cur.executemany.assert_not_called()
