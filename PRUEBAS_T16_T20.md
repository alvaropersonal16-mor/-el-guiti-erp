# T16–T20: implementación y evidencias

## T16 — cerrado

Dependencias ya disponibles, sin descarga: Flask 3.1.3 y Waitress 3.0.2; se fijan las ocho dependencias instaladas en requirements.txt y se conservan sus licencias en LICENSES/. Se extrae action() del transporte; Flask publica únicamente el HTML y rutas API. Waitress escucha en loopback por defecto, con límites de cuerpo/cabeceras, sin trazas públicas y con cierre explícito de trabajadores y sockets. El puerto se reserva de forma exclusiva en Windows antes de crear SQLite. No cambia esquema ni reglas en este ticket.

Comando: `.\.venv\Scripts\python.exe -W error::ResourceWarning -m unittest discover -s tests -v`.

Regresión inicial: 45 tests OK (29,554 s), tests/resultado_base_reanudacion.log. Tras migrar: primer intento detectó que Waitress devuelve texto para errores de framing HTTP; se ajustó la prueba para distinguir rechazos del transporte de errores JSON de la API, sin cambiar el estado esperado. Se conserva rechazo explícito de Transfer-Encoding mediante parser de canal. Regresión final T16: 45 tests OK (16,139 s), tests/resultado_t16.log. Incluye arranque real/salida en Windows, restricción GET/HEAD de archivos, rollback y reinicio. No es validación física ni despliegue operativo.

## T17 — cerrado (servidor y controles de acceso; validación física pendiente)

Migración v4 con copia previa: usuarios, sesiones persistentes y limitación de intentos. Contraseñas con hash scrypt, sesión opaca aleatoria almacenada como hash, caducidad de ocho horas, cookie HttpOnly/SameSite Strict (Secure por defecto; excepción solo para demo loopback), CSRF y comprobación de Origin. Roles admin, waiter, cocina y montaditos, restricción de estación en servidor. Cinco camareros independientes pueden darse de alta con manage_users.py; demo genera ocho accesos temporales sin credenciales predeterminadas. Alta local/cambio revoca sesiones. Reset HTTP retirado (410 para admin, 403 para otros); no borra historia. Interfaz con login/logout y navegación según rol, manteniendo borradores.

Batería: 49 tests OK (35,873 s), tests/resultado_t17.log. Nuevos tests HTTP de anonimato, CSRF, origen, roles/cinco identidades, estación, revocación, cookies y limitación de intentos; regresión completa sobre bases temporales. Las pruebas históricas se autentican por login real, sin bypass de permisos.

Intento de prueba Playwright mediante ejecución de código: no ejecutado por fallo de capacidad en revisión automática. No se declara PASS ni se elude la aprobación. Pendiente repetir comprobación visual/táctil; no se ha validado hardware del restaurante.

## T18 — cerrado

Migración v5: eventos con actor, dispositivo, petición y entidad; eventos antiguos conservan campos de autor desconocidos en NULL. Recibos persistentes de acciones ligados al usuario y petición, insertados en la misma transacción que estado/eventos/revisión. Los reintentos devuelven el resultado original sin duplicar eventos; reutilizar un ID para otro contenido da conflicto. Un usuario distinto no puede reclamar el envío de otro. Auditoría paginada solo para administrador. Las transiciones automáticas heredan actor y petición causante. No se registran contraseñas, cookies ni CSRF en eventos.

Batería: 52 tests OK (36,733 s), tests/resultado_t18.log. Nuevos casos de identidad completa, repetición de recogida, rollback de evento/estado y rechazo de apropiación de envío. Se repite regresión de reinicio real e idempotencia. Navegación Playwright sin resultado: llamada cancelada tras permanecer pendiente; no se considera validación.

## T19 — cerrado

Migración v6: versión de línea y autor/dispositivo de recogida. Recoger y deshacer exigen versión esperada; el servidor verifica estación, visita abierta y ventana de 120 segundos. Cocina solo deshace recogidas propias del mismo dispositivo; administrador puede deshacer otras dentro de la misma ventana. La versión aumenta tanto al recoger como al deshacer, evitando restaurar una recogida posterior con un botón antiguo. Candidato consultable tras recargar; respuesta de recogida devuelve la versión exacta para deshacer. La interfaz avisa ante rechazo/conflicto. No se deshacen visitas cerradas ni se revoca activación alcanzada.

Batería: 55 tests OK (39,309 s), tests/resultado_t19.log. Nuevos casos de deshacer/recoger entre pantallas y versión antigua, autor, dispositivo, caducidad, versión ausente y candidato recuperable. Regresión de recogida independiente/activación/visitas correcta. 120 segundos es un valor de desarrollo documentado, no un ensayo físico del restaurante.

## T20 — cerrado en desarrollo

Migración v7 con copia previa y rollback: anulación separada de recogida, autor/motivo/explicación/fecha, bloqueo persistente de activación por anulación y finalización de lote sin fingir recogida. Índices de pendientes y triggers que impiden una línea recogida y anulada simultáneamente. Todas las consultas operativas y el cierre excluyen anuladas sin borrar historia. Anular última cocina bloquea únicamente lotes aún no activados de esa visita; GET, reanudar, otra escritura y reinicio no liberan ese bloqueo. Marchar manualmente lo libera; recoger realmente la última cocina pendiente conserva la activación automática. Las activaciones previas no se revocan.

API exige permiso de anulación, versión y motivo enumerado; «otro» requiere explicación no vacía, máximo 500 caracteres. Auditoría incluye usuario, dispositivo, petición, línea, mesa, visita, comanda, producto, cantidad, motivo y hora del servidor en la misma transacción. Reintentos conservan resultado; recogida/anulación concurrentes solo permiten un ganador. Se revalida sesión dentro de la transacción tras adquirir el bloqueo, evitando ejecutar una acción revocada entre autenticación y escritura.

PDA: lista de líneas pendientes por mesa, formulario de anulación con cantidad/visita visibles y consulta paginada de historial. Se preserva el panel de borrador/foco durante polling; el formulario vive fuera del panel que se repinta. Ambas cocinas reciben solo pendientes y siguen usando recogida por línea/versiones. No se sustituye la carta ni se añaden funciones T21.

Ejecuciones:

| Comprobación | Resultado | Evidencia |
| --- | --- | --- |
| Primer bloque de anulaciones R12–R18 | 7 tests OK | tests/resultado_t20_anulaciones.log |
| Primera regresión T20 | 62 tests OK, 45,583 s | tests/resultado_t20.log |
| Regresión final, ResourceWarning como error | **66 tests OK, 46,954 s**, sin omisiones/fallos esperados, salida 0 | tests/resultado_final_t20.log |
| Validación con Python -O y ResourceWarning como error | **3 tests OK, 2,838 s**, salida 0 | tests/resultado_t20_optimizado.log |
| Sintaxis completa y lógica cliente con DOM/red simulados | PASS; CSRF/ID, versión exacta al recoger/deshacer, permiso y formulario de anulación | node tests/client_t16_t20.js |
| Instalador offline sobre .venv existente | OK, todos los requisitos ya satisfechos; no descarga | powershell -NoProfile -ExecutionPolicy Bypass -File .\instalar.ps1 |
| Consistencia de dependencias instaladas | No broken requirements found | .\.venv\Scripts\python.exe -m pip check |

La prueba cliente falló inicialmente porque al DOM simulado le faltaba `style`; se corrigió el simulador y se repitió con PASS. No se atribuye ese resultado a Playwright ni a equipos físicos. La primera regresión T16 y esa prueba cliente fallidas quedan documentadas y corregidas; no hay fallos pendientes en los comandos finales anteriores.

Nuevas pruebas finales: reinicio real de proceso que conserva bloqueo por anulación y permite marchar/recoger/cerrar después; fallo de migración v6→v7 con rollback/copia/reintento; sesión caducada y revocación entre autenticación y escritura. R16 incluye petición anónima directa de anulación. El trigger se comprueba intentando dar estado incompatible a una línea anulada y verificando IntegrityError.

Flujo PDA/API → cocina → recogidas → montaditos → cierre comprobado por HTTP/SQLite, con roles reales de prueba y bases temporales. Las pruebas anteriores de navegador no se han repetido con el contrato nuevo; los intentos Playwright de esta sesión no completaron la validación.

Limpieza: demo temporal de 8876 detenida; la terminación dejó su carpeta, que se eliminó verificando antes la ruta absoluta exacta de esa demo. Comprobación final: no escucha en 8765/8876, no existe la carpeta temporal de esa demo ni guiti.db del proyecto. No se declara inspección global de procesos: Get-CimInstance fue denegado por el entorno. Los servidores/procesos de cada test se cierran por sus fixtures.

No hubo conexiones con Ágora, datos del restaurante, descargas de paquetes, commit ni push. Se detiene el desarrollo tras T20. T21–T26 conservan sus pendientes y no existe aprobación de producción.
