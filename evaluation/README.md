# Hybrid search reranking experiment

On 20 synthetic queries, the cross encoder produced nearly the same mean nDCG@5 as hybrid retrieval alone and more than doubled local p95 response time.

| Measure | Hybrid retrieval | With cross encoder |
| --- | ---: | ---: |
| Mean nDCG@5 | 0.893654 | 0.893639 |
| Median response time | 62.7 ms | 159.6 ms |
| p95 response time | 68.8 ms | 173.4 ms |

Five queries improved, eleven tied and four declined. When asked who owns software written at home after work, the reranker moved the intellectual property policy from third to first. When asked which policies explain bonuses and promotions, it moved the IT compensation framework from second to sixth.

## Protocol

The source checkout is commit `2c7773f36c83070b44b92074bfb1dd1f38ae9f8f`. Document IDs d01 through d15 correspond to the original order in `data.json`. The benchmark also maps names to these IDs for indexes with generated IDs.

The assistant read the example corpus, wrote 20 English queries, and graded all 300 query and document pairs before seeing either result order. Each grade measures how well the full document answers the question. Zero means irrelevant, one means useful context, two means a substantial partial answer, and three means a direct answer or a direct contribution to a question requiring multiple policies. These are synthetic queries and judgments from one LLM. A human reviewer can inspect the labels in `judgments.json`.

A real OpenSearch 3.3.2 instance ran BM25 over name, summary and content, plus the repository's neural sparse model over summary. Reciprocal rank fusion combined both lists. The isolated test index omitted the unused dense embedding during ingestion after that model registration hit a memory limit. Both ranking modes used the same index and query. The reranker scored each query with each candidate name and summary using the pretrained MiniLM model on CPU. Every query retrieved all 15 candidates under a limit of 20. Five results appeared per page.

Scores use linear graded gain and logarithmic rank discounts, normalized against the five highest grades across the entire corpus for each query. Every per query score was independently checked with `ir_measures`. The same queries are used for the comparison and were never used to train the model.

Latency covers the warmed Flask search handler, the local OpenSearch request, inference where enabled and HTML rendering. Each mode served 100 timed requests, five per query, with seeded query shuffling and alternating mode order. The test used a single local user, a single OpenSearch node and two ONNX inference threads on an Intel Core i9 14900KF. Browser and external network time are excluded. Treat these measurements as local observations.

## Inspect and reproduce

`results.json` contains the two full rankings, the scores for every query, all 200 timings and the model revision. `judgments.json` contains the query texts and the frozen grades.

For this checkout, the local OpenSearch container is named `llmjudge-opensearch-eval`. Its port and credentials and the cross encoder directory are configured in the ignored `.env` file. Run from the repository root.

```bash
/tmp/llmjudge-eval-venv/bin/python -m evaluation.benchmark
```

To recreate the Python environment, use Python 3.12 and `pip install -r evaluation/requirements.txt`. A new local index needs the repository's 15 documents, the sparse model used by the app and the RRF search pipeline. Use a dedicated test cluster when following the repository's indexing setup.

The pinned model is `cross-encoder/ms-marco-MiniLM-L6-v2` at revision `233902d25c440f23af6f7d6e94d2946bac0bee0a`. Place its `tokenizer.json` and `onnx/model.onnx` in the directory specified by `CROSS_ENCODER_DIR`, with the latter named `model.onnx`.

The local demo listens on 127.0.0.1 port 15082. Select **Rerank search results** and submit a query. The checkbox also carries through filters and pagination. Hybrid retrieval is the default.
