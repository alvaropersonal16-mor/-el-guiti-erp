"""Rutas y servicios ERP. Disponibles únicamente en una simulación aislada."""
from flask import Blueprint, current_app, g, jsonify, request
from erp_catalog import SIMULATED_CATALOG
import json
import re
import time

blueprint = Blueprint('erp', __name__, url_prefix='/api/erp')


def initialize():
    """Migraciones propias únicamente durante el arranque de una base aislada."""
    from server import conn, LOCK, DB
    from erp_tables import widen_table_numbers
    with LOCK:
        widen_table_numbers(DB)   # mesas sin máximo de 35 (solo bases de simulación)
    with LOCK, conn() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS erp_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
        version = db.execute("SELECT value FROM erp_meta WHERE key='version'").fetchone()
        version = int(version['value']) if version else 0
        if version > 22:
            raise RuntimeError('Versión ERP desconocida')
        if version < 1:
            db.execute('''CREATE TABLE erp_products (
                id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, station TEXT NOT NULL,
                category TEXT NOT NULL, price_cents INTEGER NOT NULL CHECK(price_cents >= 0),
                active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)))''')
            # Carta y precios ficticios. Los IDs y estaciones mantienen el contrato.
            db.executemany('INSERT INTO erp_products(id,name,station,category,price_cents) VALUES(?,?,?,?,?)',
                           [(product_id, name, station, category, 200 + 25 * (index % 20))
                            for index, (product_id, name, station, category) in enumerate(SIMULATED_CATALOG)])
            db.execute("INSERT INTO erp_meta VALUES('version','1')")
        if version < 2:
            db.execute('''CREATE TABLE erp_accounts (
                id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES table_sessions(id),
                status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','settled','incident')),
                created REAL NOT NULL, settled REAL)''')
            db.execute("CREATE UNIQUE INDEX erp_one_open_account ON erp_accounts(session_id) WHERE status='open'")
            db.execute('''CREATE TABLE erp_charges (
                id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES erp_accounts(id),
                order_id INTEGER NOT NULL UNIQUE REFERENCES orders(id),
                product_id TEXT NOT NULL REFERENCES erp_products(id), name TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK(quantity>0),
                price_cents INTEGER NOT NULL CHECK(price_cents>=0), created REAL NOT NULL)''')
            db.execute("CREATE TRIGGER erp_charge_no_update BEFORE UPDATE ON erp_charges BEGIN SELECT RAISE(ABORT,'Cargo inmutable'); END")
            db.execute("CREATE TRIGGER erp_charge_no_delete BEFORE DELETE ON erp_charges BEGIN SELECT RAISE(ABORT,'Cargo inmutable'); END")
            db.execute("UPDATE erp_meta SET value='2' WHERE key='version'")
        if version < 3:
            db.execute('''CREATE TABLE erp_supplements (
                id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE,
                price_cents INTEGER NOT NULL CHECK(price_cents>=0))''')
            db.executemany('INSERT INTO erp_supplements VALUES(?,?,?)',
                           [('salsa', 'Extra salsa', 50), ('queso', 'Extra queso', 100)])
            db.execute('''CREATE TABLE erp_charge_supplements (
                charge_id INTEGER NOT NULL REFERENCES erp_charges(id),
                supplement_id TEXT NOT NULL REFERENCES erp_supplements(id),
                name TEXT NOT NULL, price_cents INTEGER NOT NULL CHECK(price_cents>=0),
                PRIMARY KEY(charge_id,supplement_id))''')
            db.execute("CREATE TRIGGER erp_extra_no_update BEFORE UPDATE ON erp_charge_supplements BEGIN SELECT RAISE(ABORT,'Suplemento inmutable'); END")
            db.execute("CREATE TRIGGER erp_extra_no_delete BEFORE DELETE ON erp_charge_supplements BEGIN SELECT RAISE(ABORT,'Suplemento inmutable'); END")
            db.execute("UPDATE erp_meta SET value='3' WHERE key='version'")
        if version < 4:
            db.execute('''CREATE TABLE erp_payments (
                id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES erp_accounts(id),
                method TEXT NOT NULL CHECK(method IN ('cash','card')),
                amount_cents INTEGER NOT NULL CHECK(amount_cents>0),
                actor_id INTEGER NOT NULL REFERENCES users(id), created REAL NOT NULL)''')
            db.execute("CREATE TRIGGER erp_payment_no_update BEFORE UPDATE ON erp_payments BEGIN SELECT RAISE(ABORT,'Cobro inmutable'); END")
            db.execute("CREATE TRIGGER erp_payment_no_delete BEFORE DELETE ON erp_payments BEGIN SELECT RAISE(ABORT,'Cobro inmutable'); END")
            db.execute("UPDATE erp_meta SET value='4' WHERE key='version'")
        if version < 5:
            db.execute('''CREATE TABLE erp_payment_units (
                payment_id INTEGER NOT NULL REFERENCES erp_payments(id),
                charge_id INTEGER NOT NULL REFERENCES erp_charges(id),
                units INTEGER NOT NULL CHECK(units>0), PRIMARY KEY(payment_id,charge_id))''')
            db.execute("CREATE TRIGGER erp_units_no_update BEFORE UPDATE ON erp_payment_units BEGIN SELECT RAISE(ABORT,'Asignación inmutable'); END")
            db.execute("CREATE TRIGGER erp_units_no_delete BEFORE DELETE ON erp_payment_units BEGIN SELECT RAISE(ABORT,'Asignación inmutable'); END")
            db.execute("UPDATE erp_meta SET value='5' WHERE key='version'")
        if version < 6:
            db.execute('''CREATE TABLE erp_corrections (
                id INTEGER PRIMARY KEY, charge_id INTEGER NOT NULL REFERENCES erp_charges(id),
                kind TEXT NOT NULL CHECK(kind='cancel'), quantity INTEGER NOT NULL CHECK(quantity>0),
                amount_cents INTEGER NOT NULL CHECK(amount_cents>=0),
                actor_id INTEGER NOT NULL REFERENCES users(id), created REAL NOT NULL)''')
            db.execute("CREATE TRIGGER erp_correction_no_update BEFORE UPDATE ON erp_corrections BEGIN SELECT RAISE(ABORT,'Corrección inmutable'); END")
            db.execute("CREATE TRIGGER erp_correction_no_delete BEFORE DELETE ON erp_corrections BEGIN SELECT RAISE(ABORT,'Corrección inmutable'); END")
            db.execute("UPDATE erp_meta SET value='6' WHERE key='version'")
        if version < 7:
            db.execute('''CREATE TABLE erp_refunds (
                id INTEGER PRIMARY KEY, payment_id INTEGER NOT NULL REFERENCES erp_payments(id),
                charge_id INTEGER NOT NULL REFERENCES erp_charges(id), units INTEGER NOT NULL CHECK(units>0),
                amount_cents INTEGER NOT NULL CHECK(amount_cents>0), reason TEXT NOT NULL,
                actor_id INTEGER NOT NULL REFERENCES users(id), created REAL NOT NULL)''')
            db.execute("CREATE TRIGGER erp_refund_no_update BEFORE UPDATE ON erp_refunds BEGIN SELECT RAISE(ABORT,'Devolución inmutable'); END")
            db.execute("CREATE TRIGGER erp_refund_no_delete BEFORE DELETE ON erp_refunds BEGIN SELECT RAISE(ABORT,'Devolución inmutable'); END")
            db.execute("UPDATE erp_meta SET value='7' WHERE key='version'")
        if version < 8:
            db.execute('''CREATE TABLE erp_incidents (
                id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL UNIQUE REFERENCES erp_accounts(id),
                session_id INTEGER NOT NULL REFERENCES table_sessions(id), reason TEXT NOT NULL,
                marked_by INTEGER NOT NULL REFERENCES users(id), created REAL NOT NULL,
                resolution TEXT CHECK(resolution IN ('paid','waived')), resolved_by INTEGER REFERENCES users(id),
                resolved_at REAL, resolution_reason TEXT)''')
            db.execute("UPDATE erp_meta SET value='8' WHERE key='version'")
        if version < 9:
            db.execute('''CREATE TABLE erp_cash_sessions (
                id INTEGER PRIMARY KEY, opened REAL NOT NULL, closed REAL)''')
            db.execute('CREATE UNIQUE INDEX erp_one_cash_session ON erp_cash_sessions((1)) WHERE closed IS NULL')
            db.execute('ALTER TABLE erp_payments ADD COLUMN cash_session_id INTEGER REFERENCES erp_cash_sessions(id)')
            db.execute('ALTER TABLE erp_refunds ADD COLUMN cash_session_id INTEGER REFERENCES erp_cash_sessions(id)')
            db.execute("UPDATE erp_meta SET value='9' WHERE key='version'")
        if version < 10:
            db.execute('CREATE INDEX erp_charges_account ON erp_charges(account_id)')
            db.execute('CREATE INDEX erp_payments_account ON erp_payments(account_id)')
            db.execute('CREATE INDEX erp_corrections_charge ON erp_corrections(charge_id)')
            db.execute('CREATE INDEX erp_refunds_payment ON erp_refunds(payment_id)')
            db.execute('CREATE INDEX erp_refunds_charge ON erp_refunds(charge_id)')
            db.execute('CREATE INDEX erp_units_charge ON erp_payment_units(charge_id)')
            db.execute("UPDATE erp_meta SET value='10' WHERE key='version'")
        if version < 11:
            db.execute('''CREATE TABLE erp_permissions (
                user_id INTEGER NOT NULL REFERENCES users(id), permission TEXT NOT NULL CHECK(permission='manager'),
                PRIMARY KEY(user_id,permission))''')
            db.execute("UPDATE erp_meta SET value='11' WHERE key='version'")
        if version < 12:
            # Tipo de ensayo arbitrario, sin pretensión fiscal. Las líneas ya
            # registradas conservan NULL: no se inventa su tipo histórico.
            db.execute("ALTER TABLE erp_products ADD COLUMN tax_code TEXT NOT NULL DEFAULT 'SIM-7'")
            db.execute('ALTER TABLE erp_products ADD COLUMN tax_rate_bp INTEGER NOT NULL DEFAULT 700 CHECK(tax_rate_bp BETWEEN 0 AND 10000)')
            db.execute('ALTER TABLE erp_charges ADD COLUMN tax_code TEXT')
            db.execute('ALTER TABLE erp_charges ADD COLUMN tax_rate_bp INTEGER CHECK(tax_rate_bp BETWEEN 0 AND 10000)')
            db.execute("UPDATE erp_meta SET value='12' WHERE key='version'")
        if version < 13:
            from erp_menu import migrate_v13
            migrate_v13(db)
        if version < 14:
            from erp_menu import migrate_v14
            migrate_v14(db)
        if version < 15:
            from erp_pos import migrate_v15
            migrate_v15(db)
        if version < 16:
            from erp_tables import migrate_v16
            migrate_v16(db)
        if version < 17:
            from erp_vat import migrate_v17
            migrate_v17(db)
        if version < 18:
            from erp_takeaway import migrate_v18
            migrate_v18(db)
        if version < 19:
            from erp_printq import migrate_v19
            migrate_v19(db)
        if version < 20:
            from erp_crm import migrate_v20
            migrate_v20(db)
        if version < 21:
            from erp_takeaway import migrate_v21
            migrate_v21(db)
        if version < 22:
            from erp_fiscal import migrate_v22
            migrate_v22(db)
        if not db.execute('SELECT 1 FROM erp_cash_sessions WHERE closed IS NULL').fetchone():
            db.execute('INSERT INTO erp_cash_sessions(opened) VALUES(?)',(time.time(),))


def add_charges(db, session_id, order_ids, items, modality='dine_in'):
    """Parte de la transacción de comanda; no hace commit por su cuenta."""
    from server import RequestError
    account = db.execute("SELECT id FROM erp_accounts WHERE session_id=? AND status='open'", (session_id,)).fetchone()
    if account is None:
        account_id = db.execute('INSERT INTO erp_accounts(session_id,created) VALUES(?,?)',
                                (session_id, time.time())).lastrowid
    else:
        account_id = account['id']
    from erp_vat import rate_for
    for order_id, item in zip(order_ids, items):
        # `frozen`: precio, IVA y suplementos fijados al CONFIRMAR un pedido para llevar. Se respetan
        # aunque la carta haya cambiado (o el producto se haya retirado) hasta que se activa.
        frozen = item.get('frozen')
        row = db.execute('''SELECT o.id,o.product,o.qty,p.id AS product_id,p.price_cents,p.tax_code,p.tax_rate_bp,p.tax_rate_takeaway_bp,p.tax_status
                            FROM orders o JOIN erp_products p ON p.name=o.product
                            WHERE o.id=? AND (p.active=1 OR ?)''', (order_id, int(bool(frozen)))).fetchone()
        if row is None:
            raise RequestError('Producto sin precio de simulación', 409)
        if frozen:
            price, code, rate, verified = frozen['price_cents'], frozen['tax_code'], frozen['tax_rate_bp'], int(frozen['tax_verified'])
        else:
            price, code, rate, verified = row['price_cents'], row['tax_code'], rate_for(row, modality), int(row['tax_status'] == 'verified')
        charge_id = db.execute('''INSERT INTO erp_charges(account_id,order_id,product_id,name,quantity,price_cents,created,tax_code,tax_rate_bp,modality,tax_verified)
                      VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
                   (account_id, order_id, row['product_id'], row['product'], row['qty'], price, time.time(), code, rate, modality, verified)).lastrowid
        if frozen:
            for extra in frozen['supplements']:
                db.execute('INSERT INTO erp_charge_supplements VALUES(?,?,?,?)', (charge_id, extra['id'], extra['name'], extra['price_cents']))
            continue
        for supplement_id in item.get('supplements', []):
            extra = db.execute('SELECT * FROM erp_supplements WHERE id=? AND active=1', (supplement_id,)).fetchone()
            if not extra:
                raise RequestError('Suplemento desconocido', 400)
            db.execute('INSERT INTO erp_charge_supplements VALUES(?,?,?,?)',
                       (charge_id, extra['id'], extra['name'], extra['price_cents']))
    return account_id


@blueprint.before_request
def require_simulation():
    from server import RequestError
    if not current_app.config.get('ERP_SIMULATION'):
        raise RequestError('ERP de simulación no disponible', 404)
    if g.actor['role'] not in ('admin', 'waiter'):
        raise RequestError('Sin permiso de acceso al ERP', 403)


@blueprint.get('/status')
def status():
    from server import conn
    with conn() as db:
        manager = g.actor['role']=='admin' or bool(db.execute("SELECT 1 FROM erp_permissions WHERE user_id=? AND permission='manager'",(g.actor['id'],)).fetchone())
        from erp_pos import can_charge
        cashier = can_charge(db)
    return jsonify(simulation=True, fiscal=False, payments='simulated', manager=manager, cashier=cashier,
                   can_cancel=g.actor['role']=='admin' or bool(g.actor['can_cancel']), username=g.actor['username'])


def require_manager(db):
    from server import RequestError
    user=db.execute('''SELECT u.id,u.role FROM auth_sessions s JOIN users u ON u.id=s.user_id
                       WHERE s.token_hash=? AND s.expires>? AND u.enabled=1''',(g.actor['token_hash'],time.time())).fetchone()
    if not user:raise RequestError('La sesión ha caducado o se ha revocado',401)
    if user['role']!='admin' and not db.execute("SELECT 1 FROM erp_permissions WHERE user_id=? AND permission='manager'",(user['id'],)).fetchone():
        raise RequestError('Se requiere permiso de encargado',403)


@blueprint.post('/permissions/manager')
def set_manager():
    from server import conn, LOCK, RequestError, event, integer
    if g.actor['role']!='admin':raise RequestError('Solo administración puede cambiar permisos',403)
    request_id=request.headers.get('X-Request-ID','')
    if not re.fullmatch(r'[A-Za-z0-9_-]{16,100}',request_id):raise RequestError('Falta identificador de acción válido')
    data=request.get_json()
    if not isinstance(data,dict) or set(data)!={'user_id','enabled'} or type(data['enabled']) is not bool:raise RequestError('Permiso inválido')
    integer(data['user_id'],'Usuario',1)
    payload=json.dumps(data,sort_keys=True,separators=(',',':'))
    g.request_id=request_id
    with LOCK,conn() as db:
        db.execute('BEGIN IMMEDIATE')
        valid=db.execute("SELECT 1 FROM auth_sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires>? AND u.enabled=1 AND u.role='admin'",(g.actor['token_hash'],time.time())).fetchone()
        if not valid:raise RequestError('La sesión ha caducado o se ha revocado',401)
        receipt=db.execute('SELECT * FROM action_receipts WHERE actor_id=? AND request_id=?',(g.actor['id'],request_id)).fetchone()
        if receipt:
            if receipt['path']!=request.path or receipt['payload']!=payload:raise RequestError('Identificador ya usado para otra acción',409)
            return jsonify(json.loads(receipt['result']))
        user=db.execute("SELECT id,username FROM users WHERE id=? AND role='waiter' AND enabled=1",(data['user_id'],)).fetchone()
        if not user:raise RequestError('Camarero no disponible',404)
        if data['enabled']:db.execute("INSERT OR IGNORE INTO erp_permissions VALUES(?,'manager')",(user['id'],))
        else:db.execute("DELETE FROM erp_permissions WHERE user_id=? AND permission='manager'",(user['id'],))
        event(db,'erp_manager_permission',{'user_id':user['id'],'username':user['username'],'enabled':data['enabled']})
        result={'ok':True,'enabled':data['enabled']}
        db.execute('INSERT INTO action_receipts VALUES(?,?,?,?,?)',(g.actor['id'],request_id,request.path,payload,json.dumps(result)))
        db.execute("UPDATE app_meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")
    return jsonify(result)


@blueprint.get('/permissions/manager')
def list_managers():
    from server import conn, RequestError
    if g.actor['role']!='admin':raise RequestError('Solo administración consulta permisos',403)
    with conn() as db:
        rows=db.execute('''SELECT u.id,u.username,EXISTS(SELECT 1 FROM erp_permissions p
                           WHERE p.user_id=u.id AND p.permission='manager') AS manager,
                           EXISTS(SELECT 1 FROM erp_permissions p WHERE p.user_id=u.id AND p.permission='cashier') AS cashier,
                           EXISTS(SELECT 1 FROM erp_permissions p WHERE p.user_id=u.id AND p.permission='reservations') AS reservations
                           FROM users u WHERE u.role='waiter' AND u.enabled=1 ORDER BY u.username''').fetchall()
        return jsonify(users=[dict(row) for row in rows])


@blueprint.get('/products')
def products():
    from server import conn
    with conn() as db:
        rows = db.execute('SELECT id,name,station,destination,category,price_cents FROM erp_products WHERE active=1 ORDER BY sort_order,id').fetchall()
        extras = db.execute('SELECT id,name,price_cents FROM erp_supplements WHERE active=1 ORDER BY name').fetchall()
        from erp_pos import categories
        return jsonify(products=[dict(row) for row in rows], supplements=[dict(row) for row in extras], categories=categories(db), simulation=True)


def totals(db, account_id):
    charged = db.execute('''SELECT COALESCE(SUM(c.quantity*(c.price_cents+
        COALESCE((SELECT SUM(e.price_cents) FROM erp_charge_supplements e WHERE e.charge_id=c.id),0))),0)
        FROM erp_charges c WHERE c.account_id=?''', (account_id,)).fetchone()[0]
    corrections = db.execute('''SELECT COALESCE(SUM(x.amount_cents),0) FROM erp_corrections x
                                JOIN erp_charges c ON c.id=x.charge_id WHERE c.account_id=?''', (account_id,)).fetchone()[0]
    paid = db.execute('SELECT COALESCE(SUM(amount_cents),0) FROM erp_payments WHERE account_id=?', (account_id,)).fetchone()[0]
    refunds = db.execute('''SELECT COALESCE(SUM(r.amount_cents),0) FROM erp_refunds r
                            JOIN erp_payments p ON p.id=r.payment_id WHERE p.account_id=?''', (account_id,)).fetchone()[0]
    return charged-corrections, paid-refunds


def balance(db, account_id, charged, paid):
    incident = db.execute('SELECT resolution FROM erp_incidents WHERE account_id=?', (account_id,)).fetchone()
    return 0 if incident and incident['resolution']=='waived' else charged-paid


def cancel_pending_charge(db, order_id, actor_id):
    """T20 completo: solo líneas inequívocamente no cobradas, con saldo no negativo."""
    from server import RequestError
    charge = db.execute('SELECT c.*,a.status FROM erp_charges c JOIN erp_accounts a ON a.id=c.account_id WHERE c.order_id=?', (order_id,)).fetchone()
    if not charge:
        raise RequestError('La línea histórica no tiene cargo de simulación', 409)
    if charge['status'] != 'open':
        raise RequestError('El cargo requiere corrección autorizada', 409)
    if db.execute('SELECT 1 FROM erp_corrections WHERE charge_id=?', (charge['id'],)).fetchone():
        raise RequestError('El cargo ya fue anulado', 409)
    paid_units = db.execute('SELECT COALESCE(SUM(units),0) FROM erp_payment_units WHERE charge_id=?', (charge['id'],)).fetchone()[0]
    unallocated = db.execute('''SELECT 1 FROM erp_payments p WHERE p.account_id=?
                                 AND NOT EXISTS(SELECT 1 FROM erp_payment_units u WHERE u.payment_id=p.id) LIMIT 1''', (charge['account_id'],)).fetchone()
    if paid_units or unallocated:
        raise RequestError('No se puede anular una línea cobrada o con asignación incierta', 409)
    extras = db.execute('SELECT COALESCE(SUM(price_cents),0) FROM erp_charge_supplements WHERE charge_id=?', (charge['id'],)).fetchone()[0]
    amount = charge['quantity']*(charge['price_cents']+extras)
    charged, paid = totals(db,charge['account_id'])
    if amount > charged-paid:
        raise RequestError('La anulación dejaría la cuenta sobrepagada', 409)
    db.execute('INSERT INTO erp_corrections(charge_id,kind,quantity,amount_cents,actor_id,created) VALUES(?,?,?,?,?,?)',
               (charge['id'],'cancel',charge['quantity'],amount,actor_id,time.time()))
    if charged-paid == amount:
        db.execute("UPDATE erp_accounts SET status='settled',settled=? WHERE id=?", (time.time(),charge['account_id']))


def debt_block(db, session_id):
    """Motivo por el que una visita no puede cerrarse con normalidad por deuda, o None.

    Lo usan PDA y TPV a través de /api/close-table: mismo núcleo, misma regla."""
    for account in db.execute("SELECT id,status FROM erp_accounts WHERE session_id=? AND status='open'", (session_id,)).fetchall():
        charged, paid = totals(db, account['id'])
        pending = balance(db, account['id'], charged, paid)
        if pending > 0:
            return ('No se puede cerrar: la mesa tiene una deuda pendiente de %.2f €. '
                    'Cóbrala o solicita la liberación por impago desde el ERP.' % (pending / 100))
        return 'No se puede cerrar: cuenta pendiente de resolver en ERP'
    return None


def line_status(order, batch):
    if order['cancelled'] is not None:
        return 'cancelled'
    if order['picked'] is not None:
        return 'served'
    if order['station'] == 'montaditos' and batch is not None:
        if batch['manual_pause']:
            return 'paused'
        if not batch['activated']:
            return 'waiting'
    return 'pending'


def unit_price(db, charge_id, price_cents):
    return price_cents + db.execute('SELECT COALESCE(SUM(price_cents),0) FROM erp_charge_supplements WHERE charge_id=?', (charge_id,)).fetchone()[0]


def table_debts(db):
    """Deuda de impagos sin resolver por mesa (la mesa ya está liberada)."""
    debts = {}
    for row in db.execute('''SELECT a.id,s.table_no FROM erp_accounts a JOIN table_sessions s ON s.id=a.session_id
                             JOIN erp_incidents i ON i.account_id=a.id WHERE a.status='incident' AND i.resolution IS NULL''').fetchall():
        charged, paid = totals(db, row['id'])
        owed = balance(db, row['id'], charged, paid)
        if owed > 0:
            entry = debts.setdefault(row['table_no'], {'cents': 0, 'accounts': []})
            entry['cents'] += owed
            entry['accounts'].append({'account_id': row['id'], 'balance_cents': owed})
    return debts


def current_account(db, session_id):
    return db.execute("SELECT * FROM erp_accounts WHERE session_id=? ORDER BY (status='open') DESC,id DESC LIMIT 1", (session_id,)).fetchone()


def account_brief(db, account):
    if account is None:
        return None
    charged, paid = totals(db, account['id'])
    return {'id': account['id'], 'status': account['status'], 'charged_cents': charged,
            'paid_cents': paid, 'balance_cents': balance(db, account['id'], charged, paid)}


@blueprint.get('/tables')
def tables():
    """Vista TPV de todas las mesas: estado, preparación pendiente, saldo y deuda."""
    from server import conn
    with conn() as db:
        db.execute('BEGIN')
        meta = dict(db.execute('SELECT key,value FROM app_meta').fetchall())
        epochs = dict(db.execute('SELECT table_no,generation FROM table_epochs').fetchall())
        sessions = {row['table_no']: row for row in db.execute('SELECT * FROM table_sessions WHERE closed IS NULL').fetchall()}
        debts = table_debts(db)
        result = []
        for info in db.execute('SELECT * FROM erp_tables WHERE active=1 ORDER BY sort_order,table_no').fetchall():
            number = info['table_no']
            entry = {'table': number, 'zone': info['zone'], 'label': info['label'], 'shape': info['shape'], 'x': info['x'], 'y': info['y'], 'w': info['w'], 'h': info['h'],
                     'table_version': epochs.get(number, 0), 'session_id': None, 'status': 'free',
                     'pending': {'cocina': 0, 'montaditos': 0, 'barra': 0}, 'pending_bar': {'bebidas': 0, 'tapas': 0}, 'commands': 0, 'opened': None,
                     'account_id': None, 'charged_cents': 0, 'paid_cents': 0, 'balance_cents': 0,
                     'debt_cents': debts.get(number, {}).get('cents', 0)}
            session = sessions.get(number)
            if session:
                entry.update(session_id=session['id'], opened=session['opened'])
                for row in db.execute('''SELECT o.station,COUNT(*) n FROM orders o JOIN command_headers h ON h.id=o.command_id
                                         WHERE h.session_id=? AND o.picked IS NULL AND o.cancelled IS NULL GROUP BY o.station''', (session['id'],)).fetchall():
                    entry['pending'][row['station']] = row['n']
                for row in db.execute('''SELECT COALESCE(o.destination,'bebidas') d,COUNT(*) n FROM orders o JOIN command_headers h ON h.id=o.command_id
                                         WHERE h.session_id=? AND o.station='barra' AND o.picked IS NULL AND o.cancelled IS NULL GROUP BY d''', (session['id'],)).fetchall():
                    entry['pending_bar'][row['d']] = row['n']
                entry['commands'] = db.execute('SELECT COUNT(*) FROM command_headers WHERE session_id=?', (session['id'],)).fetchone()[0]
                brief = account_brief(db, current_account(db, session['id']))
                if brief:
                    entry.update(account_id=brief['id'], charged_cents=brief['charged_cents'],
                                 paid_cents=brief['paid_cents'], balance_cents=brief['balance_cents'])
                if sum(entry['pending'].values()):
                    entry['status'] = 'preparing'
                elif entry['balance_cents'] > 0:
                    entry['status'] = 'to_charge'
                elif brief:
                    entry['status'] = 'paid'
                else:
                    entry['status'] = 'open'
            elif entry['debt_cents']:
                entry['status'] = 'debt'
            result.append(entry)
        return jsonify(tables=result, revision=int(meta['revision']), instance_id=meta['instance_id'])


@blueprint.get('/tables/<int:number>')
def table_detail(number):
    """Todo lo que el TPV necesita de una mesa: comandas, líneas, notas, estados y cuenta."""
    from server import conn, RequestError
    with conn() as db:
        db.execute('BEGIN')
        info = db.execute('SELECT * FROM erp_tables WHERE table_no=?', (number,)).fetchone()
        if info is None:
            raise RequestError('Mesa no válida', 404)
        revision = int(db.execute("SELECT value FROM app_meta WHERE key='revision'").fetchone()[0])
        version = db.execute('SELECT generation FROM table_epochs WHERE table_no=?', (number,)).fetchone()
        session = db.execute('SELECT * FROM table_sessions WHERE table_no=? AND closed IS NULL', (number,)).fetchone()
        detail = {'table': number, 'zone': info['zone'], 'label': info['label'], 'active': bool(info['active']),
                  'table_version': version[0] if version else 0, 'revision': revision,
                  'session': dict(session) if session else None, 'commands': [], 'account': None,
                  'debts': table_debts(db).get(number, {}).get('accounts', []), 'pending_lines': 0}
        if session:
            batches = {row['id']: row for row in db.execute('SELECT * FROM batches WHERE session_id=?', (session['id'],)).fetchall()}
            for header in db.execute('SELECT * FROM command_headers WHERE session_id=? ORDER BY id', (session['id'],)).fetchall():
                lines = []
                for o in db.execute('''SELECT o.*,c.id AS charge_id,c.price_cents AS charge_price FROM orders o
                                       LEFT JOIN erp_charges c ON c.order_id=o.id WHERE o.command_id=? ORDER BY o.id''', (header['id'],)).fetchall():
                    unit = unit_price(db, o['charge_id'], o['charge_price']) if o['charge_id'] else None
                    lines.append({'id': o['id'], 'product': o['product'], 'qty': o['qty'], 'note': o['note'],
                                  'station': o['station'], 'destination': o['destination'], 'status': line_status(o, batches.get(o['batch'])),
                                  'version': o['version'], 'unit_cents': unit,
                                  'total_cents': unit * o['qty'] if unit is not None else None,
                                  'picked': o['picked'], 'cancelled': o['cancelled'], 'cancel_reason': o['cancel_reason']})
                detail['commands'].append({'id': header['id'], 'created': header['created'], 'lines': lines})
            detail['account'] = account_brief(db, current_account(db, session['id']))
            detail['pending_lines'] = sum(1 for c in detail['commands'] for l in c['lines'] if l['status'] in ('pending', 'waiting', 'paused'))
        return jsonify(detail)


@blueprint.get('/live')
def live():
    """Actividad operativa para el panel del ERP."""
    from server import conn
    with conn() as db:
        db.execute('BEGIN')
        pending = {'cocina': 0, 'montaditos': 0, 'barra': 0}
        for row in db.execute('''SELECT o.station,COUNT(*) n FROM orders o JOIN command_headers h ON h.id=o.command_id
                                 JOIN table_sessions s ON s.id=h.session_id
                                 WHERE s.closed IS NULL AND o.picked IS NULL AND o.cancelled IS NULL GROUP BY o.station''').fetchall():
            pending[row['station']] = row['n']
        pending_bar = {'bebidas': 0, 'tapas': 0}
        for row in db.execute('''SELECT COALESCE(o.destination,'bebidas') d,COUNT(*) n FROM orders o JOIN command_headers h ON h.id=o.command_id
                                 JOIN table_sessions s ON s.id=h.session_id WHERE s.closed IS NULL AND o.station='barra'
                                 AND o.picked IS NULL AND o.cancelled IS NULL GROUP BY d''').fetchall():
            pending_bar[row['d']] = row['n']
        methods = {'cash': 0, 'card': 0}
        for row in db.execute('SELECT method,SUM(amount_cents) n FROM erp_payments GROUP BY method').fetchall():
            methods[row['method']] = row['n']
        for row in db.execute('SELECT p.method,SUM(r.amount_cents) n FROM erp_refunds r JOIN erp_payments p ON p.id=r.payment_id GROUP BY p.method').fetchall():
            methods[row['method']] -= row['n']
        return jsonify(open_tables=db.execute('SELECT COUNT(*) FROM table_sessions WHERE closed IS NULL AND table_no<9000').fetchone()[0],
                       takeaways_open=db.execute("SELECT COUNT(*) FROM erp_takeaways WHERE status IN ('scheduled','preparing','ready','no_show')").fetchone()[0],
                       pending=pending, pending_bar=pending_bar, net_by_method=methods,
                       commands=db.execute('SELECT COUNT(*) FROM command_headers').fetchone()[0],
                       debts=sum(entry['cents'] for entry in table_debts(db).values()),
                       revision=int(db.execute("SELECT value FROM app_meta WHERE key='revision'").fetchone()[0]))


@blueprint.get('/accounts')
def accounts():
    from server import conn, integer, RequestError
    try:
        after = int(request.args.get('after', '0'))
    except ValueError as exc:
        raise RequestError('Cursor inválido') from exc
    integer(after, 'Cursor', 0)
    with conn() as db:
        rows = db.execute('''SELECT a.id,a.session_id,a.status,a.created,s.table_no,i.resolution,
                   COALESCE(SUM(c.quantity*(c.price_cents+COALESCE((SELECT SUM(e.price_cents) FROM erp_charge_supplements e WHERE e.charge_id=c.id),0))),0) AS charged_cents
                   FROM erp_accounts a JOIN table_sessions s ON s.id=a.session_id
                   LEFT JOIN erp_incidents i ON i.account_id=a.id
                   LEFT JOIN erp_charges c ON c.account_id=a.id
                   WHERE a.id>? GROUP BY a.id ORDER BY a.id LIMIT 100''', (after,)).fetchall()
        result = [dict(row) for row in rows]
        for row in result:
            charged, paid = totals(db, row['id'])
            row['charged_cents'] = charged
            row['paid_cents'] = paid
            row['balance_cents'] = balance(db, row['id'], charged, paid)
        # El resumen cubre todas las cuentas, incluso cuando la lista está paginada.
        all_accounts = db.execute('SELECT id,status FROM erp_accounts').fetchall()
        summary = {'open':0, 'incidents':0, 'charged_cents':0, 'paid_cents':0, 'balance_cents':0, 'waived_cents':0, 'count':len(all_accounts)}
        for account in all_accounts:
            charged, paid = totals(db, account['id'])
            summary['open'] += int(account['status']=='open')
            summary['charged_cents'] += charged
            summary['paid_cents'] += paid
            outstanding = balance(db,account['id'],charged,paid)
            summary['balance_cents'] += outstanding
            if account['status']=='incident' and outstanding>0:summary['incidents']+=1
            if account['status']=='incident' and outstanding==0 and charged>paid:summary['waived_cents']+=charged-paid
        summary['refunds_cents']=db.execute('SELECT COALESCE(SUM(amount_cents),0) FROM erp_refunds').fetchone()[0]
        summary['gross_paid_cents']=summary['paid_cents']+summary['refunds_cents']
        summary['corrections_cents']=db.execute('SELECT COALESCE(SUM(amount_cents),0) FROM erp_corrections').fetchone()[0]
        summary['gross_charged_cents']=summary['charged_cents']+summary['corrections_cents']
        return jsonify(accounts=result, summary=summary, next_after=rows[-1]['id'] if rows else after)


@blueprint.get('/accounts/<int:account_id>')
def account_detail(account_id):
    from server import conn, RequestError
    with conn() as db:
        account = db.execute('''SELECT a.*,s.table_no FROM erp_accounts a
                                JOIN table_sessions s ON s.id=a.session_id WHERE a.id=?''', (account_id,)).fetchone()
        if account is None:
            raise RequestError('Cuenta no encontrada', 404)
        charges = [dict(row) for row in db.execute('''SELECT c.*,o.picked FROM erp_charges c
                    JOIN orders o ON o.id=c.order_id WHERE c.account_id=? ORDER BY c.id''', (account_id,))]
        for charge in charges:
            charge['supplements'] = [dict(row) for row in db.execute('SELECT name,price_cents FROM erp_charge_supplements WHERE charge_id=?', (charge['id'],))]
            allocated = db.execute('SELECT COALESCE(SUM(units),0) FROM erp_payment_units WHERE charge_id=?', (charge['id'],)).fetchone()[0]
            refunded = db.execute('''SELECT COALESCE(SUM(r.units),0) FROM erp_refunds r
                JOIN erp_payment_units u ON u.payment_id=r.payment_id AND u.charge_id=r.charge_id
                WHERE r.charge_id=?''', (charge['id'],)).fetchone()[0]
            charge['paid_units'] = allocated-refunded
            charge['cancelled_units'] = db.execute('SELECT COALESCE(SUM(quantity),0) FROM erp_corrections WHERE charge_id=?', (charge['id'],)).fetchone()[0]
        total, paid = totals(db, account_id)
        payments = [dict(row) for row in db.execute('''SELECT p.id,p.method,p.amount_cents,p.created,p.cash_session_id,users.username AS actor,
                    EXISTS(SELECT 1 FROM erp_payment_units u WHERE u.payment_id=p.id) AS by_units
                    FROM erp_payments p JOIN users ON users.id=p.actor_id WHERE p.account_id=? ORDER BY p.id''', (account_id,))]
        refunds = [dict(row) for row in db.execute('''SELECT r.* FROM erp_refunds r JOIN erp_payments p ON p.id=r.payment_id
                   WHERE p.account_id=? ORDER BY r.id''', (account_id,))]
        refundable = [dict(row) for row in db.execute('''SELECT u.payment_id,u.charge_id,c.name,p.method,o.picked,c.quantity,
                      u.units-COALESCE((SELECT SUM(r.units) FROM erp_refunds r WHERE r.payment_id=u.payment_id AND r.charge_id=u.charge_id),0) AS remaining
                      FROM erp_payment_units u JOIN erp_payments p ON p.id=u.payment_id
                      JOIN erp_charges c ON c.id=u.charge_id JOIN orders o ON o.id=c.order_id
                      WHERE p.account_id=? AND o.cancelled IS NULL ORDER BY u.payment_id,u.charge_id''', (account_id,))]
        refundable = [row for row in refundable if row['remaining']>0 and (row['picked'] is not None or row['remaining']==row['quantity'])]
        for row in refundable:
            row['whole_only'] = row['picked'] is None
        for payment in payments:
            if payment['by_units']:
                continue
            returned = sum(r['amount_cents'] for r in refunds if r['payment_id']==payment['id'])
            available = payment['amount_cents']-returned
            for charge in charges:
                order = db.execute('SELECT picked,cancelled FROM orders WHERE id=?', (charge['order_id'],)).fetchone()
                price = charge['price_cents'] + sum(e['price_cents'] for e in charge['supplements'])
                remaining = min(charge['quantity']-charge['cancelled_units'], available//price) if order['cancelled'] is None and price else 0
                if remaining>0 and (order['picked'] is not None or remaining==charge['quantity']):
                    refundable.append({'payment_id':payment['id'],'charge_id':charge['id'],
                                       'name':charge['name'],'method':payment['method'],'remaining':remaining,
                                       'whole_only':order['picked'] is None})
        incident = db.execute('SELECT * FROM erp_incidents WHERE account_id=?',(account_id,)).fetchone()
        return jsonify(account=dict(account), charges=charges, payments=payments, refunds=refunds,
                       incident=dict(incident) if incident else None, refundable=refundable,
                       charged_cents=total, paid_cents=paid, balance_cents=balance(db,account_id,total,paid))


@blueprint.post('/accounts/<int:account_id>/payments')
def pay(account_id):
    from server import conn, LOCK, RequestError, event, integer
    request_id = request.headers.get('X-Request-ID', '')
    if not re.fullmatch(r'[A-Za-z0-9_-]{16,100}', request_id):
        raise RequestError('Falta identificador de acción válido')
    data = request.get_json()
    if not isinstance(data, dict) or not {'method', 'amount_cents'} <= set(data) or set(data) - {'method', 'amount_cents', 'units'}:
        raise RequestError('Datos de cobro inválidos')
    if data['method'] not in ('cash', 'card'):
        raise RequestError('Método de cobro inválido')
    amount = integer(data['amount_cents'], 'Importe', 1, 100000000)
    units = data.get('units')
    if units is not None:
        if not isinstance(units,list) or not 1 <= len(units) <= 40:
            raise RequestError('Selecciona unidades válidas')
        for unit in units:
            if not isinstance(unit,dict) or set(unit)!={'charge_id','units'}:
                raise RequestError('Selección de unidades inválida')
            integer(unit['charge_id'],'Cargo',1)
            integer(unit['units'],'Unidades',1,99)
        if len({u['charge_id'] for u in units}) != len(units):
            raise RequestError('Cargo repetido')
    payload = json.dumps(data, sort_keys=True, separators=(',', ':'))
    path = request.path
    g.request_id = request_id
    with LOCK, conn() as db:
        db.execute('BEGIN IMMEDIATE')
        valid = db.execute("SELECT 1 FROM auth_sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires>? AND u.enabled=1 AND u.role IN ('admin','waiter')", (g.actor['token_hash'], time.time())).fetchone()
        if not valid:
            raise RequestError('La sesión ha caducado o se ha revocado', 401)
        from erp_pos import can_charge
        if not can_charge(db):
            raise RequestError('Sin permiso de cobro. Pídelo a administración.', 403)
        receipt = db.execute('SELECT * FROM action_receipts WHERE actor_id=? AND request_id=?', (g.actor['id'], request_id)).fetchone()
        if receipt:
            if receipt['path'] != path or receipt['payload'] != payload:
                raise RequestError('Identificador ya usado para otra acción', 409)
            return jsonify(json.loads(receipt['result']))
        account = db.execute('SELECT * FROM erp_accounts WHERE id=?', (account_id,)).fetchone()
        incident = db.execute('SELECT * FROM erp_incidents WHERE account_id=?', (account_id,)).fetchone()
        if not account or (account['status'] != 'open' and not (account['status']=='incident' and incident and incident['resolution'] is None)):
            raise RequestError('Cuenta no disponible para cobro', 409)
        from erp_takeaway import is_takeaway_table
        owner = db.execute('SELECT table_no FROM table_sessions WHERE id=?', (account['session_id'],)).fetchone()
        if owner and is_takeaway_table(owner['table_no']):
            raise RequestError('Un pedido para llevar solo se cobra al entregarlo (Para llevar › Cobrar y entregar)', 409)
        charged, paid = totals(db, account_id)
        if amount > charged-paid:
            raise RequestError('El cobro supera el saldo pendiente', 409)
        previous = db.execute('''SELECT p.id,EXISTS(SELECT 1 FROM erp_payment_units u WHERE u.payment_id=p.id) AS by_units
                                 FROM erp_payments p WHERE p.account_id=?''', (account_id,)).fetchall()
        if previous and any(bool(p['by_units']) != (units is not None) for p in previous):
            raise RequestError('La cuenta ya utiliza otro modo de asignación de cobros', 409)
        if units is not None:
            expected = 0
            for unit in units:
                charge = db.execute('SELECT * FROM erp_charges WHERE id=? AND account_id=?', (unit['charge_id'],account_id)).fetchone()
                if not charge:
                    raise RequestError('Cargo no pertenece a la cuenta', 409)
                used = db.execute('SELECT COALESCE(SUM(units),0) FROM erp_payment_units WHERE charge_id=?', (charge['id'],)).fetchone()[0]
                used -= db.execute('''SELECT COALESCE(SUM(r.units),0) FROM erp_refunds r JOIN erp_payment_units u
                                      ON u.payment_id=r.payment_id AND u.charge_id=r.charge_id WHERE r.charge_id=?''', (charge['id'],)).fetchone()[0]
                cancelled = db.execute('SELECT COALESCE(SUM(quantity),0) FROM erp_corrections WHERE charge_id=?', (charge['id'],)).fetchone()[0]
                if unit['units'] > charge['quantity']-used-cancelled:
                    raise RequestError('Unidades superiores al pendiente', 409)
                extra = db.execute('SELECT COALESCE(SUM(price_cents),0) FROM erp_charge_supplements WHERE charge_id=?', (charge['id'],)).fetchone()[0]
                expected += unit['units']*(charge['price_cents']+extra)
            if amount != expected:
                raise RequestError('El importe no coincide con las unidades', 409)
        cash_session = db.execute('SELECT id FROM erp_cash_sessions WHERE closed IS NULL').fetchone()
        if not cash_session:raise RequestError('No hay turno de simulación abierto',409)
        payment_id = db.execute('INSERT INTO erp_payments(account_id,method,amount_cents,actor_id,created,cash_session_id) VALUES(?,?,?,?,?,?)',
                                (account_id, data['method'], amount, g.actor['id'], time.time(),cash_session['id'])).lastrowid
        if units is not None:
            db.executemany('INSERT INTO erp_payment_units(payment_id,charge_id,units) VALUES(?,?,?)',
                           [(payment_id, unit['charge_id'], unit['units']) for unit in units])
        balance = charged-paid-amount
        if balance == 0:
            db.execute("UPDATE erp_accounts SET status='settled',settled=? WHERE id=?", (time.time(), account_id))
            if incident:
                db.execute("UPDATE erp_incidents SET resolution='paid',resolved_by=?,resolved_at=? WHERE id=?",(g.actor['id'],time.time(),incident['id']))
        event(db, 'erp_payment', {'account_id': account_id, 'payment_id': payment_id, 'method': data['method'], 'amount_cents': amount})
        result = {'ok': True, 'payment_id': payment_id, 'balance_cents': balance, 'simulation': True}
        db.execute('INSERT INTO action_receipts VALUES(?,?,?,?,?)', (g.actor['id'], request_id, path, payload, json.dumps(result)))
        db.execute("UPDATE app_meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")
    return jsonify(result)


@blueprint.post('/accounts/<int:account_id>/corrections')
def correct_served(account_id):
    """Anula unidades servidas y no cobradas, sin modificar la línea original."""
    from server import conn, LOCK, RequestError, event, integer
    with conn() as db:require_manager(db)
    request_id=request.headers.get('X-Request-ID','')
    if not re.fullmatch(r'[A-Za-z0-9_-]{16,100}',request_id):raise RequestError('Falta identificador de acción válido')
    data=request.get_json()
    if not isinstance(data,dict) or set(data)!={'charge_id','units','reason'}:raise RequestError('Datos de corrección inválidos')
    integer(data['charge_id'],'Cargo',1);integer(data['units'],'Unidades',1,99)
    if not isinstance(data['reason'],str) or not data['reason'].strip() or len(data['reason'])>500:raise RequestError('Indica el motivo')
    payload=json.dumps(data,sort_keys=True,separators=(',',':'),ensure_ascii=False)
    g.request_id=request_id
    with LOCK,conn() as db:
        db.execute('BEGIN IMMEDIATE')
        require_manager(db)
        receipt=db.execute('SELECT * FROM action_receipts WHERE actor_id=? AND request_id=?',(g.actor['id'],request_id)).fetchone()
        if receipt:
            if receipt['path']!=request.path or receipt['payload']!=payload:raise RequestError('Identificador ya usado para otra acción',409)
            return jsonify(json.loads(receipt['result']))
        charge=db.execute('''SELECT c.*,o.picked,a.status FROM erp_charges c JOIN orders o ON o.id=c.order_id
                             JOIN erp_accounts a ON a.id=c.account_id WHERE c.id=? AND c.account_id=?''',(data['charge_id'],account_id)).fetchone()
        if not charge or charge['picked'] is None or charge['status']!='open':raise RequestError('Cargo servido no disponible',409)
        if db.execute('''SELECT 1 FROM erp_payments p WHERE p.account_id=? AND NOT EXISTS
                         (SELECT 1 FROM erp_payment_units u WHERE u.payment_id=p.id) LIMIT 1''',(account_id,)).fetchone():raise RequestError('Asignación de pago incierta',409)
        paid=db.execute('SELECT COALESCE(SUM(units),0) FROM erp_payment_units WHERE charge_id=?',(charge['id'],)).fetchone()[0]
        paid-=db.execute('SELECT COALESCE(SUM(units),0) FROM erp_refunds WHERE charge_id=?',(charge['id'],)).fetchone()[0]
        corrected=db.execute('SELECT COALESCE(SUM(quantity),0) FROM erp_corrections WHERE charge_id=?',(charge['id'],)).fetchone()[0]
        if data['units']>charge['quantity']-paid-corrected:raise RequestError('Unidades no disponibles para anular',409)
        extra=db.execute('SELECT COALESCE(SUM(price_cents),0) FROM erp_charge_supplements WHERE charge_id=?',(charge['id'],)).fetchone()[0]
        amount=data['units']*(charge['price_cents']+extra)
        charged,collected=totals(db,account_id)
        if amount>charged-collected:raise RequestError('La corrección dejaría saldo negativo',409)
        correction_id=db.execute('INSERT INTO erp_corrections(charge_id,kind,quantity,amount_cents,actor_id,created) VALUES(?,?,?,?,?,?)',
                      (charge['id'],'cancel',data['units'],amount,g.actor['id'],time.time())).lastrowid
        if amount==charged-collected:db.execute("UPDATE erp_accounts SET status='settled',settled=? WHERE id=?",(time.time(),account_id))
        event(db,'erp_correction',{'account_id':account_id,'charge_id':charge['id'],'units':data['units'],'amount_cents':amount,'reason':data['reason'].strip()})
        result={'ok':True,'correction_id':correction_id,'simulation':True}
        db.execute('INSERT INTO action_receipts VALUES(?,?,?,?,?)',(g.actor['id'],request_id,request.path,payload,json.dumps(result)))
        db.execute("UPDATE app_meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")
    return jsonify(result)


@blueprint.post('/accounts/<int:account_id>/incident')
def mark_incident(account_id):
    """Libera la mesa sin borrar ni saldar la deuda de su visita."""
    from server import conn, LOCK, RequestError, event
    # La liberación por impago requiere autorización de encargado/administración,
    # motivo y auditoría. Ni la PDA ni el TPV la ofrecen a un camarero sin permiso.
    with conn() as db:require_manager(db)
    request_id=request.headers.get('X-Request-ID','')
    if not re.fullmatch(r'[A-Za-z0-9_-]{16,100}',request_id):raise RequestError('Falta identificador de acción válido')
    data=request.get_json()
    if not isinstance(data,dict) or set(data)!={'reason'} or not isinstance(data['reason'],str) or not data['reason'].strip() or len(data['reason'])>500:
        raise RequestError('Indica el motivo de la incidencia')
    payload=json.dumps(data,sort_keys=True,separators=(',',':'),ensure_ascii=False)
    g.request_id=request_id
    with LOCK,conn() as db:
        db.execute('BEGIN IMMEDIATE')
        require_manager(db)
        receipt=db.execute('SELECT * FROM action_receipts WHERE actor_id=? AND request_id=?',(g.actor['id'],request_id)).fetchone()
        if receipt:
            if receipt['path']!=request.path or receipt['payload']!=payload:raise RequestError('Identificador ya usado para otra acción',409)
            return jsonify(json.loads(receipt['result']))
        account=db.execute('''SELECT a.*,s.table_no,s.closed FROM erp_accounts a JOIN table_sessions s ON s.id=a.session_id
                              WHERE a.id=?''',(account_id,)).fetchone()
        if not account or account['status']!='open' or account['closed'] is not None:raise RequestError('Cuenta o visita no disponibles',409)
        if account['table_no']>=9000:raise RequestError('Un pedido para llevar no recogido se marca desde Para llevar',409)
        charged,paid=totals(db,account_id)
        if charged<=paid:raise RequestError('La cuenta no tiene saldo pendiente',409)
        if db.execute('''SELECT 1 FROM orders o JOIN command_headers h ON h.id=o.command_id
                         WHERE h.session_id=? AND o.picked IS NULL AND o.cancelled IS NULL LIMIT 1''',(account['session_id'],)).fetchone():
            raise RequestError('No se puede liberar: quedan productos pendientes',409)
        incident_id=db.execute('''INSERT INTO erp_incidents(account_id,session_id,reason,marked_by,created)
                                  VALUES(?,?,?,?,?)''',(account_id,account['session_id'],data['reason'].strip(),g.actor['id'],time.time())).lastrowid
        db.execute("UPDATE erp_accounts SET status='incident' WHERE id=?",(account_id,))
        db.execute('UPDATE table_sessions SET closed=? WHERE id=?',(time.time(),account['session_id']))
        db.execute('UPDATE table_epochs SET generation=generation+1 WHERE table_no=?',(account['table_no'],))
        event(db,'erp_incident',{'account_id':account_id,'incident_id':incident_id,'table':account['table_no'],'session_id':account['session_id'],'reason':data['reason'].strip(),'balance_cents':charged-paid})
        result={'ok':True,'incident_id':incident_id,'balance_cents':charged-paid,'simulation':True}
        db.execute('INSERT INTO action_receipts VALUES(?,?,?,?,?)',(g.actor['id'],request_id,request.path,payload,json.dumps(result)))
        db.execute("UPDATE app_meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")
    return jsonify(result)


@blueprint.post('/accounts/<int:account_id>/waive')
def waive_incident(account_id):
    from server import conn, LOCK, RequestError, event
    with conn() as db:require_manager(db)
    request_id=request.headers.get('X-Request-ID','')
    if not re.fullmatch(r'[A-Za-z0-9_-]{16,100}',request_id):raise RequestError('Falta identificador de acción válido')
    data=request.get_json()
    if not isinstance(data,dict) or set(data)!={'reason'} or not isinstance(data['reason'],str) or not data['reason'].strip() or len(data['reason'])>500:raise RequestError('Indica el motivo de la resolución')
    payload=json.dumps(data,sort_keys=True,separators=(',',':'),ensure_ascii=False)
    g.request_id=request_id
    with LOCK,conn() as db:
        db.execute('BEGIN IMMEDIATE')
        require_manager(db)
        receipt=db.execute('SELECT * FROM action_receipts WHERE actor_id=? AND request_id=?',(g.actor['id'],request_id)).fetchone()
        if receipt:
            if receipt['path']!=request.path or receipt['payload']!=payload:raise RequestError('Identificador ya usado para otra acción',409)
            return jsonify(json.loads(receipt['result']))
        incident=db.execute('SELECT * FROM erp_incidents WHERE account_id=? AND resolution IS NULL',(account_id,)).fetchone()
        if not incident:raise RequestError('Incidencia no disponible',409)
        charged,paid=totals(db,account_id)
        db.execute("UPDATE erp_incidents SET resolution='waived',resolved_by=?,resolved_at=?,resolution_reason=? WHERE id=?",(g.actor['id'],time.time(),data['reason'].strip(),incident['id']))
        event(db,'erp_incident_waived',{'account_id':account_id,'incident_id':incident['id'],'amount_cents':charged-paid,'reason':data['reason'].strip()})
        result={'ok':True,'waived_cents':charged-paid,'simulation':True}
        db.execute('INSERT INTO action_receipts VALUES(?,?,?,?,?)',(g.actor['id'],request_id,request.path,payload,json.dumps(result)))
        db.execute("UPDATE app_meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")
    return jsonify(result)


@blueprint.post('/accounts/<int:account_id>/refunds')
def refund(account_id):
    """Corrección de unidades servidas y cobradas, vinculada al pago original."""
    from server import conn, LOCK, RequestError, event, integer, cancel_operational_line, reconcile
    with conn() as db:require_manager(db)
    request_id = request.headers.get('X-Request-ID', '')
    if not re.fullmatch(r'[A-Za-z0-9_-]{16,100}', request_id):
        raise RequestError('Falta identificador de acción válido')
    data = request.get_json()
    if not isinstance(data,dict) or set(data)!={'payment_id','charge_id','units','reason'}:
        raise RequestError('Datos de devolución inválidos')
    integer(data['payment_id'],'Pago',1)
    integer(data['charge_id'],'Cargo',1)
    integer(data['units'],'Unidades',1,99)
    if not isinstance(data['reason'],str) or not data['reason'].strip() or len(data['reason'])>500:
        raise RequestError('Indica el motivo de la devolución')
    payload=json.dumps(data,sort_keys=True,separators=(',',':'),ensure_ascii=False)
    g.request_id=request_id
    with LOCK, conn() as db:
        db.execute('BEGIN IMMEDIATE')
        require_manager(db)
        receipt=db.execute('SELECT * FROM action_receipts WHERE actor_id=? AND request_id=?',(g.actor['id'],request_id)).fetchone()
        if receipt:
            if receipt['path']!=request.path or receipt['payload']!=payload:raise RequestError('Identificador ya usado para otra acción',409)
            return jsonify(json.loads(receipt['result']))
        charge=db.execute('''SELECT c.*,o.picked,o.cancelled FROM erp_charges c JOIN orders o ON o.id=c.order_id
                             WHERE c.id=? AND c.account_id=?''',(data['charge_id'],account_id)).fetchone()
        if not charge or charge['cancelled'] is not None:
            raise RequestError('Cargo no disponible',409)
        payment=db.execute('SELECT * FROM erp_payments WHERE id=? AND account_id=?',(data['payment_id'],account_id)).fetchone()
        if not payment:raise RequestError('El pago no pertenece a la cuenta',409)
        allocation=db.execute('SELECT units FROM erp_payment_units WHERE payment_id=? AND charge_id=?',
                              (data['payment_id'],charge['id'])).fetchone()
        has_units=db.execute('SELECT 1 FROM erp_payment_units WHERE payment_id=? LIMIT 1',(data['payment_id'],)).fetchone()
        if has_units and not allocation:raise RequestError('El pago no asigna unidades a este cargo',409)
        refunded=db.execute('SELECT COALESCE(SUM(units),0) FROM erp_refunds WHERE payment_id=? AND charge_id=?',(data['payment_id'],charge['id'])).fetchone()[0]
        corrected=db.execute('SELECT COALESCE(SUM(quantity),0) FROM erp_corrections WHERE charge_id=?',(charge['id'],)).fetchone()[0]
        units=data['units']
        if charge['picked'] is None and (units != charge['quantity'] or corrected):
            raise RequestError('La línea pendiente solo se puede anular completa',409)
        if (allocation and units>allocation['units']-refunded) or units>charge['quantity']-corrected:
            raise RequestError('Las unidades superan el límite de devolución',409)
        extras=db.execute('SELECT COALESCE(SUM(price_cents),0) FROM erp_charge_supplements WHERE charge_id=?',(charge['id'],)).fetchone()[0]
        amount=units*(charge['price_cents']+extras)
        if amount<=0:raise RequestError('Importe de devolución inválido',409)
        already=db.execute('SELECT COALESCE(SUM(amount_cents),0) FROM erp_refunds WHERE payment_id=?',(payment['id'],)).fetchone()[0]
        if amount>payment['amount_cents']-already:raise RequestError('La devolución supera el pago seleccionado',409)
        cash_session=db.execute('SELECT id FROM erp_cash_sessions WHERE closed IS NULL').fetchone()
        if not cash_session:raise RequestError('No hay turno de simulación abierto',409)
        refund_id=db.execute('''INSERT INTO erp_refunds(payment_id,charge_id,units,amount_cents,reason,actor_id,created,cash_session_id)
                                VALUES(?,?,?,?,?,?,?,?)''',(data['payment_id'],charge['id'],units,amount,data['reason'].strip(),g.actor['id'],time.time(),cash_session['id'])).lastrowid
        db.execute('INSERT INTO erp_corrections(charge_id,kind,quantity,amount_cents,actor_id,created) VALUES(?,?,?,?,?,?)',
                   (charge['id'],'cancel',units,amount,g.actor['id'],time.time()))
        if charge['picked'] is None:
            order=db.execute('SELECT * FROM orders WHERE id=?',(charge['order_id'],)).fetchone()
            cancel_operational_line(db,order,'other',data['reason'].strip())
            reconcile(db)
        event(db,'erp_refund',{'account_id':account_id,'refund_id':refund_id,'payment_id':data['payment_id'],'charge_id':charge['id'],'units':units,'amount_cents':amount,'reason':data['reason'].strip()})
        result={'ok':True,'refund_id':refund_id,'amount_cents':amount,'simulation':True}
        db.execute('INSERT INTO action_receipts VALUES(?,?,?,?,?)',(g.actor['id'],request_id,request.path,payload,json.dumps(result)))
        db.execute("UPDATE app_meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")
    return jsonify(result)


# Rutas de carta editable e impresión (mismo blueprint).
import erp_menu  # noqa: E402,F401
import erp_pos  # noqa: E402,F401  plano de sala, familias y permiso de cobro
import erp_tables  # noqa: E402,F401  mesas dinámicas y plano opcional
import erp_vat  # noqa: E402,F401  IVA, base/cuota e importación de precios verificados
import erp_takeaway  # noqa: E402,F401  pedidos para llevar
import erp_printq  # noqa: E402,F401  cola de impresión persistente
import erp_crm  # noqa: E402,F401  agenda, reservas y recordatorios
import erp_fiscal  # noqa: E402,F401  facturas, rectificativas, caja (X/Z) y registro encadenado
