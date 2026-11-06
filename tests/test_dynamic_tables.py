"""Mesas dinámicas: configuración inicial, alta/retirada desde PDA y TPV, protección de actividad."""
import json
import shutil
import sqlite3
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import security
import server
from erp_simulation import SimulationWorkspace
from http_fixture import IsolatedHTTPCase
from test_tpv_integration import Client, PASSWORD


class DynamicTables(unittest.TestCase):
    def setUp(self):
        self.original_db = server.DB
        self.simulation = SimulationWorkspace(keep=True)
        self.addCleanup(shutil.rmtree, self.simulation.path.parent, True)
        self.start()
        for name, role in [('dadmin', 'admin'), ('dpda', 'waiter'), ('dtpv', 'waiter'), ('dbarra', 'barra')]:
            security.provision(name, PASSWORD, role, can_cancel=role == 'waiter')
        self.admin, self.pda, self.tpv, self.barra = Client(self, 'dadmin'), Client(self, 'dpda'), Client(self, 'dtpv', tpv=True), Client(self, 'dbarra')

    def start(self):
        self.httpd = self.simulation.create_server()
        self.thread = threading.Thread(target=self.httpd.serve_forever)
        self.thread.start()
        self.base = f'http://127.0.0.1:{self.httpd.server_port}'

    def stop(self):
        self.httpd.shutdown(); self.thread.join(); self.httpd.server_close()

    def tearDown(self):
        self.stop()
        server.DB = self.original_db

    def tables(self, client=None):
        return {t['label']: t for t in (client or self.pda).call('/api/erp/tables')['tables']}

    def serve(self, label):
        t = self.tables()[label]
        order = self.pda.pda_order(t['table'], [{'name': 'Caña estrella levante', 'qty': 1}])
        self.barra.call('/api/pick', {'id': order['order_ids'][0], 'version': 0})
        return self.tables()[label]

    # ------------------------------------------------------------ configuración inicial
    def test_initial_configuration_three_zones_34_tables(self):
        tables = self.pda.call('/api/erp/tables')['tables']
        by_zone = {}
        for t in tables:
            by_zone.setdefault(t['zone'], []).append(t['label'])
        self.assertEqual(list(by_zone), ['Salón pequeño', 'Salón grande', 'Terraza'])
        self.assertEqual(by_zone['Salón pequeño'], [f'P{i}' for i in range(1, 8)])
        self.assertEqual(by_zone['Salón grande'], [f'G{i}' for i in range(1, 19)])
        self.assertEqual(by_zone['Terraza'], [f'T{i}' for i in range(1, 10)])
        self.assertEqual(len(tables), 34)
        self.assertTrue(all(t['x'] is None and t['y'] is None for t in tables))      # posiciones opcionales
        labels = self.pda.call('/api/state')['table_labels']
        self.assertEqual((labels['1'], labels['8'], labels['26'], len(labels)), ('P1', 'G1', 'T1', 34))
        state = self.pda.call('/api/state')
        self.pda.call('/api/order', {'table': 35, 'session_id': None, 'table_version': 0, 'request_id': uuid.uuid4().hex, 'pause': False,
                                     'items': [{'name': 'Croquetas', 'qty': 1}]}, 409)   # 35 no es una mesa registrada
        self.assertEqual(state['revision'], self.pda.call('/api/state')['revision'])

    # ------------------------------------------------------------ alta
    def test_add_from_pda_and_tpv_assigns_free_numbers_and_works_everywhere(self):
        first = self.pda.call('/api/erp/tables', {'zone': 'Salón grande'})
        self.assertEqual((first['table'], first['label']), (35, 'G19'))
        second = self.tpv.call('/api/erp/tables', {'zone': 'Terraza', 'label': 'T-Toldo'})
        self.assertEqual(second['table'], 36)
        third = self.tpv.call('/api/erp/tables', {'zone': 'Barra exterior'})                 # zona nueva
        self.assertEqual(third['label'], 'BE1')
        self.assertEqual(len(self.tables(self.admin)), 37)
        self.assertEqual(self.pda.call('/api/erp/floor')['zones'], ['Salón pequeño', 'Salón grande', 'Terraza', 'Barra exterior'])
        # La mesa nueva funciona en todo el circuito: comanda, KDS, cobro y cierre.
        order = self.pda.pda_order(36, [{'name': 'Pulpo al horno', 'qty': 1}])
        self.assertEqual(self.barra.call('/api/state')['table_labels']['36'], 'T-Toldo')
        self.barra.call('/api/pick', {'id': order['order_ids'][0], 'version': 0})
        row = self.tables()['T-Toldo']
        self.admin.call(f"/api/erp/accounts/{row['account_id']}/payments", {'method': 'card', 'amount_cents': row['balance_cents']})
        self.pda.call('/api/close-table', {'table': 36, 'session_id': row['session_id']})
        bill = self.admin.call('/api/erp/tables/36')
        self.assertEqual((bill['label'], bill['zone']), ('T-Toldo', 'Terraza'))
        events = [json.loads(e['info']) for e in self.admin.call('/api/audit')['events'] if e['kind'] == 'erp_table_added']
        self.assertEqual([e['label'] for e in events], ['G19', 'T-Toldo', 'BE1'])

    def test_duplicates_idempotency_and_concurrent_adds(self):
        self.pda.call('/api/erp/tables', {'zone': 'Terraza', 'label': 'T3'}, 409)              # etiqueta activa
        self.pda.call('/api/erp/tables', {'zone': ' ', 'label': 'X1'}, 400)
        self.barra.call('/api/erp/tables', {'zone': 'Terraza'}, 403)                         # cocina/barra no gestionan sala
        rid = uuid.uuid4().hex
        a = self.pda.call('/api/erp/tables', {'zone': 'Terraza'}, request_id=rid)
        self.assertEqual(self.pda.call('/api/erp/tables', {'zone': 'Terraza'}, request_id=rid), a)   # reintento: misma mesa
        self.assertEqual(sum(t['zone'] == 'Terraza' for t in self.tables().values()), 10)
        with ThreadPoolExecutor(6) as pool:
            created = list(pool.map(lambda i: (self.pda if i % 2 else self.tpv).call('/api/erp/tables', {'zone': 'Salón grande'}), range(6)))
        numbers, labels = [c['table'] for c in created], [c['label'] for c in created]
        self.assertEqual(len(set(numbers)), 6)
        self.assertEqual(len(set(labels)), 6)
        all_labels = [t['label'] for t in self.pda.call('/api/erp/tables')['tables']]
        self.assertEqual(len(all_labels), len(set(all_labels)))

    # ------------------------------------------------------------ retirada
    def test_retire_only_free_tables_and_keep_history(self):
        row = self.serve('G5')
        self.tpv.call(f"/api/erp/tables/{row['table']}/retire", {}, 409)                        # ocupada
        self.admin.call(f"/api/erp/accounts/{row['account_id']}/payments", {'method': 'cash', 'amount_cents': row['balance_cents']})
        self.pda.call('/api/close-table', {'table': row['table'], 'session_id': row['session_id']})
        self.tpv.call(f"/api/erp/tables/{row['table']}/retire", {})
        self.assertNotIn('G5', self.tables())
        self.assertNotIn(str(row['table']), self.pda.call('/api/state')['table_labels'])
        # Historial y cuentas intactos; la mesa retirada no admite comandas.
        detail = self.admin.call(f"/api/erp/tables/{row['table']}")
        self.assertEqual((detail['label'], detail['active']), ('G5', False))
        account = self.admin.call(f"/api/erp/accounts/{row['account_id']}")
        self.assertEqual((account['account']['status'], account['paid_cents'], len(account['payments'])), ('settled', row['balance_cents'], 1))
        state = self.pda.call('/api/state')
        self.pda.call('/api/order', {'table': row['table'], 'session_id': None, 'table_version': state['table_versions'][str(row['table'])],
                                     'request_id': uuid.uuid4().hex, 'pause': False, 'items': [{'name': 'Croquetas', 'qty': 1}]}, 409)
        # Su número no se reasigna; su etiqueta sí puede usarse en otra mesa nueva.
        new = self.pda.call('/api/erp/tables', {'zone': 'Salón grande', 'label': 'G5'})
        self.assertNotEqual(new['table'], row['table'])
        self.admin.call(f"/api/erp/tables/{row['table']}/restore", {}, 409)                    # G5 ya está activa
        self.pda.call(f"/api/erp/tables/{new['table']}/retire", {})
        self.pda.call(f"/api/erp/tables/{row['table']}/restore", {}, 403)                      # recuperar: encargado/administración
        self.admin.call(f"/api/erp/tables/{row['table']}/restore", {})
        self.assertEqual(self.tables()['G5']['table'], row['table'])
        kinds = [e['kind'] for e in self.admin.call('/api/audit')['events']]
        self.assertEqual((kinds.count('erp_table_retired'), kinds.count('erp_table_restored')), (2, 1))

    def test_table_with_unpaid_debt_cannot_be_retired(self):
        row = self.serve('T4')
        self.admin.call(f"/api/erp/accounts/{row['account_id']}/incident", {'reason': 'Se marcharon'})
        self.assertEqual(self.tables()['T4']['status'], 'debt')
        self.pda.call(f"/api/erp/tables/{row['table']}/retire", {}, 409)
        self.admin.call(f"/api/erp/accounts/{row['account_id']}/payments", {'method': 'cash', 'amount_cents': row['balance_cents']})
        self.pda.call(f"/api/erp/tables/{row['table']}/retire", {})

    # ------------------------------------------------------------ persistencia y migración
    def test_changes_persist_after_restart(self):
        added = self.pda.call('/api/erp/tables', {'zone': 'Terraza'})
        self.pda.call('/api/erp/tables/3/retire', {})
        self.stop(); self.start()
        tables = self.tables()
        self.assertIn(added['label'], tables)
        self.assertNotIn('P3', tables)
        self.assertEqual(len(tables), 34)

    def test_migration_keeps_tables_with_activity(self):
        """Simula una base anterior (plano S1–S20/T1–T15) con actividad en las mesas 7 y 21."""
        self.stop()
        with closing(sqlite3.connect(self.simulation.path)) as db, db:
            db.execute('DROP TABLE erp_tables')
            db.execute('''CREATE TABLE erp_floor (table_no INTEGER PRIMARY KEY, zone TEXT NOT NULL, label TEXT NOT NULL,
                          x INTEGER NOT NULL, y INTEGER NOT NULL, w INTEGER NOT NULL, h INTEGER NOT NULL, shape TEXT NOT NULL)''')
            db.executemany('INSERT INTO erp_floor VALUES(?,?,?,?,?,?,?,?)',
                           [(n, 'Salón' if n <= 20 else 'Terraza', f'S{n}' if n <= 20 else f'T{n - 20}', 100, 100, 120, 120, 'square') for n in range(1, 36)])
            db.execute("UPDATE erp_meta SET value='15' WHERE key='version'")
            db.execute('INSERT INTO table_sessions(table_no,opened,closed) VALUES(7,1,2),(21,3,4)')
            sessions = db.execute('SELECT id,table_no,opened,closed FROM table_sessions ORDER BY id').fetchall()
        self.start()
        tables = {t['label']: t for t in self.admin.call('/api/erp/tables')['tables']}
        self.assertEqual((tables['S7']['table'], tables['S7']['zone'], tables['S7']['x']), (7, 'Salón', 100))   # sin sobrescribir
        self.assertEqual((tables['T1']['table'], tables['T1']['zone']), (21, 'Terraza'))
        self.assertNotEqual(tables['P7']['table'], 7)
        self.assertEqual(len(tables), 35)                                  # 2 conservadas + 33 nuevas (T1 ya existía)
        self.assertEqual(len({t['table'] for t in tables.values()}), 35)
        with closing(sqlite3.connect(self.simulation.path)) as db:
            self.assertEqual(db.execute('SELECT id,table_no,opened,closed FROM table_sessions ORDER BY id').fetchall(), sessions)
            self.assertIn('BETWEEN 1 AND 9999', db.execute("SELECT sql FROM sqlite_master WHERE name='table_sessions'").fetchone()[0])
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])


class ClassicAppKeepsFixedTables(IsolatedHTTPCase):
    def test_without_erp_tables_are_still_1_to_35(self):
        self.action('order', {'table': 36, 'request_id': uuid.uuid4().hex, 'items': [{'name': 'Croquetas', 'qty': 1}]}, 400)
        self.assertNotIn('table_labels', self.operational_state())


if __name__ == '__main__':
    unittest.main()
