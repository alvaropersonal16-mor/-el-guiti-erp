# Informe T04–T10 — El Guiti

Fecha: 2 de noviembre de 2026. Los siete tickets se han completado en orden bajo autorización de trabajo autónomo. Se detiene el desarrollo en T10. T11 y posteriores no se han implementado. Sin commit ni push, sin Ágora ni sistemas del restaurante.

## Cambios y criterios verificados

| Ticket | Implementación y evidencia | Resultado al verificar el ticket |
| --- | --- | --- |
| T04 | Validación explícita, sin `assert`: objetos JSON, tipos enteros estrictos, mesa 1–35, cantidad 1–99, 1–40 líneas, productos conocidos y booleanos. IDs positivos con límite SQLite, Content-Length válido y único, cuerpo máximo 100000 bytes, UTF-8 y rechazo de NaN/Infinity/JSON excesivamente anidado. Validar antes de escribir. | 23 tests: 20 correctos, 2 fallos esperados entonces pendientes y 1 omitido T14. Tres pruebas de validación también pasan con `python -O`. |
| T05 | `request_id` obligatorio; tabla SQLite `requests`, clave primaria única, contenido canónico y resultado guardado con pedidos/lote/eventos en la misma transacción. Repetir devuelve los mismos IDs; reutilizar ID con otro contenido devuelve 409. Se adaptan los clientes y pruebas al contrato. | 27 tests sin regresiones nuevas; concurrencia con dos peticiones, conflicto sin cambios y reintento después de terminar y reiniciar realmente un proceso Python. |
| T06 | La PDA guarda borrador y petición inmutable antes de enviar, bloquea doble llamada mientras espera y conserva ID ante respuesta perdida. Timeout de envío de 10 segundos. Una respuesta 400/413 permite corregir el borrador; red, respuesta incierta o 409 conservan la identidad para no duplicar. Sin almacenamiento no envía. | 27 tests de servidor y prueba de navegador con respuesta perdida después de commit: doble llamada produce un POST; tras recargar y reintentar queda una línea, mismo ID y borrador confirmado vacío. |
| T07 | Mapa local de borradores por mesa: productos, pausa y petición pendiente independientes; seleccionada persistida. Migra el borrador único de T06. Enviar una mesa no borra otra; cambiar mesa o recargar no envía automáticamente. | 27 tests y navegador T06/T07 correctos; mesas 1 y 2, cantidades y pausa, recarga y único envío confirmado. |
| T08 | Polling actualiza solo el panel de montaditos mientras está abierta la PDA; no reemplaza selector ni controles del carrito. | 27 tests y navegador T06–T08 correctos: recogida desde otra pantalla muestra PREPARAR conservando el mismo nodo con foco, mesa 9, Croquetas ×2 y pausa del borrador. |
| T09 | Recogida completa por línea de montaditos. Lote abierto mientras haya otra línea pendiente, finalizado solo tras la última. Repetir recogida devuelve 400 sin afectar a otras líneas. Deshacer básico restaura únicamente la línea indicada y reabre su lote. | 27 tests: 26 correctos y 1 omitido T14. Las dos pruebas de objetivos antes marcadas como fallos esperados pasan y pierden el marcador. No se implementan permisos/versiones de T19. |
| T10 | Cada producto tiene un botón táctil dentro de la tarjeta de comanda/mesa; mesa y cantidad visibles, mínimo 54 px de alto y etiqueta accesible. Espera y pausa deshabilitan botones; servidor vuelve a comprobar las condiciones. Conserva agrupación y secuencia de llegada. | 28 tests: 27 correctos y 1 omitido T14. Seis pruebas de navegador correctas, incluida recogida mediante `tap` con tacto emulado. |

Al finalizar se amplió la verificación de T05 con un fallo SQLite simulado durante el envío: se revierten tanto las líneas como el lote, y el mismo ID permite un reintento posterior correcto, sin cachear un falso éxito. Este caso explica el paso de 27 a 28 tests. No añade funcionalidad de otro ticket.

## Contrato de envío

```json
{
  "request_id": "identificador-unico-0001",
  "table": 7,
  "pause": false,
  "items": [{"name": "Montadito de lomo", "qty": 2}]
}
```

`request_id` admite de 16 a 100 caracteres: letras ASCII, números, guion y guion bajo. La PDA genera 128 bits aleatorios mediante `crypto.getRandomValues`, sin depender de `crypto.randomUUID`. Guarda el mismo contenido y el mismo ID para reintentos de resultado incierto. El servidor devuelve `ok`, `request_id`, `order_ids` y `batch`; devolver el mismo resultado no crea eventos ni líneas adicionales. Omitir `pause` equivale a `false` para comparar el contenido. Cambiar mesa, líneas o pausa con el mismo ID da 409.

Se mantiene un único proceso de servidor y SQLite local como en el prototipo. No se afirma soporte de escrituras simultáneas desde varios procesos. `init()` añade `requests` mediante CREATE TABLE IF NOT EXISTS; no se ha aplicado a ninguna base real. El reset existente también borra esa tabla y, por tanto, su memoria de idempotencia; no se ha utilizado en las pruebas.

## Comandos y pruebas

La instalación sigue siendo `.venv` local con Python 3.13.0 y SQLite 3.45.3. Sin nuevas dependencias. Para ejecutar la batería completa y el subconjunto de validación optimizado:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -O -m unittest discover -s tests -p test_validation.py -v
```

Resultado final completo: **28 tests en aproximadamente 19 segundos, OK (skipped=1)**. La única omisión es R11/T14, que requiere sesiones/cierre aún inexistentes. No quedan fallos esperados ni fallos inesperados en la batería final. Resultado final de validación con optimización: **3 tests, OK**.

Los registros locales regenerables están en `tests/resultado_t04.log`, `resultado_t04_optimizado.log` y `resultado_t05.log` hasta `resultado_t10.log`, además de `resultado_t10_optimizado.log`. Están excluidos de Git. Las cifras de la tabla reflejan la batería disponible en cada paso, no equivalen a funcionalidades futuras verificadas.

Pruebas HTTP/SQLite nuevas:

- `tests/test_validation.py`: tipos erróneos, límites, cuerpos inválidos/grandes, controles y ausencia de escrituras parciales. Incluye una línea válida seguida de otra inválida. Comprueba límites válidos mesa 35/cantidad 99.
- `tests/test_idempotency.py`: dos llamadas concurrentes con el mismo ID, reintentos, conflictos, ID inválido/ausente, persistencia entre procesos separados y rollback de pedidos/resultado ante un error simulado.
- `tests/test_rules.py`: actualizada la caracterización de montaditos a recogidas por línea; comprueba apertura/cierre del lote, repetición de recogida y deshacer independiente. Mantiene las pruebas de pausa, adelanto, distintas mesas y activación que nunca retrocede automáticamente.
- Permanecen las pruebas de T00 y T03: CLI, SQLite, reinicio HTTP, puerto exclusivo y bloqueo de archivos privados GET/HEAD.

## Navegador

Las funciones JS de `tests/` se ejecutaron con el conector Playwright disponible, sobre páginas de demos temporales con puertos libres. Cada función abre un contexto de navegador aislado. No son dependencias del servidor ni se ejecutan con unittest. Para reproducir con el conector: abrir la URL de una demo con `browser_navigate` y pasar el archivo a `browser_run_code_unsafe` mediante `filename`. Para comprobación manual, los flujos están descritos abajo y en REGLAS.md.

Suite final, en este orden sobre una demo nueva:

| Archivo | Resultado y comprobación |
| --- | --- |
| `browser_smoke.js` | PASS: 3 vistas, mesa 7, cocina ×2/×1, espera inicial, última cocina activa montaditos, PDA muestra PREPARAR y recogida completa. `errors: []`. Adaptado a botón de línea de T10. |
| `browser_t06.js` | PASS: doble llamada, botón bloqueado, respuesta abortada tras commit real, recarga con mismo ID, borrador preservado y reintento sin duplicados. |
| `browser_t07.js` | PASS: borradores de dos mesas, pausa, recarga, mesa seleccionada y cero envíos automáticos. Confirmar mesa 2 conserva mesa 1. |
| `browser_t08.js` | PASS: recogida en cocina actualiza PREPARAR por polling sin perder foco, carrito, cantidad, pausa ni mesa. |
| `browser_t10.js` | PASS: viewport 1280×800 y tacto emulado; Lomo ×2/Bacon ×3 en la misma tarjeta, espera y pausa bloquean; `tap` recoge solo Lomo, Bacon continúa; última recogida elimina tarjeta; deshacer devuelve solo Bacon. |
| `browser_recovery.js` | PASS: migración del formato T06; almacenamiento bloqueado impide enviar; una petición incierta conserva su ID al cambiar de mesa y recargar; rechazo real por cantidad 100 deja corregir a 99 y enviar. |

Las pruebas provocan intencionadamente errores de red y respuestas 400. El favicon inexistente sigue devolviendo 404. Estos eventos no se confunden con excepciones JavaScript de la aplicación.

Todos los servidores se lanzaron con bases en carpetas temporales (`el-guiti-t06-...`, `el-guiti-t07-...`, `el-guiti-t08-...`, `el-guiti-t10-...`) y cierre programado. No se usó `/api/reset` ni se abrió/creó `guiti.db` del proyecto. El lanzador normal `run_demo.py` sigue siendo el procedimiento de prueba descrito en LEEME.

Verificación de cierre: los cuatro procesos de demo terminaron con código 0 y `TEMP_REMOVED`; `Test-Path .\guiti.db` devolvió `False`. Se cerraron las páginas de prueba y no quedaron procesos Python de estas demos.

## Incidencias corregidas durante la verificación

- Una primera ejecución de T09 terminó con `ConnectionAbortedError` en la prueba que mandaba bytes junto con `Content-Length: -1`. Windows podía cerrar la conexión antes de leer la respuesta. La prueba ahora envía la cabecera inválida sin bytes de cuerpo para aislar el rechazo de framing; la batería volvió a pasar. No se ocultó el error mediante reintentos ni se cambió el resultado esperado de 400. Los cuerpos JSON inválidos y el cuerpo grande se siguen enviando y comprobando.
- Se cubrió explícitamente JSON demasiado anidado para que devuelva 400 en vez de un error 500 por recursión.
- Se corrigió la recuperación ante un rechazo definitivo 400/413: se conserva el carrito editable, en lugar de dejarlo congelado como envío incierto.
- Si falla guardar el ID, la PDA vuelve a mostrar los controles bloqueados hasta poder guardar y reintentar; se comprobó que no sale ningún POST sin persistir la petición.

## Límites y pendientes

- Sin bloqueos importantes pendientes para T04–T10. El sistema está estable dentro de la verificación local realizada.
- T11 sigue pendiente: GET todavía puede reconciliar estado; no se ha centralizado toda transición exclusivamente en escrituras.
- T12 sigue pendiente: polling puede solaparse, faltan revisión de respuestas, antigüedad y tratamiento global de desconexión. El timeout/reintento añadido aquí cubre el envío de comandas, no todas las operaciones.
- T14: no hay sesiones/cierre de mesa. T17/T19: sin permisos de API ni deshacer seguro con autor y versiones. El deshacer básico sigue siendo el último ID de cada página, perdido al recargar esa página.
- Persisten `ResourceWarning` de conexiones SQLite sin cierre explícito del prototipo. No se ha adelantado su corrección; se conserva la limpieza de pruebas.
- Borradores locales por navegador y origen (protocolo/host/puerto): no se sincronizan entre PDA. No se garantiza edición simultánea de borradores desde varias pestañas del mismo navegador ni recuperación si el usuario borra o corrompe su almacenamiento. Los pedidos confirmados sí viven en el servidor.
- Si la API devuelve 409 para una petición pendiente, se conserva su identidad y se requiere investigar ese conflicto; no se inventa automáticamente otra identidad que pudiera duplicar una comanda. Sin cola offline ni envío automático al recuperar conexión.
- El control visual puede dejar introducir cantidades superiores a 99; el servidor las rechaza y ahora se pueden corregir sin perder el borrador. La mejora de límites del selector pertenece a la carta/PDA pendiente.
- No se han probado PDA físicas, pantallas táctiles reales, la Wi-Fi del restaurante, carga de siete dispositivos, corte eléctrico ni recuperación de producción. El tacto se ha emulado en navegador.
- El prototipo sigue sin autenticación, HTTPS, backup operativo ni servidor de producción. Los archivos privados están restringidos, pero las acciones de API siguen necesitando los tickets de permisos y despliegue.

## Archivos cambiados en este bloque

Modificados: `server.py`, `index.html`, `PLAN.md`, `REGLAS.md`, `LEEME.txt`, `tests/http_fixture.py`, `tests/test_smoke.py`, `tests/test_rules.py`, `tests/browser_smoke.js`.

Añadidos: este informe, `tests/test_validation.py`, `tests/test_idempotency.py`, `tests/browser_t06.js`, `tests/browser_t07.js`, `tests/browser_t08.js`, `tests/browser_t10.js`, `tests/browser_recovery.js`.
