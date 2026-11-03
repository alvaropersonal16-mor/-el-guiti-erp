"""TPV-01 · prototipo DESECHABLE del modelo P2 (cuenta viva en El Guiti).

No es El Guiti ni Odoo: solo un modelo de datos en SQLite para comprobar si las reglas D1-D4/E1-E6
se pueden garantizar con restricciones y transacciones. Datos ficticios; importes en céntimos enteros;
tipos fiscales de prueba sin validar. No toca el proyecto.
"""
import json
import sqlite3
import time
from contextlib import contextmanager


class Rejected(Exception):
    pass


SCHEMA = """
CREATE TABLE tax_types(code TEXT PRIMARY KEY, rate_bp INTEGER NOT NULL, validated INTEGER NOT NULL DEFAULT 0);
CREATE TABLE products(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, price_cents INTEGER NOT NULL CHECK(price_cents>=0),
  tax_code TEXT REFERENCES tax_types(code));
CREATE TABLE perms(user TEXT, perm TEXT, PRIMARY KEY(user,perm));
CREATE TABLE perm_audit(id INTEGER PRIMARY KEY, at REAL, by_user TEXT, user TEXT, perm TEXT, action TEXT);
CREATE TABLE visits(id INTEGER PRIMARY KEY, table_no INTEGER NOT NULL,
  state TEXT NOT NULL DEFAULT 'abierta' CHECK(state IN ('abierta','cerrada','cerrada_incidencia')));
CREATE UNIQUE INDEX one_open_visit ON visits(table_no) WHERE state='abierta';
CREATE TABLE accounts(id INTEGER PRIMARY KEY, visit_id INTEGER NOT NULL REFERENCES visits(id),
  state TEXT NOT NULL DEFAULT 'abierta' CHECK(state IN ('abierta','saldada','cerrada','pendiente_resolucion')), created REAL);
CREATE UNIQUE INDEX one_open_account ON accounts(visit_id) WHERE state='abierta';
CREATE TABLE commands(id INTEGER PRIMARY KEY, request_id TEXT UNIQUE NOT NULL, account_id INTEGER NOT NULL REFERENCES accounts(id), created REAL);
CREATE TABLE lines(id INTEGER PRIMARY KEY, command_id INTEGER NOT NULL REFERENCES commands(id), seq INTEGER NOT NULL,
  account_id INTEGER NOT NULL REFERENCES accounts(id), product TEXT NOT NULL, qty INTEGER NOT NULL CHECK(qty>0),
  unit_cents INTEGER NOT NULL, tax_code TEXT, rate_bp INTEGER, tax_validated INTEGER NOT NULL DEFAULT 0,
  prep TEXT NOT NULL DEFAULT 'pendiente' CHECK(prep IN ('pendiente','recogida')), version INTEGER NOT NULL DEFAULT 0,
  UNIQUE(command_id,seq));
CREATE TABLE movements(id INTEGER PRIMARY KEY, line_id INTEGER NOT NULL REFERENCES lines(id), kind TEXT NOT NULL,
  units INTEGER NOT NULL CHECK(units>0), amount_cents INTEGER NOT NULL, refund_cents INTEGER NOT NULL DEFAULT 0,
  by_user TEXT NOT NULL, reason TEXT NOT NULL, at REAL NOT NULL, rate_bp INTEGER,
  released_paid_units INTEGER NOT NULL DEFAULT 0, payment_id INTEGER REFERENCES payments(id), invoice_id INTEGER);
CREATE TABLE payments(id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id), method TEXT NOT NULL,
  amount_cents INTEGER NOT NULL CHECK(amount_cents<>0), state TEXT NOT NULL CHECK(state IN ('confirmado','pendiente','rechazado')),
  request_id TEXT UNIQUE, session_id INTEGER, at REAL, kind TEXT NOT NULL DEFAULT 'cobro',
  parent_payment_id INTEGER REFERENCES payments(id));
CREATE TABLE payment_units(payment_id INTEGER NOT NULL REFERENCES payments(id), line_id INTEGER NOT NULL REFERENCES lines(id), units INTEGER NOT NULL);
CREATE TABLE invoices(id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id),
  kind TEXT NOT NULL CHECK(kind IN ('factura','rectificativa')), amount_cents INTEGER NOT NULL CHECK(amount_cents>0),
  request_id TEXT UNIQUE, parent_invoice_id INTEGER REFERENCES invoices(id), by_user TEXT, at REAL);
CREATE TABLE invoice_units(invoice_id INTEGER NOT NULL REFERENCES invoices(id), line_id INTEGER NOT NULL REFERENCES lines(id),
  units INTEGER NOT NULL CHECK(units>0));
CREATE TABLE incidents(account_id INTEGER PRIMARY KEY REFERENCES accounts(id), marked_by TEXT NOT NULL, at REAL, note TEXT,
  resolved_by TEXT, resolved_at REAL, kind TEXT, reason TEXT, amount_cents INTEGER);
CREATE TABLE receipts(request_id TEXT PRIMARY KEY, result TEXT NOT NULL);
CREATE TABLE outbox(ref TEXT PRIMARY KEY, account_id INTEGER NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'pendiente' CHECK(state IN ('pendiente','entregado')));
CREATE TABLE cash_sessions(id INTEGER PRIMARY KEY, opened REAL, closed REAL);
"""


def split_cents(total, parts):
    """Reparto determinista y exacto: el resto de céntimos va a las primeras partes."""
    base, rest = divmod(total, parts)
    return [base + (1 if i < rest else 0) for i in range(parts)]


def tax_split(gross_cents, rate_bp):
    """Precio con IVA incluido -> (base, cuota) en céntimos enteros, redondeo half-up."""
    denominator = 10000 + rate_bp
    base = (gross_cents * 10000 * 2 + denominator) // (2 * denominator)
    return base, gross_cents - base


class OdooStub:
    """Receptor ficticio de documentos: ignora duplicados por referencia externa única."""
    def __init__(self, path):
        self.path = path
        self.down = False
        self.crash_after_store = False
        c = self._c()
        try:
            with c:
                c.execute('CREATE TABLE IF NOT EXISTS docs(ref TEXT PRIMARY KEY, payload TEXT)')
        finally:
            c.close()

    def _c(self):
        c = sqlite3.connect(self.path, timeout=10)
        return c

    def receive(self, ref, payload):
        if self.down:
            raise ConnectionError('Odoo no disponible')
        c = self._c()
        try:
            with c:
                c.execute('INSERT OR IGNORE INTO docs VALUES(?,?)', (ref, payload))
        finally:
            c.close()
        if self.crash_after_store:
            raise ConnectionError('se perdió la confirmación')

    def count(self):
        c = self._c()
        try:
            return c.execute('SELECT COUNT(*) FROM docs').fetchone()[0]
        finally:
            c.close()


class Store:
    def __init__(self, path, real_mode=True):
        self.path = path
        self.real_mode = real_mode

    def create(self):
        c = self.connect()
        try:
            c.executescript(SCHEMA)
        finally:
            c.close()

    def connect(self):
        c = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
        return c

    @contextmanager
    def tx(self):
        c = self.connect()
        c.execute('BEGIN IMMEDIATE')
        try:
            yield c
            c.execute('COMMIT')
        except BaseException:
            c.execute('ROLLBACK')
            raise
        finally:
            c.close()

    def q(self, sql, *args):
        c = self.connect()
        try:
            return [dict(r) for r in c.execute(sql, args)]
        finally:
            c.close()

    # ---------- utilidades internas ----------
    def _once(self, c, request_id, fn):
        row = c.execute('SELECT result FROM receipts WHERE request_id=?', (request_id,)).fetchone()
        if row:
            return json.loads(row['result'])
        result = fn()
        c.execute('INSERT INTO receipts VALUES(?,?)', (request_id, json.dumps(result)))
        return result

    def _has(self, c, user, perm):
        return bool(c.execute("SELECT 1 FROM perms WHERE user=? AND perm IN (?,'admin')", (user, perm)).fetchone())

    def _require(self, c, user, *perms):
        if not any(self._has(c, user, p) for p in perms):
            raise Rejected(f'{user} sin permiso ({"/".join(perms)})')

    def vigent(self, c, line_id):
        line = c.execute('SELECT qty FROM lines WHERE id=?', (line_id,)).fetchone()
        gone = c.execute('SELECT COALESCE(SUM(units),0) n FROM movements WHERE line_id=?', (line_id,)).fetchone()['n']
        return line['qty'] - gone

    def paid_units(self, c, line_id):
        paid = c.execute("SELECT COALESCE(SUM(u.units),0) n FROM payment_units u JOIN payments p ON p.id=u.payment_id "
                         "WHERE u.line_id=? AND p.state='confirmado'", (line_id,)).fetchone()['n']
        released = c.execute('SELECT COALESCE(SUM(released_paid_units),0) n FROM movements WHERE line_id=?', (line_id,)).fetchone()['n']
        return paid - released

    def invoiced_units(self, c, line_id):
        return c.execute("SELECT COALESCE(SUM(CASE i.kind WHEN 'factura' THEN u.units ELSE -u.units END),0) n FROM invoice_units u "
                         "JOIN invoices i ON i.id=u.invoice_id WHERE u.line_id=?", (line_id,)).fetchone()['n']

    def refunded(self, c, payment_id):
        return c.execute("SELECT COALESCE(-SUM(amount_cents),0) n FROM payments WHERE parent_payment_id=? AND kind='devolucion'", (payment_id,)).fetchone()['n']

    def billing_state(self, account_id):
        """Facturación: estado independiente del cobro (sin_cobrar | pendiente_facturar | parcial | facturada)."""
        c = self.connect()
        try:
            lines = c.execute('SELECT id FROM lines WHERE account_id=?', (account_id,)).fetchall()
            vigent = sum(self.vigent(c, l['id']) for l in lines)
            invoiced = sum(self.invoiced_units(c, l['id']) for l in lines)
            eligible = sum(self._invoiceable(c, account_id, l['id']) for l in lines)
            if self.paid_net(c, account_id) <= 0 and invoiced == 0:
                return 'sin_cobrar'
            if eligible > 0:
                return 'pendiente_facturar' if invoiced == 0 else 'parcial'
            return 'facturada' if vigent == invoiced and vigent > 0 else 'parcial'
        finally:
            c.close()

    def _invoiceable(self, c, account_id, line_id):
        vigent = self.vigent(c, line_id)
        covered = vigent if self.balance(c, account_id) == 0 and self.paid_net(c, account_id) > 0 else min(self.paid_units(c, line_id), vigent)
        return max(0, covered - self.invoiced_units(c, line_id))

    def total(self, c, account_id):
        rows = c.execute('SELECT id,unit_cents FROM lines WHERE account_id=?', (account_id,)).fetchall()
        return sum(self.vigent(c, r['id']) * r['unit_cents'] for r in rows)

    def paid_net(self, c, account_id):
        return c.execute("SELECT COALESCE(SUM(amount_cents),0) n FROM payments WHERE account_id=? AND state='confirmado'", (account_id,)).fetchone()['n']

    def written_off(self, c, account_id):
        row = c.execute("SELECT amount_cents FROM incidents WHERE account_id=? AND kind='sin_cobro'", (account_id,)).fetchone()
        return row['amount_cents'] if row else 0

    def balance(self, c, account_id):
        return self.total(c, account_id) - self.paid_net(c, account_id) - self.written_off(c, account_id)

    def pending_ops(self, c, account_id):
        outbox = c.execute("SELECT COUNT(*) n FROM outbox WHERE account_id=? AND state='pendiente' AND kind NOT IN ('factura','rectificativa')", (account_id,)).fetchone()['n']
        payments = c.execute("SELECT COUNT(*) n FROM payments WHERE account_id=? AND state='pendiente'", (account_id,)).fetchone()['n']
        return outbox + payments

    def _settle(self, c, account_id):
        """E6: abierta -> saldada -> cerrada, automático."""
        state = c.execute('SELECT state FROM accounts WHERE id=?', (account_id,)).fetchone()['state']
        if state not in ('abierta', 'saldada'):
            return state
        if self.total(c, account_id) > 0 and self.balance(c, account_id) == 0:
            new = 'saldada' if self.pending_ops(c, account_id) else 'cerrada'
        else:
            new = 'abierta' if state == 'saldada' else state
        if new != state:
            c.execute('UPDATE accounts SET state=? WHERE id=?', (new, account_id))
        return new

    def account_view(self, account_id):
        c = self.connect()
        try:
            acc = c.execute('SELECT * FROM accounts WHERE id=?', (account_id,)).fetchone()
            return {'id': account_id, 'state': acc['state'], 'visit_id': acc['visit_id'], 'total': self.total(c, account_id),
                    'paid': self.paid_net(c, account_id), 'balance': self.balance(c, account_id)}
        finally:
            c.close()

    # ---------- catálogo y permisos ----------
    def setup_catalog(self, taxes, products):
        with self.tx() as c:
            for code, rate, validated in taxes:
                c.execute('INSERT INTO tax_types VALUES(?,?,?)', (code, rate, validated))
            for name, price, code in products:
                c.execute('INSERT INTO products(name,price_cents,tax_code) VALUES(?,?,?)', (name, price, code))

    def set_price(self, name, cents):
        with self.tx() as c:
            c.execute('UPDATE products SET price_cents=? WHERE name=?', (cents, name))

    def set_product_tax(self, name, code):
        with self.tx() as c:
            c.execute('UPDATE products SET tax_code=? WHERE name=?', (code, name))

    def grant(self, by_user, user, perm):
        with self.tx() as c:
            self._require(c, by_user, 'admin')
            c.execute('INSERT OR IGNORE INTO perms VALUES(?,?)', (user, perm))
            c.execute('INSERT INTO perm_audit(at,by_user,user,perm,action) VALUES(?,?,?,?,?)', (time.time(), by_user, user, perm, 'grant'))

    def revoke(self, by_user, user, perm):
        with self.tx() as c:
            self._require(c, by_user, 'admin')
            c.execute('DELETE FROM perms WHERE user=? AND perm=?', (user, perm))
            c.execute('INSERT INTO perm_audit(at,by_user,user,perm,action) VALUES(?,?,?,?,?)', (time.time(), by_user, user, perm, 'revoke'))

    # ---------- caja ----------
    def open_cash(self):
        with self.tx() as c:
            return c.execute('INSERT INTO cash_sessions(opened) VALUES(?)', (time.time(),)).lastrowid

    def close_cash(self):
        with self.tx() as c:
            sid = c.execute('SELECT id FROM cash_sessions WHERE closed IS NULL').fetchone()['id']
            collected = c.execute("SELECT COALESCE(SUM(amount_cents),0) n FROM payments WHERE session_id=? AND state='confirmado'", (sid,)).fetchone()['n']
            pending = [{'account': r['account_id']} for r in c.execute("SELECT account_id FROM incidents WHERE resolved_at IS NULL")]
            for p in pending:
                p['balance'] = self.balance(c, p['account'])
            c.execute('UPDATE cash_sessions SET closed=? WHERE id=?', (time.time(), sid))
            return {'session': sid, 'collected': collected, 'pending_incidents': pending}

    # ---------- visitas y comandas ----------
    def open_visit(self, table_no):
        with self.tx() as c:
            try:
                return c.execute('INSERT INTO visits(table_no) VALUES(?)', (table_no,)).lastrowid
            except sqlite3.IntegrityError:
                raise Rejected(f'la mesa {table_no} ya tiene una visita abierta')

    def send_order(self, request_id, visit_id, items):
        with self.tx() as c:
            def work():
                visit = c.execute('SELECT state FROM visits WHERE id=?', (visit_id,)).fetchone()
                if not visit or visit['state'] != 'abierta':
                    raise Rejected('la visita no está abierta')
                row = c.execute("SELECT id FROM accounts WHERE visit_id=? AND state='abierta'", (visit_id,)).fetchone()
                account = row['id'] if row else c.execute('INSERT INTO accounts(visit_id,created) VALUES(?,?)', (visit_id, time.time())).lastrowid
                prepared = []
                for name, qty in items:
                    product = c.execute('SELECT p.price_cents,p.tax_code,t.rate_bp,t.validated FROM products p LEFT JOIN tax_types t ON t.code=p.tax_code WHERE p.name=?', (name,)).fetchone()
                    if not product:
                        raise Rejected(f'producto desconocido: {name}')
                    if self.real_mode and (product['tax_code'] is None or not product['validated']):
                        raise Rejected(f'{name}: sin tipo fiscal validado (modo real)')
                    prepared.append((name, qty, product))
                command = c.execute('INSERT INTO commands(request_id,account_id,created) VALUES(?,?,?)', (request_id, account, time.time())).lastrowid
                ids = []
                for seq, (name, qty, product) in enumerate(prepared):
                    ids.append(c.execute('INSERT INTO lines(command_id,seq,account_id,product,qty,unit_cents,tax_code,rate_bp,tax_validated) VALUES(?,?,?,?,?,?,?,?,?)',
                                         (command, seq, account, name, qty, product['price_cents'], product['tax_code'], product['rate_bp'], int(bool(product['validated'])))).lastrowid)
                self._settle(c, account)
                return {'command': command, 'account': account, 'lines': ids}
            return self._once(c, request_id, work)

    def pick(self, line_id):
        with self.tx() as c:
            c.execute("UPDATE lines SET prep='recogida', version=version+1 WHERE id=?", (line_id,))

    def line(self, line_id):
        c = self.connect()
        try:
            row = dict(c.execute('SELECT * FROM lines WHERE id=?', (line_id,)).fetchone())
            row['vigent'] = self.vigent(c, line_id)
            row['paid_units'] = self.paid_units(c, line_id)
            return row
        finally:
            c.close()

    def close_visit(self, visit_id):
        with self.tx() as c:
            if c.execute("SELECT 1 FROM accounts WHERE visit_id=? AND state<>'cerrada'", (visit_id,)).fetchone():
                raise Rejected('hay cuentas sin cerrar')
            for line in c.execute('SELECT l.id FROM lines l JOIN accounts a ON a.id=l.account_id WHERE a.visit_id=? AND l.prep=\'pendiente\'', (visit_id,)).fetchall():
                if self.vigent(c, line['id']) > 0:
                    raise Rejected('quedan productos pendientes de preparación')
            c.execute("UPDATE visits SET state='cerrada' WHERE id=?", (visit_id,))

    # ---------- cobros ----------
    def pay(self, request_id, account_id, method, amount_cents=None, units=None, user='caja', confirmed=True):
        """units = [(line_id, n)] cobra unidades concretas; si no, importe libre (comensal/importe)."""
        with self.tx() as c:
            def work():
                state = c.execute('SELECT state FROM accounts WHERE id=?', (account_id,)).fetchone()['state']
                if state not in ('abierta', 'pendiente_resolucion'):
                    raise Rejected(f'cuenta {state}: no admite cobros')
                amount = amount_cents
                if units:
                    amount = 0
                    for line_id, n in units:
                        line = c.execute('SELECT unit_cents,account_id FROM lines WHERE id=?', (line_id,)).fetchone()
                        if line['account_id'] != account_id or n <= 0:
                            raise Rejected('línea ajena o unidades no válidas')
                        if n > self.vigent(c, line_id) - self.paid_units(c, line_id):
                            raise Rejected('unidades ya cobradas o inexistentes')
                        amount += n * line['unit_cents']
                if amount is None or amount <= 0:
                    raise Rejected('importe no válido')
                if amount > self.balance(c, account_id):
                    raise Rejected('el cobro excede el saldo')
                session = c.execute('SELECT id FROM cash_sessions WHERE closed IS NULL').fetchone()
                pid = c.execute('INSERT INTO payments(account_id,method,amount_cents,state,request_id,session_id,at) VALUES(?,?,?,?,?,?,?)',
                                (account_id, method, amount, 'confirmado' if confirmed else 'pendiente', request_id, session['id'] if session else None, time.time())).lastrowid
                for line_id, n in (units or []):
                    c.execute('INSERT INTO payment_units VALUES(?,?,?)', (pid, line_id, n))
                if confirmed:
                    self._queue_payment(c, pid)
                self._settle(c, account_id)
                return {'payment': pid, 'amount': amount}
            return self._once(c, request_id, work)

    def _queue_payment(self, c, pid):
        row = c.execute('SELECT account_id,amount_cents,method FROM payments WHERE id=?', (pid,)).fetchone()
        c.execute('INSERT OR IGNORE INTO outbox(ref,account_id,kind,payload) VALUES(?,?,?,?)',
                  (f'pago:{pid}', row['account_id'], 'pago', json.dumps({'amount': row['amount_cents'], 'method': row['method']})))

    def confirm_payment(self, payment_id):
        with self.tx() as c:
            c.execute("UPDATE payments SET state='confirmado' WHERE id=? AND state='pendiente'", (payment_id,))
            self._queue_payment(c, payment_id)
            self._settle(c, c.execute('SELECT account_id FROM payments WHERE id=?', (payment_id,)).fetchone()['account_id'])

    def reject_payment(self, payment_id):
        with self.tx() as c:
            c.execute("UPDATE payments SET state='rechazado' WHERE id=? AND state='pendiente'", (payment_id,))
            self._settle(c, c.execute('SELECT account_id FROM payments WHERE id=?', (payment_id,)).fetchone()['account_id'])

    # ---------- anulaciones por unidades (E4, D2) y reglas provisionales A, B, C ----------
    def invoice(self, request_id, account_id, units=None, user='caja'):
        """Regla A: la factura es un estado independiente del cobro. Solo se factura lo cobrado y una sola vez."""
        with self.tx() as c:
            def work():
                lines = c.execute('SELECT id,unit_cents FROM lines WHERE account_id=?', (account_id,)).fetchall()
                wanted = {l: n for l, n in units} if units else {l['id']: self._invoiceable(c, account_id, l['id']) for l in lines}
                amount, rows = 0, []
                for l in lines:
                    n = wanted.get(l['id'], 0)
                    if n < 0 or n > self._invoiceable(c, account_id, l['id']):
                        raise Rejected('unidades no cobradas o ya facturadas')
                    if n:
                        rows.append((l['id'], n))
                        amount += n * l['unit_cents']
                if not rows:
                    raise Rejected('nada pendiente de facturar')
                iid = c.execute("INSERT INTO invoices(account_id,kind,amount_cents,request_id,by_user,at) VALUES(?,?,?,?,?,?)",
                                (account_id, 'factura', amount, request_id, user, time.time())).lastrowid
                for line_id, n in rows:
                    c.execute('INSERT INTO invoice_units VALUES(?,?,?)', (iid, line_id, n))
                c.execute('INSERT INTO outbox(ref,account_id,kind,payload) VALUES(?,?,?,?)', (f'factura:{iid}', account_id, 'factura', json.dumps({'amount': amount})))
                return {'invoice': iid, 'amount': amount}
            return self._once(c, request_id, work)

    def cancel_units(self, request_id, line_id, units, user, reason, expected_version=None, settlement=None, payment_id=None):
        """settlement: 'devolucion' (vinculada al pago original) o 'compensacion' (explícita). Obligatorio si se toca lo cobrado."""
        with self.tx() as c:
            def work():
                nonlocal payment_id
                if not reason or not reason.strip():
                    raise Rejected('motivo obligatorio')
                line = c.execute('SELECT * FROM lines WHERE id=?', (line_id,)).fetchone()
                if units is None or not isinstance(units, int) or units <= 0:
                    raise Rejected('unidades no válidas')
                if expected_version is not None and line['version'] != expected_version:
                    raise Rejected('la línea ha cambiado')
                vigent = self.vigent(c, line_id)
                if units > vigent:
                    raise Rejected('supera la cantidad pendiente')
                account = line['account_id']
                paid_u, inv_u = self.paid_units(c, line_id), self.invoiced_units(c, line_id)
                from_paid = max(0, units - (vigent - paid_u))
                from_invoiced = max(0, units - (vigent - inv_u))
                amount = units * line['unit_cents']
                overpaid = max(0, self.paid_net(c, account) - (self.total(c, account) - amount))
                touches_money = from_paid > 0 or from_invoiced > 0 or overpaid > 0
                if not touches_money and line['prep'] == 'pendiente':
                    self._require(c, user, 'can_cancel', 'encargado')            # vía T20: sin saldo negativo ni tocar lo facturado
                else:
                    self._require(c, user, 'encargado')                          # vía D2
                kind, refund, parent, released, invoice_id = 'anulacion', 0, None, 0, None
                if touches_money:
                    if settlement not in ('devolucion', 'compensacion'):
                        raise Rejected('lo cobrado exige indicar devolución o compensación explícita')
                    released = from_paid
                    if settlement == 'compensacion':
                        if overpaid > 0:
                            raise Rejected('la compensación generaría saldo negativo: use devolución')
                        kind = 'compensacion'
                    else:
                        kind = 'devolucion'
                        refund = max(overpaid, from_paid * line['unit_cents'])
                        if payment_id is None:
                            cands = c.execute("SELECT DISTINCT p.id FROM payments p JOIN payment_units u ON u.payment_id=p.id WHERE u.line_id=? "
                                              "AND p.state='confirmado' AND p.kind='cobro' ORDER BY p.id DESC", (line_id,)).fetchall()
                            ok = [r['id'] for r in cands if c.execute('SELECT amount_cents FROM payments WHERE id=?', (r['id'],)).fetchone()['amount_cents'] - self.refunded(c, r['id']) >= refund]
                            if from_paid == 0 or not ok:
                                raise Rejected('indique el pago original (payment_id)')
                            payment_id = ok[0]
                        pay = c.execute("SELECT * FROM payments WHERE id=? AND account_id=? AND kind='cobro' AND state='confirmado'", (payment_id, account)).fetchone()
                        if not pay:
                            raise Rejected('pago original no válido')
                        if refund <= 0 or self.refunded(c, payment_id) + refund > pay['amount_cents']:
                            raise Rejected('la devolución supera lo cobrado en ese pago')
                        parent = payment_id
                if from_invoiced > 0:
                    original = c.execute("SELECT i.id FROM invoices i JOIN invoice_units u ON u.invoice_id=i.id WHERE u.line_id=? AND i.kind='factura' ORDER BY i.id DESC", (line_id,)).fetchone()
                    rid_ = c.execute('INSERT INTO invoices(account_id,kind,amount_cents,request_id,parent_invoice_id,by_user,at) VALUES(?,?,?,?,?,?,?)',
                                     (account, 'rectificativa', from_invoiced * line['unit_cents'], f'rect:{request_id}', original['id'], user, time.time())).lastrowid
                    c.execute('INSERT INTO invoice_units VALUES(?,?,?)', (rid_, line_id, from_invoiced))
                    c.execute('INSERT INTO outbox(ref,account_id,kind,payload) VALUES(?,?,?,?)', (f'rect:{rid_}', account, 'rectificativa', json.dumps({'amount': from_invoiced * line['unit_cents']})))
                    invoice_id = rid_
                c.execute('INSERT INTO movements(line_id,kind,units,amount_cents,refund_cents,by_user,reason,at,rate_bp,released_paid_units,payment_id,invoice_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                          (line_id, kind, units, amount, refund, user, reason, time.time(), line['rate_bp'], released, parent, invoice_id))
                mid = c.execute('SELECT last_insert_rowid() i').fetchone()['i']
                c.execute('UPDATE lines SET version=version+1 WHERE id=?', (line_id,))
                if refund:
                    session = c.execute('SELECT id FROM cash_sessions WHERE closed IS NULL').fetchone()
                    c.execute("INSERT INTO payments(account_id,method,amount_cents,state,request_id,session_id,at,kind,parent_payment_id) VALUES(?,?,?,?,?,?,?,'devolucion',?)",
                              (account, 'devolucion', -refund, 'confirmado', f'dev:{mid}', session['id'] if session else None, time.time(), parent))
                    c.execute('INSERT INTO outbox(ref,account_id,kind,payload) VALUES(?,?,?,?)', (f'dev:{mid}', account, 'devolucion', json.dumps({'amount': refund})))
                state = c.execute('SELECT state FROM accounts WHERE id=?', (account,)).fetchone()['state']
                if state in ('abierta', 'saldada'):
                    self._settle(c, account)
                return {'movement': mid, 'kind': kind, 'amount': amount, 'refund': refund, 'payment': parent, 'rectificativa': invoice_id}
            return self._once(c, request_id, work)

    def movements(self, line_id):
        return self.q('SELECT * FROM movements WHERE line_id=? ORDER BY id', line_id)

    # ---------- incidencias (E1, E2) ----------
    def mark_incident(self, request_id, account_id, user, note=''):
        with self.tx() as c:
            def work():
                self._require(c, user, 'waiter', 'encargado')
                acc = c.execute('SELECT * FROM accounts WHERE id=?', (account_id,)).fetchone()
                if acc['state'] != 'abierta' or self.balance(c, account_id) <= 0:
                    raise Rejected('solo una cuenta abierta con saldo pendiente puede tener incidencia')
                c.execute("UPDATE accounts SET state='pendiente_resolucion' WHERE id=?", (account_id,))
                c.execute("UPDATE visits SET state='cerrada_incidencia' WHERE id=?", (acc['visit_id'],))
                c.execute('INSERT INTO incidents(account_id,marked_by,at,note,amount_cents) VALUES(?,?,?,?,?)', (account_id, user, time.time(), note, self.balance(c, account_id)))
                return {'account': account_id}
            return self._once(c, request_id, work)

    def resolve_incident(self, request_id, account_id, user, reason, kind):
        with self.tx() as c:
            def work():
                self._require(c, user, 'encargado')
                if not reason or not reason.strip():
                    raise Rejected('motivo obligatorio')
                inc = c.execute('SELECT * FROM incidents WHERE account_id=? AND resolved_at IS NULL', (account_id,)).fetchone()
                if not inc:
                    raise Rejected('sin incidencia pendiente')
                balance = self.balance(c, account_id)
                if kind == 'cobro_tardio':
                    if balance != 0:
                        raise Rejected('el cobro tardío no cubre el saldo')
                    amount = 0
                elif kind == 'sin_cobro':
                    amount = balance
                else:
                    raise Rejected('tipo de resolución desconocido')
                c.execute('UPDATE incidents SET resolved_by=?,resolved_at=?,kind=?,reason=?,amount_cents=? WHERE account_id=?', (user, time.time(), kind, reason, amount if kind == 'sin_cobro' else inc['amount_cents'], account_id))
                c.execute("UPDATE accounts SET state='cerrada' WHERE id=?", (account_id,))
                return {'account': account_id, 'kind': kind}
            return self._once(c, request_id, work)

    # ---------- cola de salida hacia Odoo ----------
    def deliver(self, odoo):
        delivered = 0
        for row in self.q("SELECT ref,payload,account_id FROM outbox WHERE state='pendiente' ORDER BY rowid"):
            try:
                odoo.receive(row['ref'], row['payload'])
            except ConnectionError:
                break
            with self.tx() as c:
                c.execute("UPDATE outbox SET state='entregado' WHERE ref=?", (row['ref'],))
                self._settle(c, row['account_id'])
            delivered += 1
        return delivered
