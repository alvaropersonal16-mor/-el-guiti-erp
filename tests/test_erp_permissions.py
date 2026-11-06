import json
import threading
import unittest
import uuid
from http.cookiejar import CookieJar
from urllib.error import HTTPError
from urllib.request import Request, build_opener, HTTPCookieProcessor

import security
import server
from erp_simulation import SimulationWorkspace
from erp_catalog import SIMULATED_CATALOG as CATALOG


class ERPPermissions(unittest.TestCase):
    def test_waiter_cannot_refund_and_station_cannot_enter_erp(self):
        original=server.DB
        self.addCleanup(setattr,server,'DB',original)
        with SimulationWorkspace() as simulation:
            httpd=simulation.create_server()
            thread=threading.Thread(target=httpd.serve_forever)
            try:
                security.provision('testwaiter','fictitious-password-123','waiter')
                security.provision('testcocina','fictitious-password-123','cocina')
                security.provision('testadmin','fictitious-password-123','admin')
                thread.start()
                base=f'http://127.0.0.1:{httpd.server_port}'
                def login(username):
                    opener=build_opener(HTTPCookieProcessor(CookieJar()))
                    data=json.dumps({'username':username,'password':'fictitious-password-123','device':'test-device'}).encode()
                    with opener.open(Request(base+'/api/login',data=data,headers={'Content-Type':'application/json'})) as response:
                        return opener,json.load(response)['csrf']
                waiter,csrf=login('testwaiter')
                headers={'Content-Type':'application/json','X-CSRF-Token':csrf,'X-Request-ID':uuid.uuid4().hex}
                with self.assertRaises(HTTPError) as rejected:
                    waiter.open(Request(base+'/api/erp/accounts/1/payments',data=b'{}',headers={'Content-Type':'application/json'}))
                self.assertEqual(rejected.exception.code,403)
                rejected.exception.close()
                with self.assertRaises(HTTPError) as rejected:
                    waiter.open(Request(base+'/api/erp/accounts/1/refunds',data=b'{}',headers=headers))
                self.assertEqual(rejected.exception.code,403)
                rejected.exception.close()
                admin,admin_csrf=login('testadmin')
                with admin.open(base+'/api/erp/permissions/manager') as response:
                    waiter_id=json.load(response)['users'][0]['id']
                def set_manager(enabled):
                    manager_headers={'Content-Type':'application/json','X-CSRF-Token':admin_csrf,'X-Request-ID':uuid.uuid4().hex}
                    body=json.dumps({'user_id':waiter_id,'enabled':enabled}).encode()
                    with admin.open(Request(base+'/api/erp/permissions/manager',data=body,headers=manager_headers)) as response:
                        self.assertEqual(response.status,200)
                order_id=uuid.uuid4().hex
                kitchen_product=next(product[1] for product in CATALOG if product[2]=='cocina')
                order={'table':1,'session_id':None,'table_version':0,'request_id':order_id,'items':[{'name':kitchen_product,'qty':1}]}
                order_headers={**headers,'X-Request-ID':order_id}
                with waiter.open(Request(base+'/api/order',data=json.dumps(order).encode(),headers=order_headers)) as response:
                    line=json.load(response)['order_ids'][0]
                kitchen,kitchen_csrf=login('testcocina')
                pick_headers={'Content-Type':'application/json','X-CSRF-Token':kitchen_csrf,'X-Request-ID':uuid.uuid4().hex}
                with kitchen.open(Request(base+'/api/pick',data=json.dumps({'id':line,'version':0}).encode(),headers=pick_headers)) as response:
                    self.assertEqual(response.status,200)
                # La liberación por impago exige permiso de encargado (autorización desde ERP).
                with self.assertRaises(HTTPError) as rejected:
                    waiter.open(Request(base+'/api/erp/accounts/1/incident',data=b'{"reason":"prueba"}',headers={**headers,'X-Request-ID':uuid.uuid4().hex}))
                self.assertEqual(rejected.exception.code,403)
                rejected.exception.close()
                admin_headers={'Content-Type':'application/json','X-CSRF-Token':admin_csrf,'X-Request-ID':uuid.uuid4().hex}
                with admin.open(Request(base+'/api/erp/accounts/1/incident',data=b'{"reason":"prueba"}',headers=admin_headers)) as response:
                    self.assertEqual(response.status,200)
                with self.assertRaises(HTTPError) as rejected:
                    waiter.open(Request(base+'/api/erp/accounts/1/waive',data=b'{"reason":"prueba"}',headers={**headers,'X-Request-ID':uuid.uuid4().hex}))
                self.assertEqual(rejected.exception.code,403)
                rejected.exception.close()
                set_manager(True)
                with waiter.open(base+'/api/erp/status') as response:self.assertTrue(json.load(response)['manager'])
                with waiter.open(Request(base+'/api/erp/accounts/1/waive',data=b'{"reason":"prueba"}',headers={**headers,'X-Request-ID':uuid.uuid4().hex})) as response:
                    self.assertEqual(response.status,200)
                set_manager(False)
                with waiter.open(base+'/api/erp/status') as response:self.assertFalse(json.load(response)['manager'])
                with admin.open(base+'/api/audit') as response:
                    self.assertEqual(sum(e['kind']=='erp_manager_permission' for e in json.load(response)['events']),2)
                with self.assertRaises(HTTPError) as rejected:
                    waiter.open(Request(base+'/api/erp/accounts/1/refunds',data=b'{}',headers={**headers,'X-Request-ID':uuid.uuid4().hex}))
                self.assertEqual(rejected.exception.code,403)
                rejected.exception.close()
                with self.assertRaises(HTTPError) as rejected:
                    kitchen.open(base+'/api/erp/accounts')
                self.assertEqual(rejected.exception.code,403)
                rejected.exception.close()
            finally:
                httpd.shutdown()
                if thread.is_alive():thread.join()
                httpd.server_close()


if __name__=='__main__':
    unittest.main()
