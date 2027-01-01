from concurrent.futures import ThreadPoolExecutor
from threading import Event, Barrier
from unittest import TestCase
from unittest.mock import Mock
import redis
from app import Search
from reranker import BatchRanker, Busy
from telemetry import SearchMetrics


class BatchTests(TestCase):
    def test_responses_are_split_by_request(self):
        model = Mock()
        model.score_pairs.side_effect = lambda pairs: [float(d) for _, d in pairs]
        ranker = BatchRanker(model, SearchMetrics(), wait=.1, timeout=1)
        self.addCleanup(ranker.close)
        gate = Barrier(2)

        def call(docs):
            gate.wait(timeout=2)
            return ranker.score("query", docs)

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(list(pool.map(call, [["1"], ["2", "3"]])), [[1.], [2., 3.]])
        model.score_pairs.assert_called_once()

    def test_only_waiting_work_times_out(self):
        started, release = Event(), Event()

        def infer(pairs):
            started.set()
            release.wait(3)
            return [1.]

        model = Mock()
        model.score_pairs.side_effect = infer
        ranker = BatchRanker(model, SearchMetrics(), wait=.001, timeout=.05)
        with ThreadPoolExecutor(1) as pool:
            first = pool.submit(ranker.score, "one", ["a"])
            try:
                self.assertTrue(started.wait(2))
                with self.assertRaises(Busy):
                    ranker.score("two", ["b"])
            finally:
                release.set()
            self.assertEqual(first.result(), [1.])
        ranker.close()
        model.score_pairs.assert_called_once()


class CacheTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Search()

    def setUp(self):
        self.entries = {}
        self.cache = Mock()
        self.cache.get.side_effect = self.entries.get
        self.cache.setex.side_effect = lambda key, ttl, data: self.entries.update({key:data})
        self.engine.cache = self.cache
        self.engine.reranker = Mock()

    def test_keys_and_ttl(self):
        self.assertEqual(self.engine.query("Almaty")["cache"], "miss")
        self.assertEqual(self.engine.query("Almaty")["cache"], "hit")
        self.assertEqual(self.engine.query("Almaty", k=1)["cache"], "miss")
        self.assertEqual(self.engine.query("Almaty", "dense")["cache"], "miss")
        self.assertEqual(self.cache.setex.call_args.args[1], 120)
        self.assertTrue(all("Almaty" not in key for key in self.entries))

    def test_cache_failure(self):
        self.cache.get.side_effect = redis.ConnectionError()
        result = self.engine.query("Almaty")
        self.assertEqual(result["cache"], "unavailable")
        self.assertEqual(result["results"][0]["title"], "Almaty")

    def test_fallback_is_not_cached(self):
        self.engine.reranker.score.side_effect = Busy("Reranker busy")
        result = self.engine.query("Almaty unknowntermxyz", "adaptive", 1)
        self.assertEqual(result["fallback"], "hybrid")
        self.assertEqual(len(result["results"]), 1)
        self.cache.setex.assert_not_called()
        with self.assertRaises(Busy):
            self.engine.query("Almaty", "rerank")
