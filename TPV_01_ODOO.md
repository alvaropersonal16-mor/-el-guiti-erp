# TPV-01 — Prueba técnica de Odoo para El Guiti

Fecha: 3 de noviembre de 2026. Estado: **parcial; detenido a la espera de autorización para instalar software.** Datos exclusivamente ficticios. Ágora no conectado, producción no tocada, sin commit ni push.

## 1. Resumen y recomendación

1. **No se ha podido ejecutar Odoo.** El equipo no tiene Docker, WSL con distribución, PostgreSQL ni Odoo, y Odoo exige PostgreSQL. Levantar una instancia obliga a instalar software; según tus instrucciones me detuve y pido autorización (sección 12). Por tanto **P1 (cuenta principal en Odoo) está BLOQUEADA en las 67 pruebas de aceptación**: ninguna se ha ejecutado contra Odoo.
2. **Sí se ha hecho**: inspección del entorno; verificación en fuentes oficiales de Odoo (documentación 19.0 y repositorio público de Community); **lectura del código de Odoo 19.0 centrada en E1 y E4**; y un **prototipo desechable de P2** (modelo de datos en SQLite, fuera del proyecto) con 29 tests propios que cubren 64 de las 67 pruebas de aceptación (45 con alcance completo sobre el modelo y 19 con alcance parcial anotado). 3 quedan NO EJECUTADAS. Línea base de El Guiti: 80 tests OK.
3. **Recomendación provisional (confianza media-alta): P2, cuenta principal en El Guiti.** La lectura del código de Odoo 19.0 indica que Odoo POS Restaurante choca con los dos riesgos que priorizaste: **E1** (fusiona un pedido nuevo con el impagado de la misma mesa y bloquea el cierre de caja mientras haya pedidos sin pagar) y **E4** (reducir unidades edita la línea original y el historial queda solo como mensajes del chatter, sin tope de unidades en servidor). Resolverlos dentro de Odoo exigiría un módulo propio sustancial, con coste de mantenimiento en cada actualización. En el prototipo P2 ambos se garantizan con restricciones de base de datos y transacciones.
4. **Lo que NO está demostrado**: que P2 funcione con Odoo como motor fiscal (envío de documentos, rectificativas, Verifactu), que el prototipo se comporte igual dentro de El Guiti real, y cualquier predicción sobre Odoo (son hipótesis por lectura de código, no pruebas). Esta recomendación **cambia** si la prueba real de Odoo contradice la lectura de código (sección 9). Espacio y ubicación de la instalación: sección 11.
5. **Riesgo de la recomendación**: P2 nos obliga a construir pantalla de cobro, división, caja e impresión (TPV-05 a TPV-09), y el cumplimiento fiscal depende de integrar Odoo como motor de facturación o de certificar un sistema propio. Ese punto debe probarse antes de comprometerse (TPV-01b, sección 12).

## 2. Qué se hizo y qué no

| Tarea pedida | Estado |
| --- | --- |
| 1. Inspeccionar entorno / instancia aislada de Odoo Community | Inspección hecha. **Instancia NO levantada**: requiere instalar PostgreSQL y Odoo; sin autorización |
| 2. Fuentes oficiales: Enterprise, módulos adicionales, servicios de pago | Hecho con límites: la documentación no etiqueta la edición de varias funciones; se complementó con el repositorio público de Community (sección 4) |
| 3. Prueba mínima de P1 y P2 con datos ficticios | **P2**: prototipo del modelo ejecutado. **P1**: no ejecutado; lectura de código del núcleo de Odoo 19.0 |
| 4. Priorizar E1 y E4 | Hecho por lectura de código (P1) y por prototipo (P2) |
| 5. Sincronización, idempotencia, precios fijos, recuperación | P2: probado en el modelo con un receptor ficticio de Odoo. P1: solo por código (`uuid` único, precio guardado) |
| 6. AC-1 a AC-67 con estados honestos | Sección 7 |
| 7. Costes, licencias, integración, hardware, requisitos fiscales | Sección 8 |

Quedó fuera: instalar o modificar servicios del equipo, ejecutar Odoo, probar impresora/cajón reales, conectar el certificado de la AEAT, ninguna prueba con hardware.

## 3. Entorno inspeccionado (solo lectura)

| Elemento | Resultado |
| --- | --- |
| Sistema | Windows 10 Pro, 64 bits, 16 GB de RAM; hipervisor presente |
| Docker | No instalado |
| WSL | Comando presente, sin distribución instalada (`wsl.exe -l` solo muestra la ayuda) |
| PostgreSQL | No instalado, sin servicio. Laragon trae MySQL, que Odoo **no** admite |
| Odoo | No instalado |
| Python | 3.13 (Laragon) y el `.venv` de El Guiti. Odoo 19.0 admite 3.10 a 3.14 |
| Puertos | 5432, 8069 y 3306 libres; 8876/8877 usados por demos de El Guiti |
| Disco | **C: 6,1 GB libres de 465 GB (99 % usado)**; G: 5,8 GB libres; D: 0 |

El disco casi lleno es la restricción práctica más seria: una instancia de prueba (fuente de Odoo, entorno virtual, PostgreSQL y base) necesitaría del orden de varios GB (no medido). Antes de instalar habría que liberar espacio. Una instancia aislada debería vivir en una carpeta propia, con PostgreSQL portátil en un puerto distinto (p. ej. 55432), sin servicio de Windows ni cambios de registro, y sin tocar Laragon ni el proyecto.

## 4. Licencias, ediciones y servicios de pago

**Verificado en fuentes oficiales (documentación de Odoo 19.0 y repositorio `odoo/odoo` en GitHub):**
- El repositorio público es la edición Community y su licencia es **LGPL-3** (`odoo/release.py` y todos los `__manifest__.py`).
- **19.0 requiere Python 3.10–3.14 y PostgreSQL 13 o superior** (`MIN_PY_VERSION`, `MAX_PY_VERSION`, `MIN_PG_VERSION`; la documentación confirma «Python 3.10 o posterior» y «PostgreSQL 13 o superior»). Existe también una rama 20.0 con Python 3.12+ y PostgreSQL 16+; no se ha evaluado.
- Existen en el **repositorio público 19.0** (por tanto, código disponible en Community): `l10n_es`, `l10n_es_edi_verifactu`, `l10n_es_edi_verifactu_pos`, `l10n_es_edi_sii`, `l10n_es_edi_tbai`, `point_of_sale`, `pos_restaurant`, `pos_self_order`. `l10n_es_pos` aparece como obsoleto.
- **No** aparecen en el repositorio público (19.0, 18.0 ni master): `pos_preparation_display` (la «Kitchen Display» de la documentación) ni `iot`. Solo existe `iot_base`, del que depende `point_of_sale`. Lo más probable es que la pantalla de cocina y la IoT Box sean de la edición de pago, pero **la documentación no lo declara**: es una inferencia.
- `hw_escpos` solo existe en 18.0 y con `installable: False`; `pos_epson_printer` solo en 18.0. Ninguno está en 19.0.
- La documentación de Veri\*Factu (19.0) indica que hay que cargar al menos un certificado, que el modo de pruebas viene activado por defecto (envía a servidores de pruebas, «no oficiales») y que los productores deben **autocertificar** el cumplimiento. **No dice** nada sobre edición, anulaciones ni rectificativas.

**No verificado (hay que comprobarlo antes de decidir):**
- Si Veri\*Factu y Veri\*Factu POS funcionan completos en Community o dependen de algo exclusivo de Enterprise (existen en el código público, pero no se ha probado su instalación ni el resto de dependencias de contabilidad).
- Qué servicios de pago o suscripciones exige cada función. La documentación consultada no etiqueta ninguna función del restaurante como exclusiva de Enterprise.
- Soporte de caja portamonedas (la documentación consultada no lo menciona) y si las impresoras de red ePOS funcionan en Community sin IoT. La documentación dice que las impresoras de red con ePOS «no requieren IoT» y que las ESC/POS por USB o red sí, con modelos Epson TM-m30 recomendados y Bluetooth no compatible; no indica edición.
- Modo sin conexión de Odoo POS (la página consultada no lo documenta).
- **API externa**: en las ediciones alojadas por Odoo, fuentes de terceros indican que solo el plan «Custom» la incluye; en Community autoalojado la API existe. `/jsonrpc` y `/xmlrpc/2` no se han verificado directamente.

## 5. Diseño de la prueba

**P1 — cuenta principal en Odoo.** El Guiti sigue recibiendo comandas de las 5 PDA y alimentando las tres pantallas, y cada comanda se añadiría al pedido abierto de la mesa en Odoo POS por API (`sync_from_ui`, con `uuid` de línea y pedido). Cobro, división, caja y facturación en Odoo. Prueba prevista: instalación aislada de Odoo 19.0 Community con los módulos `point_of_sale`, `pos_restaurant`, `l10n_es`, `l10n_es_edi_verifactu(_pos)`; un script en Python con la API externa y datos ficticios ejecutando AC-1 a AC-59 en el orden E1, E4, idempotencia, precios fijos, caída de Odoo.

**P2 — cuenta principal en El Guiti.** Cuenta, cargos, cobros, incidencias y anulaciones en nuestra base; Odoo solo recibe documentos finales (cobros, devoluciones, rectificativas) por una cola de salida con referencia única. Prueba realizada: prototipo desechable en `spike_tpv01/` (`p2_model.py`, SQLite, unas 450 líneas) con un receptor ficticio de Odoo (`OdooStub`) que ignora referencias duplicadas, caídas y confirmaciones perdidas.

Este prototipo es un **modelo de datos**, no El Guiti ni Odoo: lo escribimos nosotros y las pruebas validan nuestro propio diseño, con el sesgo que eso implica. Para comprobar que las pruebas no son triviales se introdujeron tres fallos a propósito (quitar el tope de unidades, quitar el tope de saldo en cobros, quitar el permiso de encargado) y las pruebas los detectaron. Cinco ejecuciones seguidas pasaron sin intermitencias (hay pruebas con hilos concurrentes).

## 6. Evidencias

### 6.1 Lectura del código de Odoo 19.0 (rama 19.0 del repositorio público)

Lectura hecha por un agente de lectura web (resúmenes de GitHub, con citas); **no se ejecutó nada**. Se anotan archivo y comportamiento; todo es hipótesis hasta la prueba real.

| Tema | Hallazgo (archivo) | Efecto sobre El Guiti |
| --- | --- | --- |
| Idempotencia | `pos.order` y `pos.order.line` tienen `uuid` con restricción SQL única; `sync_from_ui` actualiza el borrador existente con el mismo `uuid` en vez de duplicarlo (`point_of_sale/models/pos_order.py`) | **Favorable** para reintentos (AC-6) |
| Precios fijos | `price_unit`, `tax_ids` y subtotales son campos guardados sin recálculo en servidor; solo hay `onchange` en la interfaz (`pos_order.py`) | **Favorable**: se pueden fijar al enviar (AC-14, 30, 31), siempre que se use `sync_from_ui` y no un `create` simple, que no procesa pagos ni estados |
| Impuestos incluidos | Redondeo por línea base (`_round_base_lines_tax_details`) más redondeo de caja; no aparecen `round_per_line` ni `round_globally` | **Riesgo**: hay que comparar los céntimos con nuestro cálculo (AC-32, 51) |
| **E1 — mesa reutilizada** | `pos_restaurant/models/pos_order.py`: `_get_open_order` busca por `uuid` **o por mesa y estado borrador**; un pedido nuevo con otro `uuid` en una mesa con borrador **se escribe sobre el borrador anterior** y su `uuid` se descarta. `restaurant.table` no tiene restricción de pedidos por mesa | **Un grupo nuevo en la mesa de un impagado mezcla sus saldos con el impagado.** Previsto FALLA en AC-34 y AC-33 sin módulo propio |
| **E1 — cierre de caja** | `pos_session.py`: `action_pos_session_closing_control` lanza «No puedes cerrar el TPV mientras haya pedidos en borrador»; `_check_if_no_draft_orders` bloquea la validación. Solo se desvinculan los borradores con `preset_time` futuro | **Un impagado en borrador impide cerrar la caja**; no se arrastra ni se cancela solo. Previsto FALLA en AC-19 sin módulo propio |
| **E1 — carrera** | Sin bloqueo ni restricción de «un pedido abierto por mesa»; dos altas simultáneas con `uuid` distintos podrían crear dos borradores | Riesgo en AC-7 y AC-28 |
| **E4 — reducir unidades** | `pos.order.line.write` permite bajar `qty` de un borrador; si `order_edit_tracking` está activo deja un mensaje de chatter y `is_edited = True`; `unlink` borra la línea y deja otro mensaje y `has_deleted_line`. No hay modelo de historial estructurado; tampoco se encontró server-side «cancelado» en la impresión de cocina | **La línea original se modifica** y el historial son mensajes de texto. Previsto FALLA en AC-41, 47, 48 sin módulo propio |
| E4 — pagados | Reembolso = pedido nuevo con `is_refund`, líneas con `refunded_orderline_id` y cantidad negativa; se admite reembolso parcial (`refunded_qty`). El tope de «no reembolsar más de lo pendiente» está en un `onchange` (cliente), no en el servidor leído. Un pedido pagado no se puede volver a borrador ni borrar | **Favorable** para AC-25, 45, 59, con un tope de unidades que habría que añadir en servidor |
| Veri\*Factu POS | Al pagar se marca el pedido para el siguiente lote; un reembolso genera un registro de corrección incremental con motivo obligatorio (R1–R5); la anulación crea un registro `cancellation`; los registros encadenados no se pueden borrar ni reenviar («no soportamos actualizar registros ya registrados») | **Favorable** para rectificativas y cadena; el envío real exige certificado |
| API externa | El método que llama la interfaz es `sync_from_ui`; no hay declaración de que sea API pública estable; `create_from_ui` no existe | Integración dependiente de una interfaz interna: riesgo de ruptura al actualizar |

Archivos leídos de la rama 19.0: `point_of_sale/models/pos_order.py`, `pos_session.py`, `pos_restaurant/models/pos_order.py`, `pos_restaurant.py`, `pos_session.py`, `l10n_es_edi_verifactu_pos/models/pos_order.py`, `verifactu_document.py` y `l10n_es_edi_verifactu/models/account_move.py` (el último `verifactu_document.py` solo parcialmente). `point_of_sale/models/pos_order_line.py` no existe (404; las líneas están en `pos_order.py`).

### 6.2 Prototipo P2 (modelo de datos, ejecutado)

- **Código y resultados**: `spike_tpv01/p2_model.py`, `test_p2.py`, `resultado_p2.log` (29 tests OK).
- **Restricciones que sostienen las reglas**: índice único parcial «una cuenta abierta por visita» y «una visita abierta por mesa»; restricción única (comanda, línea); identificadores de petición únicos para cargos, cobros, anulaciones e incidencias; recibos de acciones repetidas; importes enteros en céntimos; transacciones `BEGIN IMMEDIATE`.
- **Concurrencia probada**: 6 reintentos simultáneos de una misma comanda (un cargo), 5 comandas simultáneas en una mesa (una cuenta, total exacto), 4 cobros simultáneos del último importe (uno solo), 4 envíos simultáneos tras saldar (una cuenta nueva), 5 anulaciones simultáneas de 2 unidades sobre 3 (solo una prospera, quedan 1 vigente).
- **E1 resuelto en el modelo**: la incidencia deja la visita «cerrada con incidencia» y la mesa libre; el grupo nuevo abre visita y cuenta propias; la impagada no se cierra ni se cuenta como cobrada tras cerrar la caja y reiniciar; el cobro tardío entra en la caja actual.
- **E4 resuelto en el modelo**: cantidad original intacta, cada anulación es un movimiento (usuario, motivo, unidades, importe, tipo fiscal), `vigente = original − movimientos`, devolución exacta de unidades cobradas, correcciones sobre cuenta cerrada sin reabrirla.

**Hallazgos de diseño que el primer prototipo sacó a la luz (los 2 y 3 se resuelven con las reglas provisionales B y C, ver 10):**
1. **Cierre y entrega a Odoo.** Si «operación pendiente» incluye documentos aún no confirmados por Odoo, una cuenta saldada queda en `saldada` (sin recibir cargos) mientras Odoo no responda. El resto del servicio sigue (los cargos nuevos abren otra cuenta). ¿Es aceptable que el cierre dependa de Odoo?
2. **Anular una unidad ya cobrada con la cuenta aún debiendo otras cosas.** El prototipo no devuelve dinero: el importe cobrado pasa a cubrir lo demás (saldo a favor). ¿Se devuelve siempre o se aplica como crédito?
3. **Vía T20 en una cuenta con cobros parciales.** El prototipo es conservador: si la cuenta ya tiene dinero cobrado, el camarero con permiso T20 no puede anular ni lo no cobrado; hay que decidirlo por línea o por cuenta.

**Hallazgos de diseño del primer prototipo y su resolución:** (1) el cierre de cuenta dependiente de la entrega a Odoo sigue abierto, salvo para la facturación, que ahora es independiente; (2) anular una unidad cobrada con saldo abierto: resuelto por la regla provisional B (devolución explícita vinculada al pago, o compensación solo si se pide); (3) vía T20 con cobros parciales: resuelto por la regla C (por unidades). Ver sección 10.

### 6.3 Línea base de El Guiti

`spike_tpv01/baseline_el_guiti_80_tests.log`: 80 tests OK en esta sesión. Es la línea base del sistema actual (R01–R18 incluidas). **No prueba AC-17**, porque no existe el cargo inmediato.

## 7. Matriz de aceptación AC-1 a AC-67 (AC-60 a AC-67 son las reglas provisionales A, B y C)

Estados: **PASA** (ejecutada y superada), **FALLA** (ejecutada y no superada), **BLOQUEADA** (no se puede ejecutar por falta de autorización/software), **NO EJECUTADA** (podía ejecutarse en algún entorno pero no se ha hecho). La columna «P1» es siempre BLOQUEADA: ninguna prueba se ejecutó contra Odoo. La columna de predicción por código es una hipótesis, no un resultado. «P2» es el prototipo de modelo: un PASA no significa que el sistema real lo cumpla.

**Resumen:** P1 — 0 PASA, 0 FALLA, **67 BLOQUEADA**. P2 (modelo) — **64 PASA** (45 completo, 19 parcial con el alcance anotado), 0 FALLA, 0 BLOQUEADA, **3 NO EJECUTADA** (AC-17, AC-43 y AC-49).

| AC | Escenario | P1 (Odoo) | Predicción P1 por código (no es prueba) | P2 (prototipo de modelo) | Alcance de P2 |
| --- | --- | --- | --- | --- | --- |
| AC-1 | Comanda de 3 líneas se carga al instante a la cuenta, con precio fijado | BLOQUEADA | Favorable | PASA | completo |
| AC-2 | Recoger una línea no cambia importe, cobro ni facturación | BLOQUEADA | Desconocido | PASA | parcial: facturación no modelada |
| AC-3 | Cobrar o facturar una línea aún sin preparar | BLOQUEADA | Favorable (cobrar no depende de la preparación) | PASA | parcial: solo cobro |
| AC-4 | Comandas sucesivas con la cuenta abierta: misma cuenta | BLOQUEADA | Favorable | PASA | completo |
| AC-5 | Comanda tras cobro parcial: misma cuenta, saldo pendiente | BLOQUEADA | Desconocido (Odoo POS no mantiene bien pedidos parcialmente pagados) | PASA | completo |
| AC-6 | Reintento de la misma petición: un solo cargo | BLOQUEADA | Favorable (`uuid` único en pedido y línea) | PASA | completo |
| AC-7 | Dos PDA a la vez en la misma mesa | BLOQUEADA | Riesgo (sin restricción de una cuenta abierta por mesa) | PASA | completo |
| AC-8 | Anular línea no recogida con permiso T20: ajuste, historial, resto intacto | BLOQUEADA | Requiere desarrollo | PASA | completo |
| AC-9 | Anular sin permiso: rechazo sin cambios | BLOQUEADA | Requiere desarrollo | PASA | completo |
| AC-10 | Roles sin permiso de encargado no anulan servido/cobrado | BLOQUEADA | Requiere desarrollo | PASA | completo |
| AC-11 | Cobro completo efectivo/tarjeta/mixto, sin doble cobro | BLOQUEADA | Favorable parcial | PASA | completo |
| AC-12 | Cobro dividido por líneas/importe, unidades >1, una sola vez | BLOQUEADA | Desconocido (división en sub-pedidos) | PASA | completo |
| AC-13 | Cierre de visita: cuentas cerradas y sin pendientes | BLOQUEADA | Desconocido | PASA | completo |
| AC-14 | Cambio de precio posterior no altera líneas ya enviadas | BLOQUEADA | Favorable (precio guardado, sin recálculo en servidor) | PASA | completo |
| AC-15 | Odoo caído durante un envío: comanda llega, cargo en cola, entrega única | BLOQUEADA | Requiere desarrollo (cola de salida) | PASA | parcial: en P2 el envío no depende de Odoo; no se probó el bloqueo de cobro sin confirmar |
| AC-16 | Reinicio a mitad de la cola: sin pérdidas ni duplicados | BLOQUEADA | Requiere desarrollo (cola de salida) | PASA | parcial: receptor ficticio, no cuentas reales de Odoo |
| AC-17 | Reglas R01–R18 con el cargo inmediato | BLOQUEADA | Desconocido | NO EJECUTADA | línea base 80 tests OK sin cargo; requiere implementar TPV-05 |
| AC-18 | Mesa se marcha sin pagar: cuenta abierta pendiente de resolución | BLOQUEADA | Riesgo alto | PASA | completo |
| AC-19 | Cierre de turno/caja y reinicio: la incidencia persiste, no cuenta como cobrada | BLOQUEADA | Riesgo alto (Odoo bloquea el cierre de sesión con borradores) | PASA | parcial: sin día ni estadísticas |
| AC-20 | Resolver por cobro tardío, en la caja actual | BLOQUEADA | Requiere desarrollo | PASA | completo |
| AC-21 | Resolver sin cobro autorizado, motivo, no cuenta como cobro | BLOQUEADA | Requiere desarrollo | PASA | completo |
| AC-22 | Encargado/administrador anula servido sin facturar ni cobrar | BLOQUEADA | Requiere desarrollo | PASA | completo |
| AC-23 | Anular sin motivo: rechazo sin escrituras parciales | BLOQUEADA | Requiere desarrollo | PASA | completo |
| AC-24 | Anular producto facturado: rectificativa enlazada | BLOQUEADA | Favorable (corrección incremental con motivo en Verifactu POS) | PASA | parcial: el modelo registra la rectificativa enlazada, sin documento fiscal real |
| AC-25 | Anular unidad cobrada: devolución exacta, cobro original intacto | BLOQUEADA | Favorable parcial (reembolso parcial; tope solo en cliente) | PASA | completo |
| AC-26 | Reintento de anulación/devolución: una sola operación | BLOQUEADA | Desconocido | PASA | completo |
| AC-27 | Pedir tras pagar: cuenta nueva en la misma visita | BLOQUEADA | Favorable | PASA | completo |
| AC-28 | Reintento o dos PDA tras saldar: una sola cuenta nueva | BLOQUEADA | Riesgo (sin restricción; posible duplicado por carrera) | PASA | completo |
| AC-29 | Más comandas van a la cuenta nueva | BLOQUEADA | Favorable | PASA | completo |
| AC-30 | Reintentar tras cambio de precio: precio original | BLOQUEADA | Favorable | PASA | completo |
| AC-31 | Precio vigente al confirmar, no al teclear | BLOQUEADA | Favorable (si se envía el precio explícito) | PASA | completo |
| AC-32 | Totales, IVA y división en céntimos exactos | BLOQUEADA | Riesgo (redondeo por línea y de caja) | PASA | parcial: sin documento/factura |
| AC-33 | Camarero señala incidencia: visita cerrada con incidencia, mesa libre | BLOQUEADA | Riesgo alto | PASA | completo |
| AC-34 | Grupo nuevo en la misma mesa: visita y cuenta propias, sin mezclar | BLOQUEADA | Riesgo alto (fusiona el borrador nuevo con el impagado de la mesa) | PASA | completo |
| AC-35 | Quién puede señalar; registro completo | BLOQUEADA | Requiere desarrollo | PASA | parcial: no se modela el dispositivo |
| AC-36 | Señalar con reintento o doble: una incidencia | BLOQUEADA | Requiere desarrollo | PASA | completo |
| AC-37 | Solo encargado/administrador resuelve, con motivo y auditoría | BLOQUEADA | Requiere desarrollo | PASA | completo |
| AC-38 | Cobro tardío en la caja actual, cierre automático | BLOQUEADA | Requiere desarrollo | PASA | completo |
| AC-39 | Resolución sin cobro separada de cobros | BLOQUEADA | Requiere desarrollo | PASA | completo |
| AC-40 | Permiso de encargado configurable, efecto inmediato, auditado | BLOQUEADA | Favorable (grupos de seguridad) | PASA | parcial: sin sesiones ni escritura en curso |
| AC-41 | Anular 1 de 3 unidades no recogidas | BLOQUEADA | Riesgo alto (edición destructiva de la línea) | PASA | parcial: sin pizarra ni ticket |
| AC-42 | Límites: 0, negativas, fracciones, exceso, suma > cantidad | BLOQUEADA | Riesgo (el tope solo está en el cliente) | PASA | completo |
| AC-43 | Anular todas las restantes; recoger solo las vigentes (R12–R18) | BLOQUEADA | Desconocido | NO EJECUTADA | el modelo no incluye pantallas de preparación ni las reglas R12–R18 |
| AC-44 | Encargado anula 1 de 3 unidades servidas sin facturar | BLOQUEADA | Requiere desarrollo | PASA | completo |
| AC-45 | Encargado anula 1 unidad de una línea cobrada | BLOQUEADA | Favorable parcial | PASA | completo |
| AC-46 | Anular 1 unidad facturada: rectificativa parcial | BLOQUEADA | Favorable parcial | PASA | parcial: rectificativa por 1 unidad enlazada y total rectificado ≤ facturado, sin documento fiscal real |
| AC-47 | Anulaciones parciales simultáneas y reintento | BLOQUEADA | Riesgo alto | PASA | parcial: no se probó anulación simultánea con recogida |
| AC-48 | Historial de movimientos reconstruye cantidades e importes | BLOQUEADA | Riesgo alto (solo mensajes del chatter) | PASA | completo |
| AC-49 | Anulación parcial en un ticket de barra | BLOQUEADA | No aplica | NO EJECUTADA | es de interfaz; sin ejecutar |
| AC-50 | Línea cobrada y sin recoger: T20 rechazado, solo encargado | BLOQUEADA | Requiere desarrollo | PASA | completo |
| AC-51 | IVA incluido: importe mostrado = cobrado; base + cuota = bruto | BLOQUEADA | Riesgo (redondeo) | PASA | completo |
| AC-52 | Cambio de tipo fiscal con vigencia, histórico con usuario y fecha | BLOQUEADA | Desconocido | PASA | parcial: solo la instantánea en la línea; sin vigencia futura ni historial del cambio |
| AC-53 | Producto sin tipo fiscal validado: rechazo en modo real | BLOQUEADA | Requiere desarrollo | PASA | parcial: servidor sí, PDA desactivada no probada |
| AC-54 | Varios tipos fiscales y devolución parcial con tipo original | BLOQUEADA | Desconocido | PASA | parcial: sin documento; solo cálculo y tipo guardado |
| AC-55 | Cobrar con líneas sin preparar: cuenta se cierra sola | BLOQUEADA | Favorable (el pedido pagado cambia de estado) | PASA | completo |
| AC-56 | Saldo cero con operación pendiente: saldada, luego cerrada | BLOQUEADA | Requiere desarrollo | PASA | parcial: pago sin confirmar y cola; no devoluciones o rectificativas en curso |
| AC-57 | Pedir con la anterior saldada y sin preparar: cuenta nueva; visita no se cierra | BLOQUEADA | Desconocido | PASA | completo |
| AC-58 | Dos cobros simultáneos del último importe: uno solo | BLOQUEADA | Desconocido | PASA | completo |
| AC-59 | Cuenta cerrada: sin cargos ni reapertura; solo correcciones enlazadas | BLOQUEADA | Favorable (un pedido pagado no se puede editar) | PASA | parcial: no hay operación de reabrir ni de editar |
| AC-60 | Regla A: cuenta pagada con facturación pendiente; estados independientes; sin cobros duplicados | BLOQUEADA | Requiere comprobación (facturar tras pagar anula el ticket y da de alta la factura) | PASA | completo |
| AC-61 | Regla A: solo se factura lo cobrado y una vez; idempotente | BLOQUEADA | Favorable parcial | PASA | completo |
| AC-62 | Regla B: devolución de unidad cobrada: solo encargado/administrador, vinculada al pago original | BLOQUEADA | Incompatible sin desarrollo (el reembolso se vincula a la línea, no al pago) | PASA | completo |
| AC-63 | Regla B: compensación solo explícita y sin saldo negativo | BLOQUEADA | Requiere desarrollo | PASA | completo |
| AC-64 | Regla B: devolución ≤ lo cobrado en ese pago; pago por importe exige indicar el pago | BLOQUEADA | Requiere desarrollo (tope solo en el cliente) | PASA | completo |
| AC-65 | Regla B: devolución de lo facturado genera rectificativa enlazada; factura original intacta | BLOQUEADA | Favorable (corrección incremental con motivo) | PASA | parcial: registro de rectificativa, sin documento fiscal real |
| AC-66 | Regla C: T20 en cuenta parcialmente pagada; lo cobrado exige D2; lo facturado intacto | BLOQUEADA | Compatible en parte (sub-pedidos) | PASA | completo |
| AC-67 | Regla C: sin saldos negativos; invariantes con secuencias aleatorias | BLOQUEADA | Riesgo (edición destructiva de borrador; tope en cliente) | PASA | completo para el modelo (12 secuencias × 40 operaciones) |

## 8. Costes, licencias, integración, hardware y requisitos fiscales

**Licencias y costes (estimaciones, no verificadas en la página oficial de precios).**
- Community: sin licencia (LGPL-3), autoalojada; **sin soporte de Odoo S.A.** y actualizaciones de versión a cargo nuestro; los costes reales son desarrollo, hosting y mantenimiento.
- Enterprise/en línea: precio por usuario y mes. Las fuentes de terceros consultadas dan cifras que se contradicen (aprox. 25–39 USD/usuario/mes «Standard» y 37–61 USD «Custom», que añade API externa, Studio y multiempresa) y varían por región. **Hay que consultar el precio en odoo.com para España.** Con 5 PDA, una caja y un encargado habría al menos 7 usuarios; el coste final depende del plan y de quién implante.
- Desarrollo propio (opción P2): coste de horas de TPV-05 a TPV-10 y responsabilidad fiscal del productor del sistema.

**Integración.** P1 depende de `sync_from_ui` (interfaz interna), de un módulo propio para incidencias, mesa reutilizada, historial de unidades y topes en servidor, y de una cola de salida; cada actualización de Odoo puede romperlo. P2 depende de una interfaz de documentos más pequeña (cobro, devolución, rectificativa), pero obliga a construir la pantalla de cobro, caja y división.

**Hardware.** La documentación consultada recomienda impresoras de red con ePOS (Epson TM-m30) y no admite Bluetooth; las ESC/POS por USB o red necesitan «conexión IoT», que parece de pago. La caja portamonedas no figura en la documentación consultada. En P2 la impresión y la apertura del cajón por pulso de la impresora las haríamos nosotros por red (ESC/POS, puerto 9100): **no probado con hardware**.

**Requisitos fiscales pendientes de verificar** (con el gestor, ver PLAN_TPV.md): calendario real de Veri\*Factu (BOE: 1-ene-2027 sociedades y 1-jul-2027 resto; nota de la AEAT de octubre de 2026 anuncia octubre de 2028 sin constar publicada), certificado electrónico (los servidores de pruebas de la AEAT lo exigen, de modo que probar el envío no cabe con datos totalmente ficticios), declaración de productor del sistema, TicketBAI si el domicilio fiscal es vasco, tipos de IVA por producto y método de redondeo.

## 9. Recomendación fundamentada y qué la cambiaría

**P2 (cuenta principal en El Guiti) como patrón provisional.** Razones:
1. Los dos riesgos priorizados, E1 y E4, coinciden con comportamientos de Odoo 19.0 que hay que sortear con desarrollo propio (fusión por mesa, bloqueo de cierre, edición destructiva de líneas, sin tope en servidor), mientras que en P2 se resuelven con restricciones declarativas, y se han probado con concurrencia.
2. Las reglas ya probadas de El Guiti (montaditos, pizarras, tickets de barra, T20) se conservan sin reescribirlas dentro de Odoo.
3. Idempotencia, precio fijado y permiso de encargado son aprovechables en ambos patrones, pero en P2 dependen de nuestro código y no de una interfaz interna de Odoo.

**Contra P2**: más trabajo propio (cobro, división, caja, impresión) y la cuestión fiscal sigue abierta: hay que probar si Odoo (o un sistema propio certificado) puede ser el motor de facturación. **Odoo POS completo (P1)** solo compensaría si la prueba real contradijera la lectura de código, o si se acepta pagar un módulo propio que rehaga la gestión de impagados y anulaciones dentro de Odoo.

**Qué cambiaría la recomendación:** que la instalación real de Odoo 19 muestre que E1 y E4 se resuelven con configuración; que Veri\*Factu en Community no pueda registrar documentos externos o rectificativas; que el coste de licencia/hosting de Odoo sea inaceptable; o que el aplazamiento a 2028 se confirme y permita la opción A (todo propio, con certificación propia).

## 10. Reglas provisionales A, B y C: diseño y compatibilidad con P1 y P2

Reglas provisionales de El Guiti (3 de noviembre de 2026), pendientes de ratificar:

| | Regla provisional | Efecto de diseño |
| --- | --- | --- |
| A | **Cuenta pagada con facturación pendiente**: estado independiente, sin permitir cobros duplicados | La facturación es una dimensión aparte del cobro (`sin cobrar` → `pendiente de facturar` → `parcial` → `facturada`). Una cuenta saldada y cerrada puede estar sin facturar; no admite más cobros; solo se factura lo cobrado y una sola vez |
| B | **Anulación de unidad ya cobrada**: devolución autorizada, **vinculada al pago original**; compensaciones **solo explícitas** | Tocar lo cobrado exige permiso de encargado y elegir `devolución` o `compensación`; la devolución apunta a un pago concreto y no puede superar lo cobrado en él; nunca se reutiliza dinero por defecto |
| C | **Anulación de unidades no cobradas en cuentas parcialmente pagadas**: mantener T20 cuando corresponda, **sin saldos negativos ni alterar lo ya facturado** | La vía T20 se decide por unidades, no por cuenta: vale si las unidades no están cobradas, recogidas ni facturadas y no dejan la cuenta sobrepagada |

Estas reglas resuelven los hallazgos 2 y 3 del primer prototipo (devolución frente a saldo a favor: ahora exige elección explícita; T20 en cuentas con cobros parciales: ahora por unidades). El hallazgo 1 (cierre de cuenta dependiente de la entrega a Odoo) sigue abierto salvo para la facturación, que ahora queda fuera de las operaciones pendientes.

### 10.1 Evidencia en el prototipo P2

El prototipo (`spike_tpv01/`) se amplió con facturas (`invoice`), devolución vinculada al pago, compensación explícita, rectificativas y la vía T20 por unidades. **29 tests OK, 5 ejecuciones seguidas sin fallos**; 8 son nuevos (`ReglasProvisionales`) y uno recorre 12 secuencias aleatorias de 40 operaciones comprobando tres invariantes tras cada paso: saldo ≥ 0, facturado ≤ vigente y cobradas ≤ vigentes, y devuelto ≤ cobrado por pago. Cuatro fallos introducidos a propósito (quitar la elección explícita, el tope por pago, el tope de unidades facturables y el control de sobrepago) fueron detectados. Alcance: es un modelo nuestro, no prueba nada de Odoo.

Decisiones de modelo que conviene ratificar:
1. **El cierre de cuenta no espera a la facturación** (la factura y su rectificativa quedan fuera de «operaciones pendientes»), pero sí a una devolución en curso o a un cobro sin confirmar.
2. **Pagos por importe libre frente a pagos por unidades.** Con un pago por importe no se sabe qué unidades cubre: la devolución exige indicar el pago (`payment_id`), el sobrepago se detecta por importes, y una cuenta pagada por importe solo se factura entera cuando está saldada. La facturación por líneas necesita cobros por unidades.
3. **La vía T20 se rechaza** si la anulación dejaría la cuenta sobrepagada (obliga a una devolución autorizada) o toca unidades cobradas, recogidas o facturadas.

### 10.2 Compatibilidad con P1 (Odoo)

Basada en lectura del código de Odoo 19.0; **ninguna comprobación ejecutada**.

| Regla | Veredicto P1 | Motivo |
| --- | --- | --- |
| A. Facturación independiente | **Compatible con condiciones (por verificar)** | Un pedido pagado ya no se puede editar ni borrar y no admite más pagos, lo que evita cobros duplicados. Pero facturar después de pagar, según el código de Veri\*Factu POS, **anula el registro del ticket y da de alta la factura** (documento `cancellation` más el de la factura); no se ha comprobado si se puede facturar tras cerrar la sesión de caja ni si el cierre de caja de Odoo espera a las facturas pendientes |
| B. Devolución vinculada al pago; compensación explícita | **Incompatible tal como está redactada, sin desarrollo propio** | En Odoo el reembolso es un pedido nuevo vinculado a la **línea del pedido original** (`refunded_orderline_id`), no al **pago**; sus pagos pueden ser de cualquier método y no hay tope por pago. No existe el concepto de compensación explícita. El tope de unidades reembolsables está en el cliente (`onchange`), no en el servidor leído. Habría que añadir un campo «pago original», una restricción de servidor, el permiso y la elección devolución/compensación |
| C. T20 por unidades en cuenta parcialmente pagada | **Compatible en parte** | El pago parcial en Odoo se modela dividiendo la cuenta en sub-pedidos: el sub-pedido pagado queda inmutable (no se altera lo cobrado ni lo facturado) y el resto sigue en borrador, donde se pueden anular unidades sin riesgo de saldo negativo. Pero no admite el **pago por importe libre** sobre un pedido abierto, y la edición de unidades de un borrador sigue siendo destructiva e historial por chatter (riesgo E4 ya señalado) |

### 10.3 Compatibilidad con P2 (El Guiti)

| Regla | Veredicto P2 | Motivo y condiciones |
| --- | --- | --- |
| A. Facturación independiente | **Compatible (modelo probado)** | Estado propio, idempotente por petición; sin cobros duplicados. **Por verificar con Odoo**: que reciba factura, devolución y rectificativa como documentos con referencia única, y que la factura posterior al cobro no obligue a anular y rehacer el cobro |
| B. Devolución vinculada; compensación explícita | **Compatible (modelo probado)** | Devolución con `parent_payment_id` y tope por pago; compensación solo expresa y sin saldo negativo; rectificativa enlazada a la factura original. **Por verificar**: que Odoo acepte una nota de crédito enlazada a una factura externa, y el medio de devolución |
| C. T20 por unidades con cuenta parcialmente pagada | **Compatible (modelo probado)** | Decisión por unidades con comprobación de sobrepago; invariantes verificadas con secuencias aleatorias. Limitación: depende de cobrar por unidades para decidir con precisión; con pagos por importe es más conservador |

**Incompatibilidades y tensiones detectadas**
1. **P1 × B** es la incompatibilidad más clara: exige desarrollo propio dentro de Odoo (vínculo con el pago original, tope en servidor, compensación explícita), igual que E1 y E4.
2. **P1 × A**: la facturación posterior genera anulación y alta en Veri\*Factu POS; hay que decidir si es aceptable operativa y fiscalmente.
3. **P1 × C × pago por importe libre**: el tipo de cobro «solo importe» (AC-12, «por importe») no encaja con sub-pedidos por unidades.
4. **P2 × A**: la facturación independiente implica que Odoo puede recibir la factura mucho después del cobro; hay que comprobar que su cadena de registros lo admite (por verificar).
5. **Entre las propias reglas**: B exige encargado también para lo ya servido, mientras C mantiene a T20 para lo no cobrado ni recogido; la frontera es «cobrada, recogida o facturada → D2». El comportamiento de una cuenta con cobro por importe obliga a indicar el pago en toda devolución (ver 10.1).

Ninguna de las tres reglas descarta P2. P1 queda más expuesto con B y, de nuevo, con E1/E4.

## 11. Espacio, ubicación y margen para una instalación aislada (sin instalar nada)

### 11.1 Unidades del equipo (solo lectura)

| Unidad | Tipo | Sistema | Tamaño | Libre | Uso posible |
| --- | --- | --- | --- | --- | --- |
| **C:** | Disco local NVMe PNY CS3030 500 GB | NTFS | 464,7 GB | **6,09 GB (98,7 % usado)** | **La única opción válida** |
| G: | **Google Drive** montado (virtual) | FAT32 | 464,7 GB | 5,78 GB | **Descartada**: es una unidad de nube sincronizada, FAT32 (sin permisos, límite de 4 GB por archivo), con bloqueos y latencia |
| D: | Lector óptico | — | 0 | 0 | No hay medio |
| (Reservada del sistema, sin letra) | Partición del sistema | — | 0,6 GB | 0,11 GB | No tocar |

Hay un único disco físico. El archivo de paginación ocupa 14 GB en C: y puede crecer. La hibernación no se ha podido medir (`hiberfil.sys` no consta).

### 11.2 Ubicación propuesta

**`C:\Users\Usuario\odoo-spike\`**, carpeta nueva, sin permisos de administrador, fuera del proyecto, de Laragon, del Escritorio y de cualquier carpeta sincronizada; ruta corta (Odoo tiene árboles profundos y Windows limita a 260 caracteres). Estructura:

```
odoo-spike\
  dl\         descargas (borrables tras instalar)
  src\        código de Odoo 19.0 Community
  venv\       entorno virtual de Python
  pg\         binarios de PostgreSQL portátil
  pgdata\     clúster de PostgreSQL (puerto 55432, solo 127.0.0.1)
  data\       filestore y logs de Odoo
  scripts\    arranque y parada (variables de entorno solo en esos scripts)
```
Principios: sin servicio de Windows, sin registro, sin variables de entorno globales, sin reglas de cortafuegos, PostgreSQL y Odoo solo en `127.0.0.1` (puertos 55432 y 18069), datos exclusivamente ficticios, y desinstalación borrando la carpeta (previa parada de los procesos).

### 11.3 Estimación del espacio (no medido; las cifras marcadas «verificado» vienen de una fuente)

| Concepto | Estimación | Fuente |
| --- | --- | --- |
| Descarga del código de Odoo 19.0 (tar.gz nocturno) | 0,33 GB (325 MB) | Verificado en `nightly.odoo.com` (zip: 367 MB). No se obtuvo el tamaño de la rama 19.0 de GitHub |
| Código descomprimido | 1,1 a 1,6 GB | Estimación por compresión típica; **sin medir** |
| Paquetes de Python (37 con rueda para Windows, sin dependencias transitivas) | 30 MB descargados; 0,15 a 0,3 GB instalados | Ruedas verificadas en PyPI; instalado, estimación |
| PostgreSQL 16 o 17 portátil (EDB, zip) | zip del orden de 0,3 GB y 0,5 a 1,0 GB descomprimido | **No verificado**: la página no muestra tamaños |
| Clúster vacío de PostgreSQL | ~0,04 GB | Estimación |
| Base de Odoo (contabilidad, POS, restaurante, España, sin demostración) | 0,2 a 0,5 GB por base; hasta 2 bases (P1 y P2) | Estimación |
| Filestore, logs y caché de pip | 0,1 a 0,2 GB | Estimación |
| **Total estable** | **≈ 2,2 a 4,0 GB** | |
| Pico durante la instalación (descargas + descompresión + compilación de caché) | **+0,7 a 1,0 GB → ≈ 3 a 5 GB** | |

Riesgos del tamaño: si algún paquete sin rueda exigiera compilar en Windows (**`rl-renderPM` y posiblemente `rjsmin`** figuran solo como código fuente), habría que instalar Visual Studio Build Tools, que ocupa varios GB y **no cabe** en el espacio actual. Plan: omitir `rl-renderPM` (solo para códigos de barras en informes) y no instalar `wkhtmltopdf` (solo informes PDF). `lxml-html-clean` declara un `lxml` más nuevo que el fijado por Odoo (se instalaría sin dependencias). Varias versiones fijadas de Odoo tienen avisos de seguridad publicados: la instancia solo escucharía en localhost, con datos ficticios, y se borraría al terminar.

### 11.4 Margen de seguridad

Un disco NTFS casi lleno degrada el rendimiento y deja sin sitio al archivo de paginación, a las actualizaciones de Windows y a los temporales. Propuesta: **no empezar con menos de 12 GB libres en C:** (pico máximo ≈ 5 GB + 7 GB de margen) y **conviene llegar a 15 GB**. Hoy hay 6,09 GB: **faltan al menos 6 GB, mejor 9**.

### 11.5 Dónde hay espacio (medido en solo lectura; no se ha borrado nada)

| Carpeta | Tamaño | Comentario |
| --- | --- | --- |
| `C:\Users\Usuario\Downloads` | **47,8 GB** | Archivos personales; decisión tuya |
| `AppData\Local\Google\Chrome` | **24,7 GB** | Perfil y cachés del navegador; se puede reducir desde Chrome |
| `AppData\Local\Temp` | 2,2 GB | Temporales, incluye los de esta sesión |
| `C:\laragon` | 2,3 GB | Otros proyectos; no tocar |
| `AppData\Local\npm-cache` | 1,5 GB | Contiene el Playwright de las pruebas de navegador; borrarlo obliga a volver a descargarlo |
| `AppData\Local\ms-playwright` | 0,5 GB | Chromium de las pruebas de navegador |
| `.claude` | 0,4 GB | Datos de esta herramienta |

Con vaciar una parte de Descargas o de la caché de Chrome sobra para el margen. **Lo decides tú; yo no borro ni muevo nada.**

## 12. Solicitud de autorización y siguiente paso (TPV-01b)

Para ejecutar P1 y la parte de Odoo de P2 necesito instalar software. **No he instalado nada.** Opciones:

| Opción | Qué se instalaría | Efecto sobre el equipo | Valoración |
| --- | --- | --- | --- |
| **A. Instalación aislada en una carpeta** (recomendada si se autoriza) | PostgreSQL portátil en zip (puerto 55432, sin servicio de Windows), código de Odoo 19.0 Community y un entorno virtual de Python con sus dependencias, todo en una carpeta propia (p. ej. `...\odoo-spike\`), con descarga de GitHub/PyPI | Sin servicios, sin registro, sin tocar Laragon ni el proyecto; se borra eliminando la carpeta. **Antes habría que liberar disco** (C: tiene 6,1 GB libres) | Mejor equilibrio |
| B. Docker Desktop | Docker Desktop y WSL2/Hyper-V, imágenes de Odoo y PostgreSQL | Modifica el sistema (características de Windows, posible reinicio); más espacio | No recomendada con el disco actual |
| C. Prueba gratuita en la nube de Odoo | Nada local; crear cuenta en odoo.com | Envía datos a un tercero (ficticios); edición y API distintas de Community | Poco representativa |
| D. No instalar | Nada | — | Se decide con esta evidencia; TPV-01b queda para el motor fiscal más adelante |

Pregunto expresamente: ¿autorizas la opción A en `C:\Users\Usuario\odoo-spike\` (sección 11), **una vez que haya al menos 12 GB libres en C:**? El único disco válido es C: (G: es Google Drive en FAT32 y D: un lector óptico). Hoy hay 6,09 GB: no empezaré hasta que me confirmes que has liberado espacio, y no borraré ni moveré nada yo. Con ella ejecutaría, en este orden: E1 (mesa reutilizada, cierre de caja con impagado), E4 (reducir unidades, reembolso parcial, historial), idempotencia, precios fijos y caída de conexión, y rellenaría la columna P1 de la matriz con PASA/FALLA reales; además probaría la recepción de documentos por Odoo para P2 (factura, nota de crédito, referencia única) con Veri\*Factu en modo pruebas hasta donde permita la falta de certificado.

## 13. Fuentes y límites de la evidencia

- Documentación oficial de Odoo 19.0: [Spain](https://www.odoo.com/documentation/19.0/applications/finance/fiscal_localizations/spain.html), [instalación desde fuente](https://www.odoo.com/documentation/19.0/administration/on_premise/source.html), [restaurante](https://www.odoo.com/documentation/19.0/applications/sales/point_of_sale/restaurant.html), [impresoras](https://www.odoo.com/documentation/19.0/applications/sales/point_of_sale/hardware_network/receipt_printers.html), [IoT](https://www.odoo.com/documentation/19.0/applications/general/iot.html).
- Repositorio público [odoo/odoo](https://github.com/odoo/odoo), rama 19.0 (manifiestos, `release.py`, `requirements.txt` y los modelos citados).
- Normativa: [LegalToday](https://www.legaltoday.com/actualidad-juridica/noticias-de-derecho/nueva-prorroga-verifactu-no-sera-obligatorio-hasta-2027-para-sociedades-y-otros-contribuyentes-2025-12-04/), [Garrigues](https://www.garrigues.com/es_ES/noticia/retrasa-entrada-vigor-verifactu), [TeamSystem](https://teamsystem.es/magazine/verifactu-se-aplaza-2028/) (prensa y blogs, no BOE).
- Precios: resultados de búsqueda de terceros (p. ej. [ERP Research](https://www.erpresearch.com/pricing/odoo)); contradictorios y no oficiales.
- **Límites**: las páginas oficiales y el código se leyeron mediante un agente de lectura web, cuyos resúmenes no son texto íntegro (marcado en la documentación como «resumen»); no se ejecutó ningún código de Odoo; el prototipo P2 es nuestro y valida nuestro diseño; los tests concurrentes son de proceso único con SQLite; no se midió rendimiento; no se probó hardware.
