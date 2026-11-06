# Contratos ERP de El Guiti

Referencia de desarrollo para ERP-01. Las reglas operativas confirmadas siguen en
`REGLAS.md`; este documento no las sustituye. Todo el trabajo ERP es de simulación
y utiliza importes ficticios.

## Identidades y transacciones

- Una mesa puede tener una visita abierta. Una visita puede tener varias cuentas
  sucesivas; una cuenta saldada no recibe más cargos.
- Comanda, líneas, cargos, auditoría y recibo idempotente se confirman o revierten
  juntos. La preparación no modifica los cargos y el cobro no prepara productos.
- Las líneas históricas sin precio no generan cargos retroactivos.
- Se guardan importes enteros en céntimos y la instantánea del precio por cargo.
- Las correcciones y devoluciones son movimientos trazables; no borran movimientos
  anteriores. Las devoluciones no superan el pago de origen.
- Una misma petición y contenido produce un único resultado; reutilizar su
  identificador para otra operación o contenido se rechaza.
- Las autorizaciones y límites se comprueban en el servidor dentro de la transacción.
- Las reglas A/B/C de `TPV_01_ODOO.md` siguen siendo provisionales; su ensayo en
  `spike_tpv01` no equivale a validación operativa ni fiscal.
- Preparación, cuenta, pago y facturación tienen estados independientes.

## Permisos de partida

Se conservan los permisos actuales de `security.py` y las comprobaciones de T20.
En simulación, administrador y camarero pueden consultar cuentas. Cobran la
administración, los encargados y los camareros con permiso de cobro concedido
por administración (ampliación 2026-11-06). El
permiso de encargado configurable o el rol administrador autorizan devoluciones,
anulación de unidades servidas, liberación por impago y su resolución. La anulación T20 mantiene su
permiso específico. Mostrar una vista no otorga permisos.

## Decisión confirmada: cierre con saldo

El usuario ha confirmado bloquear el cierre ordinario cuando haya saldo pendiente.
La liberación por impago (ampliación 2026-11-06) requiere autorización de
encargado o administrador, motivo y auditoría, desde el ERP. PDA y TPV no pueden
cerrar con normalidad una mesa con deuda: el servidor responde 409 `debt_pending`.
El cierre también exige que no haya preparación pendiente. La interfaz de la PDA
no cambia; el servidor comunica el motivo del bloqueo.

## Devolución parcial de línea pendiente

El usuario ha confirmado rechazar una devolución parcial mientras la línea siga
pendiente de preparación. Una línea pendiente puede anularse íntegra con su
devolución; tras recogerla, las unidades se pueden corregir por separado.

## TPV de barra

El TPV y la PDA comparten el núcleo de comandas, visitas, cuentas, reglas de
preparación e idempotencia: no existe un segundo sistema de pedidos. El TPV solo
añade vistas de lectura (`/api/erp/tables`, `/tables/<n>`, `/live`) y una
interfaz (`/tpv`). Los KDS y sus reglas de montaditos no cambian.

## Pruebas exigidas

Usar bases temporales aisladas: concurrencia, reintentos, respuesta perdida, fallo
entre escrituras, límites de saldo, permisos, anulación, impago, reutilización de
mesa, reinicio y regresión de PDA y KDS. Nunca migrar la base operativa.
