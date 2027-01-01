"""Paired local benchmark. Each query has a single target GeoNames ID."""
import argparse
import json
import math
from pathlib import Path
from statistics import mean

from app import Search


def cases():
    for line in Path("capital_cases.tsv").read_text(encoding="utf8").splitlines():
        target, en, ru, kk, gen = line.split("\t")
        for lang, pair in (
            ("en", (f"capital of {en}", f"What is the capital of {en}?")),
            ("ru", (f"столица {ru}", f"Какая столица {ru}?")),
            ("kk", (f"{kk} астанасы", f"{gen} елордасы")),
        ):
            for q in pair:
                yield lang, q, target


def summarize(rows, variant):
    ranks = [r[variant] for r in rows]
    return dict(n=len(rows), first=sum(r == 1 for r in ranks),
                top10=sum(bool(r) for r in ranks),
                ndcg10=round(mean(1 / math.log2(1 + r) if r else 0 for r in ranks), 4))


def holdout():
    for line in Path("capital_holdout.tsv").read_text(encoding="utf8").splitlines():
        target, en, ru, kk = line.split("\t")
        for lang, q in zip(("en", "ru", "kk"), (en, ru, kk)):
            yield lang, q, target


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--holdout", action="store_true")
    independent = parser.parse_args().holdout
    engines = {"baseline": Search(capital_lookup=False), "updated": Search()}
    rows = []
    for lang, q, target in (holdout() if independent else cases()):
        row = dict(lang=lang, q=q, target=target)
        for variant, engine in engines.items():
            hits = engine.query(q)["results"]
            row[variant] = next((i for i, hit in enumerate(hits, 1)
                                 if hit["url"] == f"https://www.geonames.org/{target}/"), None)
        rows.append(row)
    report = {}
    for lang in ("en", "ru", "kk", "all"):
        group = [r for r in rows if lang == "all" or r["lang"] == lang]
        report[lang] = {v: summarize(group, v) for v in engines}
        print(lang, report[lang])
    Path("holdout_results.json" if independent else "capital_results.json").write_text(
        json.dumps(dict(metrics=report, queries=rows), ensure_ascii=False, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
