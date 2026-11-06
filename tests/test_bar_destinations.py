"""Barra dividida en dos destinos (bebidas / tapas) con dos tablets independientes.

Simulación aislada, usuarios y sesiones reales, pedidos desde PDA y TPV.
"""
import json
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor

import security
import server
from erp_simulation import SimulationWorkspace
from http_fixture import IsolatedHTTPCase
from test_tpv_integration import Client, PASSWORD

DRINK, DRINK2 = 'Caña estrella levante', 'Café con leche'
TAPA, TAPA2 = 'Pulpo al horno', 'Ensaladilla rusa (Tapa)'
KITCHEN, MONTADITO = 'Croquetas', 'Montadito de atún'


class BarDestinations(unittest.TestCase):
    def setUp(self):
        self.original_db = server.DB
        self.simulation = SimulationWorkspace(keep=True)
        self.addCleanup(self.cleanup_folder)
        users = [('dadmin', 'admin', True), ('dwaiter', 'waiter', True), ('dwaiter2', 'waiter', False), ('dcocina', 'cocina', False),
                 ('dmont', 'montaditos', False), ('dbebidas', 'barra', False), ('dbebidas2', 'barra', False), ('dtapas', 'barra', False)]
        self.start()
        for name, role, cancel in users:
            security.provision(name, PASSWORD, role, can_cancel=cancel)
        self.admin = Client(self, 'dadmin')
        self.tpv = Client(self, 'dwaiter', tpv=True)
        self.pda = Client(self, 'dwaiter2')
        self.cocina, self.mont = Client(self, 'dcocina'), Client(self, 'dmont')
        self.bebidas, self.bebidas2, self.tapas = Client(self, 'dbebidas'), Client(self, 'dbebidas2'), Client(self, 'dtapas')

    def start(self):
        self.httpd = self.simulation.create_server()
        self.thread = threading.Thread(target=self.httpd.serve_forever)
        self.thread.start()
        self.base = f'http://127.0.0.1:{self.httpd.server_port}'

    def stop(self):
        self.httpd.shutdown()
        self.thread.join()
        self.httpd.server_close()

    def tearDown(self):
        self.stop()
        server.DB = self.original_db

    def cleanup_folder(self):
        import shutil
        shutil.rmtree(self.simulation.path.parent, ignore_errors=True)

    # Lo que ve cada tablet: mismo filtro que kds.js sobre /api/state.
    def board(self, client, destination):
        state = client.call('/api/state')
        return [o for o in state['orders'] if o['station'] == 'barra' and (o['destination'] or 'bebidas') == destination]

    def ticket(self, client, destination, command_id, request_id=None, expected=200):
        lines = [{'id': o['id'], 'version': o['version']} for o in self.board(client, destination) if o['command_id'] == command_id]
        return client.call('/api/pick-ticket', {'command_id': command_id, 'destination': destination, 'lines': lines}, expected, request_id=request_id)

    # ------------------------------------------------------------------ rutas
    def test_default_destinations_and_routing_from_pda_and_tpv(self):
        menu = {p['name']: p for p in self.admin.call('/api/erp/menu')['products']}
        self.assertEqual((menu[DRINK]['destination'], menu[DRINK2]['destination']), ('bebidas', 'bebidas'))
        self.assertEqual((menu[TAPA]['destination'], menu[TAPA2]['destination'], menu['Marinera']['destination']), ('tapas', 'tapas', 'tapas'))
        self.assertIsNone(menu[KITCHEN]['destination'])
        self.tpv.tpv_order(4, [{'name': DRINK, 'qty': 2}, {'name': TAPA, 'qty': 1, 'note': 'trozos grandes'}])
        self.pda.pda_order(4, [{'name': DRINK2, 'qty': 1}, {'name': TAPA2, 'qty': 1}, {'name': KITCHEN, 'qty': 1}])
        self.assertEqual(sorted(o['product'] for o in self.board(self.bebidas, 'bebidas')), sorted([DRINK, DRINK2]))
        self.assertEqual(sorted(o['product'] for o in self.board(self.tapas, 'tapas')), sorted([TAPA, TAPA2]))
        self.assertEqual(next(o for o in self.board(self.tapas, 'tapas') if o['product'] == TAPA)['note'], 'trozos grandes')
        row = next(t for t in self.tpv.call('/api/erp/tables')['tables'] if t['table'] == 4)
        self.assertEqual((row['pending']['barra'], row['pending_bar']), (4, {'bebidas': 2, 'tapas': 2}))
        self.assertEqual(self.admin.call('/api/erp/live')['pending_bar'], {'bebidas': 2, 'tapas': 2})
        detail = self.tpv.call('/api/erp/tables/4')
        self.assertEqual({l['product']: l['destination'] for c in detail['commands'] for l in c['lines']},
                         {DRINK: 'bebidas', TAPA: 'tapas', DRINK2: 'bebidas', TAPA2: 'tapas', KITCHEN: None})

    def test_each_tablet_picks_only_its_lines_and_classic_bar_view_still_works(self):
        command = self.pda.pda_order(5, [{'name': DRINK, 'qty': 1}, {'name': TAPA, 'qty': 1}])['command_id']
        self.ticket(self.bebidas, 'bebidas', command)
        self.assertEqual(self.board(self.bebidas, 'bebidas'), [])
        self.assertEqual([o['product'] for o in self.board(self.tapas, 'tapas')], [TAPA])
        # Una tablet no puede recoger líneas del otro destino.
        tapa = self.board(self.tapas, 'tapas')[0]
        self.bebidas.call('/api/pick-ticket', {'command_id': command, 'destination': 'bebidas', 'lines': [{'id': tapa['id'], 'version': tapa['version']}]}, 409)
        self.ticket(self.tapas, 'tapas', command)
        # La pantalla de barra clásica (sin destino) sigue recogiendo el ticket completo.
        command = self.pda.pda_order(5, [{'name': DRINK, 'qty': 1}, {'name': TAPA, 'qty': 1}])['command_id']
        lines = [{'id': o['id'], 'version': o['version']} for o in self.pda.call('/api/state')['orders'] if o['command_id'] == command]
        self.bebidas.call('/api/pick-ticket', {'command_id': command, 'lines': lines})
        self.assertEqual(self.board(self.tapas, 'tapas') + self.board(self.bebidas, 'bebidas'), [])

    def test_two_tablets_racing_for_the_same_ticket_only_one_wins(self):
        command = self.tpv.tpv_order(6, [{'name': DRINK, 'qty': 3}, {'name': DRINK2, 'qty': 1}])['command_id']
        lines = [{'id': o['id'], 'version': o['version']} for o in self.board(self.bebidas, 'bebidas')]
        body = {'command_id': command, 'destination': 'bebidas', 'lines': lines}
        barrier = threading.Barrier(2)

        def race(client):
            barrier.wait()
            try:
                client.call('/api/pick-ticket', body)
                return ('ok',)
            except AssertionError:          # 409: la otra tablet ya lo recogió
                return ('rejected',)
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(race, [self.bebidas, self.bebidas2]))
        self.assertEqual(sorted(r[0] for r in results), ['ok', 'rejected'])
        picked = [o for o in server.state(history=True)['orders'] if o['command_id'] == command]
        self.assertTrue(all(o['picked'] is not None for o in picked))
        self.assertEqual({o['version'] for o in picked}, {1})          # una sola recogida por línea

    def test_lost_response_retry_and_reused_identifier(self):
        command = self.pda.pda_order(7, [{'name': TAPA, 'qty': 2}])['command_id']
        rid = uuid.uuid4().hex
        first = self.ticket(self.tapas, 'tapas', command, request_id=rid)
        lines = first['lines']
        again = self.tapas.call('/api/pick-ticket', {'command_id': command, 'destination': 'tapas',
                                                     'lines': [{'id': l['id'], 'version': l['version'] - 1} for l in lines]}, request_id=rid)
        self.assertEqual(again, first)                                   # misma respuesta, sin segunda recogida
        self.tapas.call('/api/pick-ticket', {'command_id': command, 'destination': 'bebidas', 'lines': lines}, 409, request_id=rid)
        self.tapas.call('/api/undo-ticket', {'command_id': command, 'lines': lines})
        self.assertEqual(len(self.board(self.tapas, 'tapas')), 1)

    def test_simultaneous_orders_from_many_terminals_and_duplicate_requests(self):
        clients = [self.pda, self.tpv, self.admin]
        jobs = []
        for n in range(12):
            table = 10 + n % 6
            items = [{'name': DRINK, 'qty': 1}, {'name': TAPA, 'qty': 1}] + ([{'name': KITCHEN, 'qty': 1}] if n % 2 else [])
            jobs.append((clients[n % 3], table, items))
        state = self.admin.call('/api/state')
        # Primer pedido de cada mesa en serie (abre visita); el resto en paralelo y con conflictos reintentados.

        def send(job):
            client, table, items = job
            for _ in range(20):
                current = client.call('/api/state')
                session = next((s['id'] for s in current['sessions'] if s['table_no'] == table), None)
                rid = uuid.uuid4().hex
                body = {'table': table, 'session_id': session, 'table_version': current['table_versions'][str(table)], 'request_id': rid, 'pause': False, 'items': items}
                try:
                    return client.call('/api/order', body, request_id=rid)
                except AssertionError:
                    continue   # visita abierta por otro terminal entre lectura y envío: se relee y se reintenta
            raise AssertionError('pedido no enviado')
        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(send, jobs))
        self.assertEqual(len({r['command_id'] for r in results}), 12)
        # Mismo pedido enviado tres veces a la vez (doble toque / reintento): una sola comanda.
        current = self.pda.call('/api/state')
        rid = uuid.uuid4().hex
        body = {'table': 20, 'session_id': None, 'table_version': current['table_versions']['20'], 'request_id': rid, 'pause': False, 'items': [{'name': DRINK, 'qty': 1}]}
        with ThreadPoolExecutor(3) as pool:
            dupes = list(pool.map(lambda _: self.pda.call('/api/order', body, request_id=rid), range(3)))
        self.assertEqual(len({d['command_id'] for d in dupes}), 1)
        self.assertEqual(len(self.board(self.bebidas, 'bebidas')), 13)
        self.assertEqual(len(self.board(self.tapas, 'tapas')), 12)
        self.assertEqual(sum(o['station'] == 'cocina' for o in self.admin.call('/api/state')['orders']), 6)
        accounts = self.admin.call('/api/erp/accounts')['accounts']
        self.assertEqual(sorted(a['table_no'] for a in accounts), sorted(set(range(10, 16))) + [20])  # una cuenta por mesa
        self.assertGreater(self.admin.call('/api/state')['revision'], state['revision'])

    def test_destination_and_station_changes_apply_to_new_orders_only(self):
        old = self.pda.pda_order(8, [{'name': DRINK, 'qty': 1}])['order_ids'][0]
        product = next(p for p in self.admin.call('/api/erp/menu')['products'] if p['name'] == DRINK)
        self.admin.call('/api/erp/menu/products/' + product['id'], {'destination': 'tapas'})
        new = self.pda.pda_order(8, [{'name': DRINK, 'qty': 1}])['order_ids'][0]
        orders = {o['id']: o for o in self.admin.call('/api/state')['orders']}
        self.assertEqual((orders[old]['destination'], orders[new]['destination']), ('bebidas', 'tapas'))
        # Barra -> cocina: sin destino; cocina -> barra: bebidas por defecto; destino explícito.
        self.admin.call('/api/erp/menu/products/' + product['id'], {'station': 'cocina'})
        self.assertIsNone(next(p for p in self.admin.call('/api/erp/menu')['products'] if p['id'] == product['id'])['destination'])
        kitchen = self.pda.pda_order(8, [{'name': DRINK, 'qty': 1}])['order_ids'][0]
        self.assertEqual(next(o for o in self.admin.call('/api/state')['orders'] if o['id'] == kitchen)['station'], 'cocina')
        self.admin.call('/api/erp/menu/products/' + product['id'], {'station': 'barra'})
        self.assertEqual(next(p for p in self.admin.call('/api/erp/menu')['products'] if p['id'] == product['id'])['destination'], 'bebidas')
        self.admin.call('/api/erp/menu/products/' + product['id'], {'destination': 'bar'}, 400)
        self.pda.call('/api/erp/menu/products/' + product['id'], {'destination': 'tapas'}, 403)   # camarero sin permiso
        changes = [json.loads(e['info']) for e in self.admin.call('/api/audit')['events'] if e['kind'] == 'erp_product_changed']
        self.assertEqual(changes[0]['before'], {'destination': 'bebidas'})
        self.assertEqual(changes[0]['after'], {'destination': 'tapas'})
        # Precio histórico intacto pese a los cambios.
        charges = self.admin.call('/api/erp/accounts/1')['charges']
        self.assertEqual(len({c['price_cents'] for c in charges}), 1)

    def test_reconnection_after_server_restart_keeps_state_and_receipts(self):
        command = self.tpv.tpv_order(9, [{'name': TAPA, 'qty': 1}, {'name': DRINK, 'qty': 1}])['command_id']
        rid = uuid.uuid4().hex
        first = self.ticket(self.tapas, 'tapas', command, request_id=rid)   # la respuesta "se pierde"
        self.stop()
        self.start()                                                        # reinicio real del servidor
        self.assertEqual(self.board(self.tapas, 'tapas'), [])
        self.assertEqual([o['product'] for o in self.board(self.bebidas, 'bebidas')], [DRINK])
        retry = self.tapas.call('/api/pick-ticket', {'command_id': command, 'destination': 'tapas',
                                                     'lines': [{'id': l['id'], 'version': l['version'] - 1} for l in first['lines']]}, request_id=rid)
        self.assertEqual(retry, first)
        self.ticket(self.bebidas, 'bebidas', command)

    def test_kitchen_and_montaditos_rules_are_unchanged(self):
        self.pda.pda_order(3, [{'name': KITCHEN, 'qty': 1}, {'name': MONTADITO, 'qty': 1}, {'name': TAPA, 'qty': 1}])
        orders = {o['station']: o for o in self.admin.call('/api/state')['orders']}
        self.assertIsNone(orders['cocina']['destination'])
        self.assertIsNone(orders['montaditos']['destination'])
        self.mont.call('/api/pick', {'id': orders['montaditos']['id'], 'version': 0}, 400)    # espera a cocina
        self.cocina.call('/api/pick', {'id': orders['cocina']['id'], 'version': 0})
        self.mont.call('/api/pick', {'id': orders['montaditos']['id'], 'version': 0})
        self.tapas.call('/api/pick', {'id': orders['cocina']['id'], 'version': 1}, 400)         # barra no recoge cocina

    def test_tablet_pages_and_validation(self):
        for path in ('/kds/bebidas', '/kds/tapas', '/kds/assets/kds.js', '/kds/assets/kds.css'):
            with self.tapas.opener.open(self.base + path) as response:
                self.assertEqual(response.status, 200)
        self.tapas.call('/kds/cocina', expected=404)
        command = self.pda.pda_order(2, [{'name': TAPA, 'qty': 1}])['command_id']
        self.tapas.call('/api/pick-ticket', {'command_id': command, 'destination': 'cocina', 'lines': [{'id': 1, 'version': 0}]}, 400)


class DestinationOutsideSimulation(IsolatedHTTPCase):
    def test_destination_is_rejected_in_the_classic_app(self):
        line, = self.order(1, ('Caña estrella levante', 1))
        self.action('pick-ticket', {'command_id': line['command_id'], 'destination': 'tapas', 'lines': [{'id': line['id'], 'version': 0}]}, 400)
        self.action('pick-ticket', {'command_id': line['command_id'], 'lines': [{'id': line['id'], 'version': 0}]})


if __name__ == '__main__':
    unittest.main()
