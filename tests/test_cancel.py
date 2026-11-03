import concurrent.futures
import json
import sqlite3
import uuid
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import server
from auth_helper import identity
from http_fixture import IsolatedHTTPCase


class Cancellation(IsolatedHTTPCase):
    def cancel(self, line, reason='order_error', explanation='', expected=200):
        return self.action('cancel',dict(id=line['id'],version=line['version'],reason=reason,explanation=explanation),expected)

    def test_R12_cancel_last_kitchen_persists_wait_through_restart_and_writes(self):
        kitchen,mont=self.order(7,('Almeja Chirla (Ración)',2),('Montadito de lomo (Solo)',3))
        self.cancel(kitchen)
        self.assertEqual(self.batch(mont)['activation_blocked'],1)
        for _ in range(2):
            self.operational_state()
            self.action('pause',dict(batch=mont['batch'],pause=False))
        self.order(8,('Almeja Chirla (Ración)',1))
        self.order(7,('Montadito de salchicha (Solo)',1))
        server.init()
        self.assertEqual(self.batch(mont)['activated'],0)
        self.pick(mont,expected=400)
        self.action('activate',dict(batch=mont['batch']))
        self.assertEqual(self.batch(mont)['activated'],1)
        self.pick(mont)

    def test_R13_actual_last_pick_activates_and_keeps_pause(self):
        first,last,mont=self.order(7,('Almeja Chirla (Ración)',2),('Croquetas',3),('Montadito de lomo (Solo)',4),pause=True)
        self.cancel(first,'sold_out')
        self.pick(last)
        self.assertEqual((self.batch(mont)['activated'],self.batch(mont)['manual_pause']),(1,1))
        self.pick(mont,expected=400)
        self.action('pause',dict(batch=mont['batch'],pause=False))
        self.pick(mont)

    def test_R14_R15_history_full_quantity_and_close_new_visit(self):
        lomo,bacon=self.order(7,('Montadito de lomo (Solo)',2),('Montadito de salchicha (Solo)',3))
        self.cancel(lomo,'customer_cancel')
        self.assertEqual([o['id'] for o in self.operational_state()['orders']],[bacon['id']])
        history=json.loads(self.request('/api/history?table=7')[0])['orders']
        self.assertEqual((history[0]['qty'],history[0]['cancel_reason'],history[0]['cancelled_by_name']),(2,'customer_cancel','testadmin'))
        with server.conn() as c:
            e=c.execute("SELECT * FROM events WHERE kind='cancel'").fetchone()
            info=json.loads(e['info'])
            self.assertEqual((info['table'],info['session_id'],info['product'],info['qty']),(7,lomo['session_id'],lomo['product'],2))
            self.assertEqual(e['actor'],'testadmin')
            self.assertTrue(e['device'] and e['request_id'] and e['at'])
        self.cancel(bacon)
        self.assertEqual(self.operational_state()['batches'],[])
        self.assertIsNone(self.batch(bacon)['picked'])
        self.assertIsNotNone(self.batch(bacon)['finished_at'])
        self.action('close-table',dict(table=7,session_id=lomo['session_id']))
        new,=self.order(7,('Montadito de lomo (Solo)',1))
        self.assertNotEqual(new['session_id'],lomo['session_id'])
        self.assertEqual(self.batch(new)['activated'],1)

    def test_R16_permissions_and_R17_reason_validation(self):
        line,=self.order(7,('Almeja Chirla (Ración)',2))
        admin=self.auth_headers
        for role in ('waiter','cocina','montaditos'):
            self.auth_headers=identity(self.base,'user-'+role,role)
            self.cancel(line,expected=403)
        self.auth_headers=identity(self.base,'allowed-waiter','waiter',can_cancel=True)
        for reason,explanation in [('', ''),('unknown',''),('other','  '),('other',3),('other','x'*501)]:
            self.cancel(line,reason,explanation,expected=400)
        self.assertIsNone(self.line(line)['cancelled'])
        self.cancel(line,'other','Sin sal a petición del cliente')
        self.auth_headers=admin
        self.assertEqual(self.line(line)['cancel_explanation'],'Sin sal a petición del cliente')

    def test_R18_concurrent_pick_cancel_and_idempotent_retry(self):
        line,=self.order(7,('Almeja Chirla (Ración)',1))
        def send(op,rid):
            data=dict(id=line['id'],version=0)
            if op=='cancel':data.update(reason='sold_out',explanation='')
            req=Request(self.base+'/api/'+op,data=json.dumps(data).encode(),headers={**self.auth_headers,'X-Request-ID':rid})
            try:response=urlopen(req,timeout=5)
            except HTTPError as e:response=e
            with response:return response.status,json.load(response)
        rid=uuid.uuid4().hex
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            a=pool.submit(send,'cancel',rid);b=pool.submit(send,'pick',uuid.uuid4().hex)
            results=[a.result(),b.result()]
        self.assertEqual(sum(status==200 for status,_ in results),1)
        current=self.line(line)
        self.assertNotEqual(current['picked'] is None,current['cancelled'] is None)
        if results[0][0]==200:
            self.assertEqual(send('cancel',rid),results[0])
        with server.conn() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM events WHERE kind IN ('cancel','pick')").fetchone()[0],1)

    def test_rollback_and_cancelled_lines_cannot_be_picked_or_undone(self):
        kitchen,mont=self.order(7,('Almeja Chirla (Ración)',1),('Montadito de lomo (Solo)',2))
        before=self.state()
        with patch('server.event',side_effect=sqlite3.OperationalError('injected')):
            self.cancel(kitchen,expected=500)
        after=self.state()
        for key in ('orders','batches','events','revision'):
            self.assertEqual(before[key],after[key])
        self.cancel(kitchen)
        with self.assertRaises(sqlite3.IntegrityError):
            with server.conn() as c:
                c.execute('UPDATE orders SET picked=1 WHERE id=?',(kitchen['id'],))
        self.pick(kitchen,expected=400)
        self.action('undo',dict(id=kitchen['id'],version=1),expected=409)
        self.cancel(kitchen,expected=409)

    def test_new_actual_kitchen_pick_can_release_previously_blocked_batches(self):
        kitchen,mont=self.order(7,('Almeja Chirla (Ración)',1),('Montadito de lomo (Solo)',2))
        self.cancel(kitchen)
        actual,=self.order(7,('Croquetas',1))
        self.pick(actual)
        self.assertEqual(self.batch(mont)['activated'],1)

    def test_R12_block_survives_actual_process_restart(self):
        import os
        import subprocess
        import sys
        from pathlib import Path
        path=str(Path(self.directory.name)/'restart-cancel.db')
        code=('import sys; from run_demo import create_server; '
              's=create_server(sys.argv[1],port=0); import security; '
              'security.provision("testadmin","test-only-password-12345","admin"); '
              'print(s.server_port,flush=True); s.serve_forever()')
        batch=None
        for iteration in range(2):
            process=subprocess.Popen([sys.executable,'-u','-c',code,path],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,env={**os.environ,'PYTHONIOENCODING':'utf-8'})
            try:
                base='http://127.0.0.1:'+process.stdout.readline().strip()
                headers=identity(base,create=False)
                def request(route,data=None):
                    r=Request(base+route,data=None if data is None else json.dumps(data).encode(),headers={**headers,'X-Request-ID':uuid.uuid4().hex})
                    with urlopen(r,timeout=5) as response:return json.load(response)
                if iteration==0:
                    result=request('/api/order',dict(table=7,session_id=None,table_version=0,request_id=uuid.uuid4().hex,items=[dict(name='Almeja Chirla (Ración)',qty=2),dict(name='Montadito de lomo (Solo)',qty=3)]))
                    batch=result['batch']
                    request('/api/cancel',dict(id=result['order_ids'][0],version=0,reason='sold_out'))
                else:
                    request('/api/pause',dict(batch=batch,pause=False))
                state=request('/api/state')
                self.assertEqual((state['batches'][0]['activated'],state['batches'][0]['activation_blocked']),(0,1))
                self.assertEqual(len(state['orders']),1)
                if iteration==1:
                    request('/api/activate',dict(batch=batch))
                    line=request('/api/state')['orders'][0]
                    request('/api/pick',dict(id=line['id'],version=line['version']))
                    request('/api/close-table',dict(table=7,session_id=line['session_id']))
                    self.assertEqual(request('/api/state')['sessions'],[])
            finally:
                process.terminate()
                process.communicate(timeout=10)
