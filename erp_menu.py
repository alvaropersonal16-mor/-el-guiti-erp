"""Carta editable e impresión de tickets (solo simulación ERP).

Carta: la PDA, el TPV y los KDS leen la carta activa de `erp_products`. Editar un
producto nunca cambia comandas ni cargos ya registrados: las líneas guardan nombre y
estación, y los cargos su precio. Retirar un producto = desactivarlo (no se borra).

Impresión: los trabajos se crean dentro de la transacción (idempotentes) y se envían
después del commit, sin bloquear la base durante la conexión a la impresora.
"""
import json
import re
import time
from pathlib import Path

from flask import current_app, g, jsonify, request

import printing
from erp import blueprint, require_manager, totals, balance

STATIONS = ('cocina', 'montaditos', 'barra')
DESTINATIONS = ('bebidas', 'tapas')     # destinos de la estación barra (dos tablets)
DRINK_CATEGORIES = ('Bebidas', 'Cafés y copas')
CHIT_STATIONS = ('cocina', 'barra')   # montaditos conserva su pantalla y su regla de marcha
CONTROL = re.compile(r'[\x00-\x1f\x7f]')


def migrate_v13(db):
    from erp_catalog import SIMULATED_CATALOG
    db.execute('ALTER TABLE erp_products ADD COLUMN sort_order INTEGER NOT NULL DEFAULT 0')
    order = {product_id: index for index, (product_id, *_rest) in enumerate(SIMULATED_CATALOG)}
    for product_id, index in order.items():
        db.execute('UPDATE erp_products SET sort_order=? WHERE id=?', (index, product_id))
    db.execute('ALTER TABLE erp_supplements ADD COLUMN active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1))')
    db.execute('''CREATE TABLE erp_printers (
        id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE,
        kind TEXT NOT NULL CHECK(kind IN ('network','virtual')), host TEXT, port INTEGER NOT NULL DEFAULT 9100,
        width INTEGER NOT NULL DEFAULT 42, bills INTEGER NOT NULL DEFAULT 0 CHECK(bills IN (0,1)),
        stations TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)))''')
    db.execute('''CREATE TABLE erp_print_jobs (
        id INTEGER PRIMARY KEY, printer_id INTEGER NOT NULL REFERENCES erp_printers(id),
        kind TEXT NOT NULL CHECK(kind IN ('bill','chit')), title TEXT NOT NULL, content TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','sending','printed','error')),
        attempts INTEGER NOT NULL DEFAULT 0, error TEXT, created REAL NOT NULL, printed_at REAL,
        actor_id INTEGER REFERENCES users(id))''')
    db.execute('CREATE INDEX erp_print_jobs_status ON erp_print_jobs(status)')
    db.execute("INSERT INTO erp_printers(name,kind,width,bills,stations) VALUES('Barra (virtual)','virtual',42,1,'')")
    db.execute("UPDATE erp_meta SET value='13' WHERE key='version'")


def migrate_v14(db):
    """Barra se divide en dos destinos: bebidas y tapas. La estación sigue siendo 'barra'
    (rol, permisos, tickets e historial no cambian); el destino elige la tablet."""
    db.execute("ALTER TABLE erp_products ADD COLUMN destination TEXT CHECK(destination IN ('bebidas','tapas'))")
    db.execute("UPDATE erp_products SET destination=CASE WHEN category IN (%s) THEN 'bebidas' ELSE 'tapas' END WHERE station='barra'"
               % ','.join('?' for _ in DRINK_CATEGORIES), DRINK_CATEGORIES)
    db.execute("ALTER TABLE orders ADD COLUMN destination TEXT CHECK(destination IN ('bebidas','tapas'))")
    db.execute("""UPDATE orders SET destination=COALESCE((SELECT p.destination FROM erp_products p WHERE p.name=orders.product AND p.station='barra'),'bebidas')
                  WHERE station='barra'""")
    db.execute('CREATE INDEX orders_bar_destination ON orders(station,destination,picked)')
    db.execute("UPDATE erp_meta SET value='14' WHERE key='version'")


def assign_destinations(db, command_id):
    """Dentro de la transacción de la comanda: cada línea de barra va a su tablet."""
    db.execute("""UPDATE orders SET destination=COALESCE((SELECT p.destination FROM erp_products p WHERE p.name=orders.product),'bebidas')
                  WHERE command_id=? AND station='barra'""", (command_id,))


# ---------------------------------------------------------------- carta activa
def active_catalog(db=None):
    """(id, nombre, estación, categoría) de los productos activos, en orden de carta."""
    from server import conn
    query = 'SELECT id,name,station,category FROM erp_products WHERE active=1 ORDER BY sort_order,id'
    if db is not None:
        return [tuple(row) for row in db.execute(query).fetchall()]
    with conn() as own:
        return [tuple(row) for row in own.execute(query).fetchall()]


# ---------------------------------------------------------------- escritura común
def write(build, *, manager=True):
    """Escritura idempotente y auditada: mismo patrón que cobros y devoluciones."""
    from server import conn, LOCK, RequestError
    if manager:
        with conn() as db:
            require_manager(db)
    request_id = request.headers.get('X-Request-ID', '')
    if not re.fullmatch(r'[A-Za-z0-9_-]{16,100}', request_id):
        raise RequestError('Falta identificador de acción válido')
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise RequestError('Se requiere un objeto JSON')
    payload = json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    g.request_id = request_id
    with LOCK, conn() as db:
        db.execute('BEGIN IMMEDIATE')
        if manager:
            require_manager(db)
        elif not db.execute('''SELECT 1 FROM auth_sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires>?
                               AND u.enabled=1 AND u.role IN ('admin','waiter')''', (g.actor['token_hash'], time.time())).fetchone():
            raise RequestError('La sesión ha caducado o se ha revocado', 401)
        receipt = db.execute('SELECT * FROM action_receipts WHERE actor_id=? AND request_id=?', (g.actor['id'], request_id)).fetchone()
        if receipt:
            if receipt['path'] != request.path or receipt['payload'] != payload:
                raise RequestError('Identificador ya usado para otra acción', 409)
            return json.loads(receipt['result'])
        result = build(db, data)
        db.execute('INSERT INTO action_receipts VALUES(?,?,?,?,?)', (g.actor['id'], request_id, request.path, payload, json.dumps(result)))
        db.execute("UPDATE app_meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")
    return result


def text(value, label, maximum):
    from server import RequestError
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum or CONTROL.search(value):
        raise RequestError(f'{label}: texto de 1 a {maximum} caracteres')
    return ' '.join(value.split())


def product_fields(data, partial):
    from server import RequestError, integer, boolean
    allowed = {'name', 'category', 'station', 'destination', 'price_cents', 'tax_rate_bp', 'active', 'sort_order'}
    if set(data) - allowed or (not partial and not {'name', 'category', 'station', 'price_cents'} <= set(data)) or not data:
        raise RequestError('Campos de producto inválidos')
    fields = {}
    if 'name' in data: fields['name'] = text(data['name'], 'Nombre', 60)
    if 'category' in data: fields['category'] = text(data['category'], 'Categoría', 40)
    if 'station' in data:
        if data['station'] not in STATIONS: raise RequestError('Estación inválida')
        fields['station'] = data['station']
    if 'destination' in data:
        if data['destination'] not in (*DESTINATIONS, None): raise RequestError('Destino de barra inválido')
        fields['destination'] = data['destination']
    if 'price_cents' in data: fields['price_cents'] = integer(data['price_cents'], 'Precio', 0, 1000000)
    if 'tax_rate_bp' in data: fields['tax_rate_bp'] = integer(data['tax_rate_bp'], 'IVA', 0, 10000)
    if 'active' in data: fields['active'] = int(boolean(data['active'], 'Activo'))
    if 'sort_order' in data: fields['sort_order'] = integer(data['sort_order'], 'Orden', 0, 100000)
    return fields


def save_product(db, product_id, fields):
    from server import RequestError, event
    if 'name' in fields and db.execute('SELECT 1 FROM erp_products WHERE name=? AND id<>?', (fields['name'], product_id or '')).fetchone():
        raise RequestError('Ya existe un producto con ese nombre', 409)
    if 'category' in fields:
        from erp_pos import ensure_category
        ensure_category(db, fields['category'])
    if product_id is None:
        fields['destination'] = (fields.get('destination') or 'bebidas') if fields['station'] == 'barra' else None
        number = db.execute("SELECT COALESCE(MAX(CAST(SUBSTR(id,2) AS INTEGER)),0)+1 FROM erp_products WHERE id GLOB 'p[0-9]*' OR id GLOB 'c[0-9]*'").fetchone()[0]
        product_id = 'p%03d' % number
        fields.setdefault('sort_order', db.execute('SELECT COALESCE(MAX(sort_order),0)+1 FROM erp_products').fetchone()[0])
        fields.setdefault('tax_rate_bp', 1000)
        db.execute('INSERT INTO erp_products(id,name,station,destination,category,price_cents,tax_rate_bp,sort_order) VALUES(?,?,?,?,?,?,?,?)',
                   (product_id, fields['name'], fields['station'], fields['destination'], fields['category'], fields['price_cents'], fields['tax_rate_bp'], fields['sort_order']))
        if fields.get('active') == 0:
            db.execute('UPDATE erp_products SET active=0 WHERE id=?', (product_id,))
        event(db, 'erp_product_created', {'product_id': product_id, **fields})
        return product_id
    before = db.execute('SELECT * FROM erp_products WHERE id=?', (product_id,)).fetchone()
    if not before:
        raise RequestError('Producto no encontrado', 404)
    station = fields.get('station', before['station'])
    fields['destination'] = (fields.get('destination', before['destination']) or 'bebidas') if station == 'barra' else None
    changes = {k: v for k, v in fields.items() if before[k] != v}
    if changes:
        db.execute('UPDATE erp_products SET %s WHERE id=?' % ','.join(f'{k}=?' for k in changes), (*changes.values(), product_id))
        event(db, 'erp_product_changed', {'product_id': product_id, 'before': {k: before[k] for k in changes}, 'after': changes})
    return product_id


@blueprint.get('/menu')
def menu_admin():
    from server import conn
    with conn() as db:
        products = [dict(r) for r in db.execute('''SELECT id,name,station,destination,category,price_cents,tax_rate_bp,active,sort_order
                                                   FROM erp_products ORDER BY sort_order,id''')]
        extras = [dict(r) for r in db.execute('SELECT id,name,price_cents,active FROM erp_supplements ORDER BY name')]
        manager = g.actor['role'] == 'admin' or bool(db.execute("SELECT 1 FROM erp_permissions WHERE user_id=? AND permission='manager'", (g.actor['id'],)).fetchone())
        from erp_pos import categories
        cats = categories(db)
    return jsonify(products=products, supplements=extras, categories=cats, stations=list(STATIONS), destinations=list(DESTINATIONS), can_edit=manager)


@blueprint.post('/menu/products')
def create_product():
    def build(db, data):
        product_id = save_product(db, None, product_fields(data, partial=False))
        return {'ok': True, 'id': product_id}
    return jsonify(write(build))


@blueprint.post('/menu/products/<product_id>')
def update_product(product_id):
    def build(db, data):
        save_product(db, product_id, product_fields(data, partial=True))
        return {'ok': True, 'id': product_id}
    return jsonify(write(build))


@blueprint.post('/menu/supplements/<supplement_id>')
def save_supplement(supplement_id):
    from server import RequestError, event, integer, boolean
    if not re.fullmatch(r'[a-z_]{1,30}', supplement_id):
        raise RequestError('Identificador de suplemento: minúsculas y guion bajo')

    def build(db, data):
        if set(data) - {'name', 'price_cents', 'active'} or not data:
            raise RequestError('Campos de suplemento inválidos')
        fields = {}
        if 'name' in data: fields['name'] = text(data['name'], 'Nombre', 40)
        if 'price_cents' in data: fields['price_cents'] = integer(data['price_cents'], 'Precio', 0, 100000)
        if 'active' in data: fields['active'] = int(boolean(data['active'], 'Activo'))
        before = db.execute('SELECT * FROM erp_supplements WHERE id=?', (supplement_id,)).fetchone()
        if 'name' in fields and db.execute('SELECT 1 FROM erp_supplements WHERE name=? AND id<>?', (fields['name'], supplement_id)).fetchone():
            raise RequestError('Ya existe un suplemento con ese nombre', 409)
        if before is None:
            if not {'name', 'price_cents'} <= set(fields):
                raise RequestError('Nombre y precio obligatorios')
            db.execute('INSERT INTO erp_supplements(id,name,price_cents,active) VALUES(?,?,?,?)',
                       (supplement_id, fields['name'], fields['price_cents'], fields.get('active', 1)))
            event(db, 'erp_supplement_created', {'supplement_id': supplement_id, **fields})
        else:
            changes = {k: v for k, v in fields.items() if before[k] != v}
            if changes:
                db.execute('UPDATE erp_supplements SET %s WHERE id=?' % ','.join(f'{k}=?' for k in changes), (*changes.values(), supplement_id))
                event(db, 'erp_supplement_changed', {'supplement_id': supplement_id, 'before': {k: before[k] for k in changes}, 'after': changes})
        return {'ok': True, 'id': supplement_id}
    return jsonify(write(build))


# ---------------------------------------------------------------- impresoras
def print_folder():
    from server import DB
    return Path(DB).parent / 'impresiones'


def printer_fields(data):
    from server import RequestError, integer, boolean
    if set(data) - {'name', 'kind', 'host', 'port', 'width', 'bills', 'stations', 'active'} or not {'name', 'kind'} <= set(data):
        raise RequestError('Campos de impresora inválidos')
    fields = {'name': text(data['name'], 'Nombre', 40), 'kind': data['kind']}
    if fields['kind'] not in ('network', 'virtual'):
        raise RequestError('Tipo de impresora inválido')
    fields['host'] = None
    if fields['kind'] == 'network':
        try:
            fields['host'] = printing.check_host(data.get('host', ''))
        except ValueError as exc:
            raise RequestError(str(exc)) from exc
    fields['port'] = integer(data.get('port', 9100), 'Puerto', 1, 65535)
    fields['width'] = integer(data.get('width', 42), 'Ancho', 24, 64)
    fields['bills'] = int(boolean(data.get('bills', False), 'Pre-cuentas'))
    fields['active'] = int(boolean(data.get('active', True), 'Activa'))
    stations = data.get('stations', [])
    if not isinstance(stations, list) or any(s not in CHIT_STATIONS for s in stations) or len(set(stations)) != len(stations):
        raise RequestError('Las comandas impresas solo admiten cocina y barra (montaditos usa su pantalla)')
    fields['stations'] = ','.join(sorted(stations))
    return fields


@blueprint.get('/printers')
def printers():
    from server import conn
    with conn() as db:
        rows = [dict(r) for r in db.execute('SELECT * FROM erp_printers ORDER BY id')]
        jobs = [dict(r) for r in db.execute('''SELECT j.id,j.printer_id,p.name AS printer,j.kind,j.title,j.status,j.attempts,j.error,j.created,j.printed_at,
                                                CASE WHEN ?=1 THEN j.content END AS content
                                                FROM erp_print_jobs j JOIN erp_printers p ON p.id=j.printer_id ORDER BY j.id DESC LIMIT 30''',
                                             (int(g.actor['role'] == 'admin'),))]
    for row in rows:
        row['stations'] = [s for s in row['stations'].split(',') if s]
    for job in jobs:
        if job['content'] is not None:
            job['content'] = printing.plain(job['content'])
    return jsonify(printers=rows, jobs=jobs)


@blueprint.post('/printers')
@blueprint.post('/printers/<int:printer_id>')
def save_printer(printer_id=None):
    from server import RequestError, event
    if g.actor['role'] != 'admin':
        raise RequestError('Solo administración configura impresoras', 403)

    def build(db, data):
        fields = printer_fields(data)
        if db.execute('SELECT 1 FROM erp_printers WHERE name=? AND id<>?', (fields['name'], printer_id or 0)).fetchone():
            raise RequestError('Ya existe una impresora con ese nombre', 409)
        if printer_id is None:
            new_id = db.execute('INSERT INTO erp_printers(%s) VALUES(%s)' % (','.join(fields), ','.join('?' for _ in fields)), tuple(fields.values())).lastrowid
        else:
            if not db.execute('SELECT 1 FROM erp_printers WHERE id=?', (printer_id,)).fetchone():
                raise RequestError('Impresora no encontrada', 404)
            db.execute('UPDATE erp_printers SET %s WHERE id=?' % ','.join(f'{k}=?' for k in fields), (*fields.values(), printer_id))
            new_id = printer_id
        event(db, 'erp_printer_saved', {'printer_id': new_id, **fields})
        return {'ok': True, 'id': new_id}
    return jsonify(write(build, manager=False))


# ---------------------------------------------------------------- trabajos
def add_job(db, printer, kind, title, content):
    return db.execute('INSERT INTO erp_print_jobs(printer_id,kind,title,content,created,actor_id) VALUES(?,?,?,?,?,?)',
                      (printer['id'], kind, title, content, time.time(), g.actor['id'])).lastrowid


def enqueue_chits(db, command_id, table, selected):
    """Comandas de preparación por estación, dentro de la transacción de la comanda."""
    table = (db.execute('SELECT label FROM erp_tables WHERE table_no=?', (table,)).fetchone() or [str(table)])[0]
    for printer in db.execute("SELECT * FROM erp_printers WHERE active=1 AND stations<>''").fetchall():
        for station in printer['stations'].split(','):
            items = [{'name': name, 'qty': qty, 'note': note} for name, s, qty, note in selected if s == station]
            if items:
                content = printing.chit_text({'station': station, 'table': table, 'command_id': command_id,
                                              'items': items, 'now': time.time()}, printer['width'])
                add_job(db, printer, 'chit', f'Comanda {command_id} · {station} · mesa {table}', content)


def dispatch():
    """Envía los trabajos pendientes. Cada trabajo se reclama una sola vez."""
    from server import conn, LOCK
    while True:
        with LOCK, conn() as db:
            db.execute('BEGIN IMMEDIATE')
            job = db.execute("""SELECT j.*,p.kind AS printer_kind,p.host,p.port FROM erp_print_jobs j JOIN erp_printers p ON p.id=j.printer_id
                                WHERE j.status='pending' ORDER BY j.id LIMIT 1""").fetchone()
            if job is None:
                return
            db.execute("UPDATE erp_print_jobs SET status='sending',attempts=attempts+1 WHERE id=?", (job['id'],))
        try:
            printing.deliver({'kind': job['printer_kind'], 'host': job['host'], 'port': job['port']}, job['id'], job['content'], print_folder())
            status, error = 'printed', None
        except (OSError, ValueError) as exc:
            status, error = 'error', 'La impresora no responde: %s' % exc.__class__.__name__
        with LOCK, conn() as db:
            db.execute('UPDATE erp_print_jobs SET status=?,error=?,printed_at=? WHERE id=?',
                       (status, error, time.time() if status == 'printed' else None, job['id']))
            db.execute("UPDATE app_meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")


def job_status(job_id):
    from server import conn
    with conn() as db:
        row = db.execute('SELECT j.id,j.status,j.error,p.name AS printer FROM erp_print_jobs j JOIN erp_printers p ON p.id=j.printer_id WHERE j.id=?', (job_id,)).fetchone()
    return dict(row)


@blueprint.post('/print/bill')
def print_bill():
    """Pre-cuenta de la visita abierta de una mesa (PDA, TPV o ERP)."""
    from server import RequestError, integer, event

    def build(db, data):
        if set(data) - {'table', 'printer_id'}:
            raise RequestError('Datos de impresión inválidos')
        table = integer(data.get('table'), 'Mesa', 1, 9999)
        label = (db.execute('SELECT label FROM erp_tables WHERE table_no=?', (table,)).fetchone() or [str(table)])[0]
        session = db.execute('SELECT * FROM table_sessions WHERE table_no=? AND closed IS NULL', (table,)).fetchone()
        account = db.execute("SELECT * FROM erp_accounts WHERE session_id=? ORDER BY (status='open') DESC,id DESC LIMIT 1", (session['id'],)).fetchone() if session else None
        if not account:
            raise RequestError('La mesa no tiene consumiciones que imprimir', 409)
        if data.get('printer_id') is not None:
            printer = db.execute('SELECT * FROM erp_printers WHERE id=? AND active=1', (integer(data['printer_id'], 'Impresora', 1),)).fetchone()
        else:
            printer = db.execute('SELECT * FROM erp_printers WHERE active=1 AND bills=1 ORDER BY id LIMIT 1').fetchone()
        if not printer:
            raise RequestError('No hay impresora de tickets activa. Configúrala en el ERP.', 409)
        items = {}
        for charge in db.execute('''SELECT c.*,COALESCE((SELECT SUM(quantity) FROM erp_corrections x WHERE x.charge_id=c.id),0) AS cancelled
                                    FROM erp_charges c WHERE c.account_id=? ORDER BY c.id''', (account['id'],)).fetchall():
            extras = [r['name'] for r in db.execute('SELECT name FROM erp_charge_supplements WHERE charge_id=? ORDER BY name', (charge['id'],))]
            unit = charge['price_cents'] + db.execute('SELECT COALESCE(SUM(price_cents),0) FROM erp_charge_supplements WHERE charge_id=?', (charge['id'],)).fetchone()[0]
            qty = charge['quantity'] - charge['cancelled']
            if qty <= 0:
                continue
            key = (charge['name'], unit, tuple(extras))
            item = items.setdefault(key, {'name': charge['name'], 'unit_cents': unit, 'extras': extras, 'qty': 0, 'total_cents': 0})
            item['qty'] += qty
            item['total_cents'] += qty * unit
        charged, paid = totals(db, account['id'])
        content = printing.bill_text({'table': label, 'now': time.time(), 'actor': g.actor['username'], 'items': list(items.values()),
                                      'charged_cents': charged, 'paid_cents': paid, 'balance_cents': balance(db, account['id'], charged, paid)},
                                     printer['width'], bool(current_app.config.get('ERP_SIMULATION')))
        job_id = add_job(db, printer, 'bill', f'Pre-cuenta mesa {label}', content)
        event(db, 'print_bill', {'table': table, 'session_id': session['id'], 'account_id': account['id'], 'job_id': job_id, 'printer_id': printer['id']})
        return {'ok': True, 'job_id': job_id}
    result = write(build, manager=False)
    dispatch()
    return jsonify({**result, **job_status(result['job_id'])})


@blueprint.post('/print/jobs/<int:job_id>/retry')
def retry_job(job_id):
    """Reimprime un trabajo con error o atascado; la reimpresión queda auditada."""
    from server import RequestError, event

    def build(db, data):
        job = db.execute('SELECT * FROM erp_print_jobs WHERE id=?', (job_id,)).fetchone()
        if not job:
            raise RequestError('Trabajo no encontrado', 404)
        if job['status'] == 'sending' and time.time() - job['created'] < 30:
            raise RequestError('El trabajo se está enviando', 409)
        printer_id = data.get('printer_id', job['printer_id'])
        printer = db.execute('SELECT * FROM erp_printers WHERE id=? AND active=1', (printer_id,)).fetchone()
        if not printer:
            raise RequestError('Impresora no disponible', 409)
        new_id = add_job(db, printer, job['kind'], job['title'] + ' (copia)', job['content'])
        if job['status'] in ('error', 'sending'):
            db.execute("UPDATE erp_print_jobs SET status='error',error=COALESCE(error,'Sustituido por reimpresión') WHERE id=?", (job_id,))
        event(db, 'print_retry', {'job_id': job_id, 'new_job_id': new_id, 'printer_id': printer['id']})
        return {'ok': True, 'job_id': new_id}
    result = write(build, manager=False)
    dispatch()
    return jsonify({**result, **job_status(result['job_id'])})
