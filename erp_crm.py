"""Agenda de clientes, reservas internas y recordatorios (simulación ERP).

* Las reservas solo las crean, modifican y cancelan personas autorizadas (administración, encargados o
  quien tenga el permiso «reservas»). No hay ninguna ruta pública: los clientes no reservan por web.
* Franjas con capacidad configurable (10 reservas por defecto). La capacidad cuenta RESERVAS de esa
  franja, no mesas físicas.
* Datos personales: teléfono enmascarado para quien no tenga el permiso; consentimiento registrado por
  finalidad; derecho de supresión = anonimización (conserva solo contadores); retención configurable.
  La agenda NO se usa para publicidad: la única comunicación automática es el recordatorio de una reserva
  concreta, y solo si el cliente dio su consentimiento para ese fin.
* Recordatorios: una fila única por reserva y hora (UNIQUE) en una bandeja de salida persistente; el
  proveedor real (WhatsApp Business Platform o SMS) no está contratado: solo existe el simulador.
"""
import datetime
import json
import re
import time

from flask import g, jsonify, request

from erp import blueprint
from erp_menu import write, text

RES_STATUSES = ('pending', 'confirmed', 'cancelled', 'no_response', 'arrived', 'no_show')
LIVE_STATUSES = ('pending', 'confirmed', 'no_response', 'arrived')      # ocupan capacidad
TRANSITIONS = {
    'pending': {'confirmed', 'cancelled', 'no_response', 'arrived', 'no_show'},
    'confirmed': {'cancelled', 'arrived', 'no_show', 'pending'},
    'no_response': {'confirmed', 'cancelled', 'arrived', 'no_show', 'pending'},
    'arrived': {'no_show'},
    'no_show': {'arrived', 'pending'},
    'cancelled': {'pending'},
}
DEFAULT_SETTINGS = {'business_name': 'El Guiti', 'default_capacity': '10', 'reminders_enabled': '1', 'reminder_channel': 'whatsapp',
                    'provider': 'simulator', 'simulator_mode': 'ok', 'takeaway_alert_sound': '1', 'takeaway_alert_repeat': '3', 'orphan_data_days': '30', 'retention_months': '24', 'no_reply_hours': '3', 'reminder_hours_before': '24'}
PURPOSES = ('reservation_messages', 'data_storage')


def migrate_v20(db):
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='erp_customers'").fetchone():   # ya aplicada (p. ej. base reabierta con la versión retrocedida a mano)
        db.execute("UPDATE erp_meta SET value='20' WHERE key='version'")
        return
    # Permiso nuevo «reservations» (se rehace la tabla de permisos, como en la migración 15).
    db.execute('''CREATE TABLE erp_permissions_new (
        user_id INTEGER NOT NULL REFERENCES users(id),
        permission TEXT NOT NULL CHECK(permission IN ('manager','cashier','reservations')), PRIMARY KEY(user_id,permission))''')
    db.execute('INSERT INTO erp_permissions_new SELECT user_id,permission FROM erp_permissions')
    db.execute('DROP TABLE erp_permissions')
    db.execute('ALTER TABLE erp_permissions_new RENAME TO erp_permissions')
    db.execute('CREATE TABLE erp_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
    db.executemany('INSERT INTO erp_settings VALUES(?,?)', DEFAULT_SETTINGS.items())
    db.execute('''CREATE TABLE erp_customers (
        id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT, phone_norm TEXT UNIQUE, notes TEXT, preferences TEXT,
        created REAL NOT NULL, updated REAL NOT NULL, anonymized INTEGER NOT NULL DEFAULT 0, anonymized_at REAL)''')
    db.execute('CREATE INDEX erp_customers_name ON erp_customers(name)')
    db.execute('''CREATE TABLE erp_consents (
        id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES erp_customers(id), purpose TEXT NOT NULL CHECK(purpose IN ('reservation_messages','data_storage')),
        granted INTEGER NOT NULL CHECK(granted IN (0,1)), source TEXT NOT NULL, note TEXT, recorded_by INTEGER REFERENCES users(id), at REAL NOT NULL)''')
    db.execute('''CREATE TABLE erp_reservation_slots (
        id INTEGER PRIMARY KEY, weekday INTEGER CHECK(weekday BETWEEN 0 AND 6), date TEXT, time TEXT NOT NULL,
        capacity INTEGER NOT NULL CHECK(capacity BETWEEN 1 AND 500), active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
        CHECK((weekday IS NULL) <> (date IS NULL)))''')
    db.execute('CREATE UNIQUE INDEX erp_slots_weekday ON erp_reservation_slots(weekday,time) WHERE weekday IS NOT NULL')
    db.execute('CREATE UNIQUE INDEX erp_slots_date ON erp_reservation_slots(date,time) WHERE date IS NOT NULL')
    db.executemany('INSERT INTO erp_reservation_slots(weekday,time,capacity) VALUES(?,?,10)', [(4, '20:30'), (5, '13:00'), (5, '20:30')])   # viernes 20:30; sábado 13:00 y 20:30
    db.execute('''CREATE TABLE erp_reservations (
        id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES erp_customers(id), customer_name TEXT NOT NULL, phone TEXT,
        date TEXT NOT NULL, time TEXT NOT NULL, starts_at REAL NOT NULL, party INTEGER NOT NULL CHECK(party BETWEEN 1 AND 100), notes TEXT,
        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','confirmed','cancelled','no_response','arrived','no_show')),
        version INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL, created_by INTEGER REFERENCES users(id), updated REAL NOT NULL)''')
    db.execute('CREATE INDEX erp_reservations_day ON erp_reservations(date,time,status)')
    db.execute('''CREATE TABLE erp_reservation_history (
        id INTEGER PRIMARY KEY, reservation_id INTEGER NOT NULL REFERENCES erp_reservations(id), at REAL NOT NULL,
        actor_id INTEGER REFERENCES users(id), action TEXT NOT NULL, detail TEXT)''')
    db.execute('''CREATE TABLE erp_message_outbox (
        id INTEGER PRIMARY KEY, reservation_id INTEGER NOT NULL REFERENCES erp_reservations(id), kind TEXT NOT NULL DEFAULT 'reminder_d1',
        dedupe_key TEXT NOT NULL UNIQUE, channel TEXT NOT NULL, to_phone TEXT, body TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','sending','sent','failed','blocked','confirmed','cancelled','no_response')),
        attempts INTEGER NOT NULL DEFAULT 0, error TEXT, provider_ref TEXT, scheduled_for REAL NOT NULL, sent_at REAL, reply_at REAL, reply_text TEXT,
        sending_since REAL, created REAL NOT NULL)''')
    db.execute('CREATE INDEX erp_outbox_status ON erp_message_outbox(status,scheduled_for)')
    db.execute("UPDATE erp_meta SET value='20' WHERE key='version'")


# ---------------------------------------------------------------- utilidades
def setting(db, key):
    row = db.execute('SELECT value FROM erp_settings WHERE key=?', (key,)).fetchone()
    return row['value'] if row else DEFAULT_SETTINGS[key]


def can_manage(db):
    if g.actor['role'] == 'admin':
        return True
    return bool(db.execute("SELECT 1 FROM erp_permissions WHERE user_id=? AND permission IN ('manager','reservations')", (g.actor['id'],)).fetchone())


def need_staff(db):
    from server import RequestError
    if not can_manage(db):
        raise RequestError('Sin permiso de reservas y agenda. Pídelo a administración.', 403)


def normalize_phone(raw):
    from server import RequestError
    digits = re.sub(r'[\s.\-()]', '', str(raw or ''))
    if digits.startswith('00'):
        digits = '+' + digits[2:]
    if re.fullmatch(r'\d{9}', digits):
        digits = '+34' + digits
    if not re.fullmatch(r'\+\d{9,15}', digits):
        raise RequestError('Teléfono: 9 cifras o formato internacional (+34...)')
    return digits


def mask(phone, allowed):
    return phone if allowed or not phone else '•••••' + phone[-3:]


def parse_when(date, time_text):
    from server import RequestError
    if not isinstance(date, str) or not isinstance(time_text, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date) or not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', time_text):
        raise RequestError('Fecha (AAAA-MM-DD) y hora (HH:MM) obligatorias')
    try:
        day = datetime.date.fromisoformat(date)
    except ValueError as exc:
        raise RequestError('Fecha inválida') from exc
    hour, minute = map(int, time_text.split(':'))
    return day, time.mktime(datetime.datetime(day.year, day.month, day.day, hour, minute).timetuple())


def history(db, reservation_id, action, detail=None):
    db.execute('INSERT INTO erp_reservation_history(reservation_id,at,actor_id,action,detail) VALUES(?,?,?,?,?)',
               (reservation_id, time.time(), g.actor['id'] if hasattr(g, 'actor') else None, action, json.dumps(detail, ensure_ascii=False) if detail is not None else None))


def find_or_create_customer(db, name, phone):
    """Evita duplicados por teléfono. No modifica los datos del cliente existente."""
    norm = normalize_phone(phone)
    row = db.execute('SELECT id FROM erp_customers WHERE phone_norm=?', (norm,)).fetchone()
    if row:
        return row['id']
    now = time.time()
    customer_id = db.execute('INSERT INTO erp_customers(name,phone,phone_norm,created,updated) VALUES(?,?,?,?,?)', (name, norm, norm, now, now)).lastrowid
    return customer_id


def get_customer(db, customer_id):
    from server import RequestError, integer
    integer(customer_id, 'Cliente', 1)
    row = db.execute('SELECT * FROM erp_customers WHERE id=? AND anonymized=0', (customer_id,)).fetchone()
    if not row:
        raise RequestError('Cliente no encontrado', 404)
    return row


def consent_state(db, customer_id, purpose):
    row = db.execute('SELECT granted FROM erp_consents WHERE customer_id=? AND purpose=? ORDER BY id DESC LIMIT 1', (customer_id, purpose)).fetchone()
    return bool(row and row['granted'])


# ---------------------------------------------------------------- franjas y capacidad
def slot_for(db, date, time_text):
    day = datetime.date.fromisoformat(date)
    return (db.execute('SELECT * FROM erp_reservation_slots WHERE date=? AND time=? AND active=1', (date, time_text)).fetchone()
            or db.execute('SELECT * FROM erp_reservation_slots WHERE weekday=? AND time=? AND active=1', (day.weekday(), time_text)).fetchone())


def used(db, date, time_text, exclude=None):
    return db.execute(f"SELECT COUNT(*) FROM erp_reservations WHERE date=? AND time=? AND status IN ({','.join('?' for _ in LIVE_STATUSES)}) AND id<>?",
                      (date, time_text, *LIVE_STATUSES, exclude or 0)).fetchone()[0]


def check_capacity(db, date, time_text, exclude=None, override=False):
    """Devuelve la nota de aviso si la franja no está configurada; rechaza si está llena."""
    from server import RequestError
    slot = slot_for(db, date, time_text)
    if slot is None:
        return 'Hora fuera de las franjas configuradas: no hay control de capacidad.'
    if used(db, date, time_text, exclude) >= slot['capacity']:
        if not override:
            error = RequestError(f'Franja completa ({slot["capacity"]} reservas). Un encargado puede forzarla.', 409)
            error.code = 'slot_full'
            raise error
        require_manager_for_override(db)
        return f'Capacidad superada por decisión de {g.actor["username"]}.'
    return None


def require_manager_for_override(db):
    from erp import require_manager
    require_manager(db)


# ---------------------------------------------------------------- recordatorios
def reminder_body(db, r):
    day = datetime.date.fromisoformat(r['date'])
    names = ('lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo')
    return ('%s: recordatorio de su reserva el %s %s a las %s para %d persona%s. Responda 1 para CONFIRMAR o 2 para CANCELAR.' %
            (setting(db, 'business_name'), names[day.weekday()], day.strftime('%d/%m'), r['time'], r['party'], '' if r['party'] == 1 else 's'))


def plan_reminder(db, reservation_id):
    """Crea (una sola vez por reserva y hora) el recordatorio de un día antes; se llama al crear o mover."""
    r = db.execute('SELECT * FROM erp_reservations WHERE id=?', (reservation_id,)).fetchone()
    if r['status'] not in ('pending', 'confirmed') or setting(db, 'reminders_enabled') != '1':
        return None
    now = time.time()
    if r['starts_at'] - now < 2 * 3600:
        return None
    scheduled = max(now, r['starts_at'] - float(setting(db, 'reminder_hours_before')) * 3600)
    key = f'reminder_d1:{reservation_id}:{r["date"]}:{r["time"]}'
    cursor = db.execute('''INSERT OR IGNORE INTO erp_message_outbox(reservation_id,dedupe_key,channel,to_phone,body,scheduled_for,created) VALUES(?,?,?,?,?,?,?)''',
                        (reservation_id, key, setting(db, 'reminder_channel'), r['phone'], reminder_body(db, r), scheduled, now))
    return cursor.lastrowid if cursor.rowcount else None


def cancel_pending_messages(db, reservation_id, keep_key=None):
    db.execute("UPDATE erp_message_outbox SET status='cancelled' WHERE reservation_id=? AND status IN ('pending','failed','blocked') AND dedupe_key<>?", (reservation_id, keep_key or ''))


class SimulatedProvider:
    """Proveedor de pruebas: no sale a Internet. Los proveedores reales no están implementados."""
    name = 'simulator'

    def send(self, channel, to_phone, body, ref, mode):
        if mode == 'fail':
            raise RuntimeError('fallo simulado del proveedor')
        return 'sim-%s' % ref


def provider(db):
    from server import RequestError
    if setting(db, 'provider') != 'simulator':
        raise RuntimeError('proveedor no configurado: solo existe el simulador (ver RECORDATORIOS_RESERVAS.md)')
    return SimulatedProvider()


def process_reminders(now=None):
    """Ciclo persistente: envía lo vencido, bloquea lo que no tiene consentimiento, marca sin respuesta."""
    from server import conn, LOCK
    now = time.time() if now is None else now
    done = 0
    with LOCK, conn() as db:
        db.execute('BEGIN IMMEDIATE')
        # Un envío interrumpido (corte) no se reenvía solo: podría duplicar el mensaje.
        db.execute("UPDATE erp_message_outbox SET status='failed',error='Envío interrumpido: estado incierto, revisar a mano' WHERE status='sending' AND sending_since<=?", (now - 300,))
        rows = db.execute("SELECT * FROM erp_message_outbox WHERE status='pending' AND scheduled_for<=? ORDER BY id", (now,)).fetchall()
    for row in rows:
        with LOCK, conn() as db:
            db.execute('BEGIN IMMEDIATE')
            m = db.execute("SELECT * FROM erp_message_outbox WHERE id=? AND status='pending'", (row['id'],)).fetchone()
            if not m:
                continue
            r = db.execute('SELECT * FROM erp_reservations WHERE id=?', (m['reservation_id'],)).fetchone()
            customer = r['customer_id']
            if r['status'] not in ('pending', 'confirmed') or r['starts_at'] < now:
                db.execute("UPDATE erp_message_outbox SET status='cancelled',error='La reserva ya no necesita recordatorio' WHERE id=?", (m['id'],))
                continue
            if not r['phone'] or customer is None or not consent_state(db, customer, 'reservation_messages'):
                db.execute("UPDATE erp_message_outbox SET status='blocked',error=? WHERE id=?",
                           ('Sin teléfono' if not r['phone'] else 'Sin consentimiento para mensajes: confirmar por teléfono', m['id']))
                continue
            db.execute("UPDATE erp_message_outbox SET status='sending',attempts=attempts+1,sending_since=? WHERE id=?", (now, m['id']))
            mode, prov = setting(db, 'simulator_mode'), None
            try:
                prov = provider(db)
            except RuntimeError as exc:
                error = str(exc)
        try:
            if prov is None:
                raise RuntimeError(error)
            ref = prov.send(m['channel'], m['to_phone'], m['body'], m['id'], mode)
            status, err = 'sent', None
        except RuntimeError as exc:
            ref, status, err = None, 'failed', str(exc)
        with LOCK, conn() as db:
            attempts = m['attempts'] + 1
            if status == 'failed' and attempts < 3 and 'proveedor no configurado' not in (err or ''):
                db.execute("UPDATE erp_message_outbox SET status='pending',error=?,scheduled_for=?,sending_since=NULL WHERE id=?", (err, now + 60 * attempts, m['id']))
            else:
                db.execute('UPDATE erp_message_outbox SET status=?,error=?,provider_ref=?,sent_at=?,sending_since=NULL WHERE id=?',
                           (status, err, ref, now if status == 'sent' else None, m['id']))
            db.execute("UPDATE app_meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")
        done += 1
    # Sin respuesta: recordatorio enviado, reserva sin confirmar y ya cerca de la hora.
    with LOCK, conn() as db:
        db.execute('BEGIN IMMEDIATE')
        hours = float(setting(db, 'no_reply_hours'))
        for m in db.execute("SELECT m.id,m.reservation_id FROM erp_message_outbox m JOIN erp_reservations r ON r.id=m.reservation_id "
                            "WHERE m.status='sent' AND r.status='pending' AND r.starts_at-?<=? AND r.starts_at>?", (hours * 3600, now, now)).fetchall():
            db.execute("UPDATE erp_message_outbox SET status='no_response' WHERE id=?", (m['id'],))
            db.execute("UPDATE erp_reservations SET status='no_response',version=version+1,updated=? WHERE id=?", (now, m['reservation_id']))
            db.execute('INSERT INTO erp_reservation_history(reservation_id,at,actor_id,action,detail) VALUES(?,?,NULL,?,?)', (m['reservation_id'], now, 'no_response', '{"auto":true}'))
            done += 1
        if done:
            db.execute("UPDATE app_meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")
    return done


# ---------------------------------------------------------------- reservas
def present(db, r, allowed):
    row = dict(r)
    row['phone'] = mask(row['phone'], allowed)
    message = db.execute('SELECT id,status,channel,sent_at,reply_at,reply_text,error,scheduled_for FROM erp_message_outbox WHERE reservation_id=? ORDER BY id DESC LIMIT 1', (r['id'],)).fetchone()
    row['reminder'] = dict(message) if message else None
    return row


def reservation_input(db, data, partial=False):
    from server import RequestError, integer
    out = {}
    if 'customer_id' in data and data['customer_id'] is not None:
        c = get_customer(db, data['customer_id'])
        out.update(customer_id=c['id'], customer_name=c['name'], phone=c['phone_norm'])
    if 'customer_name' in data:
        out['customer_name'] = text(data['customer_name'], 'Nombre', 60)
    if 'phone' in data and data['phone']:
        out['phone'] = normalize_phone(data['phone'])
    if 'party' in data:
        out['party'] = integer(data['party'], 'Personas', 1, 100)
    if 'notes' in data:
        out['notes'] = text(data['notes'], 'Observaciones', 300) if data['notes'] else None
    if not partial and ('customer_name' not in out or 'party' not in out):
        raise RequestError('Faltan cliente o número de personas')
    return out


@blueprint.get('/reservations')
def list_reservations():
    from server import conn, RequestError
    start = request.args.get('from') or datetime.date.today().isoformat()
    end = request.args.get('to') or start
    for value in (start, end):
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
            raise RequestError('Fechas AAAA-MM-DD')
    with conn() as db:
        allowed = can_manage(db)
        rows = db.execute('SELECT * FROM erp_reservations WHERE date>=? AND date<=? ORDER BY date,time,id', (start, end)).fetchall()
        slots = []
        day = datetime.date.fromisoformat(start)
        while day <= datetime.date.fromisoformat(end) and (day - datetime.date.fromisoformat(start)).days < 62:
            for slot in db.execute('SELECT * FROM erp_reservation_slots WHERE active=1 AND (date=? OR weekday=?) ORDER BY time', (day.isoformat(), day.weekday())):
                slots.append({'date': day.isoformat(), 'time': slot['time'], 'capacity': slot['capacity'], 'used': used(db, day.isoformat(), slot['time'])})
            day += datetime.timedelta(days=1)
        return jsonify(reservations=[present(db, r, allowed) for r in rows], slots=slots, can_edit=allowed)


@blueprint.get('/reservations/upcoming')
def upcoming():
    from server import conn
    now = time.time()
    with conn() as db:
        allowed = can_manage(db)
        rows = db.execute("SELECT * FROM erp_reservations WHERE starts_at>=? AND status NOT IN ('cancelled','no_show') ORDER BY starts_at LIMIT 100", (now - 3600,)).fetchall()
        return jsonify(reservations=[present(db, r, allowed) for r in rows], can_edit=allowed)


@blueprint.get('/reservations/<int:reservation_id>')
def get_reservation(reservation_id):
    from server import conn, RequestError
    with conn() as db:
        r = db.execute('SELECT * FROM erp_reservations WHERE id=?', (reservation_id,)).fetchone()
        if not r:
            raise RequestError('Reserva no encontrada', 404)
        trail = [dict(h) for h in db.execute('''SELECT h.at,h.action,h.detail,u.username AS actor FROM erp_reservation_history h
                                                LEFT JOIN users u ON u.id=h.actor_id WHERE h.reservation_id=? ORDER BY h.id''', (reservation_id,))]
        messages = [dict(m) for m in db.execute('SELECT id,kind,channel,status,sent_at,reply_at,reply_text,error,scheduled_for FROM erp_message_outbox WHERE reservation_id=? ORDER BY id', (reservation_id,))]
        return jsonify(reservation=present(db, r, can_manage(db)), history=trail, messages=messages)


@blueprint.post('/reservations')
def create_reservation():
    from server import RequestError, event, boolean

    def build(db, data):
        need_staff(db)
        if set(data) - {'customer_id', 'customer_name', 'phone', 'date', 'time', 'party', 'notes', 'status', 'override', 'consent_messages', 'consent_source', 'save_customer'}:
            raise RequestError('Campos de reserva inválidos')
        fields = reservation_input(db, data)
        day, starts = parse_when(data.get('date'), data.get('time'))
        if starts < time.time() - 3600:
            raise RequestError('La reserva es anterior a ahora')
        status = data.get('status', 'pending')
        if status not in ('pending', 'confirmed'):
            raise RequestError('Una reserva nueva es pendiente o confirmada')
        warning = check_capacity(db, data['date'], data['time'], override=boolean(data.get('override', False), 'override'))
        # La ficha permanente solo se crea si se pide expresamente o si el cliente consiente los mensajes
        # (el consentimiento cuelga de la ficha). Un teléfono suelto en la reserva no crea ficha.
        if data.get('save_customer') not in (None, True):
            raise RequestError('save_customer debe ser true o no indicarse')
        if fields.get('phone') and fields.get('customer_id') is None and (data.get('save_customer') or data.get('consent_messages') is True):
            fields['customer_id'] = find_or_create_customer(db, fields['customer_name'], fields['phone'])
        if data.get('consent_messages') is True:
            if not fields.get('customer_id'):
                raise RequestError('Para registrar el consentimiento hace falta un teléfono')
            source = data.get('consent_source', 'phone')
            if source not in ('verbal', 'phone', 'in_person', 'written'):
                raise RequestError('Origen del consentimiento inválido')
            db.execute('INSERT INTO erp_consents(customer_id,purpose,granted,source,note,recorded_by,at) VALUES(?,?,?,?,?,?,?)',
                       (fields['customer_id'], 'reservation_messages', 1, source, 'Al crear la reserva', g.actor['id'], time.time()))
        now = time.time()
        reservation_id = db.execute('''INSERT INTO erp_reservations(customer_id,customer_name,phone,date,time,starts_at,party,notes,status,created,created_by,updated)
                                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
                                    (fields.get('customer_id'), fields['customer_name'], fields.get('phone'), data['date'], data['time'], starts,
                                     fields['party'], fields.get('notes'), status, now, g.actor['id'], now)).lastrowid
        history(db, reservation_id, 'created', {'date': data['date'], 'time': data['time'], 'party': fields['party'], 'status': status, 'warning': warning})
        plan_reminder(db, reservation_id)
        event(db, 'reservation_created', {'reservation': reservation_id, 'date': data['date'], 'time': data['time']})
        return {'ok': True, 'id': reservation_id, 'warning': warning}
    return jsonify(write(build, manager=False))


@blueprint.post('/reservations/<int:reservation_id>')
def modify_reservation(reservation_id):
    from server import RequestError, event, boolean

    def build(db, data):
        need_staff(db)
        if set(data) - {'version', 'customer_name', 'phone', 'date', 'time', 'party', 'notes', 'override'} or 'version' not in data:
            raise RequestError('Campos de modificación inválidos')
        r = db.execute('SELECT * FROM erp_reservations WHERE id=?', (reservation_id,)).fetchone()
        if not r:
            raise RequestError('Reserva no encontrada', 404)
        if r['version'] != data['version']:
            raise RequestError('La reserva ha cambiado en otro dispositivo. Actualiza antes de continuar.', 409)
        if r['status'] in ('cancelled', 'arrived', 'no_show'):
            raise RequestError('La reserva ya está cerrada', 409)
        fields = reservation_input(db, data, partial=True)
        date, time_text = data.get('date', r['date']), data.get('time', r['time'])
        _, starts = parse_when(date, time_text)
        warning = None
        if (date, time_text) != (r['date'], r['time']):
            warning = check_capacity(db, date, time_text, exclude=reservation_id, override=boolean(data.get('override', False), 'override'))
        changes = {k: v for k, v in {**fields, 'date': date, 'time': time_text, 'starts_at': starts}.items() if r[k] != v}
        if not changes:
            raise RequestError('Nada que modificar')
        db.execute('UPDATE erp_reservations SET %s,version=version+1,updated=? WHERE id=?' % ','.join(f'{k}=?' for k in changes), (*changes.values(), time.time(), reservation_id))
        history(db, reservation_id, 'modified', {k: [r[k], v] for k, v in changes.items() if k != 'starts_at'})
        if {'date', 'time', 'phone', 'party'} & set(changes):
            fresh = db.execute('SELECT * FROM erp_reservations WHERE id=?', (reservation_id,)).fetchone()
            key = f'reminder_d1:{reservation_id}:{fresh["date"]}:{fresh["time"]}'
            cancel_pending_messages(db, reservation_id, keep_key=key)
            if fresh['status'] == 'no_response':
                db.execute("UPDATE erp_reservations SET status='pending' WHERE id=?", (reservation_id,))
            if {'date', 'time'} & set(changes):
                plan_reminder(db, reservation_id)     # nueva hora = nuevo recordatorio (clave distinta)
        event(db, 'reservation_modified', {'reservation': reservation_id, 'fields': sorted(changes)})
        return {'ok': True, 'warning': warning}
    return jsonify(write(build, manager=False))


@blueprint.post('/reservations/<int:reservation_id>/status')
def reservation_status(reservation_id):
    from server import RequestError, event, boolean

    def build(db, data):
        need_staff(db)
        if set(data) - {'version', 'status', 'reason', 'override'} or not {'version', 'status'} <= set(data):
            raise RequestError('Datos de estado inválidos')
        r = db.execute('SELECT * FROM erp_reservations WHERE id=?', (reservation_id,)).fetchone()
        if not r:
            raise RequestError('Reserva no encontrada', 404)
        if r['version'] != data['version']:
            raise RequestError('La reserva ha cambiado en otro dispositivo. Actualiza antes de continuar.', 409)
        new = data['status']
        if new not in TRANSITIONS.get(r['status'], ()):
            raise RequestError(f'No se puede pasar de «{r["status"]}» a «{new}»', 409)
        reason = text(data['reason'], 'Motivo', 300) if data.get('reason') else None
        if new == 'cancelled' and not reason:
            raise RequestError('Indica el motivo de la cancelación')
        if r['status'] in ('cancelled', 'no_show') and new == 'pending':
            check_capacity(db, r['date'], r['time'], exclude=reservation_id, override=boolean(data.get('override', False), 'override'))
        db.execute('UPDATE erp_reservations SET status=?,version=version+1,updated=? WHERE id=?', (new, time.time(), reservation_id))
        history(db, reservation_id, 'status', {'from': r['status'], 'to': new, 'reason': reason})
        if new in ('cancelled', 'arrived', 'no_show'):
            cancel_pending_messages(db, reservation_id)
        event(db, 'reservation_status', {'reservation': reservation_id, 'from': r['status'], 'to': new})
        return {'ok': True, 'status': new}
    return jsonify(write(build, manager=False))


# ---------------------------------------------------------------- respuesta del cliente (simulada)
@blueprint.post('/messaging/simulate-reply')
def simulate_reply():
    """Simula la respuesta de un cliente al recordatorio (1 confirmar, 2 cancelar).

    Con un proveedor real esta lógica la dispararía un webhook firmado; ese webhook NO existe todavía."""
    from server import RequestError, event

    def build(db, data):
        need_staff(db)
        if set(data) != {'reservation_id', 'text'} or data['text'].strip() not in ('1', '2', 'SI', 'SÍ', 'NO'):
            raise RequestError('Respuesta simulada inválida (1/2)')
        m = db.execute("SELECT * FROM erp_message_outbox WHERE reservation_id=? AND status IN ('sent','no_response') ORDER BY id DESC LIMIT 1", (data['reservation_id'],)).fetchone()
        if not m:
            raise RequestError('No hay un recordatorio enviado al que responder', 409)
        r = db.execute('SELECT * FROM erp_reservations WHERE id=?', (data['reservation_id'],)).fetchone()
        if r['status'] in ('cancelled', 'arrived', 'no_show'):
            raise RequestError('La reserva ya está cerrada', 409)
        confirm = data['text'].strip() in ('1', 'SI', 'SÍ')
        new = 'confirmed' if confirm else 'cancelled'
        now = time.time()
        db.execute('UPDATE erp_message_outbox SET status=?,reply_at=?,reply_text=? WHERE id=?', ('confirmed' if confirm else 'cancelled', now, data['text'].strip(), m['id']))
        db.execute('UPDATE erp_reservations SET status=?,version=version+1,updated=? WHERE id=?', (new, now, r['id']))
        history(db, r['id'], 'customer_reply', {'text': data['text'].strip(), 'to': new, 'simulated': True})
        event(db, 'reservation_reply', {'reservation': r['id'], 'to': new, 'simulated': True})
        return {'ok': True, 'status': new}
    return jsonify(write(build, manager=False))


@blueprint.get('/crm/pending-confirmations')
def pending_confirmations():
    """Reservas que requieren acción humana: sin respuesta, mensaje fallido o bloqueado, aún por confirmar."""
    from server import conn
    now = time.time()
    with conn() as db:
        allowed = can_manage(db)
        rows = db.execute("""SELECT r.* FROM erp_reservations r WHERE r.starts_at>=? AND r.status IN ('pending','no_response') ORDER BY r.starts_at""", (now - 3600,)).fetchall()
        return jsonify(reservations=[present(db, r, allowed) for r in rows], can_edit=allowed)


@blueprint.get('/crm/outbox')
def outbox():
    from server import conn
    with conn() as db:
        need_staff(db)
        rows = [dict(r) for r in db.execute('''SELECT m.id,m.reservation_id,m.channel,m.status,m.attempts,m.error,m.scheduled_for,m.sent_at,m.reply_at,m.reply_text,m.body,r.customer_name,r.date,r.time
                                              FROM erp_message_outbox m JOIN erp_reservations r ON r.id=m.reservation_id ORDER BY m.id DESC LIMIT 100''')]
        counts = {r['status']: r['n'] for r in db.execute('SELECT status,COUNT(*) n FROM erp_message_outbox GROUP BY status')}
    return jsonify(messages=rows, counts=counts, provider='simulator', real_messages=False)


# ---------------------------------------------------------------- franjas y ajustes
@blueprint.get('/reservations/slots')
def slots():
    from server import conn
    with conn() as db:
        return jsonify(slots=[dict(r) for r in db.execute('SELECT * FROM erp_reservation_slots ORDER BY COALESCE(weekday,7),date,time')], default_capacity=int(setting(db, 'default_capacity')))


@blueprint.post('/reservations/slots')
@blueprint.post('/reservations/slots/<int:slot_id>')
def save_slot(slot_id=None):
    from server import RequestError, event, integer, boolean

    def build(db, data):
        from erp import require_manager
        require_manager(db)
        if set(data) - {'weekday', 'date', 'time', 'capacity', 'active'}:
            raise RequestError('Campos de franja inválidos')
        if slot_id is not None:
            row = db.execute('SELECT * FROM erp_reservation_slots WHERE id=?', (slot_id,)).fetchone()
            if not row:
                raise RequestError('Franja no encontrada', 404)
            changes = {}
            if 'capacity' in data:
                changes['capacity'] = integer(data['capacity'], 'Capacidad', 1, 500)
            if 'active' in data:
                changes['active'] = int(boolean(data['active'], 'Activa'))
            if not changes:
                raise RequestError('Nada que modificar')
            db.execute('UPDATE erp_reservation_slots SET %s WHERE id=?' % ','.join(f'{k}=?' for k in changes), (*changes.values(), slot_id))
            event(db, 'reservation_slot_changed', {'slot': slot_id, **changes})
            return {'ok': True, 'id': slot_id}
        if (data.get('weekday') is None) == (data.get('date') is None):
            raise RequestError('Indica día de la semana (0=lunes) o una fecha concreta')
        if not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', str(data.get('time', ''))):
            raise RequestError('Hora HH:MM')
        capacity = integer(data.get('capacity', int(setting(db, 'default_capacity'))), 'Capacidad', 1, 500)
        if data.get('date') is not None:
            parse_when(data['date'], data['time'])
        else:
            integer(data['weekday'], 'Día', 0, 6)
        try:
            new_id = db.execute('INSERT INTO erp_reservation_slots(weekday,date,time,capacity) VALUES(?,?,?,?)', (data.get('weekday'), data.get('date'), data['time'], capacity)).lastrowid
        except Exception as exc:
            raise RequestError('Ya existe esa franja', 409) from exc
        event(db, 'reservation_slot_created', {'slot': new_id, **{k: data.get(k) for k in ('weekday', 'date', 'time')}, 'capacity': capacity})
        return {'ok': True, 'id': new_id}
    return jsonify(write(build, manager=False))


@blueprint.get('/crm/settings')
def get_settings():
    from server import conn
    with conn() as db:
        need_staff(db)
        return jsonify(settings={k: setting(db, k) for k in DEFAULT_SETTINGS}, real_messages=False,
                       note='Solo existe el proveedor simulador: no se envía ningún mensaje real.')


@blueprint.post('/crm/settings')
def save_settings():
    from server import RequestError, event
    checks = {'business_name': lambda v: text(v, 'Nombre', 60), 'default_capacity': lambda v: str(int(v)) if 1 <= int(v) <= 500 else 1 / 0,
              'reminders_enabled': lambda v: v if v in ('0', '1') else 1 / 0, 'reminder_channel': lambda v: v if v in ('whatsapp', 'sms') else 1 / 0,
              'provider': lambda v: v if v in ('simulator',) else 1 / 0, 'simulator_mode': lambda v: v if v in ('ok', 'fail') else 1 / 0,
              'retention_months': lambda v: str(int(v)) if 1 <= int(v) <= 120 else 1 / 0, 'no_reply_hours': lambda v: str(float(v)) if 0 <= float(v) <= 48 else 1 / 0,
              'takeaway_alert_sound': lambda v: v if v in ('0', '1') else 1 / 0, 'takeaway_alert_repeat': lambda v: str(int(v)) if 0 <= int(v) <= 10 else 1 / 0,
              'orphan_data_days': lambda v: str(int(v)) if 1 <= int(v) <= 365 else 1 / 0,
              'reminder_hours_before': lambda v: str(float(v)) if 1 <= float(v) <= 72 else 1 / 0}

    def build(db, data):
        from erp import require_manager
        require_manager(db)
        if not data or set(data) - set(checks):
            raise RequestError('Ajustes inválidos')
        clean = {}
        for key, value in data.items():
            try:
                clean[key] = checks[key](str(value))
            except (ValueError, ZeroDivisionError, RequestError) as exc:
                raise RequestError(f'Ajuste «{key}» inválido') from exc
        for key, value in clean.items():
            db.execute('INSERT INTO erp_settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (key, value))
        event(db, 'crm_settings_changed', clean)
        return {'ok': True}
    return jsonify(write(build, manager=False))


@blueprint.post('/permissions/reservations')
def set_reservations_permission():
    from server import RequestError, event, integer, boolean
    if g.actor['role'] != 'admin':
        raise RequestError('Solo administración concede permisos', 403)

    def build(db, data):
        if set(data) != {'user_id', 'enabled'}:
            raise RequestError('Permiso inválido')
        integer(data['user_id'], 'Usuario', 1)
        user = db.execute("SELECT id,username FROM users WHERE id=? AND role='waiter' AND enabled=1", (data['user_id'],)).fetchone()
        if not user:
            raise RequestError('Camarero no disponible', 404)
        if boolean(data['enabled'], 'enabled'):
            db.execute("INSERT OR IGNORE INTO erp_permissions VALUES(?,'reservations')", (user['id'],))
        else:
            db.execute("DELETE FROM erp_permissions WHERE user_id=? AND permission='reservations'", (user['id'],))
        event(db, 'erp_reservations_permission', {'user_id': user['id'], 'username': user['username'], 'enabled': data['enabled']})
        return {'ok': True}
    return jsonify(write(build, manager=False))


# ---------------------------------------------------------------- agenda de clientes
def stats(db, customer_id):
    visits = db.execute("SELECT COUNT(*) FROM erp_reservations WHERE customer_id=? AND status='arrived'", (customer_id,)).fetchone()[0]
    absences = db.execute("SELECT COUNT(*) FROM erp_reservations WHERE customer_id=? AND status='no_show'", (customer_id,)).fetchone()[0]
    orders = db.execute("SELECT COUNT(*) FROM erp_takeaways WHERE customer_id=? AND status='delivered'", (customer_id,)).fetchone()[0]
    missed = db.execute("SELECT COUNT(*) FROM erp_takeaways WHERE customer_id=? AND status='no_show'", (customer_id,)).fetchone()[0]
    last = db.execute('''SELECT MAX(t) FROM (SELECT MAX(starts_at) t FROM erp_reservations WHERE customer_id=? AND status='arrived'
                         UNION ALL SELECT MAX(delivered_at) FROM erp_takeaways WHERE customer_id=? AND status='delivered')''', (customer_id, customer_id)).fetchone()[0]
    return {'visits': visits, 'absences': absences + missed, 'takeaway_orders': orders, 'last_visit': last}


def customer_row(db, c, allowed):
    row = {k: c[k] for k in ('id', 'name', 'notes', 'preferences', 'created', 'updated')}
    row['phone'] = mask(c['phone'], allowed)
    row.update(stats(db, c['id']))
    row['consent_messages'] = consent_state(db, c['id'], 'reservation_messages')
    if not allowed:
        row['notes'] = row['preferences'] = None
    return row


@blueprint.get('/customers')
def search_customers():
    from server import conn
    q = (request.args.get('q') or '').strip()
    with conn() as db:
        allowed = can_manage(db)
        if len(q) < 2 and not allowed:
            return jsonify(customers=[], can_edit=allowed)
        like = '%' + q.replace('%', '').replace('_', '') + '%'
        digits = re.sub(r'\D', '', q)
        rows = db.execute('''SELECT * FROM erp_customers WHERE anonymized=0 AND (name LIKE ? OR (?<>'' AND phone_norm LIKE ?)) ORDER BY name LIMIT 50''',
                          (like, digits, '%' + digits + '%')).fetchall()
        return jsonify(customers=[customer_row(db, c, allowed) for c in rows], can_edit=allowed)


@blueprint.get('/customers/<int:customer_id>')
def customer_detail(customer_id):
    from server import conn
    with conn() as db:
        need_staff(db)
        c = get_customer(db, customer_id)
        row = customer_row(db, c, True)
        row['reservations'] = [dict(r) for r in db.execute('SELECT id,date,time,party,status FROM erp_reservations WHERE customer_id=? ORDER BY starts_at DESC LIMIT 50', (customer_id,))]
        row['takeaways'] = [dict(r) for r in db.execute('SELECT id,code,pickup_at,status,estimate_cents FROM erp_takeaways WHERE customer_id=? ORDER BY id DESC LIMIT 50', (customer_id,))]
        row['consents'] = [dict(r) for r in db.execute('''SELECT k.purpose,k.granted,k.source,k.note,k.at,u.username AS actor FROM erp_consents k LEFT JOIN users u ON u.id=k.recorded_by
                                                         WHERE k.customer_id=? ORDER BY k.id DESC''', (customer_id,))]
        return jsonify(customer=row)


@blueprint.post('/customers')
def create_customer():
    from server import RequestError, event

    def build(db, data):
        need_staff(db)
        if set(data) - {'name', 'phone', 'notes', 'preferences'} or not data.get('name'):
            raise RequestError('Campos de cliente inválidos')
        name = text(data['name'], 'Nombre', 60)
        phone = normalize_phone(data['phone']) if data.get('phone') else None
        if phone:
            existing = db.execute('SELECT id,name FROM erp_customers WHERE phone_norm=?', (phone,)).fetchone()
            if existing:
                error = RequestError(f'Ya existe un cliente con ese teléfono: {existing["name"]}', 409)
                error.code = 'duplicate'
                raise error
        now = time.time()
        notes = text(data['notes'], 'Observaciones', 500) if data.get('notes') else None
        prefs = text(data['preferences'], 'Preferencias', 500) if data.get('preferences') else None
        customer_id = db.execute('INSERT INTO erp_customers(name,phone,phone_norm,notes,preferences,created,updated) VALUES(?,?,?,?,?,?,?)', (name, phone, phone, notes, prefs, now, now)).lastrowid
        event(db, 'customer_created', {'customer': customer_id})
        return {'ok': True, 'id': customer_id}
    result = write(build, manager=False)
    return jsonify(result)


@blueprint.post('/customers/<int:customer_id>')
def edit_customer(customer_id):
    from server import RequestError, event

    def build(db, data):
        need_staff(db)
        if set(data) - {'name', 'phone', 'notes', 'preferences'} or not data:
            raise RequestError('Campos de cliente inválidos')
        c = get_customer(db, customer_id)
        changes = {}
        if 'name' in data:
            changes['name'] = text(data['name'], 'Nombre', 60)
        if 'phone' in data:
            phone = normalize_phone(data['phone']) if data['phone'] else None
            if phone and db.execute('SELECT 1 FROM erp_customers WHERE phone_norm=? AND id<>?', (phone, customer_id)).fetchone():
                raise RequestError('Ese teléfono ya pertenece a otro cliente', 409)
            changes.update(phone=phone, phone_norm=phone)
        for key, label in (('notes', 'Observaciones'), ('preferences', 'Preferencias')):
            if key in data:
                changes[key] = text(data[key], label, 500) if data[key] else None
        db.execute('UPDATE erp_customers SET %s,updated=? WHERE id=?' % ','.join(f'{k}=?' for k in changes), (*changes.values(), time.time(), customer_id))
        event(db, 'customer_edited', {'customer': customer_id, 'fields': sorted(changes)})
        return {'ok': True}
    return jsonify(write(build, manager=False))


@blueprint.post('/customers/<int:customer_id>/consent')
def record_consent(customer_id):
    from server import RequestError, event, boolean

    def build(db, data):
        need_staff(db)
        if set(data) - {'purpose', 'granted', 'source', 'note'} or not {'purpose', 'granted', 'source'} <= set(data):
            raise RequestError('Consentimiento inválido')
        if data['purpose'] not in PURPOSES or data['source'] not in ('verbal', 'phone', 'in_person', 'written'):
            raise RequestError('Finalidad u origen inválidos')
        c = get_customer(db, customer_id)
        if boolean(data['granted'], 'granted') and not c['phone_norm'] and data['purpose'] == 'reservation_messages':
            raise RequestError('El cliente necesita un teléfono para recibir mensajes')
        note = text(data['note'], 'Nota', 200) if data.get('note') else None
        db.execute('INSERT INTO erp_consents(customer_id,purpose,granted,source,note,recorded_by,at) VALUES(?,?,?,?,?,?,?)',
                   (customer_id, data['purpose'], int(data['granted']), data['source'], note, g.actor['id'], time.time()))
        if data['purpose'] == 'reservation_messages' and not data['granted']:
            db.execute("""UPDATE erp_message_outbox SET status='cancelled',error='El cliente retiró el consentimiento' WHERE status IN ('pending','failed','blocked')
                          AND reservation_id IN (SELECT id FROM erp_reservations WHERE customer_id=?)""", (customer_id,))
        event(db, 'customer_consent', {'customer': customer_id, 'purpose': data['purpose'], 'granted': data['granted'], 'source': data['source']})
        return {'ok': True}
    return jsonify(write(build, manager=False))


def anonymize(db, customer_id):
    """Supresión: se borran nombre, teléfono, notas y preferencias, también en reservas y pedidos; se
    conservan fechas, importes y estados (estadística sin datos personales)."""
    db.execute("""UPDATE erp_customers SET name='Cliente anonimizado',phone=NULL,phone_norm=NULL,notes=NULL,preferences=NULL,anonymized=1,anonymized_at=?,updated=? WHERE id=?""",
               (time.time(), time.time(), customer_id))
    db.execute("UPDATE erp_reservations SET customer_name='Cliente anonimizado',phone=NULL,notes=NULL WHERE customer_id=?", (customer_id,))
    db.execute("UPDATE erp_takeaways SET customer_name='Cliente anonimizado',phone=NULL,notes=NULL WHERE customer_id=?", (customer_id,))
    db.execute("UPDATE erp_message_outbox SET to_phone=NULL,body='[eliminado]',status=CASE WHEN status IN ('pending','failed','blocked','sending') THEN 'cancelled' ELSE status END WHERE reservation_id IN (SELECT id FROM erp_reservations WHERE customer_id=?)", (customer_id,))
    db.execute('UPDATE erp_consents SET note=NULL WHERE customer_id=?', (customer_id,))


@blueprint.post('/customers/<int:customer_id>/anonymize')
def anonymize_customer(customer_id):
    from server import RequestError, event

    def build(db, data):
        from erp import require_manager
        require_manager(db)
        if set(data) != {'reason'}:
            raise RequestError('Indica el motivo')
        reason = text(data['reason'], 'Motivo', 200)
        get_customer(db, customer_id)
        if db.execute("SELECT 1 FROM erp_takeaways WHERE customer_id=? AND status IN ('scheduled','preparing','ready','no_show')", (customer_id,)).fetchone():
            raise RequestError('Tiene pedidos para llevar abiertos o pendientes de pago', 409)
        if db.execute("SELECT 1 FROM erp_reservations WHERE customer_id=? AND status IN ('pending','confirmed','no_response') AND starts_at>?", (customer_id, time.time())).fetchone():
            raise RequestError('Tiene reservas futuras: cancélalas antes', 409)
        anonymize(db, customer_id)
        event(db, 'customer_anonymized', {'customer': customer_id, 'reason': reason})
        return {'ok': True}
    return jsonify(write(build, manager=False))


@blueprint.get('/customers/retention')
def retention():
    """Clientes sin actividad más allá del plazo de retención: candidatos a anonimizar (no se hace solo)."""
    from server import conn
    with conn() as db:
        from erp import require_manager
        require_manager(db)
        months = int(setting(db, 'retention_months'))
        limit = time.time() - months * 30.44 * 86400
        rows = []
        for c in db.execute('SELECT * FROM erp_customers WHERE anonymized=0').fetchall():
            last = db.execute('''SELECT MAX(t) FROM (SELECT MAX(starts_at) t FROM erp_reservations WHERE customer_id=? UNION ALL SELECT MAX(pickup_at) FROM erp_takeaways WHERE customer_id=?)''',
                              (c['id'], c['id'])).fetchone()[0] or c['created']
            if last < limit:
                rows.append({'id': c['id'], 'name': c['name'], 'last_activity': last})
    return jsonify(candidates=rows, retention_months=months)


def scrub_orphans(now=None):
    """Datos personales de pedidos y reservas SIN ficha de cliente: se borran pasados N días (30 por defecto)
    desde que el pedido o la reserva se cerraron. Con ficha, manda la retención de la agenda."""
    from server import conn, LOCK
    now = time.time() if now is None else now
    done = 0
    with LOCK, conn() as db:
        db.execute('BEGIN IMMEDIATE')
        limit = now - int(setting(db, 'orphan_data_days')) * 86400
        done += db.execute("""UPDATE erp_takeaways SET customer_name='Cliente (borrado)',phone=NULL,notes=NULL
                              WHERE customer_id IS NULL AND status IN ('delivered','cancelled') AND COALESCE(delivered_at,cancelled_at,pickup_at)<?
                              AND (phone IS NOT NULL OR notes IS NOT NULL OR customer_name<>'Cliente (borrado)')""", (limit,)).rowcount
        ids = [r[0] for r in db.execute("""SELECT id FROM erp_reservations WHERE customer_id IS NULL AND status IN ('arrived','no_show','cancelled') AND starts_at<?
                                           AND (phone IS NOT NULL OR notes IS NOT NULL OR customer_name<>'Cliente (borrado)')""", (limit,))]
        for rid in ids:
            db.execute("UPDATE erp_reservations SET customer_name='Cliente (borrado)',phone=NULL,notes=NULL WHERE id=?", (rid,))
            db.execute("UPDATE erp_message_outbox SET to_phone=NULL,body='[eliminado]' WHERE reservation_id=?", (rid,))
        done += len(ids)
        if done:
            db.execute("UPDATE app_meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")
    return done
