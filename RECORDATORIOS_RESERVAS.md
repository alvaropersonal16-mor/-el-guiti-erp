# Recordatorios automáticos de reservas

**No se envía ningún mensaje real y no se ha contratado ningún servicio.** Solo existe un *proveedor simulador* (`provider = simulator`); el ajuste no admite ningún otro valor todavía.

## Qué hace

1. Al crear o mover una reserva se planifica **un** recordatorio para 24 h antes (ajustable) en la bandeja persistente `erp_message_outbox`. Clave única por reserva + fecha + hora → no hay duplicados aunque el ciclo se repita o el servidor se reinicie. Si se mueve la reserva, el anterior se anula y se planifica uno nuevo.
2. El ciclo del servidor (cada 5 s) envía lo vencido:
   - **Sin consentimiento** de mensajes de reserva o sin teléfono → estado `bloqueado` y la reserva aparece en *Por confirmar* para llamar a mano.
   - Fallo del proveedor → hasta 3 intentos con espera; después `fallido`.
   - Envío interrumpido (corte a mitad) → `fallido` «estado incierto», **nunca se reenvía solo**.
3. Mensaje: *«El Guiti: recordatorio de su reserva el viernes 14/11 a las 20:30 para 4 personas. Responda 1 para CONFIRMAR o 2 para CANCELAR.»* (nombre del local configurable).
4. Respuesta **1** → reserva `confirmada`; **2** → `cancelada` (con historial). Hoy se simula desde el ERP (*Simular respuesta*).
5. Si el recordatorio salió y la reserva sigue pendiente a falta de 3 h (ajustable) → `sin respuesta`.

Estados registrados: pendiente, enviado, fallido, bloqueado, confirmación recibida, cancelación recibida, sin respuesta, anulado.

## Preparación para un proveedor real (pendiente)

Requisitos externos que **no existen aún** y requieren decisión y contratación:

- **Internet** en el servidor y un **proveedor autorizado**: WhatsApp Business Platform (preferido; exige cuenta de empresa verificada, número propio y *plantilla de mensaje aprobada* por Meta para mensajes iniciados por la empresa) o SMS (alternativa configurable: `reminder_channel = sms`). Con coste por mensaje.
- Un **webhook público firmado** para recibir las respuestas. Esto choca con «no exponer el TPV a Internet»: la solución recomendada es un pequeño servicio *separado* en la nube (o un túnel de solo ese endpoint) que valide la firma del proveedor y entregue las respuestas al servidor local por una conexión saliente, sin abrir el TPV. No se ha implementado.
- Base legal y consentimiento por escrito para mensajes por WhatsApp/SMS.
- Implementar la clase de proveedor (misma interfaz que `SimulatedProvider.send(channel, to, body, ref, mode)`), guardar la credencial fuera del repositorio y marcar el proveedor en *Ajustes*.

Si no hay Internet, los recordatorios quedan `pendientes` y se envían al volver (si aún tienen sentido; si la reserva ya pasó se anulan).

## Pruebas

`tests/test_crm.py`: envío único tras ciclos repetidos y contenido, bloqueo sin consentimiento, respuestas 1/2, sin respuesta, fallo del proveedor con reintentos, reinicio con mensaje pendiente, envío interrumpido, cancelar/mover, retirada de consentimiento, proveedor real rechazado.
