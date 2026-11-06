import json
import sqlite3
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import server
from erp_catalog import SIMULATED_CATALOG as CATALOG
from erp_simulation import SimulationWorkspace
from storage_backup import create_backup, restore_backup, verify_backup


class ChargeIntegration(unittest.TestCase):
    def setUp(self):
        self.original_db = server.DB
        self.simulation = SimulationWorkspace()
        self.httpd = self.simulation.create_server(local_demo=True)
        self.thread = threading.Thread(target=self.httpd.serve_forever)
        self.thread.start()
        self.base = f'http://127.0.0.1:{self.httpd.server_port}'
        self.csrf = self.request('/api/me')['csrf']

    def tearDown(self):
        self.httpd.shutdown()
        self.thread.join()
        self.httpd.server_close()
        server.DB = self.original_db
        self.simulation.close()

    def request(self, path, data=None, request_id=None, expected=200):
        headers = {}
        if data is not None:
            headers = {'Content-Type': 'application/json', 'X-CSRF-Token': self.csrf,
                       'X-Request-ID': request_id or uuid.uuid4().hex}
        request = Request(self.base + path, data=None if data is None else json.dumps(data).encode(), headers=headers)
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as exc:
            response = exc
        with response:
            self.assertEqual(response.status, expected)
            return json.load(response)

    def order(self, request_id):
        return {'table': 1, 'session_id': None, 'table_version': 0,
                'request_id': request_id, 'items': [{'name': CATALOG[0][1], 'qty': 2}], 'pause': False}

    def test_order_retry_charges_once_and_price_is_snapshot(self):
        request_id = uuid.uuid4().hex
        order = self.order(request_id)
        first = self.request('/api/order', order, request_id)
        second = self.request('/api/order', order, request_id)
        self.assertEqual(first, second)
        accounts = self.request('/api/erp/accounts')['accounts']
        detail = self.request('/api/erp/accounts/' + str(accounts[0]['id']))
        self.assertEqual(detail['balance_cents'], accounts[0]['balance_cents'])
        self.assertEqual(detail['charged_cents'], detail['charges'][0]['price_cents'] * 2)
        with closing(sqlite3.connect(self.simulation.path)) as db, db:
            self.assertEqual(db.execute('SELECT count(*) FROM orders').fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT count(*) FROM erp_charges').fetchone()[0], 1)
            price = db.execute('SELECT price_cents FROM erp_charges').fetchone()[0]
            tax = db.execute('SELECT tax_code,tax_rate_bp FROM erp_charges').fetchone()
            db.execute('UPDATE erp_products SET price_cents=9999 WHERE id=?', (CATALOG[0][0],))
            db.execute("UPDATE erp_products SET tax_code='SIM-NUEVO',tax_rate_bp=300 WHERE id=?", (CATALOG[0][0],))
            self.assertEqual(db.execute('SELECT price_cents FROM erp_charges').fetchone()[0], price)
            self.assertEqual(db.execute('SELECT tax_code,tax_rate_bp FROM erp_charges').fetchone(), tax)
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute('DELETE FROM erp_charges')

    def test_failed_charge_rolls_back_order_account_and_receipt(self):
        request_id = uuid.uuid4().hex
        with patch('erp.add_charges', side_effect=RuntimeError('injected')):
            self.request('/api/order', self.order(request_id), request_id, expected=500)
        with closing(sqlite3.connect(self.simulation.path)) as db:
            for table in ('orders', 'table_sessions', 'command_headers', 'erp_accounts', 'erp_charges', 'requests', 'action_receipts'):
                self.assertEqual(db.execute('SELECT count(*) FROM ' + table).fetchone()[0], 0, table)

    def test_concurrent_retries_and_picking_do_not_change_charge(self):
        request_id = uuid.uuid4().hex
        order = self.order(request_id)
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.request('/api/order', order, request_id), range(4)))
        self.assertTrue(all(result == results[0] for result in results))
        with closing(sqlite3.connect(self.simulation.path)) as db:
            before = db.execute('SELECT price_cents,quantity FROM erp_charges').fetchall()
            self.assertEqual(len(before), 1)
        self.request('/api/pick', {'id': results[0]['order_ids'][0], 'version': 0})
        with closing(sqlite3.connect(self.simulation.path)) as db:
            self.assertEqual(db.execute('SELECT price_cents,quantity FROM erp_charges').fetchall(), before)

    def test_multiple_terminals_add_to_one_open_account_without_lost_charges(self):
        first_id=uuid.uuid4().hex
        self.request('/api/order',self.order(first_id),first_id)
        state=self.request('/api/state')
        def send(_):
            request_id=uuid.uuid4().hex
            data=self.order(request_id)
            data.update(session_id=state['sessions'][0]['id'],table_version=state['table_versions']['1'])
            return self.request('/api/order',data,request_id)
        with ThreadPoolExecutor(max_workers=5) as pool:
            results=list(pool.map(send,range(5)))
        self.assertEqual(len({result['command_id'] for result in results}),5)
        detail=self.request('/api/erp/accounts/1')
        self.assertEqual(len(detail['charges']),6)
        self.assertEqual(len(self.request('/api/erp/accounts')['accounts']),1)

    def test_supplement_is_priced_and_sent_to_station_with_original_snapshot(self):
        request_id = uuid.uuid4().hex
        order = self.order(request_id)
        order['items'][0].update(note='Sin sal', supplements=['salsa'])
        result = self.request('/api/order', order, request_id)
        account = self.request('/api/erp/accounts')['accounts'][0]
        detail = self.request('/api/erp/accounts/' + str(account['id']))
        line = detail['charges'][0]
        self.assertEqual(detail['charged_cents'], 2 * (line['price_cents'] + 50))
        with closing(sqlite3.connect(self.simulation.path)) as db, db:
            self.assertIn('Extra salsa', db.execute('SELECT note FROM orders WHERE id=?', (result['order_ids'][0],)).fetchone()[0])
            db.execute("UPDATE erp_supplements SET price_cents=999 WHERE id='salsa'")
        self.assertEqual(self.request('/api/erp/accounts/' + str(account['id']))['charged_cents'], detail['charged_cents'])

    def test_unknown_supplement_rejects_without_order_or_charge(self):
        request_id = uuid.uuid4().hex
        order = self.order(request_id)
        order['items'][0]['supplements'] = ['desconocido']
        self.request('/api/order', order, request_id, expected=400)
        with closing(sqlite3.connect(self.simulation.path)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM orders').fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT count(*) FROM erp_charges').fetchone()[0], 0)

    def test_full_payment_is_idempotent_and_does_not_prepare(self):
        request_id = uuid.uuid4().hex
        order = self.order(request_id)
        order_result = self.request('/api/order', order, request_id)
        account = self.request('/api/erp/accounts')['accounts'][0]
        pay_id = uuid.uuid4().hex
        data = {'method': 'cash', 'amount_cents': account['balance_cents']}
        with ThreadPoolExecutor(max_workers=4) as pool:
            payments = list(pool.map(lambda _: self.request('/api/erp/accounts/1/payments', data, pay_id), range(4)))
        self.assertTrue(all(result == payments[0] for result in payments))
        detail = self.request('/api/erp/accounts/1')
        self.assertEqual(detail['balance_cents'], 0)
        self.assertEqual(detail['account']['status'], 'settled')
        self.assertEqual(len(detail['payments']), 1)
        self.assertIsNone(next(o for o in self.request('/api/state')['orders'] if o['id']==order_result['order_ids'][0])['picked'])
        self.request('/api/erp/accounts/1/payments', {'method':'card','amount_cents':data['amount_cents']}, pay_id, expected=409)

    def test_payment_cannot_overpay_or_modify_payment(self):
        order_id = uuid.uuid4().hex
        self.request('/api/order', self.order(order_id), order_id)
        account = self.request('/api/erp/accounts')['accounts'][0]
        for amount in (account['balance_cents']+1,):
            self.request('/api/erp/accounts/1/payments', {'method':'cash','amount_cents':amount}, uuid.uuid4().hex, expected=409)
        self.request('/api/erp/accounts/1/payments', {'method':'card','amount_cents':account['balance_cents']}, uuid.uuid4().hex)
        with closing(sqlite3.connect(self.simulation.path)) as db, db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute('DELETE FROM erp_payments')

    def test_payment_failure_between_writes_rolls_back_payment_and_receipt(self):
        request_id=uuid.uuid4().hex
        self.request('/api/order',self.order(request_id),request_id)
        amount=self.request('/api/erp/accounts/1')['balance_cents']
        payment_id=uuid.uuid4().hex
        with patch('server.event',side_effect=RuntimeError('fallo inyectado')):
            self.request('/api/erp/accounts/1/payments',{'method':'cash','amount_cents':amount},payment_id,expected=500)
        detail=self.request('/api/erp/accounts/1')
        self.assertEqual((detail['account']['status'],detail['balance_cents'],len(detail['payments'])),('open',amount,0))
        with closing(sqlite3.connect(self.simulation.path)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM action_receipts WHERE request_id=?',(payment_id,)).fetchone()[0],0)

    def test_payment_retry_after_server_restart_returns_same_receipt(self):
        request_id=uuid.uuid4().hex
        self.request('/api/order',self.order(request_id),request_id)
        amount=self.request('/api/erp/accounts/1')['balance_cents']
        payment_id=uuid.uuid4().hex
        data={'method':'cash','amount_cents':amount}
        first=self.request('/api/erp/accounts/1/payments',data,payment_id)
        instance=self.request('/api/state')['instance_id']
        self.httpd.shutdown(); self.thread.join(); self.httpd.server_close()
        self.httpd=self.simulation.create_server(local_demo=True)
        self.thread=threading.Thread(target=self.httpd.serve_forever); self.thread.start()
        self.base=f'http://127.0.0.1:{self.httpd.server_port}'
        self.csrf=self.request('/api/me')['csrf']
        self.assertEqual(self.request('/api/state')['instance_id'],instance)
        self.assertEqual(self.request('/api/erp/accounts/1/payments',data,payment_id),first)
        self.assertEqual(len(self.request('/api/erp/accounts/1')['payments']),1)

    def test_refund_failure_between_writes_rolls_back_every_movement(self):
        request_id=uuid.uuid4().hex
        result=self.request('/api/order',self.order(request_id),request_id)
        charge=self.request('/api/erp/accounts/1')['charges'][0]
        payment=self.request('/api/erp/accounts/1/payments',{'method':'cash','amount_cents':charge['price_cents']*2,'units':[{'charge_id':charge['id'],'units':2}]})
        self.request('/api/pick',{'id':result['order_ids'][0],'version':0})
        refund_id=uuid.uuid4().hex
        data={'payment_id':payment['payment_id'],'charge_id':charge['id'],'units':1,'reason':'Prueba'}
        with patch('server.event',side_effect=RuntimeError('fallo inyectado')):
            self.request('/api/erp/accounts/1/refunds',data,refund_id,expected=500)
        detail=self.request('/api/erp/accounts/1')
        self.assertEqual((detail['balance_cents'],detail['charges'][0]['cancelled_units'],len(detail['refunds'])),(0,0,0))
        with closing(sqlite3.connect(self.simulation.path)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM action_receipts WHERE request_id=?',(refund_id,)).fetchone()[0],0)

    def test_two_different_final_payments_only_one_wins_and_next_order_new_account(self):
        request_id = uuid.uuid4().hex
        self.request('/api/order', self.order(request_id), request_id)
        amount = self.request('/api/erp/accounts')['accounts'][0]['balance_cents']
        def attempt(_):
            headers = {'Content-Type':'application/json', 'X-CSRF-Token':self.csrf, 'X-Request-ID':uuid.uuid4().hex}
            req = Request(self.base+'/api/erp/accounts/1/payments',
                          data=json.dumps({'method':'cash','amount_cents':amount}).encode(), headers=headers)
            try:
                response=urlopen(req,timeout=5)
            except HTTPError as exc:
                response=exc
            with response:
                return response.status
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(attempt, range(2))), [200,409])
        state=self.request('/api/state')
        next_id=uuid.uuid4().hex
        order=self.order(next_id)
        order.update(session_id=state['sessions'][0]['id'], table_version=state['table_versions']['1'])
        self.request('/api/order', order, next_id)
        accounts=self.request('/api/erp/accounts')['accounts']
        self.assertEqual([account['status'] for account in accounts], ['settled','open'])
        self.assertEqual(accounts[0]['session_id'], accounts[1]['session_id'])

    def test_partial_mixed_cash_and_card_cannot_overpay(self):
        request_id=uuid.uuid4().hex
        self.request('/api/order',self.order(request_id),request_id)
        account=self.request('/api/erp/accounts')['accounts'][0]
        amount=account['balance_cents']
        first=self.request('/api/erp/accounts/1/payments',{'method':'cash','amount_cents':100})
        self.assertEqual(first['balance_cents'],amount-100)
        self.request('/api/erp/accounts/1/payments',{'method':'card','amount_cents':amount-99},expected=409)
        second=self.request('/api/erp/accounts/1/payments',{'method':'card','amount_cents':amount-100})
        self.assertEqual(second['balance_cents'],0)
        detail=self.request('/api/erp/accounts/1')
        self.assertEqual([p['method'] for p in detail['payments']],['cash','card'])

    def test_unit_payments_are_bounded_and_cannot_mix_assignment_modes(self):
        request_id=uuid.uuid4().hex
        self.request('/api/order',self.order(request_id),request_id)
        detail=self.request('/api/erp/accounts/1')
        charge=detail['charges'][0]
        unit={'charge_id':charge['id'],'units':1}
        payment={'method':'cash','amount_cents':charge['price_cents'],'units':[unit]}
        self.request('/api/erp/accounts/1/payments',payment)
        self.request('/api/erp/accounts/1/payments',{'method':'card','amount_cents':charge['price_cents']},expected=409)
        self.request('/api/erp/accounts/1/payments',{'method':'card','amount_cents':charge['price_cents']*2,'units':[{'charge_id':charge['id'],'units':2}]},expected=409)
        self.request('/api/erp/accounts/1/payments',{**payment,'method':'card'})
        detail=self.request('/api/erp/accounts/1')
        self.assertEqual(detail['balance_cents'],0)
        self.assertEqual(detail['charges'][0]['paid_units'],2)

    def test_t20_cancels_only_unpaid_line_and_preserves_history(self):
        request_id=uuid.uuid4().hex
        order=self.order(request_id)
        order['items']=[{'name':CATALOG[0][1],'qty':1},{'name':CATALOG[1][1],'qty':1}]
        result=self.request('/api/order',order,request_id)
        detail=self.request('/api/erp/accounts/1')
        paid, unpaid=detail['charges']
        self.request('/api/erp/accounts/1/payments',{'method':'cash','amount_cents':paid['price_cents'],'units':[{'charge_id':paid['id'],'units':1}]})
        self.request('/api/cancel',{'id':result['order_ids'][0],'version':0,'reason':'order_error'},expected=409)
        cancel_id=uuid.uuid4().hex
        data={'id':result['order_ids'][1],'version':0,'reason':'order_error'}
        self.request('/api/cancel',data,cancel_id)
        self.request('/api/cancel',data,cancel_id)
        detail=self.request('/api/erp/accounts/1')
        self.assertEqual(detail['balance_cents'],0)
        self.assertEqual(detail['charges'][1]['cancelled_units'],1)
        with closing(sqlite3.connect(self.simulation.path)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM erp_corrections').fetchone()[0],1)
            self.assertEqual(db.execute('SELECT count(*) FROM erp_charges').fetchone()[0],2)

    def test_t20_rejects_unallocated_partial_payment(self):
        request_id=uuid.uuid4().hex
        result=self.request('/api/order',self.order(request_id),request_id)
        self.request('/api/erp/accounts/1/payments',{'method':'cash','amount_cents':1})
        self.request('/api/cancel',{'id':result['order_ids'][0],'version':0,'reason':'order_error'},expected=409)
        self.assertEqual(self.request('/api/erp/accounts/1')['charges'][0]['cancelled_units'],0)

    def test_refund_served_unit_links_payment_and_never_exceeds_allocation(self):
        request_id=uuid.uuid4().hex
        result=self.request('/api/order',self.order(request_id),request_id)
        detail=self.request('/api/erp/accounts/1')
        charge=detail['charges'][0]
        payment=self.request('/api/erp/accounts/1/payments',{'method':'card','amount_cents':charge['price_cents']*2,'units':[{'charge_id':charge['id'],'units':2}]})
        data={'payment_id':payment['payment_id'],'charge_id':charge['id'],'units':1,'reason':'Prueba de devolución'}
        self.request('/api/erp/accounts/1/refunds',data,expected=409)
        self.request('/api/pick',{'id':result['order_ids'][0],'version':0})
        refund_id=uuid.uuid4().hex
        first=self.request('/api/erp/accounts/1/refunds',data,refund_id)
        self.assertEqual(self.request('/api/erp/accounts/1/refunds',data,refund_id),first)
        detail=self.request('/api/erp/accounts/1')
        self.assertEqual((detail['balance_cents'],detail['charges'][0]['cancelled_units'],detail['charges'][0]['paid_units']),(0,1,1))
        self.request('/api/erp/accounts/1/refunds',data)
        self.request('/api/erp/accounts/1/refunds',data,expected=409)
        detail=self.request('/api/erp/accounts/1')
        self.assertEqual(len(detail['refunds']),2)
        self.assertEqual((detail['charged_cents'],detail['paid_cents'],detail['balance_cents']),(0,0,0))
        summary=self.request('/api/erp/accounts')['summary']
        self.assertEqual(summary['gross_paid_cents'],charge['price_cents']*2)
        self.assertEqual(summary['refunds_cents'],charge['price_cents']*2)

    def test_refund_free_amount_is_bound_and_limited_to_original_payment(self):
        request_id=uuid.uuid4().hex
        order=self.request('/api/order',self.order(request_id),request_id)
        charge=self.request('/api/erp/accounts/1')['charges'][0]
        payment=self.request('/api/erp/accounts/1/payments',{'method':'cash','amount_cents':charge['price_cents']})
        self.request('/api/pick',{'id':order['order_ids'][0],'version':0})
        data={'payment_id':payment['payment_id'],'charge_id':charge['id'],'units':1,'reason':'Prueba'}
        self.request('/api/erp/accounts/1/refunds',data)
        self.request('/api/erp/accounts/1/refunds',data,expected=409)
        detail=self.request('/api/erp/accounts/1')
        self.assertEqual(detail['paid_cents'],0)
        self.assertEqual(detail['balance_cents'],charge['price_cents'])
        self.assertEqual(detail['charges'][0]['paid_units'],0)

    def test_refund_pending_whole_line_cancels_station_atomically(self):
        request_id=uuid.uuid4().hex
        result=self.request('/api/order',self.order(request_id),request_id)
        charge=self.request('/api/erp/accounts/1')['charges'][0]
        payment=self.request('/api/erp/accounts/1/payments',{'method':'cash','amount_cents':charge['price_cents']*2,'units':[{'charge_id':charge['id'],'units':2}]})
        data={'payment_id':payment['payment_id'],'charge_id':charge['id'],'units':2,'reason':'Prueba'}
        self.request('/api/erp/accounts/1/refunds',data)
        self.assertEqual(self.request('/api/state')['orders'],[])
        detail=self.request('/api/erp/accounts/1')
        self.assertEqual((detail['balance_cents'],detail['charges'][0]['cancelled_units']),(0,2))
        with closing(sqlite3.connect(self.simulation.path)) as db:
            self.assertIsNotNone(db.execute('SELECT cancelled FROM orders WHERE id=?',(result['order_ids'][0],)).fetchone()[0])

    def test_correction_of_served_unpaid_units_is_atomic_and_idempotent(self):
        request_id=uuid.uuid4().hex
        order=self.request('/api/order',self.order(request_id),request_id)
        charge=self.request('/api/erp/accounts/1')['charges'][0]
        self.request('/api/pick',{'id':order['order_ids'][0],'version':0})
        data={'charge_id':charge['id'],'units':1,'reason':'Prueba'}
        correction_id=uuid.uuid4().hex
        first=self.request('/api/erp/accounts/1/corrections',data,correction_id)
        self.assertEqual(self.request('/api/erp/accounts/1/corrections',data,correction_id),first)
        detail=self.request('/api/erp/accounts/1')
        self.assertEqual(detail['balance_cents'],charge['price_cents'])
        self.assertEqual(detail['charges'][0]['cancelled_units'],1)
        self.request('/api/erp/accounts/1/corrections',{'charge_id':charge['id'],'units':2,'reason':'Prueba'},expected=409)

    def test_concurrent_refunds_cannot_return_same_unit_twice(self):
        request_id=uuid.uuid4().hex
        order=self.order(request_id)
        order['items'][0]['qty']=1
        result=self.request('/api/order',order,request_id)
        charge=self.request('/api/erp/accounts/1')['charges'][0]
        payment=self.request('/api/erp/accounts/1/payments',{'method':'card','amount_cents':charge['price_cents'],'units':[{'charge_id':charge['id'],'units':1}]})
        self.request('/api/pick',{'id':result['order_ids'][0],'version':0})
        data={'payment_id':payment['payment_id'],'charge_id':charge['id'],'units':1,'reason':'Prueba'}
        def attempt(_):
            headers={'Content-Type':'application/json','X-CSRF-Token':self.csrf,'X-Request-ID':uuid.uuid4().hex}
            req=Request(self.base+'/api/erp/accounts/1/refunds',data=json.dumps(data).encode(),headers=headers)
            try:response=urlopen(req,timeout=5)
            except HTTPError as exc:response=exc
            with response:return response.status
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(attempt,range(2))),[200,409])
        self.assertEqual(len(self.request('/api/erp/accounts/1')['refunds']),1)

    def test_dashboard_summary_includes_accounts_beyond_first_page(self):
        with closing(sqlite3.connect(self.simulation.path)) as db,db:
            for index in range(101):
                session_id=db.execute('INSERT INTO table_sessions(table_no,opened,closed) VALUES(1,?,?)',(index,index+1)).lastrowid
                db.execute("INSERT INTO erp_accounts(session_id,status,created) VALUES(?,'settled',?)",(session_id,index))
        data=self.request('/api/erp/accounts')
        self.assertEqual(len(data['accounts']),100)
        self.assertEqual(data['summary']['count'],101)

    def test_incident_releases_table_without_losing_debt_and_accepts_late_payment(self):
        request_id=uuid.uuid4().hex
        order=self.request('/api/order',self.order(request_id),request_id)
        data={'reason':'Prueba de impago'}
        self.request('/api/erp/accounts/1/incident',data,expected=409)
        self.request('/api/pick',{'id':order['order_ids'][0],'version':0})
        incident_id=uuid.uuid4().hex
        first=self.request('/api/erp/accounts/1/incident',data,incident_id)
        self.assertEqual(self.request('/api/erp/accounts/1/incident',data,incident_id),first)
        self.httpd.shutdown(); self.thread.join(); self.httpd.server_close()
        self.httpd=self.simulation.create_server(local_demo=True)
        self.thread=threading.Thread(target=self.httpd.serve_forever); self.thread.start()
        self.base=f'http://127.0.0.1:{self.httpd.server_port}'
        self.csrf=self.request('/api/me')['csrf']
        state=self.request('/api/state')
        self.assertEqual(state['sessions'],[])
        next_id=uuid.uuid4().hex
        new_order=self.order(next_id)
        new_order['table_version']=state['table_versions']['1']
        self.request('/api/order',new_order,next_id)
        accounts=self.request('/api/erp/accounts')['accounts']
        self.assertEqual([a['status'] for a in accounts],['incident','open'])
        self.assertNotEqual(accounts[0]['session_id'],accounts[1]['session_id'])
        self.assertEqual(accounts[0]['balance_cents'],first['balance_cents'])
        self.request('/api/erp/accounts/1/payments',{'method':'cash','amount_cents':first['balance_cents']})
        detail=self.request('/api/erp/accounts/1')
        self.assertEqual((detail['balance_cents'],detail['incident']['resolution']),(0,'paid'))

    def test_waive_incident_does_not_record_payment(self):
        request_id=uuid.uuid4().hex
        result=self.request('/api/order',self.order(request_id),request_id)
        self.request('/api/pick',{'id':result['order_ids'][0],'version':0})
        incident=self.request('/api/erp/accounts/1/incident',{'reason':'Prueba'})
        resolution=self.request('/api/erp/accounts/1/waive',{'reason':'Decisión simulada'})
        self.assertEqual(resolution['waived_cents'],incident['balance_cents'])
        detail=self.request('/api/erp/accounts/1')
        self.assertEqual((detail['paid_cents'],detail['balance_cents'],detail['incident']['resolution']),(0,0,'waived'))
        self.assertEqual(detail['payments'],[])
        summary=self.request('/api/erp/accounts')['summary']
        self.assertEqual((summary['gross_paid_cents'],summary['waived_cents']),(0,incident['balance_cents']))
        self.request('/api/erp/accounts/1/payments',{'method':'cash','amount_cents':1},expected=409)

    def test_closing_visit_requires_both_preparation_and_settlement(self):
        request_id=uuid.uuid4().hex
        order=self.request('/api/order',self.order(request_id),request_id)
        state=self.request('/api/state')
        session_id=state['sessions'][0]['id']
        close={'table':1,'session_id':session_id}
        self.request('/api/close-table',close,expected=409)
        amount=self.request('/api/erp/accounts/1')['balance_cents']
        payment=self.request('/api/erp/accounts/1/payments',{'method':'cash','amount_cents':amount})
        self.request('/api/close-table',close,expected=409)
        self.request('/api/pick',{'id':order['order_ids'][0],'version':0})
        self.request('/api/close-table',close)
        with closing(sqlite3.connect(self.simulation.path)) as db:
            cash=db.execute('SELECT id FROM erp_cash_sessions WHERE closed IS NULL').fetchone()[0]
            self.assertEqual(db.execute('SELECT cash_session_id FROM erp_payments WHERE id=?',(payment['payment_id'],)).fetchone()[0],cash)
        self.assertEqual(self.request('/api/state')['sessions'],[])

    def test_backup_restore_preserves_erp_and_revokes_sessions(self):
        request_id=uuid.uuid4().hex
        self.request('/api/order',self.order(request_id),request_id)
        detail=self.request('/api/erp/accounts/1')
        self.request('/api/erp/accounts/1/payments',{'method':'cash','amount_cents':detail['balance_cents']})
        old_instance=self.request('/api/state')['instance_id']
        backup=self.simulation.path.parent/'backup'
        restored=self.simulation.path.parent/'restored'
        create_backup(self.simulation.path,backup)
        verify_backup(backup)
        restore_backup(backup,restored)
        with closing(sqlite3.connect(restored/'guiti.db')) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM erp_charges').fetchone()[0],1)
            self.assertEqual(db.execute('SELECT count(*) FROM erp_payments').fetchone()[0],1)
            self.assertEqual(db.execute('SELECT count(*) FROM action_receipts').fetchone()[0],2)
            self.assertEqual(db.execute('SELECT count(*) FROM auth_sessions').fetchone()[0],0)
            self.assertNotEqual(db.execute("SELECT value FROM app_meta WHERE key='instance_id'").fetchone()[0],old_instance)
            self.assertFalse(db.execute('PRAGMA foreign_key_check').fetchall())


if __name__ == '__main__':
    unittest.main()
