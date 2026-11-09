"""Mesas dinámicas (simulación ERP): zonas, alta, retirada y plano opcional.

Las mesas no tienen un máximo: se añaden y se retiran en servicio desde PDA, TPV o ERP.
Retirar una mesa la desactiva (no se borra): su historial, visitas, cuentas y pagos se
conservan. Un número con actividad nunca se reasigna a otra mesa.
"""
import re
import sqlite3
import time
from contextlib import closing

from flask import g, jsonify

from erp import blueprint
from erp_menu import write, text

MAX_TABLE = 9999
TAKEAWAY_BASE = 9000   # 9000..9999: huecos internos de pedidos para llevar, nunca mesas
SHAPES = ('square', 'round', 'rect')
INITIAL = [('Salón pequeño', 'P', 7), ('Salón grande', 'G', 18), ('Terraza', 'T', 9)]   # 34 mesas iniciales


def widen_table_numbers(path):
    """Amplía CHECK(table_no BETWEEN 1 AND 35) de table_sessions a 1..9999.

    Procedimiento de SQLite para cambiar una restricción: tabla nueva, copia con los
    mismos id, sustitución y verificación de claves foráneas, todo en una transacción.
    Las filas existentes cumplen la restricción nueva, así que no se pierde ni cambia nada."""
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        db.execute('PRAGMA foreign_keys=OFF')
        db.execute('BEGIN IMMEDIATE')
        try:
            sql = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='table_sessions'").fetchone()[0]
            if 'BETWEEN 1 AND 35' not in sql:
                db.execute('ROLLBACK')
                return False
            columns = [row[1] for row in db.execute('PRAGMA table_info(table_sessions)')]
            if columns != ['id', 'table_no', 'opened', 'closed']:
                raise RuntimeError('Esquema de visitas inesperado: no se modifica')
            before = db.execute('SELECT COUNT(*),COALESCE(SUM(id),0),COALESCE(SUM(table_no),0) FROM table_sessions').fetchone()
            db.execute(f'CREATE TABLE table_sessions_new(id INTEGER PRIMARY KEY AUTOINCREMENT,table_no INTEGER NOT NULL CHECK(table_no BETWEEN 1 AND {MAX_TABLE}),opened REAL NOT NULL,closed REAL)')
            db.execute('INSERT INTO table_sessions_new(id,table_no,opened,closed) SELECT id,table_no,opened,closed FROM table_sessions')
            db.execute('DROP TABLE table_sessions')
            db.execute('ALTER TABLE table_sessions_new RENAME TO table_sessions')
            db.execute('CREATE UNIQUE INDEX one_open_session_per_table ON table_sessions(table_no) WHERE closed IS NULL')
            db.execute('CREATE INDEX idx_sessions_open_id ON table_sessions(id) WHERE closed IS NULL')
            db.execute("DELETE FROM sqlite_sequence WHERE name='table_sessions'")
            db.execute("UPDATE sqlite_sequence SET name='table_sessions' WHERE name='table_sessions_new'")
            db.execute("INSERT INTO sqlite_sequence(name,seq) SELECT 'table_sessions',COALESCE(MAX(id),0) FROM table_sessions WHERE NOT EXISTS(SELECT 1 FROM sqlite_sequence WHERE name='table_sessions')")
            after = db.execute('SELECT COUNT(*),COALESCE(SUM(id),0),COALESCE(SUM(table_no),0) FROM table_sessions').fetchone()
            if after != before or db.execute('PRAGMA foreign_key_check').fetchall():
                raise RuntimeError('La ampliación de mesas no conserva las visitas')
            db.execute('COMMIT')
            return True
        except BaseException:
            db.execute('ROLLBACK')
            raise


def active_numbers(db):
    """Números con actividad: cualquier visita, abierta o cerrada."""
    return {row[0] for row in db.execute('SELECT DISTINCT table_no FROM table_sessions')}


def migrate_v16(db):
    """Registro de mesas con la configuración inicial, sin tocar mesas con actividad."""
    old = {row['table_no']: row for row in db.execute('SELECT * FROM erp_floor').fetchall()}
    used = active_numbers(db)
    db.execute(f'''CREATE TABLE erp_tables (
        table_no INTEGER PRIMARY KEY CHECK(table_no BETWEEN 1 AND {MAX_TABLE}), zone TEXT NOT NULL, label TEXT NOT NULL,
        x INTEGER CHECK(x BETWEEN 0 AND 1000), y INTEGER CHECK(y BETWEEN 0 AND 1000),
        w INTEGER NOT NULL DEFAULT 120 CHECK(w BETWEEN 40 AND 400), h INTEGER NOT NULL DEFAULT 120 CHECK(h BETWEEN 40 AND 400),
        shape TEXT NOT NULL DEFAULT 'square' CHECK(shape IN ('square','round','rect')),
        active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)), sort_order INTEGER NOT NULL DEFAULT 0,
        created REAL NOT NULL, retired_at REAL)''')
    db.execute('CREATE UNIQUE INDEX erp_tables_active_label ON erp_tables(label) WHERE active=1')
    order, now = 0, time.time()
    # 1. Las mesas con actividad se conservan tal cual (número, zona, etiqueta y posición).
    for number in sorted(used):
        row = old.get(number)
        order += 1
        if row:
            db.execute('INSERT INTO erp_tables VALUES(?,?,?,?,?,?,?,?,1,?,?,NULL)',
                       (number, row['zone'], row['label'], row['x'], row['y'], row['w'], row['h'], row['shape'], order, now))
        else:
            db.execute("INSERT INTO erp_tables(table_no,zone,label,active,sort_order,created) VALUES(?,'Sin zona',?,1,?,?)", (number, str(number), order, now))
    labels = {row[0] for row in db.execute('SELECT label FROM erp_tables')}
    # 2. Configuración inicial en números libres, sin duplicar etiquetas ya en uso.
    free = (n for n in range(1, MAX_TABLE + 1) if n not in used)
    for zone, prefix, count in INITIAL:
        for i in range(1, count + 1):
            label = f'{prefix}{i}'
            order += 1
            if label in labels:
                continue
            db.execute("INSERT INTO erp_tables(table_no,zone,label,shape,sort_order,created) VALUES(?,?,?,?,?,?)",
                       (next(free), zone, label, 'rect' if prefix == 'T' else 'square', order, now))
    db.execute('DROP TABLE erp_floor')
    db.execute('INSERT OR IGNORE INTO table_epochs(table_no,generation) SELECT table_no,0 FROM erp_tables')
    db.execute("UPDATE erp_meta SET value='16' WHERE key='version'")


def registered(db, number, *, active_only=True):
    query = 'SELECT * FROM erp_tables WHERE table_no=?' + (' AND active=1' if active_only else '')
    return db.execute(query, (number,)).fetchone()


def labels(db):
    return {row[0]: row[1] for row in db.execute('SELECT table_no,label FROM erp_tables')}


def zones(db):
    return [row[0] for row in db.execute('SELECT zone FROM erp_tables WHERE active=1 GROUP BY zone ORDER BY MIN(sort_order)')]


# ---------------------------------------------------------------- plano (vista opcional)
FLOOR_KEYS = {'table', 'zone', 'label', 'x', 'y', 'w', 'h', 'shape'}


@blueprint.get('/floor')
def floor():
    from server import conn
    with conn() as db:
        tables = [dict(r) for r in db.execute('SELECT table_no AS "table",zone,label,x,y,w,h,shape FROM erp_tables WHERE active=1 ORDER BY sort_order,table_no')]
        retired = [dict(r) for r in db.execute('SELECT table_no AS "table",zone,label,retired_at FROM erp_tables WHERE active=0 ORDER BY retired_at DESC')]
        return jsonify(zones=zones(db), tables=tables, retired=retired)


@blueprint.post('/floor')
def save_floor():
    from server import RequestError, event, integer

    def coordinate(value, name, low, high):
        return None if value is None else integer(value, name, low, high)

    def build(db, data):
        if set(data) != {'tables'} or not isinstance(data['tables'], list) or not 1 <= len(data['tables']) <= 500:
            raise RequestError('Plano inválido')
        seen = set()
        for t in data['tables']:
            if not isinstance(t, dict) or set(t) != FLOOR_KEYS:
                raise RequestError('Mesa del plano inválida')
            number = integer(t['table'], 'Mesa', 1, MAX_TABLE)
            if number in seen:
                raise RequestError('Mesa repetida en el plano')
            seen.add(number)
            if t['shape'] not in SHAPES:
                raise RequestError('Forma de mesa inválida')
            values = (text(t['zone'], 'Zona', 30), text(t['label'], 'Etiqueta', 12), coordinate(t['x'], 'X', 0, 1000),
                      coordinate(t['y'], 'Y', 0, 1000), integer(t['w'], 'Ancho', 40, 400), integer(t['h'], 'Alto', 40, 400), t['shape'])
            if not registered(db, number):
                raise RequestError(f'La mesa {number} no existe o está retirada', 404)
            try:
                db.execute('UPDATE erp_tables SET zone=?,label=?,x=?,y=?,w=?,h=?,shape=? WHERE table_no=?', (*values, number))
            except sqlite3.IntegrityError as exc:
                raise RequestError('Hay dos mesas activas con la misma etiqueta', 409) from exc
        event(db, 'erp_floor_saved', {'tables': sorted(seen)})
        return {'ok': True, 'tables': len(seen)}
    return jsonify(write(build))


# ---------------------------------------------------------------- alta, retirada y recuperación
def suggest_label(db, zone):
    """Siguiente etiqueta de la zona: mismo prefijo y el número más alto + 1 (P8, G19, T10…)."""
    rows = [r[0] for r in db.execute('SELECT label FROM erp_tables WHERE zone=? ORDER BY sort_order', (zone,))]
    prefix = None
    for label in rows:
        match = re.fullmatch(r'(\D*?)(\d+)', label)
        if match:
            prefix = match.group(1)
    if prefix is None:
        prefix = ''.join(word[0] for word in zone.split())[:2].upper() or 'M'
    taken = {r[0] for r in db.execute('SELECT label FROM erp_tables WHERE active=1')}
    numbers = [int(m.group(2)) for label in rows if (m := re.fullmatch(r'(\D*?)(\d+)', label)) and m.group(1) == prefix]
    n = max(numbers, default=0) + 1
    while f'{prefix}{n}' in taken:
        n += 1
    return f'{prefix}{n}'


@blueprint.get('/tables/suggest')
def suggest():
    from server import conn, RequestError
    from flask import request
    zone = request.args.get('zone', '')
    if not zone.strip() or len(zone) > 30:
        raise RequestError('Zona inválida')
    with conn() as db:
        return jsonify(label=suggest_label(db, ' '.join(zone.split())))


@blueprint.get('/tables/available')
def available_numbers():
    """Números de mesa libres (sin registro ni historial), para elegir al crear una mesa."""
    from server import conn
    with conn() as db:
        taken = {r[0] for r in db.execute('SELECT table_no FROM erp_tables')} | active_numbers(db)
        free = [n for n in range(1, TAKEAWAY_BASE) if n not in taken][:60]
    return jsonify(available=free)


@blueprint.post('/tables')
def add_table():
    """Alta de mesa desde PDA, TPV o ERP: número libre sin actividad previa."""
    from server import RequestError, event

    def build(db, data):
        if set(data) - {'zone', 'label', 'shape', 'table'} or 'zone' not in data:
            raise RequestError('Datos de mesa inválidos')
        zone = text(data['zone'], 'Zona', 30)
        label = text(data['label'], 'Etiqueta', 12) if data.get('label') else suggest_label(db, zone)
        shape = data.get('shape', 'square')
        if shape not in SHAPES:
            raise RequestError('Forma de mesa inválida')
        if db.execute('SELECT 1 FROM erp_tables WHERE label=? AND active=1', (label,)).fetchone():
            raise RequestError(f'Ya existe una mesa activa {label}', 409)
        taken = {r[0] for r in db.execute('SELECT table_no FROM erp_tables')} | active_numbers(db)
        if data.get('table') is not None:
            from server import integer
            number = integer(data['table'], 'Número de mesa', 1, TAKEAWAY_BASE - 1)
            if number in taken:
                raise RequestError(f'El número {number} no está disponible (en uso o con historial)', 409)
        else:
            number = next((n for n in range(1, TAKEAWAY_BASE) if n not in taken), None)
        if number is None:
            raise RequestError('No quedan números de mesa', 409)
        order = db.execute('SELECT COALESCE(MAX(sort_order),0)+1 FROM erp_tables').fetchone()[0]
        db.execute('INSERT INTO erp_tables(table_no,zone,label,shape,sort_order,created) VALUES(?,?,?,?,?,?)', (number, zone, label, shape, order, time.time()))
        db.execute('INSERT OR IGNORE INTO table_epochs(table_no,generation) VALUES(?,0)', (number,))
        event(db, 'erp_table_added', {'table': number, 'zone': zone, 'label': label})
        return {'ok': True, 'table': number, 'zone': zone, 'label': label}
    return jsonify(write(build, manager=False))


@blueprint.post('/tables/<int:number>/retire')
def retire_table(number):
    """Retira una mesa libre. No borra nada: la mesa queda inactiva con su historial."""
    from server import RequestError, event
    from erp import totals, balance

    def build(db, data):
        if data:
            raise RequestError('Datos inválidos')
        row = registered(db, number)
        if not row:
            raise RequestError('La mesa no existe o ya está retirada', 409)
        if db.execute('SELECT 1 FROM table_sessions WHERE table_no=? AND closed IS NULL', (number,)).fetchone():
            raise RequestError(f'La mesa {row["label"]} está ocupada: ciérrala antes de retirarla', 409)
        for account in db.execute('''SELECT a.id FROM erp_accounts a JOIN table_sessions s ON s.id=a.session_id
                                     JOIN erp_incidents i ON i.account_id=a.id WHERE s.table_no=? AND i.resolution IS NULL''', (number,)).fetchall():
            charged, paid = totals(db, account['id'])
            if balance(db, account['id'], charged, paid) > 0:
                raise RequestError(f'La mesa {row["label"]} tiene una deuda pendiente: resuélvela en el ERP antes de retirarla', 409)
        db.execute('UPDATE erp_tables SET active=0,retired_at=? WHERE table_no=?', (time.time(), number))
        event(db, 'erp_table_retired', {'table': number, 'zone': row['zone'], 'label': row['label']})
        return {'ok': True, 'table': number}
    return jsonify(write(build, manager=False))


@blueprint.post('/tables/<int:number>/restore')
def restore_table(number):
    from server import RequestError, event

    def build(db, data):
        if data:
            raise RequestError('Datos inválidos')
        row = registered(db, number, active_only=False)
        if not row or row['active']:
            raise RequestError('La mesa no está retirada', 409)
        if db.execute('SELECT 1 FROM erp_tables WHERE label=? AND active=1', (row['label'],)).fetchone():
            raise RequestError(f'Ya hay otra mesa activa {row["label"]}: cambia su etiqueta antes', 409)
        db.execute('UPDATE erp_tables SET active=1,retired_at=NULL WHERE table_no=?', (number,))
        event(db, 'erp_table_restored', {'table': number, 'label': row['label']})
        return {'ok': True, 'table': number}
    return jsonify(write(build))
