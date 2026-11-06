"""Plano de sala, familias con icono y permiso de cobro para PDA (/pda) y TPV (/tpv)."""
import json
import threading
import unittest
import uuid

import security
import server
from erp_simulation import SimulationWorkspace
from test_tpv_integration import Client, PASSWORD


class POSBackend(unittest.TestCase):
    def setUp(self):
        self.original_db = server.DB
        self.simulation = SimulationWorkspace()
        self.httpd = self.simulation.create_server()
        for name, role in [('padmin', 'admin'), ('pwaiter', 'waiter'), ('pwaiter2', 'waiter'), ('pbarra', 'barra')]:
            security.provision(name, PASSWORD, role, can_cancel=role == 'waiter')
        self.thread = threading.Thread(target=self.httpd.serve_forever)
        self.thread.start()
        self.base = f'http://127.0.0.1:{self.httpd.server_port}'
        self.admin, self.waiter, self.waiter2, self.barra = Client(self, 'padmin'), Client(self, 'pwaiter'), Client(self, 'pwaiter2'), Client(self, 'pbarra')
        self.users = {u['username']: u['id'] for u in self.admin.call('/api/erp/permissions/manager')['users']}

    def tearDown(self):
        self.httpd.shutdown()
        self.thread.join()
        self.httpd.server_close()
        server.DB = self.original_db
        self.simulation.close()

    def served_table(self, number):
        order = self.waiter.pda_order(number, [{'name': 'Caña estrella levante', 'qty': 2}])
        self.barra.call('/api/pick', {'id': order['order_ids'][0], 'version': 0})
        return next(t for t in self.waiter.call('/api/erp/tables')['tables'] if t['table'] == number)

    # ------------------------------------------------------------ plano
    def test_default_floor_has_every_table_in_zones(self):
        floor = self.waiter.call('/api/erp/floor')
        self.assertEqual(floor['zones'], ['Salón pequeño', 'Salón grande', 'Terraza'])
        self.assertEqual(sorted(t['table'] for t in floor['tables']), list(range(1, 35)))
        self.assertEqual(next(t for t in floor['tables'] if t['table'] == 7)['label'], 'P7')
        self.assertEqual(next(t for t in floor['tables'] if t['table'] == 26)['label'], 'T1')
        self.barra.call('/api/erp/floor', expected=403)

    def test_floor_edit_requires_manager_validates_and_is_audited(self):
        table = next(t for t in self.admin.call('/api/erp/floor')['tables'] if t['table'] == 3)
        moved = {**table, 'x': 500, 'y': 600, 'zone': 'Barra', 'label': 'B1', 'shape': 'round'}
        self.waiter.call('/api/erp/floor', {'tables': [moved]}, 403)
        for bad in ({**moved, 'x': 1001}, {**moved, 'w': 10}, {**moved, 'shape': 'hexagon'}, {**moved, 'label': ''}):
            self.admin.call('/api/erp/floor', {'tables': [bad]}, 400)
        self.admin.call('/api/erp/floor', {'tables': [{**moved, 'table': 36}]}, 404)            # mesa no registrada
        self.admin.call('/api/erp/floor', {'tables': [moved, moved]}, 400)
        self.admin.call('/api/erp/floor', {'tables': [{**moved, 'label': 'P4'}]}, 409)        # etiqueta duplicada
        rid = uuid.uuid4().hex
        first = self.admin.call('/api/erp/floor', {'tables': [moved]}, request_id=rid)
        self.assertEqual(self.admin.call('/api/erp/floor', {'tables': [moved]}, request_id=rid), first)
        floor = self.waiter.call('/api/erp/floor')
        self.assertEqual(floor['zones'], ['Salón pequeño', 'Barra', 'Salón grande', 'Terraza'])
        self.assertEqual({k: v for k, v in next(t for t in floor['tables'] if t['table'] == 3).items()}, moved)
        self.assertEqual(sum(e['kind'] == 'erp_floor_saved' for e in self.admin.call('/api/audit')['events']), 1)
        users = self.users
        self.admin.call('/api/erp/permissions/manager', {'user_id': users['pwaiter'], 'enabled': True})
        self.waiter.call('/api/erp/floor', {'tables': [{**moved, 'x': 100}]})

    # ------------------------------------------------------------ familias
    def test_categories_have_icons_and_new_category_is_created_from_carta(self):
        categories = {c['name']: c for c in self.waiter.call('/api/erp/products')['categories']}
        self.assertEqual(categories['Bebidas']['icon'], '🍺')
        self.assertEqual(len(categories), 8)
        self.admin.call('/api/erp/menu/products', {'name': 'Tarta de queso', 'category': 'Postres', 'station': 'cocina', 'price_cents': 450})
        categories = {c['name']: c for c in self.waiter.call('/api/erp/products')['categories']}
        self.assertIn('Postres', categories)
        self.waiter.call('/api/erp/menu/categories', {'name': 'Postres', 'icon': '🍰'}, 403)
        self.admin.call('/api/erp/menu/categories', {'name': 'Postres', 'icon': '🍰', 'color': '#AA3366'})
        self.admin.call('/api/erp/menu/categories', {'name': 'Postres', 'color': 'rojo'}, 400)
        self.admin.call('/api/erp/menu/categories', {'name': 'Inexistente', 'icon': '🍰'}, 404)
        cat = next(c for c in self.admin.call('/api/erp/menu')['categories'] if c['name'] == 'Postres')
        self.assertEqual((cat['icon'], cat['color']), ('🍰', '#aa3366'))
        event = next(e for e in self.admin.call('/api/audit')['events'] if e['kind'] == 'erp_category_changed')
        self.assertEqual(json.loads(event['info'])['after'], {'icon': '🍰', 'color': '#aa3366'})

    # ------------------------------------------------------------ permiso de cobro
    def test_charging_requires_cashier_permission_granted_from_erp(self):
        row = self.served_table(4)
        pay = f"/api/erp/accounts/{row['account_id']}/payments"
        self.assertFalse(self.waiter.call('/api/erp/status')['cashier'])
        self.assertTrue(self.admin.call('/api/erp/status')['cashier'])
        self.waiter.call(pay, {'method': 'cash', 'amount_cents': 100}, 403)
        self.admin.call('/api/erp/permissions/cashier', {'user_id': self.users['pwaiter'], 'enabled': True})
        self.assertTrue(self.waiter.call('/api/erp/status')['cashier'])
        self.waiter.call(pay, {'method': 'cash', 'amount_cents': 100})
        self.waiter2.call(pay, {'method': 'card', 'amount_cents': 100}, 403)                    # el otro camarero no
        self.admin.call('/api/erp/permissions/cashier', {'user_id': self.users['pwaiter'], 'enabled': False})
        self.waiter.call(pay, {'method': 'cash', 'amount_cents': 100}, 403)                     # retirada inmediata
        self.waiter.call('/api/erp/permissions/cashier', {'user_id': self.users['pwaiter'], 'enabled': True}, 403)
        users = {u['username']: u for u in self.admin.call('/api/erp/permissions/manager')['users']}
        self.assertEqual((users['pwaiter']['cashier'], users['pwaiter2']['cashier']), (0, 0))
        events = [json.loads(e['info']) for e in self.admin.call('/api/audit')['events'] if e['kind'] == 'erp_cashier_permission']
        self.assertEqual([e['enabled'] for e in events], [True, False])
        # El encargado cobra sin permiso de cobro explícito.
        self.admin.call('/api/erp/permissions/manager', {'user_id': self.users['pwaiter2'], 'enabled': True})
        self.waiter2.call(pay, {'method': 'card', 'amount_cents': 100})

    def test_debt_still_blocks_close_and_waiter_cannot_release(self):
        row = self.served_table(6)
        self.admin.call('/api/erp/permissions/cashier', {'user_id': self.users['pwaiter'], 'enabled': True})
        self.waiter.call('/api/close-table', {'table': 6, 'session_id': row['session_id']}, 409)
        self.waiter.call(f"/api/erp/accounts/{row['account_id']}/incident", {'reason': 'se fue'}, 403)
        self.waiter.call(f"/api/erp/accounts/{row['account_id']}/payments", {'method': 'cash', 'amount_cents': row['balance_cents']})
        self.waiter.call('/api/close-table', {'table': 6, 'session_id': row['session_id']})

    def test_new_interfaces_are_served(self):
        for path in ('/pda', '/pos/core.js', '/pos/pda.js', '/pos/pda.css', '/tpv', '/tpv/tpv.js', '/erp/erp_floor.js'):
            with self.waiter.opener.open(self.base + path) as response:
                self.assertEqual(response.status, 200)
        self.waiter.call('/pos/server.py', expected=404)


if __name__ == '__main__':
    unittest.main()
