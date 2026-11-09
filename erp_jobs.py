"""Tareas periódicas del servidor (simulación ERP): un solo ciclo, idempotente y sin estado en memoria.

Activación de pedidos para llevar, listo/cancelado automático, cola de impresión (reintentos seguros y
envíos inciertos) y recordatorios de reservas. Todo el estado vive en SQLite: si el servidor se reinicia
o se cierran las PDA, el siguiente ciclo continúa donde quedó, sin duplicar nada.
"""
import logging

log = logging.getLogger('guiti.jobs')


def tick(now=None):
    """Un ciclo completo. `now` permite simular el paso del tiempo en las pruebas."""
    result = {}
    for name, step in (('takeaway_activated', lambda: len(__import__('erp_takeaway').activate_due(now))),
                       ('takeaway_state', lambda: __import__('erp_takeaway').refresh_ready()),
                       ('print', lambda: __import__('erp_printq').cycle(now)),
                       ('reminders', lambda: __import__('erp_crm').process_reminders(now)),
                       ('privacy', lambda: __import__('erp_crm').scrub_orphans(now))):
        try:
            result[name] = step()
        except Exception:   # un fallo en una tarea no debe parar las demás
            log.exception('Fallo en la tarea %s', name)
            result[name] = 'error'
    return result
