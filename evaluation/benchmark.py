"""Run from the repository root with python -m evaluation.benchmark."""
import hashlib
import json
import math
import os
import random
import statistics
import time
from pathlib import Path

from flask import template_rendered
from app import app, ops, build_search_query, extract_filters
from reranker import rerank

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evaluation"
REPEATS = 5


def ndcg5(ids, grades):
    def dcg(values):
        return sum(grade / math.log2(rank + 1) for rank, grade in enumerate(values, 1))

    ideal = dcg(sorted(grades.values(), reverse=True)[:5])
    return dcg([grades[key] for key in ids[:5]]) / ideal if ideal else 0.0


def search_page(client, query, use_reranker):
    payload = {"query": query, "rerank": str(int(use_reranker))}

    def capture(sender, template, context: dict, **extra):
        captured_hits.extend(hit["_source"]["name"] for hit in context["results"])

    captured_hits = []
    with template_rendered.connected_to(capture, app):
        start = time.perf_counter()
        res = client.post("/", data=payload)
        elapsed = (time.perf_counter() - start) * 1000
    assert res.status_code == 200, res.status_code
    return captured_hits, elapsed


def main():
    dataset = json.loads((ROOT / "data.json").read_text())
    ids = {row["name"]: f"d{i:02}" for i, row in enumerate(dataset, 1)}
    labels_path = OUT / "judgments.json"
    queries = json.loads(labels_path.read_text())
    model_dir = os.environ["CROSS_ENCODER_DIR"]
    assert app.config["RERANK_AVAILABLE"]
    assert len(ids) == len(dataset) == ops.ops.count(index="my_documents")["count"]
    client = app.test_client()
    results = {}
    for q in queries:
        filters, parsed = extract_filters(q["query"])
        body = build_search_query(parsed, filters)
        response = ops.search(query=body, size=20, from_=0)
        assert not response["timed_out"] and not response["_shards"]["failed"]
        hits = response["hits"]["hits"]
        reordered = rerank(parsed, hits, model_dir)
        assert set(q["grades"]) == set(ids.values())
        result = {"query": q["query"], "candidates": len(hits)}
        for label, ordering in (("hybrid", hits), ("reranked", reordered)):
            ranking = [ids[h["_source"]["name"]] for h in ordering]
            result[label] = {"ranking": ranking, "ndcg5": ndcg5(ranking, q["grades"]), "ms": []}
        results[q["id"]] = result

    # Warm both application paths, then alternate their order under one local user.
    search_page(client, queries[0]["query"], False)
    search_page(client, queries[0]["query"], True)
    rng = random.Random(42)
    for repeat in range(REPEATS):
        order = queries.copy()
        rng.shuffle(order)
        for idx, q in enumerate(order):
            result = results[q["id"]]
            modes = (False, True) if (idx + repeat) % 2 else (True, False)
            for mode in modes:
                names, ms = search_page(client, q["query"], mode)
                row = result["reranked" if mode else "hybrid"]
                # Evaluation uses exactly the five results served by Flask.
                assert [ids[name] for name in names] == row["ranking"][:5], q["id"]
                row["ms"].append(round(ms, 3))

    summary = {}
    for label in ("hybrid", "reranked"):
        times = sorted(t for row in results.values() for t in row[label]["ms"])
        summary[label] = {
            "mean_ndcg5": statistics.mean(row[label]["ndcg5"] for row in results.values()),
            "p50_ms": statistics.median(times),
            "p95_ms": times[math.ceil(0.95 * len(times)) - 1],
            "requests": len(times),
        }
    deltas = [r["reranked"]["ndcg5"] - r["hybrid"]["ndcg5"] for r in results.values()]
    summary["query_outcomes"] = {"improved": sum(d > 1e-10 for d in deltas),
                                 "unchanged": sum(abs(d) <= 1e-10 for d in deltas),
                                 "declined": sum(d < -1e-10 for d in deltas)}
    artifact = {
        "summary": summary,
        "opensearch": ops.ops.info()["version"]["number"],
        "model": "cross-encoder/ms-marco-MiniLM-L6-v2",
        "revision": "233902d25c440f23af6f7d6e94d2946bac0bee0a",
        "judgment_sha256": hashlib.sha256(labels_path.read_bytes()).hexdigest(),
        "documents": {identity: name for name, identity in ids.items()},
        "results": results,
    }
    (OUT / "results.json").write_text(json.dumps(artifact, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
