# T00 — arranque reproducible y verificación

Fecha: 2 de noviembre de 2026. «Ticket 1» de la petición corresponde al primer ticket del plan, **T00**, por su objetivo de arranque. No se ha implementado T01 (acuerdo de reglas) ni ningún ticket posterior.

## Entorno y solución

`python` y `python3` apuntaban a WindowsApps y no podían ejecutarse. Se encontró un intérprete existente en `C:\laragon\bin\python\python-3.13\python.exe`: Python 3.13.0, 64 bits, con SQLite 3.45.3. Se creó `.venv` dentro del proyecto usando ese intérprete, sin modificar instalaciones globales, PATH, registro o firewall.

La aplicación no necesita paquetes de terceros. `requirements.txt` documenta esa situación; el instalador verifica el archivo con pip sin índice de red. Flask, Waitress y cambios de seguridad siguen fuera de este ticket. `server.py` e `index.html` se han conservado sin cambios.

`run_demo.py` importa el servidor original y cambia únicamente su ubicación SQLite para la ejecución de prueba. Cada sesión usa una carpeta nueva de `%TEMP%`, fuera de los archivos servidos por HTTP. El lanzador escucha en localhost por defecto y permite configurar host y puerto. En Windows reserva el puerto en exclusiva para impedir dos demos mezcladas en el mismo puerto. No añade opciones para abrir una base real.

## Comandos ejecutados y resultados

```powershell
& 'C:\laragon\bin\python\python-3.13\python.exe' -c "import sys,sqlite3,venv; print(sys.version); print(sys.executable); print(sqlite3.sqlite_version)"
powershell -NoProfile -ExecutionPolicy Bypass -File .\instalar.ps1
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe .\run_demo.py --port 8876
```

- Instalación local: correcta; se repitió sobre `.venv` existente sin reinstalar Python ni descargar paquetes.
- Resultado final de unittest: **3 tests, OK**, aproximadamente 2,5 segundos.
- `test_busy_port_fails_without_creating_second_database`: el segundo servidor falla al enlazar el puerto y no crea su base.
- `test_cli_start_and_graceful_exit`: ejecuta realmente `run_demo.py --port 0` como subproceso con `.venv`, comprueba estado vacío por HTTP y envía Ctrl+Break en Windows; salida 0 y carpeta temporal eliminada. Ctrl+C queda documentado como salida manual; el envío automatizado de Ctrl+C mediante la terminal de herramientas no detuvo los primeros procesos, por lo que no se considera validado por ese método.
- `test_order_pick_activation_and_restart`: las tres URLs devuelven HTML; carta de 15 productos; mesa 7 con Almejas ×2, Croquetas ×3 y Lomo ×4. Lote inicialmente en espera; recogida anticipada rechazada con 400; primera recogida completa mantiene espera; segunda activa; recogida de montaditos completa el flujo. Al cerrar y recrear el servidor HTTP con la misma base temporal se conservan pedidos, lotes y eventos. `PRAGMA integrity_check` devuelve `ok`. La carpeta se elimina al finalizar.

La prueba de reinicio de persistencia recrea el servidor HTTP en el mismo proceso. No es una prueba de caída eléctrica o recuperación después de matar el proceso. Cada arranque independiente del lanzador crea una demo nueva intencionadamente.

## Prueba real de navegador

Se ejecutó el archivo `tests/browser_smoke.js` mediante el conector Playwright disponible en esta sesión. Es una función Playwright auxiliar, no una dependencia de la aplicación ni parte de unittest. Para repetirla con ese conector: arrancar una demo vacía, navegar a su URL y ejecutar el archivo como función sobre `page` mediante `browser_run_code_unsafe` y su argumento `filename`.

Para aislar la ejecución final se eligió un puerto libre del sistema con `create_server(..., port=0)`, usando una base `%TEMP%\el-guiti-browser-...\pruebas.db`. El servidor tenía apagado programado tras 180 segundos; mismo Handler y mismo HTML del prototipo. No se usó `/api/reset`.

Resultado final devuelto:

```json
{"result":"PASS","views":3,"table":7,"kitchenQuantities":["2","1"],"orders":3,"errors":[]}
```

La función abre tres páginas en un contexto de navegador nuevo, usa los botones de la PDA para enviar Almejas ×2, Croquetas ×1 y Lomo ×1 a mesa 7 y comprueba:

1. Cocina muestra dos casillas y las cantidades 2 y 1.
2. Montaditos aparece en espera y tocarlo no lo retira.
3. Recoger Almejas elimina solo esa casilla y mantiene montaditos en espera.
4. Recoger Croquetas deja cocina vacía y la tarjeta de montaditos pasa automáticamente a PREPARAR por polling, sin recargar.
5. PDA también muestra PREPARAR.
6. Recoger la tarjeta de montaditos la hace desaparecer; las tres líneas constan recogidas en servidor.
7. No se observaron excepciones JavaScript en las tres páginas de la prueba final.

Para repetir manualmente: arrancar `run_demo.py`, abrir las tres URLs de LEEME, seleccionar mesa 7, añadir esos productos y seguir los pasos 1–6. Hay que empezar una nueva demo para disponer de estado vacío.

## Incidencias observadas y límites

- La primera ejecución del instalador tuvo un error de comillas al imprimir la versión de SQLite en PowerShell. Se corrigió y se añadió comprobación del código de salida; la ejecución posterior terminó correctamente.
- Dos intentos iniciales del navegador no completaron las esperas. Se detectaron dos servidores de prueba enlazados al mismo puerto en Windows, con estados ambiguos. Se detuvieron solo los procesos de prueba identificados y la ejecución final usó puerto libre y contexto nuevo. El lanzador ahora impide compartir puerto y hay una prueba de ese rechazo.
- Un primer intento del script de navegador utilizaba `page.browser()`, inexistente; se corrigió a `page.context().browser()` y la prueba final pasó.
- Se detuvieron los servidores de prueba iniciales y se eliminaron sus dos carpetas temporales conocidas tras comprobar las rutas. El servidor de navegador terminó con `TEMP_REMOVED`. Al finalizar no quedaron procesos Python de estas pruebas y `Test-Path .\guiti.db` devolvió `False`.
- Python 3.13 emite `ResourceWarning: unclosed database` desde el código original: el context manager SQLite confirma/revierte pero no cierra explícitamente la conexión. No se han ocultado los avisos ni cambiado `server.py`. El lanzador fuerza recolección al cerrar para liberar esas conexiones antes de limpiar su carpeta. Corrección del ciclo de vida de conexiones pendiente de un ticket posterior.
- El navegador solicita `/favicon.ico`, que responde 404 porque el prototipo no incluye icono. No impidió la prueba ni equivale a una excepción JavaScript.
- No se han probado las PDA físicas, las pantallas táctiles grandes, la Wi-Fi del restaurante, 7 dispositivos simultáneos, reinicio de Windows, cortes eléctricos, rendimiento de un servicio completo, otros Python o un Windows sin Python instalado. No son resultados que puedan inferirse de las tres páginas de navegador.
- Los defectos funcionales y de seguridad del plan siguen pendientes, incluida la recogida conjunta de montaditos, duplicados y permisos. Esta validación confirma el flujo actual del prototipo; no lo certifica para producción.

## Cierre

**T00 puede considerarse cerrado para su alcance técnico:** intérprete utilizable, entorno local reproducible, aislamiento temporal, HTTP y SQLite comprobados y flujo verificado en navegador. Queda pendiente tu revisión antes de continuar con otro ticket. No se ha utilizado la base real del bar ni realizado commit o push.
