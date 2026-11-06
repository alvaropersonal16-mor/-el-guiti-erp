"""Carta editable desde el ERP e impresión de pre-cuentas y comandas (simulación aislada)."""
import json
import socket
import threading
import unittest
import uuid
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import security
import server
from erp_simulation import SimulationWorkspace
from test_tpv_integration import Client, PASSWORD


class FakePrinter:
    """Impresora térmica de red mínima: acepta conexiones en 127.0.0.1 y guarda los bytes."""
    def __init__(self, port=0):
        self.sock = socket.socket()
        self.sock.bind(('127.0.0.1', port))
        self.sock.listen(5)
        self.port = self.sock.getsockname()[1]
        self.received = []
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        while True:
            try:
                connection, _ = self.sock.accept()
            except OSError:
                return
            with connection:
                data = b''
                while chunk := connection.recv(65536):
                    data += chunk
                self.received.append(data)

    def close(self):
        self.sock.close()


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class MenuAndPrinting(unittest.TestCase):
    def setUp(self):
        self.original_db = server.DB
        self.simulation = SimulationWorkspace()
        self.httpd = self.simulation.create_server(local_demo=True)
        self.thread = threading.Thread(target=self.httpd.serve_forever)
        self.thread.start()
        self.base = f'http://127.0.0.1:{self.httpd.server_port}'
        self.csrf = self.request('/api/me')['csrf']
        self.printers = []

    def tearDown(self):
        for printer in self.printers:
            printer.close()
        self.httpd.shutdown()
        self.thread.join()
        self.httpd.server_close()
        server.DB = self.original_db
        self.simulation.close()

    def request(self, path, data=None, expected=200, request_id=None):
        headers = {}
        if data is not None:
            headers = {'Content-Type': 'application/json', 'X-CSRF-Token': self.csrf, 'X-Request-ID': request_id or uuid.uuid4().hex}
        try:
            response = urlopen(Request(self.base + path, data=None if data is None else json.dumps(data).encode(), headers=headers), timeout=10)
        except HTTPError as error:
            response = error
        with response:
            body = json.load(response)
            self.assertEqual(response.status, expected, (path, body))
            return body

    def order(self, table, items, expected=200):
        state = self.request('/api/state')
        session = next((s['id'] for s in state['sessions'] if s['table_no'] == table), None)
        rid = uuid.uuid4().hex
        return self.request('/api/order', {'table': table, 'session_id': session, 'table_version': state['table_versions'][str(table)],
                                           'request_id': rid, 'pause': False, 'items': items}, expected, rid)

    def product(self, name):
        return next(p for p in self.request('/api/erp/menu')['products'] if p['name'] == name)

    def printer(self, **fields):
        fake = FakePrinter()
        self.printers.append(fake)
        body = {'name': 'Térmica %d' % fake.port, 'kind': 'network', 'host': '127.0.0.1', 'port': fake.port, 'width': 42, **fields}
        return fake, self.request('/api/erp/printers', body)['id']

    def disable_virtual(self):
        self.request('/api/erp/printers/1', {'name': 'Barra (virtual)', 'kind': 'virtual', 'bills': True, 'active': False})

    # ------------------------------------------------------------------ carta
    def test_price_change_applies_only_to_new_orders_and_is_audited(self):
        croquetas = self.product('Croquetas')
        self.order(2, [{'name': 'Croquetas', 'qty': 1}])
        self.request('/api/erp/menu/products/' + croquetas['id'], {'price_cents': 1234})
        self.order(2, [{'name': 'Croquetas', 'qty': 1}])
        charges = self.request('/api/erp/accounts/1')['charges']
        self.assertEqual([c['price_cents'] for c in charges], [croquetas['price_cents'], 1234])
        event = next(e for e in self.request('/api/audit')['events'] if e['kind'] == 'erp_product_changed')
        info = json.loads(event['info'])
        self.assertEqual((info['before'], info['after']), ({'price_cents': croquetas['price_cents']}, {'price_cents': 1234}))

    def test_new_product_is_orderable_and_routed_to_its_station(self):
        created = self.request('/api/erp/menu/products', {'name': 'Pulpo (trozo)', 'category': 'Mariscos', 'station': 'barra', 'price_cents': 450})
        menu = self.request('/api/state')['menu']
        self.assertIn({'id': created['id'], 'name': 'Pulpo (trozo)', 'station': 'barra', 'category': 'Mariscos'}, menu)
        self.order(3, [{'name': 'Pulpo (trozo)', 'qty': 4}])
        line = next(o for o in self.request('/api/state')['orders'] if o['product'] == 'Pulpo (trozo)')
        self.assertEqual((line['station'], line['qty']), ('barra', 4))
        self.assertEqual(self.request('/api/erp/accounts/1')['charged_cents'], 1800)

    def test_retired_product_rejected_history_kept_and_can_return(self):
        product = self.product('Calamar romana (Ración)')
        first = self.order(5, [{'name': product['name'], 'qty': 1}])
        self.request('/api/erp/menu/products/' + product['id'], {'active': False})
        self.assertNotIn(product['name'], [m['name'] for m in self.request('/api/state')['menu']])
        self.assertNotIn(product['name'], [p['name'] for p in self.request('/api/erp/products')['products']])
        self.order(5, [{'name': product['name'], 'qty': 1}], expected=400)
        pending = [o['id'] for o in self.request('/api/state')['orders']]
        self.assertIn(first['order_ids'][0], pending)                         # la línea ya pedida sigue
        self.request('/api/pick', {'id': first['order_ids'][0], 'version': 0})  # y cocina la puede recoger
        self.request('/api/erp/menu/products/' + product['id'], {'active': True})
        self.order(5, [{'name': product['name'], 'qty': 1}])

    def test_station_change_only_affects_new_orders(self):
        product = self.product('Patatas fritas grandes')
        self.assertEqual(product['station'], 'cocina')
        old = self.order(6, [{'name': product['name'], 'qty': 1}])
        self.request('/api/erp/menu/products/' + product['id'], {'station': 'barra'})
        new = self.order(6, [{'name': product['name'], 'qty': 1}])
        stations = {o['id']: o['station'] for o in self.request('/api/state')['orders']}
        self.assertEqual((stations[old['order_ids'][0]], stations[new['order_ids'][0]]), ('cocina', 'barra'))

    def test_validation_duplicates_and_idempotent_create(self):
        self.request('/api/erp/menu/products', {'name': 'Croquetas', 'category': 'X', 'station': 'cocina', 'price_cents': 1}, 409)
        self.request('/api/erp/menu/products', {'name': 'Nuevo', 'category': 'X', 'station': 'horno', 'price_cents': 1}, 400)
        self.request('/api/erp/menu/products', {'name': 'Nuevo', 'category': 'X', 'station': 'barra', 'price_cents': -1}, 400)
        self.request('/api/erp/menu/products', {'name': '  ', 'category': 'X', 'station': 'barra', 'price_cents': 1}, 400)
        self.request('/api/erp/menu/products/c999', {'price_cents': 1}, 404)
        rid = uuid.uuid4().hex
        body = {'name': 'Tapa del día', 'category': 'Entrantes y tapas', 'station': 'barra', 'price_cents': 300}
        first = self.request('/api/erp/menu/products', body, request_id=rid)
        self.assertEqual(self.request('/api/erp/menu/products', body, request_id=rid), first)
        self.assertEqual(sum(p['name'] == 'Tapa del día' for p in self.request('/api/erp/menu')['products']), 1)

    def test_supplement_price_and_retirement(self):
        self.request('/api/erp/menu/supplements/queso', {'price_cents': 150})
        self.request('/api/erp/menu/supplements/sin_gluten', {'name': 'Pan sin gluten', 'price_cents': 80})
        self.order(7, [{'name': 'Croquetas', 'qty': 1, 'supplements': ['queso', 'sin_gluten']}])
        extras = self.request('/api/erp/accounts/1')['charges'][0]['supplements']
        self.assertEqual(sorted((e['name'], e['price_cents']) for e in extras), [('Extra queso', 150), ('Pan sin gluten', 80)])
        self.request('/api/erp/menu/supplements/queso', {'active': False})
        self.assertNotIn('queso', [s['id'] for s in self.request('/api/erp/products')['supplements']])
        self.order(7, [{'name': 'Croquetas', 'qty': 1, 'supplements': ['queso']}], expected=400)

    # ------------------------------------------------------------------ impresión
    def test_bill_on_virtual_printer_is_idempotent_and_not_a_invoice(self):
        self.order(4, [{'name': 'Croquetas', 'qty': 2}, {'name': 'Caña estrella levante', 'qty': 3}])
        self.request('/api/erp/accounts/1/payments', {'method': 'cash', 'amount_cents': 100})
        rid = uuid.uuid4().hex
        printed = self.request('/api/erp/print/bill', {'table': 4}, request_id=rid)
        self.assertEqual((printed['status'], printed['printer']), ('printed', 'Barra (virtual)'))
        again = self.request('/api/erp/print/bill', {'table': 4}, request_id=rid)
        self.assertEqual(again['job_id'], printed['job_id'])
        files = list((self.simulation.path.parent / 'impresiones').glob('ticket-*.txt'))
        self.assertEqual(len(files), 1)
        ticket = files[0].read_text(encoding='utf-8')
        for fragment in ('PRE-CUENTA', 'Mesa P4', '2 x Croquetas', '3 x Caña estrella levante', 'TOTAL', 'Pagado', 'PENDIENTE', 'no valido como factura', 'SIMULACION'):
            self.assertIn(fragment, ticket)
        self.assertEqual(sum(e['kind'] == 'print_bill' for e in self.request('/api/audit')['events']), 1)

    def test_bill_on_network_printer_sends_escpos(self):
        self.disable_virtual()
        fake, _ = self.printer(bills=True)
        self.order(9, [{'name': 'Pulpo al horno', 'qty': 1}])
        result = self.request('/api/erp/print/bill', {'table': 9})
        self.assertEqual(result['status'], 'printed')
        data = fake.received[0]
        self.assertTrue(data.startswith(b'\x1b@\x1bt\x13'))       # inicializar + CP858
        self.assertIn(b'PRE-CUENTA', data)
        self.assertIn('Pulpo al horno'.encode('cp858'), data)
        self.assertTrue(data.endswith(b'\x1dVB\x00'))               # corte

    def test_printer_down_reports_error_and_reprint_works(self):
        self.disable_virtual()
        port = free_port()
        printer_id = self.request('/api/erp/printers', {'name': 'Apagada', 'kind': 'network', 'host': '127.0.0.1', 'port': port, 'bills': True})['id']
        self.order(10, [{'name': 'Croquetas', 'qty': 1}])
        failed = self.request('/api/erp/print/bill', {'table': 10})
        self.assertEqual(failed['status'], 'error')
        fake = FakePrinter(port)
        self.printers.append(fake)
        retried = self.request(f"/api/erp/print/jobs/{failed['job_id']}/retry", {})
        self.assertEqual(retried['status'], 'printed')
        self.assertIn(b'PRE-CUENTA', fake.received[0])
        jobs = {j['id']: j for j in self.request('/api/erp/printers')['jobs']}
        self.assertEqual((jobs[failed['job_id']]['status'], jobs[retried['job_id']]['status']), ('error', 'printed'))
        self.assertEqual(printer_id, jobs[retried['job_id']]['printer_id'])

    def test_kitchen_chit_printed_only_for_its_station(self):
        fake, _ = self.printer(stations=['cocina'])
        self.order(11, [{'name': 'Croquetas', 'qty': 2, 'note': 'bien hechas'}, {'name': 'Caña estrella levante', 'qty': 1},
                        {'name': 'Montadito de atún', 'qty': 1}])
        self.assertEqual(len(fake.received), 1)
        chit = fake.received[0].decode('cp858')
        self.assertIn('COCINA', chit)
        self.assertIn('MESA G4', chit)
        self.assertIn('2 x Croquetas', chit)
        self.assertIn('bien hechas', chit)
        self.assertNotIn('Caña', chit)
        self.assertNotIn('atún', chit)
        # Montaditos conserva su pantalla: no se admite como estación impresa.
        self.request('/api/erp/printers', {'name': 'Mont', 'kind': 'virtual', 'stations': ['montaditos']}, 400)
        # Las reglas de marcha de montaditos siguen intactas.
        mont = next(o for o in self.request('/api/state')['orders'] if o['station'] == 'montaditos')
        self.request('/api/pick', {'id': mont['id'], 'version': 0}, 400)

    def test_printer_addresses_limited_to_local_network(self):
        for host in ('8.8.8.8', 'impresora.local', '169.254.1.1', '0.0.0.0', ''):
            self.request('/api/erp/printers', {'name': 'X', 'kind': 'network', 'host': host}, 400)
        self.request('/api/erp/printers', {'name': 'LAN', 'kind': 'network', 'host': '192.168.1.50'})

    def test_bill_requires_consumption_and_printer(self):
        self.request('/api/erp/print/bill', {'table': 12}, 409)
        self.order(12, [{'name': 'Croquetas', 'qty': 1}])
        self.disable_virtual()
        self.request('/api/erp/print/bill', {'table': 12}, 409)


class MenuPermissions(unittest.TestCase):
    def test_only_manager_or_admin_edit_menu_and_only_admin_printers(self):
        original = server.DB
        self.addCleanup(setattr, server, 'DB', original)
        with SimulationWorkspace() as simulation:
            httpd = simulation.create_server()
            thread = threading.Thread(target=httpd.serve_forever)
            try:
                for name, role in [('madmin', 'admin'), ('mwaiter', 'waiter'), ('mcocina', 'cocina')]:
                    security.provision(name, PASSWORD, role)
                thread.start()
                self.base = f'http://127.0.0.1:{httpd.server_port}'
                admin, waiter, kitchen = Client(self, 'madmin'), Client(self, 'mwaiter'), Client(self, 'mcocina')
                self.assertFalse(waiter.call('/api/erp/menu')['can_edit'])
                waiter.call('/api/erp/menu/products/c044', {'price_cents': 1}, 403)
                kitchen.call('/api/erp/menu', expected=403)
                waiter.call('/api/erp/printers', {'name': 'X', 'kind': 'virtual'}, 403)
                waiter_id = next(u['id'] for u in admin.call('/api/erp/permissions/manager')['users'] if u['username'] == 'mwaiter')
                admin.call('/api/erp/permissions/manager', {'user_id': waiter_id, 'enabled': True})
                waiter.call('/api/erp/menu/products/c044', {'price_cents': 999})
                self.assertEqual(next(p for p in admin.call('/api/erp/menu')['products'] if p['id'] == 'c044')['price_cents'], 999)
                waiter.call('/api/erp/printers', {'name': 'X', 'kind': 'virtual'}, 403)   # impresoras: solo administración
            finally:
                httpd.shutdown()
                if thread.is_alive():
                    thread.join()
                httpd.server_close()

    def test_edited_simulation_can_be_resumed(self):
        original = server.DB
        self.addCleanup(setattr, server, 'DB', original)
        import shutil
        workspace = SimulationWorkspace(keep=True)
        folder = workspace.path.parent
        self.addCleanup(shutil.rmtree, folder, True)
        httpd = workspace.create_server(local_demo=True)
        httpd.server_close()
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(workspace.path)) as db, db:
            db.execute("UPDATE erp_products SET name='Croquetas caseras' WHERE id='c044'")
        resumed = SimulationWorkspace(resume=str(folder))
        resumed.verify()   # no lanza: la carta editada es válida


if __name__ == '__main__':
    unittest.main()
