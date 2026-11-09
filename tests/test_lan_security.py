"""Acceso desde el móvil por la red local y seguridad: redes privadas, login obligatorio, Host, permisos."""
import http.client
import json
import threading
import unittest

import security
import server
from erp_simulation import SimulationWorkspace
from test_tpv_integration import Client, PASSWORD


class LanAccess(unittest.TestCase):
    def setUp(self):
        self.original_db = server.DB
        self.simulation = SimulationWorkspace()
        self.httpd = self.simulation.create_server(lan_networks=['127.0.0.0/8', '192.168.0.0/16'], lan_hostnames=('tpv.local',))
        self.thread = threading.Thread(target=self.httpd.serve_forever)
        self.thread.start()
        self.port = self.httpd.server_port
        self.base = f'http://127.0.0.1:{self.port}'
        security.provision('lanadmin', PASSWORD, 'admin', can_cancel=True)
        security.provision('lanwaiter', PASSWORD, 'waiter')

    def tearDown(self):
        self.httpd.shutdown(); self.thread.join(); self.httpd.server_close()
        server.DB = self.original_db
        self.simulation.close()

    def raw(self, path, host=None, headers=None):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5)
        c.request('GET', path, headers={'Host': host or f'127.0.0.1:{self.port}', **(headers or {})})
        r = c.getresponse(); body = r.read(); c.close()
        return r.status, body

    def test_login_is_required_in_lan_mode_there_is_no_demo_bypass(self):
        self.assertEqual(self.raw('/api/erp/status')[0], 401)
        self.assertEqual(self.raw('/api/state')[0], 401)
        self.assertEqual(self.raw('/erp')[0], 200)                         # la página carga, pero sin datos hasta iniciar sesión
        self.assertIsNone(self.simulation.path and self.httpd._app.config['LOCAL_DEMO_TOKEN_HASH'])

    def test_login_works_and_session_cookie_is_usable_over_http_on_the_lan(self):
        client = Client(self, 'lanadmin')
        self.assertTrue(client.call('/api/erp/status')['simulation'])
        self.assertFalse(self.httpd._app.config['COOKIE_SECURE'])           # HTTP en la LAN: documentado, mitigado por red privada/VPN

    def test_host_header_must_be_an_authorised_ip_or_name(self):
        self.assertEqual(self.raw('/erp', host='evil.example.com')[0], 403)           # rebinding
        self.assertEqual(self.raw('/erp', host='8.8.8.8')[0], 403)
        self.assertEqual(self.raw('/erp', host='192.168.1.20:8876')[0], 200)
        self.assertEqual(self.raw('/erp', host='tpv.local')[0], 200)
        self.assertEqual(self.raw('/erp', host='10.0.0.5')[0], 403)                   # red privada no autorizada

    def test_proxy_headers_and_cross_site_are_rejected(self):
        self.assertEqual(self.raw('/erp', headers={'X-Forwarded-For': '8.8.8.8'})[0], 403)
        self.assertEqual(self.raw('/erp', headers={'Sec-Fetch-Site': 'cross-site'})[0], 403)

    def test_remote_address_outside_authorised_networks_is_rejected(self):
        app = self.httpd._app
        for addr, expected in [('192.168.1.77', True), ('127.0.0.1', True), ('8.8.8.8', False), ('10.1.2.3', False), ('fe80::1', False), ('', False)]:
            with app.test_request_context('/erp', base_url='http://192.168.1.20:8876', environ_base={'REMOTE_ADDR': addr}):
                try:
                    security.require_local_demo_request()
                    allowed = True
                except Exception as exc:
                    allowed = False
                    self.assertEqual(getattr(exc, 'status', None), 403)
                self.assertEqual(allowed, expected, addr)

    def test_lan_mode_refuses_public_networks_and_demo_without_login(self):
        from run_demo import lan_config, create_server
        for bad in ('0.0.0.0/0', '8.8.8.0/24', '1.2.3.4/32', '10.0.0.0/4'):
            with self.assertRaises(ValueError):
                lan_config([bad])
        with SimulationWorkspace() as other, self.assertRaises(ValueError):
            other.create_server(lan_networks=['192.168.0.0/16'], local_demo=True)

    def test_mobile_roles_see_only_what_they_are_allowed(self):
        waiter = Client(self, 'lanwaiter')
        self.assertEqual(waiter.call('/api/erp/reservations/upcoming')['can_edit'], False)
        waiter.call('/api/erp/customers/retention', expected=403)
        waiter.call('/api/erp/crm/outbox', expected=403)
        waiter.call('/api/erp/crm/settings', expected=403)
        waiter.call('/api/erp/menu/validation', expected=403)
        waiter.call('/api/erp/tax/summary', expected=403)
        # sin sesión, ninguna ruta nueva responde datos
        for path in ('/api/erp/takeaways', '/api/erp/reservations', '/api/erp/customers?q=ab', '/api/erp/print/queue', '/api/erp/menu/template.csv'):
            self.assertEqual(self.raw(path)[0], 401, path)

    def test_state_changing_calls_need_csrf_and_origin(self):
        admin = Client(self, 'lanadmin')
        from urllib.request import Request
        from urllib.error import HTTPError
        body = json.dumps({'customer_name': 'X', 'pickup_at': 9999999999, 'items': []}).encode()
        for headers, expected in [({'Content-Type': 'application/json', 'X-Request-ID': 'a' * 20}, 403),                        # sin CSRF
                                  ({'Content-Type': 'application/json', 'X-Request-ID': 'a' * 20, 'X-CSRF-Token': admin.csrf, 'Origin': 'http://evil.example'}, 403)]:
            try:
                r = admin.opener.open(Request(self.base + '/api/erp/takeaways', data=body, headers=headers))
                status = r.status
            except HTTPError as e:
                status = e.code
            self.assertEqual(status, expected)


if __name__ == '__main__':
    unittest.main()
