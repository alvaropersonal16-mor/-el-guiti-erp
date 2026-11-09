"""Documentos de venta, caja (X/Z), arqueo y registro encadenado. Todo con datos ficticios y en simulación."""
import json
import sqlite3
import time
import unittest

from erp_case import ErpCase, BEER, KITCHEN, PULPO
import erp_fiscal

CLIENT = {'name': 'Bar Ficticio SL', 'nif': 'B12345674', 'address': 'Calle Inventada 5, 00000 Ciudad'}


class Nif(unittest.TestCase):
    def test_dni_nie_cif(self):
        self.assertEqual(erp_fiscal.check_nif('12345678Z'), '12345678Z')
        self.assertEqual(erp_fiscal.check_nif('1234 5678-z'), '12345678Z')       # tolera espacios y minúsculas
        self.assertIsNone(erp_fiscal.check_nif('12345678A'))
        self.assertEqual(erp_fiscal.check_nif('X1234567L'), 'X1234567L')
        self.assertIsNone(erp_fiscal.check_nif('X1234567A'))
        self.assertEqual(erp_fiscal.check_nif('B12345674'), 'B12345674')
        self.assertIsNone(erp_fiscal.check_nif('B12345675'))
        self.assertIsNone(erp_fiscal.check_nif('hola'))
        self.assertIsNone(erp_fiscal.check_nif(''))

    def test_largest_remainder_keeps_every_cent(self):
        shares = erp_fiscal.largest_remainder(1000, {1000: 333, 2100: 333, 400: 334})
        self.assertEqual(sum(shares.values()), 1000)
        self.assertEqual(sum(erp_fiscal.largest_remainder(7, {1000: 1, 2100: 1, 400: 1}).values()), 7)
        self.assertEqual(erp_fiscal.largest_remainder(5, {}), {})


class Fiscal(ErpCase):
    def sale(self, table=1, items=None, method='cash', client=None, pay=True):
        self.w1.tpv_order(table, items or [{'name': KITCHEN, 'qty': 2}])
        account = max(self.admin.call('/api/erp/accounts')['accounts'], key=lambda a: a['id'])
        if pay:
            (client or self.w1).call(f'/api/erp/accounts/{account["id"]}/payments', {'method': method, 'amount_cents': account['balance_cents']})
        return account['id'], account['balance_cents']

    def doc(self, account_id, kind='ticket', client=None, customer=None, expected=200):
        body = {'kind': kind, **({'customer': customer} if customer else {})}
        return (client or self.w1).call(f'/api/erp/accounts/{account_id}/documents', body, expected)

    def fetch(self, path, client=None):
        with (client or self.admin).opener.open(self.base + path) as response:
            return response.read().decode('utf-8'), response.headers.get('Content-Type')

    # ------------------------------------------------------------ tickets y facturas
    def test_ticket_only_for_paid_account_with_exact_vat(self):
        account, total = self.sale(pay=False)
        self.doc(account, expected=409)                                            # sin cobrar no se documenta
        self.w1.call(f'/api/erp/accounts/{account}/payments', {'method': 'card', 'amount_cents': total})
        made = self.doc(account)
        self.assertRegex(made['code'], r'^T-\d{4}-00001$')
        self.assertEqual(made['total_cents'], total)
        self.assertFalse(made['tax_verified'])                                     # IVA aún propuesto: se avisa
        detail = self.admin.call(f'/api/erp/fiscal/documents/{made["id"]}')
        vat = detail['document']['vat']
        self.assertEqual(sum(v['gross_cents'] for v in vat), total)
        for v in vat:
            self.assertEqual(v['base_cents'] + v['tax_cents'], v['gross_cents'])
        self.assertTrue(detail['document']['simulation'])
        self.doc(account, expected=409)                                            # un único ticket vigente por cuenta
        self.w2.call(f'/api/erp/accounts/{account}/documents', {'kind': 'ticket'}, 403)   # sin permiso de caja

    def test_ticket_rejects_customer_and_invoice_needs_valid_one(self):
        account, _ = self.sale()
        self.doc(account, customer=CLIENT, expected=400)
        for bad in ({}, {**CLIENT, 'nif': 'B12345675'}, {**CLIENT, 'name': ''}, {**CLIENT, 'address': ''}, {**CLIENT, 'extra': 1}, {**CLIENT, 'email': 'sin-arroba'}):
            self.doc(account, 'invoice', customer=bad, expected=400)
        made = self.doc(account, 'invoice', customer={**CLIENT, 'email': 'compras@ejemplo.invalid'})
        self.assertRegex(made['code'], r'^F-\d{4}-00001$')

    def test_invoice_replaces_ticket_and_it_stops_counting(self):
        account, total = self.sale()
        ticket = self.doc(account)
        invoice = self.doc(account, 'invoice', customer=CLIENT)
        self.assertEqual(invoice['replaces_id'], ticket['id'])
        summary = self.admin.call('/api/erp/fiscal/summary')
        self.assertEqual(summary['documents'], 1)                                   # solo la factura computa
        self.assertEqual(summary['total_cents'], total)
        rows = self.admin.call('/api/erp/fiscal/documents')['documents']
        self.assertTrue(next(r for r in rows if r['id'] == ticket['id'])['replaced'])

    def test_rectification_is_total_manager_only_and_once(self):
        account, total = self.sale()
        invoice = self.doc(account, 'invoice', customer=CLIENT)
        self.w1.call(f'/api/erp/fiscal/documents/{invoice["id"]}/rectify', {'reason': 'Error de NIF'}, 403)   # cajero no rectifica
        self.manager.call(f'/api/erp/fiscal/documents/{invoice["id"]}/rectify', {}, 400)
        made = self.manager.call(f'/api/erp/fiscal/documents/{invoice["id"]}/rectify', {'reason': 'Error de NIF'})
        self.assertEqual(made['total_cents'], -total)
        self.assertRegex(made['code'], r'^R-\d{4}-00001$')
        detail = self.admin.call(f'/api/erp/fiscal/documents/{made["id"]}')
        for v in detail['document']['vat']:
            self.assertLessEqual(v['gross_cents'], 0)
            self.assertEqual(v['base_cents'] + v['tax_cents'], v['gross_cents'])
        self.manager.call(f'/api/erp/fiscal/documents/{invoice["id"]}/rectify', {'reason': 'otra vez'}, 409)
        self.manager.call(f'/api/erp/fiscal/documents/{made["id"]}/rectify', {'reason': 'x'}, 409)
        self.assertEqual(self.admin.call('/api/erp/fiscal/summary')['total_cents'], 0)       # factura + rectificativa = 0
        again = self.doc(account, 'invoice', customer={**CLIENT, 'nif': '12345678Z'})        # tras rectificar se puede emitir la correcta
        self.assertRegex(again['code'], r'^F-\d{4}-00002$')

    def test_numbers_are_consecutive_per_series(self):
        codes = []
        for table in (1, 2, 3):
            account, _ = self.sale(table)
            codes.append(self.doc(account)['code'])
        self.assertEqual([c.rsplit('-', 1)[1] for c in codes], ['00001', '00002', '00003'])
        self.assertTrue(self.admin.call('/api/erp/fiscal/verify')['documents']['ok'])

    def test_line_changes_are_frozen_in_the_document(self):
        account, total = self.sale(items=[{'name': KITCHEN, 'qty': 1}, {'name': BEER, 'qty': 2}])
        made = self.doc(account)
        with self.db() as db:
            db.execute('UPDATE erp_products SET price_cents=9999,tax_rate_bp=300')
            db.commit()
        detail = self.admin.call(f'/api/erp/fiscal/documents/{made["id"]}')
        self.assertEqual(detail['total_cents'], total)
        self.assertEqual(sum(l['gross_cents'] for l in detail['document']['lines']), total)

    def test_cancelled_units_do_not_appear_in_the_document(self):
        self.w1.tpv_order(1, [{'name': KITCHEN, 'qty': 3}])
        account = max(self.admin.call('/api/erp/accounts')['accounts'], key=lambda a: a['id'])
        order = next(o for o in self.admin.call('/api/state')['orders'] if o['table_no'] == 1)
        self.cocina.call('/api/pick', {'id': order['id'], 'version': order['version']})
        charge = self.admin.call(f'/api/erp/accounts/{account["id"]}')['charges'][0]
        self.manager.call(f'/api/erp/accounts/{account["id"]}/corrections', {'charge_id': charge['id'], 'units': 1, 'reason': 'Error de servicio'})
        detail = self.admin.call(f'/api/erp/accounts/{account["id"]}')
        self.w1.call(f'/api/erp/accounts/{account["id"]}/payments', {'method': 'cash', 'amount_cents': detail['balance_cents']})
        made = self.doc(account['id'])
        self.assertEqual(made['total_cents'], detail['balance_cents'])

    # ------------------------------------------------------------ impresión y libro
    def test_print_view_marks_simulation_escapes_and_logs_copies(self):
        account, _ = self.sale()
        made = self.doc(account, 'invoice', customer={**CLIENT, 'name': 'Bar <b>Raro</b> SL'})
        page, kind = self.fetch(f'/api/erp/fiscal/documents/{made["id"]}/print')
        self.assertIn('text/html', kind)
        self.assertIn('SIMULACIÓN', page)
        self.assertIn('&lt;b&gt;Raro&lt;/b&gt;', page)
        self.assertNotIn('<b>Raro</b>', page)
        self.assertIn('PROPUESTOS', page)                                           # IVA sin verificar: aviso visible
        before = len(self.admin.call('/api/erp/fiscal/audit?limit=200')['entries'])
        self.fetch(f'/api/erp/fiscal/documents/{made["id"]}/print?copy=1')
        entries = self.admin.call('/api/erp/fiscal/audit?limit=200')['entries']
        self.assertEqual(len(entries), before + 1)
        self.assertEqual(entries[0]['action'], 'document_copy')

    def test_book_csv_and_search(self):
        a1, total1 = self.sale(1)
        a2, _ = self.sale(2, [{'name': BEER, 'qty': 1}])
        self.doc(a1)
        invoice = self.doc(a2, 'invoice', customer=CLIENT)
        csv_text, kind = self.fetch('/api/erp/fiscal/book.csv')
        self.assertIn('text/csv', kind)
        lines = csv_text.lstrip('﻿').strip().splitlines()
        self.assertTrue(lines[0].startswith('codigo;tipo;fecha;cliente;nif;base_4;cuota_4;base_10;cuota_10'))
        self.assertEqual(len(lines), 3)
        self.assertIn('PROPUESTO (sin validar)', lines[1])
        found = self.admin.call('/api/erp/fiscal/documents?q=B12345674')
        self.assertEqual([d['id'] for d in found['documents']], [invoice['id']])
        self.assertEqual(self.admin.call('/api/erp/fiscal/documents?kind=ticket')['total'], 1)
        self.admin.call('/api/erp/fiscal/documents?from=2020-13-45', expected=400)
        self.assertEqual(self.admin.call('/api/erp/fiscal/documents?q=%25')['total'], 0)    # «%» se busca literal

    def test_issuer_settings_validate_nif(self):
        self.manager.call('/api/erp/fiscal/settings', {'fiscal_nif': 'B12345675'}, 400)
        self.manager.call('/api/erp/fiscal/settings', {'fiscal_nif': 'B12345674', 'fiscal_name': 'Guiti Ficticio SL'})
        account, _ = self.sale()
        made = self.doc(account)
        self.assertEqual(self.admin.call(f'/api/erp/fiscal/documents/{made["id"]}')['document']['issuer']['nif'], 'B12345674')
        self.w1.call('/api/erp/fiscal/settings', {'fiscal_name': 'x'}, 403)

    # ------------------------------------------------------------ inmutabilidad y cadena
    def test_documents_are_immutable_and_tampering_is_detected(self):
        account, _ = self.sale()
        made = self.doc(account)
        self.assertTrue(self.admin.call('/api/erp/fiscal/verify')['ok'])
        with self.db() as db:
            for sql in ('UPDATE erp_documents SET total_cents=1', 'DELETE FROM erp_documents', 'UPDATE erp_audit_chain SET action=\'x\'',
                        'DELETE FROM erp_audit_chain'):
                with self.assertRaises(sqlite3.IntegrityError, msg=sql):
                    db.execute(sql)
        # Alguien con acceso al fichero quita la protección y manipula el importe: la verificación lo delata.
        with self.db() as db:
            db.execute('DROP TRIGGER erp_documents_no_update')
            body = json.loads(db.execute('SELECT body FROM erp_documents WHERE id=?', (made['id'],)).fetchone()[0])
            body['total_cents'] = 1
            db.execute('UPDATE erp_documents SET body=?', (json.dumps(body, sort_keys=True, separators=(',', ':'), ensure_ascii=False),))
            db.commit()
        report = self.admin.call('/api/erp/fiscal/verify')
        self.assertFalse(report['ok'])
        self.assertEqual(report['documents']['broken_at'], made['id'])

    def test_missing_number_is_reported_as_a_gap(self):
        ids = []
        for table in (1, 2, 3):
            account, _ = self.sale(table)
            ids.append(self.doc(account)['id'])
        with self.db() as db:
            for t in ('erp_documents_no_delete',):
                db.execute(f'DROP TRIGGER {t}')
            db.execute('DELETE FROM erp_documents WHERE id=?', (ids[1],))
            db.commit()
        report = self.admin.call('/api/erp/fiscal/verify')
        self.assertFalse(report['ok'])

    def test_audit_chain_records_actions_in_order(self):
        account, _ = self.sale()
        made = self.doc(account, 'invoice', customer=CLIENT)
        self.manager.call(f'/api/erp/fiscal/documents/{made["id"]}/rectify', {'reason': 'Prueba'})
        self.manager.call('/api/erp/cash/movements', {'kind': 'in', 'amount_cents': 500, 'reason': 'Cambio'})
        actions = [e['action'] for e in reversed(self.admin.call('/api/erp/fiscal/audit')['entries'])]
        self.assertEqual(actions, ['document_issued', 'document_rectified', 'cash_movement'])
        self.assertTrue(self.admin.call('/api/erp/fiscal/verify')['audit']['ok'])

    # ------------------------------------------------------------ caja
    def test_cash_x_report_expected_cash_and_permissions(self):
        self.w1.call('/api/erp/cash/report', expected=403)                          # el cajero no ve el arqueo
        _, cash_total = self.sale(1, method='cash')
        _, card_total = self.sale(2, [{'name': BEER, 'qty': 2}], method='card')
        self.manager.call('/api/erp/cash/movements', {'kind': 'in', 'amount_cents': 2000, 'reason': 'Fondo de cambio'})
        self.manager.call('/api/erp/cash/movements', {'kind': 'out', 'amount_cents': 500, 'reason': 'Compra de hielo'})
        self.w1.call('/api/erp/cash/movements', {'kind': 'out', 'amount_cents': 1, 'reason': 'x'}, 403)
        self.manager.call('/api/erp/cash/movements', {'kind': 'out', 'amount_cents': 0, 'reason': 'x'}, 400)
        self.manager.call('/api/erp/cash/movements', {'kind': 'out', 'amount_cents': 5, 'reason': ''}, 400)
        x = self.manager.call('/api/erp/cash/report')
        report = x['report']
        self.assertEqual(report['payments']['cash']['cents'], cash_total)
        self.assertEqual(report['payments']['card']['cents'], card_total)
        self.assertEqual(report['expected_cash_cents'], cash_total + 2000 - 500)
        self.assertEqual(report['net']['total'], cash_total + card_total)
        self.assertEqual(sum(v['gross_cents'] for v in report['vat']), cash_total + card_total)
        for v in report['vat']:
            self.assertEqual(v['base_cents'] + v['tax_cents'], v['gross_cents'])
        self.assertEqual(report['tax_unverified_accounts'], 2)
        self.assertEqual(len(x['movements']), 2)

    def test_z_close_arqueo_difference_needs_reason_and_opens_next_shift(self):
        _, cash_total = self.sale(1, method='cash')
        self.manager.call('/api/erp/cash/close', {'counted_cash_cents': cash_total - 100}, 409)        # diferencia sin motivo
        self.w1.call('/api/erp/cash/close', {'counted_cash_cents': cash_total}, 403)
        closed = self.manager.call('/api/erp/cash/close', {'counted_cash_cents': cash_total - 100, 'note': 'Faltan 1 € de cambio', 'next_opening_cents': 5000})
        self.assertEqual((closed['number'], closed['difference_cents'], closed['expected_cash_cents']), (1, -100, cash_total))
        # El turno siguiente empieza con el fondo indicado y sin los cobros anteriores.
        report = self.manager.call('/api/erp/cash/report')['report']
        self.assertEqual((report['opening_cents'], report['payments']['cash']['cents'], report['expected_cash_cents']), (5000, 0, 5000))
        _, second = self.sale(2, method='cash')
        exact = self.manager.call('/api/erp/cash/close', {'counted_cash_cents': 5000 + second})
        self.assertEqual((exact['number'], exact['difference_cents']), (2, 0))
        closes = self.manager.call('/api/erp/cash/closes')['closes']
        self.assertEqual([c['number'] for c in closes], [2, 1])
        frozen = self.manager.call(f'/api/erp/cash/closes/{closed["id"]}')
        self.assertEqual(frozen['report']['payments']['cash']['cents'], cash_total)
        page, _ = self.fetch(f'/api/erp/cash/closes/{closed["id"]}/print', self.manager)
        self.assertIn('Cierre Z nº 1', page)
        self.assertIn('SIMULACIÓN', page)
        verify = self.admin.call('/api/erp/fiscal/verify')
        self.assertTrue(verify['ok'])
        self.assertEqual(verify['cash_closes']['count'], 2)

    def test_open_accounts_need_confirmation_and_closes_are_immutable(self):
        self.sale(1, pay=False)                                                     # cuenta abierta con saldo
        self.manager.call('/api/erp/cash/close', {'counted_cash_cents': 0}, 409)
        done = self.manager.call('/api/erp/cash/close', {'counted_cash_cents': 0, 'confirm_open_accounts': True})
        self.assertEqual(done['number'], 1)
        with self.db() as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute('UPDATE erp_cash_closes SET counted_cash_cents=1')

    def test_payment_after_close_goes_to_the_new_shift_and_retry_is_idempotent(self):
        self.manager.call('/api/erp/cash/close', {'counted_cash_cents': 0}, 200, request_id='cierre-idempotente-0001')
        again = self.manager.call('/api/erp/cash/close', {'counted_cash_cents': 0}, 200, request_id='cierre-idempotente-0001')
        self.assertEqual(again['number'], 1)
        self.assertEqual(len(self.manager.call('/api/erp/cash/closes')['closes']), 1)       # un reintento no cierra dos veces
        self.sale(1)
        self.assertEqual(self.scalar('SELECT COUNT(*) FROM erp_cash_sessions WHERE closed IS NULL'), 1)
        self.assertEqual(self.manager.call('/api/erp/cash/report')['report']['payments']['cash']['count'], 1)

    def test_refund_reduces_net_and_vat_in_the_report(self):
        self.w1.tpv_order(1, [{'name': KITCHEN, 'qty': 1}])
        account = max(self.admin.call('/api/erp/accounts')['accounts'], key=lambda a: a['id'])
        paid = self.w1.call(f'/api/erp/accounts/{account["id"]}/payments', {'method': 'card', 'amount_cents': account['balance_cents']})
        charge = self.admin.call(f'/api/erp/accounts/{account["id"]}')['charges'][0]
        self.manager.call(f'/api/erp/accounts/{account["id"]}/refunds', {'payment_id': paid['payment_id'], 'charge_id': charge['id'], 'units': 1, 'reason': 'Plato equivocado'})
        report = self.manager.call('/api/erp/cash/report')['report']
        self.assertEqual(report['refunds']['card']['cents'], account['balance_cents'])
        self.assertEqual(report['net']['total'], 0)
        self.assertEqual(sum(v['gross_cents'] for v in report['vat']), 0)

    def test_mixed_rates_split_exactly_in_report(self):
        # Por unidades (cobro exacto) y por importe (reparto proporcional) deben sumar siempre el cobro.
        _, total = self.sale(1, [{'name': KITCHEN, 'qty': 1}, {'name': BEER, 'qty': 3}, {'name': PULPO, 'qty': 1}], method='cash')
        report = self.manager.call('/api/erp/cash/report')['report']
        self.assertEqual(sum(v['gross_cents'] for v in report['vat']), total)

    def test_migration_is_idempotent_across_restart(self):
        account, _ = self.sale()
        self.doc(account)
        self.restart()
        self.assertEqual(self.scalar("SELECT value FROM erp_meta WHERE key='version'"), '22')
        self.assertEqual(self.admin.call('/api/erp/fiscal/verify')['documents']['count'], 1)


if __name__ == '__main__':
    unittest.main()
