import io
import json
import unittest
from contextlib import redirect_stdout
from threading import Thread
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

import socket
import time
import uvicorn
from app import create_app
from benchmark import run


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = create_app()
        cls.sock = socket.socket()
        cls.sock.bind(('127.0.0.1', 0))
        cls.port = cls.sock.getsockname()[1]
        cls.server = uvicorn.Server(uvicorn.Config(cls.api, access_log=False, ws="none"))
        cls.thread = Thread(target=cls.server.run, kwargs={"sockets": [cls.sock]}, daemon=True)
        cls.thread.start()
        for _ in range(200):
            if cls.server.started:
                return
            time.sleep(.05)
        raise RuntimeError("Uvicorn did not start")

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.thread.join(10)
        cls.sock.close()

    def get(self, path, status=200):
        try:
            response = urlopen(f'http://127.0.0.1:{self.port}{path}', timeout=10)
        except HTTPError as error:
            response = error
        with response:
            self.assertEqual(response.status, status)
            return json.load(response)

    def test_health(self):
        self.assertEqual(self.get('/health')['status'], 'ok')
        self.assertTrue(self.get('/ready')['ready'])

    def test_browser_policy(self):
        import re
        nonces = set()
        for _ in range(2):
            with urlopen(f'http://127.0.0.1:{self.port}/', timeout=10) as r:
                nonce = re.search(r'<script nonce="([^"]+)">', r.read().decode()).group(1)
                self.assertIn(f"script-src 'nonce-{nonce}'", r.headers['Content-Security-Policy'])
                self.assertEqual(r.headers["Referrer-Policy"], "no-referrer")
                self.assertEqual(r.headers["Cache-Control"], "no-store")
                nonces.add(nonce)
        self.assertEqual(len(nonces), 2)
        self.get('/search?q=' + 'x'*4100, 414)

    def test_modes_and_document(self):
        for mode in ('dense', 'bm25', 'hybrid'):
            item = self.get(f'/search?q=Almaty&mode={mode}&k=1')['results'][0]
            doc = self.get('/contents/' + str(item['id']))
            self.assertEqual(item['url'], doc['url'])

    def test_rejection(self):
        for path in ('/search?q=', '/search?q=x&mode=', '/search?q=x&k=51', '/search?q=x&k=no'):
            self.assertIn('error', self.get(path, 400))
        self.get('/contents/0', 404)
        self.get('/unknown', 404)

    def test_parallel(self):
        self.assertEqual(run(self.port, 3, 12, 'hybrid')['failed'], 0)

    def test_optional_reranker(self):
        path = '/search?q=Almaty&mode=rerank&k=1'
        if self.api.state.engine.reranker is None:
            self.assertIn('disabled', self.get(path, 503)['error'])
        else:
            row = self.get(path)['results'][0]
            self.assertIn('hybrid', row['ranks'])
            self.assertIsInstance(row['logit'], float)

    def test_metrics(self):
        from app import metric
        import time
        output = io.StringIO()
        with patch.dict('os.environ', ATLAS_EMF='1'), redirect_stdout(output):
            metric('search', 500, time.perf_counter())
        event = json.loads(output.getvalue().splitlines()[-1])
        self.assertEqual(event['Errors'], 1)
        self.assertEqual(event['_aws']['CloudWatchMetrics'][0]['Namespace'], 'Atlas')

    def test_private_metrics(self):
        from prometheus_client import generate_latest
        self.get('/metrics', 404)
        registry = self.api.state.metrics.registry
        self.get('/search?q=private_text&mode=private_mode', 400)
        self.get('/search?q=secretquery&mode=hybrid')
        body = generate_latest(registry).decode()
        for value in ('private_text', 'private_mode', 'secretquery'):
            self.assertNotIn(value, body)
        self.assertGreaterEqual(registry.get_sample_value('atlas_search_requests_total',
                                {'mode': 'invalid', 'status': '4xx'}), 1)
        self.assertGreaterEqual(registry.get_sample_value('atlas_search_duration_seconds_count',
                                {'mode': 'hybrid'}), 1)
        self.assertEqual(registry.get_sample_value('atlas_search_in_flight'), 0)
