import server
from http_fixture import IsolatedHTTPCase


class LineNotes(IsolatedHTTPCase):
    def send(self, items, expected=200, rid='note-test-request-01'):
        return self.action('order', {'table': 9, 'request_id': rid, 'items': items}, expected)

    def test_notes_are_stored_per_line_and_visible_in_state_and_history(self):
        self.send([{'name': 'Cortado', 'qty': 3}, {'name': 'Cortado', 'qty': 1, 'note': '  sin azúcar '},
                   {'name': 'Almeja Chirla (Ración)', 'qty': 1, 'note': 'sin sal'}])
        lines = self.operational_state()['orders']
        self.assertEqual([(o['product'], o['qty'], o['note']) for o in lines],
                         [('Cortado', 3, None), ('Cortado', 1, 'sin azúcar'), ('Almeja Chirla (Ración)', 1, 'sin sal')])
        self.assertEqual([o['note'] for o in server.state(history=True)['orders']], [None, 'sin azúcar', 'sin sal'])

    def test_invalid_notes_rejected_without_writing(self):
        for i, note in enumerate(('x' * 121, 5, ['a'], 'a\nb', '\x00')):
            with self.subTest(note=note):
                self.send([{'name': 'Cortado', 'qty': 1, 'note': note}], 400, 'note-test-bad-%010d' % i)
        self.assertEqual(self.operational_state()['orders'], [])

    def test_blank_note_is_no_note_and_retry_is_idempotent(self):
        first = self.send([{'name': 'Cortado', 'qty': 1, 'note': '   '}])
        again = self.send([{'name': 'Cortado', 'qty': 1, 'note': '   '}])
        self.assertEqual(first['order_ids'], again['order_ids'])
        self.assertIsNone(self.operational_state()['orders'][0]['note'])
