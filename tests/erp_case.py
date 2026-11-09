"""Base común de las pruebas de la ampliación (pedidos para llevar, IVA, impresión, reservas).

Servidor real Flask+Waitress sobre una base temporal propia y datos ficticios. `tick()` ejecuta el
ciclo de tareas del servidor con un reloj simulado, para probar el paso del tiempo sin esperar.
"""
import shutil
import threading
import time
import unittest
import uuid

import security
import server
from erp_simulation import SimulationWorkspace
from test_tpv_integration import Client, PASSWORD

MONT = 'Montadito de lomo (Solo)'      # montaditos
KITCHEN = 'Croquetas'                   # cocina
BEER = 'Caña estrella levante'          # barra · bebidas
PULPO = 'Pulpo al horno'                # barra · tapas


class ErpCase(unittest.TestCase):
    def setUp(self):
        self.original_db = server.DB
        self.simulation = SimulationWorkspace(keep=True)
        self.addCleanup(shutil.rmtree, self.simulation.path.parent, True)
        self.start()
        for name, role, cancel in [('eadmin', 'admin', True), ('ew1', 'waiter', True), ('ew2', 'waiter', False), ('emanager', 'waiter', True),
                                   ('ecocina', 'cocina', False), ('emont', 'montaditos', False), ('ebarra', 'barra', False)]:
            security.provision(name, PASSWORD, role, can_cancel=cancel)
        self.login()
        users = {u['username']: u['id'] for u in self.admin.call('/api/erp/permissions/manager')['users']}
        self.user_ids = users
        self.admin.call('/api/erp/permissions/cashier', {'user_id': users['ew1'], 'enabled': True})
        self.admin.call('/api/erp/permissions/manager', {'user_id': users['emanager'], 'enabled': True})

    def login(self):
        self.admin, self.w1, self.w2, self.manager = (Client(self, 'eadmin'), Client(self, 'ew1', tpv=True), Client(self, 'ew2'), Client(self, 'emanager'))
        self.cocina, self.mont, self.barra = Client(self, 'ecocina'), Client(self, 'emont'), Client(self, 'ebarra')

    def start(self):
        self.httpd = self.simulation.create_server()
        self.thread = threading.Thread(target=self.httpd.serve_forever)
        self.thread.start()
        self.base = f'http://127.0.0.1:{self.httpd.server_port}'

    def stop(self):
        self.httpd.shutdown()
        self.thread.join()
        self.httpd.server_close()

    def restart(self):
        self.stop()
        self.start()
        self.login()

    def tearDown(self):
        self.stop()
        server.DB = self.original_db

    def tick(self, now=None):
        import erp_jobs
        with self.httpd._app.app_context():
            return erp_jobs.tick(now)

    def db(self):
        import sqlite3
        c = sqlite3.connect(self.simulation.path)
        c.row_factory = sqlite3.Row
        return c

    def scalar(self, sql, *args):
        c = self.db()
        try:
            return c.execute(sql, args).fetchone()[0]
        finally:
            c.close()

    # ---- pedidos para llevar
    def take(self, items=None, minutes=60, name='Ana Prueba', client=None, expected=200, **extra):
        body = {'customer_name': name, 'pickup_at': time.time() + minutes * 60,
                'items': items or [{'name': KITCHEN, 'qty': 2}], **extra}
        return (client or self.w1).call('/api/erp/takeaways', body, expected)

    def get_take(self, tid):
        return self.w1.call(f'/api/erp/takeaways/{tid}')['takeaway']

    def pick_all(self, tid):
        """Recoge todas las líneas pendientes del pedido desde las pantallas de preparación."""
        orders = self.admin.call('/api/state')['orders']
        t = self.get_take(tid)
        for o in orders:
            if o['table_no'] == t['slot']:
                who = {'cocina': self.cocina, 'montaditos': self.mont, 'barra': self.barra}[o['station']]
                who.call('/api/pick', {'id': o['id'], 'version': o['version']})
        self.tick()
        return self.get_take(tid)

    def available_for_collect(self, tid):
        return self.pick_all(tid)

    def free_requests(self):
        return uuid.uuid4().hex
