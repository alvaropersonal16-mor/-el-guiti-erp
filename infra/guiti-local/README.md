# Laboratorio local Odoo 19 + PostgreSQL 17 — instrucciones pendientes

**Estado vigente:** instalado Odoo 19 con PG 17.11, actualmente **PARADOS por espacio insuficiente**. C: quedó en 4,8165 GiB libres; laboratorio ~2,25 GiB. No ejecutar arranque ni bootstrap: [informe vigente](../../ODOO_FASE1_INSTALACION_LOCAL.md). Dependencias ya resueltas; los estados anteriores y la guía inferior son históricos. Control real de parada/estado en `<raíz>\lab-control.py`; ejecutado `stop`, sin servicios ni puertos abiertos. La opción Odoo 19 correcta para bootstrap fue `--without-demo=True`, no `--without-demo=all`.

**Último estado:** rjsmin 1.2.0 Python preparado e instalado tras autorización, con cinco pruebas de humo satisfactorias. Detenido ante nuevas fuentes sin rueda: ofxparse, vobject y docopt. Ver [informe actualizado](../../ODOO_FASE1_INSTALACION_LOCAL.md). No continuar ni interpretar los estados históricos siguientes como situación actual.

**Actualización de ejecución:** autorización de empresa confirmada por el usuario. Se creó la raíz prevista y funcionan Python 3.12.16 y su venv. La comprobación de rueda `rjsmin==1.2.0` falló y se detuvo el trabajo para consultar; PostgreSQL/Odoo no están instalados ni arrancados. El estado real está en [el informe de instalación](../../ODOO_FASE1_INSTALACION_LOCAL.md). Las condiciones de autorización pendiente y comandos siguientes conservan el contexto de preparación; no acreditan ejecución ni anulan la autorización ya confirmada.

**No ejecutar todavía.** No existe autorización de la empresa ni un conjunto de dependencias cerrado. Este archivo contiene instrucciones de revisión, no un instalador. No se ha creado la carpeta de laboratorio, descargado paquetes, inicializado PostgreSQL ni arrancado servidores. El plan vigente está en `../../ODOO_FASE1_PREPARACION.md`.

## Condiciones previas

1. Aprobación explícita de informática/responsable autorizado para instalar y ejecutar software de prueba en este PC de empresa, en la carpeta indicada y solo con escucha loopback. La propiedad del directorio, la capacidad técnica de ejecutar o una respuesta personal del usuario no acreditan política de empresa.
2. Ruta propuesta `C:\Users\Usuario\odoo-spike-local`, nueva, fuera del repositorio y de carpetas sincronizadas. Confirmar permisos de creación/ACL por IT; no se ha probado escritura allí. Si existe, no reutilizarla ni sobrescribirla.
3. Python compatible y autorizado, con pip/venv y todas las dependencias de la revisión Odoo elegida. El Python 3.13 actual no dispone en PyPI de una rueda cp313 de `rl-renderPM==4.0.3`; no omitir el paquete ni mezclar una rueda cp312. La opción preferida a validar con IT es un runtime Python 3.12 x64 aislado y mantenido, con ruedas compatibles. No asumir que el ZIP embebible oficial incluya pip/venv o soporte una instalación pip ordinaria.
4. Fuentes de descarga permitidas, artefactos exactos, hashes, licencias y análisis corporativo. No desactivar antivirus, AppLocker, proxy ni avisos para instalar. Si faltan runtimes C/C++ o permisos, detenerse y solicitar otra decisión; no instalar Build Tools.
5. Presupuesto de pico medido ≤6,5 GiB para todo el laboratorio y proyección de al menos 7 GiB libres tras cada operación; mínimo exigido 5 GiB. El presupuesto estimado no es medición. No borrar archivos existentes ni basar el plan en limpiar Descargas/Chrome/Gradle.

## Orden previsto — aún no autorizado

Se empleará PowerShell sin elevación. No ejecutar el contenido de esta guía mediante un bloque único; cada etapa requiere comprobar resultado y espacio antes de continuar. Los ZIP y paquetes se conservan dentro del laboratorio: no se cuenta con borrarlos para alcanzar la reserva.

### A. Antes de descargar o crear datos

Leer espacio y ocupación de puertos (sin reservarlos). Elegir revisiones exactas de Odoo 19, PostgreSQL 17 y runtime aprobado. Las URLs, hashes y tamaños finales se presentarán antes de ejecutar; no hay todavía un manifiesto cerrado.

El guardián de espacio que se aplicaría antes de cada paso puede expresarse así; **no es una reserva de disco del sistema**:

```powershell
function Assert-LabSpace([double]$NextPeakGiB) {
    $labFreeGiB = [System.IO.DriveInfo]::new('C:\').AvailableFreeSpace / 1GB
    if (($labFreeGiB - $NextPeakGiB) -lt 7.0) {
        throw 'No iniciar: la operacion invadiria el margen preventivo del laboratorio'
    }
}
```

`1GB` en PowerShell representa 2³⁰ bytes (GiB). `NextPeakGiB` debe incluir descargas, copia extra durante extracción, instalación, caché/build temporal y crecimiento previsto, no solo el archivo final. Revalidar a intervalos breves durante pasos largos y medir tamaño del laboratorio. Si el disco cae a 7 GiB o el laboratorio se acerca a 6,5 GiB, no iniciar más trabajos y parar ordenadamente solo los procesos propios; nunca esperar a cruzar 5 GiB. Si una operación no permite anticipar/acotar su pico, no ejecutarla. Otro programa puede consumir disco entre lecturas: sin una cuota/volumen reservado no existe garantía absoluta frente a escrituras ajenas. No se modificarán cuotas, paginación ni configuración del sistema para intentar obtenerla.

### B. Preparar únicamente el directorio nuevo

Tras autorización, comprobar que la ruta final es la aprobada, local y no es un enlace. Crear solo esa raíz y sus subdirectorios `downloads`, `src`, `runtime`, `venv`, `pg`, `pgdata`, `data`, `logs`, `tmp`, `wheelhouse`, `config` y `bridge-state`.

Usar un proceso PowerShell dedicado con `TEMP` y `TMP` apuntando a `tmp` del laboratorio y `PIP_CACHE_DIR` a una carpeta propia. No usar `setx` ni modificar PATH, registro, asociaciones o variables persistentes. No cambiar Laragon, `.venv` de El Guiti, npm, Gradle ni instalaciones Python existentes. La disponibilidad de una ACL privada para `config` se comprobará sin cambiar permisos de otras carpetas.

Descargar solo artefactos aprobados; registrar tamaño comprimido y suma de tamaños descomprimidos antes de extraer. El índice EDB publica ZIP de binarios PostgreSQL; no usar su instalador, pgAdmin ni StackBuilder. Extraer Odoo sin historial Git completo y sin duplicar el árbol. Usar rutas explícitas; no confiar en qué `python`/`pip` aparezca primero en PATH.

### C. Resolver dependencias antes de instalar Odoo

IT debe proporcionar/aprobar el runtime y un `requirements.lock.txt` completo con hashes y ruedas para ese Python/Windows. Se conservará el requirements oficial de la revisión Odoo, sin quitar paquetes para forzar éxito. La comprobación de ruedas es una fase separada: `rjsmin==1.2.0` no publica rueda Windows en la página consultada y ofrece una implementación Python; una rueda interna construida y validada por IT puede resolverlo sin instalar compiladores en este PC. También deben resolverse paquetes puros y dependencias transitivas, no solo las extensiones principales.

Con ese conjunto disponible, los comandos previstos serían:

```powershell
$labRoot = 'C:\Users\Usuario\odoo-spike-local'
$labPython = Join-Path $labRoot 'runtime\python.exe'
# Solo si el runtime aprobado realmente soporta venv:
& $labPython -m venv (Join-Path $labRoot 'venv')
$labVenvPython = Join-Path $labRoot 'venv\Scripts\python.exe'
& $labVenvPython -m pip install --no-index --find-links (Join-Path $labRoot 'wheelhouse') --only-binary=:all: --require-hashes --no-cache-dir -r (Join-Path $labRoot 'config\requirements.lock.txt')
& $labVenvPython -m pip check
```

No se han ejecutado y los archivos aún no existen. No se instalarán otras versiones de paquetes a ciegas ni se hará `pip --no-deps`. `wkhtmltopdf`, impresión física y PDF no son necesarios para observar la cuenta y el ticket HTML inicial; quedan fuera de esta primera instalación, sin confundirlo con quitar dependencias Python exigidas.

### D. Inicializar PostgreSQL sin servicio de Windows

Únicamente después de revisar el ejecutable y el presupuesto:

```powershell
& "$labRoot\pg\bin\initdb.exe" -D "$labRoot\pgdata" -U guiti_lab_admin --encoding=UTF8 --locale=C --auth=scram-sha-256 --pwprompt
```

Generar las credenciales en el PC por procedimiento de IT; no enviarlas al chat ni ponerlas en argumentos de arranque. La cuenta de aplicación `odoo_lab` tendrá contraseña distinta, sin superusuario, creación de roles o creación de bases. Ajustar **solo** `pgdata\postgresql.conf` del laboratorio a `listen_addresses='127.0.0.1'`, puerto 55432, `max_connections=20`, `shared_buffers=128MB`, `work_mem=4MB`, `temp_file_limit=128MB`, `max_wal_size=256MB`, `min_wal_size=80MB`; sin archivado, replicación ni slots. `max_wal_size` es un objetivo de gestión, **no una cuota rígida**, por lo que se mantiene vigilancia de disco y una sola base pequeña.

Confirmar `pg_hba.conf` sin accesos LAN, sin `trust`, con SCRAM. Con autorización de escucha local:

```powershell
& "$labRoot\pg\bin\pg_ctl.exe" -D "$labRoot\pgdata" -l "$labRoot\logs\postgres.log" -w start
& "$labRoot\pg\bin\createuser.exe" -h 127.0.0.1 -p 55432 -U guiti_lab_admin --no-superuser --no-createdb --no-createrole --pwprompt odoo_lab
& "$labRoot\pg\bin\createdb.exe" -h 127.0.0.1 -p 55432 -U guiti_lab_admin -O odoo_lab guiti_spike_f1
```

`pg_ctl start` crea un proceso manual, no registra un servicio. No usar `register`, `sc.exe`, tareas programadas ni matar otros PostgreSQL. Si faltan DLL/runtime o la política bloquea ejecutables, detenerse. No aceptar reglas de firewall para LAN ni elevar privilegios como solución automática.

### E. Configuración e inicialización Odoo

Crear `config\odoo.conf`, privado y fuera de Git, con host PostgreSQL `127.0.0.1`, puerto 55432, usuario `odoo_lab`, contraseña local, base única `guiti_spike_f1`, `dbfilter=^guiti_spike_f1$`, `list_db=False`, `http_interface=127.0.0.1`, `http_port=18069`, `workers=0`, `max_cron_threads=0`, `proxy_mode=False`, `data_dir` y log dentro del laboratorio. No SMTP externo, datos demo generales, credenciales reales ni módulos de envío fiscal en este primer arranque.

Con la ruta real de extracción de Odoo confirmada como `src\odoo-bin`:

```powershell
& $labVenvPython "$labRoot\src\odoo-bin" --config "$labRoot\config\odoo.conf" --init=base,point_of_sale,pos_restaurant,l10n_es --without-demo=all --no-http --stop-after-init
```

Medir espacio y comprobar resultado antes de arrancar la web con el mismo archivo de configuración, sin opciones de instalación. Solo `http://127.0.0.1:18069`, no el nombre/IP LAN del PC. `proxy_mode=False` porque no hay proxy. No utilizar esta prueba HTTP local para otros dispositivos. El Guiti, cuando se autorice arrancar su instancia temporal con login, usaría exclusivamente `127.0.0.1:18876`, SQLite ficticio y el código existente sin modificarlo.

### F. Primera comanda de 12,50 €

Comprobar primero que Odoo abre, muestra mesa/productos y puede registrar un pago manual ficticio. Después, en un paso pequeño separado, probar la PDA original y el adaptador externo; actualmente no existe ese adaptador ni un endpoint de cobro en El Guiti. No presentar el primer pago manual como integración terminada.

Mantener 2 Croquetas ×3,50 €, 1 Montadito de lomo ×2,50 € y 2 Cortados ×1,50 € = **12,50 €**, sin datos reales, datáfono, banco, correo ni AEAT. Los casos de impagados, anulaciones parciales y comandas sucesivas siguen en el plan; cobrar no debe retirar preparación pendiente. La devolución del resultado se guarda inicialmente en `bridge-state`, no alterando tablas funcionales de El Guiti.

## Parada y desinstalación futura

No ejecutar ahora. Tampoco hay autorización implícita para borrar carpetas existentes.

1. Detener el adaptador/instancia temporal de El Guiti y Odoo con el cierre normal de sus consolas, confirmando sus PIDs. Conservar únicamente evidencia ficticia solicitada, con espacio presupuestado; no duplicar toda la instalación por precaución.
2. Parar solo el clúster propio:

   ```powershell
   & "$labRoot\pg\bin\pg_ctl.exe" -D "$labRoot\pgdata" -m fast -w stop
   ```

3. Comprobar que no quedan sus PIDs ni escuchas en 55432, 18069 y 18876. No usar `taskkill /IM python.exe`, `Stop-Process -Name postgres` ni acciones sobre servicios globales.
4. Si se decide conservar una copia de prueba, exportar PostgreSQL junto con filestore y versiones; nunca invocar el backup SQLite de T23 como copia Odoo. Validar su destino y no invadir los 5 GiB reservados.
5. Cuando IT autorice retirar el laboratorio, resolver la ruta absoluta y comprobar que es **exactamente** `C:\Users\Usuario\odoo-spike-local`, no una ruta calculada hacia otro sitio ni un enlace. Eliminar únicamente esa raíz propia; no se incluye aquí un comando recursivo ejecutable de borrado.
6. Cerrar la consola dedicada para descartar sus variables temporales. No hay servicio, PATH persistente o configuración global que deshacer si se respetó el plan. No retirar Python de Laragon ni dependencias de otros programas. Si IT instaló un componente compartido fuera del alcance, su retirada la decide IT por separado.

La revisión de esta guía no acredita instalación, compatibilidad, permisos ni desinstalación ejecutadas.
