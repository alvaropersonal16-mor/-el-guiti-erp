# Preparación de T21–T26 — 3 de noviembre de 2026

Documento de trabajo, no evidencia de instalación, restauración ni piloto. Ninguno de estos tickets queda cerrado. Se conserva el orden y las dependencias de PLAN.md; no se implementan funcionalidades adicionales.

## T21 — carta real

Pendiente del restaurante: listado revisado de productos, estación de cada uno y cuáles deben estar activos inicialmente. No se considera real la carta provisional de 15 productos.

Preparación técnica: asignar ID estable que no dependa del nombre ni de la posición; conservar en cada línea histórica su producto y cantidad originales. Desactivar debe impedir nuevos pedidos sin ocultar pendientes antiguos. Probar renombrado/desactivación con líneas pendientes e históricas y límite de cantidad 1–99 en PDA y servidor. No migrar ni inventar una carta real antes de la revisión.

## T22 — pantallas

Pendiente del restaurante: resolución, orientación, escalado y área útil de ambas pantallas, navegador y posibilidad de desplazamiento táctil. Confirmar legibilidad y acceso a todos los pendientes en los equipos reales.

Preparación de comprobaciones: muchas líneas del mismo producto, muchas comandas mixtas y nombres largos; verificar orden por entrada, mesa/cantidad siempre visibles, acceso mediante desplazamiento, recogidas independientes, espera/pausa y conflictos entre pantallas. Una emulación de resolución será evidencia de navegador, nunca validación física.

## T23 — copias y restauración

Pendiente técnico completo: herramienta de copia consistente mediante SQLite backup, validación de integridad/referencias, restauración exclusivamente en destino de prueba nuevo y comparación de cantidades, recogidas, anulaciones, visitas, pausas y activación. Incluir actividad concurrente, fallo de copia, archivo corrupto y esquema incompatible. La copia previa de migración existente no equivale a un sistema de backup operativo.

Pendiente del restaurante: destino externo al PC, responsable, frecuencia y retención. La restauración no debe sobrescribir la base activa. Respaldar también configuración necesaria para recuperar acceso, con custodia acorde a sus secretos; documentar invalidación de sesiones tras restaurar y revisión de borradores/envíos inciertos antes de reabrir el servicio.

## T24 — instalación y recuperación

Pendiente técnico y de instalación: T16–T23 terminados y probados; dependencias fijadas y avisos, servicio con cuenta restringida, rutas de datos/copia separadas de los archivos públicos y procedimiento de parada/arranque/actualización/restauración. Preparar HTTPS y arranque automático sin aplicarlos al PC del restaurante desde este entorno.

Pendiente del restaurante: PC y versión de Windows, IP reservada, nombre local, certificados confiables en las cinco PDA y dos pantallas, reglas de firewall de la LAN, ubicación de copias externas y acceso del responsable. Probar reinicio real y pérdida de red. No abrir puertos a Internet ni conectar con Ágora.

Contingencia a ensayar: detener envíos electrónicos cuando no se confirmen; conservar borradores y sus identificadores; anotar mesa, visita, productos y cantidades en papel con secuencia identificable; comunicar cada comanda a cocina y montaditos y marcar recogidas; al recuperar, conciliar papel con historial del servidor antes de reenviar. El ejercicio debe registrar pérdidas/duplicados y tiempos; no consta realizado.

## T25 — cinco PDA y dos pantallas

Pendiente técnico: prueba reproducible con siete clientes, bases temporales y registros de petición/actor/dispositivo; concurrencia sobre la misma mesa, reintentos, pausas, recogida/anulación simultánea, cierre y borradores obsoletos. Medir actualización visible y percentiles, además de ausencia de pérdidas/duplicados. El objetivo inicial de menos de dos segundos en LAN estable debe medirse, no inferirse del polling de un segundo.

Pendiente físico: repetir con los siete equipos y Wi-Fi del restaurante; desconexión/reconexión y reinicio real del PC. Separar resultados automatizados locales de resultados reales. Registrar cantidades esperadas y observadas, incidencias y resolución.

## T26 — piloto supervisado

Pendiente del restaurante: acordar checklist, responsables y fecha fuera del servicio real. Completar flujo PDA → cocina → recogidas → montaditos → cierre de mesa, anulación R12–R18, restauración y contingencia. Verificar separación entre visitas y autorización de cada rol.

Registrar cada caso como pendiente, ejecutado correcto o ejecutado con incidencia, con fecha, dispositivo y evidencia. Corregir y repetir los fallidos. La aprobación explícita para uso operativo corresponde al restaurante tras el piloto; no queda sustituida por pruebas automáticas ni por esta autorización de desarrollo. No se debe declarar T26 cerrado ni instalar para servicio real mientras falte esa aprobación.
