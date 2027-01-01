import unittest
from app import Search
from reranker import Busy, WINDOW


class ReverseRanking:
    def score(self, query, docs):
        return list(range(len(docs)))


class RankingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Search(reranker=ReverseRanking())

    def test_city_suffix(self):
        for mode in ('hybrid', 'adaptive', 'rerank'):
            for q in ('Қостанай қаласы', 'ҚОСТАНАЙ ҚАЛАСЫ?', 'Шымкент қаласы'):
                rows = self.engine.query(q, mode)['results']
                self.assertEqual(rows[0]['title'], 'Shymkent' if q.startswith('Ш') else 'Kostanay')
                self.assertEqual(rows[0]['ranks']['city'], 1)
                self.assertEqual(len(rows), len({r['id'] for r in rows}))
                self.assertEqual(self.engine.query(q, mode, 1)['results'], rows[:1])

    def test_city_ambiguity(self):
        for q in ('Қазақстан қаласы', 'қаласы', 'Қостанай қаласы ауа райы', 'Белгісізхх қаласы'):
            self.assertFalse(any('city' in r['ranks'] for r in self.engine.query(q)['results']))
        for mode in ('dense', 'bm25'):
            self.assertFalse(any('city' in r['ranks'] for r in self.engine.query('Қостанай қаласы', mode)['results']))

    def test_only_window_reordered(self):
        def ids(mode, k):
            return [r["id"] for r in self.engine.query("Almaty", mode, k)["results"]]
        original = ids("hybrid", 25)
        expected = original[:WINDOW][::-1] + original[WINDOW:]
        self.assertEqual(ids("rerank", 25), expected)
        self.assertEqual(ids("rerank", 1), expected[:1])

    def test_pinned_match(self):
        rows = self.engine.query("Франция астанасы", "rerank")["results"]
        self.assertEqual(rows[0]["title"], "Paris")
        self.assertNotIn("logit", rows[0])
        self.assertEqual(rows[1]["ranks"]["hybrid"], WINDOW)

    def test_adaptive_gate(self):
        for q in ["Almaty", "Алматы Қазақстан", "capital of France"]:
            self.assertEqual(self.engine.query(q, "adaptive")["results"],
                             self.engine.query(q, "hybrid")["results"])
        rows = self.engine.query("Almaty unknowntermxyz", "adaptive")["results"]
        self.assertIn("logit", rows[0])

class Smoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Search()

    def test_alias(self):
        for name in ['Almaty', 'Алматы']:
            result = self.engine.query(name, 'hybrid', 1)
            self.assertEqual(result['results'][0]['url'], 'https://www.geonames.org/1526384/')

    def test_bounds(self):
        with self.assertRaises(Busy):
            self.engine.query("Almaty", "rerank")
        for q, mode, k in [('', 'dense', 1), ('x', 'bad', 1), ('a','bm25',51)]:
            with self.assertRaises(ValueError):
                self.engine.query(q,mode,k)

    def test_coverage(self):
        self.assertGreater(self.engine.total,100000)
        self.assertEqual(len(self.engine.ids),len(self.engine.v))

    def test_capitals(self):
        examples = {
            'Франция астанасы': 2988507, 'Германия астанасы': 2950159,
            'Италия астанасы': 3169070, 'Қазақстанның елордасы': 1526273,
            'столица Японии': 1850147, 'capital of the United States': 4140963,
            'АҚШ-тың астанасы': 4140963, 'capital of India': 1261481,
            'Франця астанасы?': 2988507,
        }
        for q, target in examples.items():
            with self.subTest(query=q):
                hits = self.engine.query(q)['results']
                self.assertEqual(hits[0]['url'], f'https://www.geonames.org/{target}/')
                self.assertEqual(hits[0]['ranks']['capital'], 1)
                self.assertEqual(len(hits), len({x['id'] for x in hits}))

    def test_unrelated_queries(self):
        for q in ['Астана', 'Алматы Қазақстан', 'capital of Mars', 'capital of',
                  'capital of France and Germany', 'Astana Kazakhstan', 'астанасы']:
            self.assertIsNone(self.engine.capitals.resolve(q), q)

    def test_raw_modes(self):
        for mode in ['dense', 'bm25']:
            for hit in self.engine.query('capital of France', mode)['results']:
                self.assertEqual(set(hit['ranks']), {mode})
