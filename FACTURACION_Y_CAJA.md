# Facturación, caja y registro encadenado (simulación)

> **Todo esto es una simulación sin validez fiscal.** No se envía nada a ninguna administración, no se usan datos reales y
> no se toca Ágora. Los tipos de IVA siguen siendo una **propuesta pendiente de verificar con la gestoría**: cada documento
> y cada informe lo indica. Verifactu / Ley Antifraude **no** está implementado a propósito (decisión del propietario).

Módulo: [erp_fiscal.py](erp_fiscal.py) · migración ERP v22 · pantallas ERP «Facturas» y «Caja y cierres».

## Qué hace

| Función | Cómo funciona |
|---|---|
| **Ticket (factura simplificada)** | De una cuenta ya cobrada. Un ticket vigente por cuenta. Lleva líneas, desglose base/cuota por tipo de IVA y total. |
| **Factura completa** | Igual, con razón social, NIF/CIF (con dígito de control), dirección y email opcional del cliente. Si la cuenta tenía ticket, la factura lo **sustituye** y el ticket deja de sumar en el libro. |
| **Rectificativa** | Solo encargados. Total, con importes en negativo y referencia a la original; motivo obligatorio. Una factura **nunca se edita**. Una rectificativa no se rectifica. Tras rectificar se puede emitir la correcta. |
| **Series y numeración** | `T-AAAA-00001` tickets, `F-…` facturas, `R-…` rectificativas. Correlativas, sin huecos, reinicio anual. La verificación detecta huecos. |
| **Datos del emisor** | Razón social, NIF (validado) y dirección; se congelan en cada documento. |
| **Impresión** | Vista imprimible con aviso «SIMULACIÓN». Imprimir una **copia** queda anotado en el registro. |
| **Libro para la gestoría** | CSV con `;` (abre en Excel) con base/cuota al 4 %, 10 %, 21 % y otros, total, rectifica a, estado del IVA y si computa. Filtros por fechas, tipo y búsqueda. |
| **Resumen por tipo de IVA** | Informativo; las rectificativas restan y los tickets sustituidos no suman. |
| **Movimientos de caja** | Entradas y salidas de efectivo con motivo (encargados). |
| **Informe X** | Lectura del turno abierto: fondo, cobros por forma de pago, devoluciones, movimientos, efectivo esperado, IVA del turno, documentos emitidos, cuentas abiertas con saldo. |
| **Cierre Z + arqueo** | Congela el informe, compara efectivo contado con esperado (si hay diferencia, motivo obligatorio), pide confirmación si quedan cuentas abiertas con saldo y abre el turno siguiente con el fondo indicado. Numeración correlativa e inmutable. Reintentar la petición no cierra dos veces. |
| **Registro encadenado** | Documentos, cierres y registro de auditoría (emisión, rectificación, copias, movimientos, cierres, cambio de emisor) llevan la huella SHA-256 del anterior. `GET /api/erp/fiscal/verify` detecta cualquier alteración, borrado o hueco. |

Los documentos, cierres, movimientos y registro son **inmutables** por disparadores de SQLite: ni la aplicación puede modificarlos o borrarlos.

## Qué NO cambia

Cobros, devoluciones, correcciones, IVA de la carta, reservas, preparación y pedidos para llevar funcionan igual. Este módulo **lee** esos datos y los documenta. La rectificativa es un documento: la devolución del dinero se registra aparte con el flujo de devoluciones de siempre.

## Cómo se reparte el IVA en caja

* Cobro por **unidades**: exacto, con el tipo de cada línea.
* Cobro por **importe**: proporcional al peso de cada tipo en la cuenta, repartiendo los céntimos por mayor resto (la suma siempre cuadra al céntimo).
* Devoluciones: restan en el tipo de la línea devuelta.

## Rutas (todas bajo `/api/erp`)

`POST /accounts/<id>/documents` · `GET /accounts/<id>/documents` · `GET /fiscal/pending` · `GET /fiscal/documents` · `GET /fiscal/documents/<id>` ·
`GET /fiscal/documents/<id>/print[?copy=1]` · `POST /fiscal/documents/<id>/rectify` · `GET /fiscal/book.csv` · `GET /fiscal/summary` ·
`GET|POST /fiscal/settings` · `GET /fiscal/verify` · `GET /fiscal/audit` · `GET /cash/report` · `POST /cash/movements` · `POST /cash/close` ·
`GET /cash/closes` · `GET /cash/closes/<id>[/print]`.

Permisos: ticket y factura, quien tenga permiso de cobro; rectificar, caja, emisor, verificación y auditoría, encargados/administración.

## Comparación con un TPV de hostelería tipo Ágora

No he podido leer el manual oficial de Ágora (la búsqueda web no lo devolvió), así que esta tabla parte de lo que suele ofrecer un TPV de hostelería
y **hay que contrastarla con la documentación o una demo de Ágora** antes de darla por cerrada.

| Función habitual | Estado |
|---|---|
| Tickets / facturas con series y numeración correlativa | ✅ hecho |
| Factura a cliente con datos fiscales y NIF validado | ✅ hecho |
| Abonos / rectificativas ligadas a la original | ✅ hecho (total; parcial pendiente) |
| Cierre de caja Z, informe X, arqueo, fondo, entradas y salidas | ✅ hecho |
| Registro inalterable de acciones sensibles | ✅ hecho |
| Exportación para la gestoría (libro CSV, resumen IVA) | ✅ hecho |
| Cobro dividido, por mesa, para llevar, devoluciones | ✅ ya existía |
| Comandas por estación, KDS, impresoras virtuales | ✅ ya existía |
| Reservas, agenda de clientes, recordatorios simulados | ✅ ya existía |
| **Descuentos e invitaciones** (con motivo y permiso) | ⏳ pendiente: cambia el cobro, requiere decisión de negocio |
| **Propinas** separadas de la venta | ⏳ pendiente |
| Abono parcial por líneas | ⏳ pendiente |
| Factura por email / PDF | ⏳ pendiente (sin proveedor de correo) |
| Series configurables por local, varios puntos de venta / cajas | ⏳ pendiente |
| Vales / tarjetas regalo, cuentas de cliente a crédito | ⏳ pendiente |
| Informes de ventas por producto, familia, camarero y hora | ⏳ pendiente |
| Stock, escandallos y compras | ⏳ pendiente (fuera de este módulo) |
| Verifactu / envío a la AEAT / QR | ⛔ no se implementa por decisión del propietario |

## Pruebas

* `tests/test_fiscal.py`: 22 pruebas (NIF, IVA exacto, numeración sin huecos, sustitución, rectificativas, permisos, inmutabilidad, detección de manipulación y de huecos, CSV, escape HTML, caja X/Z, arqueo, diferencias, cuentas abiertas, idempotencia, devoluciones, migración al reiniciar).
* `tests/browser_fiscal.js`: ticket, factura, rectificativa, integridad, entrada de caja y cierre Z en 390×844 y 1280×800, sin desbordes.

## Pendiente fuera del código

Validar con la gestoría los tipos de IVA y la serie/numeración que se usará de verdad, decidir descuentos/propinas, y contrastar la lista de funciones con Ágora.
