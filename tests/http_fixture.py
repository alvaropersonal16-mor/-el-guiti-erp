"""Servidor HTTP y base temporal nuevos por caso; nunca abre la base del bar."""
import gc
import json
import tempfile
import threading
import unittest
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import server
from auth_helper import identity
from run_demo import create_server


class IsolatedHTTPCase(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="el-guiti-case-")
        self.original_db = server.DB
        self.original_root = server.ROOT
        self.request_sessions = {}
        self.request_versions = {}
        self.addCleanup(self.clean_up)
        self.httpd = create_server(Path(self.directory.name) / "pruebas.db", port=0)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.httpd.server_port}"
        self.auth_headers = identity(self.base)

    def clean_up(self):
        if hasattr(self, "thread"):
            self.httpd.shutdown()
            self.thread.join(timeout=5)
            self.httpd.server_close()
        server.DB = self.original_db
        server.ROOT = self.original_root
        gc.collect()
        self.directory.cleanup()

    def request(self, path, data=None, expected=200, method=None):
        request = Request(self.base + path,
                          data=None if data is None else json.dumps(data).encode(),
                          headers={**self.auth_headers,"X-Request-ID":uuid.uuid4().hex}, method=method)
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            body = response.read()
            self.assertEqual(response.status, expected, (path, body[:200]))
            return body, response.headers

    def state(self):
        # Verificar HTTP operativo; para aserciones historicas usar lectura interna.
        # No existe una ruta HTTP que exponga history=True.
        self.operational_state()
        return server.state(history=True)

    def operational_state(self):
        return json.loads(self.request('/api/state')[0])

    def action(self, action, data, expected=200):
        if action in ('pick','undo') and isinstance(data,dict) and 'version' not in data:
            line=next((o for o in server.state(history=True)['orders'] if o['id']==data.get('id')),None)
            data={**data,'version':line['version'] if line else 0}
        if action == 'order' and isinstance(data, dict) and 'session_id' not in data:
            request_id = data.get('request_id')
            sessions = self.state()['sessions']
            current = next((s['id'] for s in sessions if s['table_no'] == data.get('table') and s['closed'] is None), None)
            session = self.request_sessions.setdefault(request_id, current)
            data = {**data, 'session_id': session}
        if action == 'order' and isinstance(data, dict) and 'table_version' not in data:
            version = self.state()['table_versions'].get(data.get('table'), 0)
            version = self.request_versions.setdefault(data.get('request_id'), version)
            data = {**data, 'table_version': version}
        return json.loads(self.request("/api/" + action, data, expected)[0])

    def order(self, table, *items, pause=False):
        before = {o["id"] for o in self.state()["orders"]}
        self.action("order", {"table": table, "pause": pause, "request_id": uuid.uuid4().hex,
                              "items": [{"name": n, "qty": q} for n, q in items]})
        return [o for o in self.state()["orders"] if o["id"] not in before]

    def batch(self, line):
        return next(b for b in self.state()["batches"] if b["id"] == line["batch"])

    def line(self, line):
        return next(o for o in self.state()["orders"] if o["id"] == line["id"])

    def pick(self, line, expected=200):
        self.action("pick", {"id": line["id"]}, expected)
