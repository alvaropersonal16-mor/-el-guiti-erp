"""Smoke HTTP con SQLite temporal; no utiliza /api/reset ni datos reales."""
import gc
import contextlib
import json
import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from run_demo import create_server
from auth_helper import identity


class PrototypeSmoke(unittest.TestCase):
    def test_cli_start_and_graceful_exit(self):
        project_root = Path(__file__).resolve().parents[1]
        process = subprocess.Popen(
            [sys.executable, "-u", str(project_root / "run_demo.py"), "--port", "0"],
            cwd=project_root, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0)
        try:
            # El lanzador imprime la ruta y tres URLs antes de servir HTTP.
            lines = [process.stdout.readline().strip() for _ in range(5)]
            self.assertTrue(lines[0].startswith("Base TEMPORAL: "), lines)
            db_path = Path(lines[0].split(": ", 1)[1])
            with urlopen(lines[2].split("/?")[0], timeout=5) as response:
                self.assertIn('EL GUITI', response.read().decode())
            process.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGINT)
            stdout, stderr = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 0, stderr)
            self.assertIn("Prueba finalizada", stdout)
            self.assertFalse(db_path.parent.exists())
        finally:
            if process.poll() is None:
                process.kill()
            process.communicate(timeout=10)

    def start_server(self, db_path):
        self.httpd = create_server(db_path, port=0)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.auth_headers = identity(self.base)

    def stop_server(self):
        self.httpd.shutdown()
        self.thread.join(timeout=5)
        self.httpd.server_close()
        gc.collect()
        self.assertFalse(self.thread.is_alive())

    def request(self, route, payload=None, expected=200):
        if route=='/api/pick':
            import server
            line=next(o for o in server.state(history=True)['orders'] if o['id']==payload['id'])
            payload={**payload,'version':line['version']}
        request = Request(self.base + route,
                          data=None if payload is None else json.dumps(payload).encode(),
                          headers={**self.auth_headers,"X-Request-ID":uuid.uuid4().hex})
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            self.assertEqual(response.status, expected)
            data = response.read().decode("utf-8")
        return json.loads(data) if route.startswith("/api/") else data

    def test_order_pick_activation_and_restart(self):
        with tempfile.TemporaryDirectory(prefix="el-guiti-smoke-") as directory:
            db_path = Path(directory) / "pruebas.db"
            self.start_server(db_path)
            try:
                state = self.request("/api/state")
                self.assertEqual(state["orders"], [])
                self.assertEqual(len(state["menu"]), 113)
                for view in ("pda", "cocina", "montaditos"):
                    self.assertIn('<html lang="es">', self.request(f"/?view={view}"))
                self.request("/api/order", {"table": 7, "session_id": None, "table_version": 0, "request_id": uuid.uuid4().hex, "items": [
                    {"name": "Almeja Chirla (Ración)", "qty": 2},
                    {"name": "Croquetas", "qty": 3},
                    {"name": "Montadito de lomo (Solo)", "qty": 4}]})
                state = self.request("/api/state")
                self.assertEqual(len(state["orders"]), 3)
                self.assertEqual([o["qty"] for o in state["orders"]], [2, 3, 4])
                self.assertTrue(all(o["table_no"] == 7 for o in state["orders"]))
                self.assertEqual(state["batches"][0]["activated"], 0)
                almejas, croquetas, montadito = state["orders"]
                self.request("/api/pick", {"id": montadito["id"]}, expected=400)
                self.request("/api/pick", {"id": almejas["id"]})
                state = self.request("/api/state")
                self.assertNotIn(almejas['id'], [o['id'] for o in state['orders']])
                self.assertIn(croquetas['id'], [o['id'] for o in state['orders']])
                self.assertEqual(state["batches"][0]["activated"], 0)
                self.request("/api/pick", {"id": croquetas["id"]})
                state = self.request("/api/state")
                self.assertEqual(state["batches"][0]["activated"], 1)
                self.assertEqual([o['id'] for o in state['orders']], [montadito['id']])
                self.request("/api/pick", {"id": montadito["id"]})
                before_restart = self.request("/api/state")
                self.assertEqual(before_restart['orders'], [])
                self.assertEqual(before_restart['batches'], [])
                self.assertEqual(before_restart['commands'], [])
            finally:
                self.stop_server()
            self.start_server(db_path)
            try:
                after_restart = self.request("/api/state")
                for key in ("orders", "batches", "events"):
                    self.assertEqual(before_restart[key], after_restart[key])
                with contextlib.closing(sqlite3.connect(db_path)) as connection:
                    self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                    self.assertEqual(connection.execute("SELECT COUNT(*) FROM orders").fetchone()[0], 3)
                    self.assertEqual(connection.execute('SELECT COUNT(*) FROM orders WHERE picked IS NOT NULL').fetchone()[0], 3)
                del connection
            finally:
                self.stop_server()
        self.assertFalse(db_path.exists())

    def test_busy_port_fails_without_creating_second_database(self):
        with tempfile.TemporaryDirectory(prefix="el-guiti-port-") as directory:
            self.start_server(Path(directory) / "primera.db")
            try:
                second_db = Path(directory) / "segunda.db"
                with self.assertRaises(OSError):
                    create_server(second_db, port=self.httpd.server_port)
                self.assertFalse(second_db.exists())
            finally:
                self.stop_server()


if __name__ == "__main__":
    unittest.main()
