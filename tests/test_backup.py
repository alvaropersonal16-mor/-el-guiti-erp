import concurrent.futures
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

import server
from http_fixture import IsolatedHTTPCase
from storage_backup import create_backup, verify_backup, restore_backup, inspect_database, sha256


K = 'Almeja Chirla (Ración)'
M = 'Montadito de lomo (Solo)'
B = 'Café con leche'


class Backup(IsolatedHTTPCase):
    @unittest.skipUnless(sys.platform == 'win32', 'Windows Task Scheduler template')
    def test_disabled_scheduler_template_exports_without_registration_or_overwrite(self):
        root = Path(__file__).resolve().parents[1]
        output = Path(self.directory.name) / 'disabled task.xml'
        args = ['powershell','-NoProfile','-ExecutionPolicy','Bypass','-File',
                str(root / 'prepare_backup_task.ps1'), '-Python',sys.executable,
                '-Database',server.DB,'-BackupDirectory',self.directory.name,'-OutputXml',str(output)]
        result = subprocess.run(args, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))
        ns = {'t':'http://schemas.microsoft.com/windows/2004/02/mit/task'}
        task = ET.parse(output)
        self.assertEqual(task.findtext('t:Settings/t:Enabled', namespaces=ns), 'false')
        self.assertEqual(task.findtext('t:Triggers/t:TimeTrigger/t:Repetition/t:Interval', namespaces=ns), 'PT5M')
        self.assertEqual(task.findtext('t:Settings/t:MultipleInstancesPolicy', namespaces=ns), 'IgnoreNew')
        original = output.read_bytes()
        self.assertNotEqual(subprocess.run(args, capture_output=True, timeout=30).returncode, 0)
        self.assertEqual(output.read_bytes(), original)

    def fixture(self):
        kitchen, mont, bar = self.order(1, (K, 2), (M, 3), (B, 4), pause=True)
        self.action('pick', {'id': kitchen['id']})
        blocked, waiting = self.order(2, (K, 1), (M, 2))
        self.action('cancel', {'id': blocked['id'], 'version': 0, 'reason': 'sold_out'})
        self.action('order', {'table': 3, 'request_id': 'backup-notes-000001',
                    'items': [{'name': B, 'qty': 2, 'note': 'sin azúcar'}]})
        return mont, waiting

    def paths(self):
        return Path(self.directory.name) / 'snapshot', Path(self.directory.name) / 'restore'

    def test_roundtrip_preserves_all_business_data_and_invalidates_sessions(self):
        mont, waiting = self.fixture()
        before = inspect_database(server.DB)
        snapshot, target = self.paths()
        create_backup(server.DB, snapshot)
        self.assertEqual(verify_backup(snapshot)['summary'], before)
        original_hash = sha256(server.DB)
        report = restore_backup(snapshot, target)
        self.assertEqual(sha256(server.DB), original_hash)
        self.assertEqual(verify_backup(snapshot)['summary'], before)
        after = inspect_database(target / 'guiti.db')
        self.assertNotEqual(after['instance_id'], before['instance_id'])
        self.assertEqual(after['revision'], before['revision'] + 1)
        self.assertEqual(after['tables']['auth_sessions']['rows'], 0)
        self.assertGreater(report['sessions_revoked'], 0)
        for table in ('orders','batches','requests','action_receipts','users','table_sessions','table_epochs'):
            self.assertEqual(after['tables'][table], before['tables'][table])
        with closing(sqlite3.connect(target / 'guiti.db')) as c:
            self.assertEqual(c.execute('SELECT activated,manual_pause FROM batches WHERE id=?', (mont['batch'],)).fetchone(), (1,1))
            self.assertEqual(c.execute('SELECT activated,activation_blocked FROM batches WHERE id=?', (waiting['batch'],)).fetchone(), (0,1))
            self.assertEqual(c.execute('SELECT note FROM orders WHERE table_no=3').fetchone()[0], 'sin azúcar')
            self.assertEqual(c.execute("SELECT COUNT(*) FROM events WHERE kind='restore'").fetchone()[0], 1)

    def test_online_snapshot_during_real_http_write_and_wal(self):
        self.fixture()
        with server.LOCK, server.conn() as c:
            c.execute('PRAGMA journal_mode=WAL')
            c.executemany('INSERT INTO events(at,kind,info) VALUES(1,?,?)',
                          [('synthetic', 'x'*700)]*1500)
        snapshot, _ = self.paths()
        writes = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            def progress(status, remaining, total):
                if remaining and not writes:
                    writes.append(pool.submit(self.order, 4, (K, 3), (M, 4)))
                    writes[0].result(timeout=5)
            create_backup(server.DB, snapshot, progress=progress)
        self.assertEqual(len(writes), 1, 'Fixture must span several backup steps')
        verify_backup(snapshot)
        with closing(sqlite3.connect(snapshot / 'snapshot.db')) as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM orders WHERE table_no=4').fetchone()[0], 2)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM requests WHERE request_id=(SELECT request_id FROM command_headers WHERE table_no=4)").fetchone()[0], 1)

    def test_corrupt_hash_schema_and_foreign_key_failures_refuse_restore(self):
        self.fixture()
        snapshot, target = self.paths()
        create_backup(server.DB, snapshot)
        with (snapshot / 'snapshot.db').open('ab') as f:
            f.write(b'damage')
        with self.assertRaises(ValueError):restore_backup(snapshot, target)
        self.assertFalse(target.exists())
        bad = Path(self.directory.name) / 'bad.db'
        with closing(sqlite3.connect(bad)) as c:
            c.execute('PRAGMA user_version=999')
        with self.assertRaises(ValueError):create_backup(bad, target)
        self.assertFalse(target.exists())
        with server.conn() as c:
            c.execute('PRAGMA foreign_keys=OFF')
            c.execute("INSERT INTO auth_sessions VALUES('bad',99999,'device','csrf',9e9)")
        with self.assertRaises(ValueError):create_backup(server.DB, target)
        self.assertFalse(target.exists())

    def test_existing_paths_missing_source_and_partial_failure_never_overwrite(self):
        snapshot, target = self.paths()
        create_backup(server.DB, snapshot)
        snapshot_hash = sha256(snapshot / 'snapshot.db')
        with self.assertRaises(FileExistsError):create_backup(server.DB, snapshot)
        with self.assertRaises(FileExistsError):restore_backup(snapshot, Path(server.DB).parent)
        self.assertEqual(sha256(snapshot / 'snapshot.db'), snapshot_hash)
        missing = Path(self.directory.name) / 'missing.db'
        with self.assertRaises(FileNotFoundError):create_backup(missing, target)
        self.assertFalse(missing.exists())
        with patch('storage_backup.copy_database', side_effect=OSError('synthetic disk full')):
            with self.assertRaises(OSError):create_backup(server.DB, target)
        self.assertFalse(target.exists())
        self.assertEqual(verify_backup(snapshot)['database_sha256'], snapshot_hash)

    def test_deadline_aborts_busy_backup_without_publishing(self):
        self.fixture()
        snapshot, _ = self.paths()
        with closing(sqlite3.connect(server.DB)) as writer:
            writer.execute('BEGIN EXCLUSIVE')
            with self.assertRaises(TimeoutError):create_backup(server.DB, snapshot, timeout=0.05)
        self.assertFalse(snapshot.exists())

    def test_cli_backup_verify_restore_and_failure_exit_codes(self):
        self.fixture()
        _, target = self.paths()
        root = Path(__file__).resolve().parents[1]
        def cli(*args):
            return subprocess.run([sys.executable, str(root / 'storage_backup.py'), *map(str,args)],
                                  cwd=root, capture_output=True, text=True, timeout=15)
        result = cli('backup', '--database', server.DB, '--directory', self.directory.name)
        self.assertEqual(result.returncode, 0, result.stderr)
        snapshot = json.loads(result.stdout)['backup']
        self.assertEqual(cli('verify', '--backup', snapshot).returncode, 0)
        result = cli('restore', '--backup', snapshot, '--destination', target)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotEqual(cli('restore', '--backup', snapshot, '--destination', target).returncode, 0)
