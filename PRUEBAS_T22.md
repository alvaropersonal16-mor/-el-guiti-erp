# T22 — revisión de las tres pantallas de preparación

4 de noviembre de 2026. Validación de desarrollo en Chromium real 140.0.7339.16, con tacto emulado. No es validación de los equipos físicos del restaurante ni autorización de producción.

## Punto de partida

Rama `main`, seguimiento `origin/main`, commit `afee98a` (Initial import). Árbol de trabajo limpio antes de empezar. Remoto: `https://github.com/alvaropersonal16-mor/el.guiti.pda.git`. No se hizo fetch/pull, commit ni push; esta revisión corresponde a la copia local de ese commit. Leídos README, PLAN, REGLAS, CARTA_T21, preparación T21–T26 y pruebas existentes. No se encontraron AGENTS.md en la raíz ni en el padre inmediato.

Todas las pruebas usan SQLite temporal y pedidos ficticios. No se abrió `guiti.db`, instaló Odoo ni implementó TPV. No se modificó el diseño ni el flujo de la PDA.

## Defectos confirmados y correcciones

- Cocina recortaba comentarios a 110 px con elipsis: una nota observada ocupaba 465 px. Ahora se muestran completos, incluidos textos de 120 caracteres sin espacios. Cantidades y mesa permanecen visibles; los botones son nativos y la recogida sigue siendo por línea completa.
- La pizarra usaba columnas CSS balanceadas según la altura: al crecer una fila podían cambiar los productos de columna. Ahora hay dos grupos estables de 14 productos; se mantiene la carta completa y el orden de llegada dentro de cada fila, con continuación debajo. Los nombres permanecen en la parte superior de la fila y acompañan su desplazamiento. Con carga alta hay desplazamiento vertical; no se promete que toda la pizarra quepa a la vez.
- Montaditos no identificaba visualmente la comanda. Añadida junto a la mesa. Se amplían texto y cantidades; los botones bloqueados conservan contraste. No cambian espera, activación alcanzada, pausa manual ni recogida independiente.
- Barra tenía toda la tarjeta como acción implícita, sin hora ni historial accesible para su rol. Ahora son tickets por comanda con fecha/hora local, botones explícitos por producto y «Recoger ticket completo». El ticket completo usa la transacción atómica existente, con comprobación de todas sus versiones.
- «Deshacer» de barra quedaba deshabilitado inmediatamente después de recoger un ticket: se buscaba la visita en el estado ya actualizado, donde las líneas habían desaparecido. Se conserva la visita antes de enviar. Probado antes/después de recargar y después de recoger una sola línea.
- Cada consulta de estado reconstruía las pantallas aunque no hubiera cambios, sustituyendo los controles durante la interacción. Solo se reconstruyen cuando cambia la revisión o se fuerza actualización; los controles y el desplazamiento se conservan durante consultas sin cambios.

El historial de barra usa `GET /api/bar-history?before=…`, solo para administrador y barra. Muestra únicamente líneas de barra, agrupadas por comanda, incluyendo pendientes del mismo ticket parcialmente recogido, recogidas y anulaciones. Últimas 40 comandas con movimientos, ordenadas por llegada dentro de cada página; «Ver anteriores» muestra la página anterior. La consulta no modifica datos ni revisión; el estado operativo sigue acotado a pendientes. La historia permanece en SQLite y se puede volver a consultar tras recargar.

## Significado de las acciones de barra

Se mantiene el único estado existente de **recogido**, por línea o ticket completo. No se inventan estados separados de preparado y entregado ni se registra entrega a la mesa. El texto visible lo aclara: «Recoger retira productos de preparación; no registra entrega a mesa ni cobro». Un toque en el fondo del ticket ya no lo retira. Deshacer conserva las reglas existentes de autor, dispositivo, visita abierta, versión y ventana de 120 segundos. Anular sigue en la PDA con sus permisos y motivo.

Separar preparación y entrega en dos transiciones persistentes requeriría otro alcance y reglas de quién confirma cada paso. Cobro y facturación no se implementan en T22. Tampoco se modifica la regla de cierre actual de la visita.

## Comprobaciones y resultados

`node tests/run_browser.js t22` ejecuta el nuevo escenario reproducible. El runner inicia una demo vacía temporal por archivo, usa el Chromium instalado sin descargar paquetes y detiene únicamente sus propios procesos.

| Comprobación | Resultado |
| --- | --- |
| Cocina, montaditos y barra en 1920×1080, 2560×1440 y 1920×1200 | PASS, 9 combinaciones |
| Desbordamiento horizontal / comentarios recortados | Ninguno en las 9 combinaciones |
| Objetivo táctil menor observado en productos de cocina / montaditos / barra | 58 / 93 / 66 px; botón ticket y deshacer ≥48 px |
| Pizarra completa, columnas estables y líneas por llegada | PASS, 28 filas y 29 pendientes del mismo producto |
| Nombres largos, notas de 120 caracteres, palabra de 120 caracteres, cantidades 1, 12 y 99 | PASS |
| Montaditos espera → activación automática con pausa conservada → reanudar | PASS |
| Recogida independiente y activación conservada al añadir cocina y recargar | PASS |
| Barra por producto, ticket completo, deshacer inmediato y tras recarga | PASS |
| Hora, historial persistente y recuperación tras recargar | PASS |
| 28 comandas enviadas simultáneamente desde cliente, sobre mesas distintas | PASS, 88 líneas activas finales con IDs únicos, sin pérdidas ni duplicados |
| Actualización automática sin recargar | PASS en los tres puestos |
| Desconexión, bloqueo de recogida y reconexión | PASS en las 9 combinaciones |
| Acceso al último pendiente mediante desplazamiento y controles conservados en polling sin cambios | PASS |
| Excepciones JavaScript en el escenario T22 | Ninguna |
| Regresión Python con ResourceWarning como error | 81 tests OK |
| Validación Python con `-O` y ResourceWarning como error | 3 tests OK |
| Lógica cliente Node con DOM simulado | 2 scripts PASS |
| Regresión completa de navegador | 11 archivos PASS en Chromium real |

La espera inicial desde comenzar el envío simultáneo hasta observar todos los pendientes de cocina fue de 987–1855 ms en las pasadas registradas antes de la última regresión. Incluye el tiempo de enviar las 28 comandas; no es una medida de percentiles de red ni garantiza el objetivo de 2 segundos en la LAN. El valor de la última ejecución queda en `capturas/t22/resultados.json`.

Comandos de regresión:

```powershell
.\.venv\Scripts\python.exe -W error::ResourceWarning -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -O -W error::ResourceWarning -m unittest discover -s tests -p test_validation.py -v
node tests/client_t16_t20.js
node tests/client_pda_cart.js
node tests/run_browser.js
```

## Evidencias y archivos

Capturas y logs locales en `capturas/t22/` (excluidos de Git por la regla existente):

- `antes-cocina-1920x1080.png`: comentario truncado antes de corregir.
- `{cocina,montaditos,barra}-{1920x1080,2560x1440,1920x1200}.png`: parte superior de cada pantalla con carga.
- Los mismos nombres con sufijo `-final.png`: último pendiente accesible mediante desplazamiento (18 capturas en total para la matriz).
- `barra-historial-1920x1080.png`: ticket recogido, hora y productos en el historial (19 capturas generadas por escenario).
- `resultados.json`: versión Chromium, métricas de las 9 combinaciones y errores.
- `regresion-python.log`, `validacion-optimizada.log`, `regresion-navegador-final.log` y `t22-final.log`: salidas de las pruebas. Las excepciones de rollback simulado en la regresión Python son casos intencionados; la batería termina en OK.

Archivos modificados:

- `index.html`: ajustes acotados de preparación, tickets, historial y corrección de deshacer/refresco.
- `server.py`: lectura paginada y autorizada de historial de barra, sin migración ni nuevas escrituras.
- `tests/browser_t22.js`: nuevo escenario real de T22, capturas y métricas.
- `tests/test_barra.py`: permisos/aislamiento del historial, recogida parcial, cancelación y paginación de 41 comandas.
- `tests/browser_pda_cards.js`: la prueba existente toca el botón explícito de recoger ticket en lugar del fondo de la tarjeta; no cambia la PDA.
- `PLAN.md` y este informe: estado y evidencia.

## Límites pendientes

Faltan monitores táctiles físicos, distancia de lectura, escalado del sistema, Wi-Fi y equipos simultáneos reales, y otros navegadores. Emular tacto en Chromium de escritorio no valida esos puntos. Los envíos concurrentes son sintéticos desde varias peticiones del mismo contexto, no cinco camareros físicos (T25). La recarga prueba persistencia en el mismo servidor; no se presenta como prueba de reinicio del PC ni restauración de backup (T23/T24). Las dudas de carta de T21 continúan pendientes de revisión del restaurante.

T22 queda validado en navegador con estos límites; no autoriza servicio real ni avanza T23–T26.
