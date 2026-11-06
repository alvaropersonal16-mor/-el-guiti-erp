import copy
from pathlib import Path
import sqlite3
import tempfile
import unittest
from spike_odoo.protocol import command, total, stable_id, cents, ReviewRequired
from spike_odoo.bridge import Ledger, Source


class BridgeProtocolTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(id=i, command_id=1, session_id=1, table_no=1,
                          product=n, qty=q, note='', cancelled=None)
                     for i, (n, q) in enumerate([('Croquetas', 2), ('Montadito de lomo (Solo)', 1), ('Cortado', 2)], 1)]

    def test_fixture_exact_cents(self):
        self.assertEqual(total(command('lab-a', self.rows)), 1250)
        self.assertEqual(cents('12.50'), 1250)

    def test_retry_stable_and_pick_independent(self):
        original = command('lab-a', self.rows)
        for row in self.rows:
            row.update(picked=123, version=7)
        self.assertEqual(command('lab-a', list(reversed(self.rows))), original)

    def test_instances_do_not_collide(self):
        self.assertNotEqual(stable_id('a', 'line', 1), stable_id('b', 'line', 1))

    def test_cancel_requires_review(self):
        self.rows[0]['cancelled'] = 123
        with self.assertRaises(ReviewRequired):
            command('a', self.rows)

    def test_unknown_and_fractional_rejected(self):
        for field, value in [('product', 'No mapeado'), ('qty', 1.5), ('qty', True)]:
            rows = copy.deepcopy(self.rows)
            rows[0][field] = value
            with self.assertRaises(ReviewRequired):
                command('a', rows)

    def test_no_mixed_visits_or_duplicate_lines(self):
        self.rows[0]['session_id'] = 2
        with self.assertRaises(ReviewRequired):
            command('a', self.rows)
        with self.assertRaises(ReviewRequired):
            command('a', [self.rows[0], self.rows[0]])

    def test_private_source_enforced_before_credentials(self):
        for url in ['https://example.com', 'http://127.0.0.1:9999', 'http://localhost:18876']:
            with self.assertRaises(ReviewRequired):
                Source(url, 'unused', 'unused')

    def test_ledger_survives_retry_restart_and_updates_payment(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'shadow.db'
            ledger = Ledger(path)
            ledger.put('1', 'hash', {'paid_cents': 0})
            ledger.put('1', 'hash', {'paid_cents': 1250})
            ledger.db.close()
            ledger = Ledger(path)
            self.assertEqual(ledger.db.execute('SELECT COUNT(*) FROM receipts').fetchone()[0], 1)
            with self.assertRaises(ReviewRequired):
                ledger.put('1', 'different', {})
            ledger.db.close()
