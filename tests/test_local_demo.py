import json
import tempfile
import threading
import unittest
import uuid
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import server
import security
from run_demo import create_server


class LocalDemo(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory(prefix='el-guiti-demo-test-')
        self.original_db=server.DB
        self.addCleanup(self.cleanup)
        self.httpd=create_server(Path(self.directory.name)/'pruebas.db',port=0,local_demo=True)
        self.thread=threading.Thread(target=self.httpd.serve_forever,daemon=True)
        self.thread.start()
        self.base=f'http://127.0.0.1:{self.httpd.server_port}'

    def cleanup(self):
        if hasattr(self,'httpd'):
            self.httpd.shutdown();self.thread.join(timeout=5);self.httpd.server_close()
        server.DB=self.original_db
        self.directory.cleanup()

    def request(self,path,data=None,headers=None,expected=200):
        req=Request(self.base+path,data=None if data is None else json.dumps(data).encode(),headers=headers or {})
        try:response=urlopen(req,timeout=5)
        except HTTPError as error:response=error
        with response:
            self.assertEqual(response.status,expected)
            body=response.read()
            return json.loads(body) if 'application/json' in response.headers['Content-Type'] else body

    def test_no_login_full_flow_and_DEMO_audit(self):
        for view in ('pda','cocina','montaditos'):
            self.assertIn(b'<html lang="es">',self.request('/?view='+view))
        me=self.request('/api/me')
        self.assertEqual((me['username'],me['demo']),('DEMO',True))
        headers={'Content-Type':'application/json','X-CSRF-Token':me['csrf']}
        def action(name,data):
            return self.request('/api/'+name,data,{**headers,'X-Request-ID':uuid.uuid4().hex})
        result=action('order',dict(table=7,session_id=None,table_version=0,request_id=uuid.uuid4().hex,items=[dict(name='Almeja Chirla (Ración)',qty=2),dict(name='Montadito de lomo (Solo)',qty=3)],pause=True))
        state=self.request('/api/state');kitchen,mont=state['orders']
        action('pause',dict(batch=result['batch'],pause=False))
        action('pick',dict(id=kitchen['id'],version=kitchen['version']))
        self.assertEqual(self.request('/api/state')['batches'][0]['activated'],1)
        action('pause',dict(batch=result['batch'],pause=True))
        action('activate',dict(batch=result['batch']))
        action('pick',dict(id=mont['id'],version=mont['version']))
        action('close-table',dict(table=7,session_id=mont['session_id']))
        state=self.request('/api/state')
        self.assertEqual((state['orders'],state['sessions']),([],[]))
        events=self.request('/api/audit')['events']
        self.assertTrue(events)
        self.assertTrue(all(e['actor']=='DEMO' and e['device']=='DEMO-local' and e['request_id'] for e in events))
        self.assertIn('close_table',[e['kind'] for e in events])

    def test_demo_rejects_cross_site_hosts_and_missing_csrf(self):
        self.request('/',headers={'Host':'evil.invalid'},expected=403)
        self.request('/api/me',headers={'Sec-Fetch-Site':'cross-site'},expected=403)
        self.request('/api/me',headers={'Origin':'https://evil.invalid'},expected=403)
        self.request('/api/pause',dict(batch=1,pause=True),{'Content-Type':'application/json'},403)
        # Misma aplicación sin intermediario: los encabezados reenviados tampoco habilitan acceso.
        app=server.create_app()
        app.config['LOCAL_DEMO_TOKEN_HASH']=security.prepare_local_demo()
        client=app.test_client()
        for address in ('192.168.1.5','::ffff:192.168.1.5','::1'):
            self.assertEqual(client.get('/api/me',environ_overrides={'REMOTE_ADDR':address}).status_code,403)
        self.assertEqual(client.get('/api/me',headers={'X-Forwarded-For':'127.0.0.1'}).status_code,403)

    def test_disabled_by_default_and_not_enabled_by_request_or_demo_cookie(self):
        app=server.create_app()
        self.assertIsNone(app.config['LOCAL_DEMO_TOKEN_HASH'])
        client=app.test_client()
        self.assertEqual(client.get('/api/me?demo=true',headers={'X-Demo':'true'}).status_code,401)
        client.set_cookie(security.COOKIE,'DEMO')
        self.assertEqual(client.get('/api/state').status_code,401)

    def test_lan_bind_refused_before_creating_database(self):
        path=Path(self.directory.name)/'no-crear.db'
        for host in ('0.0.0.0','192.168.1.5','127.0.0.2'):
            with self.assertRaises(ValueError):create_server(path,host=host,port=0,local_demo=True)
        self.assertFalse(path.exists())

    def test_real_http_does_not_strip_evidence_of_proxy_before_demo_guard(self):
        for header in ('Forwarded', 'X-Forwarded-For', 'X-Forwarded-Host',
                       'X-Forwarded-Proto', 'X-Forwarded-Port', 'X-Forwarded-Prefix'):
            with self.subTest(header=header):
                self.request('/api/me', headers={header:'127.0.0.1'}, expected=403)
