# El Guiti

Aplicación local de comandas y gestión para El Guiti: PDA/comandero, TPV de barra, cocina general, montaditos, dos tablets de barra (bebidas y tapas) y ERP. Servidor Python con Flask/Waitress y SQLite; interfaces HTML/CSS/JavaScript sin dependencias de frontend.

Es un proyecto en desarrollo. **No está autorizado para servicio real**, no se conecta con Ágora ni Odoo y **los cobros e impresiones son simulados**: la pre-cuenta no es una factura y no hay cumplimiento Verifactu. `PLAN.md`, `REGLAS.md`, `ERP_CONTRATOS.md` y `ERP_PROGRESS.md` son las referencias de alcance y comportamiento; algunos informes conservan estados históricos anteriores.

## Instalar desde cero en otro Windows

Necesitas **Git** y **Python 3.10 o posterior** (probado con Python 3.13.0 y SQLite 3.45.3). Opcional: **Node.js** (probado con 24.21.0) para las pruebas de navegador. No necesitas Odoo, PostgreSQL, Laragon, Docker ni ninguna base de datos del restaurante.

1. Instala Git y Python para tu usuario (habilita el lanzador `py` si el instalador lo ofrece). Abre una PowerShell nueva.
2. Clona el repositorio privado (GitHub te pedirá iniciar sesión con tu cuenta; no escribas tokens en la URL ni en archivos del proyecto):

   ```powershell
   git clone https://github.com/alvaropersonal16-mor/el-guiti-erp.git
   cd el-guiti-erp
   ```

3. Crea un entorno propio en ese PC e instala las dependencias fijadas en `requirements.txt`:

   ```powershell
   py -3.13 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe -m pip check
   ```

   Si tienes otra versión compatible, cambia `-3.13`. No copies `.venv` desde otro PC: se recrea localmente.

4. (Opcional) Comprueba el entorno con el instalador offline del proyecto:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\instalar.ps1
   ```

5. Configuración: la aplicación **no necesita `.env`**. `.env.example` solo documenta variables opcionales de las herramientas de prueba; si las quieres, defínelas en tu PowerShell. Nunca subas un `.env` real (está excluido en `.gitignore`).

## Demo completa (ERP, TPV, PDA, cocina y tablets)

```powershell
.\.venv\Scripts\python.exe -B .\run_erp_demo.py --port 8876
```

Crea una base **temporal** con carta real, precios ficticios y 34 mesas iniciales (Salón pequeño P1–P7, Salón grande G1–G18, Terraza T1–T9). La consola imprime las URL; ábrelas en el mismo PC, cada una en su pestaña o ventana:

| Interfaz | Dirección |
| --- | --- |
| Comandero (PDA) | http://127.0.0.1:8876/pda |
| TPV de barra | http://127.0.0.1:8876/tpv |
| Cocina general | http://127.0.0.1:8876/?view=cocina |
| Montaditos | http://127.0.0.1:8876/?view=montaditos |
| Tablet barra · bebidas | http://127.0.0.1:8876/kds/bebidas |
| Tablet barra · tapas | http://127.0.0.1:8876/kds/tapas |
| Barra clásica (todo) | http://127.0.0.1:8876/?view=barra |
| PDA clásica | http://127.0.0.1:8876/?view=pda |
| ERP y panel | http://127.0.0.1:8876/erp |

Solo escucha en `127.0.0.1` y usa el usuario ficticio `DEMO`. Al detenerla con Ctrl+C la base temporal se elimina; con `--keep` se conserva y la consola indica el `--resume` para reabrirla. Si el puerto está ocupado (WinError 10048), usa otro (`--port 8877`). Más detalle: `ERP_SIMULACION.md`.

## Ampliación (pedidos para llevar, reservas, IVA, impresión de barra)

Ver `ERP_PROGRESS.md` (sección «Ampliación integral»), `PEDIDOS_PARA_LLEVAR.md`, `IVA_Y_PRECIOS.md`, `IMPRESION_BARRA.md`, `RESERVAS_Y_AGENDA.md`, `RECORDATORIOS_RESERVAS.md` y `ACCESO_MOVIL_Y_REMOTO.md`. Probar desde el móvil en la Wi-Fi del bar: `run_erp_demo.py --lan`.

Facturas, rectificativas, cierre de caja X/Z y registro encadenado (simulación, sin validez fiscal): `FACTURACION_Y_CAJA.md`.

## Demo de comandas sin ERP

La aplicación de comandas clásica (sin TPV/ERP) sigue disponible:

```powershell
.\.venv\Scripts\python.exe .\run_demo.py --demo-local --port 8876     # sin login
.\.venv\Scripts\python.exe .\run_demo.py --port 8876                  # con usuarios
```

Sin `--demo-local` el login está activado; la consola imprime la ruta temporal de `accesos-demo.json` con claves aleatorias de esa ejecución (`admin`, `camarero1`–`camarero5`, `cocina`, `montaditos`, `barra`). No ejecutes `server.py` directamente como prueba: su base predeterminada es `guiti.db`. Administración de usuarios y límites de despliegue: `INSTALACION.md`.

## Pruebas

Desde la raíz, siempre con bases temporales y datos ficticios:

```powershell
.\.venv\Scripts\python.exe -B -W error::ResourceWarning -m unittest discover -s tests -p "test_*.py"
.\.venv\Scripts\python.exe -W error::ResourceWarning -m unittest discover -s spike_tpv01 -p test_p2.py
```

Pruebas de navegador (opcionales): necesitan Node.js, el paquete Playwright y un Chromium instalado o Microsoft Edge. Con una conexión permitida:

```powershell
npm install --no-save --package-lock=false playwright
node tests/run_browser.js            # todas
node tests/run_browser.js tpv        # solo las que contienen "tpv"
```

El runner busca Playwright en `node_modules`, en la caché de npm o en `PLAYWRIGHT_DIR`, y no descarga navegadores. `SHOT_DIR` (opcional) guarda capturas de algunas pruebas. `node_modules` no se publica.

## Qué contiene Git y qué se queda en cada PC

Se publican código, pruebas, documentación, planes, licencias de dependencias (`LICENSES/`) y un benchmark sintético. `.gitignore` excluye bases y diarios SQLite, copias, `.env`, accesos, claves, entornos, dependencias instaladas, cachés, logs, capturas e instalaciones Odoo/PostgreSQL. Excluir no borra los archivos locales.

No uses Git para trasladar datos del restaurante. Las pruebas contienen credenciales **ficticias** que solo crean usuarios en bases temporales; nunca se deben reutilizar como credenciales reales. Las comprobaciones físicas (móviles, tablets, wifi, impresoras), backups operativos, despliegue y piloto siguen pendientes según `PLAN.md` y `ERP_PROGRESS.md`.

## Prototipos TPV/Odoo

`PLAN_TPV.md`, `TPV_01_ODOO.md`, `spike_tpv01/`, `spike_odoo/` e `infra/` son experimentos y preparación documental con datos ficticios: **no son una integración Odoo ni un sistema de cobro real** y no requieren instalar Odoo ni PostgreSQL. Las afirmaciones legales o de terceros de esos documentos son históricas y deben revisarse antes de tomar decisiones operativas.
