"""Pedidos para llevar (simulación ERP).

Ciclo: programado -> en preparación -> listo -> entregado (+ cancelado / no recogido).

* El servidor activa cada pedido 15 minutos antes de la recogida (`erp_jobs.tick`); si faltan
  menos de 15 minutos al crearlo, se activa en el acto con aviso. Todo persiste en SQLite: si el
  servidor o las PDA se reinician, el siguiente ciclo recupera lo pendiente.
* Al activarse, el pedido pasa por el MISMO núcleo que las mesas (visita, comanda, líneas,
  cargos, destinos de barra, cola de impresión). Usa un hueco interno 9000..9999 que nunca es
  una mesa, así que cocina, montaditos, barra, cuentas y auditoría funcionan sin cambios.
* Activación idempotente: estado 'scheduled' comprobado dentro de la transacción y cabecera de
  comanda con request_id único 'takeaway-<id>': un reinicio o una carrera no puede duplicarla.
* Cobro: SOLO en la recogida, de golpe y con entrega (`/collect`). Nada de anticipos: antes de la
  recogida el pedido no admite cobros por ninguna ruta.
"""
import json
import re
import time

from flask import g, jsonify, request

from erp import blueprint, require_manager, totals, balance
from erp_menu import write, text
from erp_tables import TAKEAWAY_BASE

LEAD_SECONDS = 15 * 60              # activación: 15 minutos antes de la recogida
MAX_AHEAD = 14 * 24 * 3600
STATUSES = ('scheduled', 'preparing', 'ready', 'delivered', 'cancelled', 'no_show')
ACTIVE = ('preparing', 'ready')


def migrate_v18(db):
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='erp_takeaways'").fetchone():   # ya aplicada (p. ej. base reabierta con la versión retrocedida a mano)
        db.execute("UPDATE erp_meta SET value='18' WHERE key='version'")
        return
    db.execute('''CREATE TABLE erp_takeaways (
        id INTEGER PRIMARY KEY, code TEXT UNIQUE, customer_id INTEGER, customer_name TEXT NOT NULL, phone TEXT,
        pickup_at REAL NOT NULL, notes TEXT, estimate_cents INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'scheduled' CHECK(status IN ('scheduled','preparing','ready','delivered','cancelled','no_show')),
        version INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL, created_by INTEGER REFERENCES users(id),
        session_id INTEGER REFERENCES table_sessions(id), slot INTEGER, activated_at REAL, activated_late INTEGER NOT NULL DEFAULT 0,
        ready_at REAL, delivered_at REAL, delivered_by INTEGER REFERENCES users(id), payment_id INTEGER REFERENCES erp_payments(id),
        cancelled_at REAL, cancel_reason TEXT, no_show_at REAL)''')
    db.execute('CREATE INDEX erp_takeaways_status ON erp_takeaways(status,pickup_at)')
    db.execute('''CREATE TABLE erp_takeaway_lines (
        id INTEGER PRIMARY KEY, takeaway_id INTEGER NOT NULL REFERENCES erp_takeaways(id), product_name TEXT NOT NULL,
        qty INTEGER NOT NULL CHECK(qty BETWEEN 1 AND 99), note TEXT, supplements TEXT NOT NULL DEFAULT '[]', position INTEGER NOT NULL,
        sent INTEGER NOT NULL DEFAULT 0)''')
    db.execute('CREATE INDEX erp_takeaway_lines_t ON erp_takeaway_lines(takeaway_id)')
    db.execute('''CREATE TABLE erp_takeaway_log (
        id INTEGER PRIMARY KEY, takeaway_id INTEGER NOT NULL REFERENCES erp_takeaways(id), at REAL NOT NULL,
        actor_id INTEGER REFERENCES users(id), action TEXT NOT NULL, detail TEXT)''')
    db.execute("UPDATE erp_meta SET value='18' WHERE key='version'")


def migrate_v21(db):
    """Precio e IVA congelados al confirmar, IVA verificado en el cargo y avisos de activación con acuse."""
    if any(r[1] == 'frozen' for r in db.execute('PRAGMA table_info(erp_takeaway_lines)')):
        db.execute("UPDATE erp_meta SET value='21' WHERE key='version'")
        return
    db.execute('ALTER TABLE erp_takeaway_lines ADD COLUMN frozen TEXT')      # JSON: precio, IVA y suplementos al confirmar (NULL = línea anterior)
    db.execute('ALTER TABLE erp_charges ADD COLUMN tax_verified INTEGER NOT NULL DEFAULT 0')
    db.execute('CREATE TABLE erp_takeaway_acks (takeaway_id INTEGER NOT NULL REFERENCES erp_takeaways(id), scope TEXT NOT NULL, at REAL NOT NULL, actor_id INTEGER, PRIMARY KEY(takeaway_id,scope))')
    db.execute("UPDATE erp_meta SET value='21' WHERE key='version'")


def log(db, takeaway_id, action, detail=None, *, system=False):
    actor = None if system or not hasattr(g, 'actor') else g.actor['id']
    db.execute('INSERT INTO erp_takeaway_log(takeaway_id,at,actor_id,action,detail) VALUES(?,?,?,?,?)',
               (takeaway_id, time.time(), actor, action, json.dumps(detail, ensure_ascii=False) if detail is not None else None))


def is_takeaway_table(number):
    return number is not None and number >= TAKEAWAY_BASE


def check_items(db, items, *, label='Productos'):
    """Valida productos, cantidades, observaciones y suplementos contra la carta activa."""
    from server import RequestError, integer
    if not isinstance(items, list) or not 1 <= len(items) <= 40:
        raise RequestError(f'{label}: entre 1 y 40 líneas')
    known = {r['name'] for r in db.execute('SELECT name FROM erp_products WHERE active=1')}
    clean = []
    for item in items:
        if not isinstance(item, dict) or set(item) - {'name', 'qty', 'note', 'supplements'}:
            raise RequestError('Línea no válida')
        if item.get('name') not in known:
            raise RequestError('Producto desconocido o retirado de la carta')
        integer(item.get('qty'), 'Cantidad', 1, 99)
        note = item.get('note')
        if note is not None and (not isinstance(note, str) or len(note.strip()) > 120 or any(ord(c) < 32 for c in note)):
            raise RequestError('Comentario: texto de hasta 120 caracteres')
        extras = item.get('supplements', [])
        if not isinstance(extras, list) or len(extras) > 6 or len(set(extras)) != len(extras) \
                or any(not isinstance(x, str) or not re.fullmatch('[a-z_]{1,30}', x) for x in extras):
            raise RequestError('Suplementos inválidos')
        for extra in extras:
            if not db.execute('SELECT 1 FROM erp_supplements WHERE id=? AND active=1', (extra,)).fetchone():
                raise RequestError('Suplemento desconocido', 400)
        clean.append({'name': item['name'], 'qty': item['qty'], 'note': (note or '').strip() or None, 'supplements': list(extras)})
    return clean


def freeze(db, item):
    """Precio, tipo de IVA y suplementos tal y como están AHORA. Se guardan al confirmar el pedido."""
    from erp_vat import rate_for
    product = db.execute('SELECT * FROM erp_products WHERE name=?', (item['name'],)).fetchone()
    extras = [{'id': e, 'name': r['name'], 'price_cents': r['price_cents']}
              for e in item['supplements'] for r in [db.execute('SELECT name,price_cents FROM erp_supplements WHERE id=?', (e,)).fetchone()]]
    return {'price_cents': product['price_cents'], 'tax_code': product['tax_code'], 'tax_rate_bp': rate_for(product, 'takeaway'),
            'tax_verified': int(product['tax_status'] == 'verified'), 'supplements': extras}


def estimate(db, items):
    total = 0
    for item in items:
        f = freeze(db, item)
        total += item['qty'] * (f['price_cents'] + sum(e['price_cents'] for e in f['supplements']))
    return total


def pickup_time(value, now):
    from server import RequestError
    if type(value) not in (int, float) or isinstance(value, bool):
        raise RequestError('Fecha y hora de recogida obligatorias')
    if value < now - 3600 or value > now + MAX_AHEAD:
        raise RequestError('La recogida debe estar entre ahora y 14 días')
    return float(value)


def customer_fields(db, data):
    name = text(data.get('customer_name'), 'Nombre del cliente', 60)
    phone = None
    if data.get('phone'):
        phone = re.sub(r'[\s.-]', '', str(data['phone']))
        if not re.fullmatch(r'\+?\d{9,15}', phone):
            from server import RequestError
            raise RequestError('Teléfono: 9 a 15 cifras')
    notes = None
    if data.get('notes'):
        notes = text(data['notes'], 'Observaciones', 300)
    customer_id = None
    if data.get('customer_id') is not None:
        from erp_crm import get_customer
        customer = get_customer(db, data['customer_id'])
        customer_id, name = customer['id'], name or customer['name']
        phone = phone or customer['phone']
    elif data.get('save_customer') is not None:
        # Un teléfono escrito en un pedido NO crea ninguna ficha. Solo se crea si se pide expresamente.
        if data['save_customer'] is not True:
            from server import RequestError
            raise RequestError('save_customer debe ser true o no indicarse')
        if not phone:
            from server import RequestError
            raise RequestError('Para guardar la ficha del cliente hace falta un teléfono')
        from erp_crm import need_staff, find_or_create_customer
        need_staff(db)
        customer_id = find_or_create_customer(db, name, phone)
    return name, phone, notes, customer_id


def store_lines(db, takeaway_id, items, start=0, sent=0):
    for position, item in enumerate(items, start=start):
        db.execute('INSERT INTO erp_takeaway_lines(takeaway_id,product_name,qty,note,supplements,position,sent,frozen) VALUES(?,?,?,?,?,?,?,?)',
                   (takeaway_id, item['name'], item['qty'], item['note'], json.dumps(item['supplements']), position, sent, json.dumps(freeze(db, item))))


# ---------------------------------------------------------------- activación
def free_slot(db):
    taken = {r[0] for r in db.execute('SELECT slot FROM erp_takeaways WHERE slot IS NOT NULL AND status IN (\'preparing\',\'ready\')')}
    taken |= {r[0] for r in db.execute('SELECT table_no FROM table_sessions WHERE closed IS NULL AND table_no>=?', (TAKEAWAY_BASE,))}
    last = db.execute('SELECT slot FROM erp_takeaways WHERE slot IS NOT NULL ORDER BY id DESC LIMIT 1').fetchone()
    start = (last[0] - TAKEAWAY_BASE + 1) % 1000 if last else 0
    for step in range(1000):                      # rotación: no se reutiliza el hueco recién liberado
        slot = TAKEAWAY_BASE + (start + step) % 1000
        if slot not in taken:
            return slot
    from server import RequestError
    raise RequestError('Demasiados pedidos para llevar abiertos', 409)


def send_command(db, takeaway, items, session_id, slot, request_key):
    """Crea comanda, líneas, cargos, destinos y tickets. Mismo recorrido que /api/order."""
    from server import event
    from erp import add_charges
    from erp_menu import assign_destinations
    from erp_printq import enqueue_chits
    now = time.time()
    command_id = db.execute('INSERT INTO command_headers(table_no,created,request_id,session_id) VALUES(?,?,?,?)',
                            (slot, now, request_key, session_id)).lastrowid
    stations = {r['name']: r['station'] for r in db.execute('SELECT name,station FROM erp_products')}
    selected = []
    for item in items:
        names = [db.execute('SELECT name FROM erp_supplements WHERE id=?', (e,)).fetchone()['name'] for e in item['supplements']]
        note = ' · '.join(filter(None, [item['note'], ', '.join(names)]))
        if len(note) > 120:
            from server import RequestError
            raise RequestError('Observación y suplementos superan 120 caracteres')
        selected.append((item['name'], stations[item['name']], item['qty'], note or None))
    batch = None
    if any(s == 'montaditos' for _, s, _, _ in selected):
        batch = db.execute('INSERT INTO batches(table_no,created,manual_pause,command_id,session_id) VALUES(?,?,0,?,?)',
                           (slot, now, command_id, session_id)).lastrowid
    order_ids = []
    for name, station, qty, note in selected:
        order_ids.append(db.execute('INSERT INTO orders(table_no,product,station,qty,created,batch,command_id,note) VALUES(?,?,?,?,?,?,?,?)',
                                    (slot, name, station, qty, now, batch or 0, command_id, note)).lastrowid)
    add_charges(db, session_id, order_ids, items, 'takeaway')
    assign_destinations(db, command_id)
    enqueue_chits(db, command_id, takeaway['code'], takeaway=dict(takeaway))
    event(db, 'order', {'table': slot, 'items': selected, 'batch': batch, 'command_id': command_id, 'session_id': session_id,
                        'order_ids': order_ids, 'takeaway': takeaway['code']})
    return command_id


def activate(db, takeaway_id, *, late=False, system=True):
    """Activa un pedido programado. Debe llamarse con la transacción ya abierta (BEGIN IMMEDIATE)."""
    from server import event, reconcile
    takeaway = db.execute("SELECT * FROM erp_takeaways WHERE id=? AND status='scheduled'", (takeaway_id,)).fetchone()
    if takeaway is None:
        return False                                 # ya activado, cancelado o inexistente: idempotente
    slot = free_slot(db)
    now = time.time()
    session_id = db.execute('INSERT INTO table_sessions(table_no,opened) VALUES(?,?)', (slot, now)).lastrowid
    db.execute('INSERT OR IGNORE INTO table_epochs(table_no,generation) VALUES(?,0)', (slot,))
    db.execute('UPDATE table_epochs SET generation=generation+1 WHERE table_no=?', (slot,))
    items = [{'name': r['product_name'], 'qty': r['qty'], 'note': r['note'], 'supplements': json.loads(r['supplements']),
              'frozen': json.loads(r['frozen']) if r['frozen'] else None}      # precio e IVA de la confirmación, no los de hoy
             for r in db.execute('SELECT * FROM erp_takeaway_lines WHERE takeaway_id=? AND sent=0 ORDER BY position', (takeaway_id,))]
    command_id = send_command(db, {**dict(takeaway), 'activated_late': int(late)}, items, session_id, slot, f'takeaway-{takeaway_id}')
    db.execute('UPDATE erp_takeaway_lines SET sent=1 WHERE takeaway_id=?', (takeaway_id,))
    db.execute("UPDATE erp_takeaways SET status='preparing',version=version+1,session_id=?,slot=?,activated_at=?,activated_late=? WHERE id=?",
               (session_id, slot, now, int(late), takeaway_id))
    log(db, takeaway_id, 'activated', {'late': late, 'slot': slot, 'command_id': command_id}, system=system)
    event(db, 'takeaway_activated', {'takeaway': takeaway['code'], 'late': late, 'session_id': session_id, 'command_id': command_id})
    reconcile(db)
    db.execute("UPDATE app_meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")
    return True


def activate_due(now=None):
    """Activa todos los pedidos cuya hora de recogida está a 15 minutos o menos. Idempotente."""
    from server import conn, LOCK
    now = time.time() if now is None else now
    done = []
    with LOCK, conn() as db:
        ids = [r['id'] for r in db.execute("SELECT id FROM erp_takeaways WHERE status='scheduled' AND pickup_at<=? ORDER BY pickup_at,id", (now + LEAD_SECONDS,))]
    for takeaway_id in ids:
        with LOCK, conn() as db:
            db.execute('BEGIN IMMEDIATE')
            pickup = db.execute('SELECT pickup_at FROM erp_takeaways WHERE id=?', (takeaway_id,)).fetchone()['pickup_at']
            late = now > pickup - LEAD_SECONDS + 120      # activado con retraso (p. ej. servidor parado)
            if activate(db, takeaway_id, late=late):
                done.append(takeaway_id)
    return done


def refresh_ready(db=None):
    """preparing -> ready cuando no queda nada pendiente; anula pedidos sin líneas vivas."""
    from server import conn, LOCK
    with LOCK, conn() as own:
        own.execute('BEGIN IMMEDIATE')
        changed = 0
        for t in own.execute("SELECT * FROM erp_takeaways WHERE status='preparing'").fetchall():
            live = own.execute('''SELECT COUNT(*) total,SUM(o.picked IS NULL) pending FROM orders o JOIN command_headers h ON h.id=o.command_id
                                  WHERE h.session_id=? AND o.cancelled IS NULL''', (t['session_id'],)).fetchone()
            if live['total'] == 0:
                close_session(own, t)
                own.execute("UPDATE erp_takeaways SET status='cancelled',cancelled_at=?,cancel_reason='Todas las líneas anuladas',version=version+1 WHERE id=?", (time.time(), t['id']))
                log(own, t['id'], 'cancelled', {'reason': 'todas las líneas anuladas'}, system=True)
                changed += 1
            elif not live['pending']:
                own.execute("UPDATE erp_takeaways SET status='ready',ready_at=?,version=version+1 WHERE id=?", (time.time(), t['id']))
                log(own, t['id'], 'ready', system=True)
                changed += 1
        if changed:
            own.execute("UPDATE app_meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")
    return changed


def close_session(db, takeaway):
    if takeaway['session_id']:
        db.execute('UPDATE table_sessions SET closed=? WHERE id=? AND closed IS NULL', (time.time(), takeaway['session_id']))
        db.execute('UPDATE table_epochs SET generation=generation+1 WHERE table_no=?', (takeaway['slot'],))


# ---------------------------------------------------------------- lectura
def present(db, t, detail=False):
    row = dict(t)
    lines = [dict(r) for r in db.execute('SELECT product_name,qty,note,supplements,sent,frozen FROM erp_takeaway_lines WHERE takeaway_id=? ORDER BY position', (t['id'],))]
    for line in lines:
        line['supplements'] = json.loads(line['supplements'])
        frozen = json.loads(line.pop('frozen') or 'null')
        line['unit_cents'] = frozen and frozen['price_cents'] + sum(e['price_cents'] for e in frozen['supplements'])
        line['tax_rate_bp'] = frozen and frozen['tax_rate_bp']
        line['tax_verified'] = bool(frozen and frozen['tax_verified'])
    row['lines'] = lines
    row['account'] = None
    row['pending'] = {'cocina': 0, 'montaditos': 0, 'barra': 0}
    if t['session_id']:
        for r in db.execute('''SELECT o.station,COUNT(*) n FROM orders o JOIN command_headers h ON h.id=o.command_id
                               WHERE h.session_id=? AND o.picked IS NULL AND o.cancelled IS NULL GROUP BY o.station''', (t['session_id'],)):
            row['pending'][r['station']] = r['n']
        account = db.execute('SELECT * FROM erp_accounts WHERE session_id=? ORDER BY id DESC LIMIT 1', (t['session_id'],)).fetchone()
        if account:
            charged, paid = totals(db, account['id'])
            row['account'] = {'id': account['id'], 'status': account['status'], 'charged_cents': charged, 'paid_cents': paid,
                              'balance_cents': balance(db, account['id'], charged, paid)}
    now = time.time()
    row['due_in'] = t['pickup_at'] - now
    row['overdue'] = t['status'] in ('preparing', 'ready') and now > t['pickup_at'] + 20 * 60
    row['collectable'] = t['status'] in ('ready', 'no_show') and bool(row['account'] and row['account']['balance_cents'] > 0)
    if detail:
        row['log'] = [dict(r) for r in db.execute('''SELECT l.at,l.action,l.detail,u.username AS actor FROM erp_takeaway_log l
                                                      LEFT JOIN users u ON u.id=l.actor_id WHERE l.takeaway_id=? ORDER BY l.id''', (t['id'],))]
    return row


@blueprint.get('/takeaways')
def list_takeaways():
    from server import conn
    refresh_ready()
    scope = request.args.get('scope', 'open')
    with conn() as db:
        if scope == 'open':
            rows = db.execute("SELECT * FROM erp_takeaways WHERE status IN ('scheduled','preparing','ready') OR (status='no_show') ORDER BY pickup_at,id").fetchall()
        else:
            rows = db.execute('SELECT * FROM erp_takeaways ORDER BY id DESC LIMIT 100').fetchall()
        return jsonify(takeaways=[present(db, r) for r in rows], now=time.time(), lead_minutes=LEAD_SECONDS // 60)


@blueprint.get('/takeaways/<int:takeaway_id>')
def get_takeaway(takeaway_id):
    from server import conn, RequestError
    with conn() as db:
        t = db.execute('SELECT * FROM erp_takeaways WHERE id=?', (takeaway_id,)).fetchone()
        if not t:
            raise RequestError('Pedido no encontrado', 404)
        return jsonify(takeaway=present(db, t, True))


# ---------------------------------------------------------------- escritura
def load(db, takeaway_id, version=None):
    from server import RequestError
    t = db.execute('SELECT * FROM erp_takeaways WHERE id=?', (takeaway_id,)).fetchone()
    if not t:
        raise RequestError('Pedido no encontrado', 404)
    if version is not None and t['version'] != version:
        raise RequestError('El pedido ha cambiado en otro dispositivo. Actualiza antes de continuar.', 409)
    return t


@blueprint.post('/takeaways')
def create_takeaway():
    from server import RequestError, event

    def build(db, data):
        if set(data) - {'customer_name', 'customer_id', 'phone', 'pickup_at', 'items', 'notes', 'save_customer'}:
            raise RequestError('Campos de pedido inválidos')
        now = time.time()
        name, phone, notes, customer_id = customer_fields(db, data)
        pickup = pickup_time(data.get('pickup_at'), now)
        items = check_items(db, data.get('items'))
        takeaway_id = db.execute('''INSERT INTO erp_takeaways(customer_id,customer_name,phone,pickup_at,notes,estimate_cents,created,created_by)
                                    VALUES(?,?,?,?,?,?,?,?)''', (customer_id, name, phone, pickup, notes, estimate(db, items), now, g.actor['id'])).lastrowid
        code = 'LL-%04d' % takeaway_id
        db.execute('UPDATE erp_takeaways SET code=? WHERE id=?', (code, takeaway_id))
        store_lines(db, takeaway_id, items)
        log(db, takeaway_id, 'created', {'pickup_at': pickup, 'lines': len(items)})
        event(db, 'takeaway_created', {'takeaway': code, 'pickup_at': pickup})
        warning = None
        if pickup - now < LEAD_SECONDS:
            warning = 'Faltan menos de 15 minutos para la recogida: el pedido se ha enviado a preparación ahora.'
            activate(db, takeaway_id, late=True, system=False)
        return {'ok': True, 'id': takeaway_id, 'code': code, 'status': 'preparing' if warning else 'scheduled', 'warning': warning,
                'activates_at': pickup - LEAD_SECONDS}
    return jsonify(write(build, manager=False))


@blueprint.post('/takeaways/<int:takeaway_id>/modify')
def modify_takeaway(takeaway_id):
    """Antes de la activación se puede cambiar todo. Después, solo añadir productos o corregir
    datos del cliente: quitar lo ya enviado a cocina/barra se hace anulando la línea (permiso) o
    cancelando el pedido."""
    from server import RequestError, event

    def build(db, data):
        if set(data) - {'version', 'customer_name', 'phone', 'pickup_at', 'notes', 'items', 'add_items'} or 'version' not in data:
            raise RequestError('Campos de modificación inválidos')
        t = load(db, takeaway_id, data['version'])
        if t['status'] in ('delivered', 'cancelled', 'no_show'):
            raise RequestError('El pedido ya está cerrado', 409)
        changes, now = {}, time.time()
        if 'customer_name' in data or 'phone' in data or 'notes' in data:
            merged = {'customer_name': data.get('customer_name', t['customer_name']), 'phone': data.get('phone', t['phone']), 'notes': data.get('notes', t['notes'])}
            name, phone, notes, _ = customer_fields(db, merged)
            changes.update(customer_name=name, phone=phone, notes=notes)
        activate_now = False
        if 'pickup_at' in data or 'items' in data:
            if t['status'] != 'scheduled':
                raise RequestError('Un pedido en preparación solo admite añadir productos (add_items) o anularlos', 409)
            if 'pickup_at' in data:
                changes['pickup_at'] = pickup_time(data['pickup_at'], now)
                activate_now = changes['pickup_at'] - now < LEAD_SECONDS
            if 'items' in data:
                items = check_items(db, data['items'])
                db.execute('DELETE FROM erp_takeaway_lines WHERE takeaway_id=?', (takeaway_id,))
                store_lines(db, takeaway_id, items)
                changes['estimate_cents'] = estimate(db, items)
        warning = None
        if 'add_items' in data:
            extra = check_items(db, data['add_items'], label='Productos añadidos')
            if t['status'] == 'scheduled':
                store_lines(db, takeaway_id, extra, start=db.execute('SELECT COUNT(*) FROM erp_takeaway_lines WHERE takeaway_id=?', (takeaway_id,)).fetchone()[0])
                changes['estimate_cents'] = t['estimate_cents'] + estimate(db, extra)
            else:
                store_lines(db, takeaway_id, extra, start=db.execute('SELECT COUNT(*) FROM erp_takeaway_lines WHERE takeaway_id=?', (takeaway_id,)).fetchone()[0], sent=1)
                command_id = send_command(db, t, extra, t['session_id'], t['slot'], f'takeaway-{takeaway_id}-add-{t["version"]}')
                changes['estimate_cents'] = t['estimate_cents'] + estimate(db, extra)
                if t['status'] == 'ready':
                    changes['status'], changes['ready_at'] = 'preparing', None
                log(db, takeaway_id, 'items_added', {'command_id': command_id, 'lines': len(extra)})
        if not changes:
            raise RequestError('Nada que modificar')
        db.execute('UPDATE erp_takeaways SET %s,version=version+1 WHERE id=?' % ','.join(f'{k}=?' for k in changes), (*changes.values(), takeaway_id))
        log(db, takeaway_id, 'modified', {k: v for k, v in changes.items() if k != 'estimate_cents'})
        event(db, 'takeaway_modified', {'takeaway': t['code'], 'fields': sorted(changes)})
        if activate_now:
            warning = 'Faltan menos de 15 minutos para la recogida: el pedido se ha enviado a preparación ahora.'
            activate(db, takeaway_id, late=True, system=False)
        return {'ok': True, 'warning': warning}
    return jsonify(write(build, manager=False))


def cancel_session_lines(db, session_id, reason, explanation, *, include_served):
    """Anula líneas pendientes (y, con permiso de encargado, servidas sin cobrar). Devuelve (pendientes, servidas)."""
    from server import cancel_operational_line, RequestError
    from erp import cancel_pending_charge
    pending = served = 0
    for o in db.execute('''SELECT o.* FROM orders o JOIN command_headers h ON h.id=o.command_id
                           WHERE h.session_id=? AND o.cancelled IS NULL ORDER BY o.id''', (session_id,)).fetchall():
        if o['picked'] is None:
            cancel_pending_charge(db, o['id'], g.actor['id'])
            cancel_operational_line(db, o, reason, explanation)
            pending += 1
        elif include_served:
            charge = db.execute('SELECT * FROM erp_charges WHERE order_id=?', (o['id'],)).fetchone()
            extras = db.execute('SELECT COALESCE(SUM(price_cents),0) FROM erp_charge_supplements WHERE charge_id=?', (charge['id'],)).fetchone()[0]
            amount = charge['quantity'] * (charge['price_cents'] + extras)
            charged, paid = totals(db, charge['account_id'])
            if amount > charged - paid:
                raise RequestError('La anulación dejaría la cuenta sobrepagada', 409)
            db.execute('INSERT INTO erp_corrections(charge_id,kind,quantity,amount_cents,actor_id,created) VALUES(?,?,?,?,?,?)',
                       (charge['id'], 'cancel', charge['quantity'], amount, g.actor['id'], time.time()))
            if amount == charged - paid:
                db.execute("UPDATE erp_accounts SET status='settled',settled=? WHERE id=?", (time.time(), charge['account_id']))
            served += 1
    return pending, served


@blueprint.post('/takeaways/<int:takeaway_id>/cancel')
def cancel_takeaway(takeaway_id):
    from server import RequestError, event

    def build(db, data):
        if set(data) != {'version', 'reason'}:
            raise RequestError('Indica la versión y el motivo')
        reason = text(data['reason'], 'Motivo', 300)
        t = load(db, takeaway_id, data['version'])
        if t['status'] in ('delivered', 'cancelled', 'no_show'):
            raise RequestError('El pedido ya está cerrado', 409)
        if t['status'] != 'scheduled':
            # Ya enviado a cocina/barra: exige permiso de anulación; lo ya preparado, encargado.
            if g.actor['role'] != 'admin' and not g.actor['can_cancel']:
                raise RequestError('Un pedido ya enviado a preparación requiere permiso de anulación', 403)
            served = db.execute('''SELECT 1 FROM orders o JOIN command_headers h ON h.id=o.command_id
                                   WHERE h.session_id=? AND o.cancelled IS NULL AND o.picked IS NOT NULL LIMIT 1''', (t['session_id'],)).fetchone()
            if served:
                require_manager(db)
            pending, served_n = cancel_session_lines(db, t['session_id'], 'customer_cancel', f'Pedido para llevar {t["code"]}: {reason}', include_served=True)
            close_session(db, t)
            from erp_printq import enqueue_notice
            enqueue_notice(db, t, 'PEDIDO ANULADO')
        db.execute("UPDATE erp_takeaways SET status='cancelled',cancelled_at=?,cancel_reason=?,version=version+1 WHERE id=?", (time.time(), reason, takeaway_id))
        log(db, takeaway_id, 'cancelled', {'reason': reason, 'was': t['status']})
        event(db, 'takeaway_cancelled', {'takeaway': t['code'], 'was': t['status'], 'reason': reason})
        return {'ok': True}
    return jsonify(write(build, manager=False))


@blueprint.post('/takeaways/<int:takeaway_id>/no-show')
def no_show(takeaway_id):
    """El cliente no aparece: queda «no recogido» y pendiente de pago. Sin pago ficticio."""
    from server import RequestError, event

    def build(db, data):
        if set(data) != {'version', 'reason'}:
            raise RequestError('Indica la versión y el motivo')
        reason = text(data['reason'], 'Motivo', 300)
        t = load(db, takeaway_id, data['version'])
        if t['status'] not in ACTIVE:
            raise RequestError('Solo un pedido ya preparado o en preparación puede marcarse como no recogido', 409)
        cancel_session_lines(db, t['session_id'], 'other', f'No recogido {t["code"]}: sin preparar', include_served=False)
        account = db.execute('SELECT * FROM erp_accounts WHERE session_id=? ORDER BY id DESC LIMIT 1', (t['session_id'],)).fetchone()
        charged, paid = totals(db, account['id'])
        if charged <= paid:                          # nada se llegó a preparar: equivale a anular
            close_session(db, t)
            db.execute("UPDATE erp_takeaways SET status='cancelled',cancelled_at=?,cancel_reason=?,version=version+1 WHERE id=?", (time.time(), 'No recogido, sin nada preparado: ' + reason, takeaway_id))
            log(db, takeaway_id, 'cancelled', {'reason': reason, 'no_show': True})
            return {'ok': True, 'status': 'cancelled', 'balance_cents': 0}
        db.execute('INSERT INTO erp_incidents(account_id,session_id,reason,marked_by,created) VALUES(?,?,?,?,?)',
                   (account['id'], t['session_id'], f'Pedido para llevar no recogido ({t["code"]}): {reason}', g.actor['id'], time.time()))
        db.execute("UPDATE erp_accounts SET status='incident' WHERE id=?", (account['id'],))
        close_session(db, t)
        db.execute("UPDATE erp_takeaways SET status='no_show',no_show_at=?,version=version+1 WHERE id=?", (time.time(), takeaway_id))
        log(db, takeaway_id, 'no_show', {'reason': reason, 'balance_cents': charged - paid})
        event(db, 'takeaway_no_show', {'takeaway': t['code'], 'balance_cents': charged - paid, 'reason': reason})
        return {'ok': True, 'status': 'no_show', 'balance_cents': charged - paid}
    return jsonify(write(build, manager=True))


@blueprint.post('/takeaways/<int:takeaway_id>/collect')
def collect(takeaway_id):
    """Cobro íntegro y entrega en la recogida: un único paso atómico e idempotente."""
    from server import RequestError, event, integer

    def build(db, data):
        if set(data) - {'version', 'method', 'tendered_cents'} or not {'version', 'method'} <= set(data):
            raise RequestError('Datos de cobro inválidos')
        if data['method'] not in ('cash', 'card'):
            raise RequestError('Método de cobro inválido')
        from erp_pos import can_charge
        if not can_charge(db):
            raise RequestError('Sin permiso de cobro. Pídelo a administración.', 403)
        t = load(db, takeaway_id, data['version'])
        if t['status'] == 'delivered':
            raise RequestError('El pedido ya está entregado', 409)
        if t['status'] == 'preparing':
            raise RequestError('El pedido todavía se está preparando: no se puede cobrar ni entregar', 409)
        if t['status'] not in ('ready', 'no_show'):
            raise RequestError('Solo se cobra cuando el cliente recoge un pedido listo', 409)
        account = db.execute('SELECT * FROM erp_accounts WHERE session_id=? ORDER BY id DESC LIMIT 1', (t['session_id'],)).fetchone()
        incident = db.execute('SELECT * FROM erp_incidents WHERE account_id=?', (account['id'],)).fetchone()
        if account['status'] not in ('open', 'incident') or (account['status'] == 'incident' and (not incident or incident['resolution'] is not None)):
            raise RequestError('La cuenta no está disponible para cobro', 409)
        charged, paid = totals(db, account['id'])
        amount = charged - paid
        if amount <= 0:
            raise RequestError('El pedido no tiene importe pendiente', 409)
        tendered = data.get('tendered_cents')
        if tendered is not None:
            integer(tendered, 'Entregado', 0, 100000000)
            if data['method'] != 'cash' or tendered < amount:
                raise RequestError('El importe entregado no cubre el total', 409)
        cash = db.execute('SELECT id FROM erp_cash_sessions WHERE closed IS NULL').fetchone()
        if not cash:
            raise RequestError('No hay turno de simulación abierto', 409)
        payment_id = db.execute('INSERT INTO erp_payments(account_id,method,amount_cents,actor_id,created,cash_session_id) VALUES(?,?,?,?,?,?)',
                                (account['id'], data['method'], amount, g.actor['id'], time.time(), cash['id'])).lastrowid
        db.execute("UPDATE erp_accounts SET status='settled',settled=? WHERE id=?", (time.time(), account['id']))
        if incident:
            db.execute("UPDATE erp_incidents SET resolution='paid',resolved_by=?,resolved_at=? WHERE id=?", (g.actor['id'], time.time(), incident['id']))
        db.execute("UPDATE erp_takeaways SET status='delivered',delivered_at=?,delivered_by=?,payment_id=?,version=version+1 WHERE id=?",
                   (time.time(), g.actor['id'], payment_id, takeaway_id))
        close_session(db, t) if t['status'] == 'ready' else None
        log(db, takeaway_id, 'delivered', {'payment_id': payment_id, 'method': data['method'], 'amount_cents': amount})
        event(db, 'erp_payment', {'account_id': account['id'], 'payment_id': payment_id, 'method': data['method'], 'amount_cents': amount, 'takeaway': t['code']})
        return {'ok': True, 'payment_id': payment_id, 'amount_cents': amount, 'method': data['method'],
                'change_cents': (tendered - amount) if tendered is not None else None, 'simulation': True}
    return jsonify(write(build, manager=False))
