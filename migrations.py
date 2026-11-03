"""Migraciones transaccionales SQLite. No se ejecutan al importar este módulo."""
import json
import sqlite3
import time
import uuid
from contextlib import closing
from pathlib import Path

SCHEMA_VERSION = 9


def migrate(database):
    database = Path(database)
    with closing(sqlite3.connect(database, timeout=15)) as c:
        c.row_factory = sqlite3.Row
        version = c.execute('PRAGMA user_version').fetchone()[0]
        if version > SCHEMA_VERSION:
            raise RuntimeError('La base tiene una versión de esquema posterior a esta aplicación')
        if version == SCHEMA_VERSION:
            return
        existing = bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='orders'").fetchone())
        if existing:
            backup = database.with_name(database.name + f'.migration-v{version}-{uuid.uuid4().hex}.bak')
            with closing(sqlite3.connect(backup)) as target:
                c.backup(target)
        try:
            # Reconstruir users (migración 8) exige claves foráneas apagadas, como indica SQLite;
            # foreign_key_check sigue verificándolas antes de confirmar.
            c.execute('PRAGMA foreign_keys=%s' % ('OFF' if version < 8 <= SCHEMA_VERSION else 'ON'))
            c.execute('BEGIN IMMEDIATE')
            if version < 1:
                migration_1(c)
                c.execute('CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY, applied REAL NOT NULL)')
                c.execute('INSERT INTO schema_migrations VALUES(1,?)', (time.time(),))
                c.execute('PRAGMA user_version=1')
            if version < 2 <= SCHEMA_VERSION:
                migration_2(c)
                c.execute('INSERT INTO schema_migrations VALUES(2,?)', (time.time(),))
                c.execute('PRAGMA user_version=2')
            if version < 3 <= SCHEMA_VERSION:
                migration_3(c)
                c.execute('INSERT INTO schema_migrations VALUES(3,?)', (time.time(),))
                c.execute('PRAGMA user_version=3')
            if version < 4 <= SCHEMA_VERSION:
                migration_4(c)
                c.execute('INSERT INTO schema_migrations VALUES(4,?)', (time.time(),))
                c.execute('PRAGMA user_version=4')
            if version < 5 <= SCHEMA_VERSION:
                migration_5(c)
                c.execute('INSERT INTO schema_migrations VALUES(5,?)', (time.time(),))
                c.execute('PRAGMA user_version=5')
            if version < 6 <= SCHEMA_VERSION:
                migration_6(c)
                c.execute('INSERT INTO schema_migrations VALUES(6,?)', (time.time(),))
                c.execute('PRAGMA user_version=6')
            if version < 7 <= SCHEMA_VERSION:
                migration_7(c)
                c.execute('INSERT INTO schema_migrations VALUES(7,?)', (time.time(),))
                c.execute('PRAGMA user_version=7')
            if version < 8 <= SCHEMA_VERSION:
                migration_8(c)
                c.execute('INSERT INTO schema_migrations VALUES(8,?)', (time.time(),))
                c.execute('PRAGMA user_version=8')
            if version < 9 <= SCHEMA_VERSION:
                migration_9(c)
                c.execute('INSERT INTO schema_migrations VALUES(9,?)', (time.time(),))
                c.execute('PRAGMA user_version=9')
            if c.execute('PRAGMA foreign_key_check').fetchall():
                raise RuntimeError('La migración detectó referencias inconsistentes')
            if existing:
                c.execute("UPDATE app_meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")
            c.commit()
        except BaseException:
            c.rollback()
            raise


def migration_1(c):
    c.execute('CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY AUTOINCREMENT,table_no INTEGER NOT NULL,product TEXT NOT NULL,station TEXT NOT NULL,qty INTEGER NOT NULL,created REAL NOT NULL,picked REAL,batch INTEGER NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS batches(id INTEGER PRIMARY KEY AUTOINCREMENT,table_no INTEGER NOT NULL,created REAL NOT NULL,manual_pause INTEGER NOT NULL DEFAULT 0,activated INTEGER NOT NULL DEFAULT 0,picked REAL)')
    c.execute('CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,at REAL NOT NULL,kind TEXT NOT NULL,info TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS requests(request_id TEXT PRIMARY KEY,payload TEXT NOT NULL,result TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS app_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL)')
    c.execute("INSERT OR IGNORE INTO app_meta VALUES('revision','0')")
    c.execute("INSERT OR IGNORE INTO app_meta VALUES('instance_id',?)", (uuid.uuid4().hex,))
    c.execute('CREATE TABLE command_headers(id INTEGER PRIMARY KEY AUTOINCREMENT,table_no INTEGER NOT NULL,created REAL NOT NULL,request_id TEXT UNIQUE,legacy_inferred INTEGER NOT NULL DEFAULT 0)')
    c.execute('ALTER TABLE orders ADD COLUMN command_id INTEGER REFERENCES command_headers(id)')
    c.execute('ALTER TABLE batches ADD COLUMN command_id INTEGER REFERENCES command_headers(id)')
    orders = {o['id']: dict(o) for o in c.execute('SELECT * FROM orders ORDER BY id')}
    batches = {b['id']: dict(b) for b in c.execute('SELECT * FROM batches ORDER BY id')}
    groups, assigned, assigned_batches = [], set(), set()
    for request in c.execute('SELECT * FROM requests ORDER BY rowid').fetchall():
        result = json.loads(request['result'])
        ids = result.get('order_ids')
        if not isinstance(ids, list) or not ids or any(type(i) is not int or i not in orders or i in assigned for i in ids) or len(set(ids)) != len(ids):
            raise RuntimeError('No se puede reconstruir una comanda: registro de envío inconsistente')
        assigned.update(ids)
        groups.append((ids, request['request_id'], 0))
    for batch in batches:
        ids = [i for i, o in orders.items() if o['batch'] == batch]
        if not ids:
            raise RuntimeError('Lote antiguo sin líneas; revisar la copia antes de migrar')
        if any(i in assigned for i in ids):
            if not all(i in assigned for i in ids):
                raise RuntimeError('Lote dividido entre registros de envío')
            continue
        assigned.update(ids)
        groups.append((ids, None, 0))
    # Antes de T05 las líneas sin lote no conservaban identidad de envío fiable.
    # No fusionar comandas por proximidad temporal: registrar esa incertidumbre.
    groups.extend(([i], None, 1) for i in orders if i not in assigned)
    groups.sort(key=lambda g: (min(orders[i]['created'] for i in g[0]), min(g[0])))
    for ids, request_id, inferred in groups:
        rows = [orders[i] for i in ids]
        tables = {o['table_no'] for o in rows}
        batch_ids = {o['batch'] for o in rows if o['batch']}
        if len(tables) != 1 or len(batch_ids) > 1:
            raise RuntimeError('Comanda antigua con mesas o lotes incompatibles')
        table = rows[0]['table_no']
        command = c.execute('INSERT INTO command_headers(table_no,created,request_id,legacy_inferred) VALUES(?,?,?,?)',
                            (table, min(o['created'] for o in rows), request_id, inferred)).lastrowid
        c.executemany('UPDATE orders SET command_id=? WHERE id=?', [(command, i) for i in ids])
        for batch in batch_ids:
            if batch not in batches or batches[batch]['table_no'] != table or batch in assigned_batches:
                raise RuntimeError('Referencia de lote antiguo inconsistente')
            assigned_batches.add(batch)
            c.execute('UPDATE batches SET command_id=? WHERE id=?', (command, batch))
    if c.execute('SELECT 1 FROM orders WHERE command_id IS NULL').fetchone() or c.execute('SELECT 1 FROM batches WHERE command_id IS NULL').fetchone():
        raise RuntimeError('La migración dejó líneas o lotes sin comanda')


def migration_2(c):
    c.execute('CREATE TABLE table_sessions(id INTEGER PRIMARY KEY AUTOINCREMENT,table_no INTEGER NOT NULL CHECK(table_no BETWEEN 1 AND 35),opened REAL NOT NULL,closed REAL)')
    c.execute('CREATE UNIQUE INDEX one_open_session_per_table ON table_sessions(table_no) WHERE closed IS NULL')
    c.execute('ALTER TABLE command_headers ADD COLUMN session_id INTEGER REFERENCES table_sessions(id)')
    c.execute('ALTER TABLE batches ADD COLUMN session_id INTEGER REFERENCES table_sessions(id)')
    for table, opened in c.execute('SELECT table_no,MIN(created) FROM command_headers GROUP BY table_no').fetchall():
        session = c.execute('INSERT INTO table_sessions(table_no,opened) VALUES(?,?)', (table, opened)).lastrowid
        c.execute('UPDATE command_headers SET session_id=? WHERE table_no=?', (session, table))
    c.execute('UPDATE batches SET session_id=(SELECT session_id FROM command_headers WHERE command_headers.id=batches.command_id)')


def migration_3(c):
    # Tombstones acotados a 35 mesas: detectar abrir/cerrar entre dos lecturas.
    c.execute('CREATE TABLE table_epochs(table_no INTEGER PRIMARY KEY,generation INTEGER NOT NULL)')
    c.executemany('INSERT INTO table_epochs VALUES(?,(SELECT COUNT(*) FROM table_sessions WHERE table_no=?))',[(i,i) for i in range(1,36)])
    c.execute('CREATE INDEX idx_orders_live_id ON orders(id) WHERE picked IS NULL')
    c.execute('CREATE INDEX idx_orders_live_command ON orders(command_id,id) WHERE picked IS NULL')
    c.execute('CREATE INDEX idx_commands_session ON command_headers(session_id,id)')
    c.execute('CREATE INDEX idx_batches_live_id ON batches(id) WHERE picked IS NULL')
    c.execute('CREATE INDEX idx_batches_live_session ON batches(session_id,id) WHERE picked IS NULL')
    c.execute('CREATE INDEX idx_sessions_open_id ON table_sessions(id) WHERE closed IS NULL')


def migration_4(c):
    c.execute("CREATE TABLE users(id INTEGER PRIMARY KEY,username TEXT NOT NULL UNIQUE,password_hash TEXT NOT NULL,role TEXT NOT NULL CHECK(role IN ('admin','waiter','cocina','montaditos')),can_cancel INTEGER NOT NULL DEFAULT 0 CHECK(can_cancel IN (0,1)),enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)))")
    c.execute('CREATE TABLE auth_sessions(token_hash TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id),device TEXT NOT NULL,csrf TEXT NOT NULL,expires REAL NOT NULL)')
    c.execute('CREATE TABLE login_limits(key TEXT PRIMARY KEY,failures INTEGER NOT NULL,until REAL NOT NULL)')


def migration_5(c):
    for column in ('actor TEXT', 'device TEXT', 'request_id TEXT', 'entity TEXT'):
        c.execute('ALTER TABLE events ADD COLUMN ' + column)
    c.execute('ALTER TABLE requests ADD COLUMN actor_id INTEGER REFERENCES users(id)')
    c.execute('CREATE TABLE action_receipts(actor_id INTEGER NOT NULL REFERENCES users(id),request_id TEXT NOT NULL,path TEXT NOT NULL,payload TEXT NOT NULL,result TEXT NOT NULL,PRIMARY KEY(actor_id,request_id))')
    c.execute('CREATE INDEX idx_events_request ON events(request_id,id)')


def migration_6(c):
    c.execute('ALTER TABLE orders ADD COLUMN version INTEGER NOT NULL DEFAULT 0')
    c.execute('ALTER TABLE orders ADD COLUMN picked_by INTEGER REFERENCES users(id)')
    c.execute('ALTER TABLE orders ADD COLUMN picked_device TEXT')


def migration_7(c):
    c.execute('ALTER TABLE orders ADD COLUMN cancelled REAL')
    c.execute('ALTER TABLE orders ADD COLUMN cancelled_by INTEGER REFERENCES users(id)')
    c.execute('ALTER TABLE orders ADD COLUMN cancel_reason TEXT')
    c.execute('ALTER TABLE orders ADD COLUMN cancel_explanation TEXT')
    c.execute('ALTER TABLE batches ADD COLUMN activation_blocked INTEGER NOT NULL DEFAULT 0 CHECK(activation_blocked IN (0,1))')
    c.execute('ALTER TABLE batches ADD COLUMN finished_at REAL')
    c.execute('CREATE INDEX idx_orders_pending_command ON orders(command_id,id) WHERE picked IS NULL AND cancelled IS NULL')
    c.execute('CREATE INDEX idx_orders_pending_id ON orders(id) WHERE picked IS NULL AND cancelled IS NULL')
    c.execute('CREATE INDEX idx_batches_pending_id ON batches(id) WHERE picked IS NULL AND finished_at IS NULL')
    for operation in ('INSERT', 'UPDATE'):
        c.execute(f"CREATE TRIGGER orders_exclusive_state_{operation.lower()} BEFORE {operation} ON orders WHEN NEW.picked IS NOT NULL AND NEW.cancelled IS NOT NULL BEGIN SELECT RAISE(ABORT,'Una linea no puede estar recogida y anulada'); END")


def migration_8(c):
    """Añade el rol 'barra'. SQLite no cambia un CHECK: se reconstruye users conservando ids."""
    c.execute("CREATE TABLE users_new(id INTEGER PRIMARY KEY,username TEXT NOT NULL UNIQUE,password_hash TEXT NOT NULL,role TEXT NOT NULL CHECK(role IN ('admin','waiter','cocina','montaditos','barra')),can_cancel INTEGER NOT NULL DEFAULT 0 CHECK(can_cancel IN (0,1)),enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)))")
    c.execute('INSERT INTO users_new SELECT id,username,password_hash,role,can_cancel,enabled FROM users')
    c.execute('DROP TABLE users')
    c.execute('ALTER TABLE users_new RENAME TO users')


def migration_9(c):
    c.execute('ALTER TABLE orders ADD COLUMN note TEXT')
