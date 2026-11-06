import sqlite3
import server
from catalog import CATALOG
from http_fixture import IsolatedHTTPCase


class RealCatalog(IsolatedHTTPCase):
    def test_catalog_integrity_and_stations(self):
        ids = [p[0] for p in CATALOG]; names = [p[1] for p in CATALOG]
        self.assertEqual(len(set(ids)), len(ids)); self.assertEqual(len(set(names)), len(names))
        for _, name, station, category in CATALOG:
            self.assertIn(station, ('cocina', 'montaditos', 'barra'))
            expected = {'Entrantes y tapas': 'barra', 'Ensaladas': 'barra', 'Bebidas': 'barra', 'Cafés y copas': 'barra',
                        'Bocadillos': 'montaditos', 'Montaditos y carnes': 'montaditos', 'Mariscos': 'cocina', 'Rebozados y frituras': 'cocina'}[category]
            if name == 'Pulpo al horno': expected = 'barra'  # excepción pedida: el pulpo se sirve desde barra
            self.assertEqual(station, expected, name)
        count = lambda s: sum(p[2] == s for p in CATALOG)
        self.assertEqual((count('cocina'), count('montaditos'), count('barra')), (27, 32, 54))
        menu = self.state()['menu']
        self.assertEqual([m['id'] for m in menu], ids)

    def test_old_provisional_names_rejected_for_new_orders(self):
        for name in ('Almejas', 'Montadito de bacon', 'Montadito de pechuga'):
            self.action('order', {'table': 3, 'request_id': 'old-name-%s-0000000' % len(name), 'items': [{'name': name, 'qty': 1}]}, 400)

    def test_historical_lines_survive_and_new_menu_works(self):
        line, = self.order(4, ('Croquetas', 2))
        with server.conn() as c:  # simula un pedido anterior a la carta real
            c.execute("UPDATE orders SET product='Gambas al ajillo' WHERE id=?", (line['id'],))
        legacy = next(o for o in self.state()['orders'] if o['id'] == line['id'])
        self.assertEqual(legacy['product'], 'Gambas al ajillo')
        self.assertNotIn(legacy['product'], [m['name'] for m in self.state()['menu']])
        self.pick(legacy)  # se puede recoger aunque ya no esté en la carta
        self.assertNotIn(line['id'], [o['id'] for o in self.operational_state()['orders']])
