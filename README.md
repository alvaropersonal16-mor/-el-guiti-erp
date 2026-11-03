# El Guiti

Aplicación local de comandas con PDA, cocina general, montaditos y barra. Servidor Python con Flask/Waitress y SQLite; interfaz HTML/CSS/JavaScript. Incluye carta con IDs estables, visitas de mesa, recogidas por línea, pausa/activación de montaditos, notas, anulaciones autorizadas, auditoría e idempotencia.

Es un proyecto en desarrollo. **No está autorizado para servicio real**, no se conecta con Ágora y no incluye cobro ni facturación operativos. `PLAN.md` y `REGLAS.md` son las referencias de alcance y comportamiento; algunos informes conservan estados históricos anteriores.

## Instalar desde cero en otro Windows

Necesitas Git y Python **3.10 o posterior**, con pip/venv/sqlite3. Se ha probado esta copia con Python **3.13.0** y SQLite **3.45.3**. No necesitas Odoo, PostgreSQL, Laragon, Docker ni una base de datos del restaurante.

1. Instala Git y Python para tu usuario. Si el instalador de Python lo permite, habilita el lanzador `py`. Abre una PowerShell nueva.
2. Tras crear y publicar el repositorio privado en la cuenta confirmada `alvaropersonal16-mor`, clónalo:

   ```powershell
   git clone https://github.com/alvaropersonal16-mor/el.guiti.pda.git
   cd el.guiti.pda
   ```

   GitHub pedirá autenticar tu cuenta para acceder al repositorio privado; no escribas tokens dentro de la URL, código o archivos del proyecto.

3. Crea un entorno propio en ese PC e instala las dependencias fijadas:

   ```powershell
   py -3.13 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe -m pip check
   ```

   Si tienes otra versión compatible, cambia `-3.13` por la instalada. Si no tienes `py`, usa la ruta de `python.exe` seguida de `-m venv .venv`. No copies `.venv` desde el otro PC: se recrea localmente. La instalación de paquetes necesita una conexión permitida; este README no implica que se haya descargado nada durante la preparación de GitHub.

4. Comprueba el entorno con el instalador del proyecto:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\instalar.ps1
   ```

   Este script es **offline** (`pip --no-index`): comprueba los paquetes ya instalados. En un PC sin Internet puedes proporcionar una carpeta con paquetes aprobados mediante `-PaquetesLocal C:\ruta\paquetes`. Los paquetes deben corresponder a la versión de Python y arquitectura del PC destino. `Bypass` afecta solo a ese proceso, sin cambiar la política permanente de Windows.

## Prueba visual sin login

```powershell
.\.venv\Scripts\python.exe .\run_demo.py --demo-local --port 8876
```

Abre desde **ese mismo PC**:

| Vista | Dirección |
| --- | --- |
| PDA | http://127.0.0.1:8876/?view=pda |
| Cocina general | http://127.0.0.1:8876/?view=cocina |
| Montaditos | http://127.0.0.1:8876/?view=montaditos |
| Barra | http://127.0.0.1:8876/?view=barra |

El indicador DEMO LOCAL identifica el modo. Las acciones quedan auditadas como usuario ficticio `DEMO`. Solo funciona en localhost, se activa explícitamente y conserva CSRF, versiones y reglas de negocio. No publicarlo mediante proxy o túnel. La sesión interna dura ocho horas; para seguir probando, reinicia una demo nueva.

Cada arranque crea SQLite nuevo en una carpeta temporal; no usa `guiti.db`. Detén con Ctrl+C/Ctrl+Break: una salida normal elimina la carpeta temporal. La demo **no sirve como almacenamiento persistente ni copia de seguridad**. No ejecutes dos servidores en el mismo puerto: si aparece WinError 10048, detén tu demo anterior o elige `--port 8877`; no cierres procesos ajenos.

## Prueba con usuarios y permisos

Detén la demo visual y arranca sin `--demo-local`:

```powershell
.\.venv\Scripts\python.exe .\run_demo.py --port 8876
```

El login está activado por defecto. La consola imprime la ruta temporal de `accesos-demo.json`; ábrelo localmente para consultar las claves aleatorias de esa ejecución:

- `admin`: todas las vistas.
- `camarero1` a `camarero5`: PDA.
- `cocina`, `montaditos`, `barra`: cada puesto de preparación.

Las contraseñas cambian en cada arranque y no se incluyen en Git. No son usuarios reales del restaurante. Consulta `INSTALACION.md` para administración local de usuarios y límites de despliegue. No ejecutes `server.py` directamente como prueba: su base predeterminada es `guiti.db`.

## Pruebas

Desde la raíz, siempre con bases temporales:

```powershell
.\.venv\Scripts\python.exe -W error::ResourceWarning -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -O -W error::ResourceWarning -m unittest discover -s tests -p test_validation.py -v
.\.venv\Scripts\python.exe -W error::ResourceWarning -m unittest discover -s spike_tpv01 -p test_p2.py -v
```

Opcionalmente, con Node.js (probado aquí con 24.21.0), pruebas de lógica cliente con DOM/red simulados:

```powershell
node tests/client_t16_t20.js
node tests/client_pda_cart.js
```

Para las pruebas completas de navegador necesitas además Playwright y un Chromium compatible instalado o Microsoft Edge. Con una conexión permitida puedes instalar el paquete localmente:

```powershell
npm install --no-save --package-lock=false playwright
node tests/run_browser.js
```

El runner busca Playwright en `node_modules`, en la caché de npm o en `PLAYWRIGHT_DIR` (carpeta que contiene el paquete `playwright`). Utiliza un Chromium ya instalado o Edge; no instala el navegador automáticamente. Crea una demo temporal por caso y detiene solo sus procesos al finalizar. `node_modules` no se publica. Las versiones de Python están fijadas en requirements.txt; la herramienta opcional Playwright no tiene un lockfile en este proyecto, por lo que su reproducción con otra versión requiere repetir los tests.

Resultados ejecutados para preparar esta copia: `PREPARACION_GITHUB.md`. Los logs y capturas permanecen locales y se excluyen de Git. La prueba en el PC de casa sigue pendiente; no se declara validada una instalación limpia en otro equipo.

## Prototipo TPV/Odoo

Se conservan `PLAN_TPV.md`, `TPV_01_ODOO.md` y `spike_tpv01/p2_model.py` con sus pruebas. El spike es un modelo desechable SQLite con datos ficticios, receptor Odoo simulado y reglas fiscales de prueba: **no es una integración Odoo ni un sistema de cobro real**. No requiere instalar Odoo ni PostgreSQL. Sus resultados no validan cumplimiento fiscal ni producción; las afirmaciones legales/de terceros de los documentos son históricas y deben revisarse antes de tomar decisiones operativas.

## Qué contiene Git y qué se queda en cada PC

Se publican código, pruebas, documentación, planes, licencias de dependencias y un benchmark sintético. `.gitignore` excluye bases/diarios SQLite, copias, `.env`, accesos, claves, entornos, dependencias instaladas, cachés, logs, capturas e instalaciones Odoo/PostgreSQL. Excluir no borra los archivos locales.

No uses Git para trasladar datos del restaurante. Las pruebas contienen credenciales **ficticias** de fixtures que solo crean usuarios en bases temporales; nunca se deben reutilizar como credenciales reales. Las licencias de terceros están en `LICENSES/`. Las comprobaciones físicas, backups/restauración operativos, despliegue y piloto conservan los pendientes de `PLAN.md`.
