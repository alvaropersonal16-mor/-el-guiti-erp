import http.client
import json

from http_fixture import IsolatedHTTPCase


class Validation(IsolatedHTTPCase):
    def raw(self, body, expected=400, headers=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.httpd.server_port, timeout=5)
        try:
            connection.request('POST', '/api/order', body=body, headers={**self.auth_headers, **(headers or {})})
            response = connection.getresponse()
            self.assertEqual(response.status, expected)
            body = response.read()
            if 'application/json' in response.getheader('Content-Type', ''):
                self.assertIn('error', json.loads(body))
            else:
                # Waitress rechaza el framing HTTP inválido antes de entrar en Flask.
                self.assertTrue(body)
        finally:
            connection.close()

    def test_invalid_json_types_and_limits_do_not_write(self):
        valid = {'table': 1, 'session_id': None, 'table_version': 0, 'request_id': 'validation-0000001', 'items': [{'name': 'Almeja Chirla (Ración)', 'qty': 1}]}
        invalid = [None, [], 3, True, {}, {'table': 1},
                   *[{**valid, 'table': x} for x in (0, 36, True, 1.0, 1.9, '1', None)],
                   *[{**valid, 'items': x} for x in (None, {}, [], [None], [3], [[]], [{}], [True])],
                   {**valid, 'items': valid['items'] * 41},
                   *[{**valid, 'items': [{'name': 'Almeja Chirla (Ración)', 'qty': x}]} for x in (0, 100, True, 1.0, 1.8, '2', None)],
                   *[{**valid, 'pause': x} for x in (0, 1, 'false', None)],
                   *[{**valid, 'items': [{'name': x, 'qty': 1}]} for x in ('Desconocido', [], None, 3)],
                   {**valid, 'items': [valid['items'][0], {'name': 'Desconocido', 'qty': 1}]}]
        before = self.state()
        for data in invalid:
            with self.subTest(data=data):
                self.raw(json.dumps(data).encode())
        for body in (b'', b'{', b'\xff', b'{"table":Infinity}', b'{"table":NaN}', b'[' * 1100 + b']' * 1100):
            self.raw(body)
        after = self.state()
        for key in ('orders', 'batches', 'events'):
            self.assertEqual(before[key], after[key])

    def test_invalid_controls_and_large_body(self):
        for action, field in (('pick', 'id'), ('undo', 'id'), ('pause', 'batch'), ('activate', 'batch')):
            for value in (None, True, 0, -1, 1.0, '1', 2**64):
                self.action(action, {field: value, 'pause': False}, expected=400)
        for pause in ('false', 0, None):
            self.action('pause', {'batch': 1, 'pause': pause}, expected=400)
        self.raw(b' ' * 100001, expected=413)
        self.raw(b'', headers={'Content-Length': '-1'})
        self.raw(b'', headers={'Content-Length': 'abc'})
        self.raw(b'', headers={'Transfer-Encoding': 'chunked'})
        self.assertEqual(self.state()['orders'], [])

    def test_valid_boundaries(self):
        lines = self.order(35, ('Almeja Chirla (Ración)', 99))
        self.assertEqual(lines[0]['qty'], 99)
        self.assertEqual(lines[0]['table_no'], 35)
