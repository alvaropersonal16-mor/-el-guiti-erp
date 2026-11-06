"""Plano de sala, familias con icono y permiso de cobro (simulación ERP).

Lo usan la PDA (/pda) y el TPV (/tpv). No cambia comandas, cuentas ni cobros: solo
añade configuración de sala y quién puede cobrar.
"""
import time

from flask import g, jsonify

from erp import blueprint, require_manager
from erp_menu import write, text

SHAPES = ('square', 'round', 'rect')
DEFAULT_ICONS = {
    'Entrantes y tapas': ('🥘', '#7a8f3a'), 'Mariscos': ('🦐', '#d9643b'), 'Rebozados y frituras': ('🍤', '#d89b2b'),
    'Bocadillos': ('🥖', '#b9783f'), 'Ensaladas': ('🥗', '#4f9a4a'), 'Montaditos y carnes': ('🥪', '#a35b3a'),
    'Bebidas': ('🍺', '#c9a227'), 'Cafés y copas': ('☕', '#6f4e37'),
}


def migrate_v15(db):
    # Permiso de cobro: se rehace la tabla para admitir 'cashier' además de 'manager'.
    db.execute('''CREATE TABLE erp_permissions_new (
        user_id INTEGER NOT NULL REFERENCES users(id),
        permission TEXT NOT NULL CHECK(permission IN ('manager','cashier')), PRIMARY KEY(user_id,permission))''')
    db.execute('INSERT INTO erp_permissions_new SELECT user_id,permission FROM erp_permissions')
    db.execute('DROP TABLE erp_permissions')
    db.execute('ALTER TABLE erp_permissions_new RENAME TO erp_permissions')
    db.execute('''CREATE TABLE erp_floor (
        table_no INTEGER PRIMARY KEY CHECK(table_no BETWEEN 1 AND 35), zone TEXT NOT NULL, label TEXT NOT NULL,
        x INTEGER NOT NULL CHECK(x BETWEEN 0 AND 1000), y INTEGER NOT NULL CHECK(y BETWEEN 0 AND 1000),
        w INTEGER NOT NULL CHECK(w BETWEEN 40 AND 400), h INTEGER NOT NULL CHECK(h BETWEEN 40 AND 400),
        shape TEXT NOT NULL CHECK(shape IN ('square','round','rect')))''')
    rows = []
    for n in range(1, 36):   # plano inicial ficticio: 20 mesas en salón y 15 en terraza
        if n <= 20:
            i = n - 1
            rows.append((n, 'Salón', 'S%d' % n, 40 + (i % 5) * 190, 50 + (i // 5) * 230, 120, 120, 'round' if i % 3 == 1 else 'square'))
        else:
            i = n - 21
            rows.append((n, 'Terraza', 'T%d' % (n - 20), 40 + (i % 5) * 190, 60 + (i // 5) * 300, 150, 110, 'rect'))
    db.executemany('INSERT INTO erp_floor VALUES(?,?,?,?,?,?,?,?)', rows)
    db.execute('''CREATE TABLE erp_categories (
        name TEXT PRIMARY KEY, icon TEXT NOT NULL, color TEXT NOT NULL, sort_order INTEGER NOT NULL DEFAULT 0)''')
    for index, (name,) in enumerate(db.execute('SELECT category FROM erp_products GROUP BY category ORDER BY MIN(sort_order)').fetchall()):
        icon, color = DEFAULT_ICONS.get(name, ('🍽️', '#5f7d6e'))
        db.execute('INSERT INTO erp_categories VALUES(?,?,?,?)', (name, icon, color, index))
    db.execute("UPDATE erp_meta SET value='15' WHERE key='version'")


def ensure_category(db, name):
    """Una categoría nueva escrita en la carta aparece con icono por defecto."""
    if not db.execute('SELECT 1 FROM erp_categories WHERE name=?', (name,)).fetchone():
        order = db.execute('SELECT COALESCE(MAX(sort_order),0)+1 FROM erp_categories').fetchone()[0]
        icon, color = DEFAULT_ICONS.get(name, ('🍽️', '#5f7d6e'))
        db.execute('INSERT INTO erp_categories VALUES(?,?,?,?)', (name, icon, color, order))


def categories(db):
    return [dict(r) for r in db.execute('SELECT name,icon,color,sort_order FROM erp_categories ORDER BY sort_order,name')]


def can_charge(db):
    """Cobran administración, encargados y quien tenga permiso de cobro."""
    if g.actor['role'] == 'admin':
        return True
    return bool(db.execute("SELECT 1 FROM erp_permissions WHERE user_id=? AND permission IN ('manager','cashier')", (g.actor['id'],)).fetchone())


# ---------------------------------------------------------------- familias
@blueprint.post('/menu/categories')
def save_category():
    from server import RequestError, event, integer

    def build(db, data):
        if set(data) - {'name', 'icon', 'color', 'sort_order'} or 'name' not in data:
            raise RequestError('Categoría inválida')
        name = text(data['name'], 'Categoría', 40)
        before = db.execute('SELECT * FROM erp_categories WHERE name=?', (name,)).fetchone()
        if before is None:
            raise RequestError('Categoría no encontrada: créala desde un producto', 404)
        fields = {}
        if 'icon' in data:
            fields['icon'] = text(data['icon'], 'Icono', 8)
        if 'color' in data:
            import re
            if not isinstance(data['color'], str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', data['color']):
                raise RequestError('Color: formato #RRGGBB')
            fields['color'] = data['color'].lower()
        if 'sort_order' in data:
            fields['sort_order'] = integer(data['sort_order'], 'Orden', 0, 1000)
        changes = {k: v for k, v in fields.items() if before[k] != v}
        if changes:
            db.execute('UPDATE erp_categories SET %s WHERE name=?' % ','.join(f'{k}=?' for k in changes), (*changes.values(), name))
            event(db, 'erp_category_changed', {'category': name, 'before': {k: before[k] for k in changes}, 'after': changes})
        return {'ok': True}
    return jsonify(write(build))


# ---------------------------------------------------------------- permiso de cobro
@blueprint.post('/permissions/cashier')
def set_cashier():
    from server import RequestError, event, integer
    if g.actor['role'] != 'admin':
        raise RequestError('Solo administración puede cambiar permisos', 403)

    def build(db, data):
        if set(data) != {'user_id', 'enabled'} or type(data['enabled']) is not bool:
            raise RequestError('Permiso inválido')
        user = db.execute("SELECT id,username FROM users WHERE id=? AND role='waiter' AND enabled=1", (integer(data['user_id'], 'Usuario', 1),)).fetchone()
        if not user:
            raise RequestError('Camarero no disponible', 404)
        if data['enabled']:
            db.execute("INSERT OR IGNORE INTO erp_permissions VALUES(?,'cashier')", (user['id'],))
        else:
            db.execute("DELETE FROM erp_permissions WHERE user_id=? AND permission='cashier'", (user['id'],))
        event(db, 'erp_cashier_permission', {'user_id': user['id'], 'username': user['username'], 'enabled': data['enabled']})
        return {'ok': True, 'enabled': data['enabled']}
    return jsonify(write(build, manager=False))
