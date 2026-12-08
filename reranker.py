"""Score query and document pairs with a local MiniLM ONNX cross encoder."""

from functools import lru_cache
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer


@lru_cache(maxsize=1)
def load_model(directory):
    directory = Path(directory)
    tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=512)
    tokenizer.enable_padding()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(
        str(directory / "model.onnx"), options, providers=["CPUExecutionProvider"]
    )
    return tokenizer, session


def rerank(query, hits, directory):
    if not hits:
        return []
    tokenizer, session = load_model(directory)
    pairs = [
        (query, hit["_source"]["name"] + "\n" + hit["_source"]["summary"])
        for hit in hits
    ]
    batch = tokenizer.encode_batch(pairs)
    arrays = {
        "input_ids": [encoding.ids for encoding in batch],
        "attention_mask": [encoding.attention_mask for encoding in batch],
        "token_type_ids": [encoding.type_ids for encoding in batch],
    }
    feed = {item.name: np.asarray(arrays[item.name], dtype=np.int64)
            for item in session.get_inputs()}
    scores = session.run(None, feed)[0].reshape(-1)
    scored = [dict(hit, _score=float(score)) for hit, score in zip(hits, scores, strict=True)]
    return sorted(scored, key=lambda hit: hit["_score"], reverse=True)
