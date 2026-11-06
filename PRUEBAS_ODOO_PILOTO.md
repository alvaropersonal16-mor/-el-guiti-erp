# Primer piloto local PDA / pantallas / Odoo — 4 de noviembre de 2026

**Nueva sesión de uso autorizada:** el usuario aprobó otros quince minutos después del cierre comprobado. Arranque y HTTP verificados en 18876/18069, bindings únicamente 127.0.0.1 en los tres puertos. Vence a **11:56:35 CET**, parada antes si quedan menos de 4,5 GiB; libre inicial 6,65 GiB. Chrome Invitado nativo abrió PDA/cocina/montaditos/barra/TPV y se copió la contraseña PDA independiente al portapapeles sin imprimirla. No se reinicializaron datos ni se renovó una sesión sin aprobación.

**Cierre comprobado:** a las 11:40 venció el lease; watchdog y lanzador pararon los procesos propios. `odoo-last-stop.json`: `time_limit`, control de estado PG/Odoo parado, sin escuchas en 55432/18069/18876. Espacio posterior 6,6518 GiB. Queda solicitada una nueva sesión para que el usuario explore las pantallas; no se renueva automáticamente.

## Resultado comprobado

1. Chromium 140.0.7339.16, interfaz PDA original autenticada: envió 2 Croquetas, 1 Montadito de lomo (Solo) y 2 Cortados a mesa 1. Comanda 1, líneas 1–3, lote 1. Capturas de PDA/cocina/montaditos/barra en el laboratorio: `logs/pilot-{vista}.png`.
2. Puente real usando ORM Odoo 19: pedido 6, tres líneas, cinco unidades, **1250 céntimos**, estado draft. Reintentos conservaron pedido/UUID y tres líneas; no duplicaron cargos. Evidencia `logs/bridge-worker.log` y recibo persistente `bridge-state/observations.sqlite`.
3. Durante la exploración el operador modificó el pedido en Odoo: se observaron después **cinco líneas y 2635 céntimos**, estado paid, pagos 2648 y −13 céntimos (neto 2635). El puente devolvió esa observación al almacén externo. No se alteró esa cuenta para forzar el total inicial. Evidencia `logs/bridge-observed-payments.json`.
4. La prueba automatizada de cobro exacto de 12,50 € se detuvo en la aserción de tres líneas/1250 porque la cuenta ya había cambiado: **NO valida el cobro exacto de 12,50 € ni una igualdad completa antes/después del cobro**. No llegó a ejecutar un pago propio. El puente solo consulta El Guiti mediante GET tras login; no tiene llamadas de recogida/cierre/anulación.
5. Odoo/PG/El Guiti escucharon solo en 127.0.0.1, puertos 18069/55432/18876. Sin servicios, firewall, Ágora, datos reales, commit o push.

## Pruebas y correcciones

- Ocho pruebas nuevas `tests/test_odoo_bridge.py`: total exacto en céntimos, independencia de recogida, UUID por instancia, anulaciones rechazadas, productos/cantidades inválidos, visitas/líneas no mezcladas, endpoint privado y recibo persistente con replay/conflicto. **8/8 pasan**, repetidas tras cambios del puente.
- Regresión existente + nuevas: **97 pruebas**, 96 correctas y una fallida por modo de lenguaje PowerShell del sandbox en `test_backup`. Repetidas las siete pruebas de backup fuera del sandbox sin cambiar políticas: **7/7 correctas**. No se oculta el primer resultado ni se declara una segunda suite completa ejecutada. Registro local `PRUEBAS_ODOO_REGRESION.log` (ignorado por Git).
- Ajustes detectados en la prueba real: import Registry de Odoo 19, valores iniciales obligatorios de importes POS, comparación de nota vacía normalizada. Sin cambios al código de Odoo o El Guiti.
- Preparación de empresa por país propuso automáticamente account_peppol; falló por dependencia phonenumbers. Se evitó la instalación automática mediante contexto oficial de importación. No se instaló phonenumbers ni módulos nuevos. Comprobado el conjunto instalado antes/después del setup.
- La cuenta USD preexistente del operador se conserva; empresa EUR `LAB GUITI INTEGRACION`, TPV 3 y sala/mesa propias.
- La prueba visual del TPV autenticó y cargó su pantalla, inicialmente `Open Register`. No se considera completa la validación visual de cuenta/cobro por UI. Chrome Invitado automatizado dio timeout/limitación de nueva pestaña; se usó apertura nativa visible de las cinco URLs, sin prometer login automático.
- La revisión automática bloqueó primero un comando por límite de uso; tras la petición de continuar se pudo reintentar por la misma vía de aprobación. Posteriormente rechazó reutilizar la contraseña Odoo en la PDA. La operación no se ejecutó: se mantuvo contraseña independiente, copiada al portapapeles sin imprimirla para acceso manual.

## Sesión y limitaciones

Autorización explícita del usuario: 15 minutos, hasta aproximadamente **11:40 CET**, parada a menos de **4,5 GiB**. No se amplía sin aprobación. Fuente/puente comparten lease y marcador de parada; el supervisor solicita parada Odoo/PG. Al comenzar la sesión había ~6,15 GiB; última observación durante el piloto ~7,72 GiB. El espacio varía por otras escrituras del PC; no se garantiza reserva absoluta entre lecturas.

**No listo para producción.** Odoo solo mapea tres productos y mesa 1; la preparación mantiene la carta completa. Falta outbox transaccional de El Guiti, precios/impuestos versionados al enviar (D4), API remota con mínimo privilegio, estados económicos en la PDA, reconciliación de anulaciones/impagos/devoluciones, validación de caja, fiscalidad, restauración y prueba controlada completa. No se cambian D1–D4/E1–E6 ni se presentan como cubiertos los 67 AC.

Archivos añadidos: `spike_odoo/{__init__,protocol,session,bridge,setup_odoo,run_source}.py`, `browser_pilot.js`, `open_lab.js`, `README.md`, `tests/test_odoo_bridge.py` y este informe. Archivos funcionales existentes preservados, incluidos los cambios T22/T23 anteriores. Credenciales, SQLite ficticio, configuración y evidencia permanecen fuera del repositorio en la raíz de laboratorio.
