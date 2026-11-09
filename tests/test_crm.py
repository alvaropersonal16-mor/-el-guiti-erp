"""Reservas internas, agenda de clientes y recordatorios (siempre con el proveedor simulado)."""
import datetime
import time
import unittest

from erp_case import ErpCase, KITCHEN


def when(hours_ahead):
    t = datetime.datetime.fromtimestamp(time.time() + hours_ahead * 3600)
    return t.strftime('%Y-%m-%d'), t.strftime('%H:%M')


def next_weekday(weekday, hhmm):
    day = datetime.date.today() + datetime.timedelta(days=7)
    while day.weekday() != weekday:
        day += datetime.timedelta(days=1)
    return day.isoformat(), hhmm


class Reservations(ErpCase):
    def reserve(self, date, hhmm, party=4, name='Familia Prueba', phone='600000001', client=None, expected=200, **extra):
        return (client or self.admin).call('/api/erp/reservations', {'customer_name': name, 'phone': phone, 'date': date, 'time': hhmm, 'party': party, **extra}, expected)

    def get(self, rid, client=None):
        return (client or self.admin).call(f'/api/erp/reservations/{rid}')

    # ------------------------------------------------------------ franjas y capacidad
    def test_initial_slots_friday_and_saturday_with_capacity_10(self):
        slots = {(s['weekday'], s['time']): s['capacity'] for s in self.admin.call('/api/erp/reservations/slots')['slots']}
        self.assertEqual(slots, {(4, '20:30'): 10, (5, '13:00'): 10, (5, '20:30'): 10})

    def test_capacity_counts_reservations_not_physical_tables(self):
        date, hhmm = next_weekday(4, '20:30')
        for i in range(10):
            self.reserve(date, hhmm, name=f'Cliente {i}', phone=f'6000000{i:02d}')
        full = self.reserve(date, hhmm, name='Cliente 11', phone='600000099', expected=409)
        self.assertEqual(full['code'], 'slot_full')
        self.reserve(date, hhmm, name='Cliente 11', phone='600000099', override=True, client=self.w1, expected=403)       # sin permiso
        self.reserve(date, hhmm, name='Cliente 11', phone='600000099', override=True, client=self.admin)                   # encargado/admin sí
        self.assertEqual(len(self.w1.call('/api/erp/tables')['tables']), 34)                                              # las mesas no cambian
        listing = self.admin.call(f'/api/erp/reservations?from={date}&to={date}')
        self.assertEqual(listing['slots'][0]['used'], 11)

    def test_concurrent_reservations_never_exceed_capacity(self):
        from concurrent.futures import ThreadPoolExecutor
        from test_tpv_integration import Client
        date, hhmm = next_weekday(4, '20:30')
        clients = [Client(self, 'eadmin') for _ in range(5)]

        def attempt(i):
            try:
                clients[i % 5].call('/api/erp/reservations', {'customer_name': f'C{i}', 'phone': f'6100000{i:02d}', 'date': date, 'time': hhmm, 'party': 2}, expected=200)
                return 200
            except AssertionError:
                return 409
        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(attempt, range(16)))
        self.assertEqual(results.count(200), 10)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM erp_reservations WHERE date=? AND time=?", date, hhmm), 10)

    def test_cancelling_frees_capacity_and_configurable_capacity(self):
        date, hhmm = next_weekday(5, '13:00')
        slot = next(s for s in self.admin.call('/api/erp/reservations/slots')['slots'] if s['weekday'] == 5 and s['time'] == '13:00')
        self.admin.call(f'/api/erp/reservations/slots/{slot["id"]}', {'capacity': 2})
        a = self.reserve(date, hhmm, name='A', phone='600000001')
        self.reserve(date, hhmm, name='B', phone='600000002')
        self.reserve(date, hhmm, name='C', phone='600000003', expected=409)
        v = self.get(a['id'])['reservation']['version']
        self.admin.call(f'/api/erp/reservations/{a["id"]}/status', {'version': v, 'status': 'cancelled', 'reason': 'Cambio de planes'})
        self.reserve(date, hhmm, name='C', phone='600000003')

    def test_other_dates_and_times_allowed_with_notice_and_extra_slots(self):
        date, _ = next_weekday(2, '21:00')
        r = self.reserve(date, '21:15')
        self.assertIn('fuera de las franjas', r['warning'])
        self.admin.call('/api/erp/reservations/slots', {'date': date, 'time': '21:15', 'capacity': 1})
        self.reserve(date, '21:15', name='Otro', phone='600000008', expected=409)

    # ------------------------------------------------------------ permisos y datos
    def test_only_authorised_staff_create_modify_cancel_and_phone_is_masked(self):
        date, hhmm = next_weekday(4, '20:30')
        self.reserve(date, hhmm, client=self.w2, expected=403)
        made = self.reserve(date, hhmm)
        listing = self.w2.call(f'/api/erp/reservations?from={date}&to={date}')
        self.assertFalse(listing['can_edit'])
        self.assertTrue(listing['reservations'][0]['phone'].startswith('•••'))
        self.assertNotIn('600000001', str(listing))
        self.w2.call(f'/api/erp/reservations/{made["id"]}', {'version': 0, 'party': 6}, 403)
        self.w2.call(f'/api/erp/reservations/{made["id"]}/status', {'version': 0, 'status': 'cancelled', 'reason': 'x'}, 403)
        self.admin.call('/api/erp/permissions/reservations', {'user_id': self.user_ids['ew2'], 'enabled': True})
        ok = self.w2.call(f'/api/erp/reservations?from={date}&to={date}')
        self.assertEqual(ok['reservations'][0]['phone'], '+34600000001')
        self.admin.call('/api/erp/permissions/reservations', {'user_id': self.user_ids['ew2'], 'enabled': False})
        self.w2.call(f'/api/erp/reservations/{made["id"]}', {'version': 0, 'party': 6}, 403)
        self.cocina.call('/api/erp/reservations', expected=403)

    def test_history_versioning_and_status_rules(self):
        date, hhmm = next_weekday(4, '20:30')
        made = self.reserve(date, hhmm, party=2)
        v = self.get(made['id'])['reservation']['version']
        self.admin.call(f'/api/erp/reservations/{made["id"]}', {'version': v, 'party': 5, 'notes': 'Trona'})
        self.admin.call(f'/api/erp/reservations/{made["id"]}', {'version': v, 'party': 6}, 409)                          # versión vieja
        self.admin.call(f'/api/erp/reservations/{made["id"]}', {'version': v + 1}, 400)                                  # nada que modificar
        v += 1
        self.admin.call(f'/api/erp/reservations/{made["id"]}/status', {'version': v, 'status': 'cancelled'}, 400)        # exige motivo
        self.admin.call(f'/api/erp/reservations/{made["id"]}/status', {'version': v, 'status': 'confirmed'})
        self.admin.call(f'/api/erp/reservations/{made["id"]}/status', {'version': v + 1, 'status': 'arrived'})
        self.admin.call(f'/api/erp/reservations/{made["id"]}/status', {'version': v + 2, 'status': 'cancelled', 'reason': 'x'}, 409)   # presentada no se cancela
        trail = self.get(made['id'])
        self.assertEqual([h['action'] for h in trail['history']], ['created', 'modified', 'status', 'status'])
        self.assertEqual(trail['history'][1]['actor'], 'eadmin')
        self.assertEqual(trail['reservation']['status'], 'arrived')

    def test_calendar_week_and_upcoming(self):
        date, hhmm = next_weekday(5, '20:30')
        self.reserve(date, hhmm)
        self.reserve(date, '13:00', name='Mediodía', phone='600000005')
        end = (datetime.date.fromisoformat(date) + datetime.timedelta(days=6)).isoformat()
        week = self.w2.call(f'/api/erp/reservations?from={date}&to={end}')
        self.assertEqual([r['time'] for r in week['reservations']], ['13:00', '20:30'])
        self.assertEqual(len(self.w2.call('/api/erp/reservations/upcoming')['reservations']), 2)

    # ------------------------------------------------------------ recordatorios
    def future(self, hours=30, **extra):
        date, hhmm = when(hours)
        return self.reserve(date, hhmm, **extra), date, hhmm

    def consent(self, reservation_id):
        customer = self.scalar('SELECT customer_id FROM erp_reservations WHERE id=?', reservation_id)
        self.admin.call(f'/api/erp/customers/{customer}/consent', {'purpose': 'reservation_messages', 'granted': True, 'source': 'phone'})

    def outbox(self):
        return self.admin.call('/api/erp/crm/outbox')

    def test_reminder_one_day_before_is_sent_once_with_required_content(self):
        made, date, hhmm = self.future(30, consent_messages=True)
        self.assertEqual(self.outbox()['messages'][0]['status'], 'pending')
        self.tick(time.time() + 3 * 3600)                                      # aún falta más de un día
        self.assertEqual(self.outbox()['messages'][0]['status'], 'pending')
        for step in range(5):                                                  # ciclos repetidos: un único envío
            self.tick(time.time() + (7 + step) * 3600)
        msgs = self.outbox()
        self.assertEqual(len(msgs['messages']), 1)
        m = msgs['messages'][0]
        self.assertEqual((m['status'], m['attempts']), ('sent', 1))
        for piece in ('El Guiti', hhmm, '4 personas', 'CONFIRMAR', 'CANCELAR', date[8:10] + '/' + date[5:7]):
            self.assertIn(piece, m['body'])
        self.assertFalse(msgs['real_messages'])

    def test_no_consent_blocks_message_and_flags_manual_confirmation(self):
        made, _, _ = self.future(30)
        self.tick(time.time() + 8 * 3600)
        m = self.outbox()['messages'][0]
        self.assertEqual(m['status'], 'blocked')
        self.assertIn('consentimiento', m['error'])
        pending = self.admin.call('/api/erp/crm/pending-confirmations')['reservations']
        self.assertEqual([r['id'] for r in pending], [made['id']])

    def test_customer_replies_confirm_or_cancel(self):
        a, *_ = self.future(30, consent_messages=True, name='A', phone='600000011')
        b, *_ = self.future(31, consent_messages=True, name='B', phone='600000012')
        self.tick(time.time() + 8 * 3600)
        self.admin.call('/api/erp/messaging/simulate-reply', {'reservation_id': a['id'], 'text': '1'})
        self.admin.call('/api/erp/messaging/simulate-reply', {'reservation_id': b['id'], 'text': '2'})
        self.assertEqual(self.get(a['id'])['reservation']['status'], 'confirmed')
        self.assertEqual(self.get(b['id'])['reservation']['status'], 'cancelled')
        by = {m['reservation_id']: m['status'] for m in self.outbox()['messages']}
        self.assertEqual(by, {a['id']: 'confirmed', b['id']: 'cancelled'})
        self.admin.call('/api/erp/messaging/simulate-reply', {'reservation_id': b['id'], 'text': '1'}, 409)      # ya cerrada

    def test_no_reply_marks_reservation_without_response(self):
        made, *_ = self.future(30, consent_messages=True)
        self.tick(time.time() + 8 * 3600)
        self.tick(time.time() + 28 * 3600)                                     # quedan ~2 h, sin respuesta
        self.assertEqual(self.get(made['id'])['reservation']['status'], 'no_response')
        self.assertEqual(self.outbox()['messages'][0]['status'], 'no_response')

    def test_provider_failure_is_retried_then_reported_failed_without_duplicates(self):
        made, *_ = self.future(30, consent_messages=True)
        self.admin.call('/api/erp/crm/settings', {'simulator_mode': 'fail'})
        for step in range(1, 8):
            self.tick(time.time() + (6 + step) * 3600)
        m = self.outbox()['messages'][0]
        self.assertEqual((m['status'], m['attempts']), ('failed', 3))
        self.assertEqual(len(self.outbox()['messages']), 1)

    def test_pending_reminder_survives_restart_and_is_sent_once(self):
        made, *_ = self.future(30, consent_messages=True)
        self.restart()
        self.assertEqual(self.outbox()['messages'][0]['status'], 'pending')
        self.tick(time.time() + 8 * 3600)
        self.restart()
        self.tick(time.time() + 9 * 3600)
        self.assertEqual([m['status'] for m in self.outbox()['messages']], ['sent'])

    def test_interrupted_send_is_not_resent_blindly(self):
        made, *_ = self.future(30, consent_messages=True)
        c = self.db()
        c.execute("UPDATE erp_message_outbox SET status='sending',sending_since=?", (time.time() - 900,))
        c.commit(); c.close()
        self.tick(time.time() + 8 * 3600)
        m = self.outbox()['messages'][0]
        self.assertEqual((m['status'], m['attempts']), ('failed', 0))

    def test_cancel_and_move_reservation_adjust_reminders(self):
        made, date, hhmm = self.future(30, consent_messages=True)
        v = self.get(made['id'])['reservation']['version']
        self.admin.call(f'/api/erp/reservations/{made["id"]}/status', {'version': v, 'status': 'cancelled', 'reason': 'x'})
        self.tick(time.time() + 8 * 3600)
        self.assertEqual(self.outbox()['messages'][0]['status'], 'cancelled')
        other, *_ = self.future(50, consent_messages=True, name='Otro', phone='600000021')
        d2, h2 = when(60)
        v = self.get(other['id'])['reservation']['version']
        self.admin.call(f'/api/erp/reservations/{other["id"]}', {'version': v, 'date': d2, 'time': h2})
        statuses = [m['status'] for m in self.outbox()['messages'] if m['reservation_id'] == other['id']]
        self.assertEqual(sorted(statuses), ['cancelled', 'pending'])

    def test_withdrawing_consent_cancels_pending_reminders(self):
        made, *_ = self.future(30, consent_messages=True)
        customer = self.scalar('SELECT customer_id FROM erp_reservations')
        self.admin.call(f'/api/erp/customers/{customer}/consent', {'purpose': 'reservation_messages', 'granted': False, 'source': 'phone'})
        self.assertEqual(self.outbox()['messages'][0]['status'], 'cancelled')

    def test_real_provider_is_not_available(self):
        self.admin.call('/api/erp/crm/settings', {'provider': 'whatsapp'}, 400)
        self.w2.call('/api/erp/crm/settings', expected=403)
        self.assertEqual(self.admin.call('/api/erp/crm/settings')['real_messages'], False)


class CustomerAgenda(ErpCase):
    def test_dedupe_search_edit_and_link_to_reservation_and_takeaway(self):
        a = self.admin.call('/api/erp/customers', {'name': 'María Gil', 'phone': '600 123 456', 'preferences': 'Mesa tranquila'})
        dup = self.admin.call('/api/erp/customers', {'name': 'Otra María', 'phone': '+34600123456'}, 409)
        self.assertEqual(dup['code'], 'duplicate')
        self.assertEqual([c['name'] for c in self.admin.call('/api/erp/customers?q=mar')['customers']], ['María Gil'])
        self.assertEqual(len(self.admin.call('/api/erp/customers?q=123456')['customers']), 1)
        date, hhmm = when(100)
        self.admin.call('/api/erp/reservations', {'customer_id': a['id'], 'date': date, 'time': hhmm, 'party': 3})
        t = self.take(customer_id=a['id'], name='María Gil', minutes=5)
        self.assertEqual(self.scalar('SELECT customer_id FROM erp_takeaways WHERE id=?', t['id']), a['id'])
        # un teléfono suelto en un pedido NO crea ficha; con petición expresa reutiliza la existente (sin duplicar)
        self.take(name='María G.', phone='600123456', minutes=90)
        self.assertEqual(self.scalar('SELECT COUNT(*) FROM erp_customers'), 1)
        self.take(name='María G.', phone='600123456', minutes=95, save_customer=True, client=self.admin)
        self.assertEqual(self.scalar('SELECT COUNT(*) FROM erp_customers'), 1)
        self.admin.call(f'/api/erp/customers/{a["id"]}', {'notes': 'Alérgica a frutos secos'})
        detail = self.admin.call(f'/api/erp/customers/{a["id"]}')['customer']
        self.assertEqual((detail['notes'], len(detail['reservations']), len(detail['takeaways'])), ('Alérgica a frutos secos', 1, 2))
        self.admin.call(f'/api/erp/customers/{a["id"]}', {'phone': '600000000'})
        self.admin.call('/api/erp/customers', {'name': 'X', 'phone': '600000000'}, 409)

    def test_visits_and_absences_are_derived_from_reservations_and_orders(self):
        c = self.admin.call('/api/erp/customers', {'name': 'Carlos', 'phone': '611111111'})
        date, hhmm = when(100)
        ids = [self.admin.call('/api/erp/reservations', {'customer_id': c['id'], 'date': date, 'time': f'1{i}:00', 'party': 2}) for i in range(2)]
        self.admin.call(f'/api/erp/reservations/{ids[0]["id"]}/status', {'version': 0, 'status': 'arrived'})
        self.admin.call(f'/api/erp/reservations/{ids[1]["id"]}/status', {'version': 0, 'status': 'no_show'})
        made = self.take(customer_id=c['id'], name='Carlos', minutes=5)
        t = self.pick_all(made['id'])
        self.w1.call(f'/api/erp/takeaways/{made["id"]}/collect', {'version': t['version'], 'method': 'card'})
        d = self.admin.call(f'/api/erp/customers/{c["id"]}')['customer']
        self.assertEqual((d['visits'], d['absences'], d['takeaway_orders']), (1, 1, 1))
        self.assertIsNotNone(d['last_visit'])

    def test_privacy_phone_masked_without_permission_and_staff_cannot_browse_agenda(self):
        self.admin.call('/api/erp/customers', {'name': 'Laura', 'phone': '622222222', 'notes': 'privado'})
        self.assertEqual(self.w2.call('/api/erp/customers?q=a')['customers'], [])                          # sin permiso, no se navega
        found = self.w2.call('/api/erp/customers?q=Laura')['customers'][0]
        self.assertTrue(found['phone'].startswith('•••'))
        self.assertIsNone(found['notes'])
        self.w2.call(f'/api/erp/customers/{found["id"]}', expected=403)
        self.w2.call('/api/erp/customers', {'name': 'Z', 'phone': '633333333'}, 403)
        self.cocina.call('/api/erp/customers?q=Laura', expected=403)

    def test_consent_log_and_phone_required(self):
        c = self.admin.call('/api/erp/customers', {'name': 'Sin tel'})
        self.admin.call(f'/api/erp/customers/{c["id"]}/consent', {'purpose': 'reservation_messages', 'granted': True, 'source': 'phone'}, 400)
        d = self.admin.call('/api/erp/customers', {'name': 'Con tel', 'phone': '644444444'})
        self.admin.call(f'/api/erp/customers/{d["id"]}/consent', {'purpose': 'reservation_messages', 'granted': True, 'source': 'verbal', 'note': 'Lo pidió en barra'})
        self.admin.call(f'/api/erp/customers/{d["id"]}/consent', {'purpose': 'reservation_messages', 'granted': True, 'source': 'robot'}, 400)
        consents = self.admin.call(f'/api/erp/customers/{d["id"]}')['customer']['consents']
        self.assertEqual((consents[0]['purpose'], consents[0]['granted'], consents[0]['actor']), ('reservation_messages', 1, 'eadmin'))

    def test_anonymize_removes_personal_data_everywhere_but_keeps_statistics(self):
        c = self.admin.call('/api/erp/customers', {'name': 'Borrar Yo', 'phone': '655555555', 'notes': 'x'})
        date, hhmm = when(100)
        r = self.admin.call('/api/erp/reservations', {'customer_id': c['id'], 'date': date, 'time': hhmm, 'party': 2, 'notes': 'secreto'})
        self.admin.call(f'/api/erp/customers/{c["id"]}/anonymize', {'reason': 'Solicitud del cliente'}, 409)    # reserva futura
        self.admin.call(f'/api/erp/reservations/{r["id"]}/status', {'version': 0, 'status': 'cancelled', 'reason': 'Se da de baja'})
        self.w1.call(f'/api/erp/customers/{c["id"]}/anonymize', {'reason': 'x'}, 403)
        self.manager.call(f'/api/erp/customers/{c["id"]}/anonymize', {'reason': 'Solicitud del cliente'})
        row = self.db()
        try:
            self.assertEqual(tuple(row.execute('SELECT name,phone,phone_norm,notes,anonymized FROM erp_customers').fetchone()), ('Cliente anonimizado', None, None, None, 1))
            self.assertEqual(tuple(row.execute('SELECT customer_name,phone,notes,status,party FROM erp_reservations').fetchone()), ('Cliente anonimizado', None, None, 'cancelled', 2))
        finally:
            row.close()
        self.assertEqual(self.admin.call('/api/erp/customers?q=Borrar')['customers'], [])
        self.admin.call(f'/api/erp/customers/{c["id"]}', expected=404)

    def test_retention_lists_old_customers_but_never_deletes_by_itself(self):
        c = self.admin.call('/api/erp/customers', {'name': 'Antiguo', 'phone': '666666666'})
        db = self.db()
        db.execute('UPDATE erp_customers SET created=?', (time.time() - 3 * 365 * 86400,))
        db.commit(); db.close()
        out = self.manager.call('/api/erp/customers/retention')
        self.assertEqual([x['name'] for x in out['candidates']], ['Antiguo'])
        self.tick()
        self.assertEqual(self.scalar('SELECT anonymized FROM erp_customers'), 0)
        self.w1.call('/api/erp/customers/retention', expected=403)


if __name__ == '__main__':
    unittest.main()
