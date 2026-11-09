# Progreso ERP

## Estado

- ERP-01: completado. Contratos y matriz inicial de permisos documentados; cierre
  con saldo resuelto explícitamente por el usuario.
- ERP-02: completado. Carpeta y base temporales propias con identidad aleatoria,
  comprobación antes de arranque y escucha loopback; opción de reanudación propia.
- ERP-03: completado. Módulo y ruta de estado exclusivos de simulación, con
  autenticación y restricción a administrador/camarero; no cambia rutas actuales.
- ERP-04: completado para el MVP. Catálogo persistente con IDs existentes y
  precios ficticios en céntimos; el reinicio no lo vuelve a sembrar. La edición
  y vigencias de carta pertenecen a la fase posterior.
- ERP-05: completado para simulación. Migración aditiva propia de cuentas y
  cargos, cuenta abierta única por visita y cargos inmutables. No valora historia.
- ERP-06: completado en simulación. Comanda y cargos se confirman juntos; el
  reintento no duplica y una recogida no modifica el cargo.
- ERP-07: completado. Consultas paginadas y detalle con saldos que incorporan
  cobros, devoluciones, correcciones y resoluciones sin cobro.
- ERP-08: completado para el MVP inicial. Interfaz separada, comprobada en
  escritorio y 390 px, con navegación básica por teclado. Revisión física pendiente.
  AMPLIADO (2026-11-06): TPV de barra como interfaz propia en `/tpv`, conectada a la
  misma aplicación (ver «Ampliación TPV»). Revisión física pendiente.
- ERP-09: completado para el MVP inicial. Mesa, productos, observaciones y
  suplementos; reintento tras respuesta perdida y recarga probado en navegador.
  AMPLIADO (2026-11-06): el TPV crea comandas, añade a visitas abiertas y cobra
  (total, parcial, mixto, por unidades) sobre el mismo núcleo que la PDA.
- ERP-10: completado para cobro íntegro simulado en efectivo o tarjeta; recibo
  idempotente, auditoría, saldo cero y cuenta sucesora en la misma visita.
- ERP-11: completado para simulación. Cobros parciales, efectivo/tarjeta y por
  unidades, con topes y asignaciones persistentes. Una cuenta usa un solo modo
  de asignación: importe libre o unidades.
- ERP-12: completado para simulación. T20 ajusta cargos sin sobrepago;
  devoluciones enlazadas al pago y correcciones de unidades servidas conservan
  movimientos y auditoría. El usuario confirmó rechazar devolución parcial de
  línea pendiente hasta que se recoja.
- ERP-13: completado para simulación. Incidencia autorizada libera la mesa sin
  perder la deuda; admite cobro tardío y resolución sin cobro diferenciada.
- ERP-14: completado para simulación. El cierre ordinario exige cuenta resuelta
  y preparación terminada; los cobros y devoluciones nuevos registran el turno
  simulado abierto. La caja completa queda para una fase posterior.
- ERP-15: completado para simulación. Panel con cargos, cobros brutos,
  devoluciones, impagos y resoluciones; filtros, paginación e historial de cuentas
  y auditoría. Índices añadidos para consultas económicas.
- ERP-16: completado para el MVP simulado. Aceptación integrada, recuperación,
  restauración y regresiones automatizadas comprobadas. Pendiente la validación
  física y cualquier autorización para servicio real, fuera de este alcance.
  AMPLIADO (2026-11-06): pruebas de integración del circuito PDA/TPV → KDS →
  cuenta → cobro → ERP (`tests/test_tpv_integration.py`, `tests/browser_tpv.js`).

## Ampliación TPV (ERP-08, ERP-09, ERP-16)

Seis interfaces, una sola aplicación Flask + SQLite: PDA, TPV de barra (`/tpv`),
KDS cocina, KDS montaditos, KDS barra (`/?view=...`) y ERP (`/erp`).

- **Núcleo único.** El TPV no tiene pedidos propios: comanda con `/api/order`
  (visitas, versión de mesa, idempotencia, reglas de preparación y de montaditos),
  anula con `/api/cancel`, cierra con `/api/close-table` y cobra con las rutas de
  cuenta de `/api/erp`. PDA y KDS no se han modificado.
- **Consultas nuevas (solo lectura, admin/camarero):** `GET /api/erp/tables`
  (35 mesas: estado, pendiente por estación, saldo, deuda, versión),
  `GET /api/erp/tables/<n>` (comandas, líneas, notas, estados, cuenta) y
  `GET /api/erp/live` (panel ERP: pendiente por estación, cobros netos por método).
- **Deuda.** Con saldo pendiente `/api/close-table` responde 409 (`debt_pending`)
  para PDA y TPV. La liberación por impago (`/incident`) pasa a exigir permiso de
  encargado o administrador, motivo y auditoría; el TPV no la ofrece. Esto sustituye
  la decisión anterior de que cualquier camarero pudiera señalar un impago.
- **Auditoría.** Las acciones del TPV y del ERP llevan `client` en el evento
  (cabecera `X-Client`); la PDA no cambia y no lo envía.
- **Actualización entre dispositivos.** El TPV consulta `revision` cada 2,5 s y
  recarga mesas y detalle cuando otro dispositivo cambia algo.
- **Pruebas:** 8 de integración HTTP con sesiones reales (circuito completo,
  mismo `request_id` desde PDA/TPV, deuda y liberación, permiso de encargado,
  refresco, visita cambiada, anulación, límites) y 1 de navegador. Batería completa:
  142 pruebas Python y todos los tests de navegador correctos.
- **Límites:** devoluciones, anulación de unidades servidas y resolución sin
  cobro siguen solo en el ERP (permiso de encargado). Sin impresión ni fiscalidad;
  cobros simulados. Revisión en dispositivos físicos pendiente.

## Carta editable e impresión (2026-11-06)

- Carta real del proyecto en la simulación. «Pulpo al horno» sale por barra.
- ERP › Carta: crear, editar, retirar y reactivar productos (nombre, categoría,
  estación, precio, IVA, orden) y suplementos. Lo pueden hacer encargados y
  administración, con idempotencia y auditoría (valor anterior y nuevo). PDA, TPV y
  KDS leen la carta activa de la base. Los cargos registrados conservan su precio.
- ERP › Impresoras: impresoras ESC/POS de red (solo IP local, puerto 9100) y una
  impresora virtual para la demo. Pre-cuenta desde PDA («🖨 Imprimir ticket», en la
  pestaña Mesa), desde TPV («Pre-cuenta») y reimpresión desde el ERP. Comandas
  impresas opcionales para cocina y barra; montaditos sigue con su pantalla y su regla de marcha.
- La pre-cuenta no es factura: no hay cumplimiento de Verifactu ni de la Ley Antifraude.
- Migración ERP 13. Una simulación con la carta editada se puede reanudar; las
  antiguas con carta sintética se rechazan sin migrarlas.
- Pruebas: `tests/test_erp_menu_print.py` (14, con una impresora ESC/POS falsa por
  TCP) y `tests/browser_carta_print.js`. Referencia funcional en `REFERENCIA_TPV.md`.

## Barra dividida: bebidas y tapas (2026-11-06)

- La estación sigue siendo `barra` (rol, permisos, tickets, historial y la pantalla
  `/?view=barra` no cambian). Cada producto de barra tiene un **destino**:
  `bebidas` (Bebidas, Cafés y copas) o `tapas` (Entrantes y tapas, Ensaladas,
  Pulpo al horno). Se cambia en ERP › Carta («Se prepara en»).
- El servidor fija el destino de cada línea dentro de la transacción de la comanda,
  así que PDA y TPV no cambian. Los cambios de carta solo afectan a comandas nuevas.
- Dos tablets independientes: `/kds/bebidas` y `/kds/tapas`, pensadas para Android de
  10–11" (en horizontal y en vertical). Tickets por mesa con tiempo de espera y color, recogida por
  línea o ticket completo, deshacer de 120 s, aviso sonoro opcional, pantalla
  completa, pantalla siempre encendida si el navegador lo permite y reintento sin
  duplicar al reconectar.
- `pick-ticket` admite `destination`: cada tablet solo recoge sus líneas. Sin destino
  recoge el ticket completo, como hacía la barra clásica. Solo existe en simulación ERP.
- Cocina y montaditos (incluida la regla de marcha) sin cambios.
- Migración ERP 14. TPV y panel muestran pendiente de barra por destino.
- Táctil: TPV y ERP con objetivos de 48 px o más en pantallas táctiles (`pointer: coarse`).
- Pruebas: `tests/test_bar_destinations.py` (10: rutas, tablets, carrera entre dos
  tablets, respuesta perdida, 12 pedidos simultáneos + duplicados, cambios de
  destino/estación, reinicio real del servidor, reglas de cocina/montaditos, app
  clásica), `tests/browser_kds_tablets.js` y `tests/browser_touch.js`.

## Rediseño PDA y TPV con organización tipo comandero (2026-11-06)

Referencia funcional: capturas de un comandero y un TPV comerciales aportadas por el
usuario. No se copia código, imágenes, iconos ni marca: iconos emoji y colores propios.

- **Comandero nuevo `/pda`** (móvil 360–430 px):
  - **Mesas:** plano por zonas (Salón y Terraza), con estados por color y aviso de borrador.
  - **Familias y productos:** cuadrícula con icono, cantidad rápida (1–6), hoja con
    cantidad, suplementos y notas rápidas, y una línea con el último producto añadido.
  - **Ticket actual:** borrador separado de lo confirmado y agrupado por comanda, con
    estado de preparación, anulación autorizada con motivo y botón de envío fijo.
  - **Cobro:** pendiente, teclado numérico, entregado y cambio, importes rápidos,
    efectivo o tarjeta, dividir entre N, pre-cuenta y cierre.
  - La cabecera fija muestra la mesa, el importe y el estado.
  - La PDA clásica `/?view=pda` no cambia: es la del modo real sin ERP.
- **TPV `/tpv` rehecho:**
  - Izquierda: ticket (Ud, Producto, Precio, Total), total, Imprimir, Cobrar en efectivo,
    Borrar línea, Añadir nota y teclado con Can, CLR y ⌫, Efectivo y Tarjeta.
  - Centro: familias arriba y productos abajo, con flechas de página.
  - Derecha: Cambiar mesa (plano), Tickets abiertos, Enviar comanda, Dividir ticket,
    Pagos (mixto y por unidades), Cerrar mesa, ERP y Cerrar sesión.
  - Teclado: un número seguido de un producto lo añade en esa cantidad; seguido de
    Efectivo es el importe entregado, y el TPV calcula el cambio.
- **Núcleo común `pos_ui/core.js`:**
  - Borradores por mesa guardados en el dispositivo.
  - Envío y cobro idempotentes: se reintentan con el mismo identificador.
  - Usa las mismas rutas del servidor que antes.
- **Backend (migración ERP 15):**
  - Plano de sala editable en ERP › Plano de sala (arrastrar, zona, etiqueta, forma
    y tamaño; solo encargado o administración).
  - Familias con icono y color en ERP › Carta.
  - **Permiso de cobro:** cobran administración, encargados y los camareros a los que
    administración se lo conceda en Auditoría y permisos. Esto sustituye la regla
    anterior de que cualquier camarero podía cobrar. Los importes y las reglas de cobro no cambian.
- **Sin cambios:** cierre bloqueado con deuda, liberación por impago solo desde el ERP,
  precios históricos, auditoría, cocina, montaditos y las dos tablets de barra.
- **Fuera de alcance:** descuentos, cambio de precio en el TPV, propina y abrir cajón.
  No forman parte de los flujos económicos confirmados.
- **Pruebas:** `tests/test_pos_backend.py` (6). Navegador: `browser_pda_pos`,
  `browser_pda_offline`, `browser_tpv`, `browser_erp_floor` y `browser_touch`.

## Mesas dinámicas (2026-11-06)

- **Configuración inicial** de 34 mesas: Salón pequeño P1–P7, Salón grande G1–G18 y
  Terraza T1–T9. No es un máximo: con ERP las mesas pueden numerarse hasta 9999.
- **Alta desde PDA, TPV o ERP** («＋ Mesa»):
  - se asigna el número libre más bajo y se sugiere la siguiente etiqueta de la zona
    (G19, T10…);
  - se pueden crear zonas nuevas;
  - no se admiten etiquetas activas duplicadas;
  - es idempotente y queda en auditoría.
- **Retirada desde PDA o TPV** («Gestionar» › «Retirar»):
  - solo mesas libres, sin visita abierta ni deuda pendiente. La interfaz tampoco
    ofrece retirar una mesa con borrador sin enviar;
  - la mesa queda inactiva y conserva visitas, comandas, cuentas y pagos;
  - su número no se reasigna nunca;
  - se recupera desde ERP › Plano de sala (encargado o administración).
- **PDA y TPV** muestran las tres zonas en lista, con estado, importe, preparación y
  borrador. El plano es una vista opcional: las mesas sin posición se colocan en rejilla.
- **Pantallas y tickets:** las pantallas clásicas, las tablets de barra y los tickets
  impresos muestran la etiqueta (G7, T3…). Sin ERP no cambia nada (mesas 1–35).
- **Migración ERP 16:**
  - amplía la restricción de `table_sessions` de 1–35 a 1–9999 rehaciendo la tabla
    con el procedimiento de SQLite: mismos id, mismas visitas y comprobación de
    claves foráneas;
  - las mesas con actividad conservan número, zona, etiqueta y posición; la
    configuración nueva ocupa los números libres y no duplica etiquetas existentes.
- **Pruebas:** `tests/test_dynamic_tables.py` (8: configuración, alta desde PDA y TPV,
  duplicados, idempotencia, altas concurrentes, retirada, deuda, persistencia tras
  reinicio, migración con actividad y la aplicación clásica sin cambios) y
  `tests/browser_tables_dynamic.js` (PDA y TPV en dos dispositivos y recuperación en ERP).

## Archivos de esta fase

- `ERP_CONTRATOS.md`: contratos y decisión pendiente.
- `ERP_PROGRESS.md`: estado y próximos pasos.
- `erp_simulation.py`, `tests/test_erp_simulation.py`: aislamiento y pruebas.
- `erp.py`, `server.py`, `run_demo.py`: registro y protección de rutas ERP.
- `erp_catalog.py`: nombres y categorías sintéticos para simulación; el
  catálogo de la aplicación normal y sus interfaces conservan sus contratos.
- `tests/test_erp_charges.py`: integridad transaccional y concurrencia.
- `erp_ui/` y `run_erp_demo.py`: interfaz propia y arranque local temporal.
- `tests/browser_erp.js`: flujo móvil y recuperación de envío en navegador.
- `tests/test_erp_permissions.py`: permisos autenticados de camarero y cocina.
- `ERP_SIMULACION.md`: arranque, conservación opcional y límites de la demo.
- `tpv_ui/`, `tests/test_tpv_integration.py`, `tests/browser_tpv.js`: TPV de barra y su integración.

## Evidencia

Auditoría previa: 74 pruebas seleccionadas del núcleo, 29 del modelo TPV y dos
pruebas de lógica cliente superadas con datos de prueba. No prueba dispositivos
físicos ni el ERP integrado. Estado Git inicial con cambios previos conservados.
ERP-02/03: seis pruebas de aislamiento/rutas y cinco de demo local superadas.
ERP-04: siete pruebas de aislamiento y catálogo superadas, incluido reinicio.
ERP-05: ocho pruebas superadas; migración repetida y restricción de cuenta única.
ERP-06: tres pruebas HTTP superadas: reintento concurrente, precio fijo, recogida
y fallo inyectado con rollback total. El fallo simulado genera un log esperado.
ERP-07: detalle y lista concilian con el cargo en las pruebas HTTP de ERP-06.
ERP-08/09: sintaxis JavaScript comprobada; navegador abrió el panel y envió una
comanda con suplemento y confirmó el importe. Una respuesta perdida simulada,
seguida de recarga y reintento, conservó un solo cargo nuevo. Cinco pruebas HTTP
de cargos y ocho de aislamiento correctas. `browser_erp.js`, `browser_pda_cards.js`
y `browser_t22.js` pasan; este último cubre las tres pantallas y 28 envíos.
ERP-10: ocho pruebas de integración de cargos/cobros, con pagos finales concurrentes,
reintento, saldo y cuenta sucesora; navegador prueba respuesta perdida de cobro.
ERP-11: diez pruebas de integración y navegador: cobro por dos unidades, dividido
en efectivo/tarjeta, con respuesta perdida y reintento; límites de saldo comprobados.
ERP-12 parcial: 17 pruebas de integración, permisos y navegador correctos;
devoluciones concurrentes no superan las unidades pagadas. T20 original: ocho
pruebas correctas tras extraer la transición operativa.
ERP-13: veinte pruebas de integración; impago persiste tras reinicio, mesa se
reutiliza con otra visita, cobro tardío y resolución sin cobro sin crear pago.
Navegador comprueba registro de incidencia y saldo pendiente.
ERP-14: 21 pruebas de integración; cierre bloqueado por deuda y por preparación,
cerrado cuando ambas están resueltas y cobro vinculado al turno simulado.
ERP-15: resúmenes concilian con devoluciones y resoluciones sin cobro, incluyendo
más de 100 cuentas; navegador comprueba filtro de impagos y auditoría.
ERP-16: copia y restauración comprobadas con movimientos ERP y revocación de
sesiones; opción `--keep`/`--resume` probada reabriendo en otro proceso una
simulación propia. La demo normal sigue siendo temporal y descartable.
La batería de regresión sin el puente descartado pasó 125 pruebas. Tras la última
corrección de devolución se repitieron 37 pruebas ERP, todas correctas; navegador
con carta sintética superó el recorrido integral.
La carta de simulación se cambió a nombres sintéticos tras detectar que la carta
del proyecto contiene nombres reales. Se rechaza reabrir simulaciones antiguas
que no tengan la carta sintética actual, sin modificar su base.
Los fallos inyectados durante cobro y devolución revierten movimientos y recibos;
el mismo cobro reintentado tras reiniciar devuelve el recibo anterior.
Cinco terminales simultáneos añadieron cargos distintos a la misma cuenta sin
pérdidas. La demo actualizada está en localhost:8877; la demo anterior de 8876
se conserva para no borrar las pruebas que el usuario pudiera haber realizado.
Revisión de permisos E2/E3: cualquier camarero puede señalar un impago; el
permiso de encargado se asigna/revoca por administración, con auditoría y efecto
en servidor inmediato. Resolución y devolución exigen encargado o administrador.

## Decisiones y problemas

El usuario confirmó bloquear el cierre ordinario con saldo y gestionar impagos
desde ERP con autorización y auditoría.
Reglas fiscales y A/B/C del modelo siguen provisionales.
Una devolución parcial de línea pendiente se rechaza hasta que sea recogida,
por decisión explícita del usuario.

## Próximo paso

Mantener la demo y atender observaciones. Después del MVP quedan carta editable,
caja completa, reservas, personal, inventario, proveedores y facturación fiscal.

## Ampliación integral (2026-11-09)

Migraciones ERP 17–20 (aditivas, con guardas de «ya aplicada»). Detalle en `IVA_Y_PRECIOS.md`, `PEDIDOS_PARA_LLEVAR.md`, `IMPRESION_BARRA.md`, `RESERVAS_Y_AGENDA.md`, `RECORDATORIOS_RESERVAS.md` y `ACCESO_MOVIL_Y_REMOTO.md`.

| Módulo | Estado | Dónde |
| --- | --- | --- |
| PDA / TPV | Ya existían (comandero, TPV de 3 zonas, KDS). Añadidos: botón *Para llevar*, número de mesa elegible al crear mesa, etiqueta «PEDIDO PARA LLEVAR» en KDS y pantallas clásicas | `pos_ui/takeaway.js`, `pda.js`, `tpv.js`, `kds.js`, `index.html` |
| Mesas dinámicas | Ya hechas (34 iniciales, alta/retirada/plano). Añadido: lista de números libres y elección de número; 9000–9999 reservado a pedidos para llevar | `erp_tables.py` |
| Carta, precios, IVA | Tipos propuestos (pendientes de validar), IVA para llevar, base/cuota, historial de cambios, importación CSV verificada, resumen de IVA. **Precios reales NO cargados** | `erp_vat.py` |
| Pedidos para llevar | Programación en servidor a 15 min, aviso si es inmediato, reparto por puestos, modificar/cancelar con permisos, no recogido, **cobro solo al recoger** | `erp_takeaway.py`, `erp_jobs.py`, `transport.py` |
| Impresión de barra | 2 impresoras virtuales (inactivas), ticket con mesa grande / pedido para llevar, cola persistente, reintentos seguros, estado incierto, reimpresión controlada | `erp_printq.py`, `printing.py` |
| Reservas | Franjas V 20:30, S 13:00 y 20:30 (cap. 10 configurable), estados, historial, día/semana/próximas/por confirmar | `erp_crm.py` |
| Recordatorios | Bandeja persistente, sin duplicados, consentimiento, simulador; **sin proveedor real** | `erp_crm.py` |
| Agenda de clientes | Búsqueda, sin duplicados, visitas/ausencias derivadas, consentimientos, anonimización, retención | `erp_crm.py` |
| ERP móvil | Páginas nuevas responsive (390 px); modo `--lan` con login y redes privadas; diseño VPN documentado | `erp_ui/erp_ops.*`, `security.py`, `run_erp_demo.py` |

### Pruebas (2026-11-09)

- Python: **257 pruebas OK** (180 previas + 77 nuevas), `-W error::ResourceWarning`. Nuevas: `test_takeaway` (24), `test_vat_prices` (8), `test_printq` (13), `test_crm` (24), `test_lan_security` (8).
- Navegador (Chromium real): **22 de 22 PASS**, incluido `browser_ampliacion.js` (ERP a 390 px, PDA y TPV, pantallas de preparación, cobro en recogida).
- Cubren: concurrencia (activaciones simultáneas, creaciones, doble cobro desde 4 dispositivos, 16 reservas a una franja de 10), mesas dinámicas, precios/IVA, activación a los 15 min con reloj simulado, reinicio del servidor, cobro solo en recogida, impresión virtual, fallos de impresora, reservas y recordatorios, permisos y seguridad, acceso móvil.
- No probado: dispositivos físicos (Android real, impresoras, tablets), HTTPS, VPN, proveedores de mensajería.

### Decisiones de negocio/legales aplicadas (revisar)

1. IVA: 10 % hostelería y comida para llevar; 21 % alcohol para llevar; 10 productos con DUDA (agua, refrescos sin alcohol, cafés para llevar). Todo `pending`. Fuentes: blogs de gestorías, no AEAT.
2. Cargos de un pedido para llevar a precio vigente al activarse, no al crear.
3. Cobro de un pedido para llevar: único y completo en la entrega; sin pagos parciales ni mixtos.
4. Un pedido o reserva con teléfono crea ficha de cliente (ejecución del servicio); los mensajes exigen consentimiento aparte.
5. Teléfonos enmascarados para quien no tenga el permiso «reservas»; anonimización irreversible solo por encargado.
6. Cancelar un pedido con producto ya preparado exige encargado y registra la merma como corrección (sin cobro).
7. Un envío de ticket cortado tras conectar se considera **incierto** y nunca se reenvía solo.

### Pendiente

- Precios reales y validación fiscal de IVA (gestoría); sin eso no puede usarse en servicio real.
- Impresoras reales (IP fijas, códigos, corte), WhatsApp/SMS (proveedor, plantilla, webhook seguro), VPN y HTTPS interno.
- Revisión en Android real y en el TPV táctil; formación del personal.
- Aviso de «urgente» sonoro en KDS; en las pantallas solo hay texto y ⚠.
- Cobro mixto/parcial en recogida y fijar precio al reservar, si el negocio lo pide.
- Verifactu / factura: fuera de alcance.

## Revisión final y correcciones (2026-11-09)

Migración ERP 21. Detalle en `PEDIDOS_PARA_LLEVAR.md`, `RESERVAS_Y_AGENDA.md` e `IVA_Y_PRECIOS.md`.

1. **Pedidos para llevar**
   - Precio unitario, IVA para llevar (y si estaba verificado) y suplementos se **congelan al confirmar** (`erp_takeaway_lines.frozen`). La activación y el cobro usan esos valores: cambios de carta, IVA o suplementos, o retirar el producto, entre la confirmación y la activación no alteran el pedido. Modificar los productos del pedido programado lo confirma de nuevo; mover la hora, no. Productos añadidos tras la activación, a precio vigente.
   - Cobro único y completo solo en la recogida; activación automática y reparto por estaciones sin cambios.
   - **Avisos de activación**: banner por puesto (cocina, montaditos, barra bebidas/tapas, PDA/TPV/ERP) con acuse guardado en servidor (`erp_takeaway_acks`) y sonido configurable (sí/no, 0–10 pitidos, silenciable por dispositivo). Se calculan desde el estado, no desde eventos; el sonido se limita por pedido y dispositivo, así que recargar o reconectar no duplica el banner ni el pitido. `pos_ui/alerts.js`.
2. **Agenda**: un teléfono en un pedido o reserva **ya no crea ficha**. La ficha se crea solo con «Guardar en la agenda» (permiso de reservas y teléfono), al registrar el consentimiento de mensajes en una reserva, o desde Clientes; o se asocia una existente. Los datos de pedidos/reservas sin ficha se borran a los 30 días de cerrarse (ajustable; los pedidos con deuda y las reservas futuras no se tocan). Protecciones y permisos sin cambios.
3. **IVA**: todos los tipos siguen `PROPUESTO (sin validar)` y los precios `SIMULADO`; la carta del ERP lo muestra junto a cada producto. Cada cargo guarda si su tipo estaba verificado, así que el histórico no se reescribe al verificar. Nuevo listado exportable para la gestoría: `ERP › IVA y precios › Listado para la gestoría (CSV)`. No se ha aplicado ningún cambio fiscal definitivo.

### Pruebas

- Python: **275 pruebas OK** (`-W error::ResourceWarning`), incluidas 18 nuevas en `tests/test_correcciones.py` (precio congelado, IVA histórico, listado gestoría, avisos y acuses, fichas y consentimiento, borrado de datos sin ficha) y `test_crm.py` actualizado a las reglas nuevas.
- Navegador (Chromium real): **23 de 23 PASS**, incluido `browser_alertas.js` (banner por puesto, un solo pitido, sin repetición tras recargar ni reconectar, acuse por puesto, sonido desactivado).
- No probado: sonido en altavoces reales (se cuenta el pitido en el navegador), dispositivos Android/TPV físicos.

### Pendiente

- Los de antes: precios reales y validación fiscal con la gestoría, impresoras reales, proveedor de mensajería, VPN/HTTPS, revisión en dispositivos físicos.
- Probar el sonido en la tablet y en el móvil reales (los navegadores exigen un primer toque para activar el audio).
- Decidir si las líneas de pedidos anteriores a esta versión (sin congelar) deben migrarse; no existen en datos reales.

## Mejoras visuales y navegación PDA (2026-11-09)

Solo interfaz: sin cambios en reglas de negocio, cobros, IVA, reservas ni preparación (el servidor no se ha tocado). Capturas antes/después en `capturas_demo/index.html`.

- **PDA · pestañas Mesas | 🥡 Para llevar** dentro de la misma pantalla (`pos_ui/pda.js`, `pos_ui/takeaway.js`): lista por hora de recogida con código, hora, importe y estado; «＋ Nuevo pedido» destacado; filtros Activos / Entregados / Cancelados; detalle con modificar, añadir, cancelar, no recogido y cobrar y entregar según estado y permisos; estados con color e icono; vuelta a Mesas con un toque; el borrador de cada mesa y el del pedido en curso se conservan (también tras recargar). No se muestran los números internos 9000–9999. El TPV usa el mismo módulo en un panel superpuesto.
- **Aviso de pedido activado** (`pos_ui/alerts.js`): de banner flotante a franja compacta en el flujo de la página (48–56 px), con 🔔 y «Entendido» siempre a la vista; las barras fijas de PDA, TPV, KDS y ERP se desplazan lo que mide (`--tk-h`); con varios avisos, el más antiguo y «+N». Sonido configurable, acuse por puesto y prevención de duplicados sin cambios.
- **ERP · IVA y precios (móvil)**: las columnas del CSV se parten en líneas, enlaces como botones, sin recortes. **ERP · Carta (móvil)**: Buscar, Categoría y «+ Nuevo producto» en columna a todo el ancho.
- **Reservas**: fecha en español completa, «Viernes, 13 de noviembre de 2026 · 20:30» (corta «vie, 13/11/2026» en franjas y listados).
- **Tablet de bebidas**: cabecera de pedido para llevar de 3 filas (≈117 px): PARA LLEVAR, código, nombre y hora de recogida grandes.

### Pruebas

- Navegador (Chromium real): nuevo `tests/browser_visual.js` (navegación Mesas ↔ Para llevar, orden por hora, estados, borradores de mesa y de pedido tras recargar, ausencia de ids 9000–9999, aviso compacto con clics reales sobre menús, cabeceras y «Entendido» en PDA/ERP a 390×844, TPV 1280×800 y cocina/montaditos/barra/tablets a 1280×800, 1024×768, 1920×1080 y 800×1280, comprobación de elementos cortados y desplazamiento horizontal, controles de la carta, fecha de reservas y cabecera de la tablet). `browser_ampliacion.js` y `browser_alertas.js` adaptados a la nueva navegación.
- Resultados finales en la sección siguiente de esta misma entrega.

### Resultados (2026-11-09, tras las mejoras visuales)

- Python: **275 pruebas OK** (`-W error::ResourceWarning`).
- Navegador (Chromium real): **24 de 24 PASS**, incluido el nuevo `browser_visual.js`.
- Capturas: `capturas_demo/antes/` (conservadas) y `capturas_demo/despues/`; comparación en `capturas_demo/index.html`.
- Pendiente: probar sonido y táctil en Android y TPV reales; la navegación horizontal del menú del ERP en móvil recorta etiquetas largas («Mensajes y cola») pero se desplaza (no es un fallo nuevo).

## Facturación, caja y registro encadenado (2026-11-09)

Simulación sin validez fiscal; Verifactu/AEAT **no** se implementa (decisión del propietario) y los tipos de IVA siguen siendo una propuesta pendiente de verificar. Detalle, rutas y comparación con un TPV tipo Ágora en `FACTURACION_Y_CAJA.md`.

- Nuevo `erp_fiscal.py` (migración ERP v22): tickets, facturas con NIF/CIF validado, rectificativas totales, series `T/F/R-AAAA-00001` sin huecos, libro CSV para la gestoría, resumen por tipo de IVA, movimientos de caja, informe X, cierre Z con arqueo y registro SHA-256 encadenado e inmutable (`/fiscal/verify`).
- Pantallas ERP «Facturas» y «Caja y cierres» (`erp_ui/erp_ops.js`), aptas para móvil.
- No se tocan cobros, devoluciones, IVA de la carta, reservas ni preparación.

### Resultados
- Python: **297 pruebas OK** (22 nuevas en `tests/test_fiscal.py`).
- Navegador: todos PASS, incluido el nuevo `tests/browser_fiscal.js` (390×844 y 1280×800, sin desbordes).

### Pendiente
- Descuentos/invitaciones, propinas, abono parcial, factura por email/PDF, series configurables, informes por producto/camarero: requieren decisión de negocio.
- Contrastar la lista de funciones con la documentación o una demo real de Ágora (no pude leer su manual).
- Validar IVA y numeración con la gestoría.
