# Reservas internas y agenda de clientes

Solo personal autorizado. **No existe ninguna ruta pública**: los clientes no reservan por web.

## Reservas (ERP › Reservas)

- Campos: cliente, teléfono, fecha, hora, personas, observaciones, estado, historial de cambios.
- Estados: pendiente, confirmada, cancelada, sin respuesta, presentada, no presentada. Transiciones permitidas controladas (p. ej. una reserva *presentada* no se cancela; cancelar exige motivo).
- Vistas: **día**, **semana**, **próximas**, **por confirmar** y editor de franjas.
- Control de versión: si dos dispositivos editan a la vez, el segundo recibe 409 y refresca.
- Historial: cada creación, cambio de datos o de estado queda con usuario, fecha y detalle.

### Franjas y capacidad

Franjas iniciales configurables: **viernes 20:30**, **sábado 13:00 y 20:30**, 10 reservas cada una. Se pueden añadir franjas semanales o de una fecha concreta, cambiar la capacidad o desactivarlas.

- La capacidad cuenta **reservas**, no mesas físicas (las 34 mesas no se tocan).
- Franja llena → 409; un encargado puede forzarla (queda anotado). Cancelar libera plaza.
- Otras fechas/horas se aceptan con aviso «fuera de las franjas configuradas: sin control de capacidad».

### Permisos

| Quién | Puede |
| --- | --- |
| Administración y encargados | todo; configurar franjas y ajustes; anonimizar |
| Camareros con el permiso «reservas» (administración lo concede en *Mensajes y cola*) | crear, modificar, cancelar y consultar con teléfono visible |
| Resto de camareros | consultar nombre/hora/personas con el **teléfono enmascarado** |
| Cocina / montaditos / barra | nada |

## Agenda de clientes (ERP › Clientes)

- Nombre, teléfono (normalizado: `600 123 456` = `+34600123456`), observaciones, preferencias que el cliente facilita voluntariamente.
- Sin duplicados: el teléfono es único; al crear una ficha expresamente con un teléfono que ya existe se reutiliza la existente.
- **Las fichas no se crean solas.** Escribir un teléfono en un pedido para llevar o en una reserva solo lo guarda en ese pedido o reserva. La ficha permanente se crea únicamente (a) marcando «Guardar en la agenda», (b) al registrar el consentimiento de mensajes en la reserva (el consentimiento cuelga de la ficha) o (c) desde *Clientes › Nuevo cliente*. También se puede asociar a un cliente existente buscándolo por nombre o teléfono.
- Buscar por nombre o teléfono; elegir cliente existente al crear reserva o pedido para llevar.
- **Visitas y ausencias derivadas** de reservas presentadas/no presentadas y de pedidos entregados/no recogidos (no hay contadores que se desincronicen); última visita.
- Sin permiso no se puede navegar la agenda (hace falta escribir ≥ 2 caracteres) y el teléfono y las notas salen ocultos.

## Protección de datos (a validar con asesoría RGPD/LOPDGDD)

- **Minimización**: solo nombre y teléfono obligatorios; preferencias solo si las da el cliente.
- **Consentimiento por finalidad**, con registro (qué, cuándo, cómo —verbal, teléfono, en persona, escrito—, quién lo anotó): `mensajes de reserva` y `conservar datos`. Retirarlo cancela al instante los recordatorios pendientes.
- **No se usa para publicidad**: no hay envíos masivos ni de marketing; la única comunicación automática es el recordatorio de una reserva concreta.
- **Supresión / anonimización** (solo encargado, con motivo): borra nombre, teléfono, notas y preferencias del cliente y de sus reservas y pedidos, y cancela mensajes pendientes. Conserva fechas, estados e importes sin datos personales. Se rechaza si hay reservas futuras o pedidos abiertos.
- **Datos sin ficha**: nombre, teléfono y notas de pedidos y reservas que no tienen ficha se borran automáticamente a los 30 días de cerrarse el pedido o pasar la reserva (`orphan_data_days`, ajustable); se conservan fechas, importes y estados. Los pedidos con deuda (no recogidos) y las reservas futuras no se tocan.
- **Retención**: plazo configurable (24 meses por defecto). `ERP › Clientes › Retención` lista quién lo supera; **nunca se borra automáticamente**, decide una persona.
- Accesos y cambios en auditoría. La copia de seguridad contiene estos datos: debe protegerse igual.

Pruebas: `tests/test_crm.py` (reservas, capacidad, permisos, historial, agenda, consentimientos, anonimización, retención).
