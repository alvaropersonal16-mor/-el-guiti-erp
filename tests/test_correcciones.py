"""Revisión final: precio/IVA congelados al confirmar, avisos de activación, fichas de cliente solo expresas, listado para la gestoría."""
import csv
import io
import time
import unittest

from erp_case import ErpCase, BEER, KITCHEN, MONT
from test_crm import when, next_weekday


class FrozenPrice(ErpCase):
    def product(self, name):
        return next(p for p in self.admin.call('/api/erp/menu')['products'] if p['name'] == name)

    def charge(self):
        c = self.db()
        try:
            return dict(c.execute('SELECT * FROM erp_charges ORDER BY id DESC LIMIT 1').fetchone())
        finally:
            c.close()

    def test_price_and_vat_are_frozen_at_confirmation_not_activation(self):
        p = self.product(BEER)
        made = self.take(items=[{'name': BEER, 'qty': 2, 'supplements': ['queso']}], minutes=60)
        estimate = self.get_take(made['id'])['estimate_cents']
        self.assertEqual(estimate, 2 * (p['price_cents'] + 100))
        # La carta cambia ANTES de la activación: precio, IVA y suplemento.
        self.admin.call(f'/api/erp/menu/products/{p["id"]}', {'price_cents': 999, 'tax_rate_bp': 400})
        self.admin.call('/api/erp/menu/supplements/queso', {'price_cents': 777})
        self.tick(time.time() + 50 * 60)
        t = self.get_take(made['id'])
        c = self.charge()
        self.assertEqual((c['price_cents'], c['tax_rate_bp'], c['modality']), (p['price_cents'], 2100, 'takeaway'))
        self.assertEqual(t['account']['charged_cents'], estimate)
        db = self.db()
        try:
            self.assertEqual(db.execute('SELECT price_cents FROM erp_charge_supplements').fetchone()[0], 100)
        finally:
            db.close()
        self.assertEqual(t['lines'][0]['unit_cents'], p['price_cents'] + 100)

    def test_retired_product_still_activates_with_its_frozen_price(self):
        p = self.product(KITCHEN)
        made = self.take(items=[{'name': KITCHEN, 'qty': 1}], minutes=60)
        self.admin.call(f'/api/erp/menu/products/{p["id"]}', {'active': False})
        self.tick(time.time() + 50 * 60)
        t = self.get_take(made['id'])
        self.assertEqual((t['status'], t['account']['charged_cents']), ('preparing', p['price_cents']))
        self.take(items=[{'name': KITCHEN, 'qty': 1}], expected=400)            # un pedido NUEVO sí rechaza el producto retirado

    def test_modifying_items_refreezes_but_moving_pickup_does_not(self):
        p = self.product(BEER)
        made = self.take(items=[{'name': BEER, 'qty': 1}], minutes=90)
        self.admin.call(f'/api/erp/menu/products/{p["id"]}', {'price_cents': 555})
        t = self.get_take(made['id'])
        self.w1.call(f'/api/erp/takeaways/{made["id"]}/modify', {'version': t['version'], 'pickup_at': time.time() + 80 * 60})
        self.assertEqual(self.get_take(made['id'])['lines'][0]['unit_cents'], p['price_cents'])      # sigue congelado
        t = self.get_take(made['id'])
        self.w1.call(f'/api/erp/takeaways/{made["id"]}/modify', {'version': t['version'], 'items': [{'name': BEER, 'qty': 1}]})
        self.assertEqual(self.get_take(made['id'])['lines'][0]['unit_cents'], 555)                    # nueva confirmación = precio vigente
        self.assertEqual(self.get_take(made['id'])['estimate_cents'], 555)

    def test_items_added_after_activation_use_current_price(self):
        p = self.product(BEER)
        made = self.take(items=[{'name': BEER, 'qty': 1}], minutes=5)
        self.admin.call(f'/api/erp/menu/products/{p["id"]}', {'price_cents': 600})
        t = self.get_take(made['id'])
        self.w1.call(f'/api/erp/takeaways/{made["id"]}/modify', {'version': t['version'], 'add_items': [{'name': BEER, 'qty': 1}]})
        self.assertEqual(self.get_take(made['id'])['account']['charged_cents'], p['price_cents'] + 600)

    def test_collection_amount_is_the_frozen_total(self):
        p = self.product(BEER)
        made = self.take(items=[{'name': BEER, 'qty': 3}], minutes=60)
        self.admin.call(f'/api/erp/menu/products/{p["id"]}', {'price_cents': 1})
        self.tick(time.time() + 50 * 60)
        t = self.pick_all(made['id'])
        done = self.w1.call(f'/api/erp/takeaways/{made["id"]}/collect', {'version': t['version'], 'method': 'card'})
        self.assertEqual(done['amount_cents'], 3 * p['price_cents'])

    def test_historic_vat_keeps_rate_and_verification_state(self):
        beer = self.product(BEER)
        self.take(items=[{'name': BEER, 'qty': 1}], minutes=5)                         # IVA propuesto (sin verificar)
        text = f'id;nombre;pvp_eur;iva_mesa_pct;iva_llevar_pct;verificado\n{beer["id"]};x;2,50;10;10;si'
        self.manager.call('/api/erp/menu/import', {'csv': text, 'apply': True})        # la gestoría lo cambia y verifica
        self.take(items=[{'name': BEER, 'qty': 1}], minutes=5, name='Otra')
        rows = self.manager.call('/api/erp/tax/summary')['rows']
        by = {(r['rate_bp'], r['tax_verified']): r for r in rows}
        self.assertEqual(set(by), {(2100, False), (1000, True)})                       # lo antiguo conserva 21 % sin verificar
        self.assertEqual(by[(1000, True)]['gross_cents'], 250)
        c = self.db()
        try:
            self.assertEqual([tuple(r) for r in c.execute('SELECT tax_rate_bp,tax_verified FROM erp_charges ORDER BY id')], [(2100, 0), (1000, 1)])
        finally:
            c.close()

    def test_gestoria_listing_is_exportable_and_marks_everything_unverified(self):
        raw = self.manager.opener.open(self.base + '/api/erp/menu/tax-review.csv').read().decode('utf-8-sig')
        rows = list(csv.DictReader(io.StringIO(raw), delimiter=';'))
        self.assertEqual(len(rows), 113)
        self.assertTrue(all(r['estado_iva'].startswith('PROPUESTO') and r['requiere_validacion'] == 'si' and r['estado_precio'].startswith('SIMULADO') for r in rows))
        beer = next(r for r in rows if r['producto'] == BEER)
        self.assertEqual((beer['iva_mesa_pct'], beer['iva_llevar_pct']), ('10.0', '21.0'))
        self.assertAlmostEqual(float(beer['base_llevar_eur']) + float(beer['cuota_llevar_eur']), float(beer['pvp_eur']), places=2)
        self.assertEqual(sum(1 for r in rows if 'DUDA' in r['nota_o_duda']), 10)
        self.w2.call('/api/erp/menu/tax-review.csv', expected=403)
        # el listado no cambia nada
        self.assertEqual(self.manager.call('/api/erp/menu/validation')['taxes_pending'], 113)


class Alerts(ErpCase):
    def alerts(self, client=None):
        return (client or self.cocina).call('/api/state')

    def test_activation_publishes_one_alert_per_station_with_stable_identity(self):
        made = self.take(items=[{'name': KITCHEN, 'qty': 1}, {'name': BEER, 'qty': 1}], minutes=60)
        self.assertEqual(self.alerts()['takeaway'], {})                                   # programado: sin aviso
        self.tick(time.time() + 50 * 60)
        first = self.alerts()['takeaway']
        self.assertEqual(len(first), 1)
        alert = next(iter(first.values()))
        self.assertEqual((alert['id'], alert['acks']), (made['id'], []))
        self.tick(time.time() + 51 * 60)
        self.restart()
        again = self.cocina.call('/api/state')['takeaway']
        self.assertEqual(again, first)                                                    # misma identidad (code + activated_at) tras reiniciar: no hay aviso nuevo

    def test_ack_is_per_station_idempotent_and_role_limited(self):
        made = self.take(items=[{'name': KITCHEN, 'qty': 1}, {'name': BEER, 'qty': 1}], minutes=5)
        body = {'takeaway': made['id'], 'scope': 'cocina'}
        self.cocina.call('/api/takeaway-ack', body)
        self.cocina.call('/api/takeaway-ack', body)                                       # repetir no cambia nada
        self.barra.call('/api/takeaway-ack', {'takeaway': made['id'], 'scope': 'cocina'}, 403)
        self.cocina.call('/api/takeaway-ack', {'takeaway': made['id'], 'scope': 'front'}, 403)
        self.w1.call('/api/takeaway-ack', {'takeaway': made['id'], 'scope': 'front'})
        self.cocina.call('/api/takeaway-ack', {'takeaway': 999, 'scope': 'cocina'}, 404)
        acks = next(iter(self.alerts(self.barra)['takeaway'].values()))['acks']
        self.assertEqual(sorted(acks), ['cocina', 'front'])                               # barra aún no lo ha visto
        self.assertEqual(self.scalar('SELECT COUNT(*) FROM erp_takeaway_acks'), 2)

    def test_sound_settings_are_configurable_and_published(self):
        self.assertEqual(self.alerts()['alerts'], {'sound': True, 'repeat': 3})
        self.admin.call('/api/erp/crm/settings', {'takeaway_alert_sound': '0', 'takeaway_alert_repeat': '1'})
        self.assertEqual(self.alerts()['alerts'], {'sound': False, 'repeat': 1})
        self.admin.call('/api/erp/crm/settings', {'takeaway_alert_repeat': '99'}, 400)
        self.w2.call('/api/erp/crm/settings', {'takeaway_alert_sound': '1'}, 403)

    def test_late_activation_alert_is_flagged_urgent(self):
        self.take(minutes=3)
        self.assertTrue(next(iter(self.alerts()['takeaway'].values()))['late'])


class CustomerRecords(ErpCase):
    def customers(self):
        return self.scalar('SELECT COUNT(*) FROM erp_customers')

    def test_phone_in_an_order_does_not_create_a_permanent_record(self):
        made = self.take(phone='600111222', minutes=60)
        self.assertEqual(self.customers(), 0)
        t = self.get_take(made['id'])
        self.assertEqual((t['phone'], t['customer_id']), ('600111222', None))

    def test_record_is_created_only_on_explicit_request_and_deduplicated(self):
        a = self.take(phone='600111222', save_customer=True, minutes=60, client=self.manager)
        self.assertEqual(self.customers(), 1)
        b = self.take(name='Ana otra vez', phone='+34 600 111 222', save_customer=True, minutes=70, client=self.manager)
        self.assertEqual(self.customers(), 1)
        self.assertEqual(self.get_take(a['id'])['customer_id'], self.get_take(b['id'])['customer_id'])

    def test_explicit_creation_needs_permission_phone_and_valid_flag(self):
        self.take(phone='600111222', save_customer=True, client=self.w2, expected=403)
        self.take(save_customer=True, client=self.manager, expected=400)                  # sin teléfono
        self.take(phone='600111222', save_customer=False, client=self.manager, expected=400)
        self.assertEqual(self.customers(), 0)

    def test_link_to_existing_customer_and_search_stay_protected(self):
        c = self.admin.call('/api/erp/customers', {'name': 'María Gil', 'phone': '622333444'})
        made = self.take(name='María', customer_id=c['id'], minutes=60)
        self.assertEqual(self.get_take(made['id'])['customer_id'], c['id'])
        self.assertTrue(self.w2.call('/api/erp/customers?q=Mar')['customers'][0]['phone'].startswith('•••'))
        self.assertEqual(self.customers(), 1)

    def test_reservation_phone_alone_creates_no_record_but_consent_or_request_does(self):
        date, hhmm = next_weekday(4, '20:30')
        self.admin.call('/api/erp/reservations', {'customer_name': 'Sin ficha', 'phone': '600000001', 'date': date, 'time': hhmm, 'party': 2})
        self.assertEqual(self.customers(), 0)
        self.admin.call('/api/erp/reservations', {'customer_name': 'Con ficha', 'phone': '600000002', 'date': date, 'time': hhmm, 'party': 2, 'save_customer': True})
        self.assertEqual(self.customers(), 1)
        self.admin.call('/api/erp/reservations', {'customer_name': 'Consiente', 'phone': '600000003', 'date': date, 'time': hhmm, 'party': 2, 'consent_messages': True})
        self.assertEqual(self.customers(), 2)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM erp_consents WHERE purpose='reservation_messages' AND granted=1"), 1)

    def test_reminder_is_blocked_without_a_record_and_consent(self):
        date, hhmm = when(30)
        r = self.admin.call('/api/erp/reservations', {'customer_name': 'Sin ficha', 'phone': '600000001', 'date': date, 'time': hhmm, 'party': 2})
        self.tick(time.time() + 8 * 3600)
        m = self.admin.call('/api/erp/crm/outbox')['messages']
        self.assertEqual([(x['reservation_id'], x['status']) for x in m], [(r['id'], 'blocked')])

    def test_personal_data_without_a_record_is_erased_after_the_retention_days(self):
        date, hhmm = when(2)
        res = self.admin.call('/api/erp/reservations', {'customer_name': 'Efímero', 'phone': '600000009', 'date': date, 'time': hhmm, 'party': 2, 'notes': 'alergia'})
        made = self.take(name='Pedro Temporal', phone='600111999', notes='sin sal', minutes=5)
        t = self.pick_all(made['id'])
        self.w1.call(f'/api/erp/takeaways/{made["id"]}/collect', {'version': t['version'], 'method': 'card'})
        kept = self.admin.call('/api/erp/customers', {'name': 'Con ficha', 'phone': '633333333'})
        self.take(name='Con ficha', customer_id=kept['id'], minutes=5)
        self.tick(time.time() + 10 * 86400)
        self.assertEqual(self.get_take(made['id'])['customer_name'], 'Pedro Temporal')    # aún dentro de los 30 días
        self.tick(time.time() + 40 * 86400)
        t = self.get_take(made['id'])
        self.assertEqual((t['customer_name'], t['phone'], t['notes']), ('Cliente (borrado)', None, None))
        self.assertEqual(t['status'], 'delivered')                                       # el pedido y su cobro se conservan
        self.assertEqual(self.scalar('SELECT amount_cents>0 FROM erp_payments'), 1)
        self.assertEqual(self.scalar("SELECT customer_name FROM erp_takeaways WHERE customer_id IS NOT NULL"), 'Con ficha')   # con ficha manda la retención de la agenda
        self.assertEqual(self.scalar('SELECT phone FROM erp_reservations WHERE id=?', res['id']), '+34600000009')           # reserva futura: no se toca


if __name__ == '__main__':
    unittest.main()
