# Piloto local PDA → preparación + Odoo

Es un piloto separado y limitado a datos ficticios, no una integración de producción. El Guiti original no se modifica ni se importa el puente desde su servidor.

## Abrir las vistas

- PDA: http://127.0.0.1:18876/?view=pda
- Cocina general: http://127.0.0.1:18876/?view=cocina
- Montaditos: http://127.0.0.1:18876/?view=montaditos
- Barra: http://127.0.0.1:18876/?view=barra
- TPV ficticio preparado: http://127.0.0.1:18069/pos/ui/3

La PDA y las pantallas conservan toda la carta de `catalog.py`. Usuario de laboratorio `lab_pda`, con contraseña **independiente** de Odoo, fuera del repositorio en `config/bridge.json`, clave `pda_password`. Puede copiarse localmente, sin imprimirla:

```powershell
Set-Clipboard -Value ((Get-Content -Raw 'C:\Users\Usuario\odoo-spike-local\config\bridge.json' | ConvertFrom-Json).pda_password)
```

Tras entrar una vez en Chrome Invitado, recargar las otras pestañas para compartir la sesión. No guardar contraseñas ni copiar el JSON al repositorio. Vaciar el portapapeles después del uso; su historial, si está activado, requiere gestión del usuario.

## Alcance del puente

`run_source.py` abre únicamente SQLite ficticio persistente `data/guiti-spike.db`, con login obligatorio y 127.0.0.1:18876. Conserva recogidas, pausas, activaciones y tickets de El Guiti. No emplea DEMO sin login.

`bridge.py` lee el historial autenticado y paginado de **mesa 1**, agrupa comandas completas y fija su correspondencia con la instancia y visita. El primer piloto financiero admite únicamente Croquetas 3,50 €, Montadito de lomo (Solo) 2,50 € y Cortado 1,50 €. Cualquier otro producto o anulación requiere revisión y detiene la importación; no se registra gratuitamente. El envío a las pantallas sí sigue funcionando con todos los productos de la carta.

Odoo es la autoridad económica: el puente no cobra ni recoge. Usa el ORM de la revisión local instalada, sin instalar módulos o añadir rutas. No es aún una API de integración desplegable en otro servidor. Emplea rol Odoo administrador del laboratorio, nunca credenciales en la PDA; falta un usuario técnico con permisos mínimos para producción. No modifica la empresa/pedido USD creados durante la exploración: prepara `LAB GUITI INTEGRACION`, EUR, TPV y mesa propios.

Los UUID originales de Odoo se derivan de instancia/línea/cuenta; un bloqueo transaccional de visita serializa importadores. Respuesta perdida tras commit: al repetir se comprueban las líneas existentes, sin crearlas de nuevo. Se comparan cantidad, precio, producto y comentario para detectar modificaciones de las líneas importadas; no se sobrescriben cambios. Los cambios adicionales hechos por el cajero en Odoo son propios de Odoo y todavía no producen preparación en El Guiti.

Los pagos/estados se observan en `bridge-state/observations.sqlite`, externo al SQLite de preparación. Recoger no cobra y pagar no retira productos. Una comanda posterior al pago crea otro pedido de la misma visita. Los errores de conexión se reintentan con los mismos IDs y retroceso; autenticación caducada/anulaciones/conflictos requieren intervención. No hay outbox atómico: polling no garantiza D4/cargo inmediato transaccional. Los precios son fixtures fijos, sin validación fiscal; se han usado productos de servicio sin impuestos para el primer total bruto. No usar en servicio real.

## Ejecución revisable

Sin excepciones, el arranque exige más de 7,5 GiB libres y se detiene antes de 7. La sesión de validación aprobada el 4 de noviembre está limitada a **15 minutos, hasta 11:40 CET**, mínimo 4,5 GiB, con lease privado `config/integration-session.json`. No renovarlo o ampliar límites automáticamente.

Desde la raíz del repositorio y **solo con sesión y espacio autorizados**:

```powershell
& '.\.venv\Scripts\python.exe' -m spike_odoo.run_source --lab-root 'C:\Users\Usuario\odoo-spike-local' --limited-session
& 'C:\Users\Usuario\odoo-spike-local\venv\Scripts\python.exe' -m spike_odoo.bridge --lab-root 'C:\Users\Usuario\odoo-spike-local' --limited-session
```

Son procesos manuales; no instalar servicios/tareas. La configuración privada debe contener IDs de instancia, empresa, TPV y usuario Odoo, generados por `setup_odoo.setup(env)` desde Odoo shell. No ejecutar setup a ciegas: crea empresa contable ficticia y exige módulos instalados invariantes. Se usa contexto `import_file` para impedir que Odoo instale automáticamente Peppol por país. La preparación inicial intentó esa instalación implícita y falló por `phonenumbers`; no se instaló la dependencia ni se añadieron módulos.

`browser_pilot.js send` solo si la base ficticia está vacía: usa Chromium existente para enviar una comanda desde la interfaz real y capturar las cuatro vistas. No volver a sembrar si hay pedidos. La automatización visible `open_lab.js` encontró limitaciones de pestañas Guest; no es el lanzador recomendado. Se abrieron las cinco pestañas mediante Chrome Invitado nativo.

## Parada

Escribir `stop` en `C:\Users\Usuario\odoo-spike-local\logs\integration-control.txt` detiene fuente y puente (máximo unos segundos/timeout). Para Odoo/PG:

```powershell
& 'C:\Users\Usuario\odoo-spike-local\venv\Scripts\python.exe' 'C:\Users\Usuario\odoo-spike-local\lab-control.py' stop
```

El watchdog propio escribe ese marcador al vencer la sesión o caer bajo 4,5 GiB y solicita la parada de Odoo/PG. Ningún proceso global se mata por nombre. La ventana nativa Chrome Invitado la cierra el usuario. No borrar carpetas ni datos existentes. Ver resultados y límites en [PRUEBAS_ODOO_PILOTO.md](../PRUEBAS_ODOO_PILOTO.md).
