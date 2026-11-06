# Instalación y funcionamiento de desarrollo — T20

Estado: T00–T20 implementados; T21–T26 pendientes. No hay autorización para usar en servicio real. La carta sigue siendo provisional. No hay integración con Ágora ni TPV. Un único proceso de aplicación y SQLite en disco local; no compartir el archivo SQLite por red.

## Entorno offline

Python **3.10 o posterior** con sqlite3, venv y pip. Probado en Windows con Python 3.13.0 y SQLite 3.45.3. El mínimo es 3.10 por click 8.5.0. Versiones exactas de las ocho dependencias en requirements.txt; licencias en LICENSES/.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\instalar.ps1
```

El instalador reutiliza .venv y ejecuta pip con `--no-index`; si ya están las dependencias, no las descarga. Si faltan, se detiene. Para paquetes locales previamente aprobados:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\instalar.ps1 -PaquetesLocal C:\ruta\paquetes
```

No modifica PATH, firewall ni políticas permanentes. Puede recibir `-PythonExe` con ruta al intérprete. Se ha comprobado la ejecución con el entorno existente; no se ha probado una instalación nueva sin paquetes o la provisión desde otro directorio.

## Demo con datos temporales

### Acceso visual directo, sin usuario ni contraseña

Activación explícita desde la consola local, desactivada por defecto:

```powershell
.\.venv\Scripts\python.exe .\run_demo.py --demo-local --port 8876
```

Abrir desde este mismo PC:

- PDA: http://127.0.0.1:8876/?view=pda
- Cocina: http://127.0.0.1:8876/?view=cocina
- Montaditos: http://127.0.0.1:8876/?view=montaditos

No requiere introducir credenciales. La cabecera muestra **DEMO LOCAL · sin inicio de sesión**. Las acciones se auditan con usuario ficticio `DEMO` y dispositivo `DEMO-local`, con permisos de prueba equivalentes a administrador; las reglas de negocio, versiones, CSRF e idempotencia siguen activas. No hay botón «Salir» en este modo: detener el servidor con Ctrl+C/Ctrl+Break. La identidad temporal caduca a las ocho horas; para seguir probando, reiniciar una demo nueva.

Solo el argumento local de arranque activa el modo: no existe endpoint, query ni cabecera para habilitarlo. El lanzador rechaza `--demo-local --host 0.0.0.0` y direcciones LAN antes de crear la base. Solo se enlaza a 127.0.0.1; se comprueban además dirección remota, Host, Origin y solicitudes cross-site. No configurar un proxy, túnel ni publicación de puertos para este modo. No sirve para acceder desde otras PDA físicas de la LAN.

Siempre utiliza una base nueva temporal; no abre datos del restaurante ni modifica usuarios de una instalación normal. No crea ni imprime contraseñas de DEMO: genera una credencial interna aleatoria que no se entrega al navegador y usa una sesión de prueba interna. Las cuentas y rutas de autenticación normales se conservan.

Para volver al modo con login, detener esa instancia y arrancar **sin** `--demo-local`:

```powershell
.\.venv\Scripts\python.exe .\run_demo.py --port 8876
```

Eso crea otra demo temporal y sus accesos aleatorios como se explica a continuación. No ejecutar dos instancias sobre el mismo puerto. Si 8765 ya está ocupado por una demo normal, se pueden mantener ambos modos separados usando 8876 para la visual.

### Demo con login (comportamiento predeterminado)

```powershell
.\.venv\Scripts\python.exe .\run_demo.py
```

Usa `127.0.0.1:8765`; admite `--port 8876` o `--port 0`. Crea una base en `%TEMP%\el-guiti-demo-*\pruebas.db`, sin abrir guiti.db del proyecto. El puerto se reserva antes de crear la base. Al salir normalmente con Ctrl+C/Ctrl+Break elimina la carpeta; una terminación forzada puede dejarla para limpieza posterior.

El lanzador imprime las URLs PDA/cocina/montaditos y la ruta de `accesos-demo.json`. Ese archivo contiene contraseñas **aleatorias temporales** para admin, camarero1–camarero5, cocina y montaditos. Solo sirve para esa demo; no contiene cuentas reales y no se publica por HTTP. Abrir el archivo localmente y utilizar el acceso correspondiente. Los tres tipos de pantalla requieren login; admin puede cambiar entre vistas y cada otro rol ve su función.

No exponer esta demo HTTP a la red del restaurante. La excepción de cookie sin Secure solo se habilita en loopback; `--host 0.0.0.0` no habilita una excepción de seguridad para HTTP LAN. HTTPS y red confiable corresponden a T24.

## Accesos y operación

Las cuentas persistentes se preparan **localmente por un administrador del PC**, con ruta explícita a la base elegida. Este comando modifica esa base: no ejecutarlo sobre una base real durante pruebas.

```powershell
.\.venv\Scripts\python.exe .\manage_users.py --database C:\ruta\datos\guiti.db --username camarero1 --role waiter --can-cancel
```

Se pide contraseña dos veces, sin mostrarla ni pasarla por argumentos. Longitud 12–128; se guarda hash scrypt. Roles: admin, waiter, cocina, montaditos. Repetir con las cinco identidades elegidas por el restaurante; `--can-cancel` concede el permiso de anulación al camarero y se omite si no debe tenerlo. Cambiar una cuenta revoca sus sesiones anteriores. No existen contraseñas de producción predeterminadas.

Las sesiones duran ocho horas. Cookie HttpOnly, SameSite Strict y Secure por defecto; CSRF y verificación de Origin para escrituras. El dispositivo es un identificador lógico persistido en ese navegador. «Salir» revoca la sesión. Se conservan borradores locales: no compartir navegador entre personas sin revisar la mesa, el borrador y posibles envíos inciertos. Un reintento de envío pertenece al usuario original; otro usuario no puede apropiárselo.

La PDA conserva borradores por mesa e identificador de envío antes de POST. No borre los datos del navegador con un envío pendiente. El rechazo por cambio de visita exige revisar la mesa. La cabecera informa de la antigüedad del estado; sin sincronización reciente se bloquean acciones. No hay envío offline automático.

Cocina general y montaditos recogen una línea completa con toda su cantidad. Espera/pausa bloquean montaditos. La última cocina realmente recogida activa los lotes de la misma visita, conservando pausa manual; «Marchar ahora» activa y quita pausa. Una activación alcanzada se conserva.

Deshacer exige versión exacta, visita abierta y menos de 120 segundos desde recogida. Cada cocina deshace únicamente su recogida y dispositivo; admin puede deshacer otras dentro de esa ventana. Un conflicto obliga a revisar el estado actualizado. La aplicación recupera un candidato propio tras recargar.

En PDA, «Anular línea» aparece para admin o camarero con permiso. Revisar mesa, visita, producto y cantidad, seleccionar motivo y confirmar; «otro» exige explicación, máximo 500 caracteres. La anulación es de línea completa e irreversible en este ticket. No borra historial ni equivale a recogida. «Ver historial de mesa» consulta líneas paginadas, con motivo/autor/fecha para anuladas.

Anular la última cocina **no activa** los montaditos que estaban esperando, tampoco tras reiniciar o quitar pausa: marcharlos manualmente. Si se añade nueva cocina y se recoge realmente la última pendiente, vuelve a aplicarse la activación por recogida real. El cierre solo admite visitas sin pendientes; las anuladas no cuentan como pendientes. La visita siguiente es independiente.

## API y persistencia

Todas las rutas API, salvo login, exigen sesión; las escrituras exigen JSON y `X-CSRF-Token`. Las comandas conservan `request_id` en cuerpo; las otras acciones de negocio necesitan `X-Request-ID` de 16–100 caracteres permitidos. Recoger/deshacer/anular requieren `id` y `version`. Los recibos persistentes permiten recuperar el resultado de un mismo actor/ID sin repetir eventos. No reutilizar un ID para otra acción o contenido.

`/api/state` devuelve estado operativo, `/api/history?table=N&after=ID` devuelve hasta 200 líneas de esa mesa para camarero/admin y `/api/audit?after=ID` hasta 200 eventos para admin. Reset HTTP está retirado: nunca usarlo como procedimiento de cierre o limpieza. Solo se publica el HTML conocido; código, bases, copias, licencias y documentación no se sirven por HTTP.

Esquema actual **v9**. Las migraciones crean copia previa de una base existente y se aplican transaccionalmente; rechazan esquemas posteriores. Se prueban con bases temporales, no con datos del bar. Las líneas conservan recogida/anulación/versiones y referencia a visita/comanda. Un trigger impide estar recogida y anulada simultáneamente. Los eventos antiguos sin autor mantienen ese dato desconocido.

La copia de migración no es un sistema de backup operativo. T23 incorpora `storage_backup.py` para copias verificadas y restauración solo a carpeta nueva, más una plantilla deshabilitada de tarea Windows. No se registra ni activa ninguna tarea. Diseño de red para cinco PDA y tres puestos, comandos, custodia externa, retención propuesta, procedimiento de restauración y checklist físico en `PRUEBAS_T23.md`. Destino, programación/alertas y simulacro físico siguen pendientes; no hay recuperación de producción autorizada ni reemplazo automático de la base activa.

## Verificación y límites

```powershell
.\.venv\Scripts\python.exe -W error::ResourceWarning -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -O -W error::ResourceWarning -m unittest discover -s tests -p test_validation.py -v
node tests/client_t16_t20.js
```

Pruebas HTTP/SQLite y procesos con bases temporales; Node comprueba lógica con DOM/red simulados. Resultados ejecutados y límites en PRUEBAS_T16_T20.md. Los guiones Playwright históricos no constituyen resultados de este bloque y requieren adaptar sus accesos/versiones al nuevo contrato.

El arranque persistente `server.py` escucha en loopback y abre guiti.db del proyecto; **no usarlo para estas pruebas**. No se ha instalado servicio ni configurado HTTPS. T24 debe resolver certificados confiables, proxy/red restringida y arranque automático antes de uso real. Faltan validación visual/táctil, siete equipos/Wi-Fi, restauración y piloto aprobado. Ver PREPARACION_T21_T26.md.
