# DEMO visual local — 3 de noviembre de 2026

Cambio autorizado posterior a T20; no implementa T21 ni posteriores. `run_demo.py --demo-local --port 8876` permite abrir las tres vistas sin introducir credenciales y con indicador visible. No cambia esquema SQLite ni elimina código de autenticación.

El argumento es local y explícito; por defecto sigue habiendo login. El lanzador rechaza direcciones distintas de localhost/127.0.0.1 para ese modo antes de crear datos o abrir el puerto. Cada petición DEMO exige origen local, peer 127.0.0.1 y Host localhost/127.0.0.1; rechaza origen ajeno y Sec-Fetch-Site cross-site, y los encabezados de proxy que lleguen a la aplicación. No configurar un proxy/túnel que exponga la demo. Las peticiones con query/cabeceras de supuesta activación no habilitan el modo normal.

Se prepara en la base temporal un usuario DEMO con contraseña aleatoria no publicada y sesión interna de ocho horas. El navegador recibe identidad/CSRF por /api/me, sin cookie o formulario de login. La misma autorización de servidor, comprobación transaccional de sesión, versiones, auditoría e idempotencia siguen aplicándose. DEMO tiene permisos equivalentes a admin para probar las tres vistas. Los eventos usan actor DEMO y dispositivo DEMO-local. El botón de logout se oculta solo en DEMO; se sale deteniendo el proceso. Al omitir el argumento se recupera el flujo normal de login y cuentas temporales aleatorias.

## Pruebas ejecutadas

- `.\.venv\Scripts\python.exe -W error::ResourceWarning -m unittest discover -s tests -p test_local_demo.py -v`: **4 tests OK**, registro tests/resultado_demo_local.log.
- `.\.venv\Scripts\python.exe -W error::ResourceWarning -m unittest discover -s tests -v`: **70 tests OK**, sin omisiones ni fallos esperados, 50,940 s; registro tests/resultado_regresion_demo_local.log.
- `.\.venv\Scripts\python.exe -O -W error::ResourceWarning -m unittest discover -s tests -p test_local_demo.py -v`: **4 tests OK**, registro tests/resultado_demo_local_optimizado.log. Repetición optimizada, no cuatro casos distintos adicionales.
- `node tests/client_t16_t20.js`: PASS de sintaxis completa y regresión de lógica cliente con DOM/red simulados.

Las cuatro pruebas nuevas cubren: tres rutas y flujo sin login hasta cierre con auditoría DEMO; rechazo de peer remoto, Host ajeno, cross-site, Origin ajeno y escritura sin CSRF; modo normal desactivado por defecto/no activable por query/cabecera/cookie; rechazo de bind LAN sin crear base. La batería conserva las pruebas normales de login, permisos, cinco camareros, revocación, cookies y conflictos de T17–T20. Todas usan bases temporales.

## Navegador real local (Playwright)

Arranque explícito `run_demo.py --demo-local --port 8876`, base temporal el-guiti-demo-5oh9_6dx. Sin introducir usuario/contraseña:

1. Abrir PDA: aparece directamente la carta y el indicador DEMO LOCAL, sin formulario de login ni botón Salir.
2. Elegir mesa 7 y enviar Almejas ×2 + Montadito de lomo ×1: líneas y lote en espera visibles.
3. Pausar desde PDA; abrir cocina y recoger Almejas ×2. Abrir montaditos: continúa PAUSA y botón de recogida deshabilitado, aunque ya se alcanzó activación.
4. Volver a PDA y Marchar ahora; abrir montaditos y recoger solo la línea de lomo.
5. Volver a PDA y cerrar mesa 7: sin pendientes ni visita abierta.

PASS de ese flujo de interfaz. Capturas de accesibilidad en .playwright-mcp/page-2026-11-03T08-37-46-181Z.yml y posteriores hasta page-2026-11-03T08-38-48-839Z.yml. Único error de consola: favicon.ico no publicado (404); no hubo error de login ni excepción JavaScript observada.

Comprobación independiente posterior por HTTP y SQLite de esa demo: sin líneas pendientes ni sesiones abiertas; siete eventos con actor DEMO, dispositivo DEMO-local e ID de petición; último evento close_table; integrity_check OK. No existe guiti.db del proyecto. No se conecta con Ágora, no se modifican datos reales ni se hacen commit/push.

La demo visual queda activa en 8876 para el usuario, con su historial de prueba y sin pendientes. La instancia normal preexistente de 8765 no se detiene ni cambia de modo. No ejecutar otra instancia en 8876 mientras siga activa. Para recuperar login allí: Ctrl+C y arrancar sin --demo-local. No se declara prueba de pantallas/PDA físicas ni red LAN; este modo solo es accesible desde el mismo PC.
