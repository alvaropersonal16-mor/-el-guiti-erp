import sqlite3
from unittest.mock import patch

import server
from http_fixture import IsolatedHTTPCase


class Transitions(IsolatedHTTPCase):
    def test_get_is_read_only_even_if_legacy_batch_needs_reconciliation(self):
        mont, = self.order(7, ('Montadito de lomo (Solo)', 2))
        with server.conn() as c:
            c.execute('UPDATE batches SET activated=0 WHERE id=?', (mont['batch'],))
            before = c.total_changes
        for _ in range(2):
            self.assertEqual(self.batch(mont)['activated'], 0)
        # Reanudar es una escritura: reconcilia sin necesitar un GET posterior.
        self.action('pause', {'batch': mont['batch'], 'pause': False})
        with server.conn() as c:
            self.assertEqual(c.execute('SELECT activated FROM batches WHERE id=?', (mont['batch'],)).fetchone()[0], 1)

    def test_last_pick_activation_and_events_roll_back_as_one_transaction(self):
        kitchen, mont = self.order(7, ('Almeja Chirla (Ración)', 2), ('Montadito de lomo (Solo)', 3))
        before = self.state()
        original = server.reconcile
        def fail_after_activation(c):
            original(c)
            raise sqlite3.OperationalError('fallo tras activar')
        with patch('server.reconcile', side_effect=fail_after_activation):
            self.pick(kitchen, expected=500)
        after = self.state()
        for key in ('orders', 'batches', 'events'):
            self.assertEqual(before[key], after[key])
        self.pick(kitchen)
        # Inspeccion directa: la activacion no depende del siguiente GET.
        with server.conn() as c:
            self.assertEqual(c.execute('SELECT activated FROM batches WHERE id=?', (mont['batch'],)).fetchone()[0], 1)

    def test_undo_reconciles_in_write_without_revoking_existing_activation(self):
        kitchen, mont = self.order(7, ('Almeja Chirla (Ración)', 1), ('Montadito de lomo (Solo)', 2))
        self.pick(kitchen)
        self.pick(mont)
        self.action('undo', {'id': mont['id']})
        self.action('undo', {'id': kitchen['id']})
        self.assertEqual(self.batch(mont)['activated'], 1)
        self.assertIsNone(self.line(kitchen)['picked'])
        # El context manager cierra realmente la conexion y conserva rollback.
        with server.conn() as connection:
            connection.execute('SELECT 1')
        with self.assertRaises(sqlite3.ProgrammingError):
            connection.execute('SELECT 1')
