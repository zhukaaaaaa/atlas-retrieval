import unittest
from collections import Counter
from pathlib import Path

from city_eval import cases
from evaluate_embeddings import corpus
from evaluate_rerank import CASES, summarize


class CityEvaluation(unittest.TestCase):
    def test_holdout_is_disjoint_and_covered(self):
        rows = list(cases())
        targets = {r["target"] for r in rows}
        self.assertEqual(len(targets), 24)
        self.assertEqual(len({r["q"] for r in rows}), 72)
        self.assertEqual(Counter(r["lang"] for r in rows), {"kk": 24, "en": 24, "ru": 24})
        prior = {row[0] for row in CASES}
        for name in ("capital_cases.tsv", "capital_holdout.tsv"):
            prior.update(int(line.split()[0]) for line in Path(name).read_text(
                encoding="utf8").splitlines())
        self.assertFalse(prior & targets)
        self.assertTrue(targets <= {doc[0] for doc in corpus()})

    def test_misses_count_in_denominator(self):
        rows = [{"m": {"rank": rank, "ms": 1}} for rank in (1, 3, None)]
        summary = summarize(rows, "m")
        self.assertEqual(summary["first"], 1)
        self.assertEqual(summary["top10"], 2)
        self.assertEqual(summary["ndcg10"], .5)
