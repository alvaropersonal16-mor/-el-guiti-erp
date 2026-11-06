import json
import sqlite3
import tempfile
import unittest
import uuid
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import migrations
from auth_helper import identity
from http_fixture import IsolatedHTTPCase
from test_migrations import legacy_database

COLD, DRINK, KITCHEN, MONT = 'Boquerones', 'Café con leche', 'Almeja Chirla (Ración)', 'Montadito de lomo (Solo)'


class Barra(IsolatedHTTPCase):
    def as_user(self, headers, path, data=None, expected=200):
        r = Request(self.base + path, data=None if data is None else json.dumps(data).encode(), headers={'X-Request-ID': uuid.uuid4().hex, **headers})
        try:
            response = urlopen(r, timeout=5)
        except HTTPError as e:
            response = e
        with response:
            body = response.read()
            self.assertEqual(response.status, expected, body[:200])
            return json.loads(body) if expected == 200 else None

    def ticket(self, lines):
        return [{'id': o['id'], 'version': o['version']} for o in lines]

    def test_history_station_permissions_partial_pick_and_pagination(self):
        cold, drink, kitchen = self.order(7, (COLD, 2), (DRINK, 3), (KITCHEN, 1))
        bar = identity(self.base, 'bar_history', 'barra')
        self.as_user(bar, '/api/pick', {'id': cold['id'], 'version': cold['version']})
        history = self.as_user(bar, '/api/bar-history')
        self.assertEqual([o['id'] for o in history['orders']], [cold['id'], drink['id']])
        self.assertIsNotNone(history['orders'][0]['picked'])
        self.assertIsNone(history['orders'][1]['picked'])
        for role in ('waiter', 'cocina', 'montaditos'):
            self.as_user(identity(self.base, 'history_' + role, role), '/api/bar-history', expected=403)
        self.as_user(bar, '/api/bar-history?before=-1', expected=400)
        self.as_user(bar, '/api/bar-history?before=bad', expected=400)
        # Complete and cancelled tickets remain available; pagination is by command,
        # so lines of the same ticket never split across pages.
        self.action('cancel', {'id': drink['id'], 'version': drink['version'], 'reason': 'sold_out'})
        for _ in range(40):
            line, = self.order(8, (DRINK, 1))
            self.as_user(bar, '/api/pick', {'id': line['id'], 'version': line['version']})
        latest = self.as_user(bar, '/api/bar-history')
        self.assertEqual(len(latest['orders']), 40)
        older = self.as_user(bar, '/api/bar-history?before=' + str(latest['next_before']))
        self.assertEqual([o['id'] for o in older['orders']], [cold['id'], drink['id']])
        self.assertIsNotNone(older['orders'][1]['cancelled'])
        self.assertIsNone(older['next_before'])

    def test_ticket_is_atomic_and_does_not_touch_other_stations(self):
        kitchen, cold, drink = self.order(7, (KITCHEN, 1), (COLD, 2), (DRINK, 3))
        bar = identity(self.base, 'barra1', 'barra')
        command = cold['command_id']
        self.assertEqual((cold['station'], drink['station']), ('barra', 'barra'))
        # versión obsoleta o ticket incompleto: nada cambia
        self.as_user(bar, '/api/pick-ticket', {'command_id': command, 'lines': [{'id': cold['id'], 'version': 9}, {'id': drink['id'], 'version': 0}]}, 409)
        self.as_user(bar, '/api/pick-ticket', {'command_id': command, 'lines': self.ticket([cold])}, 409)
        self.assertEqual([self.line(cold)['picked'], self.line(drink)['picked']], [None, None])
        for role in ('cocina', 'waiter'):
            self.as_user(identity(self.base, role + 'x', role), '/api/pick-ticket', {'command_id': command, 'lines': self.ticket([cold, drink])}, 403)
        result = self.as_user(bar, '/api/pick-ticket', {'command_id': command, 'lines': self.ticket([cold, drink])})
        self.assertEqual(len(result['lines']), 2)
        self.assertIsNotNone(self.line(cold)['picked'])
        self.assertIsNotNone(self.line(drink)['picked'])
        self.assertIsNone(self.line(kitchen)['picked'])
        self.as_user(bar, '/api/pick-ticket', {'command_id': command, 'lines': self.ticket([cold, drink])}, 409)
        self.as_user(bar, '/api/pick', {'id': kitchen['id'], 'version': kitchen['version']}, 403)

    def test_undo_ticket_restores_all_lines_only_once(self):
        cold, drink = self.order(5, (COLD, 1), (DRINK, 1))
        bar = identity(self.base, 'barra2', 'barra')
        done = self.as_user(bar, '/api/pick-ticket', {'command_id': cold['command_id'], 'lines': self.ticket([cold, drink])})
        candidate = self.as_user(bar, '/api/undo-candidate')['candidate']
        self.assertEqual(sorted(l['id'] for l in candidate['lines']), sorted([cold['id'], drink['id']]))
        self.as_user(bar, '/api/undo-ticket', {'command_id': cold['command_id'], 'lines': [{'id': cold['id'], 'version': 0}, done['lines'][1]]}, 409)
        self.assertIsNotNone(self.line(cold)['picked'])
        self.as_user(bar, '/api/undo-ticket', {'command_id': cold['command_id'], 'lines': done['lines']})
        self.assertEqual([self.line(cold)['picked'], self.line(drink)['picked']], [None, None])
        self.as_user(bar, '/api/undo-ticket', {'command_id': cold['command_id'], 'lines': done['lines']}, 409)

    def test_bar_does_not_delay_montaditos_and_cancel_keeps_rest(self):
        cold, drink, mont = self.order(6, (COLD, 1), (DRINK, 1), (MONT, 2))
        self.assertTrue(self.batch(mont)['activated'])
        self.action('cancel', {'id': cold['id'], 'version': cold['version'], 'reason': 'sold_out'})
        self.assertIsNone(self.line(drink)['picked'])
        self.assertIsNotNone(self.line(cold)['cancelled'])
        self.assertTrue(self.batch(mont)['activated'] and self.batch(mont)['finished_at'] is None)
        bar = identity(self.base, 'barra3', 'barra')
        self.as_user(bar, '/api/pick-ticket', {'command_id': cold['command_id'], 'lines': self.ticket([self.line(drink)])})
        self.assertIsNone(self.line(mont)['picked'])


class MigrationBarra(unittest.TestCase):
    def test_v7_to_v8_keeps_users_and_sessions(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'v7.db'
            legacy_database(path)
            with patch('migrations.SCHEMA_VERSION', 7):
                migrations.migrate(path)
            with closing(sqlite3.connect(path)) as c, c:
                c.execute("INSERT INTO users(id,username,password_hash,role,can_cancel) VALUES(4,'camarero','x','waiter',1)")
                c.execute("INSERT INTO auth_sessions VALUES('h',4,'dispositivo-1','csrf',9e9)")
                with self.assertRaises(sqlite3.IntegrityError):
                    c.execute("INSERT INTO users(username,password_hash,role) VALUES('b','x','barra')")
            migrations.migrate(path)
            with closing(sqlite3.connect(path)) as c, c:
                c.execute('PRAGMA foreign_keys=ON')
                self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0], migrations.SCHEMA_VERSION)
                self.assertEqual(c.execute("SELECT id,role,can_cancel FROM users WHERE username='camarero'").fetchone(), (4, 'waiter', 1))
                self.assertEqual(c.execute("SELECT user_id FROM auth_sessions WHERE token_hash='h'").fetchone(), (4,))
                self.assertEqual(c.execute('PRAGMA foreign_key_check').fetchall(), [])
                c.execute("INSERT INTO users(username,password_hash,role) VALUES('b','x','barra')")
