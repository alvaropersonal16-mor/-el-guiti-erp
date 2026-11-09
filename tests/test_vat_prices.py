"""Precios e IVA: base/cuota, tipos por modalidad, histórico inmutable e importación verificada."""
import unittest

from erp_case import ErpCase, BEER, KITCHEN
from erp_vat import split_vat, propose


class SplitVat(unittest.TestCase):
    def test_base_and_quota_add_up_to_gross(self):
        self.assertEqual(split_vat(110, 1000), (100, 10))
        self.assertEqual(split_vat(121, 2100), (100, 21))
        self.assertEqual(split_vat(0, 1000), (0, 0))
        for gross in range(0, 3000):
            for rate in (0, 400, 700, 1000, 2100):
                base, tax = split_vat(gross, rate)
                self.assertEqual(base + tax, gross)
                self.assertLessEqual(abs(base * (10000 + rate) - gross * 10000), (10000 + rate) // 2 + 1)

    def test_proposals_flag_alcohol_takeaway_and_doubts(self):
        self.assertEqual(propose('Caña estrella levante', 'Bebidas', 'barra')[:2], (1000, 2100))
        self.assertEqual(propose('Croquetas', 'Rebozados y frituras', 'cocina')[:2], (1000, 1000))
        self.assertIn('DUDA', propose('Casera 0,5l', 'Bebidas', 'barra')[2])


class VatAndPrices(ErpCase):
    def products(self):
        return {p['name']: p for p in self.admin.call('/api/erp/menu')['products']}

    def test_all_products_start_pending_validation_with_simulated_prices(self):
        report = self.manager.call('/api/erp/menu/validation')
        self.assertEqual(report['total_active'], report['prices_pending'])
        self.assertEqual(report['total_active'], report['taxes_pending'])
        self.assertTrue(all(p['price_status'] == 'simulated' and p['tax_status'] == 'pending' for p in report['pending']))

    def test_dine_in_and_takeaway_rates_differ_and_are_snapshotted(self):
        pda = self.w1
        state = pda.call('/api/state')
        table = pda.call('/api/erp/tables')['tables'][0]
        rid = 'a' * 20
        pda.call('/api/order', {'table': table['table'], 'session_id': None, 'table_version': table['table_version'], 'request_id': rid, 'pause': False,
                                'items': [{'name': BEER, 'qty': 1}]}, request_id=rid)
        self.take(items=[{'name': BEER, 'qty': 1}], minutes=5)
        c = self.db()
        rates = [tuple(r) for r in c.execute('SELECT modality,tax_rate_bp FROM erp_charges ORDER BY id')]
        c.close()
        self.assertEqual(rates, [('dine_in', 1000), ('takeaway', 2100)])
        # cambiar la carta no altera lo ya cargado
        self.admin.call(f'/api/erp/menu/products/{self.products()[BEER]["id"]}', {'price_cents': 999, 'tax_rate_bp': 400})
        self.assertEqual(self.scalar('SELECT price_cents FROM erp_charges ORDER BY id LIMIT 1') != 999, True)
        self.assertEqual(self.scalar('SELECT tax_rate_bp FROM erp_charges ORDER BY id LIMIT 1'), 1000)

    def test_tax_summary_by_rate_and_modality(self):
        self.take(items=[{'name': BEER, 'qty': 2}, {'name': KITCHEN, 'qty': 1}], minutes=5)
        summary = self.manager.call('/api/erp/tax/summary')
        self.assertFalse(summary['fiscal'])
        for row in summary['rows']:
            self.assertEqual(row['base_cents'] + row['tax_cents'], row['gross_cents'])
        self.assertEqual({(r['rate_bp'], r['modality']) for r in summary['rows']}, {(2100, 'takeaway'), (1000, 'takeaway')})
        self.w2.call('/api/erp/tax/summary', expected=403)

    def csv(self, rows):
        return 'id;nombre;pvp_eur;iva_mesa_pct;iva_llevar_pct;verificado\n' + '\n'.join(rows)

    def test_import_preview_changes_nothing_and_apply_only_verified_rows(self):
        beer = self.products()[BEER]
        croq = self.products()[KITCHEN]
        text = self.csv([f'{beer["id"]};x;2,50;10;21;si', f'{croq["id"]};x;9,90;10;10;no'])
        preview = self.manager.call('/api/erp/menu/import', {'csv': text, 'apply': False})
        self.assertFalse(preview['applied'])
        self.assertEqual(self.products()[BEER]['price_cents'], beer['price_cents'])
        done = self.manager.call('/api/erp/menu/import', {'csv': text, 'apply': True})
        self.assertTrue(done['applied'])
        self.assertEqual(self.products()[BEER]['price_cents'], 250)
        self.assertEqual(self.products()[KITCHEN]['price_cents'], croq['price_cents'])      # sin verificar: no se toca
        c = self.db()
        row = c.execute('SELECT price_status,tax_status FROM erp_products WHERE id=?', (beer['id'],)).fetchone()
        history = c.execute("SELECT field,new_value FROM erp_product_history WHERE product_id=? AND source='import'", (beer['id'],)).fetchall()
        c.close()
        self.assertEqual(tuple(row), ('verified', 'verified'))
        self.assertIn(('price_cents', '250'), [tuple(h) for h in history])
        report = self.manager.call('/api/erp/menu/validation')
        self.assertNotIn(beer['id'], [p['id'] for p in report['pending']])

    def test_import_is_all_or_nothing_and_validates(self):
        beer = self.products()[BEER]
        bad = self.csv([f'{beer["id"]};x;3,00;10;21;si', 'zz999;x;1,00;10;10;si'])
        self.manager.call('/api/erp/menu/import', {'csv': bad, 'apply': True}, 404)
        self.assertEqual(self.products()[BEER]['price_cents'], beer['price_cents'])
        self.manager.call('/api/erp/menu/import', {'csv': self.csv([f'{beer["id"]};x;abc;10;21;si']), 'apply': True}, 400)
        self.manager.call('/api/erp/menu/import', {'csv': self.csv([f'{beer["id"]};x;1;10;21;si', f'{beer["id"]};x;2;10;21;si']), 'apply': True}, 400)
        self.w2.call('/api/erp/menu/import', {'csv': bad, 'apply': False}, 403)

    def test_template_and_history_endpoints(self):
        raw = self.manager.opener.open(self.base + '/api/erp/menu/template.csv').read().decode()
        self.assertTrue(raw.startswith('id;nombre;pvp_eur'))
        self.assertIn(KITCHEN, raw)
        self.assertGreater(raw.count('\n'), 100)
        # los precios simulados no se exportan como si fueran reales
        self.assertNotIn(';2,00;', raw)


if __name__ == '__main__':
    unittest.main()
