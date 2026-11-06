# ERP local de simulación

Desde la raíz del proyecto, con las dependencias ya existentes:

```powershell
.\.venv\Scripts\python.exe -B .\run_erp_demo.py --port 8876
```

Al arrancar, la consola lista las seis interfaces (todas en el mismo puerto):

| Interfaz | URL |
|---|---|
| PDA comandero (nueva) | `http://127.0.0.1:8876/pda` |
| PDA clásica | `http://127.0.0.1:8876/?view=pda` |
| TPV de barra | `http://127.0.0.1:8876/tpv` |
| KDS cocina | `http://127.0.0.1:8876/?view=cocina` |
| KDS montaditos | `http://127.0.0.1:8876/?view=montaditos` |
| Tablet barra · bebidas | `http://127.0.0.1:8876/kds/bebidas` |
| Tablet barra · tapas | `http://127.0.0.1:8876/kds/tapas` |
| KDS barra (todo, clásica) | `http://127.0.0.1:8876/?view=barra` |
| ERP / dashboard | `http://127.0.0.1:8876/erp` |

Abre cada una en su propia pestaña o ventana (mismo navegador): comparten la sesión
local DEMO y la misma base temporal. Recorrido de prueba: comanda desde PDA o TPV →
cocina/montaditos/barra recogen → TPV: Cuenta y cobro (total, parcial, mixto) →
cerrar mesa → dashboard ERP («En sala ahora», cobros por método). Con saldo pendiente
el cierre se rechaza; la liberación por impago solo se autoriza desde el ERP. El arranque crea una base nueva en una carpeta
temporal propia y muestra el usuario ficticio DEMO. La carta, los precios,
suplementos y operaciones son de prueba; usa la carta real (nombres, IDs y estaciones) con precios ficticios.
Al terminar normalmente se elimina la carpeta temporal. El proceso
no abre `guiti.db`; el ERP solo funciona en localhost y en esta simulación.

Para conservar la simulación entre arranques, usar `--keep` en el primer arranque:

```powershell
.\.venv\Scripts\python.exe -B .\run_erp_demo.py --port 8876 --keep
```

La consola muestra la carpeta temporal creada y el argumento `--resume` exacto
para el siguiente arranque. Por ejemplo, deteniendo el proceso y ejecutando la
orden indicada en consola se reabre esa misma simulación. Solo se aceptan carpetas
temporales de El Guiti con identidad válida; no se aceptan bases operativas.
La demo abierta inicialmente sin `--keep` se elimina al detenerla normalmente.

Para probar lo implementado: entrar en Punto de venta, elegir mesa, añadir
productos, observaciones o suplementos y enviar; después abrir Cuentas, consultar
el detalle y simular un cobro en efectivo o tarjeta, por importe o unidades.
El modo de asignación elegido en el primer cobro se conserva en esa cuenta.
Administración puede anular unidades servidas sin cobrar y devolver unidades
cobradas vinculando la devolución al pago original.

El MVP simulado ha superado pruebas integradas de cierres, restauración y
recuperación. La caja completa, informes ampliados y facturación quedan pendientes.
Una devolución parcial de una línea pendiente se rechaza hasta su recogida, según
la decisión del usuario. No usar como TPV real ni facturación.

Para repetir las pruebas específicas sin instalar dependencias:

```powershell
.\.venv\Scripts\python.exe -B -W error::ResourceWarning -m unittest discover -s tests -p 'test_erp*.py'
node tests/run_browser.js browser_erp
```

La segunda orden necesita Playwright y Chromium o Edge ya disponibles; no instala
ninguno. El detalle del avance y las decisiones figura en `ERP_PROGRESS.md`.
