import io
import json
import unittest
from contextlib import redirect_stdout
from threading import Thread
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

from app import create_server
from benchmark import run


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = create_server(port=0)
        cls.port = cls.server.server_port
        cls.thread = Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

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

    def test_metrics(self):
        from app import metric
        import time
        output = io.StringIO()
        with patch.dict('os.environ', ATLAS_EMF='1'), redirect_stdout(output):
            metric('search', 500, time.perf_counter())
        event = json.loads(output.getvalue().splitlines()[-1])
        self.assertEqual(event['Errors'], 1)
        self.assertEqual(event['_aws']['CloudWatchMetrics'][0]['Namespace'], 'Atlas')
