"""Documentos de venta (ticket, factura, rectificativa), caja (informe X, cierre Z, arqueo) y registro encadenado.

SIMULACIÓN: nada de esto tiene validez fiscal ni se envía a ninguna administración. Sirve para ensayar el
flujo de trabajo (como hace un TPV de hostelería) con datos ficticios y dejarlo listo para validar con la gestoría.
Los tipos de IVA siguen siendo una PROPUESTA hasta que se verifiquen: cada documento indica si todos sus
tipos están verificados.

Garantías de diseño
- Los documentos, los cierres y el registro de auditoría son INMUTABLES (disparadores de SQLite) y están
  ENCADENADOS con SHA-256: cada registro incluye la huella del anterior, así que cualquier alteración o borrado
  se detecta con /fiscal/verify.
- La numeración es correlativa y sin huecos por serie y año (T = tickets, F = facturas, R = rectificativas).
- Una factura nunca se edita: se corrige con una rectificativa que referencia la original.
- No se tocan cobros, devoluciones, IVA, reservas ni preparación: aquí solo se leen y se documentan.
"""
import csv
import hashlib
import html
import io
import json
import re
import time

from flask import Response, g, jsonify, request

from erp import blueprint, require_manager, totals
from erp_menu import text, write
from erp_vat import split_vat

GENESIS = '0' * 64
KINDS = {'ticket': 'T', 'invoice': 'F', 'rectificative': 'R'}
KIND_NAME = {'ticket': 'Ticket (factura simplificada)', 'invoice': 'Factura', 'rectificative': 'Factura rectificativa'}
SETTINGS = {'fiscal_name': 'El Guiti (datos ficticios)', 'fiscal_nif': '', 'fiscal_address': 'Calle Ficticia 1, 00000 Ciudad'}
SIM_NOTE = 'SIMULACIÓN · sin validez fiscal'


# ---------------------------------------------------------------- utilidades
def canon(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def chain_hash(prev, body):
    return hashlib.sha256((prev + body).encode('utf-8')).hexdigest()


def money(cents):
    sign = '-' if cents < 0 else ''
    cents = abs(cents)
    return '%s%d,%02d €' % (sign, cents // 100, cents % 100)


def pct(bp):
    return ('%g' % (bp / 100)).replace('.', ',') + ' %'


def staff(db):
    from erp_pos import can_charge
    from server import RequestError
    if not can_charge(db):
        raise RequestError('Sin permiso de caja. Pídelo a administración.', 403)


def check_nif(value):
    """DNI, NIE o CIF con dígito de control. Devuelve el NIF normalizado o None."""
    nif = re.sub(r'[\s\-.]', '', str(value)).upper()
    letters = 'TRWAGMYFPDXBNJZSQVHLCKE'
    if re.fullmatch(r'\d{8}[A-Z]', nif):
        return nif if letters[int(nif[:8]) % 23] == nif[8] else None
    if re.fullmatch(r'[XYZ]\d{7}[A-Z]', nif):
        return nif if letters[int('XYZ'.index(nif[0]).__str__() + nif[1:8]) % 23] == nif[8] else None
    if re.fullmatch(r'[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]', nif):
        digits = nif[1:8]
        total = sum(int(d) for d in digits[1::2]) + sum(sum(divmod(2 * int(d), 10)) for d in digits[0::2])
        control = (10 - total % 10) % 10
        if nif[0] in 'PQRSNW':
            return nif if nif[8] == 'JABCDEFGHI'[control] else None
        if nif[0] in 'ABEH':
            return nif if nif[8] == str(control) else None
        return nif if nif[8] in (str(control), 'JABCDEFGHI'[control]) else None
    return None


def local_date(ts):
    return time.strftime('%d/%m/%Y', time.localtime(ts))


def local_datetime(ts):
    return time.strftime('%d/%m/%Y %H:%M', time.localtime(ts))


def day_start(iso, label):
    from server import RequestError
    try:
        return time.mktime(time.strptime(iso, '%Y-%m-%d'))
    except (ValueError, TypeError) as exc:
        raise RequestError(f'{label}: fecha AAAA-MM-DD') from exc


def fiscal_setting(db, key):
    row = db.execute('SELECT value FROM erp_settings WHERE key=?', (key,)).fetchone()
    return row['value'] if row else SETTINGS[key]


# ---------------------------------------------------------------- migración
def migrate_v22(db):
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='erp_documents'").fetchone():
        db.execute("UPDATE erp_meta SET value='22' WHERE key='version'")
        return
    if not any(r[1] == 'opening_cents' for r in db.execute('PRAGMA table_info(erp_cash_sessions)')):
        db.execute('ALTER TABLE erp_cash_sessions ADD COLUMN opening_cents INTEGER NOT NULL DEFAULT 0 CHECK(opening_cents>=0)')
    db.execute('''CREATE TABLE erp_documents (
        id INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('ticket','invoice','rectificative')),
        series TEXT NOT NULL, number INTEGER NOT NULL CHECK(number>0), code TEXT NOT NULL UNIQUE,
        issued_at REAL NOT NULL, account_id INTEGER NOT NULL REFERENCES erp_accounts(id),
        total_cents INTEGER NOT NULL, tax_verified INTEGER NOT NULL CHECK(tax_verified IN (0,1)),
        customer_name TEXT, customer_nif TEXT,
        replaces_id INTEGER REFERENCES erp_documents(id), rectifies_id INTEGER UNIQUE REFERENCES erp_documents(id),
        actor_id INTEGER NOT NULL REFERENCES users(id),
        body TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL UNIQUE,
        UNIQUE(series, number))''')
    db.execute('CREATE INDEX erp_documents_account ON erp_documents(account_id)')
    db.execute('CREATE INDEX erp_documents_issued ON erp_documents(issued_at)')
    db.execute('''CREATE TABLE erp_cash_movements (
        id INTEGER PRIMARY KEY, cash_session_id INTEGER NOT NULL REFERENCES erp_cash_sessions(id),
        kind TEXT NOT NULL CHECK(kind IN ('in','out')), amount_cents INTEGER NOT NULL CHECK(amount_cents>0),
        reason TEXT NOT NULL, actor_id INTEGER NOT NULL REFERENCES users(id), at REAL NOT NULL)''')
    db.execute('''CREATE TABLE erp_cash_closes (
        id INTEGER PRIMARY KEY, number INTEGER NOT NULL UNIQUE, cash_session_id INTEGER NOT NULL UNIQUE REFERENCES erp_cash_sessions(id),
        closed_at REAL NOT NULL, actor_id INTEGER NOT NULL REFERENCES users(id),
        expected_cash_cents INTEGER NOT NULL, counted_cash_cents INTEGER NOT NULL, difference_cents INTEGER NOT NULL, note TEXT,
        body TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL UNIQUE)''')
    db.execute('''CREATE TABLE erp_audit_chain (
        id INTEGER PRIMARY KEY, at REAL NOT NULL, actor_id INTEGER, action TEXT NOT NULL, entity TEXT NOT NULL, entity_id INTEGER,
        body TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL UNIQUE)''')
    for table, label in (('erp_documents', 'Documento'), ('erp_cash_movements', 'Movimiento de caja'), ('erp_cash_closes', 'Cierre'), ('erp_audit_chain', 'Registro')):
        for verb in ('update', 'delete'):
            db.execute(f"CREATE TRIGGER {table}_no_{verb} BEFORE {verb.upper()} ON {table} BEGIN SELECT RAISE(ABORT,'{label} inmutable'); END")
    db.execute("UPDATE erp_meta SET value='22' WHERE key='version'")


# ---------------------------------------------------------------- registro encadenado
def audit(db, action, entity, entity_id, detail=None):
    prev = db.execute('SELECT hash FROM erp_audit_chain ORDER BY id DESC LIMIT 1').fetchone()
    prev = prev['hash'] if prev else GENESIS
    now = time.time()
    actor = g.actor['id'] if hasattr(g, 'actor') else None
    body = canon({'at': now, 'actor_id': actor, 'action': action, 'entity': entity, 'entity_id': entity_id, 'detail': detail or {}})
    db.execute('INSERT INTO erp_audit_chain(at,actor_id,action,entity,entity_id,body,prev_hash,hash) VALUES(?,?,?,?,?,?,?,?)',
               (now, actor, action, entity, entity_id, body, prev, chain_hash(prev, body)))


def verify_table(db, table, check=None):
    prev, count = GENESIS, 0
    for row in db.execute(f'SELECT * FROM {table} ORDER BY id'):
        if row['prev_hash'] != prev or chain_hash(prev, row['body']) != row['hash'] or (check and not check(row)):
            return {'ok': False, 'broken_at': row['id'], 'count': count}
        prev, count = row['hash'], count + 1
    return {'ok': True, 'count': count, 'head': prev[:16]}


def verify_documents(db):
    def same(row):
        body = json.loads(row['body'])
        return body['code'] == row['code'] and body['total_cents'] == row['total_cents'] and body['issued_at'] == row['issued_at']
    result = verify_table(db, 'erp_documents', same)
    gaps = []
    for series, in db.execute('SELECT DISTINCT series FROM erp_documents').fetchall():
        numbers = [r[0] for r in db.execute('SELECT number FROM erp_documents WHERE series=? ORDER BY number', (series,))]
        if numbers != list(range(1, len(numbers) + 1)):
            gaps.append(series)
    result['gaps'] = gaps
    result['ok'] = result['ok'] and not gaps
    return result


@blueprint.get('/fiscal/verify')
def verify():
    from server import conn
    with conn() as db:
        require_manager(db)
        report = {'documents': verify_documents(db), 'cash_closes': verify_table(db, 'erp_cash_closes'), 'audit': verify_table(db, 'erp_audit_chain')}
    return jsonify(ok=all(v['ok'] for v in report.values()), **report, simulation=True, note='Comprueba que ningún documento, cierre o registro se ha alterado, borrado o saltado.')


@blueprint.get('/fiscal/audit')
def audit_list():
    from server import conn
    try:
        limit = max(1, min(int(request.args.get('limit', '50')), 200))
        offset = max(0, int(request.args.get('offset', '0')))
    except ValueError:
        from server import RequestError
        raise RequestError('Paginación inválida')
    with conn() as db:
        require_manager(db)
        rows = [{**{k: r[k] for k in ('id', 'at', 'action', 'entity', 'entity_id')}, 'actor': r['username'], 'detail': json.loads(r['body'])['detail']}
                for r in db.execute('''SELECT a.*,u.username FROM erp_audit_chain a LEFT JOIN users u ON u.id=a.actor_id ORDER BY a.id DESC LIMIT ? OFFSET ?''', (limit, offset))]
    return jsonify(entries=rows)


# ---------------------------------------------------------------- ajustes del emisor
@blueprint.get('/fiscal/settings')
def fiscal_get_settings():
    from server import conn
    with conn() as db:
        staff(db)
        return jsonify(settings={k: fiscal_setting(db, k) for k in SETTINGS}, simulation=True)


@blueprint.post('/fiscal/settings')
def fiscal_save_settings():
    from server import RequestError, event

    def build(db, data):
        if not data or set(data) - set(SETTINGS):
            raise RequestError('Ajustes inválidos')
        clean = {}
        for key, value in data.items():
            if key == 'fiscal_nif':
                nif = check_nif(value) if value else ''
                if value and not nif:
                    raise RequestError('NIF del emisor no válido (revisa el dígito de control)')
                clean[key] = nif
            else:
                clean[key] = text(value, 'Dato del emisor', 120)
        for key, value in clean.items():
            db.execute('INSERT INTO erp_settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (key, value))
        event(db, 'fiscal_settings_changed', clean)
        audit(db, 'issuer_changed', 'settings', None, clean)
        return {'ok': True}
    return jsonify(write(build))


# ---------------------------------------------------------------- líneas e IVA
def account_lines(db, account_id):
    lines = []
    for c in db.execute('''SELECT c.*,p.tax_rate_bp AS product_rate,
                           COALESCE((SELECT SUM(x.quantity) FROM erp_corrections x WHERE x.charge_id=c.id),0) AS cancelled,
                           COALESCE((SELECT SUM(e.price_cents) FROM erp_charge_supplements e WHERE e.charge_id=c.id),0) AS extras
                           FROM erp_charges c JOIN erp_products p ON p.id=c.product_id WHERE c.account_id=? ORDER BY c.id''', (account_id,)):
        qty = c['quantity'] - c['cancelled']
        if qty <= 0:
            continue
        rate = c['tax_rate_bp'] if c['tax_rate_bp'] is not None else c['product_rate']
        unit = c['price_cents'] + c['extras']
        extras = [r['name'] for r in db.execute('SELECT name FROM erp_charge_supplements WHERE charge_id=? ORDER BY name', (c['id'],))]
        lines.append({'charge_id': c['id'], 'name': c['name'], 'extras': extras, 'qty': qty, 'unit_cents': unit, 'gross_cents': qty * unit,
                      'rate_bp': rate, 'tax_verified': bool(c['tax_verified']) and c['tax_rate_bp'] is not None, 'modality': c['modality']})
    return lines


def vat_breakdown(lines):
    groups = {}
    for line in lines:
        groups[line['rate_bp']] = groups.get(line['rate_bp'], 0) + line['gross_cents']
    rows = []
    for rate in sorted(groups):
        gross = groups[rate]
        sign = -1 if gross < 0 else 1
        base, tax = split_vat(abs(gross), rate)
        rows.append({'rate_bp': rate, 'base_cents': sign * base, 'tax_cents': sign * tax, 'gross_cents': gross})
    return rows


def table_label(db, session_id):
    from erp_takeaway import is_takeaway_table
    row = db.execute('SELECT table_no FROM table_sessions WHERE id=?', (session_id,)).fetchone()
    if not row:
        return '—'
    if is_takeaway_table(row['table_no']):
        take = db.execute('SELECT code FROM erp_takeaways WHERE session_id=?', (session_id,)).fetchone()
        return 'Para llevar' + (' ' + take['code'] if take else '')
    return 'Mesa %s' % row['table_no']


# ---------------------------------------------------------------- emisión de documentos
def next_number(db, kind, now):
    series = '%s%d' % (KINDS[kind], time.localtime(now).tm_year)
    number = db.execute('SELECT COALESCE(MAX(number),0)+1 FROM erp_documents WHERE series=?', (series,)).fetchone()[0]
    return series, number, '%s-%d-%05d' % (KINDS[kind], time.localtime(now).tm_year, number)


def insert_document(db, kind, account_id, doc, customer, replaces_id=None, rectifies_id=None, reason=None):
    now = time.time()
    series, number, code = next_number(db, kind, now)
    prev = db.execute('SELECT hash FROM erp_documents ORDER BY id DESC LIMIT 1').fetchone()
    prev = prev['hash'] if prev else GENESIS
    issuer = {'name': fiscal_setting(db, 'fiscal_name'), 'nif': fiscal_setting(db, 'fiscal_nif'), 'address': fiscal_setting(db, 'fiscal_address')}
    body_data = {'v': 1, 'kind': kind, 'series': series, 'number': number, 'code': code, 'issued_at': now, 'account_id': account_id,
                 'label': doc['label'], 'issuer': issuer, 'customer': customer, 'lines': doc['lines'], 'vat': doc['vat'], 'total_cents': doc['total'],
                 'tax_verified': doc['verified'], 'replaces_id': replaces_id, 'rectifies_id': rectifies_id, 'reason': reason, 'simulation': True}
    body = canon(body_data)
    document_id = db.execute('''INSERT INTO erp_documents(kind,series,number,code,issued_at,account_id,total_cents,tax_verified,customer_name,customer_nif,
                                replaces_id,rectifies_id,actor_id,body,prev_hash,hash) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                             (kind, series, number, code, now, account_id, doc['total'], int(doc['verified']), (customer or {}).get('name'), (customer or {}).get('nif'),
                              replaces_id, rectifies_id, g.actor['id'], body, prev, chain_hash(prev, body))).lastrowid
    audit(db, 'document_issued' if kind != 'rectificative' else 'document_rectified', 'document', document_id,
          {'code': code, 'kind': kind, 'total_cents': doc['total'], 'account_id': account_id, 'rectifies_id': rectifies_id, 'reason': reason})
    return document_id, code


def customer_data(raw):
    from server import RequestError
    if not isinstance(raw, dict) or set(raw) - {'name', 'nif', 'address', 'email'}:
        raise RequestError('Datos del cliente inválidos')
    name = text(raw.get('name'), 'Razón social o nombre', 80)
    nif = check_nif(raw.get('nif', ''))
    if not nif:
        raise RequestError('NIF/CIF del cliente no válido (revisa el dígito de control)')
    address = text(raw.get('address'), 'Dirección', 120)
    customer = {'name': name, 'nif': nif, 'address': address}
    if raw.get('email'):
        email = str(raw['email']).strip()
        if not re.fullmatch(r'[^@\s]{1,64}@[^@\s]{1,120}\.[^@\s]{2,20}', email):
            raise RequestError('Email del cliente no válido')
        customer['email'] = email
    return customer


@blueprint.post('/accounts/<int:account_id>/documents')
def issue_document(account_id):
    """Ticket (factura simplificada) o factura completa de una cuenta ya cobrada. No modifica cobros."""
    from server import RequestError

    def build(db, data):
        staff(db)
        if set(data) - {'kind', 'customer'} or data.get('kind') not in ('ticket', 'invoice'):
            raise RequestError('Tipo de documento inválido (ticket o factura)')
        account = db.execute('SELECT * FROM erp_accounts WHERE id=?', (account_id,)).fetchone()
        if not account:
            raise RequestError('Cuenta no encontrada', 404)
        if account['status'] != 'settled':
            raise RequestError('Solo se documenta una cuenta ya cobrada', 409)
        kind = data['kind']
        customer = None
        if kind == 'invoice':
            customer = customer_data(data.get('customer'))
        elif data.get('customer'):
            raise RequestError('El ticket no lleva datos de cliente: emite una factura')
        live = db.execute('''SELECT d.id FROM erp_documents d WHERE d.account_id=? AND d.kind=?
                             AND NOT EXISTS(SELECT 1 FROM erp_documents r WHERE r.rectifies_id=d.id)''', (account_id, kind)).fetchone()
        if live:
            raise RequestError('La cuenta ya tiene %s vigente: rectifícala antes de emitir otra' % ('una factura' if kind == 'invoice' else 'un ticket'), 409)
        lines = account_lines(db, account_id)
        total = sum(l['gross_cents'] for l in lines)
        if total <= 0:
            raise RequestError('La cuenta no tiene importe que documentar', 409)
        replaces = None
        if kind == 'invoice':
            ticket = db.execute('''SELECT d.id FROM erp_documents d WHERE d.account_id=? AND d.kind='ticket'
                                   AND NOT EXISTS(SELECT 1 FROM erp_documents r WHERE r.rectifies_id=d.id)''', (account_id,)).fetchone()
            replaces = ticket['id'] if ticket else None
        doc = {'lines': lines, 'vat': vat_breakdown(lines), 'total': total, 'verified': all(l['tax_verified'] for l in lines), 'label': table_label(db, account['session_id'])}
        document_id, code = insert_document(db, kind, account_id, doc, customer, replaces_id=replaces)
        return {'ok': True, 'id': document_id, 'code': code, 'total_cents': total, 'tax_verified': doc['verified'], 'replaces_id': replaces, 'simulation': True}
    return jsonify(write(build, manager=False))


@blueprint.post('/fiscal/documents/<int:document_id>/rectify')
def rectify_document(document_id):
    """Factura rectificativa total: importes en negativo, referencia a la original. Solo encargados."""
    from server import RequestError

    def build(db, data):
        require_manager(db)
        if set(data) != {'reason'}:
            raise RequestError('Indica el motivo de la rectificación')
        reason = text(data['reason'], 'Motivo', 300)
        original = db.execute('SELECT * FROM erp_documents WHERE id=?', (document_id,)).fetchone()
        if not original:
            raise RequestError('Documento no encontrado', 404)
        if original['kind'] == 'rectificative':
            raise RequestError('Una rectificativa no se rectifica', 409)
        if db.execute('SELECT 1 FROM erp_documents WHERE rectifies_id=?', (document_id,)).fetchone():
            raise RequestError('Este documento ya está rectificado', 409)
        old = json.loads(original['body'])
        lines = [{**l, 'qty': -l['qty'], 'gross_cents': -l['gross_cents']} for l in old['lines']]
        doc = {'lines': lines, 'vat': vat_breakdown(lines), 'total': -original['total_cents'], 'verified': bool(original['tax_verified']), 'label': old['label']}
        new_id, code = insert_document(db, 'rectificative', original['account_id'], doc, old['customer'], rectifies_id=document_id, reason=reason)
        return {'ok': True, 'id': new_id, 'code': code, 'total_cents': doc['total'], 'rectifies': original['code'], 'simulation': True,
                'note': 'La rectificativa es un documento. La devolución del dinero se registra aparte, como devolución de cobro.'}
    return jsonify(write(build, manager=False))


def public(row, with_body=False):
    out = {k: row[k] for k in ('id', 'kind', 'code', 'issued_at', 'account_id', 'total_cents', 'customer_name', 'customer_nif', 'replaces_id', 'rectifies_id')}
    out['tax_verified'] = bool(row['tax_verified'])
    out['kind_name'] = KIND_NAME[row['kind']]
    out['huella'] = row['hash'][:16]
    if with_body:
        out['document'] = json.loads(row['body'])
    return out


def filters(db):
    clauses, args = [], []
    if request.args.get('from'):
        clauses.append('d.issued_at>=?'); args.append(day_start(request.args['from'], 'Desde'))
    if request.args.get('to'):
        clauses.append('d.issued_at<?'); args.append(day_start(request.args['to'], 'Hasta') + 86400)
    if request.args.get('kind') in KINDS:
        clauses.append('d.kind=?'); args.append(request.args['kind'])
    q = request.args.get('q', '').strip()
    if q:
        clauses.append("(d.code LIKE ? ESCAPE '\\' OR d.customer_name LIKE ? ESCAPE '\\' OR d.customer_nif LIKE ? ESCAPE '\\')")
        like = '%' + q.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
        args += [like, like, like]
    return (' WHERE ' + ' AND '.join(clauses)) if clauses else '', args


@blueprint.get('/fiscal/documents')
def list_documents():
    from server import conn, RequestError
    try:
        limit = max(1, min(int(request.args.get('limit', '50')), 200))
        offset = max(0, int(request.args.get('offset', '0')))
    except ValueError:
        raise RequestError('Paginación inválida')
    with conn() as db:
        staff(db)
        where, args = filters(db)
        rows = db.execute(f'''SELECT d.*,EXISTS(SELECT 1 FROM erp_documents r WHERE r.rectifies_id=d.id) AS rectified,
                              EXISTS(SELECT 1 FROM erp_documents i WHERE i.replaces_id=d.id) AS replaced
                              FROM erp_documents d{where} ORDER BY d.id DESC LIMIT ? OFFSET ?''', (*args, limit, offset)).fetchall()
        total = db.execute(f'SELECT COUNT(*) FROM erp_documents d{where}', args).fetchone()[0]
        return jsonify(documents=[{**public(r), 'rectified': bool(r['rectified']), 'replaced': bool(r['replaced'])} for r in rows], total=total, simulation=True, note=SIM_NOTE)


@blueprint.get('/fiscal/documents/<int:document_id>')
def get_document(document_id):
    from server import conn, RequestError
    with conn() as db:
        staff(db)
        row = db.execute('SELECT * FROM erp_documents WHERE id=?', (document_id,)).fetchone()
        if not row:
            raise RequestError('Documento no encontrado', 404)
        rectified = db.execute('SELECT id,code FROM erp_documents WHERE rectifies_id=?', (document_id,)).fetchone()
        return jsonify(**public(row, True), rectified_by=dict(rectified) if rectified else None, simulation=True)


@blueprint.get('/fiscal/pending')
def pending_accounts():
    """Cuentas cobradas que todavía no tienen ticket ni factura vigentes (las más recientes primero)."""
    from server import conn
    with conn() as db:
        staff(db)
        rows = []
        for a in db.execute('''SELECT a.id,a.session_id,a.settled FROM erp_accounts a WHERE a.status='settled' AND NOT EXISTS(
                               SELECT 1 FROM erp_documents d WHERE d.account_id=a.id AND d.kind IN ('ticket','invoice')
                               AND NOT EXISTS(SELECT 1 FROM erp_documents r WHERE r.rectifies_id=d.id)) ORDER BY a.id DESC LIMIT 50'''):
            total = sum(l['gross_cents'] for l in account_lines(db, a['id']))
            if total > 0:
                rows.append({'account_id': a['id'], 'label': table_label(db, a['session_id']), 'settled': a['settled'], 'total_cents': total})
        return jsonify(accounts=rows, simulation=True)


@blueprint.get('/accounts/<int:account_id>/documents')
def account_documents(account_id):
    from server import conn
    with conn() as db:
        staff(db)
        rows = db.execute('SELECT * FROM erp_documents WHERE account_id=? ORDER BY id', (account_id,)).fetchall()
        return jsonify(documents=[public(r) for r in rows], simulation=True)


def document_html(doc, huella, copy):
    e = html.escape
    d = doc
    rows = ''.join('<tr><td>%s%s</td><td class="n">%s</td><td class="n">%s</td><td class="n">%s</td><td class="n">%s</td></tr>' % (
        e(l['name']), (' <small>+ ' + e(', '.join(l['extras'])) + '</small>') if l['extras'] else '', l['qty'], money(l['unit_cents']), pct(l['rate_bp']), money(l['gross_cents']))
        for l in d['lines'])
    vat = ''.join('<tr><td>%s</td><td class="n">%s</td><td class="n">%s</td><td class="n">%s</td></tr>' % (pct(v['rate_bp']), money(v['base_cents']), money(v['tax_cents']), money(v['gross_cents'])) for v in d['vat'])
    cust = d['customer']
    customer = ('<p><b>Cliente</b><br>%s<br>NIF: %s<br>%s</p>' % (e(cust['name']), e(cust['nif']), e(cust['address']))) if cust else ''
    ref = ''
    if d.get('rectifies_id'):
        ref = '<p><b>Rectifica el documento</b> (id %s). Motivo: %s</p>' % (d['rectifies_id'], e(d.get('reason') or ''))
    nif = d['issuer']['nif'] or 'NIF sin configurar'
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(d['code'])}</title><style>body{{font:14px/1.4 system-ui,sans-serif;max-width:720px;margin:20px auto;padding:0 16px;color:#111}}
.sim{{background:#fde8d5;border:2px solid #b45c00;padding:8px 12px;font-weight:700;text-align:center;border-radius:6px}}
table{{width:100%;border-collapse:collapse;margin:10px 0}}td,th{{border-bottom:1px solid #ddd;padding:5px 6px;text-align:left}}.n{{text-align:right;white-space:nowrap}}
h1{{font-size:22px;margin:14px 0 2px}}small{{color:#555}}.tot{{font-size:20px;font-weight:700;text-align:right}}.hu{{font-family:monospace;font-size:12px;color:#444}}
@media print{{.noprint{{display:none}}}}</style></head><body>
<div class="sim">{SIM_NOTE}{' · COPIA' if copy else ''}</div>
<h1>{e(KIND_NAME[d['kind']])} {e(d['code'])}</h1><p>{local_datetime(d['issued_at'])} · {e(d['label'])}</p>
<p><b>{e(d['issuer']['name'])}</b><br>NIF: {e(nif)}<br>{e(d['issuer']['address'])}</p>{customer}{ref}
<table><tr><th>Concepto</th><th class="n">Ud.</th><th class="n">Precio</th><th class="n">IVA</th><th class="n">Importe</th></tr>{rows}</table>
<table><tr><th>Tipo IVA</th><th class="n">Base</th><th class="n">Cuota</th><th class="n">Total</th></tr>{vat}</table>
<p class="tot">TOTAL {money(d['total_cents'])}</p>
<p>{'Tipos de IVA verificados.' if d['tax_verified'] else '<b>Tipos de IVA PROPUESTOS, pendientes de verificar con la gestoría.</b>'}</p>
<p class="hu">Huella: {huella}</p>
<p class="noprint"><button onclick="window.print()">Imprimir</button></p></body></html>'''


@blueprint.get('/fiscal/documents/<int:document_id>/print')
def print_document(document_id):
    """Vista imprimible. Cada impresión como copia queda anotada en el registro."""
    from server import conn, LOCK, RequestError
    copy = request.args.get('copy') == '1'
    with LOCK, conn() as db:
        staff(db)
        row = db.execute('SELECT * FROM erp_documents WHERE id=?', (document_id,)).fetchone()
        if not row:
            raise RequestError('Documento no encontrado', 404)
        if copy:
            db.execute('BEGIN IMMEDIATE')
            audit(db, 'document_copy', 'document', document_id, {'code': row['code']})
        page = document_html(json.loads(row['body']), row['hash'][:16], copy)
    return Response(page, mimetype='text/html; charset=utf-8')


# ---------------------------------------------------------------- libro de facturas y resumen
def book_rows(db):
    where, args = filters(db)
    rows = db.execute(f'''SELECT d.*,EXISTS(SELECT 1 FROM erp_documents i WHERE i.replaces_id=d.id) AS replaced
                          FROM erp_documents d{where} ORDER BY d.issued_at,d.id''', args).fetchall()
    return rows


@blueprint.get('/fiscal/book.csv')
def book_csv():
    """Libro de documentos emitidos para la gestoría (CSV con «;», abre bien en Excel)."""
    from server import conn
    out = io.StringIO()
    out.write('﻿')
    writer = csv.writer(out, delimiter=';')
    rates = [400, 1000, 2100]
    head = ['codigo', 'tipo', 'fecha', 'cliente', 'nif']
    for r in rates:
        head += ['base_%g' % (r / 100), 'cuota_%g' % (r / 100)]
    head += ['base_otros', 'cuota_otros', 'total_eur', 'rectifica_a', 'sustituido_por_factura', 'estado_iva', 'computa', 'huella']
    writer.writerow(head)
    eur = lambda c: '%.2f' % (c / 100)
    with conn() as db:
        staff(db)
        codes = {r['id']: r['code'] for r in db.execute('SELECT id,code FROM erp_documents')}
        for row in book_rows(db):
            doc = json.loads(row['body'])
            cells, other_base, other_tax = [], 0, 0
            vat = {v['rate_bp']: v for v in doc['vat']}
            for r in rates:
                v = vat.pop(r, None)
                cells += [eur(v['base_cents']), eur(v['tax_cents'])] if v else ['0.00', '0.00']
            for v in vat.values():
                other_base += v['base_cents']; other_tax += v['tax_cents']
            writer.writerow([row['code'], KIND_NAME[row['kind']], local_date(row['issued_at']), row['customer_name'] or '', row['customer_nif'] or '', *cells,
                             eur(other_base), eur(other_tax), eur(row['total_cents']), codes.get(row['rectifies_id'], ''),
                             'si' if row['replaced'] else '', 'VERIFICADO' if row['tax_verified'] else 'PROPUESTO (sin validar)',
                             'no (sustituido por factura)' if row['replaced'] else 'si', row['hash'][:16]])
    return Response(out.getvalue(), mimetype='text/csv; charset=utf-8', headers={'Content-Disposition': 'attachment; filename=libro-documentos.csv'})


@blueprint.get('/fiscal/summary')
def fiscal_summary():
    """Resumen por tipo de IVA de los documentos emitidos (rectificativas restan; tickets sustituidos por factura no computan)."""
    from server import conn
    with conn() as db:
        staff(db)
        groups, count, unverified = {}, 0, 0
        for row in book_rows(db):
            if row['replaced']:
                continue
            count += 1
            unverified += 0 if row['tax_verified'] else 1
            for v in json.loads(row['body'])['vat']:
                g_ = groups.setdefault(v['rate_bp'], {'rate_bp': v['rate_bp'], 'base_cents': 0, 'tax_cents': 0, 'gross_cents': 0})
                for k in ('base_cents', 'tax_cents', 'gross_cents'):
                    g_[k] += v[k]
        rows = sorted(groups.values(), key=lambda r: r['rate_bp'])
        return jsonify(rows=rows, documents=count, unverified_documents=unverified, total_cents=sum(r['gross_cents'] for r in rows), simulation=True,
                       note='Informativo, con tipos provisionales: no es una declaración. ' + SIM_NOTE)


# ---------------------------------------------------------------- caja: informe X, movimientos y cierre Z
def largest_remainder(amount, weights):
    """Reparte `amount` céntimos proporcionalmente a `weights` sin perder ni sobrar ningún céntimo."""
    total = sum(weights.values())
    if total <= 0:
        return {}
    shares = {k: amount * w // total for k, w in weights.items()}
    rest = amount - sum(shares.values())
    for k in sorted(weights, key=lambda k: (-(amount * weights[k] % total), k))[:rest]:
        shares[k] += 1
    return shares


def payment_buckets(db, payment):
    """Cobro repartido por tipo de IVA: exacto si se cobró por unidades, proporcional a la cuenta si fue por importe."""
    units = db.execute('SELECT charge_id,units FROM erp_payment_units WHERE payment_id=?', (payment['id'],)).fetchall()
    weights = {}
    if units:
        for u in units:
            c = db.execute('''SELECT COALESCE(c.tax_rate_bp,p.tax_rate_bp) AS rate,c.price_cents+COALESCE((SELECT SUM(e.price_cents) FROM erp_charge_supplements e WHERE e.charge_id=c.id),0) AS unit
                              FROM erp_charges c JOIN erp_products p ON p.id=c.product_id WHERE c.id=?''', (u['charge_id'],)).fetchone()
            weights[c['rate']] = weights.get(c['rate'], 0) + u['units'] * c['unit']
    else:
        for line in account_lines(db, payment['account_id']):
            weights[line['rate_bp']] = weights.get(line['rate_bp'], 0) + line['gross_cents']
    shares = largest_remainder(payment['amount_cents'], weights)
    return shares or {1000: payment['amount_cents']}


def cash_report(db, session_id):
    session = db.execute('SELECT * FROM erp_cash_sessions WHERE id=?', (session_id,)).fetchone()
    end = session['closed'] or time.time() + 1
    pay = {'cash': {'count': 0, 'cents': 0}, 'card': {'count': 0, 'cents': 0}}
    ref = {'cash': {'count': 0, 'cents': 0}, 'card': {'count': 0, 'cents': 0}}
    buckets, unverified, accounts = {}, set(), set()
    for p in db.execute('SELECT * FROM erp_payments WHERE cash_session_id=?', (session_id,)).fetchall():
        pay[p['method']]['count'] += 1
        pay[p['method']]['cents'] += p['amount_cents']
        accounts.add(p['account_id'])
        for rate, cents in payment_buckets(db, p).items():
            buckets[rate] = buckets.get(rate, 0) + cents
    for r in db.execute('''SELECT r.*,p.method,COALESCE(c.tax_rate_bp,pr.tax_rate_bp) AS rate FROM erp_refunds r JOIN erp_payments p ON p.id=r.payment_id
                           JOIN erp_charges c ON c.id=r.charge_id JOIN erp_products pr ON pr.id=c.product_id WHERE r.cash_session_id=?''', (session_id,)).fetchall():
        ref[r['method']]['count'] += 1
        ref[r['method']]['cents'] += r['amount_cents']
        buckets[r['rate']] = buckets.get(r['rate'], 0) - r['amount_cents']
    for account_id in accounts:
        if db.execute('SELECT 1 FROM erp_charges WHERE account_id=? AND (tax_verified=0 OR tax_rate_bp IS NULL) LIMIT 1', (account_id,)).fetchone():
            unverified.add(account_id)
    vat = []
    for rate in sorted(buckets):
        gross = buckets[rate]
        base, tax = split_vat(abs(gross), rate)
        sign = -1 if gross < 0 else 1
        vat.append({'rate_bp': rate, 'gross_cents': gross, 'base_cents': sign * base, 'tax_cents': sign * tax})
    moves = db.execute('SELECT kind,COALESCE(SUM(amount_cents),0) AS cents,COUNT(*) AS n FROM erp_cash_movements WHERE cash_session_id=? GROUP BY kind', (session_id,)).fetchall()
    moved = {m['kind']: {'cents': m['cents'], 'count': m['n']} for m in moves}
    money_in, money_out = moved.get('in', {'cents': 0})['cents'], moved.get('out', {'cents': 0})['cents']
    net = {m: pay[m]['cents'] - ref[m]['cents'] for m in ('cash', 'card')}
    docs = db.execute('SELECT kind,COUNT(*) AS n,MIN(code) AS first,MAX(code) AS last FROM erp_documents WHERE issued_at>=? AND issued_at<? GROUP BY kind', (session['opened'], end)).fetchall()
    open_accounts, open_balance = 0, 0
    for a in db.execute("SELECT id FROM erp_accounts WHERE status='open'").fetchall():
        charged, paid = totals(db, a['id'])
        if charged - paid > 0:
            open_accounts += 1
            open_balance += charged - paid
    return {'session_id': session_id, 'opened': session['opened'], 'closed': session['closed'], 'opening_cents': session['opening_cents'],
            'payments': pay, 'refunds': ref, 'net': {**net, 'total': net['cash'] + net['card']},
            'movements': {'in_cents': money_in, 'out_cents': money_out, 'count': sum(m['count'] for m in moved.values())},
            'expected_cash_cents': session['opening_cents'] + net['cash'] + money_in - money_out,
            'vat': vat, 'tax_unverified_accounts': len(unverified),
            'documents': {d['kind']: {'count': d['n'], 'first': d['first'], 'last': d['last']} for d in docs},
            'open_accounts': {'count': open_accounts, 'balance_cents': open_balance}}


def open_session(db):
    from server import RequestError
    session = db.execute('SELECT * FROM erp_cash_sessions WHERE closed IS NULL').fetchone()
    if not session:
        raise RequestError('No hay turno abierto', 409)
    return session


@blueprint.get('/cash/report')
def cash_x():
    """Informe X: lectura del turno abierto, sin cerrarlo."""
    from server import conn
    with conn() as db:
        require_manager(db)
        session = open_session(db)
        movements = [{**dict(m), 'actor': m['username']} for m in db.execute(
            '''SELECT m.id,m.kind,m.amount_cents,m.reason,m.at,u.username FROM erp_cash_movements m JOIN users u ON u.id=m.actor_id
               WHERE m.cash_session_id=? ORDER BY m.id DESC''', (session['id'],))]
        for m in movements:
            m.pop('username', None)
        return jsonify(report=cash_report(db, session['id']), movements=movements, kind='X', simulation=True, note=SIM_NOTE)


@blueprint.post('/cash/movements')
def cash_movement():
    from server import RequestError, event, integer

    def build(db, data):
        require_manager(db)
        if set(data) != {'kind', 'amount_cents', 'reason'} or data['kind'] not in ('in', 'out'):
            raise RequestError('Movimiento de caja inválido')
        amount = integer(data['amount_cents'], 'Importe', 1, 100000000)
        reason = text(data['reason'], 'Motivo', 200)
        session = open_session(db)
        mid = db.execute('INSERT INTO erp_cash_movements(cash_session_id,kind,amount_cents,reason,actor_id,at) VALUES(?,?,?,?,?,?)',
                         (session['id'], data['kind'], amount, reason, g.actor['id'], time.time())).lastrowid
        event(db, 'erp_cash_movement', {'movement_id': mid, 'kind': data['kind'], 'amount_cents': amount})
        audit(db, 'cash_movement', 'cash_movement', mid, {'kind': data['kind'], 'amount_cents': amount, 'reason': reason})
        return {'ok': True, 'id': mid, 'simulation': True}
    return jsonify(write(build, manager=False))


@blueprint.post('/cash/close')
def cash_close():
    """Cierre Z: congela el informe del turno, anota el arqueo (contado frente a esperado) y abre el turno siguiente."""
    from server import RequestError, event, integer

    def build(db, data):
        require_manager(db)
        if not {'counted_cash_cents'} <= set(data) or set(data) - {'counted_cash_cents', 'note', 'next_opening_cents', 'confirm_open_accounts'}:
            raise RequestError('Datos de cierre inválidos')
        counted = integer(data['counted_cash_cents'], 'Efectivo contado', 0, 1000000000)
        nxt = integer(data.get('next_opening_cents', 0), 'Fondo del turno siguiente', 0, 100000000)
        session = open_session(db)
        report = cash_report(db, session['id'])
        if report['open_accounts']['count'] and data.get('confirm_open_accounts') is not True:
            raise RequestError('Hay %d cuentas abiertas con saldo (%s). Confirma el cierre o cóbralas antes.' % (report['open_accounts']['count'], money(report['open_accounts']['balance_cents'])), 409)
        difference = counted - report['expected_cash_cents']
        note = data.get('note')
        if difference and not (isinstance(note, str) and note.strip()):
            raise RequestError('Hay una diferencia de %s: indica el motivo' % money(difference), 409)
        note = text(note, 'Nota', 300) if note else None
        now = time.time()
        report['closed'] = now
        number = db.execute('SELECT COALESCE(MAX(number),0)+1 FROM erp_cash_closes').fetchone()[0]
        prev = db.execute('SELECT hash FROM erp_cash_closes ORDER BY id DESC LIMIT 1').fetchone()
        prev = prev['hash'] if prev else GENESIS
        body = canon({'number': number, 'closed_at': now, 'actor_id': g.actor['id'], 'report': report, 'counted_cash_cents': counted,
                      'expected_cash_cents': report['expected_cash_cents'], 'difference_cents': difference, 'note': note, 'simulation': True})
        close_id = db.execute('''INSERT INTO erp_cash_closes(number,cash_session_id,closed_at,actor_id,expected_cash_cents,counted_cash_cents,difference_cents,note,body,prev_hash,hash)
                                 VALUES(?,?,?,?,?,?,?,?,?,?,?)''', (number, session['id'], now, g.actor['id'], report['expected_cash_cents'], counted, difference, note,
                                                                    body, prev, chain_hash(prev, body))).lastrowid
        db.execute('UPDATE erp_cash_sessions SET closed=? WHERE id=?', (now, session['id']))
        db.execute('INSERT INTO erp_cash_sessions(opened,opening_cents) VALUES(?,?)', (now, nxt))
        event(db, 'erp_cash_close', {'close_id': close_id, 'number': number, 'difference_cents': difference})
        audit(db, 'cash_close', 'cash_close', close_id, {'number': number, 'expected_cents': report['expected_cash_cents'], 'counted_cents': counted, 'difference_cents': difference, 'note': note})
        return {'ok': True, 'id': close_id, 'number': number, 'expected_cash_cents': report['expected_cash_cents'], 'counted_cash_cents': counted, 'difference_cents': difference, 'simulation': True}
    return jsonify(write(build, manager=False))


def close_public(row, full=False):
    out = {k: row[k] for k in ('id', 'number', 'closed_at', 'expected_cash_cents', 'counted_cash_cents', 'difference_cents', 'note')}
    out['huella'] = row['hash'][:16]
    if full:
        out['report'] = json.loads(row['body'])['report']
    return out


@blueprint.get('/cash/closes')
def list_closes():
    from server import conn
    with conn() as db:
        require_manager(db)
        rows = db.execute('SELECT * FROM erp_cash_closes ORDER BY id DESC LIMIT 100').fetchall()
        return jsonify(closes=[close_public(r) for r in rows], simulation=True)


@blueprint.get('/cash/closes/<int:close_id>')
def get_close(close_id):
    from server import conn, RequestError
    with conn() as db:
        require_manager(db)
        row = db.execute('SELECT * FROM erp_cash_closes WHERE id=?', (close_id,)).fetchone()
        if not row:
            raise RequestError('Cierre no encontrado', 404)
        return jsonify(**close_public(row, True), simulation=True)


def report_html(title, report, extra=''):
    e = html.escape
    pay = report['payments']; ref = report['refunds']
    vat = ''.join('<tr><td>%s</td><td class="n">%s</td><td class="n">%s</td><td class="n">%s</td></tr>' % (pct(v['rate_bp']), money(v['base_cents']), money(v['tax_cents']), money(v['gross_cents'])) for v in report['vat']) or '<tr><td colspan="4">Sin ventas</td></tr>'
    docs = ''.join('<li>%s: %d (%s → %s)</li>' % (e(KIND_NAME[k]), d['count'], e(d['first']), e(d['last'])) for k, d in report['documents'].items()) or '<li>Ninguno</li>'
    unver = '<p><b>Hay ventas con IVA propuesto (sin verificar) en %d cuentas.</b></p>' % report['tax_unverified_accounts'] if report['tax_unverified_accounts'] else ''
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)}</title>
<style>body{{font:14px/1.4 system-ui,sans-serif;max-width:640px;margin:20px auto;padding:0 16px}}.sim{{background:#fde8d5;border:2px solid #b45c00;padding:8px;font-weight:700;text-align:center;border-radius:6px}}
table{{width:100%;border-collapse:collapse;margin:8px 0}}td,th{{border-bottom:1px solid #ddd;padding:5px;text-align:left}}.n{{text-align:right;white-space:nowrap}}@media print{{.noprint{{display:none}}}}</style></head><body>
<div class="sim">{SIM_NOTE}</div><h1>{e(title)}</h1><p>Turno desde {local_datetime(report['opened'])}{' hasta ' + local_datetime(report['closed']) if report['closed'] else ' (abierto)'}</p>{extra}
<table><tr><th>Forma de pago</th><th class="n">Cobros</th><th class="n">Devoluciones</th><th class="n">Neto</th></tr>
<tr><td>Efectivo</td><td class="n">{money(pay['cash']['cents'])}</td><td class="n">{money(ref['cash']['cents'])}</td><td class="n">{money(report['net']['cash'])}</td></tr>
<tr><td>Tarjeta</td><td class="n">{money(pay['card']['cents'])}</td><td class="n">{money(ref['card']['cents'])}</td><td class="n">{money(report['net']['card'])}</td></tr>
<tr><th>Total</th><th></th><th></th><th class="n">{money(report['net']['total'])}</th></tr></table>
<table><tr><th>Tipo IVA</th><th class="n">Base</th><th class="n">Cuota</th><th class="n">Total</th></tr>{vat}</table>{unver}
<table><tr><td>Fondo inicial</td><td class="n">{money(report['opening_cents'])}</td></tr><tr><td>Entradas de efectivo</td><td class="n">{money(report['movements']['in_cents'])}</td></tr>
<tr><td>Salidas de efectivo</td><td class="n">{money(report['movements']['out_cents'])}</td></tr><tr><th>Efectivo esperado en caja</th><th class="n">{money(report['expected_cash_cents'])}</th></tr></table>
<p>Documentos emitidos:</p><ul>{docs}</ul><p class="noprint"><button onclick="window.print()">Imprimir</button></p></body></html>'''


@blueprint.get('/cash/closes/<int:close_id>/print')
def print_close(close_id):
    from server import conn, RequestError
    with conn() as db:
        require_manager(db)
        row = db.execute('SELECT * FROM erp_cash_closes WHERE id=?', (close_id,)).fetchone()
        if not row:
            raise RequestError('Cierre no encontrado', 404)
        body = json.loads(row['body'])
        extra = ('<p>Efectivo contado: <b>%s</b> · Diferencia: <b>%s</b>%s</p><p>Huella: <code>%s</code></p>' % (
            money(row['counted_cash_cents']), money(row['difference_cents']), (' · ' + html.escape(row['note'])) if row['note'] else '', row['hash'][:16]))
        page = report_html('Cierre Z nº %d' % row['number'], body['report'], extra)
    return Response(page, mimetype='text/html; charset=utf-8')
