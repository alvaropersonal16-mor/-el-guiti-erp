from http_fixture import IsolatedHTTPCase


class Revision(IsolatedHTTPCase):
    def test_revision_changes_only_with_committed_write_and_not_retry(self):
        before = self.state()
        payload = {'request_id': 'revision-test-000001', 'table': 7,
                   'items': [{'name': 'Almeja Chirla (Ración)', 'qty': 1}]}
        self.action('order', payload)
        after = self.state()
        self.assertEqual(after['revision'], before['revision'] + 1)
        self.assertEqual(after['instance_id'], before['instance_id'])
        self.action('order', payload)
        self.action('pick', {'id': 999999}, expected=400)
        self.assertEqual(self.state()['revision'], after['revision'])
        self.assertEqual(self.state()['revision'], after['revision'])
        self.action('pick', {'id': after['orders'][0]['id']})
        self.assertEqual(self.state()['revision'], after['revision'] + 1)
