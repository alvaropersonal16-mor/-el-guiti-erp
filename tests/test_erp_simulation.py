import sqlite3
import unittest
import json
import threading
import subprocess
import sys
import tempfile
import shutil
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from contextlib import closing

import server
from run_demo import create_server
from erp_simulation import SimulationWorkspace


class SimulationIsolation(unittest.TestCase):
    def test_new_database_is_owned_and_removed(self):
        original_db = server.DB
        self.addCleanup(setattr, server, 'DB', original_db)
        with SimulationWorkspace() as simulation:
            path = simulation.path
            self.assertTrue(path.exists())
            simulation.verify()
            httpd = simulation.create_server()
            httpd.server_close()
            simulation.verify()
            # Reabrir la misma base de prueba tras detener el servidor.
            httpd = simulation.create_server()
            httpd.server_close()
        self.assertFalse(path.exists())

    def test_replaced_or_missing_database_is_rejected(self):
        with SimulationWorkspace() as simulation:
            with closing(sqlite3.connect(simulation.path)) as db, db:
                db.execute("UPDATE erp_simulation_identity SET token='otro'")
            with self.assertRaises(ValueError):
                simulation.create_server()
            simulation.path.unlink()
            with self.assertRaises(ValueError):
                simulation.create_server()
            self.assertFalse(simulation.path.exists())

    def test_independent_workspaces_have_distinct_identity(self):
        with SimulationWorkspace() as first, SimulationWorkspace() as second:
            self.assertNotEqual(first.path, second.path)
            first.verify()
            second.verify()

    def test_preserved_simulation_reopens_in_another_process(self):
        original_db = server.DB
        self.addCleanup(setattr, server, 'DB', original_db)
        simulation = SimulationWorkspace(keep=True)
        directory = simulation.path.parent.resolve()
        self.assertEqual(directory.parent, Path(tempfile.gettempdir()).resolve())
        self.assertTrue(directory.name.startswith('el-guiti-erp-'))
        try:
            httpd = simulation.create_server()
            httpd.server_close()
            with closing(sqlite3.connect(simulation.path)) as db, db:
                db.execute("UPDATE erp_products SET price_cents=123 WHERE id=(SELECT id FROM erp_products LIMIT 1)")
            simulation.close()
            script = ('import sys; from erp_simulation import SimulationWorkspace; '
                      'w=SimulationWorkspace(resume=sys.argv[1]); s=w.create_server(); s.server_close(); '
                      'import sqlite3; c=sqlite3.connect(w.path); '
                      'print(c.execute("SELECT count(*) FROM erp_products WHERE price_cents=123").fetchone()[0]); c.close(); w.close()')
            result = subprocess.run([sys.executable, '-B', '-c', script, str(directory)], capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), '1')
            with tempfile.TemporaryDirectory(prefix='el-guiti-erp-') as other:
                with self.assertRaises(ValueError):
                    SimulationWorkspace(resume=other)
        finally:
            # Solo la carpeta temporal creada y comprobada por este test.
            shutil.rmtree(directory)

    def test_other_database_or_interface_rejected_before_creation(self):
        with SimulationWorkspace() as simulation:
            other = simulation.path.parent / 'ajena.db'
            with self.assertRaises(ValueError):
                create_server(other, port=0, erp_workspace=simulation)
            with self.assertRaises(ValueError):
                create_server(simulation.path, host='0.0.0.0', port=0, erp_workspace=simulation)
            self.assertFalse(other.exists())

    def test_erp_not_enabled_on_normal_app(self):
        app = server.create_app()
        self.assertFalse(app.config['ERP_SIMULATION'])

    def test_simulated_routes_are_guarded_and_loopback_only(self):
        original_db = server.DB
        self.addCleanup(setattr, server, 'DB', original_db)
        with SimulationWorkspace() as simulation:
            httpd = simulation.create_server(local_demo=True)
            thread = threading.Thread(target=httpd.serve_forever)
            thread.start()
            try:
                base = f'http://127.0.0.1:{httpd.server_port}'
                with urlopen(base + '/api/erp/status') as response:
                    self.assertEqual(json.load(response)['payments'], 'simulated')
                with urlopen(base + '/api/erp/products') as response:
                    data = json.load(response)
                    self.assertTrue(data['simulation'])
                    self.assertTrue(data['products'])
                    self.assertTrue(all(type(p['price_cents']) is int for p in data['products']))
                with self.assertRaises(HTTPError) as rejected:
                    urlopen(Request(base + '/api/erp/status', headers={'Host': 'example.org'}))
                self.assertEqual(rejected.exception.code, 403)
                rejected.exception.close()
            finally:
                httpd.shutdown()
                thread.join()
                httpd.server_close()

    def test_catalogue_is_persistent_across_restart_without_reseeding(self):
        original_db = server.DB
        self.addCleanup(setattr, server, 'DB', original_db)
        with SimulationWorkspace() as simulation:
            httpd = simulation.create_server()
            httpd.server_close()
            with closing(sqlite3.connect(simulation.path)) as db, db:
                product_id = db.execute('SELECT id FROM erp_products LIMIT 1').fetchone()[0]
                db.execute('UPDATE erp_products SET price_cents=123 WHERE id=?', (product_id,))
            httpd = simulation.create_server()
            httpd.server_close()
            with closing(sqlite3.connect(simulation.path)) as db:
                self.assertEqual(db.execute('SELECT price_cents FROM erp_products WHERE id=?', (product_id,)).fetchone()[0], 123)

    def test_simulation_rejects_old_synthetic_catalog_without_migrating(self):
        original_db=server.DB
        self.addCleanup(setattr,server,'DB',original_db)
        with SimulationWorkspace() as simulation:
            httpd=simulation.create_server()
            httpd.server_close()
            with closing(sqlite3.connect(simulation.path)) as db, db:
                db.execute("UPDATE erp_products SET name='Producto cocina 01' WHERE id=(SELECT id FROM erp_products LIMIT 1)")
            with self.assertRaises(ValueError):
                simulation.create_server()
            with closing(sqlite3.connect(simulation.path)) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM erp_products WHERE name='Producto cocina 01'").fetchone()[0],1)

    def test_account_migration_is_idempotent_and_open_account_is_unique(self):
        original_db = server.DB
        self.addCleanup(setattr, server, 'DB', original_db)
        with SimulationWorkspace() as simulation:
            httpd = simulation.create_server()
            httpd.server_close()
            with closing(sqlite3.connect(simulation.path)) as db, db:
                db.execute('PRAGMA foreign_keys=ON')
                db.execute('INSERT INTO table_sessions(table_no,opened) VALUES(1,0)')
                db.execute('INSERT INTO erp_accounts(session_id,created) VALUES(1,0)')
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute('INSERT INTO erp_accounts(session_id,created) VALUES(1,0)')
                db.execute("UPDATE erp_accounts SET status='settled' WHERE session_id=1")
                db.execute('INSERT INTO erp_accounts(session_id,created) VALUES(1,1)')
            httpd = simulation.create_server()
            httpd.server_close()
            with closing(sqlite3.connect(simulation.path)) as db:
                self.assertEqual(db.execute('SELECT count(*) FROM erp_accounts').fetchone()[0], 2)
                self.assertEqual(db.execute('SELECT count(*) FROM erp_charges').fetchone()[0], 0)
                self.assertFalse(db.execute('PRAGMA foreign_key_check').fetchall())


if __name__ == '__main__':
    unittest.main()
