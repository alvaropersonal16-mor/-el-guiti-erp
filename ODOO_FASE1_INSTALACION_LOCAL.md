# Odoo fase 1 — instalación local parcial

**Último piloto:** integración experimental separada implementada en `spike_odoo/`. PDA original → pantallas y pedido Odoo de 12,50 € comprobados; retorno del pago observado tras cambios manuales del operador. Sesión autorizada hasta 11:40 CET, mínimo 4,5 GiB, sin renovación automática. Carta completa en preparación; puente financiero limitado a tres productos/mesa 1. [Resultados y límites vigentes](PRUEBAS_ODOO_PILOTO.md), [acceso y parada](spike_odoo/README.md). No constituye integración de producción ni validación completa de cobro exacto.

## Sesión temporal autorizada — 4 de noviembre, 11:14–11:24 CET

El usuario solicitó activar Odoo tras proponerse la excepción limitada. Se arrancaron PG y Odoo manuales, con HTTP 200/formulario de login confirmado y bindings reales exclusivamente 127.0.0.1:55432 y 127.0.0.1:18069. Se abrió Chrome visible mediante `--guest --new-window` en la URL local. Usuario `lab_admin`, base `guiti_spike_f1`; contraseña no impresa ni copiada al repositorio.

Esta ejecución tiene **600 segundos máximos**, hasta aproximadamente **11:24:18 CET**, y parada anticipada bajo **4,5 GiB libres**. Libre inicial 4,8149 GiB; después de abrir Chrome 4,9123 GiB. No se garantiza margen frente a escrituras ajenas. El lanzador aislado `run-odoo.py` admite `--limited-10min` para esta excepción, registra `logs/limited-session.json` y al vencer solicita parada de Odoo y PG. Los arranques normales conservan sus umbrales anteriores. No se modificó El Guiti, Odoo ni servicios/configuraciones globales; sin módulos nuevos, datos reales, commit o push.

Puede detenerse antes con el comando `lab-control.py stop` documentado más abajo. La navegación posterior del usuario y el cumplimiento efectivo de la parada programada aún no se han observado; no se presentan como pruebas realizadas. Los estados de parada previos siguientes son históricos.

## Estado vigente — instalado, arranque comprobado y parada por espacio

4 de noviembre de 2026, última medición 11:06 CET. **Odoo 19 y PostgreSQL 17 están instalados en el laboratorio y llegaron a arrancar; actualmente están PARADOS por el umbral preventivo de disco. No reiniciar ni integrar la PDA.** Las secciones inferiores describen las etapas previas, ya superadas en cuanto a dependencias.

El usuario autorizó también preparar ofxparse, vobject y docopt. Sus ruedas Python se prepararon con biblioteca estándar, sin compiladores ni setup ejecutado. Se conservaron fuentes originales, licencias, dependencias y puntos de entrada; la metadata de dependencias se obtuvo de los setup revisados, porque el PKG-INFO antiguo no las expresaba completamente. Son ruedas locales con build `1lab`, no ruedas publicadas por upstream. Versiones: ofxparse 0.21, vobject 0.9.6.1, docopt 0.6.2 y rjsmin 1.2.0. Sus módulos Python instalados coinciden byte a byte con los originales verificados contra PyPI. Pasaron pruebas básicas de argumentos docopt, lectura/escritura vCard y lectura OFX ficticio. Una primera aserción de prueba trataba Signon como diccionario; se corrigió a `signon.code`, sin cambiar el paquete.

Se descargaron **61 ruedas**, se fijaron versiones/hashes en `<raíz>\config\requirements.lock.txt` y se instalaron desde wheelhouse, con `--no-index --require-hashes --only-binary=:all:` en el venv. **`pip check`: sin requisitos rotos.** No se instalaron herramientas globales, compiladores ni servicios.

### Versiones y procedencia efectiva

| Componente | Resultado |
| --- | --- |
| Python aislado | 3.12.16 x64, Astral python-build-standalone 20261026 |
| Python preexistente | 3.13.0 de Laragon; no modificado |
| Odoo Community | 19.0, revisión `3cc89565f528accff539a295989891ffba6144fe` |
| PostgreSQL | 17.11, ZIP binarios EDB; proceso manual sin servicio |
| Base ficticia | `guiti_spike_f1`, propietaria `odoo_lab` |
| Módulos solicitados | base, point_of_sale, pos_restaurant, l10n_es: instalados; 69 módulos contando dependencias/auto-install |
| VeriFactu | Sus dos módulos de envío no instalados; cron deshabilitado |

Fuentes: [archivo Odoo fijado](https://codeload.github.com/odoo/odoo/zip/3cc89565f528accff539a295989891ffba6144fe), [binarios PostgreSQL](https://www.enterprisedb.com/download-postgresql-binaries). Se calcularon SHA-256 para reproducibilidad, sin afirmar verificación independiente de autenticidad cuando el proveedor no publicó un hash separado:

- ZIP Odoo: 259.345.872 bytes; expandido 1.113.341.286; SHA-256 `4ea0ee248411c23559ceb156f85554a7f392c2e2236aa3fdb6ec7c75a806a6a7`.
- ZIP PostgreSQL: 340.719.294 bytes; suma completa 904.936.442; SHA-256 `6eabdf00d2893713b75db4336a23c3fdf505f056e217ec6e2e95d901750cfea3`.
- De PostgreSQL se extrajeron solo bin/lib/share y licencias necesarias: 141.096.011 bytes. No se extrajeron pgAdmin ni StackBuilder. Los archivos de descarga se conservan.

### Seguridad y verificaciones realizadas

Antes de arrancar HTTP se sustituyeron login/contraseña por defecto por `lab_admin` y contraseña aleatoria mediante ORM. Empresa `LAB GUITI - SIN VALIDEZ FISCAL`, sin contactos reales. Credenciales exclusivamente en `C:\Users\Usuario\odoo-spike-local\config\credentials.json`; configuración en `config\odoo.conf`. ACL del directorio config sin herencia y con acceso para el usuario actual y SYSTEM. No incluir contenidos en Git, capturas o chat.

PG utiliza SCRAM, rol Odoo sin superusuario/CREATEDB/CREATEROLE/replicación, y escucha únicamente en **127.0.0.1:55432**. El HBA permite al rol Odoo su base y `postgres` para consultas de mantenimiento. El primer HBA solo permitía su base e impidió la comprobación de existencia que Odoo realiza en `postgres`; se corrigió exclusivamente dentro del clúster. No se amplió a LAN ni se concedió creación de bases.

Odoo escuchó únicamente en **127.0.0.1:18069**, workers=0, max_cron_threads=0, list_db=False y dbfilter fijo. **18876 nunca se abrió**. Get-NetTCPConnection comprobó los bindings reales. No PATH persistente, registro, firewall, WSL/Docker, servicios o tareas Windows. El estado actual tras parar no presenta escuchas en ninguno de los tres puertos.

Bootstrap completado con código 0, incluidos TPV/restaurante/localización. La sintaxis del plan `--without-demo=all` produjo aviso en Odoo 19; se corrigió a **`--without-demo=True`**. La primera sesión de ejecución fue interrumpida durante la inicialización; se reanudó sobre la misma base, sin borrar ni recrear datos. La segunda inicialización completa terminó correctamente.

HTTP de `/web/login?db=guiti_spike_f1`: **200**, formulario presente. Playwright con Chromium existente envió login y contraseña desde el archivo privado; Odoo registró **Login successful**, cargó rutas/assets de la aplicación y el test superó la espera de la barra principal. **La prueba completa no pasó:** `page.waitForLoadState('networkidle')` agotó 90 segundos después del login. No se concluye que haya fallo funcional por esa espera ni que la interfaz esté plenamente validada. Se guarda solo la captura de login `logs\odoo-login.png`; la captura del inicio autenticado y la recarga no llegaron a ejecutarse. No se reintenta mientras falte espacio. El intento anterior con import dinámico en la herramienta de navegador no admitía Node; se usó un script local con Playwright/Chromium ya instalados, sin instalar paquetes de navegador.

**Pendientes:** comprobación visual completa y recarga, parada/arranque posterior como prueba de recuperación, mesa/productos/pago de 12,50 €, impagos/anulaciones/comandas sucesivas, backup/restauración e integración PDA. No se ha presentado un pago simulado como integración realizada.

### Incidencia de espacio y parada preventiva

| Momento | Libre C: | Laboratorio lógico |
| --- | ---: | ---: |
| Inicio original | 13,8667 GiB | 0 |
| Inicio de esta continuación | 13,6607 GiB | ~0,1964 GiB |
| Tras extracción e inicio de base | 11,5184 GiB | 2,1304 GiB |
| Supervisor al alcanzar margen preventivo | 7,0121 GiB | ~2,2491 GiB |
| Tras parada de los servidores | 4,8540 GiB | ~2,25 GiB |
| Última medición | **4,8165 GiB** | **2.415.481.806 bytes (~2,2496 GiB)** |

El laboratorio se mantuvo por debajo de 6,5 GiB, pero **la reserva global de 5 GiB no pudo mantenerse**: el libre cayó rápidamente por debajo de ella, incluso durante/después de parar. El crecimiento lógico del laboratorio no explica toda la disminución de libre. No se ha identificado al responsable del resto ni se atribuye sin pruebas a un programa concreto; tamaño lógico y ocupación total de volumen no son idénticos. No se han borrado archivos ni alterado otros programas para compensarlo.

El supervisor revisaba espacio cada segundo y tamaño del laboratorio aproximadamente cada diez. Al detectar menos de 7,1 GiB, solicitó SIGINT dentro del proceso Odoo mediante un lanzador externo y luego parada rápida/ordenada de su PG. Se registró `odoo-last-stop.json` con `reason: disk`. La posterior orden de control confirmó **STOPPED** y puertos liberados. El servidor y su supervisor están detenidos. Una vigilancia por muestreo no puede reservar disco ni impedir escrituras ajenas entre lecturas; no se garantiza el mínimo absoluto en este PC compartido.

**No continuar** con descargas, arranques o pruebas: solicitar revisión del consumo global a informática y recuperar margen verificable. No realizar limpieza ni cambiar paginación/cuotas. Revalidar espacio y proyección de pico antes de reanudar; los controles de arranque exigen más de 7,5 GiB libres y deben volver a considerar crecimiento pendiente, no limitarse a alcanzar ese número.

### Control y retirada: rutas exactas

Raíz única `C:\Users\Usuario\odoo-spike-local`. Se añadieron allí auxiliares `guarded-bootstrap.py`, `monitor-space.py` (primera vigilancia, ya detenida), `run-odoo.py`, `lab-control.py` y `check-browser.js`; no se modificó el código Odoo. El lanzador web mantiene vigilancia y admite parada normal mediante marcador local, sin publicar un endpoint.

Estado o parada, sin instalar servicios:

```powershell
& 'C:\Users\Usuario\odoo-spike-local\venv\Scripts\python.exe' 'C:\Users\Usuario\odoo-spike-local\lab-control.py' status
& 'C:\Users\Usuario\odoo-spike-local\venv\Scripts\python.exe' 'C:\Users\Usuario\odoo-spike-local\lab-control.py' stop
```

`stop` escribe el marcador propio, espera la salida del PID verificado por ruta de comando y usa `pg_ctl -D <pgdata-propio> -m fast -w stop`. Se ejecutó con éxito. No mata procesos globalmente por nombre. Si el PID no sale, comunica el problema en lugar de forzar otros procesos.

**NO ejecutar ahora:** una vez recuperado/autorizado el margen y recalculado el pico, `lab-control.py start` arranca únicamente PG y Odoo propios; después comprobar bindings y HTTP de nuevo. No hay arranque automático tras reiniciar Windows. No se ha probado todavía el ciclo de reinicio.

Retirada futura solo tras autorización: parar los procesos propios, comprobar puertos y ruta absoluta exacta sin enlaces, y eliminar exclusivamente la raíz del laboratorio. No se ha eliminado nada ni incluido un comando recursivo ejecutable. No tocar Laragon/Python global, repositorios, perfiles, Gradle o servicios ajenos. No conservar copia adicional sin presupuestar espacio. SQLite T23 no es backup de Odoo.

Evidencias dentro del laboratorio: `logs\pure-packages-validation.json`, `dependencies-install.log`, `bootstrap-result.json`, `odoo.log`, `postgres.log`, `odoo-last-stop.json`, `installation-final-state.json` y `odoo-login.png`. Credenciales nunca copiadas al repositorio. Cambios del repositorio limitados a este informe y notas de estado en los dos documentos de preparación; código funcional de El Guiti intacto. Sin Ágora, datos reales, commit ni push.

---

## Historial de preparación y dependencias

## Continuación autorizada: rjsmin resuelto; otros paquetes fuente pendientes

El usuario autorizó preparar y validar la rueda Python de `rjsmin 1.2.0`. Se completó sin compiladores ni herramientas adicionales: con biblioteca estándar se empaquetaron el módulo original sin modificaciones, PKG-INFO original como METADATA, licencia, WHEEL y RECORD con hashes según el [formato PyPA](https://packaging.python.org/en/latest/specifications/binary-distribution-format/). La rueda local lleva build `1lab`, no se presenta como artefacto publicado por upstream.

Se instaló únicamente `rjsmin-1.2.0-1lab-py3-none-any.whl` en el venv. Comprobados versión 1.2.0, igualdad SHA-256 del módulo instalado con el original y ausencia de extensión `_rjsmin`. Pasaron cinco casos de minificación: comentarios normales, URL en cadena, expresión regular, template literal y conservación de comentario bang. Son pruebas de humo, no la suite completa upstream ni prueba de assets Odoo. Evidencia privada: `<raíz>\logs\rjsmin-validation.json`; fuente original verificada con SHA-256 de PyPI en `<raíz>\downloads\rjsmin-1.2.0.tar.gz`.

Se fijó la revisión Odoo 19 a `3cc89565f528accff539a295989891ffba6144fe` y descargó solo su requirements, no el árbol Odoo: `<raíz>\config\requirements-odoo.txt` y `<raíz>\logs\odoo-source.json`.

La resolución binaria completa se detuvo en `ofxparse==0.21`: no hay rueda compatible. No se instalaron más paquetes ni se intentó compilar. Se inspeccionaron metadatos de los 42 requisitos directos aplicables a Windows/Python 3.12: salvo `rjsmin` ya resuelto, **ofxparse 0.21 y vobject 0.9.6.1** solo ofrecen fuentes en las publicaciones consultadas. `num2words` requiere además **docopt >=0.6.2**; la publicación consultada de docopt 0.6.2 solo ofrece fuente. No se presenta como auditoría completa de todas las dependencias transitivas.

| Fuente pendiente | Archivo publicado | Tamaño |
| --- | --- | ---: |
| [ofxparse 0.21](https://pypi.org/project/ofxparse/0.21/) | ofxparse-0.21.tar.gz | 53.837 bytes |
| [vobject 0.9.6.1](https://pypi.org/project/vobject/0.9.6.1/) | vobject-0.9.6.1.tar.gz | 58.556 bytes |
| [docopt 0.6.2](https://pypi.org/project/docopt/0.6.2/) | docopt-0.6.2.tar.gz | 25.901 bytes |

Pendiente autorización para revisar/empaquetar/validar estos tres paquetes Python dentro del laboratorio, preservando código, licencias y dependencias, sin compiladores ni herramientas globales. Si aparecen extensiones nativas o exigencias fuera del alcance, detenerse. La autorización recibida era específica para rjsmin; no se amplía implícitamente a otros paquetes fuente.

Evidencia: `<raíz>\logs\dependencies-download.log` y `direct-dependencies-audit.json`. Espacio al terminar: **13,6621 GiB libres**, laboratorio **210.864.762 bytes (~0,1964 GiB lógico)**. No se aproximó a los umbrales. Python 3.13 y El Guiti no se modificaron. PostgreSQL/Odoo siguen sin instalar ni arrancar; no hay puertos nuevos, credenciales, servicios o integración PDA. Sin commit ni push. El resto del documento conserva la primera ejecución como antecedente.

Fecha: 4 de noviembre de 2026. Autorización de empresa confirmada por el usuario. **Detenida ante fallo de dependencia; Odoo no operativo.** No comenzar integración PDA.

## Resultado y espacio

| Medición | Resultado |
| --- | --- |
| Libre inicial en C: | 13,8667 GiB |
| Libre final observado | 13,6677 GiB |
| Disminución libre observada | 0,1990 GiB, incluye posibles escrituras ajenas |
| Archivos del laboratorio | 208.697.136 bytes, aproximadamente 0,1944 GiB lógico |
| Presupuesto máximo autorizado | 6,5 GiB |
| Umbral preventivo / reserva mínima | 7 / 5 GiB libres |

No se alcanzó ningún umbral de parada por espacio. Antes de descargar se comprobó margen para 0,5 GiB; durante la descarga se vigiló espacio y antes de extraer se sumaron tamaños del archivo. La raíz nueva no existía. No se borraron archivos. Estas mediciones no constituyen cuota ni reserva frente a escrituras de otros programas.

## Artefacto y comprobaciones ejecutadas

Solo se preparó `C:\Users\Usuario\odoo-spike-local`, fuera del repositorio. Subdirectorios: downloads, runtime, venv, tmp, logs, config, wheelhouse, data, bridge-state. Las carpetas de base/servidores no se inicializaron.

- Runtime: **CPython 3.12.16 x64**, distribución portátil de Astral `python-build-standalone`, publicación `20261026`; no es el instalador oficial PSF ni el ZIP embebible.
- [Artefacto de origen](https://github.com/astral-sh/python-build-standalone/releases/download/20261026/cpython-3.12.16%2B20261026-x86_64-pc-windows-msvc-install_only.tar.gz): 47.113.364 bytes; suma lógica extraída 149.886.264 bytes.
- SHA-256 calculado y comparado con el digest de la publicación: `590dfcbe3a34c07301e6332e13e2188b98655cd072b08afa45a7998dc4c22bc5`. Verifica correspondencia con la publicación, no constituye una auditoría independiente del proveedor.
- El runtime ejecutó `import sys,ssl,venv`: Python 3.12.16 y OpenSSL 3.5.9. Se creó venv mediante `runtime\python.exe -m venv <raíz>\venv`.
- Python existente sigue respondiendo **3.13.0** en `C:\laragon\bin\python\python-3.13\python.exe`. No se instaló nada en él.
- Archivo de procedencia/tamaños: `<raíz>\logs\runtime-artifact.json`. El archivo descargado se conserva; no se limpió para cuadrar presupuesto.
- TEMP/TMP/PIP_CACHE_DIR se ajustaron únicamente en el proceso dedicado. Sin PATH global, registro, firewall, tareas o servicios.

La red del entorno restringido rechazó HTTPS con WinError 10013. La misma consulta con permiso de ejecución fuera del sandbox funcionó; no se cambiaron controles del PC. La ejecución ampliada se utilizó para descargas y escritura en la raíz expresamente autorizada, no para configurar el sistema.

## Incidencia reproducida y motivo de parada

Desde el venv se ejecutó:

```powershell
& 'C:\Users\Usuario\odoo-spike-local\venv\Scripts\python.exe' -m pip download --only-binary=:all: --no-cache-dir --dest 'C:\Users\Usuario\odoo-spike-local\wheelhouse' 'rjsmin==1.2.0'
```

Resultado: código 1, `No matching distribution found for rjsmin==1.2.0`. La [metadata PyPI](https://pypi.org/pypi/rjsmin/1.2.0/json) enumera ruedas Linux y fuente `rjsmin-1.2.0.tar.gz` (419.866 bytes), sin rueda Windows. Es fallo de disponibilidad de rueda, no fallo demostrado del código Python.

El [requirements Odoo 19](https://raw.githubusercontent.com/odoo/odoo/19.0/requirements.txt) fija esa versión para Python >=3.11. El [setup upstream](https://raw.githubusercontent.com/ndparker/rjsmin/1.2.0/setup.py) ofrece fallback Python si falla la extensión C. **No se ejecutó ese setup, compilador ni fallback**. No se cambió versión, eliminó dependencia, instaló Build Tools o actualizó pip. Las dependencias completas de Odoo siguen sin resolver: Python/venv operativo no demuestra compatibilidad completa de Odoo.

Decisión pendiente del usuario: permitir preparar y validar una rueda de la implementación Python de esa misma versión, estrictamente dentro del laboratorio y sin compiladores ni cambios globales, o recibir una rueda revisada por IT. Si la preparación requiere herramientas adicionales o cambiar fuentes, explicarlas antes de actuar. No se promete que resolver esta rueda cierre todas las dependencias restantes.

## Versiones, puertos y alcance pendiente

| Componente | Estado |
| --- | --- |
| Python 3.12.16 portátil y venv | Funcionan |
| PostgreSQL 17 | No descargado ni instalado; parche aún por fijar |
| Odoo Community 19 | No descargado ni instalado; revisión aún por fijar |
| 127.0.0.1:55432 / 18069 | Reservados en el plan para PG/Odoo, sin abrir |
| 127.0.0.1:18876 | Plan posterior de El Guiti ficticio, sin abrir |
| Bases, usuarios, contraseñas | No creados |
| Interfaz Odoo / login / reinicio | No comprobables todavía |

La consulta de escuchas con Get-NetTCPConnection no devolvió entradas para esos puertos; no se arrancó ningún servidor. No se crearon credenciales ni se pidió compartirlas. No datos reales, Ágora, TPV integrado o PDA. No commit ni push. Las modificaciones del repositorio de este paso son únicamente este informe y notas de estado en los dos documentos de preparación.

## Parada y retirada del estado actual

No hay procesos de servidor que parar. Los comandos Python/pip finalizaron; no hay servicios instalados. No ejecutar parada global por nombre.

Conservar la carpeta mientras se decide cómo continuar. Para retirarla en otro paso autorizado: verificar que la ruta absoluta es exactamente `C:\Users\Usuario\odoo-spike-local`, que no es enlace ni contiene trabajo ajeno y que no existen procesos usándola; eliminar únicamente esa raíz. No se incluye ni ejecuta ahora borrado recursivo. No desinstalar Python de Laragon ni otras dependencias compartidas.

Si posteriormente se instala PostgreSQL, utilizar únicamente `pg_ctl -D <pgdata-propio> -m fast -w stop`, cerrar Odoo por su proceso identificado y verificar sus puertos. El procedimiento completo sigue en [infra/guiti-local/README.md](infra/guiti-local/README.md).
