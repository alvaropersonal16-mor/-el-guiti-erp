# PLAN_TPV — de pizarra digital a TPV integral (borrador para decidir)

Fecha: 3 de noviembre de 2026. Es un análisis y un plan; **no hay nada implementado ni migrado**. No hay conexión con Ágora ni datos reales. Lo que no está verificado se marca como tal.

## 1. Alcance deseado

Sustituir progresivamente Ágora: comandas, mesas y cobros; efectivo, tarjeta y mixtos; división de cuentas y tickets; apertura, cierre y arqueo de caja; productos, precios, impuestos, trabajadores y estadísticas; impresoras térmicas y cajón; facturación conforme a la normativa española. Hoy la aplicación cubre solo la parte de **preparación** (PDA, cocina, montaditos, barra) y no sabe nada de dinero.

## 2. Qué cambia al añadir cobro

| Cuestión | Hoy | Con TPV |
| --- | --- | --- |
| Dinero | No existe | Importes en céntimos enteros, impuestos por línea, redondeo definido, nunca decimales flotantes |
| Registros | Se pueden recoger, deshacer y anular líneas; hay auditoría | Los registros de facturación deben ser **inalterables**: se corrigen con rectificativas/anulaciones, nunca editando |
| Productos | `catalog.py` en código, estación fija | Tabla de productos editable (nombre, precio, IVA, categoría, puesto) con versionado de precios |
| Base de datos | SQLite, un servidor, bloqueo global | Válida para un bar con 5 PDA, pero caja/facturación exigen copias verificadas, numeración sin huecos y restauración probada |
| Responsabilidad | Prototipo interno | Quien produce el software de facturación responde ante la AEAT (declaración responsable del productor) |

### Normativa española (hay que validarla con el gestor/asesor del bar)

- Ley 11/2021 (antifraude), **Real Decreto 1007/2023** (Reglamento de sistemas informáticos de facturación, SIF) y Orden HAC/1177/2024: el software de facturación debe garantizar integridad, conservación, accesibilidad, trazabilidad e inalterabilidad, con registro de facturación y de eventos, huella encadenada y QR. Puede operar en modalidad **Veri\*Factu** (envío a la AEAT) o no verificable (con firma y registro de eventos).
- Plazos: el Real Decreto-ley 15/2025 (BOE 3-dic-2025) los fijó en 1-ene-2027 para sociedades del Impuesto sobre Sociedades y 1-jul-2027 para el resto (una comunidad de bienes tributa por IRPF de los comuneros, probablemente «el resto»). **Una nota de la AEAT de octubre de 2026 anuncia un nuevo aplazamiento a octubre de 2028 que, según las fuentes consultadas, aún no estaba publicado en el BOE.** Debe confirmarse en el BOE y con el gestor; no se debe decidir solo por la fecha, porque también obliga a **no usar** un programa que permita alterar registros.
- Factura simplificada (ticket) y completa, series y numeración correlativa, IVA y desglose según el tipo aplicable (el tipo de cada producto lo confirma el asesor; no se asume aquí).
- **TicketBAI** (País Vasco, Navarra tiene su régimen propio): aplica solo si el domicilio fiscal está allí. Pendiente de confirmar dónde tributa «Guiti Hijos C.B.».
- Fuentes consultadas hoy (blogs y prensa, no BOE): [LegalToday](https://www.legaltoday.com/actualidad-juridica/noticias-de-derecho/nueva-prorroga-verifactu-no-sera-obligatorio-hasta-2027-para-sociedades-y-otros-contribuyentes-2025-12-04/), [Garrigues](https://www.garrigues.com/es_ES/noticia/retrasa-entrada-vigor-verifactu), [TeamSystem](https://teamsystem.es/magazine/verifactu-se-aplaza-2028/).

## 3. ¿Odoo o desarrollo propio?

Opciones:
- **A. Todo propio** sobre esta aplicación.
- **B. Todo Odoo** (PDA, pantallas y cobro en Odoo POS Restaurante), abandonando nuestra aplicación.
- **C. Híbrido**: Odoo (o equivalente certificado) para cobro, caja, facturación, catálogo y estadísticas; nuestra aplicación sigue siendo la capa de **preparación** (PDA, cocina, montaditos, barra).

| Criterio | A. Propio | B. Todo Odoo | C. Híbrido |
| --- | --- | --- | --- |
| Cumplimiento fiscal (SIF/Veri\*Factu) | Lo construimos y certificamos nosotros: mayor riesgo y responsabilidad | Odoo documenta módulos Veri\*Factu y POS para España; **no está verificado si son Community o solo Enterprise ni su versión** | Fiscal delegado a Odoo, igual que B |
| Reglas propias (montaditos esperan a cocina, pizarra fija, barra por tickets) | Ya existen y están probadas | Hay que reescribirlas como módulo/extensión de Odoo y mantenerla en cada actualización | Se conservan tal cual |
| Pantallas de preparación | Hechas | POS Restaurante tiene impresoras/pantallas de preparación por categoría, pero la pizarra por producto y la regla de espera no (**a verificar**) | Hechas |
| Cobro, división, caja, arqueo, estadísticas, trabajadores, productos | Todo por construir (meses) | Incluidos | Incluidos |
| Impresión y cajón | Por construir (ESC/POS por red) | Odoo lo soporta con su hardware o impresoras ESC/POS; el modo exacto en Community **a verificar** | Odoo en cobro; ESC/POS propio en barra/cocina si se quisiera |
| Coste y operación | Sin licencias; coste de desarrollo y responsabilidad legal | Licencia Enterprise o alojamiento y mantenimiento de Odoo, PostgreSQL, actualizaciones y copias | Ambos sistemas que mantener y sincronizar |
| Riesgo principal | Fallar en cumplimiento o en integridad contable | Sustituye algo que funciona; cambio completo de hábitos | Duplicar productos, mesas y estados entre dos sistemas |

**Recomendación (confianza media, a validar con un spike):** **no construir la facturación fiscal desde cero**. Empezar por la **opción C** como hipótesis: conservar nuestra aplicación para la preparación y evaluar Odoo para cobro/facturación/caja, con una sola fuente de verdad del catálogo. Si el spike demuestra que Odoo POS Restaurante cubre también PDA y pantallas con sus reglas con poco desarrollo, se reconsidera B. La opción A solo compensaría si el spike falla o si se acepta asumir la responsabilidad de productor del SIF con un asesor y una certificación propia.

**Qué haría cambiar la recomendación:** que los módulos Veri\*Factu/POS de Odoo requieran Enterprise y la licencia no sea aceptable; que el modo sin conexión de Odoo no aguante una caída de internet en servicio; que integrar mesas/comandas entre sistemas resulte más frágil que reescribir las reglas; o que el aplazamiento a 2028 se confirme y deje tiempo para A.

**Spike (TPV-01, 1–2 semanas, sin datos reales):** instalar Odoo (versión estable con módulos `l10n_es_edi_verifactu` y `l10n_es_edi_verifactu_pos`) con base de pruebas; comprobar edición/licencia, POS Restaurante con 35 mesas, impresión ESC/POS y cajón, división de cuenta, arqueo, informe de ventas, comportamiento sin internet y rendimiento con 5 PDA; y prototipar el puente de comandas. **Debe probar las reglas de la sección 3b (cargo inmediato y decisiones D1–D4) con los patrones P1 y P2** y ejecutar las pruebas de aceptación AC-1 a AC-67 contra Odoo: cargo inmediato de cada comanda a la cuenta de la mesa, comandas sucesivas, cobro parcial y dividido, mesa sin pagar que no se cierra ni se cuenta como cobrada (D1), anulación de servido/cobrado solo por encargado con rectificativa o devolución enlazadas (D2), cuenta nueva en la misma visita tras pagar (D3), precio e impuesto fijados al enviar sin recálculo y en céntimos (D4), reintentos sin duplicados, y caída/reinicio de Odoo con cola de salida. Puntos críticos a medir, los dos primeros por ser donde P1 corre más riesgo: si un pedido sin pagar puede seguir abierto asociado a su visita mientras la mesa admite pedidos nuevos (E1), y si se pueden anular unidades sueltas sin editar la línea original y conservando historial (E4); además, si Odoo conserva el `price_unit` y los impuestos pasados por API sin recalcularlos; si un pedido sin pagar sobrevive al cierre de sesión de caja; si los impuestos incluidos en el precio y el redondeo por línea o global coinciden con nuestro cálculo en céntimos (E5); si el pedido pagado se cierra solo y rechaza cargos nuevos (E6); si el grupo «encargado» se puede asignar a cualquier usuario y su identidad coincide con la nuestra (E3); si se puede restringir reembolsos y notas de crédito a un grupo «encargado»; si se pueden añadir líneas por API a un pedido abierto de Odoo POS sin conflicto con el cajero, si Odoo admite una referencia externa única por línea para ignorar duplicados, y cómo representa un ajuste negativo, una rectificativa y un cobro parcial con el módulo Veri\*Factu.

## 3b. Reglas confirmadas de cuenta, cargo, incidencias, anulaciones y precios (3 de noviembre de 2026)

**Regla de cargo.** Al enviar una comanda desde la PDA, todos sus productos se cargan inmediatamente a la cuenta abierta de la mesa, estén o no preparados o entregados. Preparación, entrega, facturación y cobro son **estados independientes**. La cuenta admite comandas sucesivas, cobros completos o divididos y no duplica cargos por reintentos de red.

**Cuatro decisiones definitivas de El Guiti (3 de noviembre de 2026)**

| | Decisión | Consecuencia de diseño |
| --- | --- | --- |
| D1 | **Mesa que se marcha sin pagar**: la cuenta permanece abierta hasta resolver la incidencia. No se cierra automáticamente ni se registra como cobrada. Queda identificada como **pendiente de resolución**. | Estado de cuenta propio; ningún proceso (cierre de caja, fin de día, temporizador, nueva visita) la cierra ni la cuenta como cobrada; aparece en una lista de incidencias y en el arqueo como pendiente |
| D2 | **Anular algo servido o cobrado**: solo el **encargado o el administrador**. Motivo obligatorio. Se registran usuario, fecha, producto, importe y operación realizada. Si ya está facturado o cobrado se usa la **rectificación o la devolución** que corresponda, sin borrar historial. Los productos **aún no recogidos** siguen con las reglas actuales (T20). | Permiso nuevo y separado del de T20; operaciones inmutables enlazadas al cargo original; la regla de T20 (camarero con permiso o administrador, línea completa, motivo, auditoría) no cambia |
| D3 | **Pedir después de pagar**: si la mesa ya ha pagado y pide más, se crea una **cuenta nueva dentro de la misma visita**. La anterior queda cerrada con sus pagos e historial. Sin cargos duplicados ni saldos mezclados. | Una visita tiene una o varias cuentas; como máximo una cuenta *abierta* a la vez; cada línea pertenece a una sola cuenta |
| D4 | **Precios**: precio unitario e impuestos aplicables quedan **fijados al enviar** cada comanda desde la PDA. Los cambios posteriores de carta no alteran líneas ya registradas. Todo cálculo monetario es en **céntimos**. | Instantánea de precio e impuesto en cada línea, tomada por el servidor al confirmar la comanda; importes enteros; sin números decimales de coma flotante |

### Segunda ronda de decisiones (3 de noviembre de 2026, E1–E6)

| | Decisión | Consecuencia de diseño |
| --- | --- | --- |
| E1 | **Una mesa puede liberarse con incidencia**, pero la cuenta impagada permanece **abierta y pendiente de resolución, asociada a su visita original**. | La visita pasa a «cerrada con incidencia» y la mesa queda libre para un grupo nuevo, que tendrá visita y cuenta propias. La cuenta impagada conserva su `visita_id` y no recibe cargos nuevos |
| E2 | **Cualquier camarero puede señalar** una incidencia. **Solo encargado o administrador puede resolverla**, con motivo y auditoría. | Dos permisos distintos: señalar (camarero, encargado, administrador) y resolver (encargado, administrador) |
| E3 | **Encargado es un permiso configurable sobre los usuarios**, no necesariamente un rol nuevo. | Permiso asignable y revocable a cualquier usuario, con auditoría de quién lo concede; el administrador lo tiene siempre. Es distinto del permiso de anulación de T20 (`can_cancel`) |
| E4 | **Las anulaciones autorizadas pueden ser parciales, por unidades**, sin superar la cantidad pendiente y manteniendo movimientos e historial. | La línea conserva su cantidad original; cada anulación es un movimiento con unidades e importe; la cantidad vigente es la original menos lo anulado |
| E5 | **Los precios de la carta se muestran con IVA incluido.** Cada producto tendrá su **tipo fiscal configurable**, **pendiente de validación con el gestor**. | Los importes en céntimos son brutos (IVA incluido); base y cuota se calculan desde el bruto; la tabla de tipos fiscales y el tipo de cada producto son datos, no código, y ninguno se da por válido hasta que el gestor lo confirme |
| E6 | **Una cuenta se cierra automáticamente al quedar totalmente saldada**, siempre que no haya **operaciones económicas pendientes** que impidan el cierre. **La preparación o la entrega pendientes no bloquean por sí solas el cobro.** | Cierre automático sin acción manual; cobrar no espera a la cocina, la barra ni los montaditos |

### Reglas provisionales A, B y C (3 de noviembre de 2026, pendientes de ratificar)

| | Regla provisional | Consecuencia de diseño |
| --- | --- | --- |
| A | **Cuenta pagada con facturación pendiente**: estado independiente, sin permitir cobros duplicados. | La facturación es una dimensión propia (`sin cobrar` → `pendiente de facturar` → `parcial` → `facturada`). Una cuenta saldada y cerrada puede seguir sin facturar; no admite más cobros; solo se factura lo cobrado y una sola vez; la factura pendiente **no** bloquea el cierre de la cuenta |
| B | **Anulación de unidad ya cobrada**: devolución autorizada, **vinculada al pago original**; **compensaciones solo explícitas**. | Tocar lo cobrado exige permiso de encargado y elegir `devolución` o `compensación`; la devolución apunta a un pago concreto y no puede superar lo cobrado en él; nunca se reutiliza dinero por defecto; si estaba facturado, además se emite la rectificativa enlazada |
| C | **Anulación de unidades no cobradas en cuentas parcialmente pagadas**: mantener T20 cuando corresponda, **sin saldos negativos ni alterar lo ya facturado**. | La vía T20 se decide **por unidades**: vale si no están cobradas, recogidas ni facturadas y la anulación no deja la cuenta sobrepagada; en otro caso aplica la regla D2 |

Notas de diseño verificadas en el prototipo (TPV-01, `spike_tpv01/`): con **cobros por importe libre** no se sabe qué unidades cubre cada pago, así que la devolución exige indicar el pago y la facturación por líneas necesita cobros por unidades; la vía T20 se rechaza si dejaría la cuenta sobrepagada. Incompatibilidades con P1 y P2 en `TPV_01_ODOO.md`, sección 10.

### Estados independientes (se mantiene su separación)

| Dimensión | Valores | Quién lo cambia | Hoy |
| --- | --- | --- | --- |
| Preparación | pendiente → recogida; o anulada | Cocina, montaditos, barra (R01–R18) | Implementado |
| Entrega | por definir (decisión de barra: ¿recogida = entregada?) | Camarero o barra | No existe |
| Facturación | sin cobrar → pendiente de facturar → parcial → facturada; con rectificativas enlazadas (regla A) | Cobro/facturación | No existe |
| Cobro | sin cobrar → parcial → cobrada; devuelta | Caja/PDA con permiso | No existe |

Ningún cambio en una dimensión modifica las otras: recoger o entregar no cambia el importe; cobrar o facturar no retira nada de las pantallas de preparación; anular un producto no recogido no equivale a devolver dinero.

### Estados de la cuenta

Cuenta:

| Estado | Significado | Recibe cargos |
| --- | --- | --- |
| `abierta` | Con saldo pendiente o sin cobrar; admite cobros parciales | Sí (única por visita) |
| `saldada` | Saldo cero con **pagos confirmados**, pero con una operación económica pendiente que impide cerrar | No |
| `cerrada` | Saldada y sin operaciones pendientes. No se reabre: las correcciones posteriores (D2) son movimientos nuevos enlazados | No |
| `pendiente de resolución` | Incidencia señalada (D1, E1, E2) | No |

Transiciones: `abierta` → `saldada` → `cerrada` (automáticas, E6: al confirmarse el último pago y cuando termina la última operación económica pendiente); `abierta` → `pendiente de resolución` (señalar incidencia) → `cerrada` (resolución autorizada o cobro tardío completo). Un pago **sin confirmar** (por ejemplo, el datáfono aún no ha respondido) no cuenta como cobrado, así que la cuenta no pasa a saldada; uno rechazado la deja abierta. Son operaciones económicas pendientes que impiden el cierre: cobros sin confirmar, devoluciones iniciadas y no completadas, y movimientos de cobro aún no confirmados por Odoo en la cola de salida. **La factura o la rectificativa pendientes de emitir o entregar no impiden el cierre** (regla A): la facturación es un estado independiente.

Visita: `abierta` → `cerrada` (sin pendientes de preparación, salvo anuladas, y con todas sus cuentas cerradas) o `cerrada con incidencia` (la mesa se libera y la cuenta impagada sigue pendiente de resolución, asociada a esta visita).

Reglas:
1. **Cargar es consecuencia de enviar**, no de recoger ni de entregar.
2. **Cuenta abierta por visita (D3)**: al enviar una comanda se carga a la cuenta *abierta* de la visita; si no hay ninguna (primera comanda o la anterior ya se saldó) se crea una nueva en la misma transacción. Una cuenta con cobro **parcial** sigue abierta y recibe las comandas nuevas en su saldo pendiente. Una cuenta **saldada** (E6) no recibe más cargos y pasa sola a cerrada; la comanda siguiente abre una cuenta nueva aunque el cierre de la anterior esté esperando una operación pendiente.
3. **Invariante de importes (D4)**: total de la cuenta = suma de líneas no anuladas, con sus impuestos, en céntimos enteros = cobrado + pendiente. Cada unidad de cada línea se cobra como máximo una vez. Cada línea pertenece a una sola cuenta.
4. **Precio fijado al enviar (D4)**: el servidor toma el precio y el impuesto vigentes **en el momento de confirmar** la comanda (no los envía la PDA ni se toman al teclear el producto en un borrador sin enviar) y los guarda en la línea. Un reintento de la misma petición devuelve el resultado original con el precio original aunque la carta haya cambiado.
5. **Anulación de línea aún no recogida, ni facturada, ni cobrada**: reglas de T20 (permiso de anulación o administrador, motivo, auditoría), ampliadas por E4 para poder anular **solo unidades** (regla 10). Se descuenta de la cuenta con un ajuste negativo enlazado a la línea, conservando línea y cargo original en el historial. Si la línea ya está cobrada o facturada, aunque no esté recogida, ya no vale esta vía: aplica la regla 6. En una cuenta parcialmente pagada (regla C), T20 sigue valiendo para las unidades no cobradas, recogidas ni facturadas, siempre que la cuenta no quede sobrepagada ni se altere lo facturado.
6. **Anulación de algo servido o cobrado (D2, E3)**: solo con el **permiso de encargado** o administrador, con motivo obligatorio, de una o varias unidades (regla 10). La operación depende del estado de la línea:

   | Estado de la línea | Operación | Resultado |
   | --- | --- | --- |
   | Recogida/servida, sin facturar ni cobrar | Anulación con ajuste negativo | Descuenta de la cuenta; historial intacto |
   | Facturada | Factura rectificativa | Documento nuevo enlazado al original; el original no se toca |
   | Cobrada | Devolución (y rectificativa si hay ticket/factura emitido) | Movimiento de caja/pago negativo enlazado al cobro original |

   **Regla B (provisional):** si se toca lo cobrado hay que elegir expresamente `devolución` (vinculada a un pago concreto, con tope por pago) o `compensación` (el cobro se mantiene como crédito de la cuenta; no vale si dejaría un saldo negativo); no hay compensación por defecto. El procedimiento fiscal exacto de cada caso lo confirma el asesor en TPV-00. Cada operación registra usuario, fecha y hora del servidor, producto, importe en céntimos, operación realizada, motivo, referencia al cargo/cobro/documento original, dispositivo y petición. La cuenta se recalcula; si estaba cerrada, sigue cerrada y el movimiento correctivo queda anotado en ella.
7. **Mesa sin pagar (D1, E1, E2)**: **cualquier camarero** puede señalar la incidencia; el sistema registra usuario, fecha y hora, dispositivo, visita, cuenta, importe pendiente y una nota opcional. Señalarla no cierra, cobra ni anula nada: la cuenta queda `pendiente de resolución`, asociada a su visita original, visible en la lista de incidencias, y la visita pasa a «cerrada con incidencia» liberando la mesa. **Solo encargado o administrador puede resolverla**, con motivo y auditoría, ya sea registrando el cobro tardío o con una resolución sin cobro (que sigue las reglas de D2 y no se cuenta como cobro). Una cuenta con incidencia no recibe comandas nuevas: el grupo siguiente en la mesa abre su propia visita y su propia cuenta, sin mezclar saldos.
8. **Cierre de visita**: se mantiene la regla actual (sin pendientes de preparación, salvo anuladas) y se añade que todas las cuentas de la visita estén cerradas, o que se cierre con incidencia (E1). El cobro y el cierre de **cuenta** no esperan a la preparación (E6); el cierre de **visita**, sí.

9. **IVA incluido y tipo fiscal (E5)**: el precio unitario de la carta es bruto, con IVA incluido; lo mostrado en la carta es lo que se cobra. Cada producto lleva un **tipo fiscal** configurable (tabla de tipos con porcentaje y vigencia); la base y la cuota se obtienen desde el bruto con el método de redondeo que fije el gestor. El tipo se copia a la línea al enviar (D4). Ningún tipo fiscal se considera válido hasta que el gestor lo confirme; **un producto sin tipo fiscal asignado y validado no se puede enviar en modo real** (la PDA lo muestra desactivado y el servidor lo rechaza), y en modo de prueba se permite y queda marcado.
10. **Anulación parcial por unidades (E4)**: la línea conserva su cantidad original y su historial; cada anulación es un movimiento con unidades, importe (unidades × precio unitario fijado), usuario, fecha, motivo y operación. **Unidades vigentes** = cantidad original − unidades anuladas. Una anulación no puede superar la cantidad *pendiente* para su vía: unidades aún no recogidas (T20) o, para lo servido, facturado o cobrado, unidades vigentes todavía no anuladas, devueltas ni rectificadas. Anular todas las unidades equivale a la anulación completa de hoy (R12–R18, incluida la regla de que anular la última línea de cocina no activa montaditos). Las pantallas de preparación muestran solo las unidades vigentes pendientes y recoger una línea recoge solo esas. Las unidades cobradas vigentes nunca superan las vigentes.
11. **Permiso de encargado (E3)**: permiso configurable sobre cualquier usuario; el servidor lo comprueba en cada petición y dentro de la transacción de escritura, como ya hace con las sesiones (T17), de modo que revocarlo surte efecto al instante. Las concesiones y revocaciones se auditan. No implica por sí mismo otros permisos (cobro, caja, descuentos) ni el de T20; esos matices están en la sección 6.

### Idempotencia (sin duplicados por reintentos)

- Cadena de identificadores: `request_id` de la PDA (ya existe) → comanda → un cargo por cada línea, con restricción única (comanda, línea). Reenviar la misma comanda devuelve el mismo resultado sin cargar de nuevo. El cargo se escribe **en la misma transacción** que la comanda: o existen ambos o ninguno.
- **Una sola cuenta abierta por visita**, garantizada por restricción de base de datos: si dos PDA envían a la vez justo después de saldar la cuenta, solo se crea una cuenta nueva y ambas comandas van a ella.
- Anulaciones (también las parciales), cobros, devoluciones, rectificativas, **señalar y resolver incidencias** y cambios del permiso de encargado llevan su propio identificador de acción (recibo persistente por usuario y petición, como hoy) y una restricción única sobre el resultado. Las anulaciones parciales comprueban la versión de la línea y la suma de unidades anuladas dentro de la transacción, de forma que ninguna combinación de operaciones simultáneas supera la cantidad. Un cobro o una devolución repetidos por doble toque o corte de Wi-Fi devuelven el movimiento ya registrado.
- **Integración con Odoo**: el servidor El Guiti no se bloquea esperando a Odoo. Cada cargo, ajuste, cobro, devolución y rectificativa que Odoo deba conocer se anota en una **cola de salida** (`outbox`) dentro de la misma transacción y se entrega con reintentos *al menos una vez*, con una referencia externa única y estable (cuenta + línea + tipo de movimiento) que Odoo usa para ignorar duplicados. Si Odoo no responde, la comanda sigue a cocina/montaditos/barra; la cuenta muestra «sincronización pendiente» y no se permite cobrar o facturar con movimientos sin confirmar.

### Dos patrones de integración que el spike debe comparar

| | P1. Cuenta viva en Odoo | P2. Cuenta viva en El Guiti |
| --- | --- | --- |
| Dónde está la cuenta abierta | Pedido abierto de la mesa en Odoo POS | Tabla de cuentas de El Guiti |
| Al enviar la comanda | Se añaden las líneas al pedido de Odoo por la API, con referencia externa **y con el precio e impuesto del servidor** | Se cargan en nuestra cuenta (misma transacción) |
| Cobro y facturación | En la interfaz de caja de Odoo | Pantalla de cobro propia; Odoo recibe la cuenta al cobrar para facturar y registrar el pago |
| Ventaja | Caja y facturación íntegramente de Odoo | Idempotencia y estados bajo nuestro control; sin conflicto con el cajero |
| Riesgo | Añadir líneas por API a un pedido abierto en la pantalla del cajero puede entrar en conflicto con la sincronización del POS; mantener dos cuentas coherentes | Construimos la pantalla de cobro, división y caja (se acerca a la opción A) y Odoo solo actúa como motor fiscal |

**Impacto de D1–D4 en cada patrón (lo que el spike debe demostrar):**

| | P1. Cuenta viva en Odoo | P2. Cuenta viva en El Guiti |
| --- | --- | --- |
| D1 Mesa sin pagar | El pedido de Odoo queda abierto o en borrador con una marca de incidencia; hay que comprobar que ni el cierre de sesión de caja de Odoo ni sus procesos lo cierran o lo cuentan como cobrado | Estado propio de cuenta; Odoo no recibe nada hasta que se cobra o resuelve |
| D2 Anulación de servido/cobrado | Reembolso/pedido de devolución y nota de crédito (factura rectificativa) en Odoo, restringidos a un grupo de usuarios «encargado»; comprobar que enlazan con el original y registran usuario y motivo | Operación propia que genera devolución y rectificativa; Odoo recibe el documento rectificativo con referencia al original |
| D3 Nueva cuenta tras pagar | Segundo pedido de Odoo en la misma mesa; comprobar que la API no añade líneas al pedido ya pagado | Nueva fila de cuenta con restricción de una abierta por visita; Odoo recibe cada cuenta por separado |
| D4 Precio fijado | Cada línea se crea con `price_unit` y impuestos explícitos; comprobar que Odoo no los recalcula con la tarifa vigente al guardar ni al cobrar | Instantánea en la línea; Odoo recibe importes ya fijados y comprueba que su cálculo en céntimos coincide con el nuestro |

**Compatibilidad de E1–E6 con cada patrón:**

| | P1. Cuenta viva en Odoo | P2. Cuenta viva en El Guiti |
| --- | --- | --- |
| E1 Mesa liberada con incidencia | **Compatible con condiciones.** El pedido impagado debe seguir abierto asociado a la visita original mientras la mesa admite pedidos nuevos; hay que comprobar si Odoo POS Restaurante permite varios pedidos por mesa o hay que trasladar el impagado a una mesa técnica «Incidencias» con un campo que conserve mesa y visita originales | **Compatible.** Es una fila de cuenta con su `visita_id` y su estado; Odoo no interviene hasta el cobro o la resolución |
| E2 Señalar (camarero) y resolver (encargado) | **Compatible con condiciones.** Señalar y resolver son acciones propias que Odoo no tiene: requieren un campo/estado personalizado y dos grupos de seguridad; la identidad del usuario debe ser la misma o estar vinculada en ambos sistemas para que la auditoría coincida | **Compatible.** Dos permisos y auditoría propios |
| E3 Encargado como permiso | **Compatible.** Un grupo de seguridad de Odoo asignable a cualquier usuario; comprobar que las acciones sensibles (reembolsos, notas de crédito, anulaciones) quedan restringidas a ese grupo y a administradores | **Compatible.** Permiso propio sobre los usuarios, como `can_cancel` |
| E4 Anulación parcial por unidades | **Compatible con condiciones.** No se debe editar la cantidad de la línea original (pierde historial): hay que usar una línea de ajuste negativa enlazada o un reembolso parcial, y comprobar que Odoo conserva movimientos e historial y que los informes no cuentan ventas negativas de forma incorrecta | **Compatible.** Movimientos propios; a Odoo solo llegan los documentos finales (rectificativa/devolución parcial) |
| E5 IVA incluido y tipo fiscal por producto | **Compatible con condiciones.** Los impuestos deben configurarse como «incluidos en el precio» y el método de redondeo de Odoo (por línea o global) debe coincidir con el fijado; el precio y el impuesto se envían explícitos y Odoo no debe recalcularlos | **Compatible.** Cálculo propio en céntimos; Odoo recibe importes y tipos ya calculados y comprueba que su cálculo coincide |
| E6 Cierre automático al saldar; la preparación no bloquea el cobro | **Compatible.** Odoo marca el pedido como pagado al saldarlo y no depende de la preparación; hay que comprobar que la cola de salida pendiente retrasa el cierre sin permitir más cargos al pedido pagado | **Compatible.** Transición propia `abierta → saldada → cerrada` |

Ninguna de las seis decisiones descarta P1 ni P2. E1 y E4 son los puntos donde P1 tiene más riesgo; el spike debe probarlos primero, porque podrían inclinar la balanza hacia P2.

La elección se decide en TPV-01/TPV-02 con las pruebas de aceptación siguientes; esta sección no la anticipa.

### Pruebas de aceptación (para TPV-01, TPV-05, TPV-07, TPV-14, TPV-15 y la integración)

Valen para cualquier opción; en C/P1/P2 se repiten contra Odoo con una base de pruebas, sin datos reales.

**Cargo y cuentas**

| ID | Escenario | Resultado exigido |
| --- | --- | --- |
| AC-1 | Enviar una comanda con 3 líneas a la mesa 7 | La cuenta de la visita muestra las 3 líneas al instante, con precio fijado, aunque ninguna esté preparada |
| AC-2 | Recoger/entregar una línea ya cargada | El importe de la cuenta no cambia; su cobro y facturación tampoco |
| AC-3 | Cobrar o facturar una línea aún pendiente de preparar | Se permite; sigue apareciendo en su pantalla hasta que se recoja |
| AC-4 | Segunda y tercera comanda de la misma mesa con la cuenta abierta | Se añaden a la misma cuenta; total = suma exacta; no se crea otra cuenta |
| AC-5 | Nueva comanda tras un cobro **parcial** | Se añade a la misma cuenta, al saldo pendiente; lo cobrado no cambia |
| AC-6 | Reintento de la misma petición (corte de red, doble toque, respuesta perdida) | Un único cargo por línea; el mismo resultado; sin líneas, cuentas ni importes duplicados |
| AC-7 | Dos PDA envían a la vez a la misma mesa | Ambas se cargan una vez; sin pérdida ni mezcla; total correcto |
| AC-11 | Cobro completo en efectivo, tarjeta y mixto | Σ pagos = total; cuenta saldada y cerrada; un cobro repetido por reintento no cobra dos veces |
| AC-12 | Cobro dividido por líneas, comensales e importe, con líneas de cantidad >1 | Cada unidad cobrada una sola vez; saldo restante exacto en céntimos; suma de cobros = total |

**D1 — mesa sin pagar**

| ID | Escenario | Resultado exigido |
| --- | --- | --- |
| AC-18 | Una mesa con consumo se marcha sin pagar; se marca la incidencia | La cuenta sigue abierta, identificada como pendiente de resolución; no cobrada; aparece en la lista de incidencias; no cambian líneas, importes ni historial |
| AC-19 | Pasa el tiempo, se cierra el turno/caja/día, se reinicia el servidor, se abre una visita nueva en la misma mesa | La cuenta sigue pendiente; no se cierra ni se cuenta como cobrada en caja, arqueo ni estadísticas (aparece como pendiente) |
| AC-20 | Resolver la incidencia por cobro tardío | La cuenta se cobra con las reglas normales y pasa a cerrada, con el cobro fechado cuando ocurre |
| AC-21 | Resolver la incidencia con una anulación o pérdida | Solo con el permiso de encargado o administrador, con motivo, usuario, fecha, importe y operación registrados; sin borrar nada; no se cuenta como cobro |

**D2 — anulaciones de servido o cobrado**

| ID | Escenario | Resultado exigido |
| --- | --- | --- |
| AC-8 | Anular una línea **aún no recogida, ni facturada ni cobrada**, con permiso y motivo (regla T20) | Sin cambios respecto a hoy; además, ajuste negativo en la cuenta con línea e historial conservados; las demás líneas intactas |
| AC-9 | Anular sin permiso | Rechazo sin cambios en cuenta ni preparación |
| AC-10 | Camarero (con o sin permiso de T20), cocina, montaditos o barra **sin el permiso de encargado** intentan anular algo **ya servido o cobrado** | Rechazo 403 sin ninguna escritura |
| AC-22 | Un usuario con el permiso de encargado, o el administrador, anula un producto servido sin facturar ni cobrar | Ajuste negativo; motivo obligatorio; se registran usuario, fecha, producto, importe y operación; la cuenta se recalcula |
| AC-23 | Lo mismo sin motivo | Rechazo sin escrituras parciales |
| AC-24 | Anular un producto ya facturado | Se genera la rectificativa enlazada al original; el documento original no cambia |
| AC-25 | Anular un producto ya cobrado | Se registra la devolución enlazada al cobro original, importes exactos en céntimos; cobro, ticket e historial originales intactos; la cuenta cerrada sigue cerrada |
| AC-26 | Reintento o doble toque de una anulación/devolución | Una sola operación registrada y un solo movimiento de dinero |

**D3 — nueva cuenta tras pagar**

| ID | Escenario | Resultado exigido |
| --- | --- | --- |
| AC-27 | Mesa con cuenta saldada y visita abierta pide más | Se crea una cuenta nueva en la misma visita; la anterior permanece cerrada con sus pagos e historial; saldos separados |
| AC-28 | Reintento de esa comanda, o dos PDA a la vez justo tras saldar | Una sola cuenta nueva; cada línea cargada una vez; ni cargos duplicados ni saldos mezclados |
| AC-29 | Más comandas después de la nueva cuenta | Van a la nueva cuenta abierta, no a la cerrada |
| AC-13 | Cierre de visita | Solo con todas sus cuentas cerradas, o cerrada con incidencia (E1), y sin pendientes de preparación (salvo anuladas); la visita siguiente empieza con cuenta nueva |

**D4 — precios y céntimos**

| ID | Escenario | Resultado exigido |
| --- | --- | --- |
| AC-14 | Cambiar precio o impuesto de un producto después de enviar | Las líneas ya registradas conservan precio unitario e impuesto; las nuevas comandas usan los nuevos |
| AC-30 | Reintentar una comanda tras cambiar el precio | Devuelve la comanda original con el precio original |
| AC-31 | Cambio de precio entre que la PDA tiene el producto en el borrador y el envío | Se aplica el precio vigente al confirmar el servidor, no el visto al teclear |
| AC-32 | Totales, IVA y reparto de una cuenta de varios productos, y división de un importe no divisible (p. ej. 10,00 € entre 3) | Todo en céntimos enteros; sin diferencias de redondeo entre línea, cuenta, pagos y factura; el resto de céntimos se asigna con una regla determinista y la suma es exacta |

**E1 y E2 — incidencia: liberar la mesa, señalar y resolver**

| ID | Escenario | Resultado exigido |
| --- | --- | --- |
| AC-33 | Un camarero señala la incidencia de la mesa 7 con consumo sin cobrar | La visita pasa a «cerrada con incidencia» y la mesa queda libre; la cuenta sigue abierta y `pendiente de resolución`, asociada a la visita original; líneas e importes intactos |
| AC-34 | Un grupo nuevo se sienta en la mesa 7 después | Abre visita y cuenta propias; la cuenta impagada no recibe sus cargos ni se mezcla con sus saldos; cerrar la visita nueva no cierra ni cobra la impagada; en listados e historial la impagada sigue bajo su visita original |
| AC-35 | Señalan la incidencia un camarero sin permiso de anulación, un encargado y el administrador; lo intentan cocina, montaditos y barra | Camarero, encargado y administrador pueden; cocina, montaditos y barra reciben 403 sin escrituras; se registran usuario, fecha y hora, dispositivo, visita, cuenta, importe pendiente y nota opcional |
| AC-36 | Reintento o doble toque al señalar, o señalar una cuenta que ya tiene incidencia | Una sola incidencia; mismo resultado; sin eventos duplicados |
| AC-37 | Un camarero sin permiso de encargado intenta resolver; un encargado lo hace sin motivo; luego con motivo | 403 sin cambios; rechazo sin escrituras parciales; resolución registrada con usuario, fecha, motivo, importe y tipo de resolución |
| AC-38 | Resolver por cobro tardío, días después | El cobro se fecha cuando ocurre y entra en la caja y el turno **actuales**, no en los de la visita original; la cuenta pasa a saldada y cerrada sola (E6); la incidencia queda resuelta con motivo y auditoría |
| AC-39 | Resolver sin cobro (pérdida o condonación autorizada) | Operación de encargado/administrador con motivo; el importe se registra como no cobrado, separado de los cobros en caja y estadísticas; historial íntegro |

**E3 — permiso de encargado configurable**

| ID | Escenario | Resultado exigido |
| --- | --- | --- |
| AC-40 | Un administrador concede el permiso de encargado a un camarero, luego lo revoca, también con una sesión abierta de ese camarero | Con el permiso puede resolver incidencias y autorizar anulaciones de servido/cobrado; al revocarlo pierde la capacidad en la siguiente petición (incluso dentro de una escritura en curso); concesión y revocación auditadas con quién las hizo; no hereda cobro, caja ni descuentos; modificar el cliente no concede nada; el administrador lo tiene siempre |

**E4 — anulación parcial por unidades**

| ID | Escenario | Resultado exigido |
| --- | --- | --- |
| AC-41 | Anular 1 de 3 unidades de una línea aún no recogida (T20) | La línea conserva cantidad 3 y registra 1 anulada; la pizarra o el ticket muestran 2 pendientes; la cuenta baja 1 × precio unitario fijado; movimiento con usuario, fecha, motivo, unidades e importe |
| AC-42 | Anular 0, negativas, fracciones o más unidades que las pendientes; dos anulaciones parciales sucesivas que suman más que la cantidad | Rechazo sin escrituras; la segunda anulación que excedería se rechaza |
| AC-43 | Anular todas las unidades restantes; recoger las que quedan tras una anulación parcial | Anular todas equivale a la anulación completa de hoy (R12–R18, anular la última cocina no activa montaditos); recoger solo recoge las unidades vigentes y nunca las anuladas |
| AC-44 | Un encargado anula 1 de 3 unidades ya servidas, sin facturar ni cobrar | Ajuste negativo de 1 unidad; límite = unidades vigentes; el resto conserva su estado; registro completo |
| AC-45 | Un encargado anula 1 unidad de una línea cobrada | Devolución de exactamente 1 × precio unitario, enlazada al cobro original; cobro e historial originales intactos; devoluciones acumuladas ≤ unidades cobradas; la cuenta cerrada sigue cerrada |
| AC-46 | Anular 1 unidad de una línea ya facturada | Rectificativa parcial enlazada al original; el total rectificado ≤ lo facturado; el original no cambia |
| AC-47 | Dos anulaciones parciales simultáneas, o una anulación y una recogida, sobre la misma línea; reintento de la misma anulación | Nunca se supera la cantidad: solo prospera la combinación válida; el resto se rechaza por versión con aviso; el reintento no duplica el movimiento |
| AC-48 | Consultar el historial de una línea con anulaciones parciales | Cada movimiento visible; cantidad original sin editar; sumando los movimientos se reconstruyen cantidad vigente e importes actuales |
| AC-49 | Anulación parcial de una línea de barra dentro de un ticket | El ticket muestra las unidades restantes; recoger el ticket recoge solo lo vigente; si se anulan todas las líneas, el ticket desaparece como hoy |
| AC-50 | Una línea cobrada pero aún no recogida: un camarero con permiso de T20 intenta anularla | Rechazo: por estar cobrada solo vale la vía de encargado/administrador con devolución |

**E5 — IVA incluido y tipo fiscal por producto**

| ID | Escenario | Resultado exigido |
| --- | --- | --- |
| AC-51 | Cuenta con productos de precio conocido | El importe mostrado al cliente es el cobrado; base + cuota = bruto por tipo; sin diferencias entre línea, cuenta, pagos y documento |
| AC-52 | Cambiar el tipo fiscal de un producto con vigencia futura y enviar comandas antes y después | Las líneas anteriores conservan su tipo; las nuevas usan el nuevo; el cambio queda en historial con usuario y fecha |
| AC-53 | Enviar un producto sin tipo fiscal asignado o no validado por el gestor, en modo real y en modo de prueba | En modo real: la PDA lo muestra desactivado y el servidor lo rechaza sin escritura; en modo de prueba se permite y queda marcado |
| AC-54 | Cuenta con varios tipos fiscales y devolución parcial de una línea | El desglose por tipo es correcto; la devolución parcial usa el tipo original de la línea; las sumas cuadran en céntimos |

**E6 — cierre automático y cobro independiente de la preparación**

| ID | Escenario | Resultado exigido |
| --- | --- | --- |
| AC-55 | Cobrar totalmente una cuenta con líneas aún pendientes de preparación o entrega | El cobro se permite; la cuenta pasa a cerrada sola, sin acción manual; las pantallas de preparación siguen mostrando esas líneas |
| AC-56 | Saldo cero con una operación pendiente (pago sin confirmar, devolución o rectificativa en curso, movimiento sin confirmar en la cola de Odoo) | Un pago sin confirmar no cuenta como cobrado; con el saldo ya cubierto la cuenta queda `saldada` sin cerrar y no recibe cargos; al terminar la operación pendiente se cierra sola, sin intervención; si el pago es rechazado la cuenta sigue abierta |
| AC-57 | Cuenta saldada (cerrada o con el cierre esperando) y comanda nueva mientras quedan líneas anteriores sin preparar | Se crea una cuenta nueva (D3); la visita no se cierra hasta resolver la preparación pendiente (R11) |
| AC-58 | Dos cobros simultáneos o repetidos del último importe pendiente | Solo uno prospera (el otro se rechaza por exceder el saldo); un único cobro; la cuenta se cierra una sola vez |
| AC-59 | Intentar cargar o editar una cuenta cerrada, o reabrirla | Rechazo; solo se admiten movimientos correctivos enlazados (D2) sin cambiar su estado |

**Reglas provisionales A, B y C**

| ID | Escenario | Resultado exigido |
| --- | --- | --- |
| AC-60 | Cuenta pagada del todo con la factura aún pendiente (regla A) | La cuenta se cierra; la facturación queda `pendiente de facturar` como estado independiente; nuevos cobros, aunque sean por unidades, se rechazan sin escritura; una comanda nueva abre otra cuenta con su propia facturación |
| AC-61 | Facturar: lo no cobrado, lo ya facturado, nada pendiente, reintento | Solo se factura lo cobrado y una sola vez; lo demás se rechaza; el reintento devuelve la misma factura; nada duplicado |
| AC-62 | Anular una unidad ya cobrada | Solo permiso de encargado o administrador; la devolución queda vinculada al pago original que cubría esa unidad, por el importe exacto; el cobro original no cambia |
| AC-63 | Anular lo cobrado sin elegir devolución o compensación; con compensación que dejaría saldo negativo | Rechazo sin escrituras; la compensación solo se admite si se pide expresamente y sin saldo negativo; nunca se aplica crédito por defecto |
| AC-64 | Devolver más de lo cobrado en un pago; pago por importe libre sin indicar cuál | Rechazo; la suma de devoluciones de un pago nunca supera lo cobrado en él; con importe libre hay que indicar el pago |
| AC-65 | Devolver una unidad ya facturada | Se emite la rectificativa enlazada a la factura original y la devolución al pago; la factura original no cambia; el total rectificado no supera lo facturado |
| AC-66 | Cuenta parcialmente pagada: anular unidades no cobradas, y después una cobrada | Las no cobradas ni recogidas ni facturadas se anulan por T20 (camarero con permiso); la cobrada exige encargado y devolución o compensación; lo facturado no cambia |
| AC-67 | Anular unidades que dejarían la cuenta sobrepagada, o secuencias arbitrarias de cobros, facturas y anulaciones | T20 rechazada y solo posible mediante devolución autorizada; en toda secuencia: saldo ≥ 0, facturado ≤ vigente, cobradas ≤ vigentes y devuelto ≤ cobrado en cada pago |

**Integración y reglas existentes**

| ID | Escenario | Resultado exigido |
| --- | --- | --- |
| AC-15 | Odoo caído o lento durante un envío | La comanda llega a las pantallas de preparación; el cargo queda en cola; al volver Odoo se entrega una vez; mientras tanto no se cobra con movimientos sin confirmar |
| AC-16 | Reinicio del servidor o de Odoo a mitad de la entrega de la cola | Sin pérdidas ni duplicados; cuentas, cobros y devoluciones de Odoo = los de El Guiti |
| AC-17 | Reglas existentes R01–R18 (montaditos esperan a cocina, pausa, activación, deshacer, visitas, anulaciones) | Siguen pasando sin cambios con el cargo inmediato y la separación de estados |

## 4. Arquitectura objetivo (válida para A y C)

```
 5 PDA (móvil)  ──┐                         ┌─> COCINA GENERAL (pizarra por producto)
 TPV / caja     ──┼─> Servidor El Guiti ────┼─> MONTADITOS (comandas por mesa, reglas de espera)
 Administración ──┘    (una sola base)      └─> BARRA (tickets digitales por comanda)
                                │
                                └─> Impresoras térmicas (red) y cajón (pulso por impresora)
```

Principios:
1. **Una sola fuente de datos** para mesas, visitas, comandas y líneas. PDA, las tres pantallas y el TPV leen y escriben el mismo servidor con las mismas versiones, revisiones e idempotencia que hoy. En la opción C el catálogo y el cobro viven en Odoo y se sincronizan por una interfaz mínima; el servidor El Guiti no cobra.
2. **Producto con puesto de preparación configurable**: tablas `categorias`, `puestos` (cocina, montaditos, barra, y los que se añadan), `productos` (id estable `c###`, nombre, categoría, puesto, activo, precio, tipo de IVA) y `precios` con vigencia. Hoy `catalog.py` ya tiene IDs inmutables, estación y categoría; se mueve a base de datos con migración que **no cambia** líneas históricas.
3. **Copia inmutable en cada línea (D4, E5)**: nombre, puesto, **precio unitario bruto (IVA incluido), tipo fiscal e impuesto fijados por el servidor al confirmar la comanda**, en céntimos enteros; los tipos fiscales y su asignación a cada producto son datos configurables, validados por el gestor. Cambiar o desactivar un producto, o cambiar un precio o un impuesto, nunca altera pedidos, cuentas ni facturas anteriores.
4. **Preparación, entrega, facturación y cobro son estados independientes** (sección 3b): la línea tiene `preparación` (pendiente/recogida/anulada, como ahora), `entrega`, `facturación` y `cobro`, y está enlazada a la cuenta abierta de la mesa **desde que se envía la comanda**. Recoger un ticket de barra **no** cobra; cobrar **no** retira nada de las pantallas. Una línea anulada con permiso se descuenta de la cuenta con un ajuste negativo y conserva su historial; lo servido o cobrado solo lo anula el encargado o el administrador y, si está facturado o cobrado, solo mediante rectificativa o devolución (D2).
5. **Cuentas y pagos**: una visita tiene una o varias cuentas, con **una sola abierta a la vez** (D3); la cuenta agrupa las líneas desde el envío de cada comanda y admite comandas sucesivas mientras no esté saldada; si ya se saldó, la comanda siguiente abre una cuenta nueva en la misma visita y la anterior queda cerrada con sus pagos. Una cuenta se cierra sola al saldarse sin operaciones pendientes (E6), aunque falte preparación. Una mesa que se marcha sin pagar puede liberarse con incidencia (E1): su cuenta queda **pendiente de resolución**, asociada a su visita original, nunca cerrada ni cobrada automáticamente; admite división por líneas, por comensales o por importe (cada unidad se cobra una sola vez); el pago admite varios métodos (efectivo, tarjeta, mixto) y propinas si procede; la visita se cierra con todas sus cuentas cerradas y todo preparado o anulado (regla actual, ampliada), o se cierra con incidencia.
6. **Caja**: sesiones de caja por turno (apertura con fondo, movimientos, cierre con arqueo y diferencia), siempre atribuidas a un trabajador.
7. **Permisos**: roles actuales (admin, camarero con/sin anulación, cocina, montaditos, barra) más el **permiso configurable de encargado** (E3), asignable a cualquier usuario, y permisos de cobro, caja, descuentos y devoluciones. Señalar una incidencia puede cualquier camarero; resolverla y anular algo servido, facturado o cobrado requieren el permiso de encargado o administrador (D2, E2). La auditoría actual se extiende a dinero: usuario, fecha, producto, importe y operación.
8. **Impresión**: el servidor envía ESC/POS por red (puerto 9100) a la impresora, y el cajón se abre con el pulso de la impresora; un navegador no puede hacerlo por sí solo. Cola con reintento y sin duplicar tickets.
9. **Idempotencia de dinero**: cargos, ajustes y cobros llevan identificador de acción y restricción única; el reintento devuelve el resultado original (sección 3b).
10. **Datos fiscales**: registros de facturación y de eventos inmutables, numeración correlativa por serie, huella encadenada y QR, según RD 1007/2023. En opción C lo gestiona el módulo certificado; en A, nosotros.
11. **Reglas que se conservan sin cambios**: R01–R18 de REGLAS.md (montaditos esperan a cocina de la misma visita, activación, pausa, deshacer, visitas, anulaciones por línea con motivo y auditoría) y las recogidas por línea (cocina/montaditos) y por ticket (barra).

## 5. Pantallas de preparación (estado actual y requisitos nuevos)

| Pantalla | Estado hoy | Requisito pendiente |
| --- | --- | --- |
| COCINA GENERAL | Pizarra fija por producto (28 filas), casillas por llegada, recogida por línea | Reasignar productos cambiando el puesto en la tabla de productos, sin tocar código |
| MONTADITOS | Tarjetas por comanda y mesa con espera/pausa/activación | Sin cambios de reglas |
| BARRA | Tickets por comanda, orden de llegada, mesa, productos, cantidades y comentarios; recogida del ticket entero con deshacer; incluye bebidas, cafés, copas y tapas de barra (Entrantes y tapas, Ensaladas) | **Falta mostrar la hora del ticket**; falta separar visualmente preparación de entrega; historial de tickets recogidos consultable; «tapones» y «patatas de bolsa» no figuran en la carta real consultada, hay que confirmar el producto exacto antes de añadirlos |

Las asignaciones de `Postres` (no importado), `Ensaladas` y las tapas frías a la barra siguen pendientes de confirmación del restaurante (CARTA_T21.md).

## 6. Decisiones pendientes (no se implementan hasta resolverlas)

**Recogida de tickets de barra**
1. ¿Se recoge el ticket entero (hoy) o puede salir en parte (las bebidas ya, las tapas después)? Si es en parte, ¿queda el resto como ticket abierto?
2. ¿Quién lo marca: el barman al sacarlo o el camarero al recogerlo? ¿Hace falta un estado intermedio «en preparación» y otro «entregado»?
3. ¿Qué cuenta como «entrega»: el momento de sacar el pedido o el de servir en mesa?
4. ¿Debe avisarse de tickets que llevan demasiado tiempo? ¿Cuánto es demasiado?
5. ¿Cuánto tiempo y quién puede deshacer? (hoy 120 s, mismo dispositivo).
6. ¿Se imprime algo en barra o solo pantalla? ¿Se reimprime?
7. ¿Un ticket de barra puede mezclar bebidas y tapas de varias rondas, o cada envío de la PDA es un ticket (como hoy)?

**Cobro**
1. ¿Dónde se cobra: en la caja, en la mesa con la PDA, o ambos? ¿Hay cobro anticipado (barra) o siempre al final?
2. ¿Una mesa puede tener varias cuentas a la vez (división desde el principio)? ¿Cómo se reparte: por línea, por comensal o por importe?
3. ¿Propinas, descuentos, invitaciones y quién puede aplicarlos?
4. ¿Qué ticket se entrega siempre (simplificado) y cuándo se emite factura completa?
5. ¿Cuántas cajas y cuántos turnos? ¿Quién abre y cierra, y cómo se hace el arqueo (billetes/monedas, tarjeta por datáfono)?
6. ¿Qué datáfono se usa y se integrará o se teclea el importe?
7. ~~Mesa que se marcha sin pagar~~ — **Resuelta (D1)**: la cuenta queda abierta y pendiente de resolución; ver preguntas 13 y 14.
8. Domicilio fiscal (TicketBAI), tipos de IVA por producto, tipo de entidad y fecha objetivo de cambio a la vista del calendario real de Veri\*Factu.
9. Elección A/B/C tras el spike.
10. ~~Anular o devolver algo servido, facturado o cobrado~~ — **Resuelta (D2)**: solo encargado o administrador; ver preguntas 15 y 16.
11. ~~Pedir después de pagar~~ — **Resuelta (D3)**: cuenta nueva dentro de la misma visita; ver pregunta 18.
12. ~~Precio de una línea~~ — **Resuelta (D4)**: se fija al enviar; importes en céntimos; ver pregunta 17.

**Detalles que se derivan de D1–D4 y siguen pendientes** (cada uno trae una propuesta de partida, no una decisión)
13. ~~Mesa con incidencia y visita~~ — **Resuelta (E1)**: la mesa se libera, la visita se cierra con incidencia y la cuenta sigue pendiente asociada a ella; no recibe comandas nuevas. Ver preguntas 19 y 20.
14. **Incidencias** — **Resuelta en lo principal (E2)**: cualquier camarero señala; solo encargado o administrador resuelve, con motivo y auditoría. Queda por definir el aviso o plazo en el cierre de caja y de día, y el catálogo de resoluciones (cobro tardío, pérdida o condonación autorizada…). Ver 21.
15. ~~Encargado~~ — **Resuelta (E3)**: permiso configurable sobre los usuarios. Ver 22.
16. **Anulación de servido o cobrado** — **Parcialmente resuelta (E4)**: puede ser por unidades, sin superar la cantidad pendiente. Pendiente: lista de motivos (punto de partida: los cuatro de T20, con explicación obligatoria en «otro»), medio de devolución (el del cobro, o efectivo) y documento fiscal exacto de cada caso, que fija el asesor en TPV-00.
17. **IVA y redondeo** — **Parcialmente resuelta (E5)**: los precios de la carta se muestran con IVA incluido y cada producto tiene tipo fiscal configurable. Pendiente de validación con el gestor (TPV-00): tipo de cada producto, método de redondeo y reparto del resto de céntimos al dividir. Los precios de la carta real **no están importados** todavía (solo nombres, categorías y puesto); habrá que cargarlos y que el restaurante los valide.
18. ~~Cierre de cuenta~~ — **Resuelta (E6)**: cierre automático al saldarse sin operaciones económicas pendientes; no se reabre. Queda por decidir si se imprime algo al cerrarla.
19. **Líneas sin preparar al liberar la mesa con incidencia.** Propuesta: antes de cerrar la visita con incidencia deben recogerse o anularse con las reglas de T20 (y E4); mientras sigan cargadas en la cuenta, forman parte de la deuda.
20. **Incidencia señalada por error.** Propuesta: solo el encargado o el administrador puede revertirla, con motivo, antes de cualquier resolución económica; ¿qué estado recupera la visita?
21. **Cobro tardío de una incidencia.** ¿Basta el permiso de cobro para registrarlo y el encargado solo marca la incidencia como resuelta, o todo el cobro de una cuenta con incidencia lo hace el encargado? Propuesta: lo registra quien tenga permiso de cobro y la resolución la confirma el encargado con motivo.
22. **Alcance del permiso de encargado.** ¿Incluye el permiso de anulación de T20 y el de cobro, o son independientes? Propuesta: independiente, aunque el administrador los tiene todos.
23. ~~Anulaciones parciales de lo cobrado con el cobro dividido entre varios medios~~ — **Resuelta provisionalmente (regla B)**: la devolución se vincula al pago original que cubría esa unidad, normalmente el mismo medio; falta ratificarlo y definir qué pasa si ese medio ya no se puede devolver (por ejemplo, una tarjeta).
24. **Regla A: facturación.** ¿Se confirma que la facturación pendiente no bloquea el cierre de la cuenta ni de la visita? ¿Hay plazo máximo para facturar y alerta de facturas pendientes en el cierre de caja y de día? ¿Quién factura (caja o el cliente lo pide después)?
25. **Pagos por importe libre y por unidades.** Con pago por importe no se sabe qué unidades cubre; la devolución exige indicar el pago y la factura por líneas no es posible. ¿Se permite el pago por importe libre o se obliga a cobrar por unidades/comensal (con reparto de céntimos fijado)?
26. **Regla B: compensación.** ¿Quién puede elegir compensación frente a devolución, con qué motivos y hasta qué importe? ¿Debe haber un límite sin autorización adicional?
27. **Regla C: frontera T20/D2.** Se propone «cobrada, recogida o facturada → D2 (encargado)»; ¿se ratifica, también para lo recogido y sin cobrar?

## 7. Tickets de desarrollo propuestos (ninguno iniciado)

Se numeran TPV-xx y van **después** de T22–T26 de PLAN.md, salvo que el restaurante decida otro orden.

| Ticket | Qué entrega | Criterio de aceptación | Depende de |
| --- | --- | --- | --- |
| TPV-00 | Decisiones normativas y de negocio | Gestor/asesor confirman régimen, calendario, IVA, **tipo fiscal de cada producto y método de redondeo**, TicketBAI y modalidad Veri\*Factu; respuestas a las preguntas de la sección 6 por escrito | — |
| TPV-01 | Spike Odoo (sección 3) | Informe con edición/licencia, pruebas de hardware, modo sin conexión, coste, resultado de AC-1 a AC-67 en P1 y P2 con las respuestas a D1–D4, y recomendación A/B/C con criterios de descarte | TPV-00 |
| TPV-02 | Decisión de arquitectura | A/B/C elegida y firmada; si es C, contrato de la interfaz entre sistemas | TPV-01 |
| TPV-03 | Catálogo en base de datos con puesto configurable | Tabla de productos/puestos/categorías; migración que conserva IDs `c001–c113` y todo el historial; cambiar el puesto de un producto cambia su pantalla sin código; copia inmutable del nombre y puesto en la línea | T22 |
| TPV-04 | Pantalla de barra completa | Hora en cada ticket, orden de llegada, historial consultable, preparación distinguida de cobro, según decisiones de barra | TPV-03 |
| TPV-05 | Modelo de cuenta y estados de cobro | Una o varias cuentas por visita con **una sola abierta** (restricción de base de datos); cada comanda se carga a la cuenta abierta, o a una nueva si la anterior está saldada, en la misma transacción y con restricción única por línea; estados de preparación, entrega, facturación y cobro independientes; anulación de no recogido con ajuste e historial; AC-1, AC-2, AC-4 a AC-9, AC-13, AC-17, AC-27 a AC-29 pasan; estados de cuenta `abierta → saldada → cerrada` con cierre automático y sin cargos a cuentas saldadas (AC-55 a AC-59); facturación como estado independiente del cobro (AC-60, AC-61) | TPV-03, TPV-02 |
| TPV-06 | Precios, impuestos y trabajadores | Precio e IVA por producto con vigencia; **precio e impuesto fijados por el servidor al confirmar cada comanda y copiados a la línea**; importes en céntimos enteros, sin decimales flotantes; **permiso configurable de encargado** asignable a cualquier usuario, separado del permiso de anulación de T20, con concesión y revocación auditadas y efecto inmediato (AC-40); **precios con IVA incluido y tipo fiscal configurable por producto**, con vigencia y estado de validación del gestor, y rechazo de productos sin tipo válido en modo real (AC-51 a AC-53); permisos de cobro/caja/descuento; auditoría con usuario, fecha, producto, importe y operación; AC-14, AC-30 a AC-32 pasan | TPV-05 |
| TPV-07 | Cobros y división de cuentas | Efectivo, tarjeta y mixtos; división por línea/comensal/importe; cuadre exacto en céntimos; sin doble cobro con reintentos; AC-3, AC-5, AC-11, AC-12, AC-38, AC-55 a AC-58 y AC-60 pasan; cobros por unidades o por importe con las limitaciones de la pregunta 25 | TPV-06 |
| TPV-08 | Caja | Apertura, movimientos, cierre y arqueo con diferencia; informe por turno y trabajador; las cuentas pendientes de resolución se muestran como pendientes, nunca como cobradas | TPV-07 |
| TPV-09 | Impresión y cajón | Ticket de barra/cocina y recibo; ESC/POS por red con cola y reintento sin duplicados; apertura de cajón; prueba con impresora real | TPV-07 |
| TPV-10 | Facturación conforme a la normativa | Tickets/facturas con numeración correlativa, registros inmutables, **desglose por tipo fiscal desde precios con IVA incluido**, **rectificativas totales o parciales enlazadas al original** y facturación posterior al cobro (AC-61, AC-65), huella, QR y modalidad elegida; verificación con el asesor o el entorno de pruebas de la AEAT | TPV-07, TPV-00 |
| TPV-11 | Estadísticas | Ventas por producto, categoría, hora, trabajador y método de pago; cuadran con caja | TPV-08 |
| TPV-12 | Migración y paralelo con Ágora | Importar catálogo y trabajadores; periodo de paralelo con comparación diaria de ventas; plan de vuelta atrás | TPV-10, TPV-11 |
| TPV-13 | Piloto supervisado y corte | Checklist acordado (incluye una mesa sin pagar, una anulación de servido, un cobro con nueva cuenta y un cambio de precio), restauración probada y aprobación explícita antes de abandonar Ágora | TPV-12, TPV-14, TPV-15 |
| TPV-14 | Mesas sin pagar (incidencias) | **Cualquier camarero señala** la incidencia y la mesa se libera con la visita «cerrada con incidencia»; la cuenta queda pendiente de resolución, asociada a su visita original y fuera de la nueva visita; lista de incidencias; ningún cierre de turno/caja/día ni reinicio la cierra ni la cuenta como cobrada; **solo encargado o administrador resuelve**, con motivo y auditoría, por cobro tardío (en la caja actual) o sin cobro; AC-18 a AC-21 y AC-33 a AC-39 pasan | TPV-07, TPV-06 |
| TPV-15 | Anulación, rectificativa y devolución de servido o cobrado | Solo con el permiso de encargado o administrador; **anulaciones parciales por unidades** sin superar la cantidad pendiente, con movimientos e historial y versión de línea contra concurrencia; la vía de T20 se amplía a unidades sueltas y se cierra para lo cobrado o facturado; motivo obligatorio; operación según el estado de la línea (ajuste, rectificativa o devolución) enlazada al original, idempotente y sin borrar historial; registra usuario, fecha, producto, importe y operación; las reglas de T20 para no recogido no cambian; AC-8 a AC-10, AC-22 a AC-26, AC-41 a AC-50 y AC-62 a AC-67 pasan; devolución vinculada al pago, compensación solo explícita y vía T20 por unidades | TPV-07, TPV-10, TPV-06 |

Si se elige la opción C, TPV-05 a TPV-11, TPV-14 y TPV-15 se sustituyen en gran parte por configuración de Odoo y por el puente de comandas; TPV-03, TPV-04 y TPV-13 se mantienen.

## 8. Riesgos y medidas

- **Cumplimiento fiscal**: no cobrar con el sistema real hasta TPV-10 y la validación del asesor; usar siempre Ágora hasta el corte.
- **Doble fuente de verdad (opción C)**: un único catálogo maestro; claves estables; pruebas de sincronización con caídas y reintentos.
- **Servicio**: la caída de red o de la base no puede dejar al bar sin cobrar; contingencia en papel documentada y ensayada (T24).
- **Dinero en incidencia**: una cuenta pendiente de resolución no debe perderse ni cerrarse sola; el cierre de caja y de día la muestra siempre (TPV-08, TPV-14).
- **Permisos**: el permiso de encargado es la llave de las correcciones de dinero; su concesión se audita y se revisa en el piloto (TPV-13).
- **Correcciones**: cualquier anulación de lo servido o cobrado es un movimiento nuevo con autor y motivo; nunca se edita ni se borra (TPV-15).
- **Alcance**: no mezclar el TPV con T22–T26; cada ticket TPV se cierra con pruebas y documentación propias.
