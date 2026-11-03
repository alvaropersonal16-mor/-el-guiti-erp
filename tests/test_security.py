import json
import uuid
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import server
from auth_helper import identity
from http_fixture import IsolatedHTTPCase


class Security(IsolatedHTTPCase):
    def direct(self, path, data=None, headers=None, expected=200):
        r = Request(self.base+path, data=None if data is None else json.dumps(data).encode(), headers={"X-Request-ID":uuid.uuid4().hex,**(headers or {})})
        try:
            response = urlopen(r, timeout=5)
        except HTTPError as e:
            response = e
        with response:
            self.assertEqual(response.status, expected)
            return json.load(response), response.headers

    def test_anonymous_csrf_origin_and_reset(self):
        self.direct('/api/state', expected=401)
        self.direct('/api/pick', {'id':1}, {'Content-Type':'application/json'}, 401)
        self.direct('/api/cancel', {'id':1,'version':0,'reason':'sold_out'}, {'Content-Type':'application/json'}, 401)
        self.direct('/api/pick', {'id':1}, {'Content-Type':'application/json','Cookie':self.auth_headers['Cookie']}, 403)
        self.direct('/api/pick', {'id':1}, {**self.auth_headers,'Origin':'https://evil.invalid'},403)
        self.action('reset', {}, expected=410)

    def test_roles_five_waiters_and_station_scope(self):
        kitchen, mont = self.order(7, ('Almeja Chirla (Ración)',1), ('Montadito de lomo (Solo)',1))
        for i in range(1,6):
            headers = identity(self.base, f'waiter{i}', 'waiter')
            me,_ = self.direct('/api/me', headers=headers)
            self.assertEqual(me['username'],f'waiter{i}')
            self.direct('/api/pick', {'id':kitchen['id'],'version':kitchen['version']},headers,403)
            self.direct('/api/reset', {},headers,403)
        headers = identity(self.base,'kitchen','cocina')
        self.direct('/api/order', {},headers,403)
        self.direct('/api/pick', {'id':mont['id'],'version':mont['version']},headers,403)
        self.direct('/api/pick', {'id':kitchen['id'],'version':kitchen['version']},headers)
        headers = identity(self.base,'sandwich','montaditos')
        self.direct('/api/pick', {'id':mont['id'],'version':mont['version']},headers)

    def test_logout_disabled_user_and_credentials_not_exposed(self):
        headers=identity(self.base,'disabled','waiter')
        with server.conn() as c:
            c.execute("UPDATE users SET enabled=0 WHERE username='disabled'")
        self.direct('/api/me',headers=headers,expected=401)
        result,_=self.direct('/api/state',headers=self.auth_headers)
        self.assertNotIn('password_hash',json.dumps(result))
        self.direct('/api/logout',{},self.auth_headers)
        self.direct('/api/me',headers=self.auth_headers,expected=401)

    def test_login_throttle_and_cookie(self):
        for _ in range(5):
            self.direct('/api/login',dict(username='unknown',password='wrong',device='test-device-01'),{'Content-Type':'application/json'},401)
        self.direct('/api/login',dict(username='unknown',password='wrong',device='test-device-01'),{'Content-Type':'application/json'},429)
        _,headers=self.direct('/api/login',dict(username='testadmin',password='test-only-password-12345',device='test-device-01'),{'Content-Type':'application/json'})
        self.assertIn('HttpOnly',headers['Set-Cookie'])
        self.assertIn('SameSite=Strict',headers['Set-Cookie'])

    def test_expired_session_and_production_cookie_policy(self):
        import time
        with server.conn() as c:
            c.execute('UPDATE auth_sessions SET expires=?',(time.time()-1,))
        self.direct('/api/me',headers=self.auth_headers,expected=401)
        self.assertTrue(server.create_app().config['COOKIE_SECURE'])

    def test_revocation_between_authentication_and_transaction_is_rechecked(self):
        from unittest.mock import patch
        import security
        line,=self.order(7,('Almeja Chirla (Ración)',1))
        original=security.authenticate
        def revoke():
            original()
            with server.conn() as c:
                c.execute('DELETE FROM auth_sessions')
        with patch('security.authenticate',side_effect=revoke):
            self.direct('/api/pick',dict(id=line['id'],version=0),self.auth_headers,401)
        self.assertIsNone(server.state(history=True)['orders'][0]['picked'])
