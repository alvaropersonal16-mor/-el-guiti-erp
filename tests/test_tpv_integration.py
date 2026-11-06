"""ERP-16: circuito PDA/TPV → cocina/montaditos/barra → cuenta → cobro → ERP.

Base aislada y temporal, usuarios y carta ficticios, sesiones reales con cookie y CSRF.
"""
import json
import threading
import unittest
import uuid
from http.cookiejar import CookieJar
from urllib.error import HTTPError
from urllib.request import Request, build_opener, HTTPCookieProcessor

import security
import server
from erp_catalog import SIMULATED_CATALOG as CATALOG
from erp_simulation import SimulationWorkspace

PASSWORD = 'fictitious-password-123'
KITCHEN = next(p[1] for p in CATALOG if p[2] == 'cocina')
MONTADITO = next(p[1] for p in CATALOG if p[2] == 'montaditos')
BAR = next(p[1] for p in CATALOG if p[2] == 'barra')


class Client:
    def __init__(self, test, username, tpv=False):
        self.test, self.tpv = test, tpv
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))
        body = json.dumps({'username': username, 'password': PASSWORD, 'device': 'dev-' + username + '-x'}).encode()
        with self.opener.open(Request(test.base + '/api/login', data=body, headers={'Content-Type': 'application/json'})) as r:
            self.csrf = json.load(r)['csrf']

    def call(self, path, data=None, expected=200, request_id=None, client=None):
        headers = {}
        if data is not None:
            headers = {'Content-Type': 'application/json', 'X-CSRF-Token': self.csrf, 'X-Request-ID': request_id or uuid.uuid4().hex}
        client = client if client is not None else ('tpv' if self.tpv else None)
        if client:
            headers['X-Client'] = client
        try:
            response = self.opener.open(Request(self.test.base + path, data=None if data is None else json.dumps(data).encode(), headers=headers))
        except HTTPError as error:
            response = error
        with response:
            payload = json.load(response)
            self.test.assertEqual(response.status, expected, (path, payload))
            return payload

    # Comanda desde TPV: la mesa y su versión salen de la vista de mesas del TPV.
    def tpv_order(self, table, items, request_id=None, expected=200):
        row = next(t for t in self.call('/api/erp/tables')['tables'] if t['table'] == table)
        rid = request_id or uuid.uuid4().hex
        body = {'table': table, 'session_id': row['session_id'], 'table_version': row['table_version'], 'request_id': rid, 'pause': False, 'items': items}
        return self.call('/api/order', body, expected, request_id=rid)

    # Comanda desde PDA: usa /api/state, igual que la PDA actual.
    def pda_order(self, table, items, request_id=None, expected=200):
        state = self.call('/api/state')
        session = next((s['id'] for s in state['sessions'] if s['table_no'] == table), None)
        rid = request_id or uuid.uuid4().hex
        body = {'table': table, 'session_id': session, 'table_version': state['table_versions'][str(table)], 'request_id': rid, 'pause': False, 'items': items}
        return self.call('/api/order', body, expected, request_id=rid)


class TPVIntegration(unittest.TestCase):
    def setUp(self):
        self.original_db = server.DB
        self.simulation = SimulationWorkspace()
        self.httpd = self.simulation.create_server()
        for name, role, cancel in [('tpvadmin', 'admin', True), ('waiter1', 'waiter', True), ('waiter2', 'waiter', False),
                                   ('kcocina', 'cocina', False), ('kmontaditos', 'montaditos', False), ('kbarra', 'barra', False)]:
            security.provision(name, PASSWORD, role, can_cancel=cancel)
        self.thread = threading.Thread(target=self.httpd.serve_forever)
        self.thread.start()
        self.base = f'http://127.0.0.1:{self.httpd.server_port}'
        self.admin = Client(self, 'tpvadmin')
        self.tpv = Client(self, 'waiter1', tpv=True)
        self.pda = Client(self, 'waiter2')
        self.cocina, self.montaditos, self.barra = Client(self, 'kcocina'), Client(self, 'kmontaditos'), Client(self, 'kbarra')
        # Cobrar exige permiso de cobro (o encargado / administración): se concede a los dos camareros.
        users = {u['username']: u['id'] for u in self.admin.call('/api/erp/permissions/manager')['users']}
        for name in ('waiter1', 'waiter2'):
            self.admin.call('/api/erp/permissions/cashier', {'user_id': users[name], 'enabled': True})

    def tearDown(self):
        self.httpd.shutdown()
        self.thread.join()
        self.httpd.server_close()
        server.DB = self.original_db
        self.simulation.close()

    def table(self, client, number):
        return next(t for t in client.call('/api/erp/tables')['tables'] if t['table'] == number)

    def lines(self, number):
        return [line for command in self.tpv.call(f'/api/erp/tables/{number}')['commands'] for line in command['lines']]

    def serve_all(self, number):
        """Recogida en los KDS reales, respetando la regla de montaditos."""
        by = {l['station']: l for l in self.lines(number)}
        self.barra.call('/api/pick', {'id': by['barra']['id'], 'version': by['barra']['version']}, request_id=uuid.uuid4().hex)
        self.cocina.call('/api/pick', {'id': by['cocina']['id'], 'version': by['cocina']['version']}, request_id=uuid.uuid4().hex)
        mont = next(l for l in self.lines(number) if l['station'] == 'montaditos')
        self.montaditos.call('/api/pick', {'id': mont['id'], 'version': mont['version']}, request_id=uuid.uuid4().hex)

    # ---------------------------------------------------------------- circuito
    def test_full_circuit_pda_and_tpv_share_one_core(self):
        # Las 34 mesas iniciales están visibles y libres.
        tables = self.admin.call('/api/erp/tables')['tables']
        self.assertEqual((len(tables), {t['status'] for t in tables}), (34, {'free'}))

        # TPV y PDA añaden a la misma visita y a la misma cuenta.
        first = self.tpv.tpv_order(5, [{'name': KITCHEN, 'qty': 2, 'note': 'sin sal'}, {'name': MONTADITO, 'qty': 1}])
        second = self.pda.pda_order(5, [{'name': BAR, 'qty': 3}])
        self.assertNotEqual(first['command_id'], second['command_id'])
        row = self.table(self.tpv, 5)
        self.assertEqual((row['status'], row['commands']), ('preparing', 2))
        self.assertEqual(row['pending'], {'cocina': 1, 'montaditos': 1, 'barra': 1})
        self.assertGreater(row['balance_cents'], 0)
        detail = self.tpv.call('/api/erp/tables/5')
        self.assertEqual([len(c['lines']) for c in detail['commands']], [2, 1])
        notes = {l['product']: l['note'] for l in self.lines(5)}
        self.assertEqual(notes[KITCHEN], 'sin sal')
        status = {l['station']: l['status'] for l in self.lines(5)}
        self.assertEqual(status, {'cocina': 'pending', 'montaditos': 'waiting', 'barra': 'pending'})
        accounts = self.admin.call('/api/erp/accounts')['accounts']
        self.assertEqual(len(accounts), 1)  # una sola cuenta para ambas comandas

        # Reglas de montaditos intactas: no salen hasta que cocina termina.
        mont = next(l for l in self.lines(5) if l['station'] == 'montaditos')
        self.montaditos.call('/api/pick', {'id': mont['id'], 'version': mont['version']}, 400)
        self.serve_all(5)
        self.assertEqual({l['status'] for l in self.lines(5)}, {'served'})
        row = self.table(self.tpv, 5)
        self.assertEqual((row['status'], sum(row['pending'].values())), ('to_charge', 0))

        # No se puede cerrar con deuda, desde ningún cliente.
        session_id = row['session_id']
        for client in (self.tpv, self.pda, self.admin):
            error = client.call('/api/close-table', {'table': 5, 'session_id': session_id}, 409)
            self.assertEqual(error['code'], 'debt_pending')
            self.assertIn('deuda pendiente', error['error'])

        # Cobro mixto desde TPV: efectivo y tarjeta; el segundo salda la cuenta.
        balance = row['balance_cents']
        cash = balance // 2
        account = row['account_id']
        self.tpv.call(f'/api/erp/accounts/{account}/payments', {'method': 'cash', 'amount_cents': cash})
        mid = self.table(self.tpv, 5)
        self.assertEqual((mid['balance_cents'], mid['status']), (balance - cash, 'to_charge'))
        self.tpv.call(f'/api/erp/accounts/{account}/payments', {'method': 'card', 'amount_cents': balance - cash})
        self.assertEqual(self.table(self.tpv, 5)['status'], 'paid')
        self.tpv.call('/api/erp/accounts/%d/payments' % account, {'method': 'cash', 'amount_cents': 1}, 409)  # sin sobrepago

        # Cierre normal ya permitido y la mesa queda libre.
        self.pda.call('/api/close-table', {'table': 5, 'session_id': session_id})
        self.assertEqual(self.table(self.tpv, 5)['status'], 'free')

        # El dashboard del ERP ve el circuito completo.
        summary = self.admin.call('/api/erp/accounts')['summary']
        self.assertEqual((summary['gross_paid_cents'], summary['balance_cents']), (balance, 0))
        live = self.admin.call('/api/erp/live')
        self.assertEqual((live['net_by_method']['cash'], live['net_by_method']['card'], live['open_tables'], live['commands']),
                         (cash, balance - cash, 0, 2))

        # Auditoría: el TPV deja su marca; la PDA no la usa.
        events = self.admin.call('/api/audit')['events']
        tpv_events = [json.loads(e['info']) for e in events if json.loads(e['info']).get('client') == 'tpv']
        self.assertTrue(any(i.get('items') for i in tpv_events))               # comanda del TPV
        self.assertTrue(any(i.get('method') == 'card' for i in tpv_events))    # cobro del TPV
        self.assertFalse(any(json.loads(e['info']).get('client') for e in events if e['actor'] == 'waiter2'))

    def test_same_request_id_from_pda_and_tpv_is_a_single_order(self):
        rid = uuid.uuid4().hex
        items = [{'name': BAR, 'qty': 1}]
        state = self.pda.call('/api/state')
        body = {'table': 3, 'session_id': None, 'table_version': state['table_versions']['3'], 'request_id': rid, 'pause': False, 'items': items}
        first = self.tpv.call('/api/order', body, request_id=rid)
        again = self.tpv.call('/api/order', body, request_id=rid)
        self.assertEqual(first, again)
        # Otro usuario no puede reutilizar el identificador, ni cambiar su contenido.
        self.pda.call('/api/order', body, 403, request_id=rid)
        self.tpv.call('/api/order', {**body, 'items': [{'name': BAR, 'qty': 2}]}, 409, request_id=rid)
        self.assertEqual(len(self.lines(3)), 1)
        self.assertEqual(self.admin.call('/api/erp/accounts')['summary']['count'], 1)

    def test_debt_blocks_normal_close_and_release_needs_manager_reason_and_audit(self):
        self.tpv.tpv_order(8, [{'name': BAR, 'qty': 2}])
        bar = self.lines(8)[0]
        self.barra.call('/api/pick', {'id': bar['id'], 'version': bar['version']}, request_id=uuid.uuid4().hex)
        row = self.table(self.tpv, 8)
        self.tpv.call(f"/api/erp/accounts/{row['account_id']}/payments", {'method': 'card', 'amount_cents': 100})
        row = self.table(self.tpv, 8)
        owed = row['balance_cents']
        self.assertGreater(owed, 0)
        self.tpv.call('/api/close-table', {'table': 8, 'session_id': row['session_id']}, 409)
        # Un camarero sin permiso de encargado no libera la mesa, ni sin motivo ni con él.
        self.tpv.call(f"/api/erp/accounts/{row['account_id']}/incident", {'reason': 'se fue'}, 403)
        self.pda.call(f"/api/erp/accounts/{row['account_id']}/incident", {'reason': 'se fue'}, 403)
        self.assertEqual(self.table(self.tpv, 8)['status'], 'to_charge')
        # La administración autoriza: exige motivo y deja auditoría.
        self.admin.call(f"/api/erp/accounts/{row['account_id']}/incident", {'reason': ' '}, 400)
        released = self.admin.call(f"/api/erp/accounts/{row['account_id']}/incident", {'reason': 'Cliente se marchó sin pagar'}, client='erp')
        self.assertEqual(released['balance_cents'], owed)
        freed = self.table(self.tpv, 8)
        self.assertEqual((freed['status'], freed['debt_cents'], freed['session_id']), ('debt', owed, None))
        self.assertEqual(self.tpv.call('/api/erp/tables/8')['debts'][0]['balance_cents'], owed)
        audit = [e for e in self.admin.call('/api/audit')['events'] if e['kind'] == 'erp_incident']
        self.assertEqual(len(audit), 1)
        info = json.loads(audit[0]['info'])
        self.assertEqual((audit[0]['actor'], info['reason'], info['balance_cents'], info['client']), ('tpvadmin', 'Cliente se marchó sin pagar', owed, 'erp'))
        # La mesa se puede volver a usar y la deuda sigue y admite cobro tardío desde el TPV.
        self.tpv.tpv_order(8, [{'name': BAR, 'qty': 1}])
        self.assertEqual(self.table(self.tpv, 8)['debt_cents'], owed)
        self.tpv.call(f"/api/erp/accounts/{row['account_id']}/payments", {'method': 'cash', 'amount_cents': owed})
        self.assertEqual(self.table(self.tpv, 8)['debt_cents'], 0)

    def test_manager_permission_allows_waiter_release(self):
        self.tpv.tpv_order(9, [{'name': BAR, 'qty': 1}])
        line = self.lines(9)[0]
        self.barra.call('/api/pick', {'id': line['id'], 'version': line['version']}, request_id=uuid.uuid4().hex)
        row = self.table(self.tpv, 9)
        users = self.admin.call('/api/erp/permissions/manager')['users']
        waiter = next(u for u in users if u['username'] == 'waiter1')
        self.admin.call('/api/erp/permissions/manager', {'user_id': waiter['id'], 'enabled': True})
        self.tpv.call(f"/api/erp/accounts/{row['account_id']}/incident", {'reason': 'Autorizado por encargado'})
        self.assertEqual(self.table(self.tpv, 9)['status'], 'debt')

    def test_tables_view_refreshes_when_another_device_changes_things(self):
        before = self.tpv.call('/api/erp/tables')['revision']
        self.pda.pda_order(12, [{'name': KITCHEN, 'qty': 1}])
        after = self.tpv.call('/api/erp/tables')
        self.assertGreater(after['revision'], before)
        self.assertEqual(next(t for t in after['tables'] if t['table'] == 12)['status'], 'preparing')
        line = self.lines(12)[0]
        self.cocina.call('/api/pick', {'id': line['id'], 'version': line['version']}, request_id=uuid.uuid4().hex)
        self.assertGreater(self.tpv.call('/api/erp/tables')['revision'], after['revision'])
        self.assertEqual(self.lines(12)[0]['status'], 'served')

    def test_stale_table_version_from_tpv_is_rejected_after_pda_closes_visit(self):
        self.tpv.tpv_order(14, [{'name': BAR, 'qty': 1}])
        stale = self.table(self.tpv, 14)
        line = self.lines(14)[0]
        self.barra.call('/api/pick', {'id': line['id'], 'version': line['version']}, request_id=uuid.uuid4().hex)
        self.pda.call('/api/erp/accounts/%d/payments' % stale['account_id'], {'method': 'cash', 'amount_cents': stale['balance_cents']})
        self.pda.call('/api/close-table', {'table': 14, 'session_id': stale['session_id']})
        rid = uuid.uuid4().hex
        body = {'table': 14, 'session_id': stale['session_id'], 'table_version': stale['table_version'], 'request_id': rid, 'pause': False, 'items': [{'name': BAR, 'qty': 1}]}
        error = self.tpv.call('/api/order', body, 409, request_id=rid)
        self.assertEqual(error['code'], 'session_conflict')
        self.assertEqual(self.table(self.tpv, 14)['status'], 'free')

    def test_cancel_pending_line_from_tpv_uses_shared_rules_and_permissions(self):
        self.tpv.tpv_order(16, [{'name': KITCHEN, 'qty': 1}, {'name': BAR, 'qty': 1}])
        before = self.table(self.tpv, 16)['balance_cents']
        target = next(l for l in self.lines(16) if l['station'] == 'barra')
        body = {'id': target['id'], 'version': target['version'], 'reason': 'customer_cancel', 'explanation': ''}
        self.pda.call('/api/cancel', body, 403)  # waiter2 no tiene permiso de anulación
        self.tpv.call('/api/cancel', body)
        after = self.table(self.tpv, 16)
        self.assertEqual(after['balance_cents'], before - target['total_cents'])
        self.assertEqual(next(l for l in self.lines(16) if l['id'] == target['id'])['status'], 'cancelled')

    def test_access_limits_and_table_bounds(self):
        self.cocina.call('/api/erp/tables', expected=403)
        self.barra.call('/api/erp/live', expected=403)
        self.admin.call('/api/erp/tables/36', expected=404)
        self.admin.call('/api/erp/tables/0', expected=404)
        for path in ('/tpv', '/tpv/tpv.js', '/tpv/tpv.css'):
            with self.admin.opener.open(self.base + path) as response:
                self.assertEqual(response.status, 200)


if __name__ == '__main__':
    unittest.main()
