"""Pedidos para llevar: programación, activación a los 15 min, reparto por puestos, cobro solo en la recogida."""
import time
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor

from erp_case import ErpCase, KITCHEN, MONT, BEER, PULPO


class Takeaway(ErpCase):
    def commands(self, tid):
        return self.scalar("SELECT COUNT(*) FROM command_headers WHERE request_id LIKE ?", f'takeaway-{tid}%')

    # ------------------------------------------------------------ programación y activación
    def test_created_scheduled_without_charge_and_activates_15_minutes_before(self):
        made = self.take(minutes=60, phone='600111222', notes='Sin sal')
        self.assertEqual((made['status'], made['code'], made['warning']), ('scheduled', f'LL-{made["id"]:04d}', None))
        t = self.get_take(made['id'])
        self.assertEqual((t['status'], t['customer_name'], t['account']), ('scheduled', 'Ana Prueba', None))
        self.assertEqual(self.scalar('SELECT COUNT(*) FROM erp_payments'), 0)
        self.assertEqual(self.commands(made['id']), 0)                       # nada enviado aún
        self.tick(time.time() + 44 * 60)                                      # faltan 16 min
        self.assertEqual(self.get_take(made['id'])['status'], 'scheduled')
        self.tick(time.time() + 46 * 60)                                      # faltan 14 min
        t = self.get_take(made['id'])
        self.assertEqual(t['status'], 'preparing')
        self.assertEqual(self.commands(made['id']), 1)
        self.assertGreater(t['account']['charged_cents'], 0)

    def test_activation_is_idempotent_with_repeated_and_concurrent_ticks(self):
        made = self.take(minutes=20)
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(lambda _: self.tick(time.time() + 10 * 60), range(8)))
        self.tick(time.time() + 12 * 60)
        self.assertEqual(self.commands(made['id']), 1)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM orders WHERE product=?", KITCHEN), 1)
        self.assertEqual(self.scalar('SELECT COUNT(*) FROM erp_charges'), 1)

    def test_less_than_15_minutes_activates_now_with_warning(self):
        made = self.take(minutes=8)
        self.assertEqual(made['status'], 'preparing')
        self.assertIn('15 minutos', made['warning'])
        t = self.get_take(made['id'])
        self.assertEqual((t['status'], t['activated_late']), ('preparing', 1))
        state = self.admin.call('/api/state')
        self.assertTrue(state['takeaway'][str(t['slot'])]['late'])
        self.assertEqual(state['takeaway'][str(t['slot'])]['code'], made['code'])
        self.assertNotIn(str(t['slot']), state['table_labels'])      # nunca como mesa seleccionable

    def test_server_restart_keeps_schedule_and_does_not_duplicate(self):
        made = self.take(minutes=30)
        self.restart()
        self.assertEqual(self.get_take(made['id'])['status'], 'scheduled')
        self.tick(time.time() + 20 * 60)
        self.restart()                                                        # reinicio justo tras activar
        self.tick(time.time() + 21 * 60)
        self.assertEqual(self.get_take(made['id'])['status'], 'preparing')
        self.assertEqual(self.commands(made['id']), 1)

    def test_server_down_during_activation_window_recovers_with_late_flag(self):
        made = self.take(minutes=30)
        self.restart()
        self.tick(time.time() + 29 * 60)                                       # el servidor "vuelve" 1 min antes de la hora
        t = self.get_take(made['id'])
        self.assertEqual((t['status'], t['activated_late']), ('preparing', 1))

    # ------------------------------------------------------------ puestos
    def test_each_product_goes_to_its_station_and_screens_show_takeaway(self):
        made = self.take(items=[{'name': KITCHEN, 'qty': 1}, {'name': MONT, 'qty': 2, 'note': 'Sin queso'}, {'name': BEER, 'qty': 3}, {'name': PULPO, 'qty': 1}], minutes=5)
        t = self.get_take(made['id'])
        orders = [o for o in self.admin.call('/api/state')['orders'] if o['table_no'] == t['slot']]
        self.assertEqual({o['product']: (o['station'], o['destination']) for o in orders},
                         {KITCHEN: ('cocina', None), MONT: ('montaditos', None), BEER: ('barra', 'bebidas'), PULPO: ('barra', 'tapas')})
        self.assertEqual(next(o for o in orders if o['product'] == MONT)['note'], 'Sin queso')
        state = self.barra.call('/api/state')
        self.assertEqual(state['takeaway'][str(t['slot'])]['name'], 'Ana Prueba')
        self.assertEqual(len(self.w1.call('/api/erp/tables')['tables']), 34)  # no aparece como mesa

    def test_supplements_and_notes_are_kept(self):
        made = self.take(items=[{'name': MONT, 'qty': 1, 'note': 'Bien hecho', 'supplements': ['queso']}], minutes=5)
        t = self.get_take(made['id'])
        order = next(o for o in self.admin.call('/api/state')['orders'] if o['table_no'] == t['slot'])
        self.assertIn('Extra queso', order['note'])
        self.assertIn('Bien hecho', order['note'])
        self.assertEqual(self.scalar('SELECT COUNT(*) FROM erp_charge_supplements'), 1)

    def test_takeaway_modality_and_rate_are_snapshotted_on_the_charge(self):
        self.take(items=[{'name': BEER, 'qty': 1}], minutes=5)
        self.assertEqual(self.scalar("SELECT modality FROM erp_charges"), 'takeaway')
        self.assertEqual(self.scalar("SELECT tax_rate_bp FROM erp_charges"), 2100)

    # ------------------------------------------------------------ cobro solo en la recogida
    def test_no_payment_before_pickup_by_any_route(self):
        made = self.take(minutes=60)
        self.w1.call(f'/api/erp/takeaways/{made["id"]}/collect', {'version': 0, 'method': 'cash'}, 409)   # programado
        self.tick(time.time() + 50 * 60)
        t = self.get_take(made['id'])
        self.assertEqual(t['status'], 'preparing')
        # ruta genérica de cuentas: prohibida para pedidos para llevar
        self.w1.call(f'/api/erp/accounts/{t["account"]["id"]}/payments', {'method': 'cash', 'amount_cents': 100}, 409)
        # cobrar y entregar con el pedido aún en preparación
        self.w1.call(f'/api/erp/takeaways/{made["id"]}/collect', {'version': t['version'], 'method': 'card'}, 409)
        self.assertEqual(self.scalar('SELECT COUNT(*) FROM erp_payments'), 0)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM erp_takeaways WHERE status='delivered'"), 0)

    def test_collect_pays_once_and_delivers(self):
        made = self.take(items=[{'name': KITCHEN, 'qty': 2}, {'name': BEER, 'qty': 1}], minutes=5)
        t = self.pick_all(made['id'])
        self.assertEqual(t['status'], 'ready')
        total = t['account']['balance_cents']
        self.assertGreater(total, 0)
        self.w2.call(f'/api/erp/takeaways/{made["id"]}/collect', {'version': t['version'], 'method': 'cash'}, 403)   # sin permiso de cobro
        rid = uuid.uuid4().hex
        body = {'version': t['version'], 'method': 'cash', 'tendered_cents': total + 500}
        done = self.w1.call(f'/api/erp/takeaways/{made["id"]}/collect', body, request_id=rid)
        self.assertEqual((done['amount_cents'], done['change_cents'], done['method']), (total, 500, 'cash'))
        again = self.w1.call(f'/api/erp/takeaways/{made["id"]}/collect', body, request_id=rid)        # respuesta perdida: mismo resultado
        self.assertEqual(again['payment_id'], done['payment_id'])
        self.assertEqual(self.scalar('SELECT COUNT(*) FROM erp_payments'), 1)
        t = self.get_take(made['id'])
        self.assertEqual((t['status'], t['account']['balance_cents'], t['payment_id']), ('delivered', 0, done['payment_id']))
        db = self.db()
        row = db.execute('SELECT p.method,p.amount_cents,p.created,u.username FROM erp_payments p JOIN users u ON u.id=p.actor_id').fetchone()
        db.close()
        self.assertEqual((row['method'], row['amount_cents'], row['username']), ('cash', total, 'ew1'))
        self.assertGreater(row['created'], 0)
        self.w1.call(f'/api/erp/takeaways/{made["id"]}/collect', {'version': t['version'], 'method': 'card'}, 409)   # ya entregado

    def test_collect_rejects_insufficient_tender_and_stale_version(self):
        made = self.take(minutes=5)
        t = self.pick_all(made['id'])
        self.w1.call(f'/api/erp/takeaways/{made["id"]}/collect', {'version': t['version'], 'method': 'cash', 'tendered_cents': 1}, 409)
        self.w1.call(f'/api/erp/takeaways/{made["id"]}/collect', {'version': t['version'] - 1, 'method': 'card'}, 409)
        self.w1.call(f'/api/erp/takeaways/{made["id"]}/collect', {'version': t['version'], 'method': 'card', 'tendered_cents': 5000}, 409)

    def test_no_show_keeps_debt_without_fake_payment_and_can_still_be_collected(self):
        made = self.take(minutes=5)
        t = self.pick_all(made['id'])
        total = t['account']['balance_cents']
        self.w2.call(f'/api/erp/takeaways/{made["id"]}/no-show', {'version': t['version'], 'reason': 'No vino'}, 403)
        r = self.manager.call(f'/api/erp/takeaways/{made["id"]}/no-show', {'version': t['version'], 'reason': 'No vino'})
        self.assertEqual((r['status'], r['balance_cents']), ('no_show', total))
        self.assertEqual(self.scalar('SELECT COUNT(*) FROM erp_payments'), 0)
        t = self.get_take(made['id'])
        self.assertEqual((t['status'], t['account']['balance_cents'], t['collectable']), ('no_show', total, True))
        self.assertEqual(self.w1.call('/api/erp/live')['debts'], total)
        self.assertEqual(self.w1.call('/api/erp/live')['open_tables'], 0)
        self.w1.call(f'/api/erp/takeaways/{made["id"]}/collect', {'version': t['version'], 'method': 'card'})       # recoge tarde y paga
        self.assertEqual(self.get_take(made['id'])['status'], 'delivered')
        self.assertEqual(self.w1.call('/api/erp/live')['debts'], 0)

    def test_generic_close_and_incident_routes_cannot_touch_takeaway_sessions(self):
        made = self.take(minutes=5)
        t = self.pick_all(made['id'])
        session = self.scalar('SELECT session_id FROM erp_takeaways WHERE id=?', made['id'])
        self.w1.call('/api/close-table', {'table': t['slot'], 'session_id': session}, 409)
        self.manager.call(f'/api/erp/accounts/{t["account"]["id"]}/incident', {'reason': 'x'}, 409)
        self.w1.call('/api/order', {'table': t['slot'], 'session_id': session, 'table_version': 1, 'request_id': uuid.uuid4().hex, 'items': [{'name': KITCHEN, 'qty': 1}]}, 409)

    # ------------------------------------------------------------ modificar y cancelar
    def test_modify_scheduled_then_activate_with_new_content(self):
        made = self.take(minutes=90)
        t = self.get_take(made['id'])
        self.w1.call(f'/api/erp/takeaways/{made["id"]}/modify', {'version': t['version'], 'items': [{'name': BEER, 'qty': 4}], 'customer_name': 'Luis', 'pickup_at': time.time() + 40 * 60})
        t = self.get_take(made['id'])
        self.assertEqual((t['customer_name'], [l['product_name'] for l in t['lines']]), ('Luis', [BEER]))
        self.w1.call(f'/api/erp/takeaways/{made["id"]}/modify', {'version': 0, 'customer_name': 'X'}, 409)          # versión vieja
        self.tick(time.time() + 30 * 60)
        self.assertEqual(self.scalar('SELECT product FROM orders ORDER BY id DESC LIMIT 1'), BEER)
        log = self.w1.call(f'/api/erp/takeaways/{made["id"]}')['takeaway']['log']
        self.assertEqual([e['action'] for e in log][:2], ['created', 'modified'])

    def test_move_pickup_inside_15_minutes_activates_with_warning(self):
        made = self.take(minutes=90)
        t = self.get_take(made['id'])
        r = self.w1.call(f'/api/erp/takeaways/{made["id"]}/modify', {'version': t['version'], 'pickup_at': time.time() + 5 * 60})
        self.assertIn('15 minutos', r['warning'])
        self.assertEqual(self.get_take(made['id'])['status'], 'preparing')

    def test_after_activation_only_additions_and_no_reschedule(self):
        made = self.take(minutes=5)
        t = self.get_take(made['id'])
        self.w1.call(f'/api/erp/takeaways/{made["id"]}/modify', {'version': t['version'], 'pickup_at': time.time() + 3600}, 409)
        self.w1.call(f'/api/erp/takeaways/{made["id"]}/modify', {'version': t['version'], 'items': [{'name': BEER, 'qty': 1}]}, 409)
        self.w1.call(f'/api/erp/takeaways/{made["id"]}/modify', {'version': t['version'], 'add_items': [{'name': BEER, 'qty': 2}]})
        t = self.get_take(made['id'])
        self.assertEqual(self.commands(made['id']), 2)
        self.assertEqual(len(t['lines']), 2)

    def test_cancel_scheduled_is_free_for_any_waiter_and_audited(self):
        made = self.take(minutes=90)
        t = self.get_take(made['id'])
        self.w2.call(f'/api/erp/takeaways/{made["id"]}/cancel', {'version': t['version'], 'reason': 'Cliente llamó'})
        self.assertEqual(self.get_take(made['id'])['status'], 'cancelled')
        self.tick(time.time() + 80 * 60)
        self.assertEqual(self.commands(made['id']), 0)                         # un cancelado no se activa nunca
        self.assertGreater(self.scalar("SELECT COUNT(*) FROM events WHERE kind='takeaway_cancelled'"), 0)

    def test_cancel_after_send_needs_permission_and_manager_if_prepared(self):
        made = self.take(items=[{'name': KITCHEN, 'qty': 1}, {'name': BEER, 'qty': 1}], minutes=5)
        t = self.get_take(made['id'])
        self.w2.call(f'/api/erp/takeaways/{made["id"]}/cancel', {'version': t['version'], 'reason': 'x'}, 403)        # sin permiso de anulación
        order = next(o for o in self.admin.call('/api/state')['orders'] if o['table_no'] == t['slot'] and o['station'] == 'barra')
        self.barra.call('/api/pick', {'id': order['id'], 'version': order['version']})
        t = self.get_take(made['id'])
        self.w1.call(f'/api/erp/takeaways/{made["id"]}/cancel', {'version': t['version'], 'reason': 'Cliente no quiere'}, 403)
        self.manager.call(f'/api/erp/takeaways/{made["id"]}/cancel', {'version': t['version'], 'reason': 'Cliente no quiere'})
        t = self.get_take(made['id'])
        self.assertEqual((t['status'], t['account']['balance_cents']), ('cancelled', 0))
        self.assertEqual(self.scalar('SELECT COUNT(*) FROM orders WHERE cancelled IS NULL AND picked IS NULL AND table_no=?', t['slot']), 0)
        self.assertEqual(self.scalar('SELECT COUNT(*) FROM table_sessions WHERE closed IS NULL AND table_no>=9000'), 0)
        self.assertEqual(self.scalar('SELECT COUNT(*) FROM erp_payments'), 0)

    def test_cancelling_every_line_from_the_pda_cancels_the_order(self):
        made = self.take(minutes=5)
        t = self.get_take(made['id'])
        order = next(o for o in self.admin.call('/api/state')['orders'] if o['table_no'] == t['slot'])
        self.w1.call('/api/cancel', {'id': order['id'], 'version': order['version'], 'reason': 'order_error'})
        self.tick()
        self.assertEqual(self.get_take(made['id'])['status'], 'cancelled')

    # ------------------------------------------------------------ validación y concurrencia
    def test_validation(self):
        self.take(name='', expected=400)
        self.take(items=[{'name': 'Plato inventado', 'qty': 1}], expected=400)
        self.take(items=[{'name': KITCHEN, 'qty': 0}], expected=400)
        self.take(minutes=-600, expected=400)
        self.take(minutes=60 * 24 * 40, expected=400)
        self.take(phone='abc', expected=400)
        self.w1.call('/api/erp/takeaways', {'customer_name': 'A', 'items': [{'name': KITCHEN, 'qty': 1}]}, 400)   # sin hora de recogida
        self.cocina.call('/api/erp/takeaways', {'customer_name': 'A', 'pickup_at': time.time() + 3600, 'items': [{'name': KITCHEN, 'qty': 1}]}, 403)

    def test_create_is_idempotent_and_concurrent_creations_get_unique_codes(self):
        rid = uuid.uuid4().hex
        body = {'customer_name': 'Ana', 'pickup_at': time.time() + 3600, 'items': [{'name': KITCHEN, 'qty': 1}]}
        a = self.w1.call('/api/erp/takeaways', body, request_id=rid)
        b = self.w1.call('/api/erp/takeaways', body, request_id=rid)
        self.assertEqual(a['id'], b['id'])
        with ThreadPoolExecutor(6) as pool:
            codes = list(pool.map(lambda i: self.take(name=f'Cliente {i}')['code'], range(12)))
        self.assertEqual(len(set(codes)), 12)

    def test_many_activations_use_distinct_internal_slots(self):
        ids = [self.take(name=f'C{i}', minutes=10)['id'] for i in range(10)]
        slots = {self.get_take(i)['slot'] for i in ids}
        self.assertEqual(len(slots), 10)
        self.assertTrue(all(9000 <= s <= 9999 for s in slots))

    def test_two_devices_collecting_at_once_produce_one_payment(self):
        made = self.take(minutes=5)
        t = self.pick_all(made['id'])
        import urllib.error
        from test_tpv_integration import Client
        clients = [Client(self, 'ew1', tpv=True), Client(self, 'ew1'), Client(self, 'emanager'), Client(self, 'eadmin')]

        def collect(client):
            try:
                client.call(f'/api/erp/takeaways/{made["id"]}/collect', {'version': t['version'], 'method': 'card'}, expected=200)
                return 200
            except AssertionError:
                return 409
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(collect, clients))
        self.assertEqual(results.count(200), 1)
        self.assertEqual(self.scalar('SELECT COUNT(*) FROM erp_payments'), 1)
        self.assertEqual(self.get_take(made['id'])['status'], 'delivered')

    def test_dynamic_tables_pick_available_number(self):
        free = self.w1.call('/api/erp/tables/available')['available']
        self.assertGreater(len(free), 10)
        wanted = free[5]
        r = self.w1.call('/api/erp/tables', {'zone': 'Terraza', 'table': wanted})
        self.assertEqual(r['table'], wanted)
        self.w1.call('/api/erp/tables', {'zone': 'Terraza', 'table': wanted}, 409)              # ya en uso
        self.w1.call('/api/erp/tables', {'zone': 'Terraza', 'table': 9001}, 400)                # reservado a pedidos para llevar
        self.assertEqual(len(self.w1.call('/api/erp/tables')['tables']), 35)


if __name__ == '__main__':
    unittest.main()
