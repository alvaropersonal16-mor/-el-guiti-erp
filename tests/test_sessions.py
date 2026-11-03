from http_fixture import IsolatedHTTPCase


class TableSessions(IsolatedHTTPCase):
    def test_empty_table_token_rejects_draft_from_before_open_and_close(self):
        line, = self.order(1, ('Almeja Chirla (Ración)', 1))
        self.pick(line)
        self.action('close-table', {'table':1,'session_id':line['session_id']})
        before=self.state()
        stale={'table':1,'session_id':None,'table_version':0,'request_id':'empty-stale-000001','items':[{'name':'Croquetas','qty':1}]}
        self.action('order',stale,expected=409)
        self.assertEqual(self.state()['revision'],before['revision'])
        self.assertEqual(self.operational_state()['orders'],[])

    def test_kitchen_previous_command_blocks_only_same_visit(self):
        kitchen, = self.order(1, ('Almeja Chirla (Ración)', 2))
        mont, = self.order(1, ('Montadito de lomo (Solo)', 3))
        first = self.line(kitchen)['session_id']
        self.assertEqual(self.line(mont)['session_id'], first)
        self.assertEqual(self.batch(mont)['activated'], 0)
        self.pick(kitchen)
        self.pick(mont)
        self.action('close-table', {'table': 1, 'session_id': first})
        other, = self.order(1, ('Montadito de salchicha (Solo)', 1))
        self.assertNotEqual(self.line(other)['session_id'], first)
        self.assertEqual(self.batch(other)['activated'], 1)
        self.action('undo', {'id': kitchen['id']}, expected=409)
        self.assertEqual(self.batch(other)['activated'], 1)

    def test_stale_order_and_wrong_table_close_are_rejected_without_writes(self):
        line, = self.order(1, ('Almeja Chirla (Ración)', 1))
        session = self.line(line)['session_id']
        self.pick(line)
        self.action('close-table', {'table': 2, 'session_id': session}, expected=409)
        self.action('close-table', {'table': 1, 'session_id': session})
        before = self.state()
        data={'table':1,'session_id':session,'request_id':'stale-session-000001','items':[{'name':'Almeja Chirla (Ración)','qty':1}]}
        result=self.action('order',data,expected=409)
        self.assertEqual(result['code'],'session_conflict')
        after=self.state()
        for key in ('orders','batches','commands','sessions','revision'):
            self.assertEqual(before[key],after[key])
        data.pop('session_id')
        self.request('/api/order',data,expected=400)

    def test_retry_confirmed_order_after_close_does_not_open_new_visit(self):
        data={'table':1,'session_id':None,'request_id':'retry-closed-000001','items':[{'name':'Almeja Chirla (Ración)','qty':1}]}
        result=self.action('order',data)
        line=self.state()['orders'][0]
        self.pick(line)
        self.action('close-table',{'table':1,'session_id':line['session_id']})
        self.assertEqual(self.action('order',data),result)
        self.assertFalse(any(s['closed'] is None for s in self.state()['sessions']))
