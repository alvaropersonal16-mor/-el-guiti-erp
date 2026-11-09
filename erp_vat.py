"""IVA, base imponible/cuota y verificación de precios (simulación ERP).

Los precios de la carta de la simulación son FICTICIOS. Los tipos de IVA que se cargan en
la migración son una PROPUESTA (tax_status='pending') pendiente de validar con la gestoría:
nada se marca como verificado sin una acción explícita de un encargado.

Importes: el precio de la carta es siempre el PVP final con IVA incluido (céntimos).
base = round(PVP / (1 + tipo)), cuota = PVP - base. Los cargos guardan el tipo vigente
cuando se crean, así que cambiar la carta nunca altera comandas ya enviadas.
"""
import csv
import io
import json
import re
import time

from flask import g, jsonify, request, Response

from erp import blueprint, require_manager
from erp_menu import write, text

DRINK_FOOD_RATE = 1000          # 10 %: servicio de hostelería y comida preparada para llevar (propuesta)
GENERAL_RATE = 2100             # 21 %: bebidas alcohólicas vendidas para llevar (propuesta)
ALCOHOL = re.compile(r'cerveza|ca[ñn]a|quinto|tercio|litro|jarra|alhambra|radler|vino|martini|sidra|cava|tinto|cubata|pistolero|carajillo|belmonte|asi[áa]tico|bomb[óo]n|manchado', re.I)
NON_ALCOHOL = re.compile(r'sin alcohol|0,0|agua|casera|caf[ée]|solo|cortado|americano|leche', re.I)


def split_vat(gross_cents, rate_bp):
    """(base, cuota) de un PVP con IVA incluido. Redondeo al céntimo, mitad hacia arriba."""
    base = (gross_cents * 20000 + (10000 + rate_bp)) // (2 * (10000 + rate_bp))
    return base, gross_cents - base


def propose(name, category, station):
    """(tipo en mesa, tipo para llevar, nota de validación)."""
    if station != 'barra' or category not in ('Bebidas', 'Cafés y copas'):
        return 1000, 1000, 'Propuesta: comida preparada, 10 %. Validar con gestoría.'
    if NON_ALCOHOL.search(name) and not re.search(r'vino|tinto de verano', name, re.I):
        return 1000, 1000, 'DUDA: bebida sin alcohol para llevar (10 % o 21 % según clasificación). Validar con gestoría.'
    if ALCOHOL.search(name):
        return 1000, 2100, 'Propuesta: alcohol servido en local 10 %; para llevar envasado/sin servicio 21 %. Validar con gestoría.'
    return 1000, 1000, 'DUDA: sin clasificar. Validar con gestoría.'


def migrate_v17(db):
    if any(r[1] == 'tax_rate_takeaway_bp' for r in db.execute('PRAGMA table_info(erp_products)')):   # ya aplicada (p. ej. base reabierta con la versión retrocedida a mano)
        db.execute("UPDATE erp_meta SET value='17' WHERE key='version'")
        return
    db.execute('ALTER TABLE erp_products ADD COLUMN tax_rate_takeaway_bp INTEGER CHECK(tax_rate_takeaway_bp BETWEEN 0 AND 10000)')
    db.execute("ALTER TABLE erp_products ADD COLUMN tax_status TEXT NOT NULL DEFAULT 'pending' CHECK(tax_status IN ('pending','verified'))")
    db.execute('ALTER TABLE erp_products ADD COLUMN tax_note TEXT')
    db.execute("ALTER TABLE erp_products ADD COLUMN price_status TEXT NOT NULL DEFAULT 'simulated' CHECK(price_status IN ('simulated','verified'))")
    db.execute("ALTER TABLE erp_charges ADD COLUMN modality TEXT NOT NULL DEFAULT 'dine_in' CHECK(modality IN ('dine_in','takeaway'))")
    db.execute('''CREATE TABLE erp_product_history (
        id INTEGER PRIMARY KEY, product_id TEXT NOT NULL REFERENCES erp_products(id), field TEXT NOT NULL,
        old_value TEXT, new_value TEXT, actor_id INTEGER REFERENCES users(id), at REAL NOT NULL, source TEXT NOT NULL)''')
    db.execute('CREATE INDEX erp_product_history_product ON erp_product_history(product_id)')
    for row in db.execute('SELECT id,name,category,station FROM erp_products').fetchall():
        dine, away, note = propose(row['name'], row['category'], row['station'])
        db.execute('UPDATE erp_products SET tax_code=?,tax_rate_bp=?,tax_rate_takeaway_bp=?,tax_note=? WHERE id=?',
                   ('IVA-%d' % (dine // 100), dine, away, note, row['id']))
    db.execute("UPDATE erp_meta SET value='17' WHERE key='version'")


def record_changes(db, product_id, before, after, source, actor_id=None):
    """Historial de precio, IVA y estado de verificación de un producto."""
    for field in ('price_cents', 'tax_rate_bp', 'tax_rate_takeaway_bp', 'price_status', 'tax_status', 'active'):
        if field in after and before[field] != after[field]:
            db.execute('INSERT INTO erp_product_history(product_id,field,old_value,new_value,actor_id,at,source) VALUES(?,?,?,?,?,?,?)',
                       (product_id, field, None if before[field] is None else str(before[field]), None if after[field] is None else str(after[field]),
                        actor_id if actor_id is not None else g.actor['id'], time.time(), source))


def rate_for(product, modality):
    if modality == 'takeaway' and product['tax_rate_takeaway_bp'] is not None:
        return product['tax_rate_takeaway_bp']
    return product['tax_rate_bp']


# ---------------------------------------------------------------- consultas
@blueprint.get('/menu/validation')
def validation():
    """Productos con precio simulado o IVA sin validar: lo que falta antes de usar la carta en real."""
    from server import conn
    with conn() as db:
        require_manager(db)
        rows = [dict(r) for r in db.execute('''SELECT id,name,category,price_cents,price_status,tax_rate_bp,tax_rate_takeaway_bp,tax_status,tax_note
                                               FROM erp_products WHERE active=1 AND (price_status<>'verified' OR tax_status<>'verified') ORDER BY sort_order,id''')]
        total = db.execute('SELECT COUNT(*) FROM erp_products WHERE active=1').fetchone()[0]
    return jsonify(pending=rows, total_active=total,
                   prices_pending=sum(1 for r in rows if r['price_status'] != 'verified'),
                   taxes_pending=sum(1 for r in rows if r['tax_status'] != 'verified'))


@blueprint.get('/menu/products/<product_id>/history')
def product_history(product_id):
    from server import conn
    with conn() as db:
        rows = [dict(r) for r in db.execute('''SELECT h.field,h.old_value,h.new_value,h.at,h.source,u.username AS actor FROM erp_product_history h
                                               LEFT JOIN users u ON u.id=h.actor_id WHERE h.product_id=? ORDER BY h.id DESC LIMIT 100''', (product_id,))]
    return jsonify(history=rows)


@blueprint.get('/menu/template.csv')
def template_csv():
    """Plantilla de importación con los valores actuales: se edita y se vuelve a subir."""
    from server import conn
    out = io.StringIO()
    writer = csv.writer(out, delimiter=';')
    writer.writerow(['id', 'nombre', 'pvp_eur', 'iva_mesa_pct', 'iva_llevar_pct', 'verificado'])
    with conn() as db:
        require_manager(db)
        for r in db.execute('SELECT * FROM erp_products ORDER BY sort_order,id'):
            writer.writerow([r['id'], r['name'], '%.2f' % (r['price_cents'] / 100) if r['price_status'] == 'verified' else '',
                             r['tax_rate_bp'] / 100, (r['tax_rate_takeaway_bp'] if r['tax_rate_takeaway_bp'] is not None else r['tax_rate_bp']) / 100, 'no'])
    return Response(out.getvalue(), mimetype='text/csv; charset=utf-8')


def money(value, label):
    from server import RequestError
    if not isinstance(value, str) or not re.fullmatch(r'\d{1,6}([.,]\d{1,2})?', value.strip()):
        raise RequestError(f'{label}: importe en euros, por ejemplo 2,50')
    euros, _, cents = value.strip().replace(',', '.').partition('.')
    return int(euros) * 100 + int((cents + '0')[:2] if cents else 0)


def percent(value, label):
    from server import RequestError
    if not isinstance(value, str) or not re.fullmatch(r'\d{1,2}([.,]\d{1,2})?', value.strip()):
        raise RequestError(f'{label}: porcentaje, por ejemplo 10')
    return int(round(float(value.strip().replace(',', '.')) * 100))


def parse_rows(data):
    from server import RequestError
    if set(data) - {'csv', 'apply'} or not isinstance(data.get('csv'), str) or len(data['csv']) > 90000:
        raise RequestError('Importación inválida: se espera {csv, apply}')
    reader = csv.DictReader(io.StringIO(data['csv']), delimiter=';' if ';' in data['csv'].splitlines()[0] else ',')
    rows = []
    for number, raw in enumerate(reader, start=2):
        if not raw.get('id'):
            raise RequestError(f'Línea {number}: falta el id')
        row = {'id': raw['id'].strip(), 'line': number}
        if (raw.get('pvp_eur') or '').strip():
            row['price_cents'] = money(raw['pvp_eur'], f'Línea {number} PVP')
        if (raw.get('iva_mesa_pct') or '').strip():
            row['tax_rate_bp'] = percent(raw['iva_mesa_pct'], f'Línea {number} IVA mesa')
        if (raw.get('iva_llevar_pct') or '').strip():
            row['tax_rate_takeaway_bp'] = percent(raw['iva_llevar_pct'], f'Línea {number} IVA llevar')
        row['verified'] = (raw.get('verificado') or '').strip().lower() in ('si', 'sí', 'yes', 'true', '1')
        rows.append(row)
    if not rows or len(rows) > 500:
        raise RequestError('Entre 1 y 500 filas')
    if len({r['id'] for r in rows}) != len(rows):
        raise RequestError('Hay ids repetidos en el archivo')
    return rows


@blueprint.post('/menu/import')
def import_menu():
    """Vista previa (apply=false) o aplicación (apply=true) de precios/IVA verificados.

    Todo o nada: un id desconocido rechaza el archivo. Solo las filas con verificado=sí cambian
    precio o IVA y quedan marcadas como verificadas; el resto se ignora. Historial por campo."""
    from server import RequestError, event
    from server import boolean
    def build(db, data):
        rows = parse_rows(data)
        apply = boolean(data.get('apply', False), 'apply')
        diffs = []
        for row in rows:
            product = db.execute('SELECT * FROM erp_products WHERE id=?', (row['id'],)).fetchone()
            if not product:
                raise RequestError(f'Línea {row["line"]}: producto {row["id"]} desconocido', 404)
            if not row['verified']:
                diffs.append({'id': row['id'], 'name': product['name'], 'skipped': 'sin verificar'})
                continue
            after = {k: row[k] for k in ('price_cents', 'tax_rate_bp', 'tax_rate_takeaway_bp') if k in row}
            if 'price_cents' in after:
                after['price_status'] = 'verified'
            if 'tax_rate_bp' in after or 'tax_rate_takeaway_bp' in after:
                after['tax_status'] = 'verified'
            changes = {k: v for k, v in after.items() if product[k] != v}
            diffs.append({'id': row['id'], 'name': product['name'], 'changes': {k: [product[k], v] for k, v in changes.items()}})
            if apply and changes:
                record_changes(db, row['id'], product, changes, 'import')
                db.execute('UPDATE erp_products SET %s WHERE id=?' % ','.join(f'{k}=?' for k in changes), (*changes.values(), row['id']))
        if apply:
            event(db, 'erp_menu_import', {'rows': len(rows), 'changed': sum(1 for d in diffs if d.get('changes'))})
        return {'ok': True, 'applied': apply, 'rows': diffs}
    return jsonify(write(build))


@blueprint.get('/tax/summary')
def tax_summary():
    """IVA repercutido de lo vendido (cargos netos de anulaciones), por tipo y modalidad."""
    from server import conn
    try:
        start = float(request.args.get('from', '0')); end = float(request.args.get('to', '1e12'))
    except ValueError:
        from server import RequestError
        raise RequestError('Fechas inválidas')
    with conn() as db:
        require_manager(db)
        groups = {}
        for c in db.execute('''SELECT c.id,c.quantity,c.price_cents,c.tax_rate_bp,c.modality,c.tax_verified,
                               COALESCE((SELECT SUM(x.quantity) FROM erp_corrections x WHERE x.charge_id=c.id),0) AS cancelled,
                               COALESCE((SELECT SUM(e.price_cents) FROM erp_charge_supplements e WHERE e.charge_id=c.id),0) AS extras
                               FROM erp_charges c WHERE c.created>=? AND c.created<?''', (start, end)):
            gross = (c['quantity'] - c['cancelled']) * (c['price_cents'] + c['extras'])
            key = (c['tax_rate_bp'], c['modality'], bool(c['tax_verified']))
            groups[key] = groups.get(key, 0) + gross
        rows = []
        for (rate, modality, verified), gross in sorted(groups.items(), key=lambda kv: (kv[0][0] is None, kv[0][0] or 0, kv[0][1], kv[0][2])):
            if rate is None:
                rows.append({'rate_bp': None, 'modality': modality, 'tax_verified': verified, 'gross_cents': gross, 'base_cents': None, 'tax_cents': None, 'note': 'sin clasificar (histórico)'})
            else:
                base, tax = split_vat(gross, rate)
                rows.append({'rate_bp': rate, 'modality': modality, 'tax_verified': verified, 'gross_cents': gross, 'base_cents': base, 'tax_cents': tax})
    return jsonify(rows=rows, total_gross_cents=sum(r['gross_cents'] for r in rows), fiscal=False,
                   note='Desglose informativo con tipos provisionales; no es una declaración fiscal.')


@blueprint.get('/menu/tax-review.csv')
def tax_review():
    """Listado para la gestoría: cada producto con su PVP, tipos propuestos, estado de verificación y desglose
    base/cuota resultante en mesa y para llevar. No modifica nada."""
    from server import conn
    out = io.StringIO()
    out.write('\ufeff')   # Excel abre bien los acentos
    writer = csv.writer(out, delimiter=';')
    writer.writerow(['id', 'producto', 'categoria', 'estacion', 'activo', 'pvp_eur', 'estado_precio', 'iva_mesa_pct', 'base_mesa_eur', 'cuota_mesa_eur',
                     'iva_llevar_pct', 'base_llevar_eur', 'cuota_llevar_eur', 'estado_iva', 'nota_o_duda', 'requiere_validacion'])
    eur = lambda cents: '%.2f' % (cents / 100)
    with conn() as db:
        require_manager(db)
        for r in db.execute('SELECT * FROM erp_products ORDER BY sort_order,id'):
            away = r['tax_rate_takeaway_bp'] if r['tax_rate_takeaway_bp'] is not None else r['tax_rate_bp']
            base_in, tax_in = split_vat(r['price_cents'], r['tax_rate_bp'])
            base_out, tax_out = split_vat(r['price_cents'], away)
            pending = r['tax_status'] != 'verified' or r['price_status'] != 'verified'
            writer.writerow([r['id'], r['name'], r['category'], r['station'], 'si' if r['active'] else 'no',
                             eur(r['price_cents']), 'VERIFICADO' if r['price_status'] == 'verified' else 'SIMULADO (no real)',
                             r['tax_rate_bp'] / 100, eur(base_in), eur(tax_in), away / 100, eur(base_out), eur(tax_out),
                             'VERIFICADO' if r['tax_status'] == 'verified' else 'PROPUESTO (sin validar)', r['tax_note'] or '', 'si' if pending else 'no'])
    return Response(out.getvalue(), mimetype='text/csv; charset=utf-8',
                    headers={'Content-Disposition': 'attachment; filename=revision-iva-gestoria.csv'})
