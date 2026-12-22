import unittest
from app import Search

class Smoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Search()

    def test_alias(self):
        for name in ['Almaty', 'Алматы']:
            result = self.engine.query(name, 'hybrid', 1)
            self.assertEqual(result['results'][0]['url'], 'https://www.geonames.org/1526384/')

    def test_bounds(self):
        for q, mode, k in [('', 'dense', 1), ('x', 'bad', 1), ('a','bm25',51)]:
            with self.assertRaises(ValueError):
                self.engine.query(q,mode,k)

    def test_coverage(self):
        self.assertGreater(self.engine.total,100000)
        self.assertEqual(len(self.engine.ids),len(self.engine.v))
