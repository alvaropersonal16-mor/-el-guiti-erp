import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import migrations
from http_fixture import IsolatedHTTPCase


def legacy_database(path, with_requests=True):
    with closing(sqlite3.connect(path)) as c, c:
        c.execute('CREATE TABLE orders(id INTEGER PRIMARY KEY AUTOINCREMENT,table_no INTEGER NOT NULL,product TEXT NOT NULL,station TEXT NOT NULL,qty INTEGER NOT NULL,created REAL NOT NULL,picked REAL,batch INTEGER NOT NULL)')
        c.execute('CREATE TABLE batches(id INTEGER PRIMARY KEY AUTOINCREMENT,table_no INTEGER NOT NULL,created REAL NOT NULL,manual_pause INTEGER NOT NULL DEFAULT 0,activated INTEGER NOT NULL DEFAULT 0,picked REAL)')
        c.execute('INSERT INTO batches VALUES(1,7,1,1,0,NULL)')
        c.executemany('INSERT INTO orders VALUES(?,?,?,?,?,?,?,?)', [
            (1,7,'Almejas','cocina',2,1,None,1), (2,7,'Montadito de lomo','montaditos',3,2,None,1),
            (3,8,'Croquetas','cocina',4,3,5,0), (4,8,'Almejas','cocina',6,4,6,0)])
        if with_requests:
            c.execute('CREATE TABLE requests(request_id TEXT PRIMARY KEY,payload TEXT NOT NULL,result TEXT NOT NULL)')
            c.execute('INSERT INTO requests VALUES(?,?,?)', ('legacy-request-0001', '{}', json.dumps({'ok':True,'order_ids':[3,4],'batch':None})))


class Migrations(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='el-guiti-migration-')
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'ejemplo.db'

    def snapshot(self):
        with closing(sqlite3.connect(self.path)) as c:
            return (c.execute('SELECT id,table_no,product,station,qty,created,picked,batch FROM orders ORDER BY id').fetchall(),
                    c.execute('SELECT id,table_no,created,manual_pause,activated,picked FROM batches ORDER BY id').fetchall())

    def test_legacy_preserves_all_fields_backup_and_schema_version(self):
        legacy_database(self.path)
        before = self.snapshot()
        migrations.migrate(self.path)
        self.assertEqual(before, self.snapshot())
        backups = list(self.path.parent.glob('*.bak'))
        self.assertEqual(len(backups), 1)
        with closing(sqlite3.connect(backups[0])) as c:
            self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0], 0)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM orders').fetchone()[0], 4)
        with closing(sqlite3.connect(self.path)) as c:
            self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0], migrations.SCHEMA_VERSION)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM schema_migrations').fetchone()[0], migrations.SCHEMA_VERSION)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM command_headers').fetchone()[0], 2)
            self.assertEqual(c.execute('SELECT COUNT(DISTINCT command_id) FROM orders WHERE id IN (3,4)').fetchone()[0], 1)
            self.assertEqual(c.execute('PRAGMA foreign_key_check').fetchall(), [])
            revision = c.execute("SELECT value FROM app_meta WHERE key='revision'").fetchone()[0]
        migrations.migrate(self.path)
        self.assertEqual(before, self.snapshot())
        self.assertEqual(len(list(self.path.parent.glob('*.bak'))), 1)
        with closing(sqlite3.connect(self.path)) as c:
            self.assertEqual(c.execute("SELECT value FROM app_meta WHERE key='revision'").fetchone()[0], revision)

    def test_missing_old_request_identity_is_marked_not_falsely_merged(self):
        legacy_database(self.path, with_requests=False)
        migrations.migrate(self.path)
        with closing(sqlite3.connect(self.path)) as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM command_headers WHERE legacy_inferred=1').fetchone()[0], 2)

    def test_migration_failure_rolls_back_schema_and_data(self):
        legacy_database(self.path)
        before = self.snapshot()
        original = migrations.migration_1
        def fail(c):
            original(c)
            raise RuntimeError('fallo simulado')
        with patch('migrations.migration_1', side_effect=fail), self.assertRaises(RuntimeError):
            migrations.migrate(self.path)
        self.assertEqual(before, self.snapshot())
        with closing(sqlite3.connect(self.path)) as c:
            self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0], 0)
            self.assertNotIn('command_id', [r[1] for r in c.execute('PRAGMA table_info(orders)')])
        migrations.migrate(self.path)
        self.assertEqual(before, self.snapshot())

    def test_newer_schema_is_refused_without_modification(self):
        with closing(sqlite3.connect(self.path)) as c:
            c.execute('PRAGMA user_version=999')
        with self.assertRaises(RuntimeError):
            migrations.migrate(self.path)
        with closing(sqlite3.connect(self.path)) as c:
            self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0], 999)

    def test_upgrade_from_version_one_preserves_identity_and_original_fields(self):
        legacy_database(self.path)
        with patch('migrations.SCHEMA_VERSION',1):
            migrations.migrate(self.path)
        before=self.snapshot()
        with closing(sqlite3.connect(self.path)) as c:
            commands=c.execute('SELECT id,table_no,created,request_id,legacy_inferred FROM command_headers ORDER BY id').fetchall()
        migrations.migrate(self.path)
        self.assertEqual(self.snapshot(),before)
        with closing(sqlite3.connect(self.path)) as c:
            self.assertEqual(c.execute('SELECT id,table_no,created,request_id,legacy_inferred FROM command_headers ORDER BY id').fetchall(),commands)
            self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],migrations.SCHEMA_VERSION)

    def test_index_migration_failure_preserves_version_two_and_can_retry(self):
        legacy_database(self.path)
        with patch('migrations.SCHEMA_VERSION',2):
            migrations.migrate(self.path)
        original=migrations.migration_3
        def fail(c):
            original(c)
            raise RuntimeError('fallo de indices')
        with patch('migrations.migration_3',side_effect=fail),self.assertRaises(RuntimeError):
            migrations.migrate(self.path)
        with closing(sqlite3.connect(self.path)) as c:
            self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],2)
            self.assertFalse(c.execute("SELECT 1 FROM sqlite_master WHERE name='idx_orders_live_id'").fetchone())
        migrations.migrate(self.path)

    def test_cancellation_migration_failure_rolls_back_and_preserves_v6_backup(self):
        legacy_database(self.path)
        with patch('migrations.SCHEMA_VERSION',6):
            migrations.migrate(self.path)
        before=self.snapshot()
        original=migrations.migration_7
        def fail(c):
            original(c)
            raise RuntimeError('fallo de anulaciones')
        with patch('migrations.migration_7',side_effect=fail),self.assertRaises(RuntimeError):
            migrations.migrate(self.path)
        with closing(sqlite3.connect(self.path)) as c:
            self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],6)
            self.assertNotIn('cancelled',[r[1] for r in c.execute('PRAGMA table_info(orders)')])
        self.assertEqual(before,self.snapshot())
        self.assertTrue(list(self.path.parent.glob('*.migration-v6-*.bak')))
        migrations.migrate(self.path)
        self.assertEqual(before,self.snapshot())


class CommandIdentity(IsolatedHTTPCase):
    def test_kitchen_only_has_shared_command_id_and_retry_keeps_it(self):
        payload={'request_id':'command-identity-0001','table':7,'items':[{'name':'Almeja Chirla (Ración)','qty':2},{'name':'Croquetas','qty':3}]}
        result=self.action('order',payload)
        self.assertEqual(result,self.action('order',payload))
        state=self.state()
        self.assertEqual(len(state['commands']),1)
        self.assertEqual({o['command_id'] for o in state['orders']},{result['command_id']})
        self.assertEqual(state['batches'],[])
        other,=self.order(7,('Almeja Chirla (Ración)',1))
        self.assertNotEqual(other['command_id'],result['command_id'])
