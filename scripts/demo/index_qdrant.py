"""Nạp lô 32 vào collection staging; đo thời gian và RAM đỉnh của tiến trình."""

import sys
from time import perf_counter

from build_corpus import DEMO, ROOT, jsonl

sys.path.insert(0, str(ROOT / "backend"))

from app.agentic_demo.retriever import (  # noqa: E402
    COLLECTION, LocalE5, connect_qdrant, index_manifest_path, indexed_ids, make_store, upsert_chunks,
    write_index_manifest,
)
from qdrant_client import models  # noqa: E402


def peak_ram_mib() -> float:
    if sys.platform != "win32":
        import resource

        units = 1024**2 if sys.platform == "darwin" else 1024
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / units

    import ctypes as c
    from ctypes import wintypes as w

    class Counters(c.Structure):
        _fields_ = [("cb", w.DWORD), ("faults", w.DWORD)] + [
            (name, c.c_size_t) for name in ("peak_rss", "rss", "peak_paged", "paged",
                                           "peak_nonpaged", "nonpaged", "pagefile", "peak_pagefile")]

    get_process = c.windll.kernel32.GetCurrentProcess
    get_process.restype = w.HANDLE
    info = c.windll.psapi.GetProcessMemoryInfo
    info.argtypes = (w.HANDLE, c.POINTER(Counters), w.DWORD)
    stats = Counters()
    if not info(get_process(), c.byref(stats), c.sizeof(stats)):
        raise c.WinError()
    return stats.peak_rss / 1024**2


def main() -> None:
    start = perf_counter()
    chunks = list(jsonl(DEMO / "corpus/chunks.jsonl"))
    if not chunks:
        raise RuntimeError("Corpus trống; chạy build_corpus.py trước.")
    encoder = LocalE5()
    import torch

    torch.set_num_threads(2)
    client = connect_qdrant()
    expected = {row["chunk_id"] for row in chunks}
    try:
        if not client.collection_exists(COLLECTION):
            client.create_collection(COLLECTION, vectors_config=models.VectorParams(
                size=encoder.size, distance=models.Distance.COSINE))
        elif indexed_ids(client) - expected:
            raise RuntimeError("Collection chứa chunk cũ; dùng QDRANT_PATH mới hoặc dọn collection có chủ đích.")
        store = make_store(client, encoder)
        # Không để manifest cũ hợp thức hóa index nếu upsert bị ngắt giữa chừng.
        index_manifest_path(client).unlink(missing_ok=True)
        upsert_chunks(store, chunks)
        count = client.count(COLLECTION, exact=True).count
        if count != len(expected):
            raise RuntimeError(f"Index chưa đủ: {count}/{len(expected)} chunk.")
        write_index_manifest(store, count)
    finally:
        client.close()
    print(f"chunks_indexed={count} elapsed_s={perf_counter() - start:.2f} peak_ram_mib={peak_ram_mib():.1f}")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        sys.exit(str(exc))
