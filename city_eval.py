"""Frozen city queries shared by dense and end-to-end evaluations."""
import hashlib
import json
from pathlib import Path

from evaluate_rerank import summarize

CHECKSUM = "f3944d784450dd9643d3d9dc14e2a9ba83f2f904ce12c4bc0bfc33b9852ead76"


def cases():
    text = Path("city_holdout.tsv").read_text(encoding="utf8")
    if hashlib.sha256(text.encode()).hexdigest() != CHECKSUM:
        raise ValueError("Unexpected city holdout revision")
    for line in text.splitlines():
        target, *queries = line.split("\t")
        for lang, q in zip(("en", "ru", "kk"), queries, strict=True):
            yield dict(target=int(target), lang=lang, q=q)


def save(path, rows, modes, **metadata):
    metrics = {}
    for lang in ("en", "ru", "kk", "all"):
        group = [r for r in rows if lang == "all" or r["lang"] == lang]
        metrics[lang] = {m: summarize(group, m) for m in modes}
    print(metrics["all"])
    Path(path).write_text(json.dumps(dict(holdout=CHECKSUM, metrics=metrics,
                                        queries=rows, **metadata),
                                    ensure_ascii=False, indent=2), encoding="utf8")


if __name__ == "__main__":
    from app import Search, CrossEncoder
    engine = Search(reranker=CrossEncoder())
    rows = list(cases())
    modes = ["hybrid", "adaptive"]
    for mode in modes:
        engine.query("warmup", mode)
    for i, row in enumerate(rows):
        for mode in (modes if i % 2 else modes[::-1]):
            out = engine.query(row["q"], mode)
            hits = out["results"]
            url = f"https://www.geonames.org/{row['target']}/"
            rank = next((j for j, r in enumerate(hits, 1) if r["url"] == url), None)
            row[mode] = dict(rank=rank, first=hits[0]["title"], ms=out["ms"],
                             scored=any("logit" in r for r in hits))
    save("adaptive_holdout.json", rows, modes, docs=engine.total, vectors=len(engine.ids))
