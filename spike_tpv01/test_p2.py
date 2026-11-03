"""TPV-01 · pruebas del prototipo P2 (modelo desechable). Cada test declara en su docstring los AC que cubre.
Ejecutar: python run_p2.py"""
import itertools
import os
import tempfile
import threading
import unittest

from p2_model import Store, Rejected, OdooStub, split_cents, tax_split

COUNTER = itertools.count(1)


def rid():
    return f'req-{next(COUNTER):06d}'


class Base(unittest.TestCase):
    real_mode = True

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, 'p2.db')
        self.s = Store(self.path, real_mode=self.real_mode)
        self.s.create()
        self.s.setup_catalog(
            [('T1', 1000, 1), ('T2', 2100, 1), ('TX', 500, 0)],   # tipos FICTICIOS de prueba, sin validar con gestor
            [('Caña', 150, 'T1'), ('Tapa', 250, 'T1'), ('Gamba', 800, 'T2'), ('Cubata', 600, 'T2'),
             ('Terna', 1000, 'T1'), ('Raro', 100, 'TX'), ('SinTipo', 100, None)])
        with self.s.tx() as c:
            for user, perm in [('admin', 'admin'), ('ana', 'waiter'), ('luis', 'waiter'), ('luis', 'can_cancel'),
                               ('marta', 'waiter'), ('marta', 'encargado'), ('pepe', 'cocina'), ('mon', 'montaditos'), ('bea', 'barra')]:
                c.execute('INSERT INTO perms VALUES(?,?)', (user, perm))
        self.session = self.s.open_cash()
        self.odoo = OdooStub(os.path.join(self.dir.name, 'odoo.db'))
        self.addCleanup(self.dir.cleanup)

    def order(self, visit, *items, request=None):
        return self.s.send_order(request or rid(), visit, list(items))

    def pay_all(self, account, method='efectivo'):
        balance = self.s.account_view(account)['balance']
        self.s.pay(rid(), account, method, balance)
        self.s.deliver(self.odoo)

    def threads(self, functions):
        results = [None] * len(functions)

        def run(i, f):
            try:
                results[i] = ('ok', f())
            except Rejected as e:
                results[i] = ('rejected', str(e))
        pool = [threading.Thread(target=run, args=(i, f)) for i, f in enumerate(functions)]
        for t in pool:
            t.start()
        for t in pool:
            t.join()
        return results


class Cargo(Base):
    def test_cargo_inmediato_y_estados_independientes(self):
        """AC-1 AC-2 AC-3 AC-55"""
        v = self.s.open_visit(7)
        r = self.order(v, ('Caña', 2), ('Gamba', 1), ('Tapa', 1))
        view = self.s.account_view(r['account'])
        self.assertEqual((view['total'], view['state']), (2 * 150 + 800 + 250, 'abierta'))     # AC-1: cargado sin preparar
        first = self.s.line(r['lines'][0])
        self.assertEqual((first['prep'], first['unit_cents'], first['rate_bp']), ('pendiente', 150, 1000))
        self.s.pick(r['lines'][0])                                                           # AC-2
        after = self.s.account_view(r['account'])
        self.assertEqual((after['total'], after['paid']), (view['total'], 0))
        self.s.pay(rid(), r['account'], 'efectivo', after['total'])                          # AC-3: cobra con líneas sin preparar
        self.s.deliver(self.odoo)
        self.assertEqual(self.s.account_view(r['account'])['state'], 'cerrada')              # AC-55: cierre automático
        self.assertEqual([self.s.line(i)['prep'] for i in r['lines']], ['recogida', 'pendiente', 'pendiente'])

    def test_comandas_sucesivas_y_cobro_parcial(self):
        """AC-4 AC-5"""
        v = self.s.open_visit(3)
        a = self.order(v, ('Caña', 2))
        b = self.order(v, ('Tapa', 1))
        self.assertEqual(a['account'], b['account'])
        self.assertEqual(self.s.account_view(a['account'])['total'], 550)
        self.s.pay(rid(), a['account'], 'efectivo', 300)
        c = self.order(v, ('Gamba', 1))
        self.assertEqual(c['account'], a['account'])                                         # parcial: sigue abierta
        view = self.s.account_view(a['account'])
        self.assertEqual((view['total'], view['paid'], view['balance']), (1350, 300, 1050))

    def test_reintentos_y_concurrencia(self):
        """AC-6 AC-7"""
        v = self.s.open_visit(5)
        same = rid()
        results = self.threads([lambda: self.s.send_order(same, v, [('Caña', 1)]) for _ in range(6)])
        self.assertTrue(all(r[0] == 'ok' for r in results))
        self.assertEqual(len({str(r[1]) for r in results}), 1)                               # mismo resultado
        self.assertEqual(self.s.q('SELECT COUNT(*) n FROM lines')[0]['n'], 1)                # un cargo
        results = self.threads([lambda i=i: self.s.send_order(rid(), v, [('Tapa', 1)]) for i in range(5)])
        self.assertTrue(all(r[0] == 'ok' for r in results))
        self.assertEqual(self.s.q('SELECT COUNT(*) n FROM accounts')[0]['n'], 1)             # AC-7: una sola cuenta
        self.assertEqual(self.s.account_view(results[0][1]['account'])['total'], 150 + 5 * 250)

    def test_cobros_mixtos_division_y_reintento(self):
        """AC-11 AC-12 AC-32"""
        v = self.s.open_visit(9)
        r = self.order(v, ('Caña', 4), ('Tapa', 2))
        acc, (cana, tapa) = r['account'], r['lines']
        self.s.pay(rid(), acc, 'efectivo', units=[(cana, 2)])
        self.s.pay(rid(), acc, 'tarjeta', units=[(cana, 2), (tapa, 1)])
        with self.assertRaises(Rejected):
            self.s.pay(rid(), acc, 'efectivo', units=[(cana, 1)])                            # unidad ya cobrada
        with self.assertRaises(Rejected):
            self.s.pay(rid(), acc, 'efectivo', 99999)                                         # excede saldo
        last = rid()
        self.s.pay(last, acc, 'efectivo', units=[(tapa, 1)])
        self.s.pay(last, acc, 'efectivo', units=[(tapa, 1)])                                  # reintento: no cobra dos veces
        self.s.deliver(self.odoo)
        view = self.s.account_view(acc)
        self.assertEqual((view['state'], view['paid'], view['total']), ('cerrada', 1100, 1100))
        self.assertEqual(self.s.q("SELECT COUNT(*) n FROM payments")[0]['n'], 3)
        # AC-32: 10,00 € entre 3 comensales, sin diferencias
        v2 = self.s.open_visit(10)
        r2 = self.order(v2, ('Terna', 1))
        parts = split_cents(1000, 3)
        self.assertEqual((parts, sum(parts)), ([334, 333, 333], 1000))
        for p in parts:
            self.s.pay(rid(), r2['account'], 'efectivo', p)
        self.s.deliver(self.odoo)
        self.assertEqual(self.s.account_view(r2['account'])['state'], 'cerrada')

    def test_cierre_de_visita(self):
        """AC-13"""
        v = self.s.open_visit(11)
        r = self.order(v, ('Caña', 1))
        self.pay_all(r['account'])
        with self.assertRaises(Rejected):
            self.s.close_visit(v)                                                             # preparación pendiente
        self.s.pick(r['lines'][0])
        self.s.close_visit(v)
        v2 = self.s.open_visit(11)                                                            # misma mesa, visita nueva
        r2 = self.order(v2, ('Tapa', 1))
        self.assertNotEqual(r2['account'], r['account'])

    def test_precio_fijado(self):
        """AC-14 AC-30 AC-31"""
        v = self.s.open_visit(12)
        request = rid()
        first = self.s.send_order(request, v, [('Caña', 1)])
        self.s.set_price('Caña', 200)
        self.assertEqual(self.s.line(first['lines'][0])['unit_cents'], 150)                   # AC-14
        again = self.s.send_order(request, v, [('Caña', 1)])
        self.assertEqual(again, first)                                                        # AC-30
        self.assertEqual(self.s.q('SELECT unit_cents FROM lines')[0]['unit_cents'], 150)
        second = self.order(v, ('Caña', 1))
        self.assertEqual(self.s.line(second['lines'][0])['unit_cents'], 200)                  # AC-31: precio al confirmar


class Incidencias(Base):
    def test_incidencia_mesa_reutilizada(self):
        """AC-18 AC-19 AC-33 AC-34 AC-35 AC-36"""
        v = self.s.open_visit(7)
        r = self.order(v, ('Caña', 2), ('Gamba', 1))
        acc = r['account']
        for user in ('pepe', 'mon', 'bea'):
            with self.assertRaises(Rejected):
                self.s.mark_incident(rid(), acc, user)                                        # AC-35: preparación no puede
        other = self.order(self.s.open_visit(20), ('Caña', 1))['account']
        other2 = self.order(self.s.open_visit(21), ('Caña', 1))['account']
        self.s.mark_incident(rid(), other, 'marta')                                           # encargado puede
        self.s.mark_incident(rid(), other2, 'admin')                                          # administrador puede
        request = rid()
        self.s.mark_incident(request, acc, 'ana', 'se fueron sin pagar')                       # camarero sin permisos de anulación
        self.s.mark_incident(request, acc, 'ana', 'se fueron sin pagar')                       # AC-36: reintento
        with self.assertRaises(Rejected):
            self.s.mark_incident(rid(), acc, 'marta')                                         # ya tiene incidencia
        self.assertEqual(self.s.q('SELECT COUNT(*) n FROM incidents WHERE account_id=?', acc)[0]['n'], 1)
        view = self.s.account_view(acc)
        self.assertEqual((view['state'], view['total'], view['paid']), ('pendiente_resolucion', 1100, 0))
        self.assertEqual(self.s.q('SELECT state FROM visits WHERE id=?', v)[0]['state'], 'cerrada_incidencia')
        with self.assertRaises(Rejected):
            self.order(v, ('Caña', 1))                                                        # no recibe comandas nuevas
        # cierre de caja, "reinicio" y nuevo grupo en la mesa 7
        report = self.s.close_cash()
        self.assertEqual((report['collected'], sorted(p['balance'] for p in report['pending_incidents'])), (0, [150, 150, 1100]))
        self.s.open_cash()
        self.s = Store(self.path)                                                             # reinicio del servidor
        self.assertEqual(self.s.account_view(acc)['state'], 'pendiente_resolucion')           # AC-19
        v2 = self.s.open_visit(7)                                                             # AC-34
        r2 = self.order(v2, ('Tapa', 1))
        self.assertNotEqual(r2['account'], acc)
        self.pay_all(r2['account'])
        self.s.pick(r2['lines'][0])
        self.s.close_visit(v2)
        self.assertEqual(self.s.account_view(acc)['state'], 'pendiente_resolucion')           # no se cierra ni se cuenta cobrada
        self.assertEqual(self.s.account_view(acc)['paid'], 0)
        self.assertEqual(self.s.q('SELECT visit_id FROM accounts WHERE id=?', acc)[0]['visit_id'], v)   # sigue en su visita

    def test_resolver_por_cobro_tardio_y_sin_cobro(self):
        """AC-20 AC-21 AC-37 AC-38 AC-39"""
        v = self.s.open_visit(1)
        a = self.order(v, ('Gamba', 1))['account']
        v2 = self.s.open_visit(2)
        b = self.order(v2, ('Cubata', 1))['account']
        self.s.mark_incident(rid(), a, 'ana')
        self.s.mark_incident(rid(), b, 'luis')
        old = self.s.close_cash()
        late = self.s.open_cash()
        self.s.pay(rid(), a, 'efectivo', 800)                                                 # cobro tardío
        self.assertEqual(self.s.q('SELECT session_id FROM payments')[0]['session_id'], late)  # AC-38: caja actual
        for user in ('ana', 'luis', 'pepe'):
            with self.assertRaises(Rejected):
                self.s.resolve_incident(rid(), a, user, 'cobrado', 'cobro_tardio')            # AC-37: solo encargado/admin
        with self.assertRaises(Rejected):
            self.s.resolve_incident(rid(), a, 'marta', '  ', 'cobro_tardio')                   # sin motivo
        self.s.resolve_incident(rid(), a, 'marta', 'volvieron a pagar', 'cobro_tardio')
        self.assertEqual(self.s.account_view(a)['state'], 'cerrada')
        inc = self.s.q('SELECT * FROM incidents WHERE account_id=?', a)[0]
        self.assertEqual((inc['resolved_by'], inc['reason'], inc['kind']), ('marta', 'volvieron a pagar', 'cobro_tardio'))
        # AC-21/39: resolución sin cobro, separada de los cobros
        self.s.resolve_incident(rid(), b, 'admin', 'pérdida autorizada', 'sin_cobro')
        view = self.s.account_view(b)
        self.assertEqual((view['state'], view['paid'], view['balance']), ('cerrada', 0, 0))
        self.assertEqual(self.s.q("SELECT COUNT(*) n FROM payments WHERE account_id=?", b)[0]['n'], 0)
        self.assertEqual(self.s.close_cash()['collected'], 800)
        self.assertEqual(old['collected'], 0)


class Anulaciones(Base):
    def test_anulacion_parcial_no_recogida_t20(self):
        """AC-8 AC-9 AC-41"""
        v = self.s.open_visit(4)
        r = self.order(v, ('Caña', 3), ('Tapa', 1))
        line, other = r['lines']
        for user in ('ana', 'pepe', 'mon', 'bea'):
            with self.assertRaises(Rejected):
                self.s.cancel_units(rid(), line, 1, user, 'error de comanda')
        self.assertEqual(self.s.movements(line), [])                                          # AC-9: sin escrituras
        res = self.s.cancel_units(rid(), line, 1, 'luis', 'error de comanda')                  # camarero con permiso T20
        self.assertEqual((res['kind'], res['amount']), ('anulacion', 150))
        info = self.s.line(line)
        self.assertEqual((info['qty'], info['vigent']), (3, 2))                                # cantidad original intacta
        self.assertEqual(self.s.account_view(r['account'])['total'], 300 + 250)
        self.assertEqual((self.s.line(other)['vigent'], self.s.movements(other)), (1, []))     # las demás líneas, intactas

    def test_limites_y_motivo(self):
        """AC-23 AC-42"""
        v = self.s.open_visit(4)
        r = self.order(v, ('Caña', 3))
        line = r['lines'][0]
        for bad in (0, -1, 1.5, 4, None):
            with self.assertRaises(Rejected):
                self.s.cancel_units(rid(), line, bad, 'marta', 'x')
        with self.assertRaises(Rejected):
            self.s.cancel_units(rid(), line, 1, 'marta', '')                                  # AC-23
        self.s.cancel_units(rid(), line, 2, 'marta', 'cliente')
        with self.assertRaises(Rejected):
            self.s.cancel_units(rid(), line, 2, 'marta', 'cliente')                           # suma > cantidad
        self.assertEqual(sum(m['units'] for m in self.s.movements(line)), 2)

    def test_anular_servido_requiere_encargado(self):
        """AC-10 AC-22 AC-50"""
        v = self.s.open_visit(4)
        r = self.order(v, ('Caña', 3), ('Tapa', 1))
        served, unserved = r['lines']
        self.s.pick(served)
        for user in ('luis', 'ana', 'pepe', 'mon', 'bea'):
            with self.assertRaises(Rejected):
                self.s.cancel_units(rid(), served, 1, user, 'queja')                          # AC-10: T20 no basta
        res = self.s.cancel_units(rid(), served, 1, 'marta', 'queja del cliente')
        self.assertEqual(self.s.line(served)['vigent'], 2)                                    # AC-44: el resto conserva su estado
        move = self.s.movements(served)[0]
        self.assertEqual((move['by_user'], move['reason'], move['amount_cents'], move['kind']), ('marta', 'queja del cliente', 150, 'anulacion'))
        self.assertTrue(move['at'] > 0)                                                       # AC-22: usuario, fecha, importe, operación
        # AC-50: cobrada pero sin recoger -> solo encargado (cuenta distinta, pagada del todo)
        w = self.s.open_visit(5)
        paid = self.order(w, ('Caña', 1))
        self.s.pay(rid(), paid['account'], 'efectivo', units=[(paid['lines'][0], 1)])
        with self.assertRaises(Rejected):
            self.s.cancel_units(rid(), paid['lines'][0], 1, 'luis', 'error')
        self.assertEqual(self.s.cancel_units(rid(), paid['lines'][0], 1, 'marta', 'error', settlement='devolucion')['kind'], 'devolucion')

    def test_devolucion_parcial_de_cobrado_e_idempotencia(self):
        """AC-25 AC-26 AC-45 AC-48 AC-59"""
        v = self.s.open_visit(6)
        r = self.order(v, ('Caña', 3))
        acc, line = r['account'], r['lines'][0]
        self.s.pay(rid(), acc, 'tarjeta', units=[(line, 3)])
        self.s.deliver(self.odoo)
        self.assertEqual(self.s.account_view(acc)['state'], 'cerrada')
        original = self.s.q("SELECT * FROM payments WHERE kind='cobro'")
        request = rid()
        with self.assertRaises(Rejected):
            self.s.cancel_units(rid(), line, 1, 'marta', 'producto en mal estado')            # regla B: sin liquidación explícita
        first = self.s.cancel_units(request, line, 1, 'marta', 'producto en mal estado', settlement='devolucion')
        again = self.s.cancel_units(request, line, 1, 'marta', 'producto en mal estado', settlement='devolucion')   # AC-26
        self.assertEqual(first['payment'], original[0]['id'])                                   # vinculada al pago original
        self.assertEqual(first, again)
        self.assertEqual((first['kind'], first['refund']), ('devolucion', 150))              # AC-25: exactamente 1 × precio
        self.assertEqual(self.s.q("SELECT * FROM payments WHERE kind='cobro'"), original)     # cobro original intacto
        self.assertEqual(self.s.q("SELECT COUNT(*) n FROM payments WHERE kind='devolucion'")[0]['n'], 1)
        view = self.s.account_view(acc)
        self.assertEqual((view['state'], view['total'], view['paid'], view['balance']), ('cerrada', 300, 300, 0))
        info = self.s.line(line)                                                              # AC-48: historial reconstruible
        moves = self.s.movements(line)
        self.assertEqual((info['qty'], info['qty'] - sum(m['units'] for m in moves), info['vigent']), (3, 2, 2))
        # AC-59: cuenta cerrada no admite cobros ni cargos; las correcciones son movimientos
        with self.assertRaises(Rejected):
            self.s.pay(rid(), acc, 'efectivo', 100)
        other = self.order(v, ('Tapa', 1))
        self.assertNotEqual(other['account'], acc)

    def test_anulaciones_parciales_simultaneas(self):
        """AC-47"""
        v = self.s.open_visit(8)
        line = self.order(v, ('Caña', 3))['lines'][0]
        results = self.threads([lambda: self.s.cancel_units(rid(), line, 2, 'marta', 'prueba') for _ in range(5)])
        self.assertEqual(sum(r[0] == 'ok' for r in results), 1)                               # solo una puede prosperar
        self.assertEqual(self.s.line(line)['vigent'], 1)
        self.assertEqual(sum(m['units'] for m in self.s.movements(line)), 2)

    def test_permiso_encargado_configurable(self):
        """AC-40"""
        v = self.s.open_visit(2)
        line = self.order(v, ('Caña', 2))['lines'][0]
        self.s.pick(line)
        with self.assertRaises(Rejected):
            self.s.grant('marta', 'ana', 'encargado')                                         # un encargado no concede permisos
        with self.assertRaises(Rejected):
            self.s.cancel_units(rid(), line, 1, 'ana', 'x')
        self.s.grant('admin', 'ana', 'encargado')
        self.s.cancel_units(rid(), line, 1, 'ana', 'queja')
        self.s.revoke('admin', 'ana', 'encargado')
        with self.assertRaises(Rejected):
            self.s.cancel_units(rid(), line, 1, 'ana', 'otra')                                # efecto inmediato
        audit = self.s.q('SELECT by_user,action FROM perm_audit ORDER BY id')
        self.assertEqual([(a['by_user'], a['action']) for a in audit], [('admin', 'grant'), ('admin', 'revoke')])
        self.assertEqual(self.s.q("SELECT COUNT(*) n FROM perms WHERE user='ana' AND perm='encargado'")[0]['n'], 0)


class Fiscal(Base):
    def test_iva_incluido_y_desglose(self):
        """AC-51 AC-54"""
        for gross, rate in [(150, 1000), (800, 2100), (1, 1000), (999, 2100), (33333, 1000)]:
            base, cuota = tax_split(gross, rate)
            self.assertEqual(base + cuota, gross)
            self.assertTrue(abs(base * (10000 + rate) - gross * 10000) <= (10000 + rate) // 2 + 1)
        v = self.s.open_visit(1)
        r = self.order(v, ('Caña', 2), ('Gamba', 1))
        c = self.s.connect()
        try:
            by_rate = {}
            for l in c.execute('SELECT * FROM lines WHERE account_id=?', (r['account'],)):
                by_rate[l['rate_bp']] = by_rate.get(l['rate_bp'], 0) + l['qty'] * l['unit_cents']
        finally:
            c.close()
        self.assertEqual(sum(by_rate.values()), self.s.account_view(r['account'])['total'])
        self.assertEqual(sum(sum(tax_split(g, rt)) for rt, g in by_rate.items()), 1100)       # base+cuota = bruto por tipo
        self.pay_all(r['account'])
        self.s.pick(r['lines'][1])
        original_payment = self.s.q("SELECT id FROM payments WHERE kind='cobro'")[0]['id']      # cobro por importe: hay que indicar el pago
        res = self.s.cancel_units(rid(), r['lines'][1], 1, 'marta', 'queja', settlement='devolucion', payment_id=original_payment)   # devolución parcial
        self.assertEqual(self.s.movements(r['lines'][1])[0]['rate_bp'], 2100)                  # con el tipo original de la línea
        self.assertEqual(res['refund'], 800)

    def test_tipo_fiscal_fijado_en_linea(self):
        """AC-52 (solo instantánea; la vigencia futura no se modela)"""
        v = self.s.open_visit(1)
        first = self.order(v, ('Caña', 1))
        self.s.set_product_tax('Caña', 'T2')
        second = self.order(v, ('Caña', 1))
        self.assertEqual(self.s.line(first['lines'][0])['tax_code'], 'T1')
        self.assertEqual(self.s.line(second['lines'][0])['tax_code'], 'T2')

    def test_producto_sin_tipo_fiscal_validado(self):
        """AC-53"""
        v = self.s.open_visit(1)
        for name in ('Raro', 'SinTipo'):
            with self.assertRaises(Rejected):
                self.order(v, ('Caña', 1), (name, 1))
        self.assertEqual(self.s.q('SELECT COUNT(*) n FROM lines')[0]['n'], 0)                 # sin escrituras parciales
        self.assertEqual(self.s.q('SELECT COUNT(*) n FROM accounts')[0]['n'], 0)
        test_mode = Store(self.path, real_mode=False)
        res = test_mode.send_order(rid(), v, [('Raro', 1)])
        self.assertEqual(test_mode.line(res['lines'][0])['tax_validated'], 0)                 # permitido y marcado


class Cierre(Base):
    def test_pago_pendiente_y_operaciones_pendientes(self):
        """AC-56 AC-57"""
        v = self.s.open_visit(3)
        r = self.order(v, ('Gamba', 1))
        acc = r['account']
        p = self.s.pay(rid(), acc, 'tarjeta', 800, confirmed=False)
        view = self.s.account_view(acc)
        self.assertEqual((view['state'], view['paid']), ('abierta', 0))                       # sin confirmar no es cobrado
        self.s.reject_payment(p['payment'])
        self.assertEqual(self.s.account_view(acc)['state'], 'abierta')                        # rechazado: sigue abierta
        p = self.s.pay(rid(), acc, 'tarjeta', 800, confirmed=False)
        self.s.confirm_payment(p['payment'])
        self.assertEqual(self.s.account_view(acc)['state'], 'saldada')                        # operación (entrega a Odoo) pendiente
        self.odoo.down = True
        self.assertEqual(self.s.deliver(self.odoo), 0)
        self.assertEqual(self.s.account_view(acc)['state'], 'saldada')
        nxt = self.order(v, ('Tapa', 1))                                                      # AC-57: nueva cuenta
        self.assertNotEqual(nxt['account'], acc)
        with self.assertRaises(Rejected):
            self.s.close_visit(v)                                                             # preparación pendiente (R11)
        self.odoo.down = False
        self.assertEqual(self.s.deliver(self.odoo), 1)
        self.assertEqual(self.s.account_view(acc)['state'], 'cerrada')                        # se cierra sola

    def test_cobros_simultaneos_del_ultimo_importe(self):
        """AC-58 AC-27 AC-28 AC-29"""
        v = self.s.open_visit(2)
        acc = self.order(v, ('Gamba', 1))['account']
        results = self.threads([lambda: self.s.pay(rid(), acc, 'efectivo', 800) for _ in range(4)])
        self.assertEqual(sum(r[0] == 'ok' for r in results), 1)
        self.assertEqual(self.s.q("SELECT COUNT(*) n FROM payments")[0]['n'], 1)
        self.s.deliver(self.odoo)
        self.assertEqual(self.s.account_view(acc)['state'], 'cerrada')
        # AC-27/28/29: pedir tras pagar -> cuenta nueva única aunque dos PDA envíen a la vez
        results = self.threads([lambda: self.s.send_order(rid(), v, [('Caña', 1)]) for _ in range(4)])
        self.assertTrue(all(r[0] == 'ok' for r in results))
        accounts = {r[1]['account'] for r in results}
        self.assertEqual(len(accounts), 1)
        self.assertNotIn(acc, accounts)
        self.assertEqual(self.s.q("SELECT COUNT(*) n FROM accounts WHERE state='abierta'")[0]['n'], 1)
        self.assertEqual(self.s.account_view(accounts.pop())['total'], 4 * 150)
        old = self.s.account_view(acc)
        self.assertEqual((old['total'], old['paid'], old['state']), (800, 800, 'cerrada'))   # sin mezclar saldos
        later = self.order(v, ('Tapa', 1))
        self.assertNotEqual(later['account'], acc)                                            # AC-29


class Odoo(Base):
    def test_odoo_caido_reinicio_y_duplicados(self):
        """AC-15 AC-16 (modelo P2: el cobro/cola, no Odoo real)"""
        v = self.s.open_visit(1)
        self.odoo.down = True
        r = self.order(v, ('Gamba', 1), ('Caña', 1))                                          # AC-15: la comanda no depende de Odoo
        self.assertEqual(self.s.account_view(r['account'])['total'], 950)
        self.s.pay(rid(), r['account'], 'efectivo', units=[(r['lines'][0], 1)])
        self.s.pay(rid(), r['account'], 'efectivo', units=[(r['lines'][1], 1)])
        self.assertEqual(self.s.deliver(self.odoo), 0)                                        # Odoo caído: nada entregado
        self.assertEqual(self.s.q("SELECT COUNT(*) n FROM outbox WHERE state='pendiente'")[0]['n'], 2)
        self.odoo.down = False
        self.odoo.crash_after_store = True                                                    # guarda pero no confirma
        self.assertEqual(self.s.deliver(self.odoo), 0)
        self.s = Store(self.path)                                                             # AC-16: reinicio
        self.odoo.crash_after_store = False
        self.assertEqual(self.s.deliver(self.odoo), 2)
        self.assertEqual(self.s.deliver(self.odoo), 0)
        self.assertEqual(self.odoo.count(), 2)                                                # sin duplicados
        self.assertEqual(self.s.account_view(r['account'])['state'], 'cerrada')



def invariants(case, account_id):
    """Invariantes que ninguna secuencia de operaciones puede romper."""
    s = case.s
    c = s.connect()
    try:
        view = s.account_view(account_id)
        case.assertGreaterEqual(view['balance'], 0, 'saldo negativo')
        lines = c.execute('SELECT id,qty FROM lines WHERE account_id=?', (account_id,)).fetchall()
        for l in lines:
            vigent = s.vigent(c, l['id'])
            case.assertTrue(0 <= vigent <= l['qty'])
            case.assertLessEqual(s.invoiced_units(c, l['id']), vigent, 'facturado > vigente')
            case.assertGreaterEqual(s.paid_units(c, l['id']), 0)
            case.assertLessEqual(s.paid_units(c, l['id']), vigent, 'cobradas > vigentes')
        for p in c.execute("SELECT id,amount_cents FROM payments WHERE account_id=? AND kind='cobro' AND state='confirmado'", (account_id,)):
            case.assertLessEqual(s.refunded(c, p['id']), p['amount_cents'], 'devuelto > cobrado')
    finally:
        c.close()


class ReglasProvisionales(Base):
    """Reglas provisionales A (facturación independiente), B (devolución vinculada) y C (T20 en cuentas parcialmente pagadas)."""

    def test_regla_a_facturacion_pendiente_independiente(self):
        """Regla A"""
        v = self.s.open_visit(1)
        r = self.order(v, ('Caña', 2), ('Tapa', 1))
        acc = r['account']
        self.assertEqual(self.s.billing_state(acc), 'sin_cobrar')
        self.pay_all(acc)
        view = self.s.account_view(acc)
        self.assertEqual((view['state'], self.s.billing_state(acc)), ('cerrada', 'pendiente_facturar'))   # cerrada y sin facturar
        with self.assertRaises(Rejected):
            self.s.pay(rid(), acc, 'efectivo', 100)                                                       # sin cobros duplicados
        for _ in range(3):
            with self.assertRaises(Rejected):
                self.s.pay(rid(), acc, 'tarjeta', units=[(r['lines'][0], 1)])
        self.assertEqual(self.s.q("SELECT COUNT(*) n FROM payments WHERE kind='cobro'")[0]['n'], 1)
        nxt = self.order(v, ('Tapa', 1))                                                                  # pedir mientras tanto: cuenta nueva
        self.assertNotEqual(nxt['account'], acc)
        self.assertEqual(self.s.billing_state(nxt['account']), 'sin_cobrar')                              # estados independientes
        request = rid()
        first = self.s.invoice(request, acc)
        self.assertEqual(self.s.invoice(request, acc), first)                                             # reintento idempotente
        self.assertEqual(first['amount'], view['total'])
        self.assertEqual(self.s.billing_state(acc), 'facturada')
        with self.assertRaises(Rejected):
            self.s.invoice(rid(), acc)                                                                    # nada más que facturar
        invariants(self, acc)

    def test_regla_a_solo_se_factura_lo_cobrado(self):
        """Regla A"""
        v = self.s.open_visit(2)
        r = self.order(v, ('Caña', 2), ('Tapa', 1))
        acc, (cana, tapa) = r['account'], r['lines']
        with self.assertRaises(Rejected):
            self.s.invoice(rid(), acc)                                                                    # nada cobrado
        self.s.pay(rid(), acc, 'efectivo', units=[(cana, 1)])
        with self.assertRaises(Rejected):
            self.s.invoice(rid(), acc, units=[(tapa, 1)])                                                 # no cobrada
        self.s.invoice(rid(), acc, units=[(cana, 1)])
        self.assertEqual(self.s.billing_state(acc), 'parcial')
        with self.assertRaises(Rejected):
            self.s.invoice(rid(), acc, units=[(cana, 1)])                                                 # ya facturada
        invariants(self, acc)

    def test_regla_b_devolucion_vinculada_y_compensacion_explicita(self):
        """Regla B"""
        v = self.s.open_visit(3)
        r = self.order(v, ('Caña', 3), ('Tapa', 1))
        acc, (cana, tapa) = r['account'], r['lines']
        p1 = self.s.pay(rid(), acc, 'efectivo', units=[(cana, 2)])['payment']
        p2 = self.s.pay(rid(), acc, 'tarjeta', units=[(tapa, 1)])['payment']
        with self.assertRaises(Rejected):
            self.s.cancel_units(rid(), tapa, 1, 'marta', 'queja')                                         # sin liquidación explícita
        with self.assertRaises(Rejected):
            self.s.cancel_units(rid(), tapa, 1, 'luis', 'queja', settlement='devolucion')                 # T20 no basta con lo cobrado
        res = self.s.cancel_units(rid(), tapa, 1, 'marta', 'queja', settlement='devolucion')
        self.assertEqual((res['kind'], res['refund'], res['payment']), ('devolucion', 250, p2))           # vinculada a SU pago
        refund = self.s.q("SELECT * FROM payments WHERE kind='devolucion'")[0]
        self.assertEqual((refund['parent_payment_id'], refund['amount_cents']), (p2, -250))
        invariants(self, acc)

    def test_regla_b_compensacion_solo_explicita(self):
        """Regla B"""
        v = self.s.open_visit(8)
        r = self.order(v, ('Caña', 3), ('Tapa', 2))
        acc, (cana, tapa) = r['account'], r['lines']
        p = self.s.pay(rid(), acc, 'efectivo', units=[(cana, 2)])['payment']                                # 300 cobrados
        with self.assertRaises(Rejected):
            self.s.cancel_units(rid(), cana, 2, 'marta', 'cambio de plan')                                 # tocar lo cobrado exige elegir
        res = self.s.cancel_units(rid(), cana, 2, 'marta', 'cambio de plan', settlement='compensacion')   # 1 sin cobrar + 1 cobrada
        self.assertEqual((res['kind'], res['refund'], res['payment']), ('compensacion', 0, None))
        view = self.s.account_view(acc)
        self.assertEqual((view['total'], view['paid'], view['balance']), (650, 300, 350))                  # el cobro sigue como crédito aplicado
        self.assertEqual(self.s.q("SELECT COUNT(*) n FROM payments WHERE kind='devolucion'")[0]['n'], 0)  # nada se devolvió solo
        invariants(self, acc)

    def test_regla_b_tope_de_devolucion_por_pago(self):
        """Regla B"""
        v = self.s.open_visit(4)
        r = self.order(v, ('Terna', 1), ('Caña', 2))
        acc, (terna, cana) = r['account'], r['lines']
        p = self.s.pay(rid(), acc, 'efectivo', 600)['payment']                                            # importe libre, sin unidades
        with self.assertRaises(Rejected):
            self.s.cancel_units(rid(), terna, 1, 'marta', 'x', settlement='devolucion')                   # importe libre: hay que indicar el pago
        with self.assertRaises(Rejected):
            self.s.cancel_units(rid(), terna, 1, 'marta', 'x', settlement='devolucion', payment_id=p + 99)
        res = self.s.cancel_units(rid(), terna, 1, 'marta', 'x', settlement='devolucion', payment_id=p)
        self.assertEqual((res['refund'], res['payment']), (600 - 300, p))                                  # solo lo sobrepagado
        self.assertLessEqual(self.s.q('SELECT COALESCE(-SUM(amount_cents),0) n FROM payments WHERE parent_payment_id=?', p)[0]['n'], 600)
        invariants(self, acc)

    def test_regla_b_devolucion_de_lo_facturado_genera_rectificativa(self):
        """Regla B (AC-24, AC-46 en el modelo)"""
        v = self.s.open_visit(5)
        r = self.order(v, ('Caña', 3))
        acc, line = r['account'], r['lines'][0]
        pay = self.s.pay(rid(), acc, 'tarjeta', units=[(line, 3)])['payment']
        inv = self.s.invoice(rid(), acc)
        res = self.s.cancel_units(rid(), line, 1, 'marta', 'queja', settlement='devolucion')
        self.assertEqual((res['kind'], res['refund'], res['payment']), ('devolucion', 150, pay))
        rect = self.s.q("SELECT * FROM invoices WHERE kind='rectificativa'")[0]
        self.assertEqual((rect['parent_invoice_id'], rect['amount_cents']), (inv['invoice'], 150))        # enlazada al original
        original = self.s.q("SELECT * FROM invoices WHERE kind='factura'")
        self.assertEqual((len(original), original[0]['amount_cents']), (1, 450))                          # la factura original no cambia
        self.assertEqual(self.s.billing_state(acc), 'facturada')
        invariants(self, acc)

    def test_regla_c_t20_en_cuenta_parcialmente_pagada(self):
        """Regla C"""
        v = self.s.open_visit(6)
        r = self.order(v, ('Caña', 3), ('Tapa', 1))
        acc, (cana, tapa) = r['account'], r['lines']
        self.s.pay(rid(), acc, 'efectivo', units=[(cana, 1)])                                             # cuenta parcialmente pagada
        self.s.invoice(rid(), acc)                                                                        # lo cobrado, ya facturado
        factura = self.s.q("SELECT amount_cents FROM invoices")
        res = self.s.cancel_units(rid(), cana, 2, 'luis', 'error de comanda')                              # las 2 NO cobradas: T20 vale
        self.assertEqual((res['kind'], res['refund']), ('anulacion', 0))
        self.s.cancel_units(rid(), tapa, 1, 'luis', 'error de comanda')
        self.assertEqual(self.s.q("SELECT amount_cents FROM invoices"), factura)                          # lo facturado, intacto
        with self.assertRaises(Rejected):
            self.s.cancel_units(rid(), cana, 1, 'luis', 'error')                                          # la unidad cobrada: no por T20
        view = self.s.account_view(acc)
        self.assertEqual((view['total'], view['paid'], view['balance']), (150, 150, 0))
        invariants(self, acc)

    def test_regla_c_sin_saldos_negativos(self):
        """Regla C"""
        v = self.s.open_visit(7)
        r = self.order(v, ('Terna', 1), ('Caña', 2))
        acc, (terna, cana) = r['account'], r['lines']
        p = self.s.pay(rid(), acc, 'efectivo', 700)['payment']                                            # importe libre
        with self.assertRaises(Rejected):
            self.s.cancel_units(rid(), terna, 1, 'luis', 'error')                                         # dejaría 700 > 300: saldo negativo
        self.assertEqual(self.s.account_view(acc)['balance'], 600)
        res = self.s.cancel_units(rid(), cana, 1, 'luis', 'error')                                        # 150 menos: sigue sin sobrepago
        self.assertEqual(res['kind'], 'anulacion')
        with self.assertRaises(Rejected):
            self.s.cancel_units(rid(), terna, 1, 'marta', 'x', settlement='compensacion')                 # compensar tampoco: saldo negativo
        ok = self.s.cancel_units(rid(), terna, 1, 'marta', 'x', settlement='devolucion', payment_id=p)
        self.assertEqual((ok['kind'], ok['payment']), ('devolucion', p))
        invariants(self, acc)

    def test_secuencias_aleatorias_conservan_invariantes(self):
        """Reglas A, B y C (invariantes con operaciones aleatorias, semillas fijas)"""
        import random
        for seed in range(12):
            rnd = random.Random(seed)
            s = Store(os.path.join(self.dir.name, f'rnd{seed}.db'))
            s.create()
            s.setup_catalog([('T1', 1000, 1)], [('A', 150, 'T1'), ('B', 250, 'T1')])
            with s.tx() as c:
                for u, p in [('luis', 'can_cancel'), ('marta', 'encargado')]:
                    c.execute('INSERT INTO perms VALUES(?,?)', (u, p))
            s.open_cash()
            self.s = s
            v = s.open_visit(1)
            r = s.send_order(rid(), v, [('A', rnd.randint(1, 4)), ('B', rnd.randint(1, 3))])
            acc, lines = r['account'], r['lines']
            for _ in range(40):
                op = rnd.choice(['pay_u', 'pay_a', 'cancel', 'cancel', 'invoice', 'pick'])
                try:
                    if op == 'pay_u':
                        s.pay(rid(), acc, 'efectivo', units=[(rnd.choice(lines), rnd.randint(1, 2))])
                    elif op == 'pay_a':
                        s.pay(rid(), acc, 'tarjeta', rnd.choice([100, 150, 250, 400]))
                    elif op == 'cancel':
                        user = rnd.choice(['luis', 'marta'])
                        s.cancel_units(rid(), rnd.choice(lines), rnd.randint(1, 2), user, 'prueba',
                                       settlement=rnd.choice([None, 'devolucion', 'compensacion']), payment_id=rnd.choice([None, 1, 2, 3]))
                    elif op == 'invoice':
                        s.invoice(rid(), acc)
                    else:
                        s.pick(rnd.choice(lines))
                except Rejected:
                    pass
                invariants(self, acc)


if __name__ == '__main__':
    unittest.main()
