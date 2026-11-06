"""Puente local de laboratorio usando el ORM de la revisión instalada de Odoo.

No es un endpoint financiero ni un outbox atómico del servidor El Guiti.
No escribe nunca en la base de preparación y no ejecuta cobros.
"""
import argparse
from collections import defaultdict
from http.cookiejar import CookieJar
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import time
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPCookieProcessor, HTTPRedirectHandler, Request

from spike_odoo.protocol import command, cents, stable_id, ReviewRequired


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ReviewRequired('No se permiten redirecciones de credenciales')


class Source:
    def __init__(self, url, username, password):
        u = urlsplit(url)
        if (u.scheme, u.hostname, u.port, u.path) != ('http', '127.0.0.1', 18876, ''):
            raise ReviewRequired('Fuente exclusivamente http://127.0.0.1:18876')
        self.url = url
        self.http = build_opener(HTTPCookieProcessor(CookieJar()), NoRedirect())
        self.read('/api/login', {'username': username, 'password': password,
                                 'device': 'odoo-bridge-laboratorio'})

    def read(self, path, data=None):
        request = Request(self.url + path, data=None if data is None else json.dumps(data).encode(),
                          headers={'Content-Type': 'application/json'})
        with self.http.open(request, timeout=5) as response:
            return json.load(response)

    def commands(self, instance, table=1):
        state = self.read('/api/state')
        if state['instance_id'] != instance:
            raise ReviewRequired('Instancia distinta: no importar otra base')
        # Recorrer TODO el historial antes de agrupar evita partir una comanda
        # por el límite de 200 líneas, incluso tras recogida o reinicio.
        rows, after = [], 0
        while True:
            page = self.read(f'/api/history?table={table}&after={after}')
            rows.extend(page['orders'])
            if len(page['orders']) < 200:
                break
            after = page['next_after']
        groups = defaultdict(list)
        for row in rows:
            groups[row['command_id']].append(row)
        return [command(instance, groups[k]) for k in sorted(groups)]


class Ledger:
    """Observación externa persistente; no altera SQLite de El Guiti."""
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute('CREATE TABLE IF NOT EXISTS receipts (key TEXT PRIMARY KEY, digest TEXT NOT NULL, result TEXT NOT NULL)')

    def put(self, key, digest, result):
        old = self.db.execute('SELECT digest FROM receipts WHERE key=?', (key,)).fetchone()
        if old and old[0] != digest:
            raise ReviewRequired('Comanda modificada: no sobrescribir el recibo')
        with self.db:
            self.db.execute('INSERT INTO receipts VALUES (?,?,?) ON CONFLICT(key) DO UPDATE SET result=excluded.result',
                            (key, digest, json.dumps(result)))


class OdooSink:
    def __init__(self, env, config_id):
        self.env = env
        self.config = env['pos.config'].browse(config_id).exists()
        if not self.config or not self.config.name.startswith('LAB GUITI'):
            raise ReviewRequired('TPV de laboratorio no identificado')
        self.config = self.config.with_company(self.config.company_id)
        self.env = self.config.env

    def import_command(self, payload):
        e = self.env
        # Serializar los importadores de una visita. Los UUID de Odoo aportan
        # además unicidad en la BD ante caída tras commit/respuesta perdida.
        lock = stable_id(payload['instance'], 'visit', payload['visit_id'])
        e.cr.execute('SELECT pg_advisory_xact_lock(hashtext(%s))', (lock,))
        existing = e['pos.order.line'].search([('uuid', 'in', [l['uuid'] for l in payload['lines']])])
        if existing:
            if len(existing) != len(payload['lines']) or len(existing.order_id) != 1:
                raise ReviewRequired('Comanda incompleta o separada en Odoo')
            order = existing.order_id
            for line in payload['lines']:
                actual = existing.filtered(lambda r: r.uuid == line['uuid'])
                if (actual.qty != line['qty'] or cents(actual.price_unit) != line['unit_cents']
                        or (actual.customer_note or '') != line['note']
                        or actual.product_id.default_code != 'GUITI-LAB-' + line['product_key']):
                    raise ReviewRequired('Edición concurrente: no sobrescribir líneas Odoo')
            return self.status(order)
        session = self.config.current_session_id
        if not session or session.state != 'opened':
            raise ReviewRequired('Abrir primero la caja ficticia LAB GUITI en Odoo')
        prefix = f"LAB GUITI {payload['instance']} visita {payload['visit_id']}:"
        order = e['pos.order'].search([('pos_reference', '=like', prefix + '%'),
                                       ('config_id', '=', self.config.id), ('state', '=', 'draft')], limit=1)
        table = self.config.floor_ids.table_ids.filtered(lambda t: t.table_number == payload['table'])
        if len(table) != 1:
            raise ReviewRequired('Mesa de laboratorio no configurada')
        if not order:
            order = e['pos.order'].create({'session_id': session.id, 'table_id': table.id,
                'amount_tax': 0, 'amount_total': 0, 'amount_paid': 0, 'amount_return': 0,
                'pos_reference': prefix + str(payload['command_id']),
                'uuid': stable_id(payload['instance'], 'account', payload['command_id'])})
        if order.table_id != table:
            raise ReviewRequired('La cuenta no corresponde a la mesa original')
        for line in payload['lines']:
            product = e['product.product'].search([('default_code', '=', 'GUITI-LAB-' + line['product_key']),
                                                  ('company_id', '=', self.config.company_id.id)])
            if len(product) != 1 or cents(product.lst_price) != line['unit_cents']:
                raise ReviewRequired('Catálogo ficticio modificado; revisar precios antes de continuar')
            if product.taxes_id:
                raise ReviewRequired('Este primer ensayo requiere precio bruto sin impuesto LAB externo')
            amount = line['qty'] * line['unit_cents'] / 100
            e['pos.order.line'].create({'order_id': order.id, 'name': 'LAB ' + str(line['source_id']),
                'uuid': line['uuid'], 'product_id': product.id, 'qty': line['qty'],
                'price_unit': line['unit_cents'] / 100, 'price_subtotal': amount,
                'price_subtotal_incl': amount, 'tax_ids': [(6, 0, [])], 'customer_note': line['note']})
        order._compute_prices()
        self.config.notify_synchronisation(session.id, 0, {'pos.order': order.ids,
                                                          'pos.order.line': order.lines.ids})
        return self.status(order)

    @staticmethod
    def status(order):
        order._compute_prices()
        return {'order_id': order.id, 'uuid': order.uuid, 'reference': order.pos_reference,
                'state': order.state, 'total_cents': cents(order.amount_total),
                'paid_cents': cents(order.amount_paid),
                'payments': [{'id': p.id, 'cents': cents(p.amount)} for p in order.payment_ids],
                'line_count': len(order.lines)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lab-root', required=True, type=Path)
    parser.add_argument('--once', action='store_true')
    parser.add_argument('--limited-session', action='store_true')
    args = parser.parse_args()
    root = args.lab_root.resolve()
    if root != Path('C:/Users/Usuario/odoo-spike-local').resolve():
        parser.error('Solo la raíz aprobada del laboratorio')
    cfg = json.loads((root / 'config/bridge.json').read_text())
    if cfg.get('lab_only') is not True:
        parser.error('Falta confirmación de laboratorio ficticio')
    from spike_odoo.session import allowed
    if not allowed(root, args.limited_session, starting=True):
        parser.error('Fuera del margen o tiempo autorizado')
    sys.path.insert(0, str(root / 'src'))
    import odoo
    from odoo import api
    odoo.tools.config.parse_config(['--config', str(root / 'config/odoo.conf'), '--no-http'])
    from odoo.modules.registry import Registry
    registry = Registry('guiti_spike_f1')
    source = Source('http://127.0.0.1:18876', cfg['username'], cfg['password'])
    ledger = Ledger(root / 'bridge-state/observations.sqlite')
    delay = 2
    while True:
        # El puente no amplía una excepción de tiempo/disco de Odoo.
        if not allowed(root, args.limited_session) or (root / 'logs/integration-control.txt').read_text().strip() == 'stop':
            raise SystemExit('Puente detenido por tiempo, espacio o petición')
        import psycopg2
        try:
            for payload in source.commands(cfg['instance_id']):
                with registry.cursor() as cr:
                    result = OdooSink(api.Environment(cr, cfg['odoo_user_id'], {}), cfg['config_id']).import_command(payload)
                    cr.commit()
                ledger.put(str(payload['command_id']), payload['digest'], result)
                print(json.dumps(result), flush=True)
            delay = 2
        except (URLError, ConnectionError, psycopg2.OperationalError):
            if args.once:
                raise
            # No avanzar recibos tras un fallo; replay por UUID al reconectar.
            print('Puente sin conexión; reintento con los mismos identificadores', flush=True)
            delay = min(delay * 2, 30)
        if args.once:
            break
        for _ in range(delay):
            if not allowed(root, args.limited_session):
                return
            time.sleep(1)


if __name__ == '__main__':
    main()
