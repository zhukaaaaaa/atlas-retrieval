"""Compare default and optional ranking on fixed city queries."""
import json
import math
from pathlib import Path
from statistics import mean, median

from app import Search, CrossEncoder, WINDOW

CASES = [
    (1526384, "Almaty Kazakhstan", "Алма-Ата Казахстан", "Алматы Қазақстан"),
    (1518980, "Shymkent city", "Чимкент", "Шымкент қаласы"),
    (610611, "Aktobe Kazakhstan", "Актюбинск", "Ақтөбе Қазақстан"),
    (609655, "Karaganda city", "Караганда Казахстан", "Қарағанды қаласы"),
    (1516905, "Taraz Kazakhstan", "Джамбул", "Тараз Қазақстан"),
    (1519922, "Kyzylorda city", "Кызылорда", "Қызылорда қаласы"),
    (608668, "Oral Kazakhstan", "Уральск Казахстан", "Орал Қазақстан"),
    (1520240, "Pavlodar city", "Павлодар", "Павлодар қаласы"),
    (1519422, "Semey Kazakhstan", "Семипалатинск", "Семей Қазақстан"),
    (610529, "Atyrau city", "Атырау Казахстан", "Атырау қаласы"),
    (1517945, "Turkistan Kazakhstan", "Туркестан Казахстан", "Түркістан Қазақстан"),
    (1519928, "Kostanay city", "Кустанай", "Қостанай қаласы"),
    (1520172, "Petropavl Kazakhstan", "Петропавловск Казахстан", "Петропавл Қазақстан"),
    (1522203, "Kokshetau city", "Кокшетау", "Көкшетау қаласы"),
    (610612, "Aktau Kazakhstan", "Актау Казахстан", "Ақтау Қазақстан"),
]


def summarize(rows, mode):
    ranks = [r[mode]["rank"] for r in rows]
    times = sorted(r[mode]["ms"] for r in rows)
    return dict(n=len(rows), first=ranks.count(1), top10=sum(bool(i) for i in ranks),
                ndcg10=round(mean(1/math.log2(i+1) if i else 0 for i in ranks), 4),
                median_ms=median(times), p95_ms=times[math.ceil(len(rows)*.95)-1])


def main():
    engine = Search(reranker=CrossEncoder())
    modes = ["hybrid", "rerank", "adaptive"]
    rows = []
    for mode in modes:
        engine.query("warmup", mode)
    for target, *queries in CASES:
        for lang, q in zip(("en", "ru", "kk"), queries, strict=True):
            row = dict(q=q, lang=lang, target=target)
            for mode in (modes if len(rows) % 2 else modes[::-1]):
                out = engine.query(q, mode)
                rank = next((i for i, hit in enumerate(out["results"], 1)
                             if hit["url"] == f"https://www.geonames.org/{target}/"), None)
                row[mode] = dict(rank=rank, ms=out["ms"], first=out["results"][0]["title"],
                                 scored=any("logit" in hit for hit in out["results"]))
            rows.append(row)
    metrics = {}
    for lang in ("en", "ru", "kk", "all"):
        group = [r for r in rows if lang == "all" or r["lang"] == lang]
        metrics[lang] = {m: summarize(group, m) for m in modes}
        print(lang, metrics[lang])
    Path("rerank_results.json").write_text(json.dumps(
        dict(window=WINDOW, metrics=metrics, queries=rows), indent=2, ensure_ascii=False),
        encoding="utf8")


if __name__ == "__main__":
    main()
