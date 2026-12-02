"""Phục hồi manifest local sau khi đối chiếu collection dùng chung ở chế độ chỉ đọc."""
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))

import numpy as np  # noqa: E402
from app.agentic_demo.retriever import (  # noqa: E402
    COLLECTION, HybridRetriever, LocalE5, connect_qdrant, index_manifest_path, make_store, write_index_manifest,
)
from app.agentic_demo.runtime import rows  # noqa: E402


def main():
    encoder = LocalE5()
    chunks = {row['chunk_id']: row for row in rows('chunks.jsonl')}
    client = connect_qdrant()
    try:
        store = make_store(client, encoder)
        if not index_manifest_path(client).exists():
            if client.init_options.get('url') != 'http://127.0.0.1:6333':
                raise RuntimeError('Chỉ phục hồi manifest cho Qdrant server dùng chung đã chỉ định.')
            offset, found = None, set()
            while True:
                points, offset = client.scroll(COLLECTION, offset=offset, limit=128, with_payload=True)
                for point in points:
                    key = str(point.id)
                    if not point.payload or point.payload.get('page_content') != chunks.get(key, {}).get('text'):
                        raise RuntimeError('Nội dung trong Qdrant không khớp corpus local.')
                    found.add(key)
                if offset is None:
                    break
            if found != set(chunks):
                raise RuntimeError('ID trong Qdrant không khớp corpus local.')
            ids = random.Random(1).sample(sorted(found), 24)
            vectors = {str(p.id): p.vector for p in client.retrieve(COLLECTION, ids, with_vectors=True)}
            similarity = []
            for start in range(0, len(ids), 4):
                batch = ids[start:start + 4]
                current = encoder.embed_documents([chunks[key]['text'] for key in batch])
                similarity.extend(float(np.dot(vector, vectors[key])) for key, vector in zip(batch, current))
            # Đối chiếu gần đúng vector giữa hai runtime, không tuyên bố đồng nhất bit.
            if not all(0.995 < value < 1.001 for value in similarity):
                raise RuntimeError(f'Vector mẫu không tương thích model E5 local (cosine {min(similarity):.6f}–{max(similarity):.6f}).')
            path = index_manifest_path(client)
            write_index_manifest(store, len(found))
            print(f'{len(found)} payloads, {len(ids)} vectors, minimum cosine {min(similarity):.6f}; {path}')
        HybridRetriever(list(chunks.values()), store)
        print('Qdrant read-only verification: ok')
    finally:
        client.close()


if __name__ == '__main__':
    main()
