# Entrega T16–T20 — 3 de noviembre de 2026

Implementados en orden y cerrados en desarrollo, con pruebas por ticket. No se ha implementado T21 ni ningún ticket posterior. El bloqueo de dependencias anterior quedó resuelto al comprobar que Flask 3.1.3 y Waitress 3.0.2 ya estaban instalados; se utilizaron sin descargas ni escalaciones de instalación.

| Ticket | Resultado |
| --- | --- |
| T16 | Flask/Waitress en Windows; acción de negocio separada del transporte, públicos restringidos, errores controlados, dependencias fijadas y licencias incluidas. 45 tests OK. |
| T17 | Usuarios/cinco camareros identificables, sesiones, roles, permisos en servidor, CSRF, estación de cocina, login/logout y alta local; reset retirado. 49 tests OK. |
| T18 | Auditoría completa de acciones de negocio, actor/dispositivo/petición/entidad y recibos persistentes sin eventos duplicados al reintentar. 52 tests OK. |
| T19 | Deshacer con versión de línea, autor/dispositivo, visita abierta y ventana de 120 segundos; rechaza conflictos sin revocar activación. 55 tests OK. |
| T20 | Anulación con permiso, motivo y auditoría; conservación de historia y exclusión de pendientes. Anular última cocina no activa lotes en espera; recogerla realmente mantiene activación automática. Historial y formulario PDA. 66 tests finales OK. |

Esquema v7 con migraciones transaccionales, copia previa y pruebas de rollback, repetición y conservación de campos históricos. Reglas actualizadas en REGLAS.md y estado en PLAN.md. Guía de entorno, accesos, API y funcionamiento en INSTALACION.md; LEEME.txt y CONTINUAR.md apuntan al estado actual. INFORME_2026-11-03.md conserva como histórico el bloqueo previo, no describe el código de esta entrega.

## Verificación ejecutada

- Batería completa: **66 tests OK**, sin omisiones ni fallos esperados, ResourceWarning como error; salida 0, 46,954 s. Incluye arranque/salida real del servidor en Windows, HTTP, privacidad de archivos, permisos, visitas, recogidas, activación, cierre, idempotencia, reinicio de proceso, anulaciones concurrentes y consistencia de SQLite.
- Validación repetida con Python `-O`: **3 tests OK**, salida 0, 2,838 s. Son repetición de pruebas incluidas en la batería, no tres casos distintos adicionales.
- Node: **PASS** de sintaxis completa y lógica cliente de CSRF/ID, recogida/deshacer versionados y permiso/formulario de anulación, con DOM/red simulados.
- Instalador offline sobre el entorno existente: OK; `pip check`: sin dependencias rotas. No se ha ensayado instalación limpia en otro PC.
- Solo bases temporales. No existe guiti.db en el proyecto; demo cerrada y carpeta eliminada; puertos 8765/8876 sin escucha al terminar. Sin Ágora, sistemas reales, commit ni push.

Comandos, incidencias corregidas y registros en PRUEBAS_T16_T20.md y tests/resultado_*.log.

## Revisión de seguridad y consistencia

Permisos comprobados en peticiones directas: anonimato, rol, estación y permiso específico de anulación. Sesión opaca con hash en SQLite, hash scrypt de contraseñas, cookie HttpOnly/SameSite Strict/Secure por defecto, CSRF, origen y limitación de intentos. Revocación revalidada al entrar en la transacción; versiones y visita abierta impiden modificar una línea obsoleta. Cambios, auditoría, recibos y revisión se confirman o revierten juntos. Reset no borra historia. Trigger protege exclusión recogida/anulación. Reglas de activación y separación entre visitas conservadas en regresión.

Esta es una revisión local del bloque de desarrollo, no la auditoría de instalación/piloto T26 ni un análisis externo de vulnerabilidades de dependencias. SQLite y accesos deben quedar bajo la cuenta restringida del PC; el dispositivo registrado es una identidad lógica del navegador, no una certificación de hardware. Se mantiene un solo proceso/base en el diseño actual.

## Pendientes y limitaciones

- T21: carta real revisada, IDs estables y límite de cantidades en PDA. La carta actual sigue provisional.
- T22: dimensiones reales, comprobación visual/táctil y accesibilidad de pendientes en ambas pantallas. La lógica cliente simulada no valida hardware ni comportamiento visual de navegador.
- T23: backup/restauración operativos y copia externa; la copia previa de migración no los sustituye.
- T24: instalación en el PC, HTTPS/certificados confiables, red restringida, arranque automático y recuperación.
- T25: cinco PDA/dos pantallas, Wi-Fi, interrupciones y latencia medida en condiciones reales.
- T26: piloto supervisado, restauración/contingencia y aprobación explícita para servicio real.

Detalle de preparación externa en PREPARACION_T21_T26.md. También queda pendiente repetir las pruebas de navegador con los accesos/versiones nuevos. El intento de ejecutar código Playwright fue rechazado por fallo de capacidad del servicio de revisión automática; la navegación posterior quedó sin resultado y se canceló. No se eludió la revisión y no se declara esa validación superada. Se realizaron pruebas HTTP/SQLite y de lógica cliente simulada disponibles.

No se autoriza producción. El trabajo se detiene al completar T20.
