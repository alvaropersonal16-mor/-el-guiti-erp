"""Cola de impresión: dos impresoras de barra, duplicados, reintentos seguros y estado incierto."""
import time
import unittest
import uuid

from erp_case import ErpCase, BEER, PULPO, KITCHEN, MONT


class PrintQueue(ErpCase):
    def setUp(self):
        super().setUp()
        printers = {p['name']: p for p in self.admin.call('/api/erp/printers')['printers']}
        self.bebidas, self.tapas = printers['Barra 1 · Bebidas (virtual)'], printers['Barra 2 · Tapas (virtual)']
        self.assertEqual((self.bebidas['active'], self.tapas['active']), (0, 0))      # preparadas pero apagadas
        for p in (self.bebidas, self.tapas):
            self.save(p, active=True)

    def save(self, printer, **changes):
        body = {'name': printer['name'], 'kind': 'virtual', 'width': printer['width'], 'bills': bool(printer['bills']), 'active': bool(printer['active']),
                'stations': printer['stations'], 'destinations': printer['destinations'], 'simulate': printer.get('simulate', 'ok'), **changes}
        self.admin.call(f'/api/erp/printers/{printer["id"]}', body)
        printer.update({k: (int(v) if isinstance(v, bool) else v) for k, v in changes.items()})

    @staticmethod
    def flat(text):
        return ' '.join(text.replace('@', '').split())

    def jobs(self, **where):
        c = self.db()
        try:
            rows = [dict(r) for r in c.execute('SELECT j.*,p.name pname FROM erp_print_jobs j JOIN erp_printers p ON p.id=j.printer_id ORDER BY j.id')]
        finally:
            c.close()
        return [j for j in rows if all(j[k] == v for k, v in where.items())]

    def order_table(self, items, label='G7'):
        t = next(x for x in self.w1.call('/api/erp/tables')['tables'] if x['label'] == label)
        rid = uuid.uuid4().hex
        body = {'table': t['table'], 'session_id': None, 'table_version': t['table_version'], 'request_id': rid, 'pause': False, 'items': items}
        return self.w1.call('/api/order', body, request_id=rid), body

    def test_each_bar_printer_gets_only_its_lines_with_big_table_number(self):
        self.order_table([{'name': BEER, 'qty': 2}, {'name': PULPO, 'qty': 1}, {'name': KITCHEN, 'qty': 1}])
        jobs = self.jobs(kind='chit')
        self.assertEqual(sorted(j['pname'] for j in jobs), ['Barra 1 · Bebidas (virtual)', 'Barra 2 · Tapas (virtual)'])
        by = {j['pname']: j for j in jobs}
        self.assertIn(BEER, self.flat(by['Barra 1 · Bebidas (virtual)']['content']))
        self.assertNotIn(PULPO, self.flat(by['Barra 1 · Bebidas (virtual)']['content']))
        self.assertIn(PULPO, self.flat(by['Barra 2 · Tapas (virtual)']['content']))
        self.assertNotIn(KITCHEN, self.flat(by['Barra 2 · Tapas (virtual)']['content']))
        for j in jobs:
            self.assertIn('@@@MESA G7', j['content'])
            self.assertIn('Salón grande', j['content'])
            self.assertIn('Comanda #', j['content'])
            self.assertIn('Enviada', j['content'])
            self.assertEqual(j['status'], 'printed')

    def test_takeaway_ticket_shows_name_pickup_number(self):
        made = self.take(items=[{'name': BEER, 'qty': 1}, {'name': PULPO, 'qty': 2, 'note': 'Sin sal'}], name='Marta López', minutes=5)
        for j in self.jobs(kind='chit'):
            self.assertIn('PEDIDO PARA LLEVAR', self.flat(j['content']))
            self.assertIn('Marta López', j['content'])
            self.assertIn('RECOGIDA', j['content'])
            self.assertIn(made['code'], j['content'])
            self.assertIn('URGENTE', j['content'])            # faltaban menos de 15 minutos
        self.assertIn('>> Sin sal', next(j for j in self.jobs(kind='chit') if 'Tapas' in j['pname'])['content'])

    def test_scheduled_takeaway_prints_only_when_activated(self):
        made = self.take(items=[{'name': BEER, 'qty': 1}], minutes=60)
        self.assertEqual(self.jobs(), [])
        self.tick(time.time() + 46 * 60)
        self.assertEqual(len(self.jobs(kind='chit')), 1)
        self.assertNotIn('URGENTE', self.jobs()[0]['content'])
        self.tick(time.time() + 51 * 60)
        self.assertEqual(len(self.jobs(kind='chit')), 1)

    def test_retried_command_does_not_print_twice(self):
        result, body = self.order_table([{'name': BEER, 'qty': 1}])
        for _ in range(3):
            self.w1.call('/api/order', body, request_id=body['request_id'])
        self.assertEqual(len(self.jobs(kind='chit')), 1)

    def test_ticket_file_is_written_by_virtual_printer(self):
        import erp_menu
        self.order_table([{'name': BEER, 'qty': 1}])
        from pathlib import Path
        files = list((Path(self.simulation.path).parent / 'impresiones').glob('ticket-*.txt'))
        self.assertEqual(len(files), 1)
        self.assertIn('MESA G7', files[0].read_text(encoding='utf-8'))

    def test_unreachable_printer_is_retried_safely_then_prints(self):
        self.save(self.bebidas, simulate='refuse')
        self.order_table([{'name': BEER, 'qty': 1}])
        job = self.jobs(kind='chit')[0]
        self.assertEqual((job['status'], job['attempts']), ('error', 1))
        self.assertGreater(job['next_attempt'], time.time())
        self.tick(time.time() + 1)                                           # aún no toca reintentar
        self.assertEqual(self.jobs()[0]['attempts'], 1)
        self.tick(time.time() + 10)
        self.assertEqual(self.jobs()[0]['attempts'], 2)
        self.save(self.bebidas, simulate='ok')
        self.tick(time.time() + 100)
        job = self.jobs()[0]
        self.assertEqual(job['status'], 'printed')
        self.assertEqual(len(self.jobs(kind='chit')), 1)                     # un único ticket

    def test_retries_give_up_after_limit_and_need_a_person(self):
        self.save(self.bebidas, simulate='refuse')
        self.order_table([{'name': BEER, 'qty': 1}])
        for step in range(1, 12):
            self.tick(time.time() + step * 1000)
        job = self.jobs()[0]
        self.assertEqual((job['status'], job['attempts']), ('failed', 5))

    def test_uncertain_delivery_is_never_resent_automatically(self):
        self.save(self.bebidas, simulate='drop_after_send')
        self.order_table([{'name': BEER, 'qty': 1}])
        job = self.jobs()[0]
        self.assertEqual((job['status'], job['attempts']), ('uncertain', 1))
        for step in range(1, 6):
            self.tick(time.time() + step * 1000)
        job = self.jobs()[0]
        self.assertEqual((job['status'], job['attempts']), ('uncertain', 1))
        queue = self.w1.call('/api/erp/print/queue')
        self.assertEqual((queue['counts'].get('uncertain'), queue['attention']), (1, 1))
        # reimprimir exige confirmar el posible duplicado y un motivo
        self.w1.call(f'/api/erp/print/jobs/{job["id"]}/reprint', {'reason': 'Salió en blanco'}, 409)
        self.save(self.bebidas, simulate='ok')
        new = self.w1.call(f'/api/erp/print/jobs/{job["id"]}/reprint', {'reason': 'Salió en blanco', 'confirm_duplicate': True})
        self.assertEqual(new['status'], 'printed')
        old = next(j for j in self.jobs() if j['id'] == job['id'])
        self.assertEqual((old['status'], old['reprint_of']), ('cancelled', None))
        self.assertEqual(self.jobs()[-1]['reprint_of'], job['id'])
        self.assertGreater(self.scalar("SELECT COUNT(*) FROM events WHERE kind='print_reprint'"), 0)

    def test_resolve_uncertain_by_looking_at_the_paper_without_printing(self):
        self.save(self.bebidas, simulate='drop_after_send')
        self.order_table([{'name': BEER, 'qty': 1}])
        job = self.jobs()[0]
        self.w1.call(f'/api/erp/print/jobs/{job["id"]}/resolve', {'outcome': 'printed', 'reason': 'El ticket está en barra'})
        self.assertEqual(self.jobs()[0]['status'], 'printed')
        self.assertEqual(len(self.jobs()), 1)
        self.w1.call(f'/api/erp/print/jobs/{job["id"]}/resolve', {'outcome': 'printed', 'reason': 'otra vez'}, 409)

    def test_server_crash_while_sending_becomes_uncertain_not_resent(self):
        self.order_table([{'name': BEER, 'qty': 1}])
        c = self.db()
        c.execute("UPDATE erp_print_jobs SET status='sending',sending_since=? WHERE id=(SELECT MAX(id) FROM erp_print_jobs)", (time.time() - 120,))
        c.commit(); c.close()
        self.restart()
        self.tick()
        job = self.jobs()[0]
        self.assertEqual((job['status'], job['attempts']), ('uncertain', 1))

    def test_reprint_of_printed_ticket_needs_manager_and_confirmation(self):
        self.order_table([{'name': BEER, 'qty': 1}])
        job = self.jobs()[0]
        self.w1.call(f'/api/erp/print/jobs/{job["id"]}/reprint', {'reason': 'copia', 'confirm_duplicate': True}, 403)
        ok = self.manager.call(f'/api/erp/print/jobs/{job["id"]}/reprint', {'reason': 'copia', 'confirm_duplicate': True})
        self.assertEqual(ok['status'], 'printed')
        self.assertEqual(next(j for j in self.jobs() if j['id'] == job['id'])['status'], 'printed')   # el original se conserva
        self.w2.call(f'/api/erp/print/jobs/{job["id"]}/reprint', {'reason': ''}, 400)

    def test_kds_bar_screens_still_work_as_fallback(self):
        self.order_table([{'name': BEER, 'qty': 1}])
        orders = [o for o in self.barra.call('/api/state')['orders'] if o['station'] == 'barra']
        self.assertEqual(len(orders), 1)
        self.barra.call('/api/pick-ticket', {'command_id': orders[0]['command_id'], 'destination': 'bebidas', 'lines': [{'id': orders[0]['id'], 'version': orders[0]['version']}]})

    def test_only_admin_configures_printers_and_destinations_validated(self):
        self.w1.call(f'/api/erp/printers/{self.tapas["id"]}', {'name': 'x', 'kind': 'virtual'}, 403)
        self.admin.call(f'/api/erp/printers/{self.tapas["id"]}', {'name': 'x', 'kind': 'virtual', 'destinations': ['nada']}, 400)
        self.admin.call(f'/api/erp/printers/{self.tapas["id"]}', {'name': 'x', 'kind': 'network', 'host': '192.168.1.50', 'simulate': 'refuse'}, 400)


if __name__ == '__main__':
    unittest.main()
