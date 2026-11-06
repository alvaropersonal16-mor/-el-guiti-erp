# El Guiti — análisis y plan de desarrollo

Actualización T23, 4 de noviembre de 2026: preparación técnica del piloto ampliada por petición del usuario a cinco PDA Android y tres puestos de preparación. Diseño de LAN/HTTPS, aislamiento de invitados, seguridad, hardware y checklist físico en PRUEBAS_T23.md. Implementadas copias SQLite verificadas, restauración solo a carpeta nueva con sesiones revocadas/instancia nueva y plantilla de backup deshabilitada; corregido rechazo de proxies en DEMO por HTTP real. Pruebas: 89 Python, 3 optimizadas, 2 scripts cliente y 12 archivos Chromium PASS; incluye ocho clientes autenticados, corte simulado, respuesta perdida tras commit, reinicio de proceso y restauración. T23 preparado y verificado en desarrollo; faltan programación operativa, destino/custodia externos y prueba física. No se han activado LAN, servicios ni tareas, ni tocado Ágora/Odoo. T24–T26 pendientes; sin commit/push.

Actualización 4 de noviembre de 2026 — T22: revisadas cocina general, montaditos y barra en Chromium real con tacto emulado, en 1920×1080, 2560×1440 y 1920×1200. Corregidos comentarios truncados, balanceo de columnas de cocina, legibilidad de bloqueados, identidad de comanda, acciones/hora/historial de barra y deshacer de ticket. Regresión: 81 tests Python, 3 optimizados, 2 scripts cliente y 11 archivos de navegador PASS. Evidencia, archivos, significado de recogida y límites en PRUEBAS_T22.md. T22 validado en navegador; pendiente comprobación física. T23–T26 pendientes. Las referencias anteriores a T22 como no iniciado son históricas. Sin TPV, Odoo, commit ni push.

Fecha de revisión: 3 de noviembre de 2026. Estado: T00–T20 completados en desarrollo; T21–T26 pendientes. Flask y Waitress ya estaban disponibles en .venv y se usaron sin descargas. T16–T20 se implementaron en orden; batería final: 66 tests OK y 3 de validación optimizada OK, con bases temporales. Lógica cliente comprobada en Node con DOM/red simulados; validación visual/táctil pendiente. Ver PRUEBAS_T16_T20.md e INFORME_T16_T20.md. INFORME_2026-11-03.md conserva el bloqueo anterior como registro histórico.

T21 (3 de noviembre): carta real importada y pizarra de cocina en tabla fija. Reparto cocina/montaditos/barra, productos importados y dudas en CARTA_T21.md. Nueva estación y rol barra (migración v8). Regresión: 80 tests OK; PDA móvil de un toque con notas (migración v9). No se ha avanzado T22–T26.

Pruebas de navegador de la PDA de tarjetas (3 de noviembre): 10 de 10 PASS en Chromium real con emulación táctil, incluida maquetación en seis tamaños de móvil; un bug de maquetación móvil corregido. Sin dispositivos físicos, otros navegadores ni login real. Ver PRUEBAS_NAVEGADOR_PDA.md. Ejecutar con `node tests/run_browser.js`.

Optimización de la PDA (3 de noviembre): cabecera fija de 195 a 44 px en móvil y tablet pequeña; mesa y categorías en una sola barra fija bajo la cabecera, siempre visible; en horizontal la cabecera se desplaza y quedan fijas la barra y la navegación inferior (48 px). Zonas táctiles ≥44 px y tarjetas ≥60 px. Las 10 pruebas de navegador siguen PASS (dos ejecuciones) y 80 tests Python OK. Ver PRUEBAS_NAVEGADOR_PDA.md.

TPV integral: análisis Odoo frente a desarrollo propio, arquitectura, decisiones pendientes (recogida de tickets de barra y cobro) y tickets TPV-00 a TPV-13 en PLAN_TPV.md. Sin implementación, migración ni conexión con Ágora. Recomendación provisional: no construir la facturación fiscal desde cero; evaluar Odoo para cobro/facturación con nuestra aplicación como capa de preparación, tras un spike (TPV-01). Pendiente de decisión del restaurante.

Regla confirmada para el futuro TPV (3 de noviembre): al enviar una comanda desde la PDA, todos sus productos se cargan de inmediato a la cuenta abierta de la mesa, estén o no preparados o entregados; preparación, entrega, facturación y cobro son estados independientes y las anulaciones autorizadas actualizan la cuenta conservando el historial. Incluida en el diseño de integración con Odoo y en las pruebas de aceptación AC-1 a AC-59 tras las decisiones D1–D4 y E1–E6 de PLAN_TPV.md (sección 3b) y en TPV-01, TPV-05 y TPV-07. Solo documentación: nada implementado, ni cuentas ni cobros.

Decisiones definitivas de El Guiti para el TPV (3 de noviembre, solo documentación, detalle en PLAN_TPV.md sección 3b): D1 la mesa que se marcha sin pagar deja su cuenta abierta y pendiente de resolución, sin cierre automático ni cobro registrado; D2 anular algo servido o cobrado solo lo autoriza el encargado o el administrador, con motivo y registro de usuario, fecha, producto, importe y operación, usando rectificación o devolución si ya está facturado o cobrado y sin borrar historial (los productos aún no recogidos mantienen las reglas de T20); D3 si una mesa pide tras pagar se crea una cuenta nueva dentro de la misma visita y la anterior queda cerrada con sus pagos; D4 precio unitario e impuestos quedan fijados al enviar cada comanda y todo cálculo es en céntimos. Preparación, entrega, facturación y cobro siguen siendo estados independientes. Se amplían las pruebas de aceptación de TPV-01 (AC-1 a AC-59) y se añaden los tickets TPV-14 (mesas sin pagar) y TPV-15 (anulación, rectificativa y devolución). Sin código, migraciones ni commit.

Segunda ronda de decisiones del TPV (3 de noviembre, solo documentación, PLAN_TPV.md sección 3b, E1–E6): una mesa puede liberarse con incidencia (visita «cerrada con incidencia») y su cuenta impagada permanece abierta y pendiente de resolución, asociada a su visita original; cualquier camarero puede señalar la incidencia y solo encargado o administrador resolverla, con motivo y auditoría; «encargado» es un permiso configurable sobre los usuarios, no un rol nuevo; las anulaciones autorizadas pueden ser parciales por unidades sin superar la cantidad pendiente y conservando movimientos e historial; los precios de la carta llevan IVA incluido y cada producto tendrá tipo fiscal configurable, pendiente de validación con el gestor; la cuenta se cierra sola al saldarse sin operaciones económicas pendientes, y la preparación o entrega pendientes no bloquean el cobro. Las pruebas de aceptación de TPV-01 llegan a AC-59 y se ha revisado la compatibilidad con P1 y P2 (ninguna decisión descarta un patrón; E1 y E4 son los puntos de mayor riesgo para P1). Sin código, migraciones ni commit. Nota: la regla actual de T20 (anulación solo de línea completa) cambiará a unidades solo cuando se implemente TPV-15.

TPV-01 (3 de noviembre, parcial, detenido a la espera de autorización): no se pudo levantar Odoo (no hay Docker, WSL con distribución ni PostgreSQL; disco C: con 6,1 GB libres) y se pide autorización para instalar. Hecho: inspección del entorno, verificación en fuentes oficiales, lectura del código de Odoo 19.0 centrada en E1/E4 y un prototipo desechable de P2 (carpeta `spike_tpv01/`, 21 tests OK, 54 de 59 AC con alcance anotado; 5 NO EJECUTADAS). P1 BLOQUEADA en las 59 pruebas. Recomendación provisional: P2, sujeta a la prueba real de Odoo. Informe y matriz en TPV_01_ODOO.md. Sin instalación, producción tocada, commit ni push.

TPV-01, ampliación (3 de noviembre, sin instalar): unidades del equipo revisadas (solo C: es utilizable; G: es Google Drive en FAT32 y D: un lector óptico; C: con 6,09 GB libres), ubicación propuesta `C:\Users\Usuario\odoo-spike\`, estimación de 2,2 a 4,0 GB estables y 3 a 5 GB de pico, y margen exigido de 12 GB libres (hay que liberar al menos 6 GB; decide el usuario, no se ha borrado nada). Reglas provisionales A (facturación independiente del cobro), B (devolución vinculada al pago original, compensación solo explícita) y C (T20 por unidades en cuentas parcialmente pagadas, sin saldos negativos ni alterar lo facturado) incorporadas a PLAN_TPV.md con pruebas AC-60 a AC-67 y comprobadas en el prototipo P2 (29 tests OK; 64 de 67 AC con alcance anotado; 3 NO EJECUTADAS). Incompatibilidad principal: P1 × B (el reembolso de Odoo se vincula a la línea, no al pago). Ver TPV_01_ODOO.md, secciones 10 y 11.: modo DEMO sin login, explícito en consola, solo localhost y base temporal, con actor DEMO y seguridad normal conservada. Regresión: 70 tests OK; cuatro específicos también OK con -O. Flujo de las tres vistas ejecutado en navegador local, sin validar hardware del restaurante. Ver PRUEBAS_DEMO_LOCAL.md. No avanza ningún ticket T21–T26.

Cierre de sesión del 2 de noviembre: documentación T00–T15 comprobada, batería repetida con 45 tests correctos, demo antigua de 8765 detenida y verificación final sin procesos Python de prueba ni pestañas Playwright abiertas. No existe guiti.db del proyecto. Resumen para retomar el 3 de noviembre desde T16 en `CONTINUAR.md`. Sin cambios de implementación, commit ni push durante el cierre.

Actualización T11–T15: consultas de solo lectura y transiciones transaccionales, revisión persistente y sincronización protegida, migraciones con copia previa, identidad de todas las comandas, visitas/cierre de mesa y estado operativo indexado. Resultado final: 45 tests correctos, sin omisiones, con ResourceWarning tratado como error; 8 pruebas de navegador PASS. Ver `PRUEBAS_T11_T15.md` y `BENCHMARK_T15.json`. Solo se han utilizado bases temporales.

Actualización T04–T10: validación estricta y optimizada, envíos idempotentes persistentes, recuperación del envío, borradores por mesa, actualización de PDA sin perder foco y recogidas táctiles por línea. Resultado final: 28 tests, 27 correctos y 1 omitido por T14, sin fallos esperados; 6 pruebas de navegador PASS. Ver `PRUEBAS_T04_T10.md` para evidencia, comandos, archivos y limitaciones. No se ha conectado con sistemas reales ni utilizado una base del bar.

Actualización T01–T03: implementados en orden bajo la petición de trabajo autónomo, sin confirmaciones entre ellos. Reglas y decisiones en `REGLAS.md`; resultados y límites en `PRUEBAS_T01_T03.md`. Batería final: 20 tests, 17 correctos, 2 fallos esperados de funcionalidades futuras y 1 omitido de sesiones; flujo en tres páginas de navegador correcto. Al cerrar aquel bloque no se había iniciado T04; la actualización T04–T10 anterior recoge el estado actual.

Actualización T00: el análisis inicial de las secciones 1–3 se conserva como registro histórico. Posteriormente se encontró Python en Laragon, se creó un entorno local y se verificó el flujo con bases temporales. Ver `LEEME.txt` para ejecución y `PRUEBAS_T00.md` para comandos, resultados y limitaciones. «Ticket 1» de la petición de implementación se interpreta como T00 por el objetivo explícito de arranque, no como T01.

## 1. Alcance y evidencias

Se han leído completos `server.py`, `index.html` y `LEEME.txt`. No hay pruebas, configuración de dependencias, migraciones ni base de datos en la carpeta inicial. No se encontraron instrucciones AGENTS.md en la carpeta ni en su padre inmediato.

Solo se añade este documento. No se ha cambiado la aplicación ni creado una base de datos del restaurante.

**Límite de la comprobación:** no se ha podido ejecutar Python. `python.exe` y `python3.exe` resuelven a los alias de WindowsApps y su ejecución falla con «El sistema no tiene acceso al archivo»; no se encontró `py` ni una instalación en las ubicaciones habituales consultadas. La batería HTTP preparada no llegó a ejecutarse. Por tanto, los comportamientos del servidor descritos abajo se deducen del código, no son resultados de pruebas de integración.

Sí se ha ejecutado con Node el JavaScript extraído del HTML, sin modificarlo, usando un DOM y respuestas de red simulados:

- La sintaxis JavaScript es válida.
- Cambiar de mesa 1 a mesa 2 conserva el carrito de Almejas ×2 y lo asocia a la mesa 2.
- Con `dirty=true`, `refresh(false)` actualiza los datos internos pero no llama a `render()` en PDA: contador observado, 0.

Estas pruebas no sustituyen la validación en navegador, pantallas táctiles, red real ni dispositivos simultáneos. Los archivos leídos como UTF-8 muestran correctamente los acentos y emojis; la visualización inicial incorrecta en terminal no demuestra un error del proyecto.

## 2. Qué contiene y qué contempla actualmente

| Área | Comportamiento encontrado | Validación pendiente |
| --- | --- | --- |
| Servidor | Python estándar, `ThreadingHTTPServer`, puerto 8765, escucha en todas las interfaces | Arranque y HTTP reales |
| Persistencia | SQLite local `guiti.db`, tablas `orders`, `batches`, `events`; escrituras dentro de transacciones | Reinicio, rollback y recuperación |
| PDA | Selector de 35 mesas, carta provisional de 15 productos, cantidades y envío | Flujo táctil y 5 camareros |
| Cocina general | Fila por producto; líneas por ID de llegada; casillas con mesa y cantidad; recogida completa de una línea | Renderizado, toque y orden bajo concurrencia |
| Montaditos | Una tarjeta por lote/comanda con mesa y cantidades, ordenada por ID de llegada | Legibilidad y recogida independiente |
| Activación automática | `reconcile()` cuenta todos los productos de cocina pendientes de la mesa, incluso de otras comandas; activa cuando no queda ninguno | Casos de varias comandas de una mesa |
| Activación persistente | Solo se revisan lotes con `activated=0`; pedidos nuevos o deshacer no desactivan los ya activados | Pruebas de regresión |
| Solo montaditos | Se activa al enviar si no hay cocina pendiente previa en esa mesa; la pausa manual sigue bloqueando | Aclarar excepción de pausa y pendientes previos |
| Control PDA | Pausar, quitar pausa y «Marchar ahora»; adelantar activa y elimina la pausa | Operaciones simultáneas |
| Recogida y deshacer | Cocina retira una línea entera; montaditos retira todo el lote; deshacer revierte lo correspondiente | Corregir alcance de montaditos |
| Sincronización | Cada navegador consulta `/api/state` cada segundo | Latencia y pérdida de Wi-Fi |

No hay integración TPV/Ágora ni funciones de cobro. No se incluyen en el alcance inicial.

## 3. Errores y limitaciones

### Prioridad alta

1. **Recogida de montaditos demasiado amplia.** En `/api/pick`, una línea de montaditos provoca un UPDATE de todos los montaditos del lote; en la interfaz se pulsa la tarjeta completa. Lomo ×2 y bacon ×3 desaparecen juntos. El requisito de recoger cada producto completo y permitir salidas separadas se interpreta como recogida por línea también aquí. Mantener agrupación visual por comanda, pero retirar solo la casilla tocada; cerrar el lote cuando no queden líneas. Validar esta interpretación con el restaurante antes del ticket correspondiente.
2. **Duplicados de comandas.** No hay identificador de petición ni bloqueo del botón mientras se envía. Doble toque o reintento tras una respuesta perdida puede insertar dos comandas. Un bloqueo visual por sí solo no basta.
3. **Carrito y mesa.** La prueba JavaScript confirma que cambiar de mesa conserva todos los productos. Facilita envíos a la mesa equivocada. No hay borradores separados por mesa; recargar pierde el carrito.
4. **PDA con información visible antigua.** La prueba confirma que editar productos o pausa pone `dirty=true` y detiene el repintado por polling. Los controles visibles de montaditos pueden quedarse desactualizados indefinidamente mientras se edita.
5. **Archivos privados potencialmente descargables.** `SimpleHTTPRequestHandler` sirve la raíz del proyecto y ahí se guarda SQLite. Al existir `guiti.db`, la ruta `/guiti.db` queda expuesta por diseño. También se sirven fuentes y futuros archivos no aislados. Pendiente reproducir por HTTP con datos temporales.
6. **Sin permisos.** Cualquier cliente con acceso al servidor puede enviar, recoger, deshacer, pausar, adelantar o ejecutar `/api/reset`, que borra pedidos, lotes y eventos sin autenticación. No existe identificación de los 5 camareros.
7. **Validación frágil.** Se usa `assert` para validar y Python con `-O` lo elimina. `int()` trunca decimales y acepta ciertos booleanos. Un elemento `null` en `items` produce TypeError y devuelve 400; un elemento lista puede producir TypeError igualmente; estructuras como `items` con elementos numéricos también deben cubrirse. Un cuerpo JSON raíz que sea lista puede acabar en TypeError y un número raíz también; no hay contrato uniforme ni límites de tipos explícitos. Algunos casos como `Infinity` convertido a entero producen OverflowError y terminan en 500. Deben verificarse respuestas con casos concretos, sin asumir que todos los errores están cubiertos.

### Fiabilidad y mantenimiento

8. Los refrescos pueden solaparse; no hay timeout, cancelación ni versión de estado para evitar pintar una respuesta antigua después de otra nueva. El indicador dice «Sincronizado» tras un GET, aunque la PDA no se repinte.
9. Sin conexión se conservan casillas antiguas y controles disponibles. No hay cola fiable ni aviso de antigüedad; una escritura cuyo resultado no llega queda con resultado incierto. No existe operación offline garantizada.
10. Se devuelve todo el histórico de pedidos y lotes cada segundo. Crece sin límite y la interfaz filtra repetidamente listas completas. No se ha medido capacidad para 7 dispositivos o un servicio completo.
11. `RLock` protege solo un proceso. Es una base útil para este prototipo, pero no prueba seguridad con varios procesos ni sustituye restricciones de SQLite. No hay claves foráneas declaradas, índices específicos ni versiones de esquema; `batch=0` se utiliza para comandas sin montaditos.
12. Las comandas solo tienen entidad propia cuando incluyen montaditos. Faltan una cabecera común y una sesión de mesa: reutilizar una mesa puede mezclar pendientes antiguos con clientes nuevos.
13. GET `/api/state` modifica estado mediante `reconcile()`. `/api/undo` no reconcilia directamente; al deshacer un lote aún no activado, la activación puede depender del siguiente GET. Conviene centralizar las transiciones en las escrituras.
14. Pausa y activación son dos banderas: un lote puede estar activado y pausado. No es necesariamente un error: permite reanudar sin olvidar que se activó. Hay que documentar transiciones y dar prioridad a la pausa manual; nunca confundirla con una pausa automática.
15. «Quitar pausa» no fuerza preparación si aún queda cocina y el lote nunca se activó. «Marchar ahora» sí la fuerza. La distinción existe, pero requiere comprobación con usuarios.
16. Deshacer depende de `lastPicked` en memoria de cada navegador: se pierde al recargar, no identifica autor y puede restaurar un lote entero. No tiene control de versión ni ventana de validez. Los eventos solo exponen los últimos 20 y no registran usuario o petición.
17. Las filas de cocina usan `flex-wrap`: con muchos pedidos saltan a otra línea. Las tarjetas de montaditos también se envuelven. Hay que acordar desbordamiento, tamaños táctiles y cómo garantizar que no queden pedidos invisibles.
18. La PDA permite incrementar cantidades por encima de 99, aunque el servidor las rechaza. No hay anulación, corrección de una comanda enviada, cierre de mesa, carta editable, copias de seguridad, restauración, arranque automático ni contingencia documentada.
19. `http.server` es un servidor de prototipo; no se recomienda para producción según la documentación oficial. No hay HTTPS ni protección de sesión; el despliegue operativo necesita límites de red y protección de acceso.

## 4. Reglas propuestas para fijar con ejemplos

- **Unidad de recogida:** una línea de producto con toda su cantidad. Una comanda puede conservar otras líneas pendientes, incluidos otros montaditos. No se introduce recogida parcial de unidades.
- **Agrupación:** pantalla 1 mantiene tarjetas por comanda y mesa; dentro, casillas independientes. Pantalla 2 mantiene una fila por producto y casillas por línea, de izquierda a derecha según secuencia de entrada del servidor.
- **Ámbito automático:** todos los productos de cocina pendientes de la misma sesión de mesa, aunque lleguen en comandas diferentes. No esperar a otros montaditos.
- **Activación irreversible automáticamente:** al recoger la última línea de cocina se marca activación en la misma transacción; nuevas comandas o un deshacer posterior no la revocan.
- **Pausa manual independiente:** prevalece sobre PREPARAR. Reanudar recupera la activación ya alcanzada; si nunca se alcanzó, espera a cocina. Adelantar activa y quita la pausa.
- **Solo montaditos:** con mesa sin otros productos pendientes, preparación inmediata salvo pausa manual explícita. Si hay cocina previa pendiente de esa mesa, se espera conforme a la regla global. Confirmar estas dos excepciones en T01.
- **Mesa nueva:** cerrar una sesión solo sin pendientes; una nueva sesión no hereda pedidos del grupo anterior. La forma de resolver pendientes por error se definirá con las anulaciones.

## 5. Arquitectura propuesta

Un único PC del restaurante conectado por cable al router ejecuta un servidor Python y guarda SQLite en disco local. Cinco PDA y dos pantallas abren la misma aplicación web por la red local. El servicio debe funcionar sin Internet; el PC y la Wi-Fi siguen siendo necesarios. IP reservada en el router y acceso limitado a la red del restaurante.

Conservar HTML/CSS/JavaScript y las reglas aprovechables de Python. Separar gradualmente las reglas de negocio del transporte HTTP y la persistencia, con pruebas antes de mover código. Propuesta de destino: Flask para rutas y sesiones, Waitress como servidor compatible con Windows, SQLite mediante `sqlite3`. Es una sustitución acotada del transporte, no una reescritura de pantallas ni del sistema. No requiere React, nube, Redis, Docker ni WebSockets inicialmente.

El servidor es la única autoridad sobre órdenes, activaciones y permisos. Cada acción usa una transacción que cambia las líneas, recalcula activaciones, escribe auditoría y aumenta una revisión. Un ID único por envío evita duplicados, con restricción UNIQUE y respuesta recuperable. Una revisión por entidad permite detectar controles antiguos y deshacer incompatibles. Mantener un solo proceso de aplicación inicialmente; medir antes de ampliar.

SQLite permanece en el PC, nunca en una carpeta compartida para que las PDA la abran. Índices por sesión, estado, producto y secuencia; claves foráneas activadas por conexión, migraciones versionadas y backups consistentes mediante la API de SQLite. Evaluar WAL y tiempos de espera durante pruebas, sin asumir que resuelven todos los conflictos.

Mantener polling de 1 segundo para empezar: con 7 dispositivos son aproximadamente 7 lecturas por segundo. Es una hipótesis razonable, no una medición de capacidad. Devolver solo estado operativo y revisión, una petición pendiente por cliente, descartar respuestas antiguas y mostrar última sincronización. Objetivo inicial: actualizaciones visibles en menos de 2 segundos en la LAN estable; medir percentiles y revisar el objetivo con uso real. SSE quedaría como mejora solo si las medidas lo justifican.

Separar estado de servidor y borradores locales por mesa. No aceptar como confirmado un pedido sin respuesta o reconciliación por ID. En desconexión, mostrar el estado como antiguo, conservar el borrador y bloquear acciones cuya confirmación no pueda garantizarse; no prometer envíos offline en la primera versión.

Entidades de destino: producto estable con ID; sesión de mesa; comanda para cualquier combinación de productos; líneas con cantidad y recogida; lote de montaditos asociado; usuario/dispositivo; acción idempotente; evento de auditoría. Mantener la activación alcanzada separada de la pausa manual. Migrar los datos existentes con copia y verificación, sin borrar historia.

Acceso por camarero y dispositivos de cocina, con permisos aplicados en servidor; administración restringida. Solo servir una carpeta pública explícita. Proteger sesiones y acceso en el despliegue local con HTTPS configurado para los dispositivos antes del uso real. Preparar recuperación tras reinicio, backup externo al PC y procedimiento de comandas en papel si falla el servidor o la red. No se propone alta disponibilidad inicial.

Los componentes propuestos no requieren licencias de pago: Python usa su licencia PSF, SQLite es de dominio público, Flask usa BSD-3-Clause y Waitress ZPL-2.1. Conservar sus avisos y revisar las versiones concretas al fijar dependencias. Hardware, mantenimiento o un sistema operativo ya instalado son costes distintos.

Fuentes oficiales consultadas para la propuesta:

- Python y licencias: https://www.python.org/about/legal/
- Advertencia de `http.server`: https://docs.python.org/3/library/http.server.html
- Adecuación de SQLite: https://www.sqlite.org/whentouse.html
- SQLite, dominio público: https://www.sqlite.org/copyright.html
- Waitress en Windows: https://flask.palletsprojects.com/en/stable/deploying/waitress/
- Licencias de Flask y Waitress: https://github.com/pallets/flask/blob/main/LICENSE.txt y https://github.com/Pylons/waitress/blob/main/LICENSE.txt

## 6. Tickets pequeños y ordenados

T00–T20 están **completados en desarrollo**; T21–T26 siguen pendientes. Los bloques se ejecutaron en orden sin revisión intermedia por petición expresa del restaurante. Se detiene el trabajo tras T20, sin autorización de producción. Si un ticket crece, dividirlo antes de implementarlo.

| Ticket | Cambio concreto | Criterio de aceptación / comprobación | Depende de |
| --- | --- | --- | --- |
| T00 | Preparar ejecución reproducible del prototipo — CERRADO | Verificado: Python 3.13.0 local, instalador, demo temporal, 3 tests HTTP/SQLite/arranque y flujo en 3 páginas de navegador; evidencia en PRUEBAS_T00.md | — |
| T01 | Fijar reglas con ejemplos — CERRADO | REGLAS.md fija R01–R11, estados y decisiones de desarrollo bajo la autorización de trabajo autónomo; regresión T00: 3 tests OK; sin cambios funcionales | T00 |
| T02 | Crear pruebas de reglas actuales y objetivo — CERRADO | 17 tests: 14 correctos, 2 fallos esperados T09/T19 y 1 omitido T14; sin regresiones T00. tests/test_rules.py y REGLAS.md identifican los objetivos pendientes | T01 |
| T03 | Limitar archivos públicos — CERRADO | Lista explícita de HTML; 50 subcasos GET/HEAD de rutas privadas bloqueados; 20 tests finales sin regresiones nuevas y flujo completo de navegador correcto. PRUEBAS_T01_T03.md | T02 |
| T04 | Validar explícitamente entradas — CERRADO | 23 tests sin regresiones nuevas; 3 de validación también pasan con Python -O. Tipos estrictos, JSON, límites, controles y cuerpos grandes rechazados sin escrituras parciales. tests/test_validation.py | T03 |
| T05 | Hacer idempotente el envío en servidor — CERRADO | 27 tests sin regresiones nuevas. ID obligatorio, registro UNIQUE y resultado en la misma transacción; concurrencia, 409 al cambiar contenido y reintento tras reiniciar realmente el proceso comprobados | T04 |
| T06 | Proteger envío y borrador de PDA — CERRADO | 27 tests de servidor sin regresiones nuevas y browser_t06.js PASS: doble llamada, respuesta perdida tras commit, recarga, ID/borrador preservados y reintento sin duplicados. Envío se guarda antes de POST | T05 |
| T07 | Separar borradores por mesa — CERRADO | browser_t07.js PASS: productos/pausa independientes, mesa seleccionada y borradores restaurados tras recarga, confirmar mesa 2 conserva mesa 1 y no reenvía. T06 repetido y 27 tests sin regresiones nuevas | T06 |
| T08 | Actualizar montaditos en PDA mientras se edita — CERRADO | browser_t08.js PASS: cocina recoge desde otra página y PDA muestra PREPARAR manteniendo nodo/foco, mesa 9, Croquetas x2 y pausa del borrador. T06/T07 repetidos; 27 tests sin regresiones nuevas | T07 |
| T09 | Recoger una línea de montaditos en servidor — CERRADO | 27 tests: 26 correctos y 1 omitido T14, sin fallos esperados restantes. Lomo x2 conserva Bacon x3, recogida repetida no afecta al resto, última línea cierra lote y deshacer solo restaura la indicada | T02, T08 |
| T10 | Casillas táctiles de montaditos — CERRADO | browser_t10.js PASS con tacto emulado: mesa/cantidades visibles, espera/pausa bloquean, cada botón retira solo su producto, última línea elimina tarjeta y deshacer restaura una línea. Smoke y T06–T08 repetidos; 28 tests, 1 omitido T14 | T09 |
| T11 | Formalizar transiciones en escrituras — CERRADO | 31 tests: 30 correctos y 1 omitido T14; GET de solo lectura, reconciliación común en transacción de escritura, rollback de recogida/activación/eventos y cierre explícito SQLite verificados, con ResourceWarning tratado como error | T10 |
| T12 | Controlar respuestas antiguas y desconexión — CERRADO | 32 tests (1 omitido T14) y 7 pruebas de navegador PASS. Una consulta pendiente, timeout, revisión persistente, respuesta anterior descartada tras escritura y acciones bloqueadas offline conservando borrador; regresiones de recuperación sin duplicados superadas | T11 |
| T13 | Añadir identidad de comanda y migraciones — CERRADO | 37 tests (1 omitido T14). ID común para cualquier comanda, migración v1 transaccional con copia previa; conserva campos/estados, agrupa por evidencia de envío/lote, marca identidades antiguas no recuperables, verifica versión, repetición y rollback | T12 |
| T14 | Incorporar sesión y cierre de mesa — CERRADO | 40 tests sin omisiones y 8 pruebas de navegador PASS. Sesiones únicas abiertas por mesa, cierre solo vacío, cocina previa de la visita condiciona lotes, nueva visita independiente, envío obsoleto y deshacer de visita cerrada bloqueados; migración v2 | T13 |
| T15 | Acotar estado e indexar consultas — CERRADO | 45 tests correctos y 8 pruebas de navegador PASS. Estado operativo sin líneas/lotes/comandas retirados ni visitas cerradas, 35 versiones de mesa y 20 eventos como máximo; índices parciales y migración v3. Comparación con 30.000 líneas históricas: 7.671.268 a 2.097 bytes; mediana local de lectura/JSON activo 0,674 ms | T14 |
| T16 | Sustituir transporte por Flask y Waitress — CERRADO | 45 tests OK sobre Flask 3.1.3/Waitress 3.0.2 en Windows; públicos restringidos, errores controlados, dependencias fijadas y ocho licencias incluidas. PRUEBAS_T16_T20.md | T15 |
| T17 | Identificación y permisos — CERRADO | 49 tests OK: cinco camareros, roles, sesiones, CSRF y estación; reset retirado, alta local y login/logout. PRUEBAS_T16_T20.md; comprobación física pendiente | T16 |
| T18 | Auditoría de acciones — CERRADO | 52 tests OK; actor/dispositivo/petición/entidad persistentes, recibos idempotentes, historial paginado de administrador y rollback. PRUEBAS_T16_T20.md | T17 |
| T19 | Deshacer seguro — CERRADO | 55 tests OK; versión, autor/dispositivo, ventana 120 s y visita abierta; conflictos rechazados sin revocar activación. PRUEBAS_T16_T20.md | T18 |
| T20 | Anulación de línea — CERRADO | R12–R18 OK, 66 tests finales y 3 optimizados; permiso específico, motivo, auditoría completa, historial conservado y pendientes filtrados; anular última cocina no activa, recoger realmente sí. Reinicio real y conflictos concurrentes probados. PRUEBAS_T16_T20.md | T19 |
| T21 | Incorporar carta real con IDs estables — IMPLEMENTADO, PENDIENTE DE REVISIÓN DEL RESTAURANTE | Carta importada de mybakarta (113 productos: 28 cocina, 32 montaditos, 53 barra), IDs c001–c113, pedidos antiguos conservados, pantalla de barra por tickets y migración v8 (rol barra); 80 tests OK; PDA móvil de un toque con notas (migración v9). Falta tu revisión de las dudas de CARTA_T21.md; el activo/inactivo de producto no se ha implementado. Pizarras de cocina (tabla fija) y barra (tickets) hechas, validación táctil real en T22 | T20 |
| T22 | Revisar las tres pantallas de preparación — VALIDADO EN NAVEGADOR | Chromium real, 3 resoluciones, 28 envíos simultáneos; orden, comentarios, tacto, espera/pausa, recogidas, historial y recarga OK. PRUEBAS_T22.md. Pendiente validación física | T21 |
| T23 | Preparación técnica del piloto y copias — VERIFICADO EN DESARROLLO | Copia con actividad, integridad/hash/referencias, restauración a destino nuevo, datos/recibos conservados y sesiones revocadas. Ocho clientes autenticados, reinicio/reintento y plan de red/hardware/checklist. PRUEBAS_T23.md; programación operativa y pruebas físicas pendientes | T22 |
| T24 | Preparar despliegue local y recuperación | IP reservada, HTTPS confiable, acceso restringido, arranque automático tras reinicio, recuperación documentada y alternativa en papel ensayada | T23 |
| T25 | Prueba de 5 PDA y 2 pantallas | Pedidos concurrentes, misma mesa, doble toque, pausas simultáneas, caída de Wi-Fi y reinicio; sin pérdida ni duplicación y objetivo de sincronización medido | T24 |
| T26 | Piloto supervisado antes de servicio real | Completar checklist acordado, probar restauración y contingencia, recoger incidencias y aprobar explícitamente el paso a uso operativo | T25 |

T16 debe preservar reglas y esquema, evitando una sustitución global del proyecto. Si necesita más de una sesión de trabajo, separar extracción de reglas, adaptación HTTP y despliegue en subtickets revisables. T17 también puede dividirse en identificación y permisos. No añadir funciones de cobro o integración TPV sin tickets específicos.

## 7. Forma de trabajar a partir de aquí

Siguiente ticket pendiente: T22 (T21 implementado, a falta de la revisión de CARTA_T21.md). Desarrollo detenido tras T20 conforme a la última petición. El bloqueo de dependencias anterior quedó resuelto al encontrarlas ya instaladas; no se realizó ninguna descarga nueva. T16–T20 tienen implementación y pruebas documentadas. No se autoriza producción. No marcar como validado un comportamiento deducido únicamente del código ni una simulación como prueba física. No utilizar datos reales para pruebas destructivas; reset HTTP se ha retirado.

T00–T20 se han ejecutado por petición explícita del restaurante. T21–T26 tienen una lista de preparación documental en PREPARACION_T21_T26.md, sin implementación adicional en este bloque ni validaciones físicas ni aprobación operativa.

Hallazgo adicional de T00 resuelto en T11: conexiones SQLite con cierre explícito y rollback probado. La batería final pasa tratando ResourceWarning como error. Los informes de bloques anteriores conservan el hallazgo como registro histórico.
