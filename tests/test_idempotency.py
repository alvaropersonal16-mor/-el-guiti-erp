import concurrent.futures
import json
import os
import subprocess
import sqlite3
import sys
from pathlib import Path
from urllib.request import Request, urlopen
from unittest.mock import patch

from http_fixture import IsolatedHTTPCase
from auth_helper import identity


class Idempotency(IsolatedHTTPCase):
    def payload(self):
        return {'request_id': 'test-idempotency-0001', 'table': 7, 'session_id': None, 'table_version': 0,
                'items': [{'name': 'Almeja Chirla (Ración)', 'qty': 2}, {'name': 'Montadito de lomo (Solo)', 'qty': 3}]}

    def test_concurrent_retry_returns_same_result_without_duplicate(self):
        payload = self.payload()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.action('order', payload), range(2)))
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0], self.action('order', {**payload, 'pause': False}))
        state = self.state()
        self.assertEqual(len(state['orders']), 2)
        self.assertEqual(len(state['batches']), 1)
        self.assertEqual(sum(e['kind'] == 'order' for e in state['events']), 1)

    def test_changed_payload_conflicts_without_mutation(self):
        payload = self.payload()
        self.action('order', payload)
        before = self.state()
        for change in ({'table': 8}, {'pause': True}, {'items': [{'name': 'Almeja Chirla (Ración)', 'qty': 4}]}):
            self.action('order', {**payload, **change}, expected=409)
        after = self.state()
        for key in ('orders', 'batches', 'events'):
            self.assertEqual(before[key], after[key])

    def test_retry_after_actual_process_restart(self):
        db = str(Path(self.directory.name) / 'persistencia.db')
        root = Path(__file__).resolve().parents[1]
        code = ('import sys; from run_demo import create_server; '
                's=create_server(sys.argv[1],port=0); import security; security.provision("testadmin","test-only-password-12345","admin"); print(s.server_port,flush=True); s.serve_forever()')
        results = []
        for _ in range(2):
            process = subprocess.Popen([sys.executable, '-u', '-c', code, db], cwd=root,
                                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                       text=True, env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
            try:
                port = int(process.stdout.readline().strip())
                headers = identity(f'http://127.0.0.1:{port}', create=False)
                request = Request(f'http://127.0.0.1:{port}/api/order',
                                  data=json.dumps(self.payload()).encode(),
                                  headers=headers)
                with urlopen(request, timeout=5) as response:
                    results.append(json.load(response))
                with urlopen(Request(f'http://127.0.0.1:{port}/api/state', headers=headers), timeout=5) as response:
                    self.assertEqual(len(json.load(response)['orders']), 2)
            finally:
                process.terminate()
                process.communicate(timeout=10)
        self.assertEqual(results[0], results[1])

    def test_request_id_is_mandatory_and_bounded(self):
        for value in (None, 1, True, '', 'short', 'a' * 101, '../' + 'a' * 20):
            self.action('order', {**self.payload(), 'request_id': value}, expected=400)
        payload = self.payload()
        del payload['request_id']
        self.action('order', payload, expected=400)
        self.assertEqual(self.state()['orders'], [])

    def test_failure_rolls_back_orders_and_request_result_together(self):
        with patch('server.event', side_effect=sqlite3.OperationalError('fallo simulado')):
            self.action('order', self.payload(), expected=500)
        self.assertEqual(self.state()['orders'], [])
        self.assertEqual(self.state()['batches'], [])
        first = self.action('order', self.payload())
        self.assertEqual(first, self.action('order', self.payload()))
        self.assertEqual(len(self.state()['orders']), 2)
