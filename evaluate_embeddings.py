"""Offline CPU comparison on the same GeoNames documents for every encoder."""
import hashlib
import time
from contextlib import closing
from pathlib import Path

from city_eval import cases, save
from app import connect
from dense import Encoder, np
from embedding_models import MODELS
from rerank_model import valid

DIMENSIONS = {"minilm": 384, "e5": 384, "bge": 1024}


def corpus():
    with closing(connect()) as db:
        rows = db.execute("""select url, title, body from docs
            where url like 'https://www.geonames.org/%'
            order by pop desc, rowid limit 512""")
        return [(int(url.split('/')[-2]), title, title+' '+body.split(' · ')[0])
                for url, title, body in rows]


def evaluate(name, docs, rows):
    root = Path("data")
    if name in MODELS:
        root /= name
        for asset, digest in MODELS[name][2].items():
            if not valid(root / Path(asset).name, digest):
                raise ValueError("Run python embedding_models.py first")
    encoder = Encoder(root, pooling="cls" if name == "bge" else "mean", threads=2)
    print(name, [o.name for o in encoder.model.get_outputs()], flush=True)
    prefix = "passage: " if name == "e5" else ""
    query = "query: " if name == "e5" else ""
    encoder.encode([query+"warmup"])
    start = time.perf_counter()
    vectors = np.vstack([encoder.encode([prefix+d[2] for d in docs[i:i+16]])
                         for i in range(0, len(docs), 16)])
    elapsed = time.perf_counter() - start
    if vectors.shape != (len(docs), DIMENSIONS[name]) or not np.allclose(
            np.linalg.norm(vectors, axis=1), 1, atol=1e-5):
        raise ValueError(f"Unexpected {name} output {vectors.shape}")
    for row in rows:
        start = time.perf_counter()
        q = encoder.encode([query+row["q"]])[0]
        scores = vectors @ q
        order = np.argsort(-scores, kind="stable")[:10]
        ms = round((time.perf_counter()-start)*1000, 2)
        if not np.isfinite(scores).all():
            raise ValueError("Non-finite similarity")
        rank = next((i for i, j in enumerate(order, 1) if docs[j][0] == row["target"]), None)
        row[name] = dict(rank=rank, first=docs[order[0]][1], ms=ms)
    return dict(index_seconds=round(elapsed, 2), vector_bytes=vectors.nbytes,
                model_bytes=(root/"model_quantized.onnx").stat().st_size)


def main():
    rows, docs = list(cases()), corpus()
    ids = {d[0] for d in docs}
    if len(ids) != 512 or any(r["target"] not in ids for r in rows):
        raise ValueError("Corpus coverage mismatch")
    digest = hashlib.sha256("\n".join(f"{d[0]} {d[2]}" for d in docs).encode()).hexdigest()
    stats = {name: evaluate(name, docs, rows) for name in DIMENSIONS}
    save("embedding_results.json", rows, DIMENSIONS, docs=len(ids), corpus_hash=digest,
         resources=stats)


if __name__ == "__main__":
    main()
