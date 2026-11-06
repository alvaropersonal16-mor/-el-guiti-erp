"""Offline CLI for verified online snapshots and restore to a NEW directory only.

No server import, default database, network listener, migration or scheduled task.
The completion marker is manifest.json (backup) or restore.json (restore).
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3
import time
import uuid

from migrations import SCHEMA_VERSION


TABLES = {'orders', 'batches', 'events', 'requests', 'app_meta',
          'command_headers', 'table_sessions', 'table_epochs', 'users',
          'auth_sessions', 'login_limits', 'action_receipts', 'schema_migrations'}


def read_connection(path):
    path = Path(path).resolve(strict=True)
    if not path.is_file():
        raise ValueError('Database must be an existing file')
    return sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=2)


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def inspect_database(path):
    """Validate one read snapshot; fingerprint EVERY table, including receipts."""
    with closing(read_connection(path)) as c:
        c.execute('BEGIN')
        if c.execute('PRAGMA user_version').fetchone()[0] != SCHEMA_VERSION:
            raise ValueError('Unsupported schema; no automatic migration during recovery')
        if c.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
            raise ValueError('SQLite integrity_check failed')
        if c.execute('PRAGMA foreign_key_check').fetchall():
            raise ValueError('SQLite foreign_key_check failed')
        schema = c.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name").fetchall()
        names = {r[1] for r in schema if r[0] == 'table'}
        if not TABLES <= names:
            raise ValueError('Missing application tables')
        meta = dict(c.execute('SELECT key,value FROM app_meta'))
        if not meta.get('instance_id') or int(meta.get('revision', '-1')) < 0:
            raise ValueError('Invalid application metadata')
        if c.execute('SELECT 1 FROM orders WHERE picked IS NOT NULL AND cancelled IS NOT NULL LIMIT 1').fetchone():
            raise ValueError('Conflicting line states')
        tables = {}
        for name in sorted(names):
            quoted = '"' + name.replace('"', '""') + '"'
            h, count = hashlib.sha256(), 0
            for row in c.execute('SELECT * FROM ' + quoted + ' ORDER BY rowid'):
                h.update(json.dumps(row, ensure_ascii=False, separators=(',', ':')).encode('utf-8') + b'\n')
                count += 1
            tables[name] = {'rows': count, 'sha256': h.hexdigest()}
        return {'schema_version': SCHEMA_VERSION, 'instance_id': meta['instance_id'],
                'revision': int(meta['revision']), 'tables': tables,
                'schema_sha256': hashlib.sha256(json.dumps(schema).encode()).hexdigest()}


def copy_database(source, target, timeout=30, progress=None):
    if not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError('Timeout must be positive and finite')
    deadline = time.monotonic() + timeout

    def step(status, remaining, total):
        if time.monotonic() > deadline:
            raise TimeoutError('Backup deadline exceeded')
        if progress:
            progress(status, remaining, total)

    with closing(read_connection(source)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst, pages=64, progress=step, sleep=0.05)


def write_json(path, value):
    # The marker is published only after the database has been closed and checked.
    tmp = path.with_suffix('.tmp')
    with tmp.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)


def reserve_destination(destination):
    destination = Path(destination).resolve()
    # No mkdir(parents=True): a missing external disk must not silently fall back
    # to a newly created directory on the system disk. Parent must already exist.
    destination.mkdir(exist_ok=False)
    return destination


def clean_incomplete(destination):
    # Only our freshly reserved folder and known files. Never recurse or touch
    # anything that predates this invocation; leave unexpected files untouched.
    for name in ('snapshot.db', 'snapshot.db-journal', 'manifest.tmp',
                 'guiti.db', 'guiti.db-journal', 'restore.tmp'):
        (destination / name).unlink(missing_ok=True)
    try:
        destination.rmdir()
    except OSError:
        pass


def create_backup(source, destination, *, timeout=30, progress=None):
    source = Path(source).resolve(strict=True)
    destination = reserve_destination(destination)
    try:
        snapshot = destination / 'snapshot.db'
        copy_database(source, snapshot, timeout, progress)
        summary = inspect_database(snapshot)
        manifest = {'format': 1, 'created_utc': datetime.now(timezone.utc).isoformat(),
                    'database_sha256': sha256(snapshot), 'summary': summary}
        write_json(destination / 'manifest.json', manifest)
        return manifest
    except BaseException:
        clean_incomplete(destination)
        raise


def verify_backup(directory):
    directory = Path(directory).resolve(strict=True)
    manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    snapshot = directory / 'snapshot.db'
    if manifest.get('format') != 1 or sha256(snapshot) != manifest.get('database_sha256'):
        raise ValueError('Backup format or SHA-256 mismatch')
    if inspect_database(snapshot) != manifest.get('summary'):
        raise ValueError('Backup metadata or content mismatch')
    return manifest


def restore_backup(directory, destination):
    """Preserve business data; invalidate sessions and force browser reconciliation."""
    original = verify_backup(directory)
    destination = reserve_destination(destination)
    try:
        db = destination / 'guiti.db'
        copy_database(Path(directory) / 'snapshot.db', db)
        # Reverify the private copy as well, avoiding source changes between
        # validation and copying (no writes to the backup or original database).
        if inspect_database(db) != original['summary']:
            raise ValueError('Backup changed during restoration')
        new_instance = uuid.uuid4().hex
        with closing(sqlite3.connect(db)) as c, c:
            c.execute('PRAGMA foreign_keys=ON')
            c.execute('DELETE FROM auth_sessions')
            c.execute("UPDATE app_meta SET value=? WHERE key='instance_id'", (new_instance,))
            c.execute("UPDATE app_meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")
            c.execute("INSERT INTO events(at,kind,info,actor,device,entity) VALUES(?,?,?,?,?,?)",
                      (time.time(), 'restore', json.dumps({'backup_sha256': original['database_sha256'],
                       'previous_instance_id': original['summary']['instance_id']}),
                       'LOCAL-MAINTENANCE', 'offline-cli', '{}'))
        restored = inspect_database(db)
        for table, value in original['summary']['tables'].items():
            if table not in ('auth_sessions', 'app_meta', 'events', 'sqlite_sequence'):
                if restored['tables'][table] != value:
                    raise ValueError('Unexpected change restoring ' + table)
        report = {'format': 1, 'restored_utc': datetime.now(timezone.utc).isoformat(),
                  'backup_sha256': original['database_sha256'], 'summary': restored,
                  'sessions_revoked': original['summary']['tables']['auth_sessions']['rows']}
        write_json(destination / 'restore.json', report)
        return report
    except BaseException:
        clean_incomplete(destination)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    backup = commands.add_parser('backup')
    backup.add_argument('--database', required=True)
    backup.add_argument('--directory', required=True, help='Existing parent; unique child created for every snapshot')
    backup.add_argument('--timeout', type=float, default=30)
    verify = commands.add_parser('verify')
    verify.add_argument('--backup', required=True)
    restore = commands.add_parser('restore')
    restore.add_argument('--backup', required=True)
    restore.add_argument('--destination', required=True, help='NEW directory; existing paths always refused')
    args = parser.parse_args()
    try:
        if args.command == 'backup':
            parent = Path(args.directory).resolve(strict=True)
            dest = parent / ('guiti-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ-') + uuid.uuid4().hex)
            result = create_backup(args.database, dest, timeout=args.timeout)
            print(json.dumps({'ok': True, 'backup': str(dest), 'summary': result['summary']}))
        elif args.command == 'verify':
            print(json.dumps({'ok': True, 'summary': verify_backup(args.backup)['summary']}))
        else:
            result = restore_backup(args.backup, args.destination)
            print(json.dumps({'ok': True, 'destination': str(Path(args.destination).resolve()),
                              'summary': result['summary'], 'sessions_revoked': result['sessions_revoked']}))
    except (OSError, ValueError, sqlite3.Error, TimeoutError, KeyError) as error:
        parser.exit(1, 'Recovery error: ' + str(error) + '\n')


if __name__ == '__main__':
    main()
