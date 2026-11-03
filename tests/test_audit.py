import json
import sqlite3
import uuid
from urllib.request import Request, urlopen
from unittest.mock import patch

import server
from http_fixture import IsolatedHTTPCase


class Audit(IsolatedHTTPCase):
    def replay(self, action, data, request_id):
        r=Request(self.base+'/api/'+action,data=json.dumps(data).encode(),headers={**self.auth_headers,'X-Request-ID':request_id})
        with urlopen(r,timeout=5) as response:
            return json.load(response)

    def test_actor_device_request_entity_and_retry(self):
        line,=self.order(7,('Almeja Chirla (Ración)',2))
        rid=uuid.uuid4().hex
        first=self.replay('pick',{'id':line['id'],'version':line['version']},rid)
        self.assertEqual(first,self.replay('pick',{'id':line['id'],'version':line['version']},rid))
        with server.conn() as c:
            events=[dict(e) for e in c.execute('SELECT * FROM events WHERE request_id=?',(rid,))]
            self.assertEqual(len(events),1)
            e=events[0]
            self.assertEqual((e['actor'],e['device']),('testadmin','test-device-0001'))
            self.assertEqual(json.loads(e['entity'])['id'],line['id'])
            self.assertGreater(e['at'],0)
        audit=json.loads(self.request('/api/audit?after=0')[0])
        self.assertTrue(any(e['request_id']==rid for e in audit['events']))

    def test_event_failure_rolls_back_receipt_and_state(self):
        line,=self.order(7,('Almeja Chirla (Ración)',1))
        before=self.state()
        with patch('server.event',side_effect=sqlite3.OperationalError('injected')):
            self.pick(line,expected=500)
        after=self.state()
        for key in ('orders','events','revision'):
            self.assertEqual(before[key],after[key])

    def test_other_actor_cannot_claim_order_retry(self):
        from auth_helper import identity
        payload=dict(table=7,session_id=None,table_version=0,request_id=uuid.uuid4().hex,items=[dict(name='Almeja Chirla (Ración)',qty=1)])
        self.action('order',payload)
        self.auth_headers=identity(self.base,'another','waiter')
        self.action('order',payload,expected=403)
