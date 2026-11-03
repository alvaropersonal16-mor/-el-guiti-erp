# Informe T11–T15 — El Guiti

Fecha: 2 de noviembre de 2026. Trabajo autónomo en orden. Los cinco tickets están cerrados para su alcance verificado. Se detiene el desarrollo en T15: T16 y posteriores no se han iniciado. Sin commit ni push, sin Ágora, sin sistemas ni bases reales del restaurante.

## Tickets y resultados

| Ticket | Cambio | Verificación al cerrar el ticket |
| --- | --- | --- |
| T11 | Reconciliación común al final de cada escritura dentro de BEGIN IMMEDIATE. GET usa transacción de lectura con query_only. Cierre explícito de conexiones SQLite, commit/rollback y limpieza deterministas. | 31 tests: 30 correctos y 1 omitido T14. Fallo simulado después de activar revierte recogida, activación y eventos; GET no repara ni modifica un lote artificialmente desactivado; deshacer no revoca activación. ResourceWarning tratado como error. |
| T12 | Revisión global persistente e identidad de base. Una consulta pendiente por página; timeout GET/API de 4 s y envío de 10 s. Invalidación de lecturas iniciadas antes de una escritura confirmada y rechazo de revisiones inferiores. Desconexión/antigüedad visibles, acciones bloqueadas conservando borradores. | 32 tests y 7 pruebas de navegador PASS: lectura retenida durante un envío no sustituye el nuevo estado, máximo una consulta pendiente, revisión inferior rechazada, timeout, offline y recuperación sin envío automático/duplicado. |
| T13 | Cabecera e ID para cualquier comanda, incluidas las de cocina sin montaditos. Módulo de migraciones con copia previa, transacción, user_version, registro de versiones y comprobación de claves foráneas. | 37 tests: 36 correctos y 1 omitido T14. Ejemplos conservan IDs originales, cantidades, marcas de recogida, pausas y activaciones. Repetir migración no cambia datos ni crea otra copia. Fallo simulado revierte DDL/datos. Esquema futuro rechazado. |
| T14 | Visita abierta única por mesa, apertura al primer envío y cierre explícito solo sin pendientes. Activación por visita, no por número de mesa aislado. Deshacer de visita cerrada y pedidos de visita obsoleta rechazados. Botón Cerrar mesa añadido en la cabecera de la PDA, conservando el diseño. | 40 tests, todos correctos, y 8 pruebas de navegador PASS. R11 deja de estar omitida. Dos visitas sucesivas independientes; cocina previa de la misma visita condiciona montaditos; cierre con pendientes y mesa equivocada bloqueados. |
| T15 | Estado público operativo filtrado, índices parciales, migración v3 y medición con histórico sintético. Versiones acotadas de mesa y borradores ligados a visita/versión para detectar cierres entre lecturas, incluso volver a quedar vacía. | Resultado final: 45 tests correctos, sin omisiones, y 8 pruebas de navegador PASS. Comparación con lectura histórica, orden después de deshacer, SQL indexado, historial conservado y petición obsoleta sin escrituras. |

La revisión final amplió la protección de T14: no basta con ligar únicamente la petición ya enviada; también el borrador local debe conservar la visita conocida al empezar a editar. Si otra PDA cierra esa visita, el borrador no se asocia silenciosamente a la siguiente. Se rechaza el envío, se conserva el carrito y el camarero revisa antes de volver a pulsar Enviar. Las versiones de mesa detectan también abrir y cerrar entre dos consultas, cuando ambas observan que no hay visita abierta.

## Comandos ejecutados

```powershell
.\.venv\Scripts\python.exe -W error::ResourceWarning -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -O -W error::ResourceWarning -m unittest discover -s tests -p test_validation.py -v
.\.venv\Scripts\python.exe tests\benchmark_t15.py
```

Entorno: Windows, `.venv` local existente, Python 3.13.0, SQLite 3.45.3. Sin nuevas dependencias ni cambios globales.

Batería final completa: **45 tests, OK**, aproximadamente 31 segundos. Subconjunto con optimización: **3 tests, OK**. Los registros regenerables están en `tests/resultado_t11.log` a `resultado_t15.log` y `resultado_t15_optimizado.log`, excluidos de Git. No quedan fallos esperados, omisiones ni avisos de conexiones SQLite abiertas en estas pruebas.

## Sincronización y desconexión

`app_meta` conserva revisión e identidad de base. Una escritura confirmada aumenta la revisión una vez, en la misma transacción que sus cambios y eventos. Fallos, GET y reintentos de envío ya confirmado no la aumentan. El estado se obtiene en una única transacción de lectura coherente.

La PDA y cocina mantienen una única lectura pendiente, con plazo de espera y refresco forzado posterior si se confirmó una escritura durante ella. La respuesta anterior se descarta por generación de lectura; una revisión menor tampoco sustituye la conocida. Si cambia la identidad de la base se bloquean acciones hasta recargar, en lugar de mezclar ambas bases.

Ante falta de conexión o estado demasiado antiguo se bloquean envío, recogida, pausa, adelanto, cierre y deshacer. El formulario sigue permitiendo conservar el borrador. Se muestra la antigüedad de la última sincronización. No hay cola offline ni reenvío automático. Los pedidos de resultado incierto conservan su identificador para reintentar; recogidas y otras acciones requieren comprobar el estado al reconectar.

## Identidad, visitas y contrato de API

- `command_headers` identifica todos los envíos; líneas y lotes referencian su cabecera.
- `table_sessions` identifica visitas. Un índice único parcial impide dos abiertas para la misma mesa.
- `table_epochs` contiene exactamente 35 versiones de mesa, que cambian al abrir/cerrar o resetear. Evita confundir dos situaciones de mesa vacía separadas por una visita.
- Una comanda nueva declara `request_id`, `session_id` esperado (null si no hay visita) y `table_version` de la lectura usada por su borrador. La PDA los incluye automáticamente. Deben obtenerse del estado, no fijarse siempre a cero.
- `/api/close-table` recibe `table` y `session_id`; valida visita abierta correspondiente y ausencia de cualquier línea pendiente. El botón también se deshabilita con borrador local, pero la restricción de productos siempre se comprueba en servidor.
- Una visita cerrada nunca se reabre mediante deshacer. Repetir un envío previamente confirmado conserva el resultado original aunque su visita ya esté cerrada, sin crear otra visita ni líneas.
- Un rechazo `session_conflict` no deja escrituras parciales. El cliente conserva el carrito, refresca y solicita revisión manual antes de un nuevo envío; no cambia de identidad y reenvía automáticamente.

El contrato conserva los resultados idempotentes antiguos. Una petición antigua ya registrada puede recuperar su resultado aunque no incluya los nuevos campos; una petición nueva sin ellos se rechaza. Las columnas originales de líneas y lotes se conservan.

## Migraciones y conservación de datos

Esquema actual: **versión 3**, verificado mediante PRAGMA user_version y schema_migrations.

1. **v1:** cabeceras de comanda y referencias. Recupera agrupaciones con evidencia fiable en los IDs de resultado de envíos o en lotes existentes. Para líneas antiguas sin identidad recuperable no inventa agrupaciones por proximidad de tiempo: las marca como `legacy_inferred`.
2. **v2:** visitas y relación con cabeceras/lotes. Como el prototipo antiguo no conservaba visitas, se crea una visita abierta por mesa con datos existentes; no se inventa una separación histórica que no puede recuperarse.
3. **v3:** índices operativos y versiones acotadas de mesa. Incluye índices de líneas pendientes por ID/comanda, cabeceras por visita, lotes pendientes y visitas abiertas.

Antes de migrar una base existente del prototipo se crea una copia consistente mediante SQLite backup junto a ella, con sufijo `.migration-vN-UUID.bak`. Todo el cambio de esquema/datos/versiones se confirma o revierte en una transacción. Un esquema posterior al soportado se rechaza. Se verificaron saltos desde esquema antiguo sin versión, desde v1 y desde v2; también el fallo y reintento de la migración de índices. Las copias y fuentes no son accesibles por HTTP.

Solo se han migrado bases temporales de ejemplo. Esto no constituye aprobación para migrar una base del restaurante ni sustituye el ensayo de restauración operativo de T23.

Los tres servidores de navegador del bloque finalizaron con código 0 y `TEMP_REMOVED`. Se cerraron sus páginas de prueba. La comprobación final `Test-Path .\guiti.db` devolvió False.

## Estado operativo y medida T15

`/api/state` devuelve únicamente líneas y lotes sin recoger de visitas abiertas, cabeceras con líneas pendientes y visitas abiertas. Conserva revisión, identidad de base, carta, 35 versiones de mesa y un máximo de 20 eventos recientes de diagnóstico. Los pedidos recogidos y visitas cerradas permanecen en SQLite.

Una lectura histórica interna `state(history=True)` sirve para comprobaciones de conservación y comparación; no existe una ruta pública para habilitarla. Se verificó que añadir `?history=true` no expone historia. Los fixtures de reglas consultan además esa lectura interna para inspeccionar recogidas y visitas cerradas; las pruebas específicas de estado, el smoke HTTP y todas las pantallas verifican el contrato operativo público. Deshacer devuelve la línea al estado activo en su posición original.

Medida guardada en `BENCHMARK_T15.json`, 7 muestras de lectura y serialización JSON en este PC:

| Magnitud | Lectura histórica completa | Estado activo |
| --- | ---: | ---: |
| Líneas | 30.003 | 3 |
| Cabeceras | 10.001 | 1 |
| Lotes | 10.001 | 1 |
| Visitas | 1.001 | 1 |
| JSON, bytes | 7.671.268 | 2.097 |
| Mediana, ms | 198,856 | 0,674 |
| Máximo observado, ms | 202,068 | 7,848 |

El histórico sintético tiene 30.000 líneas recogidas, 10.000 comandas y 1.000 visitas cerradas; no son cifras del restaurante. EXPLAIN QUERY PLAN confirma uso de `idx_orders_live_id`, búsquedas de cabecera por clave primaria y del índice de visitas abiertas. Las pruebas comparan líneas/cantidades/orden/revisión con una referencia histórica y confirman que ninguna fila se elimina. Las medidas incluyen lectura y JSON; no incluyen HTTP, Wi-Fi, coste de navegador ni carga de siete dispositivos. No se presenta esta medida como una garantía de latencia de producción.

## Navegador

Se repitieron las ocho funciones Playwright sobre una demo nueva con base temporal y puertos libres, en contextos aislados:

- `browser_smoke.js`: PASS, PDA y ambas cocinas, recogidas completas y activación automática. Adaptado al estado operativo final: 3 líneas creadas y 0 pendientes.
- `browser_t06.js`: PASS, doble llamada, respuesta perdida tras commit, recarga y reintento sin duplicados.
- `browser_t07.js`: PASS, borradores por mesa, pausa y recarga sin envíos automáticos.
- `browser_t08.js`: PASS, PREPARAR actualizado desde otra pantalla conservando foco, cantidad, mesa y borrador.
- `browser_t10.js`: PASS, tacto emulado, recogida por producto, espera/pausa bloqueadas y deshacer de una sola línea.
- `browser_recovery.js`: PASS, almacenamiento bloqueado, migración de borrador, pendiente por mesa y corrección tras rechazo.
- `browser_t12.js`: PASS, máximo una consulta pendiente, respuesta retenida descartada después de escribir, revisión inferior rechazada, offline con antigüedad visible y timeout con recuperación.
- `browser_t14.js`: PASS, cierre con pendientes bloqueado, cocina previa de la visita respetada, siguiente visita independiente, deshacer antiguo rechazado y borrador de una visita cerrada rechazado sin perder productos. Solo se entrega a la nueva visita al volver a pulsar después de la revisión.

Los archivos JS se ejecutan mediante `browser_run_code_unsafe` del conector Playwright, pasando `filename`, después de abrir una demo con `browser_navigate`. No son dependencias del servidor ni parte de unittest. Los fallos de red y 400/409 provocados son parte de los escenarios; el favicon continúa ausente y devuelve 404.

## Incidencias corregidas y pendientes

Durante una ejecución se volvió a observar un cierre de conexión de Windows al rechazar un cuerpo demasiado grande que aún quedaba por leer. Se añadió un drenaje limitado a 100.001 bytes y 250 ms antes de responder 413; no hay lectura ilimitada. La batería final volvió a pasar. No se han ocultado errores con reintentos automáticos de prueba.

No quedan errores conocidos que bloqueen T11–T15. Permanecen los tickets posteriores: servidor de producción T16, identidad/permisos T17, auditoría con actor T18, deshacer con versiones y conflictos T19, anulaciones, carta real, backups/restauración y despliegue. Las acciones de API, incluido reset, siguen sin permisos de usuario; no se debe publicar el prototipo en Internet ni usarlo en producción.

Las pruebas son locales. Faltan PDA físicas, pantallas táctiles reales, Wi-Fi del restaurante, siete dispositivos concurrentes y recuperación ante corte de corriente. No se garantiza edición simultánea del mismo borrador desde varias pestañas; los borradores siguen siendo locales por navegador/origen. Una copia histórica antigua o datos sin identidad previa no permiten reconstruir visitas pasadas inexistentes en el modelo original.

## Archivos del bloque

Modificados: `server.py`, `index.html`, `run_demo.py` (comentario de limpieza), `PLAN.md`, `REGLAS.md`, `LEEME.txt`, `tests/http_fixture.py`, `tests/test_smoke.py`, `tests/test_validation.py`, `tests/test_idempotency.py`, `tests/test_rules.py`, `tests/browser_smoke.js`.

Añadidos: `migrations.py`, `tests/test_transitions.py`, `tests/test_revision.py`, `tests/test_migrations.py`, `tests/test_sessions.py`, `tests/test_active_state.py`, `tests/benchmark_t15.py`, `tests/browser_t12.js`, `tests/browser_t14.js`, `BENCHMARK_T15.json` y este informe. Registros y capturas locales regenerables permanecen ignorados por Git.
