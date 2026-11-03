import json

import server
from benchmark_t15 import seed_history, measure
from http_fixture import IsolatedHTTPCase


class ActiveState(IsolatedHTTPCase):
    def test_large_history_filtered_ordered_and_indexed_without_deletion(self):
        seed_history()
        active=self.operational_state()
        self.assertEqual([o['id'] for o in active['orders']],[30001,30002,30003])
        self.assertEqual([o['qty'] for o in active['orders']],[2,2,2])
        self.assertEqual(len(active['commands']),1)
        self.assertEqual(len(active['batches']),1)
        self.assertEqual(len(active['sessions']),1)
        history=server.state(history=True)
        expected=[o for o in history['orders'] if o['picked'] is None and o['session_id']==1001]
        self.assertEqual(active['orders'],expected)
        self.assertEqual(active['revision'],history['revision'])
        # Parametros URL no habilitan el historial interno.
        public=json.loads(self.request('/api/state?history=true')[0])
        self.assertEqual(public['orders'],expected)
        result=measure(samples=3)
        self.assertEqual(result['full']['orders'],30003)
        self.assertLess(result['active']['bytes'],result['full']['bytes']/100)
        self.assertTrue(any(('idx_orders_live' in step or 'idx_orders_pending' in step) for step in result['query_plan']),result)
        with server.conn() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM orders').fetchone()[0],30003)

    def test_picked_lines_disappear_and_undo_restores_original_order(self):
        first,=self.order(1,('Almeja Chirla (Ración)',2))
        last,=self.order(1,('Almeja Chirla (Ración)',3))
        self.pick(first)
        self.assertEqual([o['id'] for o in self.operational_state()['orders']],[last['id']])
        self.action('undo',{'id':first['id']})
        self.assertEqual([o['id'] for o in self.operational_state()['orders']],[first['id'],last['id']])
        self.pick(first);self.pick(last)
        self.action('close-table',{'table':1,'session_id':self.line(first)['session_id']})
        active=self.operational_state()
        for key in ('orders','commands','batches','sessions'):
            self.assertEqual(active[key],[])
        self.assertEqual(len(self.state()['orders']),2)
