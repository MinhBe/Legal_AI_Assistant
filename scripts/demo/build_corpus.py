"""Chuẩn hóa snapshot V7 cho demo; không xác nhận hiệu lực hay trích dẫn pháp lý."""

import hashlib
import json
import os
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "data/demo"
TABLES = ("CANONICAL_DOCUMENTS", "LEGAL_PROVISIONS", "RETRIEVAL_CHUNKS",
          "LEGAL_RELATIONSHIPS", "EVALUATION_DATASET")
STAGING = "STAGING_NOT_GOLD_APPROVED"


def normalize(value):
    return " ".join(unicodedata.normalize("NFC", "" if value is None else str(value)).split())


def values(record, *fields):
    for key in fields:
        value = record.get(key)
        for item in value if isinstance(value, list) else [value]:
            if isinstance(item, (str, int)) and normalize(item):
                yield normalize(item)


def refs(row, *fields):
    return {target for ref in row.get("normalized_references", [])
            if ref["field"] in fields and ref["status"] == "RESOLVED"
            for target in ref["target_canonical_ids"]}


def aliases(row, *fields):
    return {row["canonical_id"], *values(row, "original_record_id"),
            *values(row["record"], "record_id", *fields),
            *(alias for origin in row.get("origin_rows", [])
              for alias in values(origin["original"], "record_id", *fields))}


def locator(record):
    parts = [f"{label} {normalize(record[key])}" for label, key in
             (("Điều", "article_number"), ("khoản", "clause_number"), ("điểm", "point_number"))
             if normalize(record.get(key))]
    return " ".join(parts) or normalize(record.get("provision_locator"))


def jsonl(path):
    with path.open(encoding="utf-8") as stream:
        yield from (json.loads(line) for line in stream if line.strip())


def write_jsonl(path, rows):
    with path.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def _repo_input(path: Path) -> Path:
    resolved = path.resolve()
    if not resolved.is_relative_to(ROOT):
        raise ValueError("LAWVN_GOLD_DIR và các tệp JSONL đầu vào phải nằm trong repo.")
    return resolved


def build(gold: Path, out: Path) -> dict[str, object]:
    gold = _repo_input(gold)
    inputs = {table: _repo_input(gold / f"{table}.jsonl") for table in TABLES}
    counts = defaultdict(Counter)

    def rows(table):
        for row in jsonl(inputs[table]):
            counts[table]["input"] += 1
            yield row, row["record"], row["canonical_id"]

    nodes, chunks, edges, evaluation = {}, {}, {}, []
    graph_ids, chunk_ids, evidence_ids, by_provision, by_doc = (defaultdict(set) for _ in range(5))
    provision_by_article = defaultdict(set)

    def node(identifier, kind, **payload):
        nodes.setdefault(identifier, {"id": identifier, "type": kind,
                                      "quality_status": STAGING, **payload})
        return identifier

    def edge(src, dst, kind, **payload):
        key = (src, dst, kind, payload.get("source_id"))
        edges[key] = {"source": src, "target": dst, "type": kind,
                      "quality_status": STAGING, **payload}

    def doc_id(row, record, table):
        ident = next(values(row, "document_id"), "") or next(values(record, "document_id"), "")
        if not ident:
            counts[table]["missing_document_id"] += 1
            return None
        return node(ident, "document", reference_only=True)

    documents, provisions, retrieval, relationships, eval_table = TABLES
    for table in (provisions, retrieval):
        counts[table]["missing_document_id"] = 0
    for row, record, ident in rows(documents):
        title = next(values(record, "document_title", "title", "document_number"), "")
        node(ident, "document", title=title)
        for alias in aliases(row, "document_id"):
            graph_ids[alias].add(ident)
        counts[documents]["retained"] += 1

    def article(doc, version, record, fallback):
        number = normalize(record.get("article_number"))
        if not number:
            return None
        ident = "article:" + str(uuid5(NAMESPACE_URL, json.dumps([doc, version or fallback, number])))
        node(ident, "article", doc_id=doc, provision_ref=f"Điều {number}")
        edge(doc, ident, "HAS_ARTICLE")
        return ident

    for row, record, ident in rows(provisions):
        doc = doc_id(row, record, provisions)
        if doc is None:
            continue
        parent = article(doc, row.get("version_id"), record, ident)
        node(ident, "provision", doc_id=doc, provision_ref=locator(record), article_id=parent,
             doc_title=normalize(record.get("document_title")))
        edge(parent or doc, ident, "HAS_PROVISION")
        if parent:
            provision_by_article[parent].add(ident)
        for alias in aliases(row, "provision_id", "canonical_provision_id"):
            graph_ids[alias].add(ident)
        counts[provisions]["retained"] += 1

    for row, record, ident in rows(retrieval):
        doc = doc_id(row, record, retrieval)
        if doc is None:
            continue
        text = next(values(record, "chunk_text", "text"), "")
        if not text:
            counts[retrieval]["empty_text"] += 1
            continue
        linked = refs(row, "parent_id", "parent_provision_id", "provision_ids", "canonical_provision_id")
        linked |= {target for alias in values(record, "parent_id", "parent_provision_id", "provision_ids",
                                             "canonical_provision_id") for target in graph_ids.get(alias, ())}
        linked = {i for i in linked if i in nodes and nodes[i]["type"] == "provision" and nodes[i]["doc_id"] == doc}
        primary = nodes[min(linked)] if linked else {}
        parent = article(doc, row.get("version_id"), record, ident) or primary.get("article_id")
        if not linked and parent and locator(record):
            linked = {i for i in provision_by_article[parent] if nodes[i]["provision_ref"] == locator(record)}
        title = (next(values(record, "document_title"), "") or nodes[doc].get("title")
                 or primary.get("doc_title") or next(values(record, "document_number"), ""))
        source = {"doc_id": doc, "doc_title": title,
                  "provision_ref": locator(record) or primary.get("provision_ref", "")}
        digest = hashlib.sha256(text.encode()).hexdigest()
        if digest not in chunks:
            # Qdrant dùng UUID làm ID; hash nội dung cho ID ổn định khi build lại.
            chunk = str(uuid5(NAMESPACE_URL, f"lawvn-demo:{digest}"))
            chunks[digest] = {"chunk_id": chunk, **source, "sources": [source],
                              "text": text, "quality_status": STAGING}
            node(chunk, "chunk")
            counts[retrieval]["retained"] += 1
        else:
            chunk = chunks[digest]["chunk_id"]
            sources = chunks[digest]["sources"]
            if source not in sources:
                sources.append(source)
            counts[retrieval]["duplicate_content"] += 1
        edge(parent or doc, chunk, "HAS_CHUNK")
        for provision in sorted(linked):
            edge(provision, chunk, "HAS_CHUNK")
            by_provision[provision].add(chunk)
        # Ghi ánh xạ nhãn theo từng nguồn, kể cả khi chunk đã có từ văn bản khác.
        by_doc[source["doc_id"]].add(chunk)
        for evidence in sorted(refs(row, "evidence_ids")):
            edge(node(evidence, "reference", reference_only=True), chunk, "SUPPORTS_CHUNK")
        for alias in aliases(row, "chunk_id"):
            graph_ids[alias].add(chunk)
            chunk_ids[alias].add(chunk)
        for alias in refs(row, "evidence_ids") | set(values(record, "evidence_ids")):
            evidence_ids[alias].add(chunk)

    def endpoint(row, record, fields):
        for field in fields:
            canonical = refs(row, field)
            for raw in values(record, field):
                known = canonical or graph_ids.get(raw, set())
                if len(known) == 1:
                    target = next(iter(known))
                    return node(target, "reference", reference_only=True)
                if not known and raw in nodes:
                    return raw
                # Giữ đầu mút chưa tra được, không suy đoán sang văn bản/phiên bản khác.
                return node("reference:" + raw, "reference", reference_only=True, original_id=raw)
        return None

    for row, record, ident in rows(relationships):
        src = endpoint(row, record, ("from_id", "from_record_id", "from_provision_id", "from_evidence_id",
                                      "from_document_id", "from_version_id", "from_document_version_id",
                                      "subject_id", "subject"))
        dst = endpoint(row, record, ("to_id", "to_record_id", "to_provision_id", "to_evidence_id",
                                      "to_document_id", "document_target_id", "to_version_id",
                                      "to_document_version_id", "object_id", "object"))
        external = record.get("to_external_document")
        metadata = {}
        if not dst and isinstance(external, dict) and (number := normalize(external.get("document_number"))):
            dst = node(f"external-document:{number}", "document", reference_only=True, document_number=number)
            metadata["target_scope"] = normalize(external.get("scope"))
        kind = next(values(record, "relationship_type", "relation_type", "relation", "legal_relation"), "")
        if src and dst and kind:
            edge(src, dst, kind.upper(), source_id=ident, **metadata)
            counts[relationships]["retained"] += 1
        else:
            counts[relationships]["missing_type_or_endpoint"] += 1

    chunk_docs, chunk_provisions = defaultdict(set), defaultdict(set)
    for source, target_map in ((by_doc, chunk_docs), (by_provision, chunk_provisions)):
        for ident, members in source.items():
            for member in members:
                target_map[member].add(ident)

    for row, record, ident in rows(eval_table):
        question = next(values(record, "question", "query"), "")
        if not question:
            counts[eval_table]["empty_question"] += 1
            continue
        explicit = set(values(record, "expected_chunk_ids", "relevant_chunk_ids"))
        evidence = set(values(record, "expected_evidence_ids")) | refs(row, "expected_evidence_ids")
        provision_labels = set(values(record, "expected_provision_ids"))
        doc_labels = set(values(record, "expected_doc_ids", "expected_document_ids"))
        provision_ids = {i for x in provision_labels | evidence for i in graph_ids.get(x, ()) if i in by_provision}
        doc_ids = {i for x in doc_labels | evidence for i in graph_ids.get(x, ()) if i in by_doc}
        relevant = {i for x in explicit for i in chunk_ids.get(x, ())}
        # Không làm nhãn chunk tường minh dễ hơn bằng cách bổ sung nhãn rộng theo văn bản.
        if not explicit:
            relevant = {i for x in evidence for i in evidence_ids.get(x, ())}
            relevant |= {i for x in provision_ids for i in by_provision[x]}
            if not evidence and not provision_labels:
                relevant |= {i for x in doc_ids for i in by_doc[x]}
        provision_ids.update(i for chunk in relevant for i in chunk_provisions[chunk])
        doc_ids.update(i for chunk in relevant for i in chunk_docs[chunk])
        evaluation.append({"eval_id": ident, "question": question,
                           "split": row.get("benchmark_split") or next(values(record, "split", "dataset_split"), "unknown"),
                           "expected_chunk_ids": sorted(relevant),
                           "expected_provision_ids": sorted(provision_ids), "expected_doc_ids": sorted(doc_ids),
                           "unmapped_explicit_chunk_ids": sorted(explicit - chunk_ids.keys())})
        counts[eval_table]["retained"] += 1

    out.mkdir(parents=True, exist_ok=True)
    outputs = {"chunks": chunks.values(), "kg_nodes": nodes.values(), "kg_edges": edges.values(), "eval": evaluation}
    for name, data in outputs.items():
        write_jsonl(out / f"{name}.jsonl", data)
    stats = {"inputs": {name: dict(counts[name]) for name in TABLES},
             "outputs": {name: len(data) for name, data in outputs.items()},
             "reference_only_nodes": sum(bool(n.get("reference_only")) for n in nodes.values()),
             "eval_without_resolved_chunks": sum(not r["expected_chunk_ids"] for r in evaluation)}
    (out / "stats.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    return stats


if __name__ == "__main__":
    gold = Path(os.environ.get("LAWVN_GOLD_DIR", DEMO / "input"))
    try:
        print(json.dumps(build(gold, DEMO / "corpus"), indent=2))
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
