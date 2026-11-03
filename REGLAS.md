# Reglas de comandas — T01

Contrato de trabajo para los siguientes tickets, fijado el 2 de noviembre de 2026 a partir de los requisitos del restaurante y las propuestas de PLAN.md. La petición de continuar autónomamente permite resolver estas decisiones sin una confirmación intermedia. Las precisiones que no estaban expresas se indican aquí como decisiones de desarrollo, no como validaciones presenciales del restaurante.

## Recogidas y agrupación

Una casilla representa una línea de producto y su cantidad completa. No se recogen unidades parcialmente. Las distintas líneas de una mesa pueden salir por separado, también las de montaditos. Dos envíos del mismo producto conservan líneas distintas y su orden de llegada.

Montaditos se muestra agrupado visualmente por comanda y mesa, ordenado por llegada. Cada línea tendrá su propia casilla; el lote termina cuando se recoge su última línea. Cocina general conserva una fila por producto con casillas ordenadas de izquierda a derecha por entrada. Cantidad y mesa siempre visibles.

**Ejemplo R01:** mesa 7, Lomo ×2 y Bacon ×3. Recoger Lomo retira sus dos unidades; Bacon ×3 sigue pendiente y la tarjeta continúa. Implementado y comprobado en T09/T10, tanto en API como en botones táctiles emulados.

## Activación y pausa

Se espera a todos los productos de cocina general pendientes de la misma visita de la mesa, incluso si pertenecen a comandas distintas. No se espera a productos de otras mesas ni a otros montaditos. Una activación alcanzada se conserva: cocina añadida después o deshacer una recogida no vuelve a poner el lote en espera automáticamente.

Pausa manual y activación alcanzada son datos independientes. PREPARAR significa activado y sin pausa, nunca solo ausencia de pausa. Pausar manualmente un lote ya activado está permitido; la prohibición del requisito se refiere a volver a pausarlo automáticamente.

| Acción o situación | Activación alcanzada | Pausa manual | Estado visible / recogida |
| --- | --- | --- | --- |
| Lote nuevo con cocina pendiente | No | No | ESPERA / bloqueada |
| Última cocina recogida | Sí | Se conserva | PREPARAR si no hay pausa; PAUSA si la hay |
| Pausar desde PDA | Se conserva | Sí | PAUSA / bloqueada |
| Reanudar, aún sin activación y con cocina pendiente | No | No | ESPERA / bloqueada |
| Reanudar después de alcanzar activación | Sí | No | PREPARAR / permitida |
| Adelantar («Marchar ahora») | Sí | No | PREPARAR / permitida aunque quede cocina |
| Añadir cocina después de activar | Se conserva en Sí | Se conserva | No causa espera o pausa automática |
| Recoger última línea de montaditos | Se conserva | Se conserva | Lote finalizado, desaparece |

**R02 — mixta:** mesa 7 pide Almejas ×2, Croquetas ×3 y Lomo ×4. Lomo registrado en ESPERA. Recoger Almejas no activa; recoger Croquetas activa; recoger Lomo retira las cuatro unidades.

**R03 — solo montaditos:** mesa 8 sin cocina pendiente pide Lomo ×2: PREPARAR inmediato. Si el camarero marca pausa al enviar, se alcanza la activación pero se muestra PAUSA y no se puede recoger. Reanudar muestra PREPARAR. La pausa explícita prevalece: precisión adoptada del prototipo y del plan.

**R04 — cocina previa:** mesa 8 ya tiene Croquetas sin recoger y envía después solo Lomo. Lomo espera a esas Croquetas. «Solo montaditos» se interpreta respecto de los pendientes de la visita, no solo del último envío.

**R05 — varias comandas:** mesa 7 envía Almejas + Lomo y después Croquetas + Bacon. Recoger Almejas deja ambos lotes en ESPERA; recoger Croquetas activa ambos. Si un lote ya se había activado antes del segundo envío, sigue activado.

**R06 — independencia:** mesa 7 con Almejas + Lomo y mesa 8 con Croquetas + Bacon. Recoger Almejas activa solo Lomo de mesa 7.

**R07 — pausa:** pausar una mixta, recoger toda su cocina: activación alcanzada, pausa conservada y recogida bloqueada. Reanudar permite recoger. Reanudar antes de terminar cocina solo quita la pausa, no adelanta.

**R08 — adelantar:** con cocina pendiente y montaditos pausados, Marchar ahora activa y quita pausa. Las futuras consultas y nuevas comandas de cocina no revierten esa activación.

## Deshacer y visitas de mesa

Deshacer devuelve la línea recogida y toda su cantidad a pendientes. No elimina su registro ni olvida una activación alcanzada. Desde T19 se exige la versión exacta devuelta al recoger, visita abierta y una ventana de 120 segundos (valor de desarrollo). Cocina solo puede deshacer su propia recogida desde el mismo dispositivo y estación; el administrador puede deshacer otras dentro de esa ventana. Cada recogida y deshacer aumenta la versión: una recogida posterior no puede revertirse con un control antiguo. Se recupera desde el servidor un candidato propio tras recargar. Los conflictos se rechazan con aviso y sin escritura parcial.

**R09:** recoger última cocina activa Lomo; deshacer esa cocina vuelve a mostrar el producto, pero Lomo sigue PREPARAR. Si se pausa manualmente, se muestra PAUSA hasta reanudar o adelantar.

**R10:** recoger Lomo ×2 de un lote con Bacon ×3 pendiente y deshacer Lomo restaura solo Lomo ×2. Implementado en T09 y protegido con versión, permisos y ventana en T19.

Una visita o sesión agrupa las comandas de un mismo grupo de clientes. No se puede cerrar con productos pendientes. Cerrada sin pendientes, el siguiente grupo de esa mesa empieza una sesión nueva y no hereda bloqueos ni controles de lotes anteriores. No se intenta deducir una visita nueva por tiempo, por quedar cocina vacía o por recargar una PDA.

**R11:** mesa 7 con Lomo pendiente no puede cerrarse. Tras recoger todos sus productos se cierra y un nuevo grupo pide solo Bacon: PREPARAR inmediato sin relacionarlo con la visita anterior. Implementado en T14 mediante visitas identificadas y cierre explícito desde la PDA. Desde T20, las anulaciones autorizadas y auditadas dejan de contar como pendientes, conservando historia. No se borran líneas para forzar cierre ni se puede deshacer una recogida de una visita cerrada.

Cada borrador nuevo queda ligado a la visita y a la versión de mesa conocidas al empezar a editar. Si otra PDA abre o cierra esa mesa, el servidor rechaza el envío obsoleto y conserva el borrador para revisarlo antes de reenviar. No se reasigna silenciosamente a otra visita ni se reenvía automáticamente. La versión de mesa detecta incluso un ciclo de apertura y cierre entre dos lecturas.

Desde T15 las pantallas reciben solo líneas y lotes pendientes, cabeceras con pendientes y visitas abiertas. Recoger oculta la línea de ese estado, sin borrar su historia en SQLite. Deshacer en una visita abierta vuelve a mostrar la línea en su posición original. Se mantiene una revisión global persistente por transacción; las consultas no la modifican.

## Alcance de T01

Se fijan reglas y ejemplos; no se cambian servidor, interfaz, base de datos ni endpoints. T02 comprobará comportamiento existente y marcará explícitamente los objetivos que todavía fallan o carecen de mecanismo. No se considera un fallo inesperado que una prueba de objetivo conocido quede señalada como fallo esperado. Un error nuevo o una regresión sí detiene el avance hasta investigarlo.

## Anulaciones — decisión del restaurante para T20 (3 de noviembre de 2026)

Reglas autorizadas por el usuario e implementadas en T20 tras T16–T19:

- Pueden anular líneas el administrador y los camareros autenticados que tengan permiso de anulación. El servidor debe verificarlo también en peticiones directas. Elegir la vista PDA no concede permisos.
- La anulación afecta a una línea pendiente completa, con toda su cantidad, y conserva la identidad y el historial de esa línea. No equivale a recoger ni a borrar. No se introduce anulación parcial de unidades ni reversión de anulaciones en este ticket.
- Es obligatorio elegir uno de estos motivos: error de comanda, cancelación del cliente, producto agotado u otro. «Otro» requiere además una explicación no vacía.
- Registrar en la misma transacción usuario, mesa, visita, producto, cantidad, motivo y fecha/hora del servidor. Conservar también la identidad de línea, dispositivo y petición conforme a T18.
- Las líneas anuladas quedan excluidas de pendientes en PDA y ambas pantallas, del bloqueo de cierre y del cómputo de cocina pendiente. Siguen consultables en el historial; no se borran eventos anteriores.
- Anular la última línea pendiente de cocina NO activa automáticamente los montaditos que estaban esperando. Permanecen en espera hasta que el camarero los marche manualmente. Quitar pausa, consultar el estado, reiniciar o enviar otra comanda no debe activar indirectamente esos lotes por la anulación.
- Recoger realmente la última línea pendiente de cocina conserva la activación automática de los montaditos de esa visita. Una activación ya alcanzada nunca se revoca por anular otra línea. La pausa manual sigue prevaleciendo.
- Anular la última línea pendiente de montaditos finaliza el lote sin fingir una recogida; anular una línea conserva las demás pendientes.
- Si después de una anulación se añade nueva cocina pendiente y se recoge realmente su última línea, vuelve a aplicarse la regla de activación por recogida real. Una escritura que no sea esa recogida ni «Marchar ahora» no libera los lotes bloqueados por la anulación.

Casos de aceptación ejecutados con bases temporales en tests/test_cancel.py:

| Caso | Acción | Resultado exigido |
| --- | --- | --- |
| R12 | Mixta Almejas + Lomo; anular Almejas | Lomo sigue ESPERA, incluso tras GET, reanudar, otra escritura o reinicio; Marchar ahora permite recogerlo |
| R13 | Almejas + Croquetas + Lomo; anular Almejas y recoger Croquetas | La recogida real de la última cocina activa Lomo, conservando pausa manual si la hay |
| R14 | Anular Lomo de un lote Lomo ×2 + Bacon ×3 | Bacon sigue pendiente; se conserva Lomo ×2 anulado con sus datos de auditoría |
| R15 | Anular todos los pendientes de una visita | Se permite cierre explícito; la visita siguiente no hereda controles ni bloqueos |
| R16 | Sin sesión, cocina o camarero sin permiso intenta anular | Rechazo sin modificar líneas, lotes ni revisión operativa |
| R17 | Motivo vacío, desconocido u «otro» sin explicación | Rechazo sin escrituras parciales |
| R18 | Anulación simultánea con recogida o reintento de la misma petición | Un único resultado válido y trazable; no se sobrescribe una recogida ni se duplica la anulación |

R12–R18 superados por HTTP/SQLite, incluido reinicio real de proceso, rollback y conflicto concurrente. La interfaz PDA incluye selección de motivo, explicación obligatoria para «otro», confirmación de línea/cantidad y consulta paginada de historial; su lógica está comprobada en Node con DOM/red simulados. No se declara validación visual/táctil física: los intentos de Playwright no completaron la comprobación. Evidencia y limitaciones en PRUEBAS_T16_T20.md.

## Acceso y auditoría — T17/T18

Cinco camareros pueden tener identidades separadas. Solo camareros y administrador envían comandas, pausan, marchan y cierran mesas. Cocina general y montaditos recogen únicamente su estación; el administrador puede hacerlo en ambas. Anular exige además permiso específico para el camarero. Elegir una vista o modificar JavaScript no concede permisos en el servidor.

Las sesiones duran ocho horas, con cookie HttpOnly/SameSite Strict y CSRF; Secure está activado salvo demo loopback. El dispositivo es un identificador lógico del navegador, no una certificación física. Las credenciales se crean localmente con contraseña de 12–128 caracteres y hash scrypt; la demo genera claves aleatorias temporales. Cambiarlas revoca las sesiones previas. Cinco fallos de login sobre el mismo usuario/IP bloquean durante 60 segundos.

Las acciones de negocio confirmadas y las activaciones automáticas causadas registran actor, dispositivo, petición, entidad y hora en la transacción. Las acciones repetidas conservan recibo persistente por actor/petición y no duplican eventos. Los eventos antiguos mantienen autor desconocido en NULL; no se inventa identidad histórica. El administrador consulta la auditoría completa paginada y los camareros el historial de líneas por mesa. Reset HTTP está retirado y nunca borra auditoría.

## Excepción de prueba visual: DEMO local

Autorizada por el usuario tras T20, sin avanzar T21–T26. Está desactivada por defecto. Solo `run_demo.py --demo-local` puede prepararla al arrancar una base temporal nueva y escuchar en localhost; no se habilita desde HTTP, URL o dispositivo remoto. La cabecera identifica el modo y no pide credenciales. El usuario ficticio DEMO tiene permisos de prueba para las tres vistas y deja auditoría completa con dispositivo DEMO-local. Se conservan CSRF, revisiones, versiones de línea, visitas, transacciones, validaciones y reglas de anulación/activación; no se habilita reset. La sesión interna caduca a las ocho horas.

El modo normal conserva usuarios, contraseñas, sesiones y permisos de T17, sin excepción de acceso basada en URL o cabeceras. Para reactivarlo basta detener la demo y arrancar sin el argumento. Este modo visual no se publica mediante proxy o túnel ni se utiliza para pruebas físicas en LAN o servicio real.
