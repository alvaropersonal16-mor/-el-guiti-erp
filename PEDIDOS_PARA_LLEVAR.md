# Pedidos para llevar

Disponible en PDA (`🥡 Llevar`), TPV (`🥡 Para llevar`) y ERP (`Para llevar`). Independiente de las mesas.

## Ciclo de vida

```
programado ──(15 min antes)──▶ en preparación ──(todo recogido)──▶ listo ──(cobrar y entregar)──▶ entregado
    │                              │                                  │
    └────────── cancelado ◀────────┴──────────────────────────────────┤
                                                                      └─▶ no recogido ──(viene tarde: cobrar y entregar)──▶ entregado
```

| Estado | Qué significa |
| --- | --- |
| programado | Confirmado, **sin cobro, sin comanda**, sin tickets. Solo existe en la base de datos. |
| en preparación | Enviado a cocina / montaditos / barra. Cuenta abierta con los cargos. |
| listo | Todas las líneas recogidas en sus pantallas. Ya se puede cobrar. |
| entregado | Cobrado (efectivo o tarjeta) y entregado, en un único paso atómico. |
| cancelado | Anulado antes de la entrega; las líneas pendientes se anulan en su puesto. |
| no recogido | El cliente no apareció: queda **pendiente de pago**, sin pago ficticio. Puede recogerlo tarde. |

Datos obligatorios: nombre, fecha y hora de recogida, productos (con cantidades, suplementos y observaciones). Identificador único `LL-0001`.

## Activación (servidor)

- Un ciclo del servidor (cada 5 s, `erp_jobs.tick`) activa los pedidos con `recogida − 15 min ≤ ahora`. Funciona con las PDA cerradas.
- **Idempotente**: el estado `programado` se comprueba dentro de la transacción y la cabecera de comanda lleva `request_id = takeaway-<id>` único. Reinicios, ciclos simultáneos o cortes de red no duplican comandas, cargos ni tickets (probado con 8 ciclos concurrentes y reinicios).
- Si al crear (o al mover la hora) faltan menos de 15 min: se activa **en el acto** y se avisa («Faltan menos de 15 minutos…»). Las pantallas y el ticket llevan ⚠ / «URGENTE».
- Si el servidor estuvo parado, al volver activa lo vencido y lo marca como activado tarde.

## Reparto por puestos

Reutiliza el núcleo de comandas: el hueco interno `9000–9999` hace de «mesa» invisible (nunca aparece como mesa ni se puede pedir sobre él). Montaditos → su pantalla (con su regla de espera a cocina), cocina → KDS de cocina, barra → tablet bebidas / tapas e impresora si está activa. Las pantallas muestran **«PEDIDO PARA LLEVAR · nombre · hora · LL-0001»**.

## Modificar y cancelar

| Acción | Quién | Condición |
| --- | --- | --- |
| Modificar datos, hora y productos | camarero / encargado | solo `programado`; versión del pedido (si otro dispositivo lo cambió → 409). |
| Añadir productos | camarero / encargado | ya activado: crea una **nueva comanda** en el mismo pedido. |
| Quitar producto ya enviado | permiso de anulación | por la anulación de línea de siempre (`/api/cancel`). |
| Cancelar `programado` | cualquier camarero | motivo, auditoría. |
| Cancelar ya enviado | permiso de anulación | motivo; anula líneas pendientes; imprime aviso «PEDIDO ANULADO». |
| Cancelar con producto ya preparado | encargado | la merma queda como corrección del cargo (no se cobra), con auditoría. |
| Marcar «no recogido» | encargado | motivo; las líneas sin preparar se anulan; lo preparado queda como deuda. |

Si se anulan todas las líneas desde la PDA, el pedido pasa solo a cancelado.

## Cobro: solo en la recogida

- No hay anticipos: antes de la entrega no existe ningún cobro. La ruta genérica de cobros (`/accounts/<id>/payments`) rechaza cuentas de pedidos para llevar; solo vale `/takeaways/<id>/collect`.
- `collect` exige estado **listo** (o **no recogido**, si vuelve tarde), permiso de cobro, versión vigente y cobra **todo** el importe (efectivo con «entregado/cambio», o tarjeta). Registra usuario, hora, importe y método en `erp_payments` y auditoría. Es idempotente: reenviar la misma operación devuelve el mismo recibo.
- No se puede entregar un pedido pendiente de pago: la entrega *es* el cobro.
- «No recogido» crea la incidencia de impago de siempre (resoluble con cobro tardío o «resolver sin cobro» de un encargado). No se genera ningún pago.
- Un pedido para llevar no se puede «cerrar mesa» ni «liberar por impago» por las rutas de mesas.

## Precio e IVA congelados al confirmar

Al **confirmar** el pedido se guardan, por línea, el precio unitario, el tipo de IVA para llevar, si ese tipo estaba verificado y el nombre y precio de cada suplemento. La activación 15 minutos antes (y el cobro) usan esos valores, no los de la carta de ese momento:

- Cambiar precio, IVA o suplementos de la carta entre la confirmación y la activación **no altera el pedido**; el total mostrado al confirmar es el que se cobra.
- Un producto retirado de la carta después de confirmar se prepara igualmente con su precio congelado. Un pedido *nuevo* sí lo rechaza.
- Modificar los productos del pedido programado equivale a confirmarlo de nuevo (precios vigentes ese día); mover solo la hora no vuelve a fijar precios.
- Los productos que se **añaden a un pedido ya activado** se envían al instante, a precio vigente.
- Las líneas anteriores a esta versión (sin congelar) usan el precio vigente al activarse.

## Avisos de activación (visual y sonoro)

Cuando un pedido se activa, cada puesto afectado muestra un banner rojo «NUEVO PEDIDO PARA LLEVAR · nombre · recogida · LL-0001» (con ⚠ URGENTE si se activó con menos de 15 min), y suena un pitido doble.

- **Por puesto**: cocina, montaditos, barra (bebidas / tapas, solo si el pedido tiene líneas suyas) y «front» (PDA, TPV, ERP). *Entendido* guarda el acuse en el servidor y lo cierra en todos los dispositivos de ese puesto.
- **Sin duplicados**: el banner se calcula desde el estado del servidor (no desde eventos), por lo que recargar o reconectar muestra la misma lista. El sonido se limita por pedido y dispositivo (se recuerda en el navegador): recargar o perder la red **no vuelve a sonar** y solo suena si la activación es de hace menos de 5 minutos.
- **Configurable** (ERP › Mensajes y cola, encargados): sonido sí/no y número de pitidos (0–10, 3 por defecto). Cada dispositivo puede además silenciarse.
- Limitación: los navegadores solo reproducen sonido tras un toque en la página; el banner avisa visualmente siempre. Probado con un contador de pitidos en Chromium, no con altavoces reales.

## Decisiones de negocio documentadas

1. Los cargos usan el precio y el IVA congelados al confirmar (ver arriba).
2. Cobro único y completo en la entrega; sin pagos parciales ni mixtos en la recogida.
3. **Un teléfono en un pedido no crea ficha de cliente.** Nombre y teléfono quedan solo en el pedido y se borran pasados 30 días desde su cierre (ajustable). La ficha permanente se crea solo marcando «Guardar en la agenda» (necesita permiso de reservas y teléfono) o se asocia un cliente existente.
