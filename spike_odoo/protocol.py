"""Contrato ficticio del primer piloto. No es un catálogo del restaurante."""
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import uuid

FIXTURE = {
    'Croquetas': ('c044', 350),
    'Montadito de lomo (Solo)': ('c061', 250),
    'Cortado': ('c104', 150),
}


class ReviewRequired(ValueError):
    pass


def cents(value):
    return int((Decimal(str(value)) * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def stable_id(instance, kind, number):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f'guiti-lab:{instance}:{kind}:{number}'))


def command(instance, rows):
    """Recibe una comanda completa, obtenida del historial autenticado."""
    if not rows or len(rows) > 40:
        raise ReviewRequired('Comanda vacía o excesiva')
    first = rows[0]
    keys = ('command_id', 'session_id', 'table_no')
    if any(any(r[k] != first[k] for k in keys) for r in rows):
        raise ReviewRequired('No mezclar comandas, visitas o mesas')
    if len({r['id'] for r in rows}) != len(rows):
        raise ReviewRequired('Identificadores de línea repetidos')
    lines = []
    for r in sorted(rows, key=lambda x: x['id']):
        if r.get('cancelled') is not None:
            raise ReviewRequired('Anulación: resolver en Odoo, sin borrar cargos')
        if r['product'] not in FIXTURE or type(r['qty']) is not int or not 1 <= r['qty'] <= 99:
            raise ReviewRequired('Solo los tres productos y cantidades del piloto')
        product, price = FIXTURE[r['product']]
        lines.append({'uuid': stable_id(instance, 'line', r['id']), 'source_id': r['id'],
                      'product_key': product, 'qty': r['qty'], 'unit_cents': price,
                      'note': r.get('note') or ''})
    payload = {'instance': instance, 'command_id': first['command_id'],
               'visit_id': first['session_id'], 'table': first['table_no'], 'lines': lines}
    payload['digest'] = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return payload


def total(payload):
    return sum(l['qty'] * l['unit_cents'] for l in payload['lines'])
